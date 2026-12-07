"""A deterministic stand-in for /services/ucm used only by tools/render_screenshots.py.

All data here is made up for the pictures (a small lab with a Windows, a Linux and a network feed), except the three use case
records, which come from tests/fixtures/ui. Nothing here is a Splunk answer.
"""

import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

CAPS = ("ucm_manage_content", "ucm_run_discovery", "ucm_deploy", "ucm_admin")
ROLES = {
    "viewer": ("viewer", ()),
    "analyst": ("analyst", ("ucm_run_discovery",)),
    "assessor": ("assessor", ("ucm_run_discovery",)),
    "content": ("content_manager", ("ucm_manage_content",)),
    "operator": ("operator", ("ucm_run_discovery", "ucm_deploy")),
    "operator2": ("operator2", ("ucm_run_discovery", "ucm_deploy")),
    "admin": ("admin", CAPS),
}

STATE = {}


def fixture(name):
    with open(os.path.join(ROOT, "tests", "fixtures", "ui", "usecase_%s.json" % name), encoding="utf-8") as handle:
        return json.load(handle)


USECASES = {}


def reset(seed=None):
    STATE.clear()
    STATE["seed"] = seed or {}
    STATE["selections"] = [
        {"content_id": "fenre:UC-9.1.1", "intent": "select", "priority": 1, "title": "Brute-force login detection (Windows)", "criticality": "critical",
         "readiness_state": "ready", "notes": "Needed for the Q1 audit"},
        {"content_id": "fenre:UC-22.50.46", "intent": "select", "priority": 2, "title": "Continuous security monitoring across the information system",
         "criticality": "critical", "readiness_state": "ready", "notes": ""},
        {"content_id": "fenre:UC-1.1.8", "intent": "defer", "priority": 3, "title": "Linux SSH failed logins from one source", "criticality": "high",
         "readiness_state": "ready", "notes": "Wait for the Linux onboarding"},
        {"content_id": "fenre:UC-5.3.1", "intent": "select", "priority": 4, "title": "DNS queries to newly seen domains", "criticality": "high",
         "readiness_state": "not_ready", "notes": "Needs the network index first"}]


def me(role):
    user, granted = ROLES[role]
    return {"user": user, "capabilities": {cap: cap in granted for cap in CAPS}}


READY = {"ready": 111, "partially_ready": 15, "not_ready": 141, "blocked": 0, "insufficient_evidence": 1}

CATEGORIES = [
    ("fenre_cat-09", "9", "Identity and Access Management", ["security", "identity"], 62),
    ("fenre_cat-01", "1", "Server and Compute Infrastructure", ["infrastructure"], 54),
    ("fenre_cat-05", "5", "Network Infrastructure", ["network"], 47),
    ("fenre_cat-22", "22", "Regulatory and Compliance Frameworks", ["security", "compliance"], 41),
    ("escu_cat-endpoint", "1", "Endpoint", ["endpoint", "security"], 36),
    ("escu_cat-cloud", "2", "Cloud", ["cloud", "security"], 28)]

CATALOG_ROWS = [
    ("fenre", "UC-9.1.1", "Brute-force login detection (Windows)", "critical", "intermediate", ["security", "identity"], "verified", "ready"),
    ("fenre", "UC-1.1.8", "Linux SSH failed logins from one source", "high", "beginner", ["security"], "verified", "ready"),
    ("fenre", "UC-1.1.9", "Linux privilege escalation through sudo", "high", "intermediate", ["security", "infrastructure"], "verified", "partially_ready"),
    ("fenre", "UC-22.50.46", "Continuous security monitoring across the information system", "critical", "advanced", ["security", "compliance"], "verified", "ready"),
    ("fenre", "UC-5.2.3", "Firewall deny spikes by destination port", "medium", "beginner", ["network", "security"], "verified", "ready"),
    ("fenre", "UC-5.3.1", "DNS queries to newly seen domains", "high", "intermediate", ["network", "security"], "verified", "not_ready"),
    ("fenre", "UC-9.2.4", "Disabled account used to sign in", "high", "beginner", ["identity", "security"], "verified", "ready"),
    ("fenre", "UC-1.2.5", "Disk space trend and time to full", "medium", "beginner", ["infrastructure"], "verified", "ready"),
    ("escu", "ESCU-0042", "Windows scheduled task created through the command line", "high", "intermediate", ["endpoint", "security"], "verified", "partially_ready"),
    ("escu", "ESCU-0107", "Suspicious PowerShell encoded command", "high", "intermediate", ["endpoint", "security"], "verified", "not_ready"),
    ("escu", "ESCU-0231", "AWS console login without MFA", "high", "beginner", ["cloud", "security"], "verified", "not_ready"),
    ("fenre", "UC-8.1.2", "Database long-running queries", "medium", "beginner", ["database"], "ai_reviewed", "not_ready")]


