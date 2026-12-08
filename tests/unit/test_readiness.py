import datetime
import os
import re
import unittest

import helpers  # noqa: F401

from splunk_ucm.api.app import CAP_RUN_DISCOVERY
from splunk_ucm.audit import AuditService
from splunk_ucm.config import AppConfig
from splunk_ucm.discovery.service import DiscoveryService, new_job as new_djob
from splunk_ucm.errors import ValidationError
from splunk_ucm.readiness.evaluators import (MET, NOT_MET, PARTIAL, STATUSES, UNKNOWN, UNVERIFIED,
                                             EvaluationSettings, evaluate)
from splunk_ucm.readiness.query import ReadinessFilter, ReadinessQueryService
from splunk_ucm.readiness.scoring import STATES, ScoringSettings, score
from splunk_ucm.readiness.service import ReadinessService, ReadinessSettings, new_job
from splunk_ucm.readiness.snapshot import EnvironmentSnapshot
from splunk_ucm.readiness.principal import (PRINCIPAL_OK, PRINCIPAL_UNREADABLE, SCHEDULER_GRANTS_KEY,
                                            PrincipalAccess)
from splunk_ucm.readiness.worker import ReadinessWorker
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.kvstore import InMemoryStore
from unit.test_api_worker import call, make_ctx
from unit.test_discovery import APPS, INDEXES, MODELS, ROWS, FakeInventory, FakeSearch, loaded_catalog

SETTINGS = EvaluationSettings(stale_hours=24)


def snap(sources=(), mappings=(), state=None):
    return EnvironmentSnapshot(list(sources), list(mappings),
                               state or {"last_completed_at": "2026-11-20T09:00:00Z", "splunk_version": "10.2.9",
                                         "earliest": "-7d", "latest": "now"})


def pair(index, st, count=10, age=60, status="active"):
    return {"kind": "pair", "index": index, "sourcetype": st, "window_count": count,
            "age_seconds": age, "status": status}


def req(type_, value, level="required", confidence="high", **attrs):
    return {"req_id": "%s:%s" % (type_, value), "type": type_, "value": value, "level": level,
            "source": "provider_structured", "confidence": confidence, "attributes": attrs}


