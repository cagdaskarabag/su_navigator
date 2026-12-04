"""Use cases written in the app: preview, save, list and retire (D-099).

Saving builds a one-record ``ucm-content-bundle`` of provider ``custom`` and imports it through the same validation
and normalization path as any other content, so the record is stored, indexed and summarized exactly like a
provider's. Nothing here deploys: a custom use case can be assessed for readiness and selected, and drafting a
deployment for it is refused (``DeploymentService.save_draft``).
"""

import json
import re
from typing import Any, Callable, Dict, List, Optional, Sequence

from ...catalog.detail import key_from_id
from ...catalog.derived import refresh_derived
from ...catalog.summary import STATUS_ACTIVE, STATUS_WITHDRAWN
from ...errors import ConflictError, NotFoundError, UcmError, ValidationError
from ...model.canonical import DOMAINS, REQUIREMENT_LEVELS, UseCase
from ...spl.analysis import analyze
from ...spl.lint import lint
from ...spl.policy import classify
from ...storage import collections as C
from ...storage.kvstore import DocumentStore
from ...storage.repositories import ContentRepository, decode_raw
from ...util import git_blob_sha, new_id, sha256_text, utc_now_iso
from ..bundle import BUNDLE_FORMAT, BUNDLE_VERSION
from ..importer import BundleImportService
from ..provider import ProviderCategory, ProviderManifest, ProviderRecord
from ..requirements import derive_requirements
from ..sync import SyncService
from . import normalizer as N


