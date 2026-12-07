import hashlib
import io
import json
import unittest
import zipfile

import helpers  # noqa: F401  (sets sys.path)
from splunk_ucm.audit import AuditService
from splunk_ucm.content import sync as S
from splunk_ucm.content.http import HttpConfig, HttpFetcher
from splunk_ucm.content.registry import check_provider_ref, remote_provider, remote_provider_ids
from splunk_ucm.content.sigma import normalizer as sn
from splunk_ucm.content.sigma.release import (PACKS, SigmaReleaseConfig, SigmaReleaseProvider, check_tag,
                                               pack_asset)
from splunk_ucm.errors import IntegrityError, NotFoundError, ProviderError, ValidationError
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.kvstore import InMemoryStore


API = "https://api.github.com/repos/SigmaHQ/sigma/"
ASSET = "sigma_core.zip"
ID_A = "11111111-1111-4111-8111-111111111111"
ID_B = "22222222-2222-4222-8222-222222222222"
ID_C = "33333333-3333-4333-8333-333333333333"
ID_D = "44444444-4444-4444-8444-444444444444"


def rule(rid, title, det, author="Jane Doe, John \"JD\" Roe", status="stable", logsource=None):
    return {"title": title, "id": rid, "status": status, "author": author, "level": "high",
            "description": "hand-written", "date": "2024-01-02",
            "tags": ["attack.execution", "attack.t1059.001"], "references": ["https://example.org/a"],
            "logsource": logsource or {"category": "process_creation", "product": "windows"}, "detection": det}


class Resp:
    def __init__(self, body, status=200):
        self.status = status
        self.headers = {}
        self._buf = io.BytesIO(body)

    def read(self, n=-1):
        return self._buf.read(n)

    def close(self):
        pass


def make_zip(members):
    """Fixed entry timestamps: writestr(name, text) stamps the clock, so two builds a second apart differ in bytes."""
    buf = io.BytesIO()
    stamp = (2026, 7, 1, 0, 0, 0)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, text in [("version.txt", "Release Date: 2026-07-01\n")] + list(members.items()):
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, text)
    return buf.getvalue()


def yaml_of(data):
    return json.dumps(data)


def pack_bytes():
    members = {
        "rules/windows/process_creation/a.yml": yaml_of(rule(ID_A, "Whoami", {
            "selection": {"Image|endswith": "\\whoami.exe", "CommandLine|contains": "/all"},
            "condition": "selection"})),
        "rules/windows/process_creation/b.yml": yaml_of(rule(ID_B, "Timeframe", {
            "selection": {"Image|endswith": "\\x.exe"}, "timeframe": "5m", "condition": "selection"},
            status="experimental")),
        "rules/linux/auditd/c.yml": yaml_of(rule(ID_C, "Linux thing", {
            "selection": {"a": "b"}, "condition": "selection"}, logsource={"product": "linux", "service": "auditd"})),
        "rules/cloud/aws/d.yml": yaml_of(rule(ID_D, "Cloud thing", {
            "selection": {"eventName": "DeleteTrail"}, "condition": "selection"}, status="deprecated",
            logsource={"product": "aws", "service": "cloudtrail"})),
    }
    return make_zip(members)


class FakeRelease:
    def __init__(self, tag="r2026-07-01", package=None, digest="auto", size="auto", asset=ASSET):
        self.tag = tag
        self.package = package if package is not None else pack_bytes()
        self.digest = ("sha256:" + hashlib.sha256(self.package).hexdigest()) if digest == "auto" else digest
        self.size = len(self.package) if size == "auto" else size
        self.asset = asset
        self.calls = []
        self.download_body = None

    def release(self, tag=None):
        asset = {"name": self.asset, "size": self.size, "browser_download_url": "https://evil.example/x.zip"}
        if self.digest is not None:
            asset["digest"] = self.digest
        return {"tag_name": tag or self.tag, "draft": False, "prerelease": False, "assets": [asset]}

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.calls.append(url)
        if url == API + "releases/latest":
            return Resp(json.dumps(self.release()).encode())
        if url.startswith(API + "releases/tags/"):
            return Resp(json.dumps(self.release(url.rsplit("/", 1)[1])).encode())
        if url == "https://github.com/SigmaHQ/sigma/releases/download/%s/%s" % (self.tag, self.asset):
            return Resp(self.download_body if self.download_body is not None else self.package)
        raise AssertionError("unexpected request " + url)

    @property
    def downloads(self):
        return [c for c in self.calls if "/releases/download/" in c]


