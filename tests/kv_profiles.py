"""The two KV Store behaviours measured for a plain key that names an array of strings (N-15, D-107).

``whole_value``: measured 30 Nov 2026 on a Splunk Enterprise 10.6.2.5 standalone lab. ``{"tags": "x"}`` does not match
``["x", "y"]``; ``$in``, ``$regex``, ``$gt`` and ``$ne`` do not look inside the array.

``element_match``: measured 7 Dec 2026 on a Splunk Enterprise 10.6.2.5 standalone lab on macOS whose KV Store runs on the
PostgreSQL backend (``kvstore-p``). The same plain-key queries look at every element. Whole-array equality, dotted paths
into arrays of objects and most refused operators are the same as in ``whole_value``; ``$in`` with an array value and
equality with an object are accepted (``ELEMENT_ACCEPTED``).

The app must give the same answers on both, which is why catalogue filters query the ``<field>_m.v`` copies. Whichever
behaviour an instance shows, the live parity test requires it to match one profile exactly.
"""

import copy
import re
from typing import Any, Dict, List, Optional

from splunk_ucm.storage import kvstore as K

WHOLE_VALUE = "whole_value"
ELEMENT_MATCH = "element_match"

# Rows whose answer differs in the element_match profile. None of the other rows of MEASURED differs.
ELEMENT_OVERRIDES: Dict[str, Any] = {
    "eq_scalar_x": ["a", "d", "e", "g"],
    "in_x": ["a", "d", "e", "g"],
    "in_x_scalar_string": ["a", "d", "e", "g"],
    "in_z_q": ["b"],
    "regex_x": ["a", "d", "e", "g"],
    "gt_arr_a": ["a", "b", "d", "e", "g"],
    "ne_arr_scalar_x": ["b", "c", "f"],
    "ne_arr_scalar_z": ["a", "c", "d", "e", "f", "g"],
}

# Accepted by that backend, where the first one refuses them with HTTP 400. Keys returned on the PostgreSQL-backed lab
# on 7 Dec 2026 (live report of 0.22.1). InMemoryStore and ElementMatchStore keep refusing both forms on purpose.
ELEMENT_ACCEPTED: Dict[str, Any] = {
    "in_arr_whole_xy": ["a"],
    "eq_nested_dict": ["a", "e", "g"],
}


def _values(doc: Dict[str, Any], key: str):
    if "." not in key:
        value = doc.get(key)
        return (list(value) if isinstance(value, list) else [value]), value
    return K._query_values(doc, key)[0], None


def _condition(doc: Dict[str, Any], key: str, cond: Any) -> bool:
    values, whole = _values(doc, key)
    if not isinstance(cond, dict) or not any(k.startswith("$") for k in cond):
        return whole == cond if isinstance(cond, list) else any(v == cond for v in values)
    flags = re.IGNORECASE if "i" in str(cond.get("$options", "")) else 0
    for op, arg in cond.items():
        if op == "$options":
            continue
        if op == "$ne":
            if (whole == arg) if isinstance(arg, list) else any(v == arg for v in values):
                return False
        elif not any(K._operator_matches(v, op, arg, flags) for v in values):
            return False
    return True


def element_matches(doc: Dict[str, Any], query: Optional[Dict[str, Any]]) -> bool:
    for key, cond in (query or {}).items():
        if key == "$and":
            if not all(element_matches(doc, q) for q in cond):
                return False
        elif key == "$or":
            if not any(element_matches(doc, q) for q in cond):
                return False
        elif not _condition(doc, key, cond):
            return False
    return True


class ElementMatchStore(K.InMemoryStore):
    """InMemoryStore with the ``element_match`` behaviour. It still refuses what the strict store refuses."""

    def query(self, collection, query=None, sort=(), skip=0, limit=0, fields=None):
        K.check_query(query)
        docs = [d for d in self._coll(collection).values() if element_matches(d, query)]
        for field, direction in reversed(list(sort)):
            docs.sort(key=lambda d: (d.get(field) is None, d.get(field)), reverse=direction < 0)
        docs = docs[skip:]
        if limit:
            docs = docs[:limit]
        if fields:
            keep = set(fields)
            docs = [{k: v for k, v in d.items() if k in keep} for d in docs]
        return copy.deepcopy(docs)

    def delete_query(self, collection, query):
        if not query:
            raise K.StorageError("refusing to delete without a query")
        K.check_query(query)
        coll = self._coll(collection)
        for key in [k for k, d in coll.items() if element_matches(d, query)]:
            coll.pop(key, None)


def expected(profile: str, name: str, measured: Dict[str, Any]) -> Any:
    """What a query should return in a profile, from the whole_value table in ``measured``."""
    if profile == ELEMENT_MATCH and name in ELEMENT_OVERRIDES:
        return ELEMENT_OVERRIDES[name]
    return measured[name][1]


def detect(keys_for_plain_x: List[str]) -> Optional[str]:
    if keys_for_plain_x == ["d"]:
        return WHOLE_VALUE
    if keys_for_plain_x == ["a", "d", "e", "g"]:
        return ELEMENT_MATCH
    return None