class EvaluatorTest(unittest.TestCase):
    def test_sourcetype_present_stale_missing_and_wildcard(self):
        s = snap([pair("win", "WinEventLog:Security", age=120),
                  pair("fw", "pan:traffic", age=3 * 86400),
                  pair("old", "cisco:asa", status="missing")])
        self.assertEqual(evaluate(req("sourcetype", "wineventlog:security"), s, SETTINGS)["status"], MET)
        self.assertEqual(evaluate(req("sourcetype", "pan:traffic"), s, SETTINGS)["code"], "stale")
        self.assertEqual(evaluate(req("sourcetype", "pan:traffic"), s, SETTINGS)["status"], PARTIAL)
        self.assertEqual(evaluate(req("sourcetype", "cisco:asa"), s, SETTINGS)["code"], "no_longer_seen")
        self.assertEqual(evaluate(req("sourcetype", "nope"), s, SETTINGS)["code"], "not_found")
        self.assertEqual(evaluate(req("sourcetype", "WinEventLog:*"), s, SETTINGS)["status"], MET)

    def test_sourcetype_via_local_mapping(self):
        s = snap([pair("win", "my:winsec")],
                 [{"kind": "sourcetype", "value": "my:winsec", "canonical_value": "WinEventLog:Security",
                   "origin": "local", "confidence": "high"}])
        out = evaluate(req("sourcetype", "WinEventLog:Security"), s, SETTINGS)
        self.assertEqual(out["status"], MET)
        self.assertEqual(out["via_mapping"]["origin"], "local")

    def test_datamodel_and_acceleration(self):
        s = snap([{"kind": "datamodel", "name": "Authentication", "status": "active", "accelerated": False}])
        self.assertEqual(evaluate(req("cim_model", "Authentication"), s, SETTINGS)["status"], MET)
        self.assertEqual(evaluate(req("datamodel_acceleration", "Authentication"), s, SETTINGS)["code"],
                         "not_accelerated")
        self.assertEqual(evaluate(req("cim_model", "Network_Traffic"), s, SETTINGS)["status"], NOT_MET)

    def test_addon_by_label_splunkbase_id_and_min_version(self):
        s = snap([{"kind": "app", "name": "Splunk_TA_nix", "label": "Splunk Add-on for Unix and Linux",
                   "version": "9.0.0", "status": "active"}])
        by_label = evaluate(req("addon", "Splunk Add-on for Unix and Linux"), s, SETTINGS)
        self.assertEqual(by_label["status"], MET)
        by_id = evaluate(req("addon", "Unix TA", splunkbase_id=833), s, SETTINGS)
        self.assertEqual(by_id["status"], MET)
        old = evaluate(req("addon", "Unix TA", splunkbase_id=833, min_version="10.2.0"), s, SETTINGS)
        self.assertEqual(old["code"], "version_below_minimum")
        self.assertEqual(evaluate(req("addon", "Other TA"), s, SETTINGS)["status"], NOT_MET)

    def test_addon_by_package_id_and_verified_splunkbase_map(self):
        s = snap([{"kind": "app", "name": "aws_renamed", "label": "AWS", "package_id": "Splunk_TA_aws",
                   "version": "7.0.0", "status": "active"},
                  {"kind": "app", "name": "docker_simple", "label": "Docker Simple", "status": "active"}])
        out = evaluate(req("addon", "Splunk Add-on for AWS", splunkbase_id=1876), s, SETTINGS)
        self.assertEqual((out["status"], out["observed"][0]["matched_by"]), (MET, "splunkbase_id"))
        self.assertEqual(evaluate(req("addon", "Splunk_TA_aws"), s, SETTINGS)["status"], MET)
        # Upstream records cite 4467 for Kubernetes; Splunkbase 4467 is Docker Simple.
        wrong = evaluate(req("addon", "Splunk Connect for Kubernetes", splunkbase_id=4467), s, SETTINGS)
        self.assertEqual(wrong["status"], NOT_MET)
        self.assertEqual(evaluate(req("addon", "x", splunkbase_id=True), s, SETTINGS)["status"], NOT_MET)

    def test_splunkbase_map_shape(self):
        from splunk_ucm.discovery.apps import SPLUNKBASE_APPS, package_id
        for sb, (pkg, title) in SPLUNKBASE_APPS.items():
            self.assertTrue(isinstance(sb, int) and pkg and title, sb)
            self.assertEqual(package_id("https://apps.splunk.com/apps/id/" + pkg), pkg)
        self.assertFalse({4413, 4467, 4800, 5018, 5680} & set(SPLUNKBASE_APPS))
        self.assertEqual(package_id("https://evil.example/apps/id/../x"), "")

    def test_product_alias(self):
        s = snap([{"kind": "app", "name": "SplunkEnterpriseSecuritySuite", "label": "Enterprise Security",
                   "status": "active"}])
        self.assertEqual(evaluate(req("product", "Splunk Enterprise Security"), s, SETTINGS)["status"], MET)

    def test_macro_and_lookup_sharing(self):
        s = snap([{"kind": "macro", "name": "sec_idx", "app": "TA", "sharing": "global", "status": "active"},
                  {"kind": "macro", "name": "local_only", "app": "search", "sharing": "app", "status": "active"},
                  {"kind": "lookup", "name": "assets.csv", "app": "x", "sharing": "global", "status": "active"}])
        self.assertEqual(evaluate(req("macro", "sec_idx"), s, SETTINGS)["status"], MET)
        self.assertEqual(evaluate(req("macro", "local_only"), s, SETTINGS)["code"], "app_scoped")
        self.assertEqual(evaluate(req("macro", "missing(2)"), s, SETTINGS)["status"], NOT_MET)
        self.assertEqual(evaluate(req("lookup", "assets"), s, SETTINGS)["status"], MET)

    def test_version(self):
        s = snap()
        self.assertEqual(evaluate(req("version", "9.2+,Cloud"), s, SETTINGS)["status"], MET)
        self.assertEqual(evaluate(req("version", "10.x"), s, SETTINGS)["status"], MET)
        self.assertEqual(evaluate(req("version", "9.1"), s, SETTINGS)["status"], NOT_MET)
        self.assertEqual(evaluate(req("version", "Cloud"), s, SETTINGS)["status"], UNKNOWN)

    def test_unverifiable_types_and_spl(self):
        s = snap()
        self.assertEqual(evaluate(req("field", "user"), s, SETTINGS)["status"], UNVERIFIED)
        self.assertEqual(evaluate(req("spl_validity", "missing", level="critical"), s, SETTINGS)["status"],
                         NOT_MET)


