"""Facet query values may contain a comma, encoded as %2C (issue #26)."""

import unittest

import helpers  # noqa: F401  (sets sys.path)
from splunk_ucm.api.base import Request, split_csv
from splunk_ucm.catalog.summary import _facet_values
from splunk_ucm.catalog.query import CatalogFilter, CatalogQueryService, build_query
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.kvstore import InMemoryStore


class SplitCsvTest(unittest.TestCase):
    def test_a_plain_comma_is_still_the_separator(self):
        self.assertEqual(split_csv("Brute Force,Windows"), ["Brute Force", "Windows"])
        req = Request("GET", "catalog", {"story": ["Brute Force,Windows"]}, b"", "alice")
        self.assertEqual(req.args("story"), ["Brute Force", "Windows"])

    def test_percent_2c_is_a_comma_inside_a_value(self):
        self.assertEqual(split_csv("a%2Cb,other"), ["a,b", "other"])
        self.assertEqual(split_csv("a%2cb"), ["a,b"])
        req = Request("GET", "catalog", {"story": ["Foo%2C Bar,Windows"]}, b"", "alice")
        self.assertEqual(req.args("story"), ["Foo, Bar", "Windows"])

    def test_percent_25_is_a_literal_percent(self):
        self.assertEqual(split_csv("100%25"), ["100%"])
        self.assertEqual(split_csv("a%252C"), ["a%2C"])


class FacetStoreTest(unittest.TestCase):
    def test_a_comma_in_a_name_is_kept(self):
        self.assertEqual(_facet_values(["Windows, Security", "  x  "]), ["Windows, Security", "x"])

    def test_a_stored_comma_name_can_be_filtered(self):
        store = InMemoryStore()
        store.batch_save(C.CATALOG, [{
            "_key": "k1", "provider_status": "active", "sort_key": "k1", "title": "t",
            "analytic_stories": ["Foo, Bar"], "analytic_stories_m": [{"v": "Foo, Bar"}],
        }])
        query = build_query(CatalogFilter(stories=["Foo, Bar"]))
        self.assertTrue(query)
        out = CatalogQueryService(store).search(CatalogFilter(stories=["Foo, Bar"]))
        self.assertEqual([row["_key"] for row in out["items"]], ["k1"])


if __name__ == "__main__":
    unittest.main()
