"""Sigma rules → canonical ``ucm.usecase/1`` (D-088).

The record is the rule as Sigma published it (parsed YAML as JSON). The normalizer translates its detection to SPL
for the log source's profiles (``profiles.py``), keeps the author, the licence and a link to the rule with it, and
says plainly when a rule could not be translated or has no profile. Deterministic: the same rule, release and
translator give the same canonical object (``imported_at`` aside).
"""

import re
from typing import Any, Dict, List, Tuple

from ...catalog.quality import ordered as ordered_flags
from ...model.canonical import (DOMAINS, Category, FrameworkMapping, Provenance, Reference, SplVariant,
                                UseCase)
from ...spl.analysis import analyze
from ...util import dedupe, safe_key, sha256_json
from ..provider import Normalizer, ProviderCategory, ProviderManifest, ProviderRecord
from ..requirements import derive_requirements
from ..validation import FieldContract, RecordValidator, ValidationPolicy, is_safe_url
from . import profiles as sigma_profiles
from . import translate

PROVIDER = "sigma"
NORMALIZER_VERSION = "sigma-1.0.0+t" + translate.TRANSLATOR_VERSION
SCHEMA_VERSION = "1.0"
ID_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
REPO_URL = "https://github.com/SigmaHQ/sigma"
LICENSE_NAME = "Detection Rule License (DRL) 1.1"
LICENSE_URL = "https://github.com/SigmaHQ/Detection-Rule-License/blob/main/LICENSE.Detection.Rules.md"
MAX_AUTHOR_CHARS = 1000

# (category_id, slug, name, canonical domains, description). Ids are fixed so re-imports keep category keys.
CATEGORIES: Tuple[Tuple[str, str, str, Tuple[str, ...], str], ...] = (
    ("1", "windows", "Windows", ("endpoint",), "Rules for Windows event logs, PowerShell and Sysmon."),
    ("2", "linux", "Linux", ("endpoint",), "Rules for Linux hosts."),
    ("3", "macos", "macOS", ("endpoint",), "Rules for macOS hosts."),
    ("4", "cloud", "Cloud", ("cloud",), "Rules for cloud provider logs."),
    ("5", "identity", "Identity", ("identity",), "Rules for identity provider logs."),
    ("6", "network", "Network", ("network",), "Rules for network device and DNS logs."),
    ("7", "web", "Web", ("application",), "Rules for web server and proxy logs."),
    ("8", "application", "Application", ("application",), "Rules for application logs."),
    ("9", "emerging-threats", "Emerging threats", ("security",), "Rules written for specific emerging threats."),
    ("10", "other", "Other", ("other",), "Rules outside the other folders."),
)
CATEGORY_BY_SLUG = {slug: (cid, name, domains, note) for cid, slug, name, domains, note in CATEGORIES}
_CRITICALITY = {"informational": "low", "low": "low", "medium": "medium", "high": "high", "critical": "critical"}
_TECHNIQUE = re.compile(r"^attack\.t(\d{4})(\.\d{3})?$")

SIGMA_SCHEMA: Dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "Sigma rule as read from a release pack (ucm sigma record)",
    "version": SCHEMA_VERSION,
    "type": "object",
    "required": ["id", "title", "logsource", "detection"],
    "properties": {
        "id": {"type": "string"}, "title": {"type": "string"}, "status": {"type": "string"},
        "description": {"type": "string"}, "level": {"type": "string"}, "author": {"type": "string"},
        "date": {"type": "string"}, "modified": {"type": "string"},
        "logsource": {"type": "object"}, "detection": {"type": "object"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "references": {"type": "array", "items": {"type": "string"}},
    },
}
CONSUMED_FIELDS = (FieldContract("logsource", "object"), FieldContract("detection", "object"))


def category_slug_for(path: str) -> str:
    if path.startswith("rules-emerging-threats/"):
        return "emerging-threats"
    parts = path.split("/")
    return parts[1] if len(parts) > 2 and parts[1] in CATEGORY_BY_SLUG and parts[1] != "emerging-threats" else "other"


def sigma_validation_policy(max_record_bytes: int = 512 * 1024) -> ValidationPolicy:
    return ValidationPolicy(id_field="id", id_pattern=ID_PATTERN, title_field="title",
                            max_record_bytes=max_record_bytes, spl_fields=(), url_fields=(),
                            consumed=CONSUMED_FIELDS)


def sigma_validator(manifest: ProviderManifest) -> RecordValidator:
    return RecordValidator(sigma_validation_policy(), manifest.schema or SIGMA_SCHEMA)


