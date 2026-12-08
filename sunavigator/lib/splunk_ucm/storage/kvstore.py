"""Document-store interface with KV Store and in-memory implementations.

The in-memory store implements the subset of KV Store query semantics the
application relies on, so services are testable without Splunk. Array fields
are compared as whole values, and only dotted paths into arrays of objects
match element by element (N-15, 0.17.1; see storage/elements.py). Forms KV
Store refuses are refused here too (check_query).
"""

import abc
import copy
import json
import re
import threading
from typing import Any, Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote

from .. import APP_NAME
from ..errors import StorageError
from .transport import SplunkdTransport

Sort = Sequence[Tuple[str, int]]  # (field, 1 | -1)


class DocumentStore(abc.ABC):
    @abc.abstractmethod
    def get(self, collection: str, key: str) -> Optional[Dict[str, Any]]:
        ...

    @abc.abstractmethod
    def query(self, collection: str, query: Optional[Dict[str, Any]] = None, sort: Sort = (),
              skip: int = 0, limit: int = 0, fields: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
        ...

    @abc.abstractmethod
    def batch_save(self, collection: str, docs: List[Dict[str, Any]]) -> List[str]:
        """Upsert documents by ``_key``."""

    @abc.abstractmethod
    def delete(self, collection: str, key: str) -> None:
        ...

    @abc.abstractmethod
    def delete_query(self, collection: str, query: Dict[str, Any]) -> None:
        ...

    def upsert(self, collection: str, doc: Dict[str, Any]) -> str:
        return self.batch_save(collection, [doc])[0]

    def count(self, collection: str, query: Optional[Dict[str, Any]] = None) -> int:
        return len(self.query(collection, query, fields=["_key"]))


# One KV query stops at limits.conf [kvstore] max_rows_per_query (default 50 000). Page one below
# that so a full scan is complete (issue #24).
QUERY_PAGE = 49999


def paged_query(store: DocumentStore, collection: str, query: Optional[Dict[str, Any]] = None,
                sort: Sort = (), fields: Optional[Sequence[str]] = None, page: int = QUERY_PAGE) -> List[Dict[str, Any]]:
    """Read every matching row by paging. One KV query stops at max_rows_per_query; this does not."""
    out: List[Dict[str, Any]] = []
    skip = 0
    size = max(1, int(page))
    while True:
        batch = store.query(collection, query, sort=sort, skip=skip, limit=size, fields=fields)
        if not batch:
            return out
        out.extend(batch)
        if len(batch) < size:
            return out
        skip += size
        if skip > 10_000_000:
            return out


def capped_count(store: DocumentStore, collection: str, query: Optional[Dict[str, Any]],
                 limit: int) -> Tuple[int, bool]:
    """A count at ``limit`` is a lower bound: the KV Store returns at most that many keys."""
    n = store.count(collection, query)
    if n >= limit:
        return limit, True
    return n, False


class KVStore(DocumentStore):
    """Splunk KV Store via REST (``storage/collections/data``)."""

    def __init__(self, transport: SplunkdTransport, app: str = APP_NAME, owner: str = "nobody",
                 max_batch_docs: int = 500, max_batch_bytes: int = 8 * 1024 * 1024):
        self.t = transport
        self.base = "/servicesNS/%s/%s/storage/collections/data" % (quote(owner), quote(app))
        self.max_batch_docs = max_batch_docs
        self.max_batch_bytes = max_batch_bytes

    def _path(self, collection: str, key: Optional[str] = None) -> str:
        path = "%s/%s" % (self.base, quote(collection, safe=""))
        if key is not None:
            path += "/" + quote(key, safe="")
        return path

    def get(self, collection, key):
        status, body = self.t.request("GET", self._path(collection, key), {"output_mode": "json"})
        if status == 404:
            return None
        if status != 200:
            raise StorageError("KV get failed", status, {"collection": collection})
        return json.loads(body.decode("utf-8"))

    def query(self, collection, query=None, sort=(), skip=0, limit=0, fields=None):
        params: Dict[str, Any] = {"output_mode": "json"}
        if query:
            params["query"] = json.dumps(query)
        if sort:
            params["sort"] = ",".join("%s:%d" % (f, d) for f, d in sort)
        if skip:
            params["skip"] = int(skip)
        if limit:
            params["limit"] = int(limit)
        if fields:
            params["fields"] = ",".join(fields)
        result = self.t.json("GET", self._path(collection), params)
        return result if isinstance(result, list) else []

    def batch_save(self, collection, docs):
        keys: List[str] = []
        batch: List[Dict[str, Any]] = []
        size = 0
        for doc in docs:
            doc_size = len(json.dumps(doc))
            if batch and (len(batch) >= self.max_batch_docs or size + doc_size > self.max_batch_bytes):
                keys.extend(self._save(collection, batch))
                batch, size = [], 0
            batch.append(doc)
            size += doc_size
        if batch:
            keys.extend(self._save(collection, batch))
        return keys

    def _save(self, collection: str, batch: List[Dict[str, Any]]) -> List[str]:
        result = self.t.json("POST", self._path(collection) + "/batch_save", json_body=batch)
        return list(result or [])

    def delete(self, collection, key):
        status, _ = self.t.request("DELETE", self._path(collection, key))
        if status not in (200, 404):
            raise StorageError("KV delete failed", status, {"collection": collection})

    def delete_query(self, collection, query):
        if not query:
            raise StorageError("refusing to delete without a query")
        status, _ = self.t.request("DELETE", self._path(collection), {"query": json.dumps(query)})
        if status not in (200, 404):
            raise StorageError("KV delete failed", status, {"collection": collection})


_OPERATORS = frozenset(("$in", "$ne", "$regex", "$options", "$gt", "$gte", "$lt", "$lte"))


def _refused(message: str) -> StorageError:
    return StorageError("splunkd returned HTTP 400", 400, {"body": message})


def _query_values(doc: Dict[str, Any], key: str) -> Tuple[List[Any], bool]:
    """The values a query path is compared with, and whether the path reached into array elements.

    A plain key is the whole stored value: KV Store does not look inside an array of strings. A dotted path walks
    into arrays of objects and yields one value per element, so a condition matches when any element matches.
    """
    if "." not in key:
        return [doc.get(key)], False
    nodes: List[Any] = [doc]
    for part in key.split("."):
        reached: List[Any] = []
        for node in nodes:
            for item in (node if isinstance(node, list) else [node]):
                if isinstance(item, dict) and part in item:
                    reached.append(item[part])
        nodes = reached
    return nodes, True


def _operator_matches(value: Any, op: str, arg: Any, flags: int) -> bool:
    if op == "$in":
        return not isinstance(value, (list, dict)) and value in arg
    if op == "$regex":
        return isinstance(value, str) and re.search(arg, value, flags) is not None
    if value is None or isinstance(value, (list, dict)):
        return False
    try:
        return {"$gt": value > arg, "$gte": value >= arg, "$lt": value < arg, "$lte": value <= arg}[op]
    except TypeError:
        return False


def _match_condition(doc: Dict[str, Any], key: str, cond: Any) -> bool:
    values, _ = _query_values(doc, key)
    if not isinstance(cond, dict) or not any(k.startswith("$") for k in cond):
        return any(v == cond for v in values)
    flags = re.IGNORECASE if "i" in str(cond.get("$options", "")) else 0
    for op, arg in cond.items():
        if op == "$options":
            continue
        if op == "$ne":
            if any(v == arg for v in values):
                return False
        elif not any(_operator_matches(v, op, arg, flags) for v in values):
            return False
    return True


def check_query(query: Optional[Dict[str, Any]]) -> None:
    """Refuse the query forms KV Store rejects with HTTP 400, before any document is read.

    Measured on Splunk 10.6.2.5 standalone (30 Nov 2026): ``$nin``, ``$exists``, ``$all``, ``$size`` and
    ``$elemMatch`` are refused; a list argument to ``$in`` is refused; a dict used as an equality value is refused.
    """
    for key, cond in (query or {}).items():
        if key in ("$and", "$or"):
            if not isinstance(cond, list):
                raise _refused("%s takes a list" % key)
            for sub in cond:
                check_query(sub)
        elif key.startswith("$"):
            raise _refused("unsupported top-level operator %s" % key)
        elif isinstance(cond, dict) and any(k.startswith("$") for k in cond):
            for op, arg in cond.items():
                if op not in _OPERATORS:
                    raise _refused("unsupported operator %s" % op)
                if op == "$in" and (not isinstance(arg, list)
                                    or any(isinstance(x, (list, dict)) for x in arg)):
                    raise _refused("$in takes a list of scalars")
        elif isinstance(cond, dict):
            raise _refused("a dict cannot be used as an equality value")


def matches(doc: Dict[str, Any], query: Optional[Dict[str, Any]]) -> bool:
    if not query:
        return True
    for key, cond in query.items():
        if key == "$and":
            if not all(matches(doc, q) for q in cond):
                return False
        elif key == "$or":
            if not any(matches(doc, q) for q in cond):
                return False
        elif not _match_condition(doc, key, cond):
            return False
    return True


def _illegal_key(value: Any) -> Optional[str]:
    """Mirror KV Store's rejection of ``$`` or ``.`` in document keys at any depth."""
    if isinstance(value, dict):
        for k, v in value.items():
            if "$" in k or "." in k:
                return k
            found = _illegal_key(v)
            if found:
                return found
    elif isinstance(value, list):
        for v in value:
            found = _illegal_key(v)
            if found:
                return found
    return None


class InMemoryStore(DocumentStore):
    def __init__(self) -> None:
        self.collections: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._lock = threading.Lock()
        self._seq = 0

    def _coll(self, name: str) -> Dict[str, Dict[str, Any]]:
        return self.collections.setdefault(name, {})

    def get(self, collection, key):
        doc = self._coll(collection).get(key)
        return copy.deepcopy(doc) if doc is not None else None

    def query(self, collection, query=None, sort=(), skip=0, limit=0, fields=None):
        check_query(query)
        docs = [d for d in self._coll(collection).values() if matches(d, query)]
        for field, direction in reversed(list(sort)):
            docs.sort(key=lambda d: (d.get(field) is None, d.get(field)), reverse=direction < 0)
        docs = docs[skip:]
        if limit:
            docs = docs[:limit]
        if fields:
            # Splunk's KV Store only returns _key when it is listed in fields.
            keep = set(fields)
            docs = [{k: v for k, v in d.items() if k in keep} for d in docs]
        return copy.deepcopy(docs)

    def batch_save(self, collection, docs):
        keys = []
        for doc in docs:
            bad = _illegal_key(doc)
            if bad:
                raise StorageError("splunkd returned HTTP 400", 400,
                                   {"body": "Document may not contain '$' or '.' in keys (%s)" % bad})
        with self._lock:
            coll = self._coll(collection)
            for doc in docs:
                doc = copy.deepcopy(doc)
                if "_key" not in doc:
                    self._seq += 1
                    doc["_key"] = "auto%08d" % self._seq
                coll[doc["_key"]] = doc
                keys.append(doc["_key"])
        return keys

    def delete(self, collection, key):
        self._coll(collection).pop(key, None)

    def delete_query(self, collection, query):
        if not query:
            raise StorageError("refusing to delete without a query")
        check_query(query)
        coll = self._coll(collection)
        for key in [k for k, d in coll.items() if matches(d, query)]:
            coll.pop(key, None)
