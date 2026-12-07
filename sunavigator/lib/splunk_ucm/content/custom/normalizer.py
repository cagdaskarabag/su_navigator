"""Use cases a person writes in the app → canonical ``ucm.usecase/1`` (D-099).

The record is what the person typed (title, SPL, optional notes) plus the changes they made to the requirements the
app read from the SPL. It is stored like any provider's record, so the catalogue, readiness assessment, selections
and the use case page treat it as content. Deploying it uses the same workflow as any other use case (D-113).
Deterministic: the same record
gives the same canonical object (``imported_at`` aside), and the requirements follow the SPL, so an edited search
gets its requirements read again while the person's own changes stay applied.
"""

import re
from typing import Any, Dict, List, Tuple

from ...catalog.quality import ordered as ordered_flags
from ...model.canonical import (DOMAINS, REQUIREMENT_LEVELS, REQUIREMENT_TYPES, Category, Provenance, Requirement,
                                UseCase)
from ...spl.analysis import analyze
from ...util import dedupe, safe_key, sha256_json
from ..provider import Normalizer, ProviderCategory, ProviderManifest, ProviderRecord
from ..requirements import derive_requirements, req_id
from ..validation import FieldContract, RecordValidator, ValidationPolicy

PROVIDER = "custom"
NORMALIZER_VERSION = "custom-1.0.0"
SCHEMA_VERSION = "1.0"
ID_PATTERN = r"^[a-z0-9][a-z0-9.\-]{0,63}$"
CATEGORY_ID = "1"
CATEGORY_SLUG = "my-use-cases"
CATEGORY_NAME = "My use cases"
CRITICALITIES = ("critical", "high", "medium", "low", "unknown")
MAX_TITLE = 200
MAX_DESCRIPTION = 4000
MAX_SPL = 20000
MAX_TAGS = 20
MAX_TAG = 50
MAX_OVERRIDES = 50
MAX_VALUE = 200
# Requirement types a person may add; spl_validity and permission are the app's own checks.
ADDABLE_TYPES = tuple(t for t in REQUIREMENT_TYPES if t not in ("spl_validity", "permission"))

CUSTOM_SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Use case written in SUNavigator (ucm custom record)",
    "version": SCHEMA_VERSION,
    "type": "object",
    "required": ["id", "title", "spl"],
    "properties": {
        "id": {"type": "string"}, "title": {"type": "string"}, "spl": {"type": "string"},
        "description": {"type": "string"}, "criticality": {"type": "string"},
        "domains": {"type": "array", "items": {"type": "string"}},
        "tags": {"type": "array", "items": {"type": "string"}},
        "requirement_overrides": {"type": "object"},
        "created_by": {"type": "string"}, "created_at": {"type": "string"},
        "modified_by": {"type": "string"}, "modified_at": {"type": "string"},
    },
}
CONSUMED_FIELDS = (FieldContract("spl", "string"), FieldContract("description", "string"),
                   FieldContract("domains", "array", "string"), FieldContract("tags", "array", "string"),
                   FieldContract("requirement_overrides", "object"))


def custom_validation_policy() -> ValidationPolicy:
    return ValidationPolicy(id_field="id", id_pattern=ID_PATTERN, title_field="title", max_record_bytes=256 * 1024,
                            max_spl_chars=MAX_SPL, spl_fields=("spl",), url_fields=(), consumed=CONSUMED_FIELDS)


def custom_validator(manifest: ProviderManifest) -> RecordValidator:
    return RecordValidator(custom_validation_policy(), manifest.schema or CUSTOM_SCHEMA)


def content_key(record_id: str) -> str:
    return safe_key(PROVIDER, "UC-" + record_id)