def scored(status, level="required", confidence="high", code="x"):
    return {"req_id": level + status, "type": "sourcetype", "value": "v", "level": level,
            "confidence": confidence, "status": status, "code": code}


class ScoringTest(unittest.TestCase):
    S = ScoringSettings(ready_threshold=90, partial_threshold=50, min_coverage=0.5)

    def test_critical_veto_overrides_score(self):
        results = [scored(MET)] * 10 + [scored(NOT_MET, level="critical")]
        out = score(results, self.S)
        self.assertEqual(out["state"], "blocked")
        self.assertEqual(len(out["blockers"]), 1)

    def test_ready_partial_not_ready(self):
        self.assertEqual(score([scored(MET), scored(MET)], self.S)["state"], "ready")
        self.assertEqual(score([scored(MET), scored(PARTIAL)], self.S)["state"], "partially_ready")
        self.assertEqual(score([scored(MET), scored(NOT_MET), scored(NOT_MET)], self.S)["state"], "not_ready")

    def test_required_gap_prevents_ready_even_with_high_score(self):
        results = [scored(MET)] * 30 + [scored(NOT_MET)]
        out = score(results, self.S)
        self.assertGreaterEqual(out["score"], 90)
        self.assertEqual(out["state"], "partially_ready")

    def test_unverified_excluded_and_unknown_lowers_coverage(self):
        out = score([scored(MET), scored(UNVERIFIED)], self.S)
        self.assertEqual((out["score"], out["unverified"]), (100, 1))
        out = score([scored(MET), scored(UNKNOWN), scored(UNKNOWN)], self.S)
        self.assertEqual(out["state"], "insufficient_evidence")
        out = score([scored(UNVERIFIED), scored(MET, level="informational")], self.S)
        self.assertIsNone(out["score"])
        self.assertEqual(out["state"], "insufficient_evidence")

    def test_confidence_weights(self):
        out = score([scored(MET, confidence="high"), scored(NOT_MET, level="recommended", confidence="low")], self.S)
        self.assertEqual(out["score"], 80)


