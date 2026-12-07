"""KV Store query semantics for array fields (N-15, 0.17.1; two behaviours since D-107).

The truth table below was measured on a Splunk Enterprise 10.6.2.5 standalone instance on 30 Nov 2026 with the
probe documents in ``DOCS`` (live copy: tests/live/test_live_splunk.py, LiveKVStoreParityTest). The in-memory store
must return the same keys, and refuse the same forms with HTTP 400. Results for ``enforceTypes`` true and false were
identical. Another 10.6.2.5 lab (macOS, PostgreSQL KV Store backend) showed a second behaviour on 7 Dec 2026: a plain
key looks inside arrays of strings. ``tests/kv_profiles.py`` names both and holds the second as an in-memory store.
The app never depends on the difference: the catalogue filters query the ``_m.v`` copies, and the whole unit suite
also passes on the second behaviour (see ``UCM_TEST_KV`` in tests/helpers.py).
"""

import os
import unittest

import helpers  # noqa: F401  (sets sys.path)

from splunk_ucm.catalog.derived import refresh_derived
from splunk_ucm.catalog.query import _TOKEN_RE, CatalogFilter, CatalogQueryService
from splunk_ucm.catalog.quality import QUALITY_FLAGS
from splunk_ucm.catalog.summary import SUMMARY_VERSION
from splunk_ucm.errors import StorageError
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.elements import ELEMENT_FIELDS, element_fields, element_path, refresh_element_fields
from splunk_ucm.storage.kvstore import InMemoryStore, check_query
from kv_profiles import ELEMENT_MATCH, ELEMENT_OVERRIDES, ACCEPTED_NOT_MEASURED, ElementMatchStore, expected as profile_expected
from unit.test_catalog_storage import loaded_store

DOCS = [
    {"_key": "a", "tags": ["x", "y"], "to": [{"v": "x"}, {"v": "y"}], "ts": "|x|y|", "n": 1},
    {"_key": "b", "tags": ["z"], "to": [{"v": "z"}], "ts": "|z|", "n": 2},
    {"_key": "c", "tags": [], "to": [], "ts": "||", "n": 3},
    {"_key": "d", "tags": "x", "to": "x", "ts": "|x|", "n": 4},
    {"_key": "e", "tags": ["x"], "to": [{"v": "x"}], "ts": "|x|", "n": 5},
    {"_key": "f", "tags": [{"name": "x"}, {"name": "y"}], "to": [{"v": "xq"}], "ts": "|xq|", "n": 6},
    {"_key": "g", "tags": ["x", "x"], "to": [{"v": "x"}, {"v": "x"}], "ts": "|x|x|", "n": 7},
]

REFUSED = "refused"