def _s(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _strs(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    return dedupe(v.strip() for v in value if isinstance(v, str) and v.strip())


def overrides_of(raw: Dict[str, Any]) -> Dict[str, Any]:
    """The person's changes to the derived requirements, reduced to well-formed entries."""
    src = raw.get("requirement_overrides")
    src = src if isinstance(src, dict) else {}
    levels = src.get("level") if isinstance(src.get("level"), dict) else {}
    added = []
    for item in src.get("add") if isinstance(src.get("add"), list) else []:
        if (isinstance(item, dict) and item.get("type") in ADDABLE_TYPES and _s(item.get("value"))
                and item.get("level") in REQUIREMENT_LEVELS):
            added.append({"type": item["type"], "value": _s(item["value"]), "level": item["level"]})
    return {"drop": _strs(src.get("drop")),
            "level": {k: v for k, v in sorted(levels.items()) if isinstance(k, str) and v in REQUIREMENT_LEVELS},
            "add": added}


def own_indexes(reqs: List[Requirement]) -> List[Requirement]:
    """An index named in a search the person wrote is their own index, not a provider's example (D-099)."""
    out = []
    for req in reqs:
        if req.type == "index" and req.level == "informational" and "*" not in req.value:
            req = Requirement(req.req_id, "index", req.value, "required", req.source, "medium",
                              "index named in your search", dict(req.attributes))
        out.append(req)
    return out


def apply_overrides(reqs: List[Requirement], overrides: Dict[str, Any]) -> List[Requirement]:
    drop = set(overrides["drop"])
    levels = overrides["level"]
    out: List[Requirement] = []
    for req in reqs:
        if req.req_id in drop:
            continue
        new_level = levels.get(req.req_id)
        if new_level and new_level != req.level:
            req = Requirement(req.req_id, req.type, req.value, new_level, req.source, req.confidence,
                              (req.notes + "; " if req.notes else "") + "level set by you", dict(req.attributes))
        out.append(req)
    have = {r.req_id for r in out}
    for item in overrides["add"]:
        rid = req_id(item["type"], item["value"])
        if rid in have:
            continue
        have.add(rid)
        out.append(Requirement(rid, item["type"], item["value"], item["level"], "local", "high", "added by you"))
    return out


def requirements_for(uc: UseCase, analysis, overrides: Dict[str, Any]) -> List[Requirement]:
    return apply_overrides(own_indexes(derive_requirements(uc, analysis, "")), overrides)


class CustomNormalizer(Normalizer):
    version = NORMALIZER_VERSION

    def content_key(self, record_id: str) -> str:
        return content_key(record_id)

    def normalize_category(self, category: ProviderCategory, provider: str = PROVIDER) -> Category:
        return Category(
            key=safe_key(PROVIDER, "cat-" + CATEGORY_SLUG), provider=provider, category_id=CATEGORY_ID,
            name=CATEGORY_NAME, slug=CATEGORY_SLUG, description="Searches written in SUNavigator.",
            domains=[], subcategories=[], upstream_count=category.upstream_count, tree_sha=category.tree_sha)

    def normalize(self, record: ProviderRecord, category: Category,
                  manifest: ProviderManifest, imported_at: str) -> UseCase:
        raw = record.raw
        rid = _s(raw["id"])
        domains = [d for d in DOMAINS if d in _strs(raw.get("domains"))] or ["other"]
        provenance = Provenance(
            provider=PROVIDER, provider_record_id=rid, provider_version=manifest.provider_version,
            source_ref=manifest.source_ref, source_url="", source_path=record.path,
            source_hash=sha256_json(raw), source_blob_sha=record.blob_sha,
            source_schema="ucm-custom@%s" % SCHEMA_VERSION, imported_at=imported_at,
            normalizer_version=self.version)
        uc = UseCase(
            content_id="%s:UC-%s" % (PROVIDER, rid), key=content_key(rid), title=_s(raw.get("title")),
            provenance=provenance, description=_s(raw.get("description")), domains=domains,
            category_key=category.key, category_name=category.name,
            tags=_strs(raw.get("tags")), criticality=raw.get("criticality") if raw.get("criticality")
            in CRITICALITIES else "unknown", review_status="unknown", spl=_s(raw.get("spl")))
        analysis = analyze(uc.spl) if uc.spl else None
        if analysis is not None:
            uc.macros, uc.lookups = list(analysis.macros), list(analysis.lookups)
        overrides = overrides_of(raw)
        uc.requirements = requirements_for(uc, analysis, overrides)
        flags = ["unreviewed"]
        if analysis is not None and analysis.unbounded_index:
            flags.append("unbounded_index")
        uc.quality_flags = ordered_flags(flags)
        uc.provider_extras = {"custom": {
            "created_by": _s(raw.get("created_by")), "created_at": _s(raw.get("created_at")),
            "modified_by": _s(raw.get("modified_by")), "modified_at": _s(raw.get("modified_at")),
            "requirement_overrides": overrides, "deployable": True}}
        return uc