def provider(fake, ref="", pack="core", **cfg):
    config = SigmaReleaseConfig(ref=ref, pack=pack, asset_name=pack_asset(pack), **cfg)
    fetcher = HttpFetcher(HttpConfig(allowed_hosts=["api.github.com", "github.com"]), sleep=lambda s: None,
                          opener=fake)
    return SigmaReleaseProvider(config, fetcher=fetcher)


def run_sync(store, prov, cats=None, force=False):
    svc = S.SyncService(store, AuditService(store))
    job = S.new_job("alice", "sigma", cats or ["1", "2", "4"], force=force)
    svc.enqueue(job)
    return svc.run(job, prov)


def normalized(package):
    """Every rule of the package as ``UseCase.to_dict()``, read the way a sync reads it."""
    prov = provider(FakeRelease(package=package))
    manifest = prov.get_manifest()
    norm = prov.normalizer()
    out = {}
    for cat in manifest.categories:
        category = norm.normalize_category(cat)
        for listing in prov.list_records(manifest, cat):
            record = prov.fetch_record(manifest, cat, listing)
            out[listing.record_id] = norm.normalize(record, category, manifest, "2026-01-01T00:00:00Z").to_dict()
    return out


class SigmaNormalizerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = InMemoryStore()
        cls.result = run_sync(cls.store, provider(FakeRelease()))
        cls.docs = normalized(pack_bytes())

    def test_the_sync_succeeds_and_keeps_every_rule(self):
        self.assertEqual(self.result["status"], "succeeded", self.result["errors"])
        self.assertEqual(self.result["totals"]["added"], 4)
        self.assertEqual(set(self.docs), {ID_A, ID_B, ID_C, ID_D})
        self.assertEqual(self.store.count(C.CATALOG), 4)

    def test_every_translated_search_ends_with_the_attribution_eval(self):
        for rid in (ID_A, ID_D):
            doc = self.docs[rid]
            self.assertTrue(doc["spl"], rid)
            tail = doc["spl"].split(" | eval ")[-1]
            for name in ("sigma_rule", "sigma_rule_id", "sigma_author", "sigma_license", "sigma_link"):
                self.assertIn(name + "=", tail, (rid, name))
            self.assertIn('sigma_rule_id="%s"' % rid, tail)
            self.assertIn("DRL 1.1", tail)
            for variant in doc.get("spl_variants") or []:
                self.assertIn("sigma_author=", variant["spl"])

    def test_author_quotes_are_escaped_and_the_link_points_at_the_release_file(self):
        doc = self.docs[ID_A]
        self.assertIn('sigma_author="Jane Doe, John \\"JD\\" Roe"', doc["spl"])
        link = "https://github.com/SigmaHQ/sigma/blob/r2026-07-01/rules/windows/process_creation/a.yml"
        self.assertIn('sigma_link="%s"' % link, doc["spl"])
        extras = doc["provider_extras"]["sigma"]
        self.assertEqual((extras["author"], extras["rule_link"]), ("Jane Doe, John \"JD\" Roe", link))
        self.assertIn("Detection Rule License", extras["license"])

    def test_translated_search_uses_the_profile_and_a_second_profile_becomes_a_variant(self):
        doc = self.docs[ID_A]
        self.assertTrue(doc["spl"].startswith('sourcetype="XmlWinEventLog" '
                                              'source="XmlWinEventLog:Microsoft-Windows-Sysmon/Operational" EventCode=1 '),
                        doc["spl"])
        self.assertIn('Image="*\\\\whoami.exe"', doc["spl"])
        self.assertEqual(doc["provider_extras"]["sigma"]["translation"]["status"], "translated")
        self.assertEqual(len(doc["spl_variants"]), 1)
        self.assertIn("NewProcessName=", doc["spl_variants"][0]["spl"])
        self.assertIn("EventCode=4688", doc["spl_variants"][0]["spl"])

    def test_untranslatable_and_unprofiled_rules_have_no_search_and_say_why(self):
        timeframe = self.docs[ID_B]
        self.assertEqual(timeframe["spl"], "")
        translation = timeframe["provider_extras"]["sigma"]["translation"]
        self.assertEqual((translation["status"], translation["code"]), ("unsupported", "timeframe"))
        linux = self.docs[ID_C]
        self.assertEqual(linux["spl"], "")
        self.assertEqual(linux["provider_extras"]["sigma"]["translation"]["status"], "no_profile")
        for doc in (timeframe, linux):
            self.assertIn("untranslated", doc["quality_flags"])

    def test_upstream_status_becomes_a_quality_flag_and_categories_follow_folders(self):
        self.assertIn("experimental_upstream", self.docs[ID_B]["quality_flags"])
        self.assertIn("deprecated_upstream", self.docs[ID_D]["quality_flags"])
        self.assertNotIn("untranslated", self.docs[ID_A]["quality_flags"])
        names = {d["provenance"]["provider_record_id"]: d["category_name"] for d in self.docs.values()}
        self.assertEqual((names[ID_A], names[ID_C], names[ID_D]), ("Windows", "Linux", "Cloud"))
        self.assertEqual(self.docs[ID_A]["framework_mappings"][0]["object_id"], "T1059.001")
        self.assertEqual(self.docs[ID_A]["criticality"], "high")

    def test_category_slugs_by_path(self):
        self.assertEqual(sn.category_slug_for("rules-emerging-threats/2024/x.yml"), "emerging-threats")
        self.assertEqual(sn.category_slug_for("rules/identity/okta/x.yml"), "identity")
        self.assertEqual(sn.category_slug_for("rules/unknown/x.yml"), "other")
        self.assertEqual(sn.category_slug_for("rules/x.yml"), "other")

    def test_attribution_eval_cannot_be_broken_by_the_rule_text(self):
        text = sn.attribution_eval('t" | delete', "id", 'a\\" | x', "l")
        self.assertEqual(text.count(" | eval "), 1)
        self.assertNotIn('" | delete', text.replace('\\" | delete', ""))

    def test_an_overlong_author_makes_the_rule_untranslated_rather_than_unattributed(self):
        det = {"selection": {"Image|endswith": "\\x.exe"}, "condition": "selection"}
        body = make_zip({"rules/windows/a.yml": yaml_of(rule(ID_A, "Long", det, author="A" * 1500))})
        doc = normalized(body)[ID_A]
        self.assertEqual(doc["spl"], "")
        self.assertEqual(doc["provider_extras"]["sigma"]["translation"]["code"], "author_too_long")