def catalog_items():
    items = []
    for provider, rid, title, crit, diff, domains, review, state in CATALOG_ROWS:
        items.append({"_key": "%s_%s" % (provider, rid), "content_id": "%s:%s" % (provider, rid), "record_id": rid, "provider": provider,
                      "title": title, "summary": "", "domains": domains, "criticality": crit, "difficulty": diff, "review_status": review,
                      "sourcetypes": [], "mitre_ids": ["T1110"] if "security" in domains else [], "readiness_state": state, "readiness": {"state": state},
                      "category_name": "", "availability": state})
    return items


def recommendation():
    parts = {"readiness": 40.0, "criticality": 25.0, "mitre_gain": 10.0, "coverage": 15.0}
    first = {"content_id": "fenre:UC-9.1.1", "record_id": "9.1.1", "title": "Brute-force login detection (Windows)", "state": "ready", "score": 100,
             "coverage": 1, "criticality": "critical", "criticality_rank": 4, "domains": ["security", "identity"], "draft_score": 90.0,
             "score_parts": parts, "mitre_total": 2, "mitre_new": ["T1110", "T1078"], "unverified": 0, "flags": ["in_backlog"], "deployment_state": None,
             "reasons": ["Readiness ready: score 100, 100% of the requirement weight decided.", "Adds 2 MITRE techniques you do not cover yet."],
             "eligibility": {"reasons": ["Assessed ready."], "notes": ["Twin in another provider (same primary SPL)."]}}
    second = dict(first, content_id="fenre:UC-9.2.4", record_id="9.2.4", title="Disabled account used to sign in", criticality="high", criticality_rank=3,
                  draft_score=81.5, score_parts={"readiness": 40.0, "criticality": 18.75, "mitre_gain": 7.5, "coverage": 15.0}, mitre_new=["T1078"],
                  mitre_total=1, flags=[], reasons=["Readiness ready: score 100, 100% of the requirement weight decided."],
                  eligibility={"reasons": ["Assessed ready."], "notes": ["Data evidence unknown."]})
    third = dict(second, content_id="fenre:UC-5.2.3", record_id="5.2.3", title="Firewall deny spikes by destination port", criticality="medium",
                 criticality_rank=2, draft_score=70.25, score_parts={"readiness": 40.0, "criticality": 12.5, "mitre_gain": 2.75, "coverage": 15.0},
                 mitre_new=[], mitre_total=0, flags=["bookmarked"],
                 eligibility={"reasons": ["Assessed ready."], "notes": []})
    return {"items": [first, second, third], "eligible_total": 111, "empty": None,
            "excluded": {"already_deployed": 3, "rejected_by_you": 1, "needs_product_not_installed": 4},
            "formula": {"version": "ucm.recommend/2", "weights": {"readiness": 0.4, "criticality": 0.25, "mitre_gain": 0.2, "coverage": 0.15}}}


def readiness_summary():
    return {"total": 268, "by_state": dict(READY), "by_data_state": {"seen": 148, "partial": 18, "none": 72, "unverified": 22, "not_applicable": 8}, "by_provider": {
        "fenre": {"total": 231, "ready": 98, "partially_ready": 12, "not_ready": 120, "blocked": 0, "insufficient_evidence": 1},
        "escu": {"total": 37, "ready": 13, "partially_ready": 3, "not_ready": 21, "blocked": 0, "insufficient_evidence": 0}},
        "jobs": [], "state": {"last_success_at": "2026-12-03T08:41:12Z", "discovery_at": "2026-12-03T08:39:50Z"},
        "discovery_completed_at": "2026-12-03T08:39:50Z",
        "settings": {"scoring": {"ready_threshold": 80, "partial_threshold": 50, "min_coverage": 0.5}},
        "top_blockers": [{"requirement": "sourcetype:cisco:asa", "use_cases": 38}, {"requirement": "index:network", "use_cases": 31},
                         {"requirement": "datamodel:Network_Traffic", "use_cases": 24}],
        "top_gaps": [{"requirement": "macro:cim_Authentication_indexes", "use_cases": 19}, {"requirement": "sourcetype:aws:cloudtrail", "use_cases": 12}]}