# name: (query, keys in order, or REFUSED)
MEASURED = {
    "eq_scalar_x": ({"tags": "x"}, ["d"]),
    "eq_array_xy": ({"tags": ["x", "y"]}, ["a"]),
    "eq_array_x": ({"tags": ["x"]}, ["e"]),
    "in_x": ({"tags": {"$in": ["x"]}}, ["d"]),
    "in_z_q": ({"tags": {"$in": ["z", "q"]}}, []),
    "in_x_scalar_string": ({"tags": {"$in": ["x"]}}, ["d"]),
    "in_arr_whole_xy": ({"tags": {"$in": [["x", "y"]]}}, REFUSED),
    "regex_x": ({"tags": {"$regex": "^x$"}}, ["d"]),
    "gt_arr_a": ({"tags": {"$gt": "a"}}, ["d"]),
    "ne_arr_scalar_x": ({"tags": {"$ne": "x"}}, ["a", "b", "c", "e", "f", "g"]),
    "ne_arr_scalar_z": ({"tags": {"$ne": "z"}}, ["a", "b", "c", "d", "e", "f", "g"]),
    "ne_arr_whole_xy": ({"tags": {"$ne": ["x", "y"]}}, ["b", "c", "d", "e", "f", "g"]),
    "dot0_x": ({"tags.0": "x"}, []),
    "dot_name_eq_x": ({"tags.name": "x"}, ["f"]),
    "in_obj_name_x": ({"tags.name": {"$in": ["x"]}}, ["f"]),
    "elemMatch_eq_x": ({"tags": {"$elemMatch": {"$eq": "x"}}}, REFUSED),
    "elemMatch_in_x": ({"tags": {"$elemMatch": {"$in": ["x"]}}}, REFUSED),
    "elemMatch_obj_name_x": ({"tags": {"$elemMatch": {"name": "x"}}}, REFUSED),
    "all_x": ({"tags": {"$all": ["x"]}}, REFUSED),
    "all_xy": ({"tags": {"$all": ["x", "y"]}}, REFUSED),
    "size_2": ({"tags": {"$size": 2}}, REFUSED),
    "eq_nested_dict": ({"to": {"v": "x"}}, REFUSED),
    "obj_eq_x": ({"to.v": "x"}, ["a", "e", "g"]),
    "obj_in_x": ({"to.v": {"$in": ["x"]}}, ["a", "e", "g"]),
    "obj_in_z_q": ({"to.v": {"$in": ["z", "q"]}}, ["b"]),
    "obj_regex_x": ({"to.v": {"$regex": "^x$"}}, ["a", "e", "g"]),
    "obj_nin_x": ({"to.v": {"$nin": ["x"]}}, REFUSED),
    "obj_exists": ({"to.v": {"$exists": True}}, REFUSED),
    "obj_ne_x": ({"to.v": {"$ne": "x"}}, ["b", "c", "d", "f"]),
    "dot_missing": ({"nope.v": "x"}, []),
    "dot_ne_missing": ({"nope.v": {"$ne": "x"}}, ["a", "b", "c", "d", "e", "f", "g"]),
    "dot_on_scalar_string": ({"to.v": "x"}, ["a", "e", "g"]),
    "in_obj_str_exact": ({"to.v": {"$in": ["x", "y"]}}, ["a", "e", "g"]),
    "or_both": ({"$or": [{"to.v": "x"}, {"to.v": "z"}]}, ["a", "b", "e", "g"]),
    "ne_scalar_d_field": ({"n": {"$ne": 4}}, ["a", "b", "c", "e", "f", "g"]),
    "regex_scalar_ci": ({"ts": {"$regex": "x", "$options": "i"}}, ["a", "d", "e", "f", "g"]),
    "str_regex_pipe_x": ({"ts": {"$regex": "\\|x\\|"}}, ["a", "d", "e", "g"]),
    "str_regex_pipe_xq": ({"ts": {"$regex": "\\|xq\\|"}}, ["f"]),
    "str_in_exact": ({"ts": {"$in": ["|x|"]}}, ["d", "e"]),
}


def _probe_store():
    store = InMemoryStore()
    store.batch_save("probe", [dict(d) for d in DOCS])
    return store


@unittest.skipIf(os.environ.get("UCM_TEST_KV") == "element_match", "the whole_value table; this run uses element_match")
class MeasuredKVStoreTruthTable(unittest.TestCase):
    def test_in_memory_store_matches_measured_keys(self):
        store = _probe_store()
        for name, (query, expected) in MEASURED.items():
            with self.subTest(query=name):
                if expected == REFUSED:
                    with self.assertRaises(StorageError) as ctx:
                        store.query("probe", query)
                    self.assertEqual(ctx.exception.status, 400)
                else:
                    keys = [d["_key"] for d in store.query("probe", query, sort=[("n", 1)])]
                    self.assertEqual(keys, expected)

    def test_refused_forms_are_refused_before_any_document_is_read(self):
        empty = InMemoryStore()
        for name, (query, expected) in MEASURED.items():
            if expected == REFUSED:
                with self.subTest(query=name), self.assertRaises(StorageError):
                    empty.query("probe", query)


class RefusalTest(unittest.TestCase):
    def test_unknown_top_level_operator_is_refused(self):
        with self.assertRaises(StorageError):
            check_query({"$nor": [{"a": 1}]})

    def test_nested_logic_is_checked(self):
        with self.assertRaises(StorageError):
            check_query({"$and": [{"a": 1}, {"$or": [{"b": {"$nin": [1]}}]}]})

    def test_accepted_forms_pass(self):
        check_query({"$and": [{"a": "x"}, {"b": {"$in": ["x", "y"]}}, {"c": {"$regex": "x", "$options": "i"}}]})
        check_query({"d": {"$ne": ["x", "y"]}, "e": {"$gte": 1, "$lt": 5}})
        check_query(None)
        check_query({})


