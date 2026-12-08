"""Read-only inventory of indexes, apps and data models via management REST.

These are the same endpoints ``| rest /services/data/indexes`` (and friends)
wrap. Calling them over the management port avoids dispatching a search for
metadata (docs/DECISIONS.md D-020).
"""

import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..errors import StorageError, UcmError, UnsupportedOperation
from ..platform.search import SearchClient
from ..storage.transport import SplunkdTransport
from .apps import package_id
from .spl import INDEX_NAME

_CIM_INDEX_MACRO = re.compile(r"^cim_.+_indexes$", re.I)

# The search head's own data/indexes lists only the indexes defined on it; on a distributed
# deployment the indexes that exist only on the indexer peers come from this search (D-089).
PEER_INDEX_SEARCH = ("| rest /services/data/indexes count=0 splunk_server=* "
                     "| fields splunk_server title datatype disabled isInternal isReady "
                     "totalEventCount minTime maxTime")
PEER_INDEX_ROW_LIMIT = 20000
PEER_INDEX_TIMEOUT = 60.0


def _entries(data: Any) -> List[Dict[str, Any]]:
    return [e for e in (data or {}).get("entry") or [] if isinstance(e, dict)]


def _content(entry: Dict[str, Any]) -> Dict[str, Any]:
    content = entry.get("content")
    return content if isinstance(content, dict) else {}


class SplunkInventory:
    def __init__(self, transport: SplunkdTransport):
        self.t = transport
        self.peer_listing: Optional[Dict[str, Any]] = None

    def _get(self, path: str, capability: str) -> List[Dict[str, Any]]:
        try:
            data = self.t.json("GET", path, {"count": "0"})
        except StorageError as exc:
            if exc.status in (403, 404, 402):
                raise UnsupportedOperation("%s is not available" % capability,
                                          {"path": path, "status": exc.status}) from exc
            raise
        return _entries(data)

    def list_indexes(self) -> List[Dict[str, Any]]:
        """The search head's indexes merged with those its search peers report (see ``merge_peer_indexes``)."""
        out = []
        for entry in self._get("/services/data/indexes", "index listing"):
            content = _content(entry)
            name = str(entry.get("name") or content.get("name") or "")
            if not name:
                continue
            out.append(_index_entry(name, content))
        merged, self.peer_listing = merge_peer_indexes(out, self._peer_index_rows())
        return merged

    def _peer_index_rows(self) -> Optional[Dict[str, Any]]:
        try:
            result = SearchClient(self.t).oneshot(PEER_INDEX_SEARCH, timeout=PEER_INDEX_TIMEOUT,
                                                  max_count=PEER_INDEX_ROW_LIMIT)
        except UcmError as exc:
            return {"rows": [], "truncated": False, "error": exc.message[:200]}
        return {"rows": [r for r in result.rows if isinstance(r, dict)], "truncated": result.truncated, "error": ""}

    def list_apps(self) -> List[Dict[str, Any]]:
        out = []
        for entry in self._get("/services/apps/local", "app listing"):
            content = _content(entry)
            name = str(entry.get("name") or "")
            if not name:
                continue
            out.append({
                "name": name,
                "label": str(content.get("label") or name),
                "version": str(content.get("version") or ""),
                "package_id": package_id(content.get("details")),
                "disabled": bool(content.get("disabled")),
                "visible": bool(content.get("visible")),
            })
        return out

    def server_version(self) -> str:
        try:
            data = self.t.json("GET", "/services/server/info")
        except StorageError:
            return ""
        entries = _entries(data)
        return str(_content(entries[0]).get("version") or "") if entries else ""

    def list_knowledge_objects(self, limit: int = 5000) -> List[Dict[str, Any]]:
        """Macros, lookup definitions, lookup table files and eventtypes visible to the caller."""
        out: List[Dict[str, Any]] = []
        for kind, path in (("macro", "/servicesNS/-/-/admin/macros"),
                           ("lookup", "/servicesNS/-/-/data/transforms/lookups"),
                           ("lookup", "/servicesNS/-/-/data/lookup-table-files"),
                           ("eventtype", "/servicesNS/-/-/saved/eventtypes")):
            try:
                entries = self._get(path, kind + " listing")
            except UnsupportedOperation:
                continue
            for entry in entries[:limit]:
                name = str(entry.get("name") or "")
                if not name:
                    continue
                content = _content(entry)
                acl = entry.get("acl") if isinstance(entry.get("acl"), dict) else {}
                out.append({
                    "kind": kind, "name": name,
                    "app": str(acl.get("app") or content.get("eai:appName") or ""),
                    "sharing": str(acl.get("sharing") or ""),
                    "disabled": bool(content.get("disabled")),
                    "lookup_type": str(content.get("type") or ("file" if path.endswith("files") else "")),
                })
                if kind == "macro" and _CIM_INDEX_MACRO.match(name):
                    out[-1]["definition"] = str(content.get("definition") or "")[:1000]
        return out

    def list_saved_searches(self, limit: int = 20000) -> List[Dict[str, Any]]:
        """Saved searches the account can read, for matching only: the caller hashes ``search`` and drops it."""
        out: List[Dict[str, Any]] = []
        for entry in self._get("/servicesNS/-/-/saved/searches", "saved search listing")[:limit]:
            name = str(entry.get("name") or "")
            if not name:
                continue
            content = _content(entry)
            acl = entry.get("acl") if isinstance(entry.get("acl"), dict) else {}
            out.append({
                "name": name, "app": str(acl.get("app") or content.get("eai:appName") or ""),
                "owner": str(acl.get("owner") or ""), "sharing": str(acl.get("sharing") or ""),
                "enabled": not _truthy(content.get("disabled")),
                "scheduled": _truthy(content.get("is_scheduled")),
                "search": str(content.get("search") or ""),
                "annotations": str(content.get("action.correlationsearch.annotations") or "")[:20000],
            })
        return out

    def list_datamodels(self) -> List[Dict[str, Any]]:
        out = []
        for entry in self._get("/services/data/models", "data model listing"):
            content = _content(entry)
            name = str(entry.get("name") or "")
            if not name:
                continue
            parsed = _parse_model(content.get("eai:data"))
            acl = entry.get("acl") if isinstance(entry.get("acl"), dict) else {}
            acceleration = content.get("acceleration")
            if acceleration is None:
                acceleration = parsed.get("acceleration")
            fields = _model_fields(parsed)
            out.append({
                "name": name,
                "app": str(acl.get("app") or content.get("eai:appName") or ""),
                "disabled": bool(content.get("disabled")),
                "display_name": parsed.get("displayName") or name,
                "objects": list(parsed.get("objectNameList") or []),
                "accelerated": _is_accelerated(acceleration),
                "acceleration_earliest": str(content.get("acceleration.earliest_time") or "")
                if _is_accelerated(acceleration) else "",
                "acceleration_updated": _acceleration_updated(content, acceleration if isinstance(acceleration, dict) else parsed.get("acceleration")),
                "fields": fields,
                "field_count": len(fields),
            })
        return out