class SigmaReleaseProviderTest(unittest.TestCase):
    def test_manifest_comes_from_the_api_alone_and_names_the_pack(self):
        fake = FakeRelease()
        m = provider(fake).get_manifest()
        self.assertEqual((m.provider, m.provider_version, m.pin_ref), ("sigma", "r2026-07-01", "r2026-07-01"))
        self.assertTrue(m.source_ref.startswith("sigma-release:r2026-07-01:sha256:"))
        self.assertTrue(m.source_ref.endswith(":core"))
        self.assertEqual([c.slug for c in m.categories][:3], ["windows", "linux", "macos"])
        self.assertEqual((fake.downloads, len(fake.calls)), ([], 1))

    def test_the_pack_changes_the_asset_and_the_category_tokens(self):
        fake = FakeRelease(asset="sigma_core+.zip")
        prov = provider(fake, pack="core+")
        self.assertEqual(prov.config.asset_name, "sigma_core+.zip")
        self.assertTrue(prov.get_manifest().categories[0].tree_sha.startswith("sigma-release:r2026-07-01:"))
        self.assertIn(":core+:", prov.get_manifest().categories[0].tree_sha)

    def test_a_package_that_cannot_be_read_is_downloaded_once_per_run(self):
        """Unreadable content does not change between categories; CI showed three downloads for one release (0.22.2)."""
        fake = FakeRelease(package=make_zip({"readme.md": "not a rule"}))
        prov = provider(fake)
        manifest = prov.get_manifest()
        messages = []
        for category in manifest.categories[:3]:
            with self.assertRaises(ProviderError) as ctx:
                prov.list_records(manifest, category)
            messages.append(ctx.exception.message)
        self.assertEqual(len(fake.downloads), 1)
        self.assertEqual(messages, ["the downloaded package could not be read: the package holds no Sigma rules"] * 3)
        fake = FakeRelease(package=make_zip({"readme.md": "not a rule"}))
        run_sync(InMemoryStore(), provider(fake))
        self.assertEqual(len(fake.downloads), 1)

    def test_a_download_that_fails_the_integrity_check_is_tried_again(self):
        fake = FakeRelease(digest="sha256:" + "0" * 64)
        prov = provider(fake)
        manifest = prov.get_manifest()
        for _ in range(2):
            with self.assertRaises(IntegrityError):
                prov.list_records(manifest, manifest.categories[0])
        self.assertEqual(len(fake.downloads), 2)

    def test_an_unchanged_release_costs_one_api_call(self):
        store = InMemoryStore()
        first = FakeRelease()
        run_sync(store, provider(first))
        self.assertEqual(len(first.downloads), 1)
        second = FakeRelease()
        result = run_sync(store, provider(second))
        self.assertEqual((second.downloads, len(second.calls)), ([], 1))
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["totals"]["added"] + result["totals"]["updated"], 0)
        forced = FakeRelease()
        run_sync(store, provider(forced), force=True)
        self.assertEqual(len(forced.downloads), 1)

    def test_a_different_pack_is_not_treated_as_unchanged(self):
        store = InMemoryStore()
        run_sync(store, provider(FakeRelease()))
        other = FakeRelease(asset="sigma_core+.zip")
        run_sync(store, provider(other, pack="core+"))
        self.assertEqual(len(other.downloads), 1)

    def test_missing_digest_is_refused_before_any_download(self):
        fake = FakeRelease(digest=None)
        with self.assertRaises(IntegrityError) as ctx:
            provider(fake).get_manifest()
        self.assertIn("no sha256 digest", ctx.exception.message)
        for bad in ("md5:abcd", "sha256:short"):
            with self.assertRaises(IntegrityError):
                provider(FakeRelease(digest=bad)).get_manifest()
        self.assertEqual(fake.downloads, [])

    def test_digest_mismatch_is_refused_before_parsing_and_stores_nothing(self):
        tampered = FakeRelease()
        body = bytearray(tampered.package)
        body[-5] ^= 0xFF
        tampered.download_body = bytes(body)
        prov = provider(tampered)
        with self.assertRaises(IntegrityError) as ctx:
            prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])
        self.assertIn("sha256", ctx.exception.message)
        store = InMemoryStore()
        self.assertEqual(run_sync(store, provider(tampered))["status"], "failed")
        self.assertEqual(store.count(C.CATALOG), 0)
        grown = FakeRelease()
        grown.download_body = grown.package + b"x"
        prov = provider(grown)
        with self.assertRaises(IntegrityError):
            prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])

    def test_a_package_that_is_not_a_zip_is_a_provider_error(self):
        fake = FakeRelease(package=b"definitely not a zip")
        prov = provider(fake)
        with self.assertRaises(ProviderError):
            prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])

    def test_download_url_is_built_from_configuration_not_from_the_api(self):
        fake = FakeRelease()
        prov = provider(fake)
        prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])
        self.assertEqual(fake.downloads, ["https://github.com/SigmaHQ/sigma/releases/download/r2026-07-01/" + ASSET])
        self.assertTrue(all("evil.example" not in c for c in fake.calls))

    def test_asset_must_exist_and_be_within_the_size_limit(self):
        with self.assertRaises(NotFoundError):
            provider(FakeRelease(asset="other.zip")).get_manifest()
        with self.assertRaises(ProviderError):
            provider(FakeRelease(), max_package_bytes=1024).get_manifest()

    def test_pinned_tag_uses_the_tag_endpoint_and_a_different_release_is_refused(self):
        fake = FakeRelease()
        self.assertEqual(provider(fake, ref="r2026-07-01").get_manifest().requested_ref, "r2026-07-01")
        self.assertTrue(fake.calls[0].endswith("releases/tags/r2026-07-01"))
        wrong = FakeRelease(tag="r2026-04-01")
        wrong.release = lambda tag=None, f=wrong: FakeRelease.release(f, "r2026-04-01")
        with self.assertRaises(ProviderError):
            provider(wrong, ref="r2026-07-01").get_manifest()

    def test_version_pins_must_be_release_tags(self):
        for ok in ("", "r2026-07-01"):
            check_tag(ok)
        for bad in ("main", "v1.2.3", "2026-07-01", "r2026-7-1", "r2026-07-01-rc", "../x", "r2026-07-01/../x"):
            with self.assertRaises(ValidationError, msg=bad):
                check_tag(bad)
            with self.assertRaises(ValidationError, msg=bad):
                check_provider_ref("sigma", bad, {})
            with self.assertRaises(ProviderError, msg=bad):
                SigmaReleaseConfig(ref=bad).validate()

    def test_the_pack_must_be_known_and_match_the_asset(self):
        self.assertEqual(sorted(PACKS), ["all", "core", "core+", "core++", "emerging_threats"])
        with self.assertRaises(ValidationError):
            pack_asset("everything")
        with self.assertRaises(ValidationError):
            SigmaReleaseConfig(pack="nope").validate()
        with self.assertRaises(ValidationError):
            SigmaReleaseConfig(pack="core", asset_name="sigma_all_rules.zip").validate()

    def test_registry_builds_the_provider_and_keeps_hosts_on_the_allowlist(self):
        self.assertIn("sigma", remote_provider_ids())
        built = remote_provider("sigma", {})
        self.assertIsInstance(built, SigmaReleaseProvider)
        self.assertEqual(built.config.pack, "core")
        self.assertEqual(remote_provider("sigma", {"pack": "core++"}).config.asset_name, "sigma_core++.zip")
        with self.assertRaises(ValidationError):
            remote_provider("sigma", {"pack": "bogus"})
        with self.assertRaises(ValidationError):
            remote_provider("sigma", {"api_base": "https://ghe.example.com/api/v3"})


class ProviderInfoWordingTest(unittest.TestCase):
    """D-089: the Administration page showed ESCU's release wording (Splunk, Apache 2.0) for Sigma."""

    def test_each_release_source_describes_itself(self):
        from splunk_ucm.content.registry import PROVIDER_INFO
        releases = {pid: info for pid, info in PROVIDER_INFO.items() if info["unit"] == "release"}
        self.assertEqual(sorted(releases), ["escu", "sigma"])
        self.assertIn("Apache License 2.0", releases["escu"]["release_note"])
        sigma = releases["sigma"]["release_note"]
        self.assertIn("Detection Rule License 1.1", sigma)
        self.assertIn("SigmaHQ/sigma", sigma)
        for other in ("DA-ESS-ContentUpdate", "Splunk's", "Apache"):
            self.assertNotIn(other, sigma)


if __name__ == "__main__":
    unittest.main()