def readiness_items():
    rows = [("fenre:UC-9.1.1", "Brute-force login detection (Windows)", "critical", "ready", 100, 1.0, 0),
            ("fenre:UC-1.1.8", "Linux SSH failed logins from one source", "high", "ready", 96, 0.97, 1),
            ("fenre:UC-1.1.9", "Linux privilege escalation through sudo", "high", "partially_ready", 64, 0.7, 2),
            ("fenre:UC-5.3.1", "DNS queries to newly seen domains", "high", "not_ready", 22, 0.3, 3),
            ("escu:ESCU-0107", "Suspicious PowerShell encoded command", "high", "not_ready", 18, 0.25, 2),
            ("fenre:UC-22.50.46", "Continuous security monitoring across the information system", "critical", "ready", 100, 1.0, 0),
            ("fenre:UC-5.2.3", "Firewall deny spikes by destination port", "medium", "ready", 91, 0.95, 0)]
    out = []
    for cid, title, crit, state, score, cov, unver in rows:
        counts = {"met": 4, "partial": 0, "not_met": 0 if state == "ready" else 2, "unknown": unver, "unverified": unver, "not_applicable": 0}
        data_state = "seen" if state == "ready" and unver == 0 else ("partial" if state == "partially_ready" else ("unverified" if unver else "none"))
        out.append({"content_id": cid, "data_state": data_state, "title": title, "criticality": crit, "state": state, "score": score, "coverage": cov, "provider": cid.split(":")[0],
                    "blockers": [], "gaps": [], "counts": counts, "unverified": unver, "domains": ["security"]})
    return out


def inventory_pairs():
    base = [("wineventlog", "WinEventLog:Security", 184220, 120), ("wineventlog", "WinEventLog:System", 40113, 300),
            ("linux", "linux_secure", 22874, 90), ("linux", "syslog", 51030, 45), ("network", "cisco:asa", 0, None), ("main", "access_combined", 9031, 600),
            ("cloud", "aws:cloudtrail", 3022, 900), ("os", "vmstat", 98011, 30), ("os", "df", 12044, 30), ("endpoint", "XmlWinEventLog:Microsoft-Windows-Sysmon/Operational", 66120, 60)]
    return [{"index": i, "sourcetype": s, "window_count": c, "age_seconds": a, "status": "active" if a is not None else "missing"} for i, s, c, a in base if a is not None]


def usecase(uid):
    if str(uid).startswith("custom"):
        uc = copy.deepcopy(fixture("fenre_plain"))
        uc["content_id"] = "custom:UC-mine-1"
        uc["key"] = "custom_UC-mine-1"
        uc["title"] = "Failed logins on the wineventlog index"
        uc["provenance"] = dict(uc.get("provenance") or {})
        uc["provenance"]["provider"] = "custom"
        uc["provenance"]["provider_record_id"] = "mine-1"
        settings = (uc.get("deployment") or {}).get("settings") or {}
        uc["deployment"] = {"deployment": None, "allowed_actions": ["draft"], "settings": settings}
        return uc
    name = {"fenre_UC-1.1.8": "fenre_plain", "fenre_UC-22.50.46": "fenre_plain", "fenre_UC-9.1.1": "fenre_deployed", "fenre_UC-1.1.9": "fenre_deployed"}.get(uid, "fenre_deployed")
    if name not in USECASES:
        USECASES[name] = fixture(name)
    return copy.deepcopy(USECASES[name])