def _truthy(value: Any) -> bool:
    return value in (True, 1, "1", "true", "True", "TRUE")


def _index_entry(name: str, content: Dict[str, Any]) -> Dict[str, Any]:
    """One index from a data/indexes entry (booleans) or a ``| rest`` row (strings)."""
    return {
        "name": name,
        "disabled": _truthy(content.get("disabled")),
        "is_internal": _truthy(content.get("isInternal")),
        "is_ready": _truthy(content.get("isReady")),
        "datatype": str(content.get("datatype") or "event"),
        "total_event_count": _int(content.get("totalEventCount")),
        "min_time": str(content.get("minTime") or ""),
        "max_time": str(content.get("maxTime") or ""),
    }


def iso_to_epoch(value: str) -> Optional[int]:
    if not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+0000"
    text = text.replace("+00:00", "+0000")
    try:
        return int(datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z").timestamp())
    except ValueError:
        return None


def _edge_time(values: List[str], latest: bool) -> str:
    dated = [(iso_to_epoch(v), v) for v in values if v]
    dated = [d for d in dated if d[0] is not None]
    if not dated:
        return ""
    return (max(dated) if latest else min(dated))[1]


def _combine(name: str, entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    """One index across servers. Event counts add up: on a three-peer RF3/SF2 cluster the sum of
    ``totalEventCount`` matched ``tstats count`` exactly, so replicated copies are not counted twice."""
    enabled = [e for e in entries if not e["disabled"]]
    return {
        "name": name,
        "disabled": not enabled,
        "is_internal": any(e["is_internal"] for e in entries),
        "is_ready": any(e["is_ready"] for e in enabled),
        "datatype": "metric" if any(e["datatype"] == "metric" for e in entries) else entries[0]["datatype"],
        "total_event_count": sum(e["total_event_count"] for e in entries),
        "min_time": _edge_time([e["min_time"] for e in entries], latest=False),
        "max_time": _edge_time([e["max_time"] for e in entries], latest=True),
        "servers": len(entries),
    }


def merge_peer_indexes(local: List[Dict[str, Any]], peer: Optional[Dict[str, Any]]):
    """Return ``(indexes, status)``. ``peer["rows"]`` are ``| rest /services/data/indexes splunk_server=*``
    rows, which include the search head itself. An index any server reports is listed once; a name
    no row reports keeps its local entry. Without rows the local listing is returned unchanged."""
    if peer is None:
        return local, None
    grouped: Dict[str, List[Dict[str, Any]]] = {}
    servers = set()
    skipped = 0
    for row in peer.get("rows") or []:
        name = str(row.get("title") or "")
        if not name:
            continue
        if not INDEX_NAME.match(name):
            skipped += 1
            continue
        servers.add(str(row.get("splunk_server") or ""))
        grouped.setdefault(name, []).append(_index_entry(name, row))
    status = {"servers": len(servers), "added": 0, "skipped": skipped,
              "truncated": bool(peer.get("truncated")), "error": peer.get("error") or ""}
    if not grouped:
        return local, status
    known = {i["name"] for i in local}
    merged = [_combine(i["name"], grouped[i["name"]]) if i["name"] in grouped else i for i in local]
    extra = sorted(n for n in grouped if n not in known)
    merged.extend(_combine(n, grouped[n]) for n in extra)
    status["added"] = len(extra)
    return merged, status


def _int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0



MAX_MODEL_FIELDS = 200


def _truthy_flag(value: Any) -> bool:
    return value in (True, 1, "1", "true", "True", "TRUE")


def _field_expected(field: Dict[str, Any]) -> List[str]:
    expected = field.get("expectedValues") or field.get("expected_values") or []
    if not expected:
        comment = field.get("comment")
        if isinstance(comment, dict):
            expected = comment.get("expected_values") or comment.get("expectedValues") or []
    if not isinstance(expected, list):
        return []
    return [str(x) for x in expected[:20] if x is not None]


def _iter_object_fields(obj: Dict[str, Any]):
    """Declared fields plus eval-calculation outputs (CIM 8 puts user/src/dest there)."""
    raw_fields = obj.get("fields") or []
    if isinstance(raw_fields, dict):
        raw_fields = list(raw_fields.values())
    if isinstance(raw_fields, list):
        for f in raw_fields:
            if isinstance(f, dict):
                yield f
    calcs = obj.get("calculations") or []
    if isinstance(calcs, dict):
        calcs = list(calcs.values())
    if not isinstance(calcs, list):
        return
    for calc in calcs:
        if not isinstance(calc, dict):
            continue
        outputs = calc.get("outputFields") or calc.get("output_fields") or []
        if isinstance(outputs, dict):
            outputs = list(outputs.values())
        if not isinstance(outputs, list):
            continue
        for f in outputs:
            if isinstance(f, dict):
                yield f


def _model_fields(parsed: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Field names, required flag and expected values from a CIM model definition (issue #31)."""
    objects = parsed.get("objects") or []
    if isinstance(objects, dict):
        objects = list(objects.values())
    if not isinstance(objects, list):
        return []
    out: List[Dict[str, Any]] = []
    seen = set()
    for obj in objects:
        if not isinstance(obj, dict):
            continue
        oname = str(obj.get("objectName") or obj.get("name") or "")
        for f in _iter_object_fields(obj):
            fname = str(f.get("fieldName") or f.get("name") or "")
            if not fname or fname in seen:
                continue
            seen.add(fname)
            out.append({
                "name": fname, "object": oname, "required": _truthy_flag(f.get("required")),
                "type": str(f.get("type") or ""),
                "expected": _field_expected(f),
            })
            if len(out) >= MAX_MODEL_FIELDS:
                return out
    return out


def _acceleration_updated(content: Dict[str, Any], acceleration: Any) -> str:
    """Best-effort last-summarized stamp from the model listing; empty when Splunk does not send one."""
    for key in ("acceleration.updated_on", "acceleration.last_complete", "updated_on"):
        val = content.get(key)
        if val:
            return str(val)
    if isinstance(acceleration, dict):
        for key in ("updated_on", "last_complete", "updatedOn", "lastComplete"):
            val = acceleration.get(key)
            if val:
                return str(val)
    return ""


def _parse_model(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.lstrip().startswith("{"):
        try:
            data = json.loads(raw)
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}
    return {}


_TRUE = (True, 1, "1", "true", "True")


def _is_accelerated(value: Any) -> bool:
    """``/services/data/models`` (10.2.9) reports a top-level boolean; ``datamodel/model`` a JSON
    string with ``enabled``; older payloads a dict inside ``eai:data``."""
    if isinstance(value, str) and value.lstrip().startswith("{"):
        value = _parse_model(value)
    if isinstance(value, dict):
        return value.get("enabled") in _TRUE
    return value in _TRUE