class SourcetypeGroupTest(unittest.TestCase):
    S = ScoringTest.S
    ENV = snap([pair("itsm", "snow:incident")])

    def assess(self, spl):
        from splunk_ucm.readiness.service import ReadinessSettings, assess_use_case
        from unit.test_normalizer import FenreNormalizerTest
        FenreNormalizerTest.setUpClass()
        uc = FenreNormalizerTest("test_deterministic").normalize("9.1.1", lambda r: r.update(spl=spl, requiredFields=[], splunkbaseApps=[],
                                                        cimModels=[], premiumApps=[]))
        doc = assess_use_case(uc, self.ENV, ReadinessSettings())
        return doc, {r["value"]: r for r in doc["results"] if r["type"] == "sourcetype"}

    def test_or_and_in_with_one_present_are_met(self):
        for spl in ("index=itsm (sourcetype=snow:incident OR sourcetype=snow:sc_req_item) | stats count",
                    'index=itsm sourcetype IN ("snow:incident", "snow:sc_req_item") | stats count'):
            doc, st = self.assess(spl)
            self.assertEqual(st["snow:sc_req_item"]["any_of"], ["snow:incident", "snow:sc_req_item"], spl)
            self.assertTrue(st["snow:sc_req_item"]["collapsed"])
            self.assertEqual((st["snow:sc_req_item"]["status"], st["snow:incident"]["status"]), (NOT_MET, MET))
            self.assertEqual(doc["gaps"], [], spl)

    def test_join_append_multisearch_stay_all_of(self):
        for spl in ("index=itsm sourcetype=snow:incident | join n [search index=x sourcetype=snow:sc_req_item]",
                    "index=itsm sourcetype=snow:incident | append [search index=x sourcetype=snow:sc_req_item]",
                    "| multisearch [search sourcetype=snow:incident] [search sourcetype=snow:sc_req_item]"):
            doc, st = self.assess(spl)
            self.assertNotIn("any_of", st["snow:sc_req_item"], spl)
            self.assertEqual([g["value"] for g in doc["gaps"]], ["snow:sc_req_item"], spl)

    def test_group_with_no_member_present_is_one_gap(self):
        doc, st = self.assess("index=ot (sourcetype=modbus:traffic OR sourcetype=dnp3:traffic) | stats count")
        self.assertEqual([g["value"] for g in doc["gaps"]], ["any of modbus:traffic, dnp3:traffic"])

    def test_alternative_to_a_sole_sourcetype_is_recommended(self):
        doc, st = self.assess("index=a sourcetype=snow:incident OR sourcetype=x:y "
                              "| append [search sourcetype=snow:incident]")
        self.assertEqual((st["x:y"]["level"], st["snow:incident"]["level"]), ("recommended", "required"))
        self.assertNotIn("any_of", st["x:y"])

    def test_unverified_member_beats_missing_one(self):
        results = [dict(scored(NOT_MET), req_id="a", value="a", any_of=["a", "b"]),
                   dict(scored(UNVERIFIED), req_id="b", value="b", any_of=["a", "b"])]
        out = score(results, self.S)
        self.assertEqual(out["gaps"], [])
        self.assertTrue(results[0]["collapsed"])


def model_result(populated=None, reason="", level="required", confidence="high", name="Authentication", any_of=None):
    """A cim_model result from the real evaluator. populated None means the model is not installed (D-097)."""
    sources = []
    if populated is not None:
        doc = {"kind": "datamodel", "status": "active", "name": name, "app": "Splunk_SA_CIM", "accelerated": False,
               "populated": populated, "populated_window": "-24h", "populated_count": 0 if populated == "no" else 5}
        if populated == "unverified":
            doc["populated_reason"] = reason or "check_disabled"
        sources.append(doc)
    r = evaluate(req("cim_model", name, level=level, confidence=confidence), snap(sources), SETTINGS)
    out = dict(r, req_id="cim_model:" + name, type="cim_model", value=name, level=level, confidence=confidence)
    if any_of:
        out["any_of"] = list(any_of)
    return out


