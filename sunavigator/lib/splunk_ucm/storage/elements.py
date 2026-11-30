"""Element copies of multi-valued fields, for filters on KV Store (N-15, 0.17.1).

Splunk KV Store on 10.6.2.5 standalone (measured 30 Nov 2026, see tests/unit/test_kv_semantics.py) compares a plain
query value with the whole stored value of an array of strings: ``{"tags": "x"}`` does not match ``["x", "y"]``, and
``$in``, ``$regex``, ``$gt`` and ``$ne`` do not look inside the array either. A dotted path into an array of objects
does look inside it. Each facet the catalogue filters on is therefore stored a second time as ``[{"v": value}]`` and
queried as ``<field>_m.v``. Every writer of a catalogue summary must call ``element_fields``.
"""

from typing import Any, Dict, List

SUFFIX = "_m"
ELEMENT_FIELDS = ("domains", "sourcetypes", "mitre_ids", "frameworks", "quality_flags", "analytic_stories",
                  "data_sources")


def element_path(field: str) -> str:
    return field + SUFFIX + ".v"


def element_fields(doc: Dict[str, Any]) -> Dict[str, List[Dict[str, str]]]:
    out: Dict[str, List[Dict[str, str]]] = {}
    for field in ELEMENT_FIELDS:
        values = doc.get(field)
        out[field + SUFFIX] = [{"v": v} for v in values if isinstance(v, str)] if isinstance(values, list) else []
    return out


def refresh_element_fields(doc: Dict[str, Any]) -> None:
    doc.update(element_fields(doc))