def bundle_notices(tag: str, pack: str) -> Dict[str, Any]:
    """What the Detection Rule License asks a redistributor to carry (docs/LEGAL_COMPLIANCE_ANALYSIS.md)."""
    return {
        "components": [{"component": "Sigma rules (SigmaHQ/sigma) %s, pack %s" % (tag, pack),
                        "copyright": "Copyright the Sigma rule authors, named in each rule",
                        "license": LICENSE_NAME, "license_url": LICENSE_URL, "source_url": REPO_URL}],
        "changes": "SUNavigator read the rules of this release pack and kept them as data. Each rule's detection is "
                   "translated to SPL when the app reads the record; the rule's author, id and a link to the rule "
                   "are added to every translated search. These are not the files Sigma published.",
        "not_endorsed": "SUNavigator is an independent project. It is not made, sponsored or endorsed by SigmaHQ "
                        "or Splunk. Sigma is a name of its project; Splunk is a trademark of Splunk LLC.",
        "license_text": "",
    }


def _s(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _strs(value: Any) -> List[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return dedupe(v.strip() for v in value if isinstance(v, str) and v.strip())


def content_key(record_id: str) -> str:
    return safe_key(PROVIDER, "UC-" + record_id)


def rule_link(version: str, path: str) -> str:
    if re.match(r"^r\d{4}-\d{2}-\d{2}$", version or "") and re.match(r"^[A-Za-z0-9_./\-+ ]+$", path or ""):
        return "%s/blob/%s/%s" % (REPO_URL, version, path.replace(" ", "%20"))
    return REPO_URL


def logsource_text(logsource: Any) -> str:
    if not isinstance(logsource, dict):
        return ""
    return " / ".join(str(logsource[k]) for k in ("product", "category", "service")
                      if isinstance(logsource.get(k), str) and logsource[k])


def attribution_eval(title: str, rid: str, author: str, link: str) -> str:
    """The trailing ``eval`` that keeps the rule's author with every alert row (Detection Rule License 1.1)."""
    def lit(text: str) -> str:
        return '"%s"' % text.replace("\\", "\\\\").replace('"', '\\"')

    return " | eval sigma_rule=%s, sigma_rule_id=%s, sigma_author=%s, sigma_license=%s, sigma_link=%s" % (
        lit(title), lit(rid), lit(author), lit("DRL 1.1"), lit(link))


def build_search(compiled: translate.Compiled, profile: sigma_profiles.Profile, attribution: str) -> str:
    mode, text = translate.render(compiled, profile.mapping())
    body = "%s %s" % (profile.prefix, text) if mode == "search" else "%s | where %s" % (profile.prefix, text)
    spl = body + attribution
    if len(spl) > translate.MAX_SPL_CHARS:
        raise translate.Untranslatable("too_long", "the translated search is longer than %d characters"
                                       % translate.MAX_SPL_CHARS)
    return spl


class SigmaNormalizer(Normalizer):
    version = NORMALIZER_VERSION

    def content_key(self, record_id: str) -> str:
        return content_key(record_id)

    def normalize_category(self, category: ProviderCategory, provider: str = PROVIDER) -> Category:
        slug = category.slug or category.path.rsplit("/", 1)[-1]
        _, _, domains, _ = CATEGORY_BY_SLUG.get(slug, CATEGORY_BY_SLUG["other"])
        meta = category.metadata or {}
        return Category(
            key=safe_key(PROVIDER, "cat-" + slug), provider=provider, category_id=category.category_id,
            name=category.name, slug=slug, description=_s(meta.get("description")),
            domains=[d for d in DOMAINS if d in domains], subcategories=[],
            upstream_count=category.upstream_count, tree_sha=category.tree_sha)

    def normalize(self, record: ProviderRecord, category: Category,
                  manifest: ProviderManifest, imported_at: str) -> UseCase:
        raw = record.raw
        rid = _s(raw["id"])
        title = _s(raw.get("title"))
        author = _s(raw.get("author"))
        link = rule_link(manifest.provider_version, record.path)
        logsource = raw.get("logsource") if isinstance(raw.get("logsource"), dict) else {}
        source_text = logsource_text(logsource)
        provenance = Provenance(
            provider=PROVIDER, provider_record_id=rid, provider_version=manifest.provider_version,
            source_ref=manifest.source_ref, source_url=record.source_url, source_path=record.path,
            source_hash=sha256_json(raw), source_blob_sha=record.blob_sha,
            source_schema="sigma-rule@%s" % SCHEMA_VERSION, imported_at=imported_at,
            normalizer_version=self.version)
        tags = _strs(raw.get("tags"))
        status = _s(raw.get("status")).lower()
        uc = UseCase(
            content_id="%s:UC-%s" % (PROVIDER, rid), key=content_key(rid), title=title, provenance=provenance,
            description=_s(raw.get("description")), domains=list(category.domains),
            category_key=category.key, category_name=category.name,
            subcategory=_s(logsource.get("category")) or _s(logsource.get("service")),
            tags=[t for t in tags if not t.startswith("attack.")],
            data_sources=[source_text] if source_text else [], data_sources_text=source_text,
            criticality=_CRITICALITY.get(_s(raw.get("level")).lower(), "unknown"),
            products=[_s(logsource.get("product"))] if _s(logsource.get("product")) else [],
            review_status="released", last_reviewed=_s(raw.get("modified")) or _s(raw.get("date")),
            framework_mappings=self._frameworks(tags),
            references=[Reference(url=u) for u in _strs(raw.get("references")) if is_safe_url(u)],
            known_false_positives="\n".join(_strs(raw.get("falsepositives"))),
        )
        extras: Dict[str, Any] = {
            "author": author, "license": LICENSE_NAME, "license_url": LICENSE_URL, "rule_link": link,
            "status": status, "level": _s(raw.get("level")).lower(), "date": _s(raw.get("date")),
            "modified": _s(raw.get("modified")), "logsource": {k: v for k, v in logsource.items()
                                                                if isinstance(v, str)},
            "translator": translate.TRANSLATOR_VERSION}
        related = [r for r in (raw.get("related") if isinstance(raw.get("related"), list) else [])
                   if isinstance(r, dict)]
        if related:
            extras["related"] = [{"id": _s(r.get("id")), "type": _s(r.get("type"))} for r in related][:20]
        flags: List[str] = []
        analysis = None
        try:
            compiled = translate.compile_rule(raw)
            if len(author) > MAX_AUTHOR_CHARS:
                raise translate.Untranslatable("author_too_long", "the author text is too long to carry with a search")
            plist = sigma_profiles.profiles_for(logsource)
            if not plist:
                extras["translation"] = {"status": "no_profile", "message": (
                    "No data profile for the log source %s yet; the rule is listed without a search." % (
                        source_text or "(none)"))}
            else:
                attribution = attribution_eval(title, rid, author, link)
                uc.spl = build_search(compiled, plist[0], attribution)
                uc.required_fields = [plist[0].mapping().get(f, f) for f in compiled.fields]
                for profile in plist[1:]:
                    if profile.supports(compiled.fields):
                        uc.spl_variants.append(SplVariant(
                            model=profile.model, spl=build_search(compiled, profile, attribution),
                            sourcetypes=list(profile.sourcetypes)))
                extras["translation"] = {"status": "translated", "profile": plist[0].key,
                                         "variants": [v.model for v in uc.spl_variants]}
                analysis = analyze(uc.spl)
                uc.macros, uc.lookups = list(analysis.macros), list(analysis.lookups)
        except translate.Untranslatable as exc:
            uc.spl, uc.spl_variants, uc.required_fields = "", [], []
            extras["translation"] = {"status": "unsupported", "code": exc.code, "message": exc.message}
        if "translation" in extras and extras["translation"]["status"] != "translated":
            flags.append("untranslated")
        if status == "experimental":
            flags.append("experimental_upstream")
        if status in ("deprecated", "unsupported"):
            flags.append("deprecated_upstream")
        if analysis is not None and analysis.unbounded_index:
            flags.append("unbounded_index")
        uc.provider_extras = {"sigma": extras, "sigma_id": rid}
        uc.requirements = derive_requirements(uc, analysis, "")
        uc.quality_flags = ordered_flags(flags)
        return uc

    @staticmethod
    def _frameworks(tags: List[str]) -> List[FrameworkMapping]:
        out = []
        for tag in tags:
            match = _TECHNIQUE.match(tag.lower())
            if match:
                out.append(FrameworkMapping(
                    framework="mitre_attack", object_id=tag[len("attack."):].upper(),
                    object_type="sub-technique" if match.group(2) else "technique", domain="enterprise"))
        seen, unique = set(), []
        for mapping in out:
            if mapping.object_id not in seen:
                seen.add(mapping.object_id)
                unique.append(mapping)
        return unique