class EmptyModelScoringTest(unittest.TestCase):
    """D-097: an installed model with no events caps the state below ready; every other model state is unchanged."""
    S = ScoringTest.S

    def met(self, n=30):
        return [scored(MET) for _ in range(n)]

    def test_empty_model_caps_at_partial_even_with_a_high_score(self):
        out = score(self.met() + [model_result(populated="no")], self.S)
        self.assertGreaterEqual(out["score"], 90)
        self.assertEqual(out["state"], "partially_ready")
        self.assertEqual(out["gaps"], [])
        self.assertEqual(out["blockers"], [])

    def test_empty_model_never_makes_the_state_ready_at_any_level_or_size(self):
        for level in ("critical", "required", "recommended", "informational"):
            for confidence in ("high", "medium", "low"):
                for n in (0, 1, 5, 30):
                    out = score(self.met(n) + [model_result(populated="no", level=level, confidence=confidence)], self.S)
                    self.assertNotEqual(out["state"], "ready", (level, confidence, n))
                    self.assertIn(out["state"], ("partially_ready", "not_ready", "insufficient_evidence"),
                                  (level, confidence, n))

    def test_critical_empty_model_is_partial_not_a_blocker(self):
        out = score(self.met() + [model_result(populated="no", level="critical")], self.S)
        self.assertEqual((out["state"], out["blockers"]), ("partially_ready", []))

    def test_unverified_model_stays_neutral(self):
        out = score(self.met() + [model_result(populated="unverified", reason="timeout")], self.S)
        self.assertEqual((out["state"], out["score"]), ("ready", 100))
        self.assertEqual(out["counts"]["met"], 31)

    def test_missing_model_is_not_met_as_before(self):
        out = score(self.met() + [model_result()], self.S)
        self.assertEqual(out["state"], "partially_ready")
        self.assertEqual([(g["type"], g["code"]) for g in out["gaps"]], [("cim_model", "model_missing")])

    def test_populated_yes_or_check_switched_off_is_met_and_can_be_ready(self):
        for extra in ({"populated": "yes"}, {"populated": "unverified", "reason": "check_disabled"}):
            out = score(self.met() + [model_result(**extra)], self.S)
            self.assertEqual(out["state"], "ready", extra)

    def test_empty_model_in_an_any_of_group_with_a_met_alternative_does_not_cap(self):
        group = ["Authentication", "Endpoint"]
        empty = model_result(populated="no", name="Authentication", any_of=group)
        met_alt = model_result(populated="yes", name="Endpoint", any_of=group)
        missing_alt = model_result(name="Endpoint", any_of=group)
        self.assertEqual(score(self.met() + [dict(empty), dict(met_alt)], self.S)["state"], "ready")
        self.assertEqual(score(self.met() + [dict(empty), dict(missing_alt)], self.S)["state"], "partially_ready")


def discovered_store():
    store = loaded_catalog()
    inv = FakeInventory(INDEXES, APPS, MODELS)
    inv.list_knowledge_objects = lambda: []
    inv.server_version = lambda: "10.2.9"
    DiscoveryService(store, AuditService(store), inv, FakeSearch(ROWS),
                     now_epoch=lambda: 1795163600).run(new_djob("alice"))
    return store


