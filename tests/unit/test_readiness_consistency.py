"""The readiness summary and the catalogue's availability filter count the same use cases (found live, 7 Dec 2026).

A sync that withdrew a use case left its readiness row behind. The summary counted the row, the catalogue did not, so
``readiness/summary`` said 2789 partially ready use cases and ``catalog?availability=partially_ready`` said 2762.
"""

import unittest

import helpers  # noqa: F401  (sets sys.path)

from splunk_ucm.catalog.query import CatalogFilter, CatalogQueryService
from splunk_ucm.maintenance.migrations import MIGRATIONS, MigrationRunner
from splunk_ucm.readiness.query import ReadinessQueryService
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.repositories import ContentRepository
from unit.test_catalog_storage import loaded_store

STATES = ["ready", "partially_ready", "not_ready", "blocked", "insufficient_evidence"]


def assessed_store():
    store = loaded_store()
    keys = sorted(d["_key"] for d in store.query(C.CATALOG, {"provider_status": "active"}))
    rows = [{"_key": k, "state": STATES[i % len(STATES)], "provider": "fenre", "score": 50.0}
            for i, k in enumerate(keys)]
    store.batch_save(C.READINESS, rows)
    return store, keys


def summary_vs_catalogue(store):
    by_state = ReadinessQueryService(store).summary()["by_state"]
    catalogue = CatalogQueryService(store)
    return by_state, {s: catalogue.search(CatalogFilter(availability=[s], count=1))["total"] for s in by_state}


class WithdrawnRowsTest(unittest.TestCase):
    def test_counts_agree_before_anything_is_withdrawn(self):
        store, _ = assessed_store()
        summary, catalogue = summary_vs_catalogue(store)
        self.assertEqual(summary, catalogue)
        self.assertGreater(sum(summary.values()), 0)

    def test_withdrawing_a_use_case_removes_its_readiness_row(self):
        store, keys = assessed_store()
        gone = keys[:3]
        self.assertEqual(ContentRepository(store).mark_status(gone, "withdrawn"), 3)
        self.assertEqual([k for k in gone if store.get(C.READINESS, k)], [])
        self.assertEqual(store.count(C.READINESS), len(keys) - 3)
        summary, catalogue = summary_vs_catalogue(store)
        self.assertEqual(summary, catalogue)

    def test_activating_a_use_case_keeps_its_readiness_row(self):
        store, keys = assessed_store()
        ContentRepository(store).mark_status(keys[:2], "active")
        self.assertEqual(store.count(C.READINESS), len(keys))


class OrphanMigrationTest(unittest.TestCase):
    def migration(self):
        return dict((mid, (needed, apply)) for mid, needed, apply in MIGRATIONS)["0008_readiness_orphans"]

    def test_rows_of_withdrawn_or_missing_use_cases_are_removed_once(self):
        store, keys = assessed_store()
        needed, apply = self.migration()
        self.assertFalse(needed(store))
        withdrawn = store.get(C.CATALOG, keys[0])
        withdrawn["provider_status"] = "withdrawn"
        store.batch_save(C.CATALOG, [withdrawn])
        store.delete(C.CATALOG, keys[1])
        store.batch_save(C.READINESS, [{"_key": "fenre_UC-never-existed", "state": "ready", "provider": "fenre"}])
        self.assertTrue(needed(store))
        self.assertEqual(apply(store), {"readiness_rows_removed": 3})
        self.assertFalse(needed(store))
        self.assertEqual(store.count(C.READINESS), len(keys) - 2)
        summary, catalogue = summary_vs_catalogue(store)
        self.assertEqual(summary, catalogue)

    def test_the_runner_applies_it_on_upgrade(self):
        store, keys = assessed_store()
        store.batch_save(C.READINESS, [{"_key": "fenre_UC-old", "state": "ready", "provider": "fenre"}])
        runner = MigrationRunner(store)
        ran = {r["id"]: r["details"] for r in runner.run()}
        self.assertEqual(ran["0008_readiness_orphans"], {"readiness_rows_removed": 1})
        self.assertIsNone(store.get(C.READINESS, "fenre_UC-old"))


if __name__ == "__main__":
    unittest.main()
