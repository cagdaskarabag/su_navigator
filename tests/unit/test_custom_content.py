import json
import unittest

import helpers  # noqa: F401
import splunk_ucm.api.app as app_module
from splunk_ucm.api.app import CAP_MANAGE_CONTENT
from splunk_ucm.audit import AuditService
from splunk_ucm.content.custom import normalizer as N
from splunk_ucm.content.custom.service import CustomContentService, request_spec
from splunk_ucm.content.importer import BundleImportService
from splunk_ucm.content.registry import normalizer_for, supported_providers
from splunk_ucm.content.reindex import StoredNormalizer
from splunk_ucm.content.sync import SyncService
from splunk_ucm.errors import ConflictError, NotFoundError, ValidationError
from splunk_ucm.readiness.query import ReadinessFilter, ReadinessQueryService
from splunk_ucm.readiness.service import ReadinessService, new_job
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.repositories import CategoryRepository, ContentRepository
from unit.test_api_worker import call, make_ctx
from unit.test_readiness import discovered_store
from unit.test_selection_validation import FakeParser

SPL = 'index=wineventlog sourcetype="WinEventLog:Security" EventCode=4625 | stats count by user'


def service(store, with_readiness=False):
    audit = AuditService(store)
    assess = ReadinessService(store, audit).assess_one if with_readiness else None
    return CustomContentService(store, SyncService(store, audit), audit, assess=assess)


def body(**extra):
    out = {"title": "Failed logons by user", "spl": SPL, "criticality": "high", "description": "my own search"}
    out.update(extra)
    return out


class RequestSpecTest(unittest.TestCase):
    def test_title_and_spl_are_required_and_bounded(self):
        for bad in ({}, {"title": "x"}, {"spl": "index=a"}, {"title": " ", "spl": "index=a"},
                    {"title": "x", "spl": "a" * (N.MAX_SPL + 1)}, {"title": "x" * 201, "spl": "index=a"},
                    {"title": "x", "spl": "index=a\x00"}, {"title": 5, "spl": "index=a"}, []):
            with self.assertRaises(ValidationError, msg=str(bad)[:60]):
                request_spec(bad)

    def test_id_criticality_domains_and_tags_are_checked(self):
        base = {"title": "t", "spl": "index=a"}
        for extra in ({"id": "Has Space"}, {"id": "under_score"}, {"criticality": "urgent"}, {"domains": ["nope"]},
                      {"tags": ["t%d" % i for i in range(21)]}, {"tags": ["y" * 51]}):
            with self.assertRaises(ValidationError, msg=str(extra)):
                request_spec(dict(base, **extra))
        spec = request_spec(dict(base, tags="a, b\nc", domains=["endpoint"]))
        self.assertEqual((spec["tags"], spec["domains"], spec["criticality"]), (["a", "b", "c"], ["endpoint"], "medium"))

    def test_overrides_are_validated(self):
        base = {"title": "t", "spl": "index=a"}
        for bad in ({"level": {"index:a": "huge"}}, {"add": [{"type": "permission", "value": "x", "level": "required"}]},
                    {"add": [{"type": "addon", "value": "", "level": "required"}]},
                    {"add": [{"type": "addon", "value": "x", "level": "maybe"}]}, {"drop": "x" * 400 + "," * 0}):
            with self.assertRaises(ValidationError, msg=str(bad)):
                request_spec(dict(base, requirement_overrides=bad))
        with self.assertRaises(ValidationError):
            request_spec(dict(base, requirement_overrides="drop everything"))