def slug(title: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return text[:40].strip("-") or "use-case"


def new_record_id(title: str) -> str:
    return "%s-%s" % (slug(title), new_id()[:6])


def _text(body: Dict[str, Any], name: str, limit: int, required: bool = False) -> str:
    value = body.get(name)
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValidationError("%s must be text" % name)
    value = value.strip()
    if required and not value:
        raise ValidationError("%s is required" % name)
    if len(value) > limit:
        raise ValidationError("%s is longer than %d characters" % (name, limit))
    if "\x00" in value:
        raise ValidationError("%s contains a NUL byte" % name)
    return value


def _list_of_text(body: Dict[str, Any], name: str, limit: int, item_limit: int) -> List[str]:
    value = body.get(name)
    if value in (None, ""):
        return []
    if isinstance(value, str):
        value = [v for v in re.split(r"[,\n]", value)]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValidationError("%s must be a list of text" % name)
    out: List[str] = []
    for item in (v.strip() for v in value):
        if item and item not in out:
            out.append(item)
    if len(out) > limit:
        raise ValidationError("%s has more than %d entries" % (name, limit))
    if any(len(v) > item_limit for v in out):
        raise ValidationError("an entry of %s is longer than %d characters" % (name, item_limit))
    return out


def _overrides(body: Dict[str, Any]) -> Dict[str, Any]:
    src = body.get("requirement_overrides")
    if src in (None, ""):
        return {"drop": [], "level": {}, "add": []}
    if not isinstance(src, dict):
        raise ValidationError("requirement_overrides must be an object")
    drop = _list_of_text(src, "drop", N.MAX_OVERRIDES, 300)
    levels = src.get("level") or {}
    if not isinstance(levels, dict) or len(levels) > N.MAX_OVERRIDES:
        raise ValidationError("requirement_overrides.level must be an object of at most %d entries" % N.MAX_OVERRIDES)
    for key, level in levels.items():
        if not isinstance(key, str) or len(key) > 300 or level not in REQUIREMENT_LEVELS:
            raise ValidationError("a requirement level must be one of %s" % ", ".join(REQUIREMENT_LEVELS))
    added = src.get("add") or []
    if not isinstance(added, list) or len(added) > N.MAX_OVERRIDES:
        raise ValidationError("requirement_overrides.add must be a list of at most %d entries" % N.MAX_OVERRIDES)
    for item in added:
        if not isinstance(item, dict) or item.get("type") not in N.ADDABLE_TYPES:
            raise ValidationError("an added requirement needs a type of %s" % ", ".join(N.ADDABLE_TYPES))
        value = item.get("value")
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > N.MAX_VALUE:
            raise ValidationError("an added requirement needs a value of at most %d characters" % N.MAX_VALUE)
        if item.get("level") not in REQUIREMENT_LEVELS:
            raise ValidationError("an added requirement needs a level of %s" % ", ".join(REQUIREMENT_LEVELS))
    return N.overrides_of({"requirement_overrides": {"drop": drop, "level": levels, "add": added}})


def request_spec(body: Any) -> Dict[str, Any]:
    if not isinstance(body, dict):
        raise ValidationError("the request body must be a JSON object")
    rid = _text(body, "id", 64)
    if rid and not re.match(N.ID_PATTERN, rid):
        raise ValidationError("id may use lower-case letters, digits, dots and hyphens (at most 64 characters)")
    criticality = _text(body, "criticality", 20) or "medium"
    if criticality not in N.CRITICALITIES:
        raise ValidationError("criticality must be one of %s" % ", ".join(N.CRITICALITIES))
    domains = _list_of_text(body, "domains", len(DOMAINS), 40)
    unknown = [d for d in domains if d not in DOMAINS]
    if unknown:
        raise ValidationError("unknown domain(s): %s" % ", ".join(unknown), {"allowed": list(DOMAINS)})
    return {"id": rid, "title": _text(body, "title", N.MAX_TITLE, required=True),
            "spl": _text(body, "spl", N.MAX_SPL, required=True),
            "description": _text(body, "description", N.MAX_DESCRIPTION), "criticality": criticality,
            "domains": domains, "tags": _list_of_text(body, "tags", N.MAX_TAGS, N.MAX_TAG),
            "requirement_overrides": _overrides(body)}


def _row(req) -> Dict[str, Any]:
    return {"req_id": req.req_id, "type": req.type, "value": req.value, "level": req.level, "source": req.source,
            "confidence": req.confidence, "notes": req.notes}


class CustomContentService:
    def __init__(self, store: DocumentStore, sync: SyncService, audit: Any,
                 assess: Optional[Callable[[str, str], Dict[str, Any]]] = None,
                 safe: Sequence[str] = (), max_bytes: int = 5 * 1024 * 1024):
        self.store = store
        self.sync = sync
        self.audit = audit
        self.assess = assess
        self.safe = list(safe)
        self.max_bytes = max_bytes
        self.content = ContentRepository(store)

    # -- reading -------------------------------------------------------------

    def list(self) -> List[Dict[str, Any]]:
        rows = self.store.query(C.CATALOG, {"provider": N.PROVIDER}, sort=[("title", 1)], limit=1000,
                                fields=["_key", "content_id", "title", "criticality", "provider_status", "domains",
                                        "tags", "spl_hash", "status_changed_at", "imported_at"])
        keys = [r["_key"] for r in rows]
        ready = {r["_key"]: r for r in self.store.query(C.READINESS, {"_key": {"$in": keys}}, limit=1000,
                                                         fields=["_key", "state", "score", "assessed_at"])} if keys else {}
        out = []
        for r in rows:
            r = dict(r)
            r["readiness"] = {k: ready[r["_key"]].get(k) for k in ("state", "score", "assessed_at")} \
                if r["_key"] in ready else None
            out.append(r)
        return out

    def get(self, content_id: str) -> Dict[str, Any]:
        stored = self._stored(content_id)
        raw = decode_raw(stored) or {}
        return {"id": raw.get("id"), "content_id": stored.get("content_id"), "title": raw.get("title", ""),
                "spl": raw.get("spl", ""), "description": raw.get("description", ""),
                "criticality": raw.get("criticality", "medium"), "domains": raw.get("domains") or [],
                "tags": raw.get("tags") or [], "requirement_overrides": N.overrides_of(raw),
                "created_by": raw.get("created_by", ""), "created_at": raw.get("created_at", ""),
                "modified_by": raw.get("modified_by", ""), "modified_at": raw.get("modified_at", "")}

    def _stored(self, content_id: str) -> Dict[str, Any]:
        key = key_from_id(content_id)
        stored = self.content.get_content(key)
        if not stored or stored.get("provider") != N.PROVIDER:
            raise NotFoundError("custom use case not found", {"id": content_id})
        return stored

    # -- preview -------------------------------------------------------------

    def _use_case(self, spec: Dict[str, Any]) -> UseCase:
        manifest = _local_manifest("preview")
        raw = dict(spec, id=spec["id"] or "preview")
        record = ProviderRecord(N.PROVIDER, raw["id"], N.CATEGORY_ID, "custom/%s.json" % raw["id"], raw,
                                len(json.dumps(raw)), "", "")
        category = N.CustomNormalizer().normalize_category(_category(), N.PROVIDER)
        return N.CustomNormalizer().normalize(record, category, manifest, utc_now_iso())

    def preview(self, body: Any) -> Dict[str, Any]:
        spec = request_spec(body)
        uc = self._use_case(spec)
        analysis = analyze(spec["spl"])
        policy = classify(spec["spl"], None, self.safe)
        derived = N.own_indexes(derive_requirements(uc, analysis, ""))
        problems: List[str] = []
        warnings: List[str] = []
        if not derived:
            warnings.append("No data requirement could be read from this search (no index, sourcetype, data model, "
                            "macro or lookup), so readiness will only check that the search parses and can be run. "
                            "Add the data it needs below.")
        if analysis.unbounded_index:
            warnings.append("The search names no index, or index=*; it reads every index the person running it can see.")
        if policy.side_effects:
            warnings.append("The search writes data or changes state (%s). SUNavigator only assesses it; it never "
                            "runs it from here." % ", ".join(policy.side_effects))
        if policy.indirect:
            warnings.append("The search runs further SPL this check cannot read (%s)." % ", ".join(policy.indirect))
        if policy.unknown:
            warnings.append("Commands outside the read-only list: %s." % ", ".join(policy.unknown))
        exists = False
        if spec["id"]:
            exists = bool(self.content.get_content(N.content_key(spec["id"])))
        return {"spec": spec, "valid": not problems, "problems": problems, "warnings": warnings, "exists": exists,
                "derived": [_row(r) for r in derived], "requirements": [_row(r) for r in uc.requirements],
                "analysis": {"commands": analysis.commands[:50], "indexes": analysis.positive("indexes"),
                             "sourcetypes": analysis.positive("sourcetypes"), "datamodels": analysis.datamodels,
                             "macros": analysis.macros, "lookups": analysis.lookups,
                             "side_effects": policy.side_effects, "unbounded_index": analysis.unbounded_index,
                             "has_time_bounds": analysis.has_time_bounds},
                "lint": lint(spec["spl"]), "deployable": False,
                "note": "A use case you write is assessed for readiness; it is not deployed from SUNavigator."}

    # -- writing -------------------------------------------------------------

    def save(self, actor: str, body: Any) -> Dict[str, Any]:
        spec = request_spec(body)
        rid = spec["id"] or new_record_id(spec["title"])
        previous = self.content.get_content(N.content_key(rid))
        if previous and previous.get("provider") != N.PROVIDER:
            raise ConflictError("this id belongs to another provider", {"id": rid})
        now = utc_now_iso()
        raw: Dict[str, Any] = {"id": rid, "title": spec["title"], "spl": spec["spl"], "criticality": spec["criticality"],
                               "created_by": actor, "created_at": now}
        for name in ("description", "domains", "tags"):
            if spec[name]:
                raw[name] = spec[name]
        if any(spec["requirement_overrides"].values()):
            raw["requirement_overrides"] = spec["requirement_overrides"]
        created = previous is None
        if previous:
            old = decode_raw(previous) or {}
            raw["created_by"] = old.get("created_by") or actor
            raw["created_at"] = old.get("created_at") or now
            status = (self.content.get_catalog(N.content_key(rid)) or {}).get("provider_status")
            if _same(old, raw) and status == STATUS_ACTIVE:
                return {"id": rid, "content_id": "%s:UC-%s" % (N.PROVIDER, rid), "outcome": "unchanged",
                        "provider_status": status, "assessment": None}
            raw["modified_by"], raw["modified_at"] = actor, now
        text = json.dumps(raw, sort_keys=True, ensure_ascii=False, indent=2)
        bundle = {"format": BUNDLE_FORMAT, "format_version": BUNDLE_VERSION, "provider": N.PROVIDER,
                  "provider_version": "local", "source_ref": "local:" + sha256_text(text), "created_at": now,
                  "partial": True, "schema": N.CUSTOM_SCHEMA,
                  "categories": [{"category_id": N.CATEGORY_ID, "slug": N.CATEGORY_SLUG, "path": "custom",
                                  "metadata": {"name": N.CATEGORY_NAME}}],
                  "records": [{"category_id": N.CATEGORY_ID, "record_id": rid, "path": "custom/%s.json" % rid,
                               "blob_sha": git_blob_sha(text.encode("utf-8")), "content": text}]}
        job = BundleImportService(self.sync, self.max_bytes).import_bundle(bundle, actor)
        if job.get("status") != "succeeded":
            errors = [e.get("message") or str(e) for e in (job.get("errors") or [])][:3]
            raise ValidationError("the use case was not saved: " + ("; ".join(errors) or "validation failed"),
                                  {"job_id": job.get("job_id")})
        content_id = "%s:UC-%s" % (N.PROVIDER, rid)
        outcome = "created" if created else "updated"
        self.audit.record(actor, "content.custom.saved", "use_case", content_id,
                          details={"outcome": outcome, "title": spec["title"][:120], "spl_sha256": sha256_text(spec["spl"]),
                                   "overrides": {k: len(v) for k, v in spec["requirement_overrides"].items()}})
        return {"id": rid, "content_id": content_id, "outcome": outcome, "provider_status": STATUS_ACTIVE,
                "assessment": self._assess(content_id, actor)}

    def _assess(self, content_id: str, actor: str) -> Optional[Dict[str, Any]]:
        if self.assess is None:
            return None
        try:
            doc = self.assess(content_id, actor)
        except UcmError as exc:
            return {"state": None, "message": exc.message}
        return {"state": doc.get("state"), "score": doc.get("score"), "blockers": doc.get("blockers") or []}

    def retire(self, actor: str, content_id: str) -> Dict[str, Any]:
        stored = self._stored(content_id)
        key = stored["_key"]
        changed = self.content.mark_status([key], STATUS_WITHDRAWN)
        self.store.delete(C.READINESS, key)
        refresh_derived(self.store)
        self.audit.record(actor, "content.custom.retired", "use_case", stored["content_id"], details={"changed": changed})
        return {"content_id": stored["content_id"], "provider_status": STATUS_WITHDRAWN}


def _category():
    return ProviderCategory(N.CATEGORY_ID, N.CATEGORY_NAME, N.CATEGORY_SLUG, "custom")


def _local_manifest(ref: str) -> ProviderManifest:
    return ProviderManifest(provider=N.PROVIDER, provider_version="local", source_ref=ref, requested_ref="local",
                            schema=N.CUSTOM_SCHEMA, schema_version=N.SCHEMA_VERSION, categories=[],
                            retrieved_at=utc_now_iso(), partial=True)


_STAMPS = ("created_by", "created_at", "modified_by", "modified_at")


def _same(old: Dict[str, Any], new: Dict[str, Any]) -> bool:
    strip = lambda d: {k: v for k, v in d.items() if k not in _STAMPS}  # noqa: E731
    return strip(old) == strip(new)