class ReadinessServiceTest(unittest.TestCase):
    def test_requires_discovery(self):
        svc = ReadinessService(loaded_catalog(), AuditService(InMemoryStore()))
        with self.assertRaises(ValidationError):
            svc.enqueue(new_job("a"))
        with self.assertRaises(ValidationError):
            svc.assess_one("fenre:UC-9.1.1", "a")

    def test_full_job_persists_and_queries(self):
        store = discovered_store()
        svc = ReadinessService(store, AuditService(store))
        job = svc.run(new_job("alice"))
        self.assertEqual(job["status"], "succeeded")
        self.assertEqual(job["totals"]["assessed"], store.count(C.CATALOG, {"provider_status": "active"}))
        doc = svc.get("fenre:UC-9.1.1")
        self.assertEqual(doc["state"], "ready")
        self.assertFalse(doc["stale"])
        self.assertTrue(all("status" in r and "code" in r for r in doc["results"]))
        page = ReadinessQueryService(store).search(ReadinessFilter(states=["ready"]))
        self.assertIn("fenre_UC-9.1.1", [i["_key"] for i in page["items"]])
        self.assertNotIn("results", page["items"][0])
        summary = ReadinessQueryService(store).summary()
        self.assertEqual(summary["total"], job["totals"]["assessed"])
        with self.assertRaises(ValidationError):
            ReadinessQueryService(store).search(ReadinessFilter(states=["bogus"]))

    def test_uc_9_1_1_with_an_empty_model_is_partially_ready(self):
        # The lab case (0.17.1 run): UC-9.1.1 with an empty model scored above the ready threshold and was ready.
        # This fixture scores 80 with the model empty, below the default 90, so the threshold is lowered to 75 to
        # reproduce that case. Without the cap the state would be ready here.
        store = discovered_store()
        settings = ReadinessSettings(scoring=ScoringSettings(ready_threshold=75, partial_threshold=50, min_coverage=0.5))
        svc = ReadinessService(store, AuditService(store), settings)
        self.assertEqual(svc.run(new_job("alice"))["status"], "succeeded")
        model = next(d for d in store.query(C.ENVIRONMENT_SOURCES, {"kind": "datamodel"}) if d["name"] == "Authentication")

        def assess(populated):
            model.update(populated=populated, populated_window="-24h", populated_count=0 if populated == "no" else 9)
            store.upsert(C.ENVIRONMENT_SOURCES, model)
            return svc.assess_one("fenre:UC-9.1.1", "alice")

        installed = assess("yes")
        self.assertEqual(installed["state"], "ready")
        empty = assess("no")
        self.assertEqual(empty["state"], "partially_ready")
        cim = [r for r in empty["results"] if r["type"] == "cim_model"]
        self.assertEqual([(r["status"], r["code"], r["populated"]) for r in cim], [("partial", "model_empty", "no")])
        self.assertLess(empty["score"], installed["score"])

    def test_staleness_after_new_discovery(self):
        store = discovered_store()
        svc = ReadinessService(store, AuditService(store))
        svc.assess_one("fenre:UC-9.1.1", "alice")
        state = store.get(C.SYNC_STATE, "discovery::local")
        state["last_completed_at"] = "2099-01-01T00:00:00Z"
        store.upsert(C.SYNC_STATE, state)
        self.assertIn("newer_discovery", svc.get("fenre:UC-9.1.1")["stale_reasons"])

    def test_removed_use_cases_are_pruned(self):
        store = discovered_store()
        svc = ReadinessService(store, AuditService(store))
        svc.run(new_job("a"))
        cat = store.get(C.CATALOG, "fenre_UC-9.1.2")
        cat["provider_status"] = "withdrawn"
        store.upsert(C.CATALOG, cat)
        job = svc.run(new_job("a"))
        self.assertEqual(job["totals"]["removed"], 1)
        self.assertIsNone(store.get(C.READINESS, "fenre_UC-9.1.2"))


