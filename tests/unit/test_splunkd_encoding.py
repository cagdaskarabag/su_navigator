"""splunkd responses that are not valid UTF-8 (local test on 3 Dec 2026).

splunkd copies a lookup file's CSV header into ``fields_array`` of the lookup-table-files listing as it is on
disk. One CSV saved in a single-byte encoding (byte 0xCA between "Microsoft Exchange" and "Active Directory",
in an app that generates sample Windows data) made every discovery job fail with "invalid JSON from splunkd".
"""

import json
import unittest

import helpers  # noqa: F401
from splunk_ucm.discovery.inventory import SplunkInventory
from splunk_ucm.errors import StorageError
from splunk_ucm.macros.service import MacroClient
from splunk_ucm.platform.search import SearchClient
from splunk_ucm.storage.transport import SplunkdTransport, splunkd_text

LOOKUP_FILES = "/servicesNS/-/-/data/lookup-table-files"
BAD_BYTE = b"\xca"


def _lookup_files_body() -> bytes:
    entry = {"name": "Exch.Services.Details.list.csv",
             "acl": {"app": "batch_data_eventgen", "sharing": "app"},
             "content": {"eai:userName": "nobody",
                         "fields_array": ["displayname\tName\trequired\rMicrosoft ExchangeMARKActive Directory "
                                          "Topology\tMSExchangeADTopology"]}}
    return json.dumps({"entry": [entry]}).encode("utf-8").replace(b"MARK", BAD_BYTE)


def _macros_body() -> bytes:
    entry = {"name": "win_index", "acl": {"app": "batch_data_eventgen", "sharing": "global"},
             "content": {"definition": "index=wineventlog", "args": "", "iseval": "0",
                         "description": "Exchange MARK sample"}}
    return json.dumps({"entry": [entry]}).encode("utf-8").replace(b"MARK", BAD_BYTE)


class Fixed(SplunkdTransport):
    def __init__(self, routes):
        self.routes = routes

    def request(self, method, path, query=None, json_body=None, form=None, timeout=60.0):
        for prefix, body in self.routes.items():
            if path.startswith(prefix):
                return 200, body
        return 200, b'{"entry": []}'


class NonUtf8ResponseTest(unittest.TestCase):
    def test_body_fixture_is_really_not_utf8(self):
        with self.assertRaises(UnicodeDecodeError):
            _lookup_files_body().decode("utf-8")

    def test_json_replaces_invalid_bytes_instead_of_failing(self):
        data = Fixed({LOOKUP_FILES: _lookup_files_body()}).json("GET", LOOKUP_FILES)
        header = data["entry"][0]["content"]["fields_array"][0]
        self.assertIn("Microsoft Exchange\ufffdActive Directory", header)

    def test_discovery_lists_knowledge_objects_with_a_non_utf8_lookup(self):
        objects = SplunkInventory(Fixed({LOOKUP_FILES: _lookup_files_body()})).list_knowledge_objects()
        self.assertEqual([(o["kind"], o["name"], o["app"], o["lookup_type"]) for o in objects],
                         [("lookup", "Exch.Services.Details.list.csv", "batch_data_eventgen", "file")])

    def test_macro_catalogue_reads_a_non_utf8_listing(self):
        conf = "/servicesNS/-/-/configs/conf-macros"
        catalog = SearchClient(Fixed({conf: _macros_body()})).macro_catalog()
        self.assertEqual([d.definition for d in catalog.candidates("win_index")], ["index=wineventlog"])
        t = Fixed({conf: _macros_body()})
        self.assertEqual([e["name"] for e in MacroClient(t, t).entries()], ["win_index"])

    def test_splunkd_text_leaves_valid_utf8_unchanged(self):
        self.assertEqual(splunkd_text("Žluťoučký kůň".encode("utf-8")), "Žluťoučký kůň")

    def test_invalid_json_error_names_the_request(self):
        with self.assertRaises(StorageError) as ctx:
            Fixed({LOOKUP_FILES: b"<html>not json</html>"}).json("GET", LOOKUP_FILES)
        self.assertEqual(ctx.exception.message, "invalid JSON from splunkd (GET %s)" % LOOKUP_FILES)
        self.assertEqual(ctx.exception.details["path"], LOOKUP_FILES)


if __name__ == "__main__":
    unittest.main()