def handle(role, method, path, params, body):
    path = path.rstrip("/")
    seed = STATE.get("seed", {})
    if path == "me":
        return 200, me(role)
    if path == "platform":
        return 200, {"platform": "Splunk Enterprise", "version": "10.6.2.5", "shc_member": False, "capabilities": [
            {"name": "kv_store", "status": "available", "evidence": "KV Store is ready."},
            {"name": "saved_search_write", "status": "available", "evidence": "The app may write saved searches."},
            {"name": "data_model_summary", "status": "available", "evidence": "Acceleration summaries can be read."}]}
    if path == "catalog":
        items = catalog_items()
        return 200, {"items": items, "total": 268, "offset": int(params.get("offset", 0)), "count": len(items), "has_more": True}
    if path == "catalog/facets":
        return 200, {"review_statuses": [{"id": "verified", "count": 231}, {"id": "ai_reviewed", "count": 37}], "regulations": [{"id": "gdpr", "label": "GDPR", "count": 44},
                     {"id": "nis2", "label": "NIS2", "count": 31}], "quality_flags": [{"id": "duplicate_spl", "count": 6}],
                     "domains": {"security": 160, "infrastructure": 38, "network": 24, "endpoint": 22, "identity": 18, "cloud": 14, "compliance": 41},
                     "categories": {c[0]: c[4] for c in CATEGORIES}, "criticality": {"critical": 31, "high": 102, "medium": 96, "low": 39},
                     "difficulty": {"beginner": 90, "intermediate": 120, "advanced": 58}, "active": 268, "computed_at": "2026-12-03T08:00:00Z"}
    if path == "categories":
        return 200, {"categories": [{"_key": k, "category_id": i, "name": n, "domains": d, "provider": k.split("_")[0], "selected": True, "imported_count": c}
                                    for k, i, n, d, c in CATEGORIES]}
    if path == "selections" and method == "GET":
        return 200, {"items": STATE["selections"]}
    if path in ("selections", "selections/delete"):
        return 200, {"selection": {}, "deleted": True}
    if path == "discovery":
        return 200, {"state": {"last_completed_at": "2026-12-03T08:39:50Z", "last_success_at": "2026-12-03T08:39:50Z", "last_attempt_at": "2026-12-03T08:39:50Z",
                               "last_attempt_status": "succeeded", "earliest": "-7d", "latest": "now", "include_internal": False,
                               "totals": {"pairs": 32, "indexes_eligible": 14, "truncated": False}}, "settings": {"earliest": "-7d", "latest": "now"},
                     "jobs": [{"requested_at": "2026-12-03T08:38:40Z", "status": "succeeded", "totals": {"pairs": 32, "indexes_eligible": 14, "missing": 2}, "errors": []},
                              {"requested_at": "2026-12-02T08:38:40Z", "status": "succeeded", "totals": {"pairs": 31, "indexes_eligible": 14, "missing": 3}, "errors": []}]}
    if path == "readiness/recommendations":
        return 200, recommendation()
    if path == "readiness/summary":
        return 200, readiness_summary()
    if path == "readiness":
        items = readiness_items()
        if params.get("state"):
            items = [i for i in items if i["state"] == params["state"]]
        return 200, {"total": len(items), "offset": 0, "count": len(items), "has_more": False, "items": items}
    if path == "usecase":
        uc = usecase(params.get("id", ""))
        if seed.get("deployment"):
            uc["deployment"] = deployment_view(seed["deployment"], role, uc)
        elif "ucm_deploy" not in ROLES[role][1] and uc.get("deployment"):
            uc["deployment"]["allowed_actions"] = []
        return 200, uc
    if path == "inventory":
        rows = inventory_pairs()
        return 200, {"items": rows, "total": len(rows), "offset": 0, "count": len(rows), "has_more": False}
    if path == "inventory/coverage":
        return 200, {"sourcetype": {"wanted": 58, "found": 21, "missing": 37, "missing_values": ["cisco:asa", "pan:traffic", "aws:cloudwatch", "o365:management:activity"]},
                     "index": {"wanted": 14, "found": 9, "missing": 5, "missing_values": ["network", "firewall", "proxy"]},
                     "datamodel": {"wanted": 11, "found": 6, "missing": 5, "missing_values": ["Network_Traffic", "Web"]},
                     "addon": {"wanted": 9, "found": 4, "missing": 5, "missing_values": ["Splunk_TA_cisco-asa"]}}
    if path == "environment/health":
        return 200, {"discovered": True, "discovery_at": "2026-12-03T08:39:50Z", "cim": {"installed": True, "version": "6.1.0", "accelerated": 3, "models": 24},
                     "datamodels": {"items": [{"name": "Authentication", "app": "Splunk_SA_CIM", "accelerated": True, "summary_state": "summary_built", "acceleration_earliest": "-7d"},
                                              {"name": "Network_Traffic", "app": "Splunk_SA_CIM", "accelerated": True, "summary_state": "summary_not_built", "acceleration_earliest": "-7d"},
                                              {"name": "Endpoint", "app": "Splunk_SA_CIM", "accelerated": False, "summary_state": "not_accelerated"}], "total": 3},
                     "cim_index_macros": {"total": 2, "items": [{"name": "cim_Authentication_indexes", "definition": "index=wineventlog OR index=linux", "constrained": True},
                                                                {"name": "cim_Network_Traffic_indexes", "definition": "", "constrained": False}]},
                     "indexes_without_data": {"total": 2, "items": [{"name": "network", "max_time": ""}, {"name": "proxy", "max_time": ""}]},
                     "freshness": {"enabled": True, "days": 30, "stale_from_start": {"total": 1, "items": [{"index": "main", "sourcetype": "access_combined", "volume_30d": 812, "age_seconds": 864000}]},
                                   "future_dated": {"total": 0, "items": []}},
                     "unmapped_sourcetypes": {"total": 2, "items": ["vmstat", "df"]}}
    if path == "mappings":
        return 200, {"items": [{"kind": "sourcetype", "value": "WinEventLog:Security", "canonical_value": "XmlWinEventLog:Security", "origin": "builtin", "confidence": "high", "catalogue_uses": 14},
                               {"kind": "sourcetype", "value": "fw_deny", "canonical_value": "cisco:asa", "origin": "local", "confidence": "high", "catalogue_uses": 38}]}
    if path == "external":
        return 200, {"counts": {"proposed": 2, "accepted": 1, "rejected": 0}, "has_more": False, "items": [
            {"_key": "xm_" + "a" * 40, "app": "SplunkEnterpriseSecuritySuite", "name": "ESCU - Windows Scheduled Task Via Cmd - Rule", "enabled": True, "status": "active",
             "state": "proposed", "content_key": "", "candidates": [{"content_key": "escu_ESCU-0042", "content_id": "escu:ESCU-0042", "title": "Windows scheduled task created through the command line", "basis": "spl_hash"}]},
            {"_key": "xm_" + "b" * 40, "app": "search", "name": "Failed logins per source", "enabled": True, "status": "active", "state": "proposed", "content_key": "",
             "candidates": [{"content_key": "fenre_UC-1.1.8", "content_id": "fenre:UC-1.1.8", "title": "Linux SSH failed logins from one source", "basis": "title"}]}]}
    if path == "providers":
        return 200, {"default": "fenre", "providers": PROVIDERS}
    if path == "sync":
        provider = params.get("provider", "fenre")
        info = [x for x in PROVIDERS if x["id"] == provider][0]
        return 200, {"provider": provider, "provider_info": info, "remote_sync_enabled": True, "configured_ref": "main", "allowed_refs": [],
                     "provider_state": {"last_success_at": "2026-12-01T08:00:00Z", "last_good_version": "8.28.0"} if provider == "fenre" else {},
                     "jobs": [{"job_id": "j1", "provider": "fenre", "source": "manual", "status": "succeeded", "requested_at": "2026-12-01T07:59:10Z",
                               "requested_by": "content_manager", "provider_version": "8.28.0", "source_ref": "commit:4f2c9a1", "totals": {"added": 231, "updated": 0, "unchanged": 0}}]}
    if path == "audit":
        if params.get("prefix") == "refused.":
            return 200, {"events": [{"time_iso": "2026-12-03T07:15:02Z", "actor": "viewer", "action": "refused.catalog/sync", "object_id": "fenre",
                                     "outcome": "refused", "details": {"code": "forbidden", "message": "Needs the ucm_manage_content capability."}}]}
        return 200, {"events": [
            {"time_iso": "2026-12-03T08:41:12Z", "actor": "worker", "action": "content.reindex", "object_id": "catalogue", "outcome": "succeeded"},
            {"time_iso": "2026-12-01T08:00:09Z", "actor": "content_manager", "action": "content.sync.import", "object_id": "fenre", "outcome": "succeeded"},
            {"time_iso": "2026-11-30T16:20:44Z", "actor": "content_manager", "action": "content.category.select", "object_id": "fenre_cat-09", "outcome": "succeeded"}]}
    if path == "catalog/reindex":
        return 200, {"job": None, "summary": {"computed_at": "2026-12-03T08:00:00Z"}}
    if path == "custom":
        return 200, {"items": [
            {"content_id": "custom:UC-mine-1", "title": "Failed logins on the wineventlog index", "criticality": "high",
             "provider_status": "active", "readiness": {"state": "ready", "score": 95}},
            {"content_id": "custom:UC-old", "title": "Old retired search", "criticality": "low",
             "provider_status": "withdrawn", "readiness": None}], "total": 2}
    if path == "dashboards":
        return 200, {"templates": [
            {"id": "domain_overview", "title": "Domain overview", "description": "Readiness, deployments and MITRE coverage for one monitoring domain.",
             "params": [{"name": "domain", "required": True, "choices": ["security", "infrastructure", "network", "endpoint", "identity", "cloud"]}]},
            {"id": "readiness_overview", "title": "Readiness overview", "description": "Readiness states and the most common unmet requirements.", "params": []}],
            "dashboards": [{"name": "ucm_gen_domain_overview_security", "label": "Domain overview: security", "template": "domain_overview", "params": {"domain": "security"},
                            "updated_at": "2026-12-02T10:11:00Z", "updated_by": "operator"}]}
    if path == "deployments":
        return 200, deployments_payload()
    if path == "operations":
        return 200, {"available": True, "items": [{"content_id": "fenre:UC-9.1.1", "health": "healthy", "runs": 96, "advisories": []}]}
    if path == "settings":
        return 200, settings_payload()
    if path == "frameworks":
        return 200, frameworks_payload()
    if path == "frameworks/matrix":
        return 200, matrix_payload()
    if path == "frameworks/catalogue":
        return 200, catalogue_payload()
    print("   no mock for %s %s" % (method, path))
    return 404, {"error": {"message": "The screenshot harness has no mock for %s %s" % (method, path), "code": "no_mock"}}


