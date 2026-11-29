import io
import json
import unittest
import zipfile

import helpers  # noqa: F401  (sets sys.path)
from splunk_ucm.content import yamlsafe
from splunk_ucm.content.sigma import package as P
from splunk_ucm.content.sigma import profiles
from splunk_ucm.errors import ValidationError

RULE = """title: Suspicious Whoami
id: 11111111-1111-4111-8111-111111111111
status: stable
description: A hand-written test rule.
author: Test Author, Second Author
date: 2024-01-02
logsource:
    category: process_creation
    product: windows
detection:
    selection:
        Image|endswith: '\\whoami.exe'
    condition: selection
level: high
"""


def rule_text(rid, title="Rule", extra="", logsource="    product: windows\n    category: process_creation\n"):
    return ("title: %s\nid: %s\nstatus: test\nlogsource:\n%sdetection:\n    selection:\n        a: b\n"
            "    condition: selection\nlevel: high\n%s" % (title, rid, logsource, extra))


def make_zip(members, version="Release Date: 2026-07-01\n"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        if version is not None:
            zf.writestr("version.txt", version)
        for name, text in members.items():
            zf.writestr(name, text)
    return buf.getvalue()


class YamlSafeTest(unittest.TestCase):
    def test_a_plain_rule_loads_and_dates_stay_strings(self):
        rule = yamlsafe.load(RULE)
        self.assertEqual(rule["id"], "11111111-1111-4111-8111-111111111111")
        self.assertEqual(rule["date"], "2024-01-02")
        self.assertEqual(rule["detection"]["selection"]["Image|endswith"], "\\whoami.exe")
        self.assertEqual(yamlsafe.load(RULE.encode("utf-8"))["title"], "Suspicious Whoami")

    def test_anchors_aliases_merge_keys_and_duplicate_keys_are_refused(self):
        cases = {
            "anchor": "a: &x 1\nb: 2\n",
            "alias": "a: &x [1]\nb: *x\n",
            "merge": "base: {a: 1}\nb:\n  <<: {c: 2}\n",
            "duplicate": "a: 1\na: 2\n",
            "non string key": "1: a\n",
        }
        for name, text in cases.items():
            with self.assertRaises(ValidationError, msg=name):
                yamlsafe.load(text)

    def test_tags_other_than_the_plain_ones_are_refused(self):
        for text in ("a: !!python/object/apply:os.system ['id']\n", "a: !custom x\n", "a: !!python/name:os.system\n"):
            with self.assertRaises(ValidationError, msg=text):
                yamlsafe.load(text)

    def test_size_depth_node_and_encoding_limits(self):
        with self.assertRaises(ValidationError):
            yamlsafe.load("a: " + "x" * yamlsafe.MAX_DOCUMENT_BYTES + "\n")
        with self.assertRaises(ValidationError):
            yamlsafe.load("[" * (yamlsafe.MAX_DEPTH + 2) + "]" * (yamlsafe.MAX_DEPTH + 2))
        with self.assertRaises(ValidationError):
            yamlsafe.load("a: [" + ",".join(["1"] * (yamlsafe.MAX_NODES + 1)) + "]")
        with self.assertRaises(ValidationError):
            yamlsafe.load(b"a: \xff\xfe\n")
        with self.assertRaises(ValidationError):
            yamlsafe.load("a: \x00\n")
        with self.assertRaises(ValidationError):
            yamlsafe.load("a: [unclosed\n")


class PackageTest(unittest.TestCase):
    def test_a_pack_becomes_a_bundle_with_categories_by_folder(self):
        body = make_zip({
            "rules/windows/process_creation/a.yml": RULE,
            "rules/linux/process_creation/b.yml": rule_text("22222222-2222-4222-8222-222222222222"),
            "rules-emerging-threats/2024/c.yml": rule_text("33333333-3333-4333-8333-333333333333"),
        })
        bundle, report = P.build_bundle(body, "r2026-07-01", "core")
        self.assertEqual(bundle["provider"], "sigma")
        self.assertEqual(bundle["source_ref"], "sigma:r2026-07-01:core")
        self.assertEqual({c["slug"] for c in bundle["categories"]}, {"windows", "linux", "emerging-threats"})
        self.assertEqual(report["records"], 3)
        self.assertEqual(report["release_date"], "2026-07-01")
        record = next(r for r in bundle["records"] if r["record_id"].startswith("1111"))
        self.assertEqual(json.loads(record["content"])["author"], "Test Author, Second Author")
        self.assertIn("Detection Rule License", bundle["notices"]["components"][0]["license"])

    def test_unusable_rules_are_skipped_and_counted_not_fatal(self):
        body = make_zip({
            "rules/windows/ok.yml": RULE,
            "rules/windows/dup.yml": RULE,
            "rules/windows/badid.yml": rule_text("not-a-uuid"),
            "rules/windows/notrule.yml": "title: only a title\n",
            "rules/windows/broken.yml": "a: [unclosed\n",
            "rules/windows/alias.yml": rule_text("44444444-4444-4444-8444-444444444444", extra="x: &a 1\ny: *a\n"),
            "rules/windows/readme.txt": "ignored",
            "other/windows/x.yml": RULE,
        })
        _, report = P.build_bundle(body, "r2026-07-01", "core")
        self.assertEqual(report["records"], 1)
        self.assertEqual(report["skipped"], {"duplicate_id": 1, "invalid_id": 1, "not_a_rule": 1,
                                             "unexpected_path": 1, "unreadable_yaml": 2})

    def test_hostile_archives_are_refused(self):
        with self.assertRaises(ValidationError):
            P.build_bundle(b"not a zip", "r2026-07-01", "core")
        with self.assertRaises(ValidationError):
            P.build_bundle(make_zip({}), "r2026-07-01", "core")
        traversal = make_zip({"rules/../../etc/x.yml": RULE, "/abs/x.yml": RULE, "rules/windows/ok.yml": RULE})
        bundle, report = P.build_bundle(traversal, "r2026-07-01", "core")
        self.assertEqual((report["records"], report["skipped"]), (1, {"unexpected_path": 2}))

    def test_member_count_and_size_caps(self):
        many = make_zip({"rules/windows/r%d.yml" % i: "x: 1\n" for i in range(P.MAX_MEMBERS + 1)}, version=None)
        with self.assertRaises(ValidationError) as ctx:
            P.build_bundle(many, "r2026-07-01", "core")
        self.assertIn("too many", ctx.exception.message)
        big = make_zip({"rules/windows/big.yml": RULE + "# " + "x" * P.MAX_MEMBER_BYTES + "\n",
                        "rules/windows/ok.yml": RULE.replace("1111", "5555")})
        _, report = P.build_bundle(big, "r2026-07-01", "core")
        self.assertEqual(report["skipped"], {"too_large": 1})


class ProfileTest(unittest.TestCase):
    def test_log_sources_map_to_sourcetype_and_event_filter(self):
        first = profiles.profiles_for({"product": "windows", "category": "process_creation"})
        self.assertEqual(first[0].key, "sysmon:process_creation")
        self.assertIn('EventCode=1', first[0].prefix)
        self.assertEqual(first[1].key, "windows-security:4688")
        self.assertEqual(first[1].mapping()["Image"], "NewProcessName")
        self.assertFalse(first[1].supports(["Image", "OriginalFileName"]))
        self.assertTrue(first[1].supports(["Image", "CommandLine"]))
        self.assertEqual(profiles.profiles_for({"product": "aws", "service": "cloudtrail"})[0].sourcetypes,
                         ("aws:cloudtrail",))
        self.assertEqual(profiles.profiles_for({"product": "windows", "service": "security"})[0].mapping(),
                         {"EventID": "EventCode"})

    def test_windows_channels_are_selected_as_the_stock_add_ons_index_them(self):
        """D-089: the Windows and Sysmon add-ons index sourcetype XmlWinEventLog with the channel in source and rename
        the per-channel sourcetypes at search time, so sourcetype="XmlWinEventLog:<channel>" never matches."""
        cases = {
            ("process_creation", ""): 'sourcetype="XmlWinEventLog" source="XmlWinEventLog:Microsoft-Windows-Sysmon/Operational" EventCode=1',
            ("ps_script", ""): 'sourcetype="XmlWinEventLog" source="XmlWinEventLog:Microsoft-Windows-PowerShell/Operational" EventCode=4104',
            ("", "security"): 'sourcetype="XmlWinEventLog" source="XmlWinEventLog:Security"',
            ("", "windefend"): 'sourcetype="XmlWinEventLog" source="XmlWinEventLog:Microsoft-Windows-Windows Defender/Operational"',
        }
        for (category, service), prefix in cases.items():
            ls = {"product": "windows", "category": category, "service": service}
            self.assertEqual(profiles.profiles_for(ls)[0].prefix, prefix, ls)
        self.assertEqual(profiles.profiles_for({"product": "windows", "category": "process_creation"})[1].prefix,
                         'sourcetype="XmlWinEventLog" source="XmlWinEventLog:Security" EventCode=4688')
        for key in profiles.profile_keys():
            if key.startswith(("sysmon:", "windows-")):
                continue
            self.assertIn(key, ("aws-cloudtrail", "okta"))
        windows = [p for cat in ("process_creation", "dns_query", "registry_set")
                   for p in profiles.profiles_for({"product": "windows", "category": cat})]
        windows += [profiles.profiles_for({"product": "windows", "service": s})[0]
                    for s in ("security", "system", "application", "sysmon", "windefend", "powershell", "taskscheduler")]
        for p in windows:
            self.assertEqual(p.sourcetypes, ("XmlWinEventLog",), p.key)
            self.assertTrue(p.source.startswith("XmlWinEventLog:"), p.key)
            self.assertNotIn('sourcetype="XmlWinEventLog:', p.prefix)

    def test_a_translated_windows_rule_requires_the_sourcetype_the_add_ons_index(self):
        from splunk_ucm.spl.analysis import analyze
        p = profiles.profiles_for({"product": "windows", "category": "process_creation"})[0]
        analysis = analyze(p.prefix + ' Image="*\\\\whoami.exe"')
        self.assertEqual([v.value for v in analysis.sourcetypes if not v.negated], ["XmlWinEventLog"])

    def test_unknown_log_sources_have_no_profile(self):
        for ls in ({"product": "linux", "category": "process_creation"}, {"product": "windows", "category": "nope"},
                   {"product": "windows", "category": "process_creation", "service": "x"}, {}, None, "windows"):
            self.assertEqual(profiles.profiles_for(ls), [], ls)
        self.assertGreaterEqual(len(set(profiles.profile_keys())), 20)


if __name__ == "__main__":
    unittest.main()
