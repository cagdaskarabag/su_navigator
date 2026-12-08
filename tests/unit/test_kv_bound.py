import unittest

import helpers  # noqa: F401  (sets sys.path)

from splunk_ucm.catalog.query import DEFAULT_KV_ROW_LIMIT, CatalogFilter, CatalogQueryService
from splunk_ucm.discovery.query import InventoryFilter, InventoryQueryService, coverage
from splunk_ucm.readiness.query import ReadinessFilter, ReadinessQueryService
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.kvstore import InMemoryStore
from unit.test_api_worker import call, make_ctx
from unit.test_catalog_storage import loaded_store
from unit.test_catalog_filters import seed


class BoundedStore(InMemoryStore):
    """A KV Store that, like the real one, returns at most ``cap`` rows per query whatever ``limit`` says."""

    def __init__(self, cap):
        super().__init__()
        self.cap = cap

    def query(self, collection, query=None, sort=(), skip=0, limit=0, fields=None):
        rows = super().query(collection, query, sort, skip, min(limit, self.cap) if limit else self.cap, fields)
        return rows[:self.cap]


def filled(cap, rows):
    store = BoundedStore(cap)
    store.batch_save(C.CATALOG, [{"_key": "k%05d" % i, "provider_status": "active", "sort_key": "k%05d" % i,
                                  "title": "t"} for i in range(rows)])
    return store


class TotalBoundTest(unittest.TestCase):
    def search(self, store, cap, **kw):
        return CatalogQueryService(store, 100, max_scan=cap - 1, kv_row_limit=cap).search(CatalogFilter(**kw))

    def test_a_total_below_the_bound_is_exact(self):
        out = self.search(filled(50, 49), 50)
        self.assertEqual((out["total"], out["total_capped"]), (49, False))

    def test_a_total_at_the_bound_is_flagged_as_a_lower_bound(self):
        out = self.search(filled(50, 70), 50)
        self.assertEqual(out["total"], 50)
        self.assertTrue(out["total_capped"])
        self.assertEqual(self.search(filled(50, 50), 50)["total_capped"], True)

    def test_no_total_requested_means_no_flag(self):
        out = self.search(filled(50, 70), 50, with_total=False)
        self.assertEqual((out["total"], out["total_capped"]), (None, False))

    def test_default_limit_matches_the_kv_store_default(self):
        self.assertEqual(DEFAULT_KV_ROW_LIMIT, 50000)

    def test_a_scan_that_hits_the_bound_is_paged_to_completion(self):
        store = loaded_store()
        keys, _ = seed(store)
        svc = CatalogQueryService(store, 100, max_scan=max(1, len(keys) - 4), kv_row_limit=len(keys) + 10)
        for filters in ({"availability": ["ready", "partially_ready", "not_ready", "blocked", "insufficient_evidence"]},
                        {"availability": ["not_assessed"]}):
            out = svc.search(CatalogFilter(**filters))
            self.assertIn("items", out)
            self.assertFalse(out["total_capped"])

    def test_bookmark_scan_is_paged_too(self):
        store = loaded_store()
        keys, _ = seed(store)
        from unit.test_catalog_filters import bookmark
        for key in keys[:6]:
            bookmark(store, "alice", key)
        out = CatalogQueryService(store, 100, max_scan=5, kv_row_limit=100).search(
            CatalogFilter(bookmarked=True), "alice")
        self.assertEqual(out["total"], 6)

    def test_readiness_inventory_and_coverage_flag_the_bound(self):
        store = BoundedStore(50)
        store.batch_save(C.READINESS, [{"_key": "r%05d" % i, "state": "ready", "score_sort": i}
                                       for i in range(70)])
        store.batch_save(C.ENVIRONMENT_SOURCES, [{"_key": "e%05d" % i, "kind": "pair", "status": "active",
                                                  "sort_key": "e%05d" % i} for i in range(70)])
        store.batch_save(C.CATALOG, [{"_key": "k%05d" % i, "provider_status": "active",
                                      "sourcetypes": [], "indexes": [], "datamodels": [],
                                      "addons": [], "addon_ids": []} for i in range(70)])
        r = ReadinessQueryService(store, kv_row_limit=50).search(ReadinessFilter())
        self.assertEqual((r["total"], r["total_capped"]), (50, True))
        inv = InventoryQueryService(store, kv_row_limit=50).search(InventoryFilter())
        self.assertEqual((inv["total"], inv["total_capped"]), (50, True))
        cov = coverage(store, kv_row_limit=50)
        self.assertTrue(cov["total_capped"])
        self.assertEqual(cov["catalog_total"], 50)


class ApiBoundTest(unittest.TestCase):
    def test_catalogue_and_sync_responses_carry_the_bound(self):
        store = loaded_store()
        ctx = make_ctx(store, [])
        status, body = call(ctx, "GET", "catalog")
        self.assertEqual(status, 200)
        self.assertFalse(body["total_capped"])
        status, body = call(ctx, "GET", "sync")
        self.assertEqual(body["kv_row_limit"], 50000)

    def test_the_configured_limit_is_used(self):
        from splunk_ucm.config import AppConfig
        store = loaded_store()
        ctx = make_ctx(store, [], config=AppConfig({"catalog": {"kv_row_limit": "5000"}}))
        self.assertEqual(call(ctx, "GET", "sync")[1]["kv_row_limit"], 5000)
        ctx = make_ctx(store, [], config=AppConfig({"catalog": {"kv_row_limit": "5"}}))
        self.assertEqual(call(ctx, "GET", "sync")[1]["kv_row_limit"], 1000)


if __name__ == "__main__":
    unittest.main()