class ElementFieldTest(unittest.TestCase):
    def test_element_fields_mirror_each_array(self):
        doc = {"domains": ["Identity", "Endpoint"], "quality_flags": ["unreviewed"], "mitre_ids": [],
               "sourcetypes": "not-a-list"}
        out = element_fields(doc)
        self.assertEqual(sorted(out), sorted(f + "_m" for f in ELEMENT_FIELDS))
        self.assertEqual(out["domains_m"], [{"v": "Identity"}, {"v": "Endpoint"}])
        self.assertEqual(out["quality_flags_m"], [{"v": "unreviewed"}])
        self.assertEqual(out["mitre_ids_m"], [])
        self.assertEqual(out["sourcetypes_m"], [])

    def test_element_path_is_dotted_v(self):
        self.assertEqual(element_path("frameworks"), "frameworks_m.v")

    def test_summary_version_is_the_element_copy_version(self):
        self.assertEqual(SUMMARY_VERSION, 8)


class ElementCopyMigrationTest(unittest.TestCase):
    """A 0.17.0 catalogue (summary version 7) has the arrays but no copies; migration 0007 adds them."""

    def setUp(self):
        self.store = loaded_store()
        for key, doc in list(self.store.collections[C.CATALOG].items()):
            stripped = {k: v for k, v in doc.items() if not k.endswith("_m")}
            stripped["summary_version"] = 7
            self.store.collections[C.CATALOG][key] = stripped
        self.svc = CatalogQueryService(self.store, max_page_size=100)

    def found(self, **kw):
        return sorted(i["_key"] for i in self.svc.search(CatalogFilter(count=100, **kw))["items"])

    def test_before_the_migration_array_filters_find_nothing(self):
        domain = self.store.query(C.CATALOG, None, limit=1)[0]["domains"][0]
        self.assertEqual(self.found(domains=[domain]), [])

    def test_migration_adds_copies_and_keeps_the_summary_version(self):
        import splunk_ucm.maintenance.migrations as migrations
        apply = dict((mid, fn) for mid, _, fn in migrations.MIGRATIONS)["0007_catalog_element_copies"]
        needed = dict((mid, fn) for mid, fn, _ in migrations.MIGRATIONS)["0007_catalog_element_copies"]
        self.assertTrue(needed(self.store))
        before = {k: {f: v for f, v in d.items() if not f.endswith("_m")} for k, d in self.store.collections[C.CATALOG].items()}
        original = migrations._ELEMENT_PAGE
        migrations._ELEMENT_PAGE = 3
        try:
            result = apply(self.store)
        finally:
            migrations._ELEMENT_PAGE = original
        self.assertEqual(result, {"element_copies_written": self.store.count(C.CATALOG)})
        for key, doc in self.store.collections[C.CATALOG].items():
            self.assertEqual(doc["summary_version"], 7)
            self.assertEqual({k: v for k, v in doc.items() if not k.endswith("_m")}, before[key])
        domain = self.store.query(C.CATALOG, None, limit=1)[0]["domains"][0]
        self.assertEqual(self.found(domains=[domain]),
                         sorted(k for k, d in before.items() if domain in d["domains"]))