PROVIDERS = [
    {"id": "fenre", "label": "Fenre use cases", "license": "MIT", "license_url": "https://opensource.org/license/mit", "copyright": "Copyright (c) Fenre",
     "source_url": "https://github.com/fenre/splunk-monitoring-use-cases", "unit": "commit", "ref_hint": "Allowed branch or tag"},
    {"id": "escu", "label": "Splunk ESCU (security_content)", "license": "Apache-2.0", "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
     "copyright": "Copyright Splunk Inc.", "source_url": "https://github.com/splunk/security_content", "unit": "release",
     "ref_hint": "Release tag such as v6.11.1 (default: the latest release)",
     "release_note": "Downloads the DA-ESS-ContentUpdate release package from GitHub. The detections are Splunk's, under the Apache License 2.0. SUNavigator is independent and not endorsed by Splunk."},
    {"id": "sigma", "label": "Sigma rules (SigmaHQ)", "license": "Detection Rule License 1.1", "license_url": "https://github.com/SigmaHQ/Detection-Rule-License",
     "copyright": "Copyright the Sigma rule authors, named in each rule", "source_url": "https://github.com/SigmaHQ/sigma", "unit": "release",
     "ref_hint": "Release tag such as r2026-07-01 (default: the latest release)",
     "release_note": "Downloads the Sigma rule pack attached to a SigmaHQ/sigma release. The rules belong to their authors, under the Detection Rule License 1.1."}]