class ReadinessWorkerTest(unittest.TestCase):
    def test_auto_assess_once_per_discovery(self):
        store = discovered_store()
        worker = ReadinessWorker(store, AppConfig({}), lambda: True)
        self.assertEqual(worker.run_once()["action"], "ran")
        self.assertEqual(worker.run_once()["action"], "idle")
        state = store.get(C.SYNC_STATE, "discovery::local")
        state["last_completed_at"] = "2099-01-01T00:00:00Z"
        store.upsert(C.SYNC_STATE, state)
        self.assertEqual(worker.run_once()["action"], "ran")

    def test_disabled_and_no_discovery(self):
        self.assertEqual(ReadinessWorker(loaded_catalog(), AppConfig({}), lambda: True).run_once()["action"], "idle")
        cfg = AppConfig({"readiness": {"auto_assess": "false"}})
        self.assertEqual(ReadinessWorker(discovered_store(), cfg, lambda: True).run_once()["action"], "idle")
        self.assertEqual(ReadinessWorker(discovered_store(), AppConfig({}), lambda: False).run_once()["action"],
                         "skipped")

    def test_timeout_expiry(self):
        store = discovered_store()
        worker = ReadinessWorker(store, AppConfig({}), lambda: True,
                                 now=lambda: datetime.datetime(2099, 1, 1, tzinfo=datetime.timezone.utc))
        job = new_job("a")
        job.update({"status": "running", "started_at": "2026-01-01T00:00:00Z"})
        worker.service.save_job(job)
        self.assertEqual(worker.expire_stale(), 1)

    def _grants(self, allowed, filters=None):
        return PrincipalAccess("ucm_scheduler", PRINCIPAL_OK, "", ["ucm_scheduler"], list(allowed),
                               [], ["main"], filters or [])

    def test_scheduler_grant_change_queues_an_assessment(self):
        store = discovered_store()
        holder = [self._grants(["*"])]
        cfg = AppConfig({"deployment": {"scheduled_owner": "ucm_scheduler"},
                         "readiness": {"auto_assess": "false"}})
        worker = ReadinessWorker(store, cfg, lambda: True, principal_reader=lambda o: holder[0])
        self.assertIsNone(worker.maybe_reschedule_on_principal_change())
        doc = store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)
        self.assertTrue(doc["hash"])
        self.assertFalse(doc["reassessing"])
        self.assertIsNone(worker.maybe_reschedule_on_principal_change())
        holder[0] = self._grants(["main"])
        assessed = store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)["hash"]
        job = worker.maybe_reschedule_on_principal_change()
        self.assertEqual(job["source"], "scheduler_roles")
        doc = store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)
        self.assertTrue(doc["reassessing"])
        self.assertEqual(doc["hash"], assessed)

    def test_scheduler_reassessment_retries_after_a_failed_job(self):
        store = discovered_store()
        holder = [self._grants(["*"])]
        cfg = AppConfig({"deployment": {"scheduled_owner": "ucm_scheduler"},
                         "readiness": {"auto_assess": "false"}})
        worker = ReadinessWorker(store, cfg, lambda: True, principal_reader=lambda o: holder[0])
        worker.maybe_reschedule_on_principal_change()
        assessed = store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)["hash"]
        holder[0] = self._grants(["main"])
        self.assertIsNotNone(worker.maybe_reschedule_on_principal_change())
        original_run = worker.service._run

        def boom(_job):
            raise ValidationError("no")

        worker.service._run = boom
        result = worker.run_once()
        self.assertEqual(result["action"], "ran")
        self.assertEqual(result["status"], "failed")
        doc = store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)
        self.assertEqual(doc["hash"], assessed)
        self.assertTrue(doc["reassessing"])
        worker.service._run = original_run
        retry = worker.maybe_reschedule_on_principal_change()
        self.assertIsNotNone(retry)
        result = worker.run_once()
        self.assertEqual(result["status"], "succeeded")
        doc = store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)
        self.assertFalse(doc["reassessing"])
        self.assertNotEqual(doc["hash"], assessed)

    def test_scheduler_reassessment_clears_when_grants_revert_after_a_failed_job(self):
        store = discovered_store()
        holder = [self._grants(["*"])]
        cfg = AppConfig({"deployment": {"scheduled_owner": "ucm_scheduler"},
                         "readiness": {"auto_assess": "false"}})
        worker = ReadinessWorker(store, cfg, lambda: True, principal_reader=lambda o: holder[0])
        worker.maybe_reschedule_on_principal_change()
        holder[0] = self._grants(["main"])
        worker.maybe_reschedule_on_principal_change()
        original_run = worker.service._run

        def boom(_job):
            raise ValidationError("no")

        worker.service._run = boom
        failed = worker.run_once()
        self.assertEqual(failed["action"], "ran")
        self.assertEqual(failed["status"], "failed")
        worker.service._run = original_run
        holder[0] = self._grants(["*"])
        self.assertIsNone(worker.maybe_reschedule_on_principal_change())
        self.assertFalse(store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)["reassessing"])

    def test_scheduler_fingerprint_omits_filter_text_and_survives_a_failed_read(self):
        a = self._grants(["*"], ["index=secret"])
        b = self._grants(["*"], ["index=other"])
        self.assertEqual(a.grants_fingerprint(), b.grants_fingerprint())
        self.assertNotEqual(a.grants_fingerprint(), self._grants(["main"]).grants_fingerprint())
        store = discovered_store()
        holder = [self._grants(["*"])]
        cfg = AppConfig({"deployment": {"scheduled_owner": "ucm_scheduler"},
                         "readiness": {"auto_assess": "false"}})
        worker = ReadinessWorker(store, cfg, lambda: True, principal_reader=lambda o: holder[0])
        worker.maybe_reschedule_on_principal_change()
        old = store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)["hash"]
        holder[0] = PrincipalAccess("ucm_scheduler", PRINCIPAL_UNREADABLE, "boom")
        self.assertIsNone(worker.maybe_reschedule_on_principal_change())
        self.assertEqual(store.get(C.SYNC_STATE, SCHEDULER_GRANTS_KEY)["hash"], old)