class CatalogFilterRegressionTest(unittest.TestCase):
    """Every array facet, compared with the same condition computed in Python from the stored documents."""

    store_class = InMemoryStore

    @classmethod
    def setUpClass(cls):
        cls.store = loaded_store(cls.store_class())
        cls.docs = {d["_key"]: d for d in cls.store.query(C.CATALOG, {"provider_status": "active"})}
        cls.svc = CatalogQueryService(cls.store, max_page_size=100)

    def found(self, **kw):
        out = self.svc.search(CatalogFilter(count=100, **kw))
        return sorted(i["_key"] for i in out["items"])

    def expected(self, field, value):
        return sorted(k for k, d in self.docs.items() if value in (d.get(field) or []))

    def test_every_summary_mirrors_its_arrays(self):
        self.assertTrue(self.docs)
        for doc in self.docs.values():
            self.assertEqual(doc["summary_version"], SUMMARY_VERSION)
            for field in ELEMENT_FIELDS:
                with self.subTest(key=doc["_key"], field=field):
                    self.assertEqual([e["v"] for e in doc[field + "_m"]],
                                     [v for v in doc.get(field) or [] if isinstance(v, str)])

    def test_domain_mitre_sourcetype_facets(self):
        checked = 0
        for field, param in (("domains", "domains"), ("mitre_ids", "mitre"), ("sourcetypes", "sourcetype")):
            values = sorted({v for d in self.docs.values() for v in d.get(field) or []
                             if isinstance(v, str) and _TOKEN_RE.match(v)})
            for value in values:
                kw = {param: [value]} if param == "domains" else {param: value}
                with self.subTest(field=field, value=value):
                    self.assertEqual(self.found(**kw), self.expected(field, value))
                    checked += 1
        self.assertGreater(checked, 0)

    def test_stories_and_data_sources(self):
        store = loaded_store(self.store_class())
        first, second = sorted(self.docs)[:2]
        for key, stories, sources in ((first, ["Ransomware", "Phishing"], ["Sysmon"]),
                                      (second, ["Ransomware"], ["Sysmon", "Zeek"])):
            doc = store.get(C.CATALOG, key)
            doc.update(analytic_stories=stories, data_sources=sources)
            refresh_element_fields(doc)
            store.batch_save(C.CATALOG, [doc])
        svc = CatalogQueryService(store, max_page_size=100)

        def found(**kw):
            return sorted(i["_key"] for i in svc.search(CatalogFilter(count=100, **kw))["items"])

        self.assertEqual(found(stories=["Ransomware"]), sorted([first, second]))
        self.assertEqual(found(stories=["Phishing"]), [first])
        self.assertEqual(found(stories=["Nope"]), [])
        self.assertEqual(found(data_sources=["Zeek"]), [second])
        self.assertEqual(found(data_sources=["Sysmon"]), sorted([first, second]))

    def test_regulation_facet(self):
        regs = sorted({f[len("regulation:"):] for d in self.docs.values() for f in d.get("frameworks") or []
                       if f.startswith("regulation:")})
        self.assertTrue(regs, "fixture carries no regulation mappings")
        for reg in regs:
            with self.subTest(regulation=reg):
                self.assertEqual(self.found(regulation=[reg]), self.expected("frameworks", "regulation:" + reg))

    def test_quality_include_and_exclude(self):
        flags = sorted({f for d in self.docs.values() for f in d.get("quality_flags") or []} & set(QUALITY_FLAGS))
        self.assertTrue(flags, "fixture carries no quality flags")
        for flag in flags:
            with self.subTest(flag=flag):
                self.assertEqual(self.found(quality=[flag]), self.expected("quality_flags", flag))
                self.assertEqual(self.found(exclude_quality=[flag]),
                                 sorted(set(self.docs) - set(self.expected("quality_flags", flag))))

    def test_duplicate_flag_refresh_updates_the_element_copy(self):
        store = loaded_store(self.store_class())
        keys = sorted(d["_key"] for d in store.query(C.CATALOG, None))[:2]
        for key in keys:
            doc = store.get(C.CATALOG, key)
            doc.update(spl_hash="same-spl", provider_status="active")
            store.batch_save(C.CATALOG, [doc])
        refresh_derived(store)
        for key in keys:
            doc = store.get(C.CATALOG, key)
            with self.subTest(key=key):
                self.assertIn("duplicate_spl", doc["quality_flags"])
                self.assertIn({"v": "duplicate_spl"}, doc["quality_flags_m"])


if __name__ == "__main__":
    unittest.main()


class CatalogFilterOnElementMatchBackendTest(CatalogFilterRegressionTest):
    """The same facets give the same keys when a plain key looks inside arrays (the second measured behaviour)."""

    store_class = ElementMatchStore


class ElementMatchProfileTest(unittest.TestCase):
    """The in-memory element_match store reproduces what the 7 Dec 2026 lab returned for every probe."""

    def test_overrides_are_rows_of_the_measured_table(self):
        self.assertTrue(set(ELEMENT_OVERRIDES) <= set(MEASURED))
        self.assertTrue(set(ACCEPTED_NOT_MEASURED) <= set(MEASURED))

    def test_store_matches_the_profile(self):
        store = ElementMatchStore()
        store.batch_save("probe", [dict(d) for d in DOCS])
        for name, (query, _) in MEASURED.items():
            with self.subTest(query=name):
                want = profile_expected(ELEMENT_MATCH, name, MEASURED)
                if name in ACCEPTED_NOT_MEASURED or want == REFUSED:
                    with self.assertRaises(StorageError):
                        store.query("probe", query)
                else:
                    self.assertEqual([d["_key"] for d in store.query("probe", query, sort=[("n", 1)])], want)
