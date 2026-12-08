"""Projection of a canonical use case into the searchable ``uc_catalog`` document."""

from typing import Any, Dict

from ..model.canonical import CRITICALITY_RANK, UseCase
from ..storage.collections import DOC_SCHEMA
from ..storage.elements import refresh_element_fields
from ..util import dedupe, truncate
from .quality import ordered, spl_hash

STATUS_ACTIVE = "active"
STATUS_WITHDRAWN = "withdrawn"


def sort_key_for(record_id: str) -> str:
    """Zero-padded numeric key so ``1.2.10`` sorts after ``1.2.9``."""
    parts = []
    for part in record_id.split("."):
        parts.append(part.zfill(6) if part.isdigit() else part)
    return ".".join(parts)


# Bump when catalog_summary gains or changes fields. Reindex re-derives older summaries from the
# stored raw records (no network). 6 adds wave, analytic_stories and data_sources (D-066); 7 adds data_maturity
# (D-074); 8 adds the element copies ``<field>_m`` that catalogue filters query (N-15, D-095). That
# bump is not applied by an automatic migration, see maintenance/migrations.py.
SUMMARY_VERSION = 8
MAX_FACET_ITEMS = 30
MAX_FACET_ITEM_CHARS = 200
# Description text kept in search_text; KV regex search scans this field.
SEARCH_DESCRIPTION_CHARS = 1500


def _facet_values(values) -> list:
    """Whitespace-normalised facet labels. A comma inside a name is kept (issue #26); the UI
    writes it as ``%2C`` in the query string so it is not a separator."""
    cleaned = (" ".join(v.split()) for v in values if isinstance(v, str))
    return dedupe(truncate(v, MAX_FACET_ITEM_CHARS) for v in cleaned if v)[:MAX_FACET_ITEMS]


# SUN's own ordering of how deep a use case goes into the data (D-074); not Splunk's levels and not a score.
DATA_MATURITY = ("raw", "normalized", "enriched", "correlated")
CORRELATED_SOURCETYPES = 3


def data_maturity(uc: UseCase) -> str:
    """The deepest of: reads events (raw), needs a CIM data model (normalized), needs a lookup (enriched),
    needs Enterprise Security or reads three or more sourcetypes (correlated). Empty when it reads no data."""
    types = {r.type for r in uc.requirements if r.level != "informational"}
    sourcetypes = {r.value for r in uc.requirements if r.type == "sourcetype"}
    for variant in uc.spl_variants:
        sourcetypes.update(variant.sourcetypes)
    if not (types & {"sourcetype", "index", "cim_model"}):
        return ""
    es = "es_required" in (uc.quality_flags or []) or any("enterprise security" in (p or "").lower()
                                                           for p in list(uc.premium_apps) + list(uc.products))
    if es or len(sourcetypes) >= CORRELATED_SOURCETYPES:
        return "correlated"
    if "lookup" in types:
        return "enriched"
    if "cim_model" in types:
        return "normalized"
    return "raw"


def catalog_summary(uc: UseCase) -> Dict[str, Any]:
    sourcetypes = [r.value for r in uc.requirements if r.type == "sourcetype"]
    for variant in uc.spl_variants:
        sourcetypes.extend(variant.sourcetypes)
    sourcetypes = dedupe(sourcetypes)
    datamodels = dedupe(r.value for r in uc.requirements if r.type == "cim_model")
    indexes = [r.value for r in uc.requirements if r.type == "index"]
    mitre = [m.object_id for m in uc.framework_mappings if m.framework == "mitre_attack"]
    frameworks = dedupe(m.framework for m in uc.framework_mappings)
    controls = dedupe("%s#%s" % (m.framework, m.object_id) for m in uc.framework_mappings
                      if m.framework != "mitre_attack" and m.object_id)[:300]
    addons = dedupe(a.name for a in uc.addons)
    addon_ids = []
    for a in uc.addons:
        if a.name and isinstance(a.splunkbase_id, int) and a.name not in {n for n, _ in addon_ids}:
            addon_ids.append([a.name, a.splunkbase_id])
    search_text = " ".join([uc.provenance.provider_record_id, uc.content_id, uc.title,
                            " ".join(sourcetypes), " ".join(uc.tags), " ".join(mitre),
                            " ".join(uc.description.split())[:SEARCH_DESCRIPTION_CHARS]]).lower()
    regulation_labels = {}
    for m in uc.framework_mappings:
        if m.framework.startswith("regulation:"):
            regulation_labels.setdefault(m.framework[len("regulation:"):],
                                         m.attributes.get("regulation_label") or m.framework[len("regulation:"):])
    doc = {
        "_key": uc.key,
        "doc_schema": DOC_SCHEMA,
        "summary_version": SUMMARY_VERSION,
        "content_id": uc.content_id,
        "provider": uc.provenance.provider,
        "record_id": uc.provenance.provider_record_id,
        "title": uc.title,
        "summary": truncate(uc.description or uc.business_value, 300),
        "domains": uc.domains,
        "category_key": uc.category_key,
        "category_name": uc.category_name,
        "subcategory": uc.subcategory,
        "criticality": uc.criticality,
        "criticality_rank": CRITICALITY_RANK.get(uc.criticality, 0),
        "difficulty": uc.difficulty,
        "monitoring_types": uc.monitoring_types,
        "pillar": uc.pillar,
        "wave": uc.wave,
        "data_maturity": data_maturity(uc),
        "analytic_stories": _facet_values(uc.analytic_stories),
        "data_sources": _facet_values(uc.data_sources),
        "products": uc.products,
        "tags": uc.tags,
        "sourcetypes": sourcetypes,
        "indexes": indexes,
        "datamodels": datamodels,
        "addons": addons,
        "addon_ids": addon_ids,
        "premium_apps": uc.premium_apps,
        "mitre_ids": mitre,
        "frameworks": frameworks,
        "framework_controls": controls,
        "regulation_labels": regulation_labels,
        "has_spl": bool(uc.spl or uc.cim_spl),
        "requirement_count": len(uc.requirements),
        "review_status": uc.review_status,
        "quality_flags": ordered(uc.quality_flags),
        "spl_hash": spl_hash(uc.spl),
        "provider_status": STATUS_ACTIVE,
        "provider_version": uc.provenance.provider_version,
        "source_ref": uc.provenance.source_ref,
        "source_hash": uc.provenance.source_hash,
        "source_blob_sha": uc.provenance.source_blob_sha,
        "normalizer_version": uc.provenance.normalizer_version,
        "imported_at": uc.provenance.imported_at,
        "sort_key": sort_key_for(uc.provenance.provider_record_id),
        "search_text": search_text,
    }
    refresh_element_fields(doc)
    return doc