def deployments_payload():
    def row(cid, title, crit, state, live, rev, dep, by, name):
        return {"content_id": cid, "title": title, "criticality": crit, "state": state, "live": {"status": live, "drift": []}, "revision": rev,
                "deployed_revision": dep, "updated_at": "2026-12-02T10:00:00Z", "updated_by": by, "last_error": "", "saved_search": {"name": name},
                "notify": [], "outcome": None, "override_status": None, "enable_request_active": False}
    items = [row("fenre:UC-9.1.1", "Brute-force login detection (Windows)", "critical", "deployed", "enabled", 1, 1, "operator", "UCM - fenre:UC-9.1.1"),
             row("fenre:UC-1.1.8", "Linux SSH failed logins from one source", "high", "deployed", "disabled", 1, 1, "operator2", "UCM - fenre:UC-1.1.8"),
             row("fenre:UC-9.2.4", "Disabled account used to sign in", "high", "pending_approval", "absent", 1, None, "operator", ""),
             row("fenre:UC-5.2.3", "Firewall deny spikes by destination port", "medium", "draft", "absent", 1, None, "operator", "")]
    return {"items": items, "has_more": False, "offset": 0, "self_approval": False,
            "summary": {"total": 4, "by_state": {"deployed": 2, "pending_approval": 1, "draft": 1}, "by_live": {"enabled": 1, "disabled": 1}, "drifted": 0,
                        "pipeline": {"draft": 1, "pending_approval": 1, "approved": 0, "deployed": 2, "enabled": 1, "needs_tuning": 0, "waiting_on_data": 0,
                                     "override_expired": 0, "failed": 0, "drifted": 0}}}


def settings_payload():
    def setting(i, label, help_, group, tier, value, default, kind="int", unit="", **extra):
        out = {"id": i, "stanza": i.split(".")[0], "key": i.split(".")[1], "kind": kind, "label": label, "help": help_, "group": group, "tier": tier,
               "value": value, "default": default, "changed": value != default, "problem": "", "unit": unit}
        out.update(extra)
        return out
    return {"groups": [{"id": "approvals", "title": "Approvals and four-eyes", "description": "Who may approve and enable a deployment."},
                       {"id": "readiness", "title": "Readiness", "description": "When an assessment is stale and what counts as ready."}],
            "settings": [
                setting("deployment.allow_self_approval", "Allow self-approval", "The person who drafted a deployment may approve it.", "approvals", "governance",
                        "false", "false", "bool", confirm_with="deployment.allow_self_approval"),
                setting("deployment.require_approval", "Require approval", "A deployment needs an approval before it is written.", "approvals", "governance", "true", "true", "bool"),
                setting("readiness.stale_hours", "Assessment is stale after", "How old an assessment may be before the page calls it stale.", "readiness", "operational",
                        "24", "24", unit="hours", min=1, max=2160),
                setting("readiness.ready_threshold", "Ready from a score of", "Score at or above this is Ready.", "readiness", "operational", "80", "80", min=1, max=100)],
            "excluded": [{"what": "GitHub token", "why": "It is stored in the credential store, not in settings."}], "self_approval": False, "recent": [], "min_reason": 10}