class ReadinessApiTest(unittest.TestCase):
    def test_rbac_and_endpoints(self):
        store = discovered_store()
        viewer = make_ctx(store, [])
        self.assertEqual(call(viewer, "POST", "readiness")[0], 403)
        self.assertEqual(call(viewer, "POST", "readiness/assess", body={"id": "fenre:UC-9.1.1"})[0], 403)
        self.assertEqual(call(viewer, "GET", "readiness/usecase", {"id": "fenre:UC-9.1.1"})[0], 404)
        analyst = make_ctx(store, [CAP_RUN_DISCOVERY])
        status, body = call(analyst, "POST", "readiness/assess", body={"id": "fenre:UC-9.1.1"})
        self.assertEqual((status, body["state"]), (200, "ready"))
        status, body = call(viewer, "GET", "usecase", {"id": "fenre:UC-9.1.1"})
        self.assertEqual(body["readiness"]["state"], "ready")
        self.assertEqual(body["requirement_summary"]["assessment"], "ready")
        self.assertEqual(call(analyst, "POST", "readiness")[0], 202)
        self.assertEqual(call(analyst, "POST", "readiness")[0], 400)
        status, body = call(viewer, "GET", "readiness/summary")
        self.assertEqual(status, 200)
        self.assertIn("by_state", body)
        self.assertEqual(call(viewer, "GET", "readiness", {"state": "ready"})[0], 200)


class ReadinessGlossaryTest(unittest.TestCase):
    """The UI glossary in ucm_common.js names exactly the engine's states and statuses."""

    def setUp(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..", "sunavigator", "appserver", "static", "ucm_common.js")
        with open(path, encoding="utf-8") as handle:
            self.js = handle.read()

    def keys(self, name):
        block = self.js.split("var %s = {" % name, 1)[1].split("};", 1)[0]
        return re.findall(r"^\s*(\w+):", block, re.M)

    def array(self, name):
        block = self.js.split("%s: [" % name, 1)[1].split("]", 1)[0]
        return re.findall(r'"(\w+)"', block)

    def test_glossary_matches_engine(self):
        self.assertEqual(self.keys("READINESS_HELP"), list(STATES))
        self.assertEqual(self.array("READINESS_STATES"), list(STATES))
        self.assertEqual(self.keys("STATUS_HELP"), list(STATUSES))
        self.assertEqual(self.array("STATUSES"), list(STATUSES))

    def test_glossary_never_equates_unchecked_with_absent(self):
        block = self.js.split("var STATUS_HELP = {", 1)[1].split("};", 1)[0]
        unverified = block.split("unverified:", 1)[1].split("not_applicable:", 1)[0]
        self.assertIn("does not mean the data is absent", unverified)
        self.assertIn("Left out of score and coverage", unverified)


if __name__ == "__main__":
    unittest.main()