class PreviewTest(unittest.TestCase):
    def test_preview_reads_requirements_and_makes_own_index_required(self):
        out = service(discovered_store()).preview(body())
        reqs = {r["req_id"]: r for r in out["requirements"]}
        self.assertEqual(reqs["index:wineventlog"]["level"], "required")
        self.assertEqual(reqs["sourcetype:WinEventLog:Security"]["level"], "required")
        self.assertTrue(out["deployable"])
        self.assertEqual(out["analysis"]["indexes"], ["wineventlog"])

    def test_preview_writes_nothing(self):
        store = discovered_store()
        before = store.count(C.CATALOG)
        service(store).preview(body())
        self.assertEqual(store.count(C.CATALOG), before)

    def test_preview_warns_about_side_effects_and_unbounded_search(self):
        out = service(discovered_store()).preview(body(spl="index=* | outputlookup bad.csv"))
        text = " ".join(out["warnings"])
        self.assertIn("outputlookup", text)
        self.assertIn("every index", text)

    def test_overrides_drop_relevel_and_add(self):
        spec = body(requirement_overrides={
            "drop": ["sourcetype:WinEventLog:Security"], "level": {"index:wineventlog": "recommended"},
            "add": [{"type": "addon", "value": "Splunk_TA_windows", "level": "required"}]})
        out = service(discovered_store()).preview(spec)
        reqs = {r["req_id"]: r for r in out["requirements"]}
        self.assertNotIn("sourcetype:WinEventLog:Security", reqs)
        self.assertEqual(reqs["index:wineventlog"]["level"], "recommended")
        self.assertEqual((reqs["addon:Splunk_TA_windows"]["level"], reqs["addon:Splunk_TA_windows"]["source"]),
                         ("required", "local"))
        derived = {r["req_id"] for r in out["derived"]}
        self.assertIn("sourcetype:WinEventLog:Security", derived)