def frameworks_payload():
    return {"use_cases": 268, "definitions": [
        {"framework_id": "mitre_attack_enterprise", "name": "MITRE ATT&CK Enterprise", "version": "18.1", "active": True, "kind": "attack"},
        {"framework_id": "nist_800_53", "name": "NIST SP 800-53 Rev. 5", "version": "5.1.1", "version_label": "Rev. 5.1.1", "active": True, "kind": "controls"}],
        "coverage": [{"framework": "regulation:gdpr", "kind": "regulation", "controls": 24, "counts": {"catalogue": 44, "ready": 22, "deployed": 3, "enabled": 1}},
                     {"framework": "regulation:nis2", "kind": "regulation", "controls": 17, "counts": {"catalogue": 31, "ready": 14, "deployed": 2, "enabled": 1}},
                     {"framework": "regulation:pci-dss", "kind": "regulation", "controls": 29, "counts": {"catalogue": 38, "ready": 16, "deployed": 2, "enabled": 1}}]}


def cell(i, name, level, grade, basis, counts):
    c = {"catalogue": 0, "ready": 0, "deployed": 0, "enabled": 0, "operational": 0}
    c.update(counts)
    return {"id": i, "name": name, "level": level, "grade": grade, "basis": basis, "direct": 1 if level else 0, "via_sub": 0, "subs": [], "counts": c}


def matrix_payload():
    tactics = [
        {"id": "TA0001", "name": "Initial Access", "covered": 3, "techniques": [
            cell("T1078", "Valid Accounts", "enabled", 0.9, "direct", {"catalogue": 5, "ready": 3, "deployed": 1, "enabled": 1}),
            cell("T1190", "Exploit Public-Facing Application", "catalogue", 0.0, "direct", {"catalogue": 2}),
            cell("T1566", "Phishing", "ready", 0.25, "direct", {"catalogue": 3, "ready": 1}),
            cell("T1133", "External Remote Services", None, 0.0, "", {})]},
        {"id": "TA0006", "name": "Credential Access", "covered": 3, "techniques": [
            cell("T1110", "Brute Force", "enabled", 0.9, "direct", {"catalogue": 6, "ready": 4, "deployed": 1, "enabled": 1}),
            cell("T1003", "OS Credential Dumping", "ready", 0.25, "direct", {"catalogue": 4, "ready": 2}),
            cell("T1555", "Credentials from Password Stores", "catalogue", 0.0, "direct", {"catalogue": 1}),
            cell("T1552", "Unsecured Credentials", None, 0.0, "", {})]},
        {"id": "TA0003", "name": "Persistence", "covered": 2, "techniques": [
            cell("T1053", "Scheduled Task/Job", "deployed", 0.5, "direct", {"catalogue": 4, "ready": 2, "deployed": 1}),
            cell("T1136", "Create Account", "ready", 0.25, "direct", {"catalogue": 2, "ready": 1}),
            cell("T1547", "Boot or Logon Autostart Execution", None, 0.0, "", {})]}]
    return {"framework_id": "mitre_attack_enterprise", "version": "18.1", "name": "MITRE ATT&CK Enterprise", "domain": "enterprise", "attribution": "MITRE ATT&CK is a registered trademark of The MITRE Corporation.",
            "levels": ["catalogue", "ready", "deployed", "enabled"],
            "totals": {"techniques": 10, "covered": {"catalogue": 7, "ready": 5, "deployed": 3, "enabled": 2, "operational": 0}, "grade_avg": 0.29},
            "tactics": tactics, "remapped": [], "unresolved": [],
            "gaps": {"counts": {"data_ready": 2, "content_no_data": 2, "no_content": 3}, "truncated": False,
                     "data_ready": [{"id": "T1566", "name": "Phishing", "tactics": ["Initial Access"], "level": "ready", "grade": 0.25, "catalogue": 3, "ready": 1},
                                    {"id": "T1003", "name": "OS Credential Dumping", "tactics": ["Credential Access"], "level": "ready", "grade": 0.25, "catalogue": 4, "ready": 2}],
                     "content_no_data": [{"id": "T1190", "name": "Exploit Public-Facing Application", "tactics": ["Initial Access"], "level": "catalogue", "grade": 0, "catalogue": 2, "ready": 0},
                                         {"id": "T1555", "name": "Credentials from Password Stores", "tactics": ["Credential Access"], "level": "catalogue", "grade": 0, "catalogue": 1, "ready": 0}],
                     "no_content": [{"id": "T1133", "name": "External Remote Services", "tactics": ["Initial Access"], "level": None, "grade": 0, "catalogue": 0, "ready": 0},
                                    {"id": "T1552", "name": "Unsecured Credentials", "tactics": ["Credential Access"], "level": None, "grade": 0, "catalogue": 0, "ready": 0},
                                    {"id": "T1547", "name": "Boot or Logon Autostart Execution", "tactics": ["Persistence"], "level": None, "grade": 0, "catalogue": 0, "ready": 0}]}}


def catalogue_payload():
    def ctrl(i, title, kind, parent, mapped, level, below=None, use_cases=None):
        return {"id": i, "title": title, "kind": kind, "parent": parent, "mapped": mapped, "level": level, "withdrawn": False, "clauses": [i] if mapped else [],
                "below": below or {"controls": 0, "mapped": 0, "ready": 0}, "use_cases": use_cases or [], "counts": {"catalogue": len(use_cases or [])},
                "gap": mapped is False}
    controls = [
        ctrl("AC", "Access Control", "family", None, False, None, {"controls": 3, "mapped": 2, "ready": 2}),
        ctrl("AC-2", "Account Management", "control", "AC", True, "ready", None, ["fenre:UC-9.1.1", "fenre:UC-9.2.4"]),
        ctrl("AC-7", "Unsuccessful Logon Attempts", "control", "AC", True, "enabled", None, ["fenre:UC-9.1.1"]),
        ctrl("AC-17", "Remote Access", "control", "AC", False, None, None, []),
        ctrl("SI", "System and Information Integrity", "family", None, False, None, {"controls": 2, "mapped": 1, "ready": 1}),
        ctrl("SI-4", "System Monitoring", "control", "SI", True, "ready", None, ["fenre:UC-22.50.46"]),
        ctrl("SI-7", "Software, Firmware, and Information Integrity", "control", "SI", False, None, None, [])]
    return {"regulation_ids": ["nist-800-53"], "totals": {"controls": 5, "mapped": 3, "unmapped": 2, "ready": 3, "deployed": 1, "enabled": 1, "withdrawn": 0},
            "catalogue": {"name": "NIST SP 800-53 Rev. 5", "version_label": "Rev. 5.1.1", "attribution": "Control identifiers and titles from public NIST content.", "source": "", "modified": ""},
            "controls": controls, "unmatched_count": 0, "unmatched": []}


def deployment_view(state, role, uc):
    """The deployment block of a use case page, produced by the real DeploymentService over an in-memory store.

    The service runs the real workflow (the same code the unit tests drive) with the unit tests' fake saved-search store and
    fake parser, so the states, the history and the list of allowed actions are the ones the app computes. The use case
    itself is a different record, so the identifiers are swapped afterwards.
    """
    tests = os.path.join(ROOT, "tests")
    if tests not in sys.path:
        sys.path.insert(0, tests)
    from unit import test_deployment as TD  # noqa: E402
    svc, store, saved = TD.service()
    uid = TD.UC
    svc.save_draft("operator", uid, {"cron": "*/15 * * * *", "severity": "high", "notes": "First deployment, alert on any hit"})
    order = ["draft", "pending_approval", "approved", "deployed", "enabled"]
    step = order.index(state)
    if step >= 1:
        svc.submit("operator", uid)
    if step >= 2:
        svc.approve("operator2", uid, "Reviewed the SPL and the schedule")
    if step >= 3:
        svc.deploy("operator2", uid)
    if step >= 4:
        svc.enable("operator", uid)
    doc = svc._decorate(svc.get(uid))
    text = json.dumps(doc)
    for old, new in ((uid, uc["content_id"]), (TD.UC.replace(":", "_"), uc["key"]), ("9.1.1", uc["content_id"].split("UC-")[-1])):
        text = text.replace(old, new)
    doc = json.loads(text)
    user, caps = ROLES[role]
    return {"deployment": doc, "allowed_actions": svc.allowed_actions(svc.get(uid), user, caps), "scheduler_access": None,
            "settings": {"require_approval": True, "allow_self_approval": False, "enable_second_person": False, "override_second_person": False,
                         "enable_request_hours": 24, "override_days": 14, "override_expiry_action": "disable", "block_enable_states": ["blocked"],
                         "defaults": svc.settings.defaults(), "actions": svc.settings.actions.public()}}