class SaveTest(unittest.TestCase):
    def test_save_stores_content_like_any_provider_and_assesses_it(self):
        store = discovered_store()
        out = service(store, True).save("alice", body())
        self.assertEqual(out["outcome"], "created")
        cid = out["content_id"]
        self.assertTrue(cid.startswith("custom:UC-failed-logons-by-user-"))
        row = store.get(C.CATALOG, cid.replace(":", "_"))
        self.assertEqual((row["provider"], row["provider_status"]), ("custom", "active"))
        self.assertIn("unreviewed", row["quality_flags"])
        self.assertEqual(out["assessment"]["state"], "ready")
        doc = ReadinessService(store, AuditService(store)).get(cid)
        self.assertEqual(doc["provider"], "custom")
        stored = ContentRepository(store).get_content(cid.replace(":", "_"))
        uc = StoredNormalizer(CategoryRepository(store)).normalize(stored)
        self.assertEqual((uc.provenance.provider, uc.criticality, uc.spl), ("custom", "high", SPL))
        actions = [e["action"] for e in AuditService(store).recent(limit=50)]
        self.assertIn("content.custom.saved", actions)

    def test_save_without_discovery_still_saves_and_says_why_not_assessed(self):
        from unit.test_discovery import loaded_catalog
        store = loaded_catalog()
        out = service(store, True).save("alice", body())
        self.assertEqual(out["outcome"], "created")
        self.assertIsNone(out["assessment"]["state"])
        self.assertIn("discovery", out["assessment"]["message"])

    def test_edit_updates_and_an_identical_save_is_unchanged(self):
        store = discovered_store()
        svc = service(store, True)
        first = svc.save("alice", body())
        rid = first["id"]
        same = svc.save("bob", body(id=rid))
        self.assertEqual(same["outcome"], "unchanged")
        edited = svc.save("bob", body(id=rid, title="Failed logons v2", spl=SPL.replace("4625", "4624")))
        self.assertEqual(edited["outcome"], "updated")
        got = svc.get(first["content_id"])
        self.assertEqual((got["title"], got["created_by"], got["modified_by"]), ("Failed logons v2", "alice", "bob"))
        self.assertEqual(store.count(C.CATALOG, {"provider": "custom"}), 1)

    def test_requirements_follow_an_edited_search_and_keep_the_persons_changes(self):
        store = discovered_store()
        svc = service(store)
        added = {"drop": [], "level": {}, "add": [{"type": "addon", "value": "Splunk_TA_windows", "level": "recommended"}]}
        first = svc.save("alice", body(requirement_overrides=added))
        svc.save("alice", body(id=first["id"], spl="index=main sourcetype=other", requirement_overrides=added))
        stored = ContentRepository(store).get_content(first["content_id"].replace(":", "_"))
        uc = StoredNormalizer(CategoryRepository(store)).normalize(stored)
        ids = {r.req_id for r in uc.requirements}
        self.assertIn("sourcetype:other", ids)
        self.assertIn("addon:Splunk_TA_windows", ids)
        self.assertNotIn("sourcetype:WinEventLog:Security", ids)

    def test_ids_live_in_their_own_namespace_so_a_provider_record_is_never_touched(self):
        store = discovered_store()
        before = store.get(C.CATALOG, "fenre_UC-9.1.1")
        out = service(store).save("alice", body(id="9.1.1"))
        self.assertEqual(out["content_id"], "custom:UC-9.1.1")
        self.assertEqual(store.get(C.CATALOG, "fenre_UC-9.1.1"), before)

    def test_retire_withdraws_and_drops_the_assessment(self):
        store = discovered_store()
        svc = service(store, True)
        cid = svc.save("alice", body())["content_id"]
        svc.retire("alice", cid)
        self.assertEqual(store.get(C.CATALOG, cid.replace(":", "_"))["provider_status"], "withdrawn")
        self.assertIsNone(store.get(C.READINESS, cid.replace(":", "_")))
        with self.assertRaises(NotFoundError):
            svc.retire("alice", "fenre:UC-9.1.1")
        revived = svc.save("alice", body(id=cid.split("UC-")[1]))
        self.assertEqual(store.get(C.CATALOG, cid.replace(":", "_"))["provider_status"], "active")
        self.assertIn(revived["outcome"], ("updated", "unchanged"))

    def test_a_bundle_of_custom_records_never_withdraws_the_others(self):
        store = discovered_store()
        svc = service(store)
        a = svc.save("alice", body())["content_id"]
        text = json.dumps({"id": "from-bundle", "title": "Imported", "spl": "index=main"}, sort_keys=True)
        bundle = {"format": "ucm-content-bundle", "format_version": 1, "provider": "custom", "provider_version": "x",
                  "source_ref": "local:x", "created_at": "2026-12-04T00:00:00Z",
                  "categories": [{"category_id": "1", "slug": "my-use-cases", "path": "custom"}],
                  "records": [{"category_id": "1", "record_id": "from-bundle", "path": "custom/from-bundle.json",
                               "blob_sha": helpers.git_blob_sha(text.encode("utf-8")), "content": text}]}
        job = BundleImportService(SyncService(store, AuditService(store)), 1 << 20).import_bundle(bundle, "alice")
        self.assertEqual(job["status"], "succeeded")
        self.assertEqual(store.get(C.CATALOG, a.replace(":", "_"))["provider_status"], "active")
        self.assertEqual(store.get(C.CATALOG, "custom_UC-from-bundle")["provider_status"], "active")

    def test_custom_is_a_known_provider_with_a_normalizer(self):
        self.assertIn("custom", supported_providers())
        self.assertEqual(normalizer_for("custom").version, N.NORMALIZER_VERSION)


class CustomDeploymentTest(unittest.TestCase):
    def setUp(self):
        self._orig = app_module.SearchClient
        app_module.SearchClient = lambda transport: FakeParser()

    def tearDown(self):
        app_module.SearchClient = self._orig

    def test_drafting_a_deployment_for_a_custom_use_case_creates_a_draft(self):
        store = discovered_store()
        cid = service(store).save("alice", body())["content_id"]
        ctx = make_ctx(store, ["ucm_deploy", "ucm_run_discovery"])
        status, payload = call(ctx, "POST", "deployment/draft", body={"id": cid})
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["deployment"]["state"], "draft")
        self.assertEqual(payload["deployment"]["content_id"], cid)
        self.assertEqual(store.count(C.DEPLOYMENTS), 1)

    def test_the_use_case_page_offers_the_draft_action(self):
        store = discovered_store()
        cid = service(store).save("alice", body())["content_id"]
        ctx = make_ctx(store, ["ucm_deploy", "ucm_run_discovery", "ucm_admin"])
        status, payload = call(ctx, "GET", "usecase", {"id": cid})
        self.assertEqual(status, 200, payload)
        self.assertIn("draft", payload["deployment"]["allowed_actions"])
        self.assertNotIn("blocked", payload["deployment"])


class RoutesTest(unittest.TestCase):
    def test_routes_need_the_content_capability(self):
        store = discovered_store()
        viewer = make_ctx(store, [])
        for method, path, payload in (("GET", "custom", b""), ("GET", "custom/get", b""),
                                      ("POST", "custom/preview", body()), ("POST", "custom/save", body()),
                                      ("POST", "custom/retire", {"id": "x"})):
            self.assertEqual(call(viewer, method, path, body=payload)[0], 403, path)
        self.assertEqual(store.count(C.CATALOG, {"provider": "custom"}), 0)

    def test_manager_round_trip_through_the_api(self):
        store = discovered_store()
        ctx = make_ctx(store, [CAP_MANAGE_CONTENT, "ucm_run_discovery"])
        status, preview = call(ctx, "POST", "custom/preview", body=body())
        self.assertEqual(status, 200, preview)
        status, saved = call(ctx, "POST", "custom/save", body=body())
        self.assertEqual(status, 200, saved)
        status, listing = call(ctx, "GET", "custom")
        self.assertEqual([i["content_id"] for i in listing["items"]], [saved["content_id"]])
        status, one = call(ctx, "GET", "custom/get", {"id": saved["content_id"]})
        self.assertEqual(one["spl"], SPL)
        status, bad = call(ctx, "POST", "custom/save", body={"title": "no search"})
        self.assertEqual(status, 400)
        status, gone = call(ctx, "POST", "custom/retire", body={"id": saved["content_id"]})
        self.assertEqual(status, 200)
        self.assertEqual(call(ctx, "GET", "custom/get", {"id": "fenre:UC-9.1.1"})[0], 404)


class ProviderFilterTest(unittest.TestCase):
    def setUp(self):
        self.store = discovered_store()
        svc = ReadinessService(self.store, AuditService(self.store))
        svc.run(new_job("alice"))
        service(self.store, True).save("alice", body())
        self.query = ReadinessQueryService(self.store)

    def test_every_assessment_carries_its_provider(self):
        rows = self.store.query(C.READINESS, None, fields=["_key", "provider"])
        self.assertTrue(rows and all(r.get("provider") for r in rows))

    def test_filter_by_provider(self):
        page = self.query.search(ReadinessFilter(providers=["custom"]))
        self.assertEqual([i["provider"] for i in page["items"]], ["custom"])
        self.assertEqual(page["total"], 1)
        both = self.query.search(ReadinessFilter(providers=["custom", "fenre"]))
        self.assertEqual(both["total"], self.store.count(C.READINESS))
        self.assertEqual(self.query.search(ReadinessFilter(providers=["sigma"]))["total"], 0)

    def test_filter_combines_with_state_and_rejects_bad_values(self):
        page = self.query.search(ReadinessFilter(providers=["fenre"], states=["ready"]))
        self.assertTrue(all(i["provider"] == "fenre" and i["state"] == "ready" for i in page["items"]))
        for bad in ("Fenre", "a b", "x;y", ""):
            with self.assertRaises(ValidationError, msg=bad):
                self.query.search(ReadinessFilter(providers=[bad]))

    def test_summary_breaks_down_by_provider(self):
        by = self.query.summary()["by_provider"]
        self.assertEqual(set(by), {"fenre", "custom"})
        for provider, row in by.items():
            self.assertEqual(row["total"], sum(v for k, v in row.items() if k != "total"), provider)
        self.assertEqual(by["custom"]["total"], 1)
        self.assertEqual(by["fenre"]["total"] + by["custom"]["total"], self.query.summary()["total"])

    def test_api_takes_repeated_provider_parameters(self):
        ctx = make_ctx(self.store, [])
        status, out = call(ctx, "GET", "readiness", {"provider": "custom"})
        self.assertEqual((status, out["total"]), (200, 1))
        self.assertEqual(call(ctx, "GET", "readiness", {"provider": "BAD!"})[0], 400)


if __name__ == "__main__":
    unittest.main()
