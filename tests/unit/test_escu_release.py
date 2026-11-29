import datetime
import hashlib
import io
import json
import os
import tarfile
import unittest

import helpers  # noqa: F401  (sets sys.path)
from splunk_ucm.api.app import CAP_MANAGE_CONTENT, Context, Request, build_router
from splunk_ucm.audit import AuditService
from splunk_ucm.config import AppConfig
from splunk_ucm.content import sync as S
from splunk_ucm.content.escu.package import build_bundle
from splunk_ucm.content.escu.release import EscuReleaseConfig, EscuReleaseProvider, check_tag
from splunk_ucm.content.http import HttpConfig, HttpFetcher
from splunk_ucm.content.importer import BundleImportService
from splunk_ucm.content.registry import check_provider_ref, remote_provider, remote_provider_ids
from splunk_ucm.content.worker import SyncWorker
from splunk_ucm.errors import IntegrityError, NotFoundError, ProviderError, ValidationError
from splunk_ucm.storage import collections as C
from splunk_ucm.storage.kvstore import InMemoryStore
from splunk_ucm.storage.transport import SplunkdTransport

FIXTURE = os.path.join(os.path.dirname(__file__), "..", "fixtures", "escu", "DA-ESS-ContentUpdate")
API = "https://api.github.com/repos/splunk/security_content/"
ASSET = "DA-ESS-ContentUpdate-latest.tar.gz"


def package_bytes(extra=None):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for root, _, files in os.walk(FIXTURE):
            for name in sorted(files):
                full = os.path.join(root, name)
                tar.add(full, arcname=os.path.relpath(full, os.path.dirname(FIXTURE)))
        for info, data in (extra or []):
            tar.addfile(info, io.BytesIO(data) if data is not None else None)
    return buf.getvalue()


class Resp:
    def __init__(self, body, status=200):
        self.status = status
        self.headers = {}
        self._buf = io.BytesIO(body)

    def read(self, n=-1):
        return self._buf.read(n)

    def close(self):
        pass


class FakeRelease:
    """Answers the GitHub API and the asset download; records every request."""

    def __init__(self, tag="v6.11.1", package=None, digest="auto", size="auto", **asset_extra):
        self.tag = tag
        self.package = package if package is not None else package_bytes()
        self.digest = ("sha256:" + hashlib.sha256(self.package).hexdigest()) if digest == "auto" else digest
        self.size = len(self.package) if size == "auto" else size
        self.asset_extra = asset_extra
        self.calls = []
        self.download_body = None

    def release(self, tag=None):
        asset = {"name": ASSET, "size": self.size,
                 "browser_download_url": "https://evil.example/x.tar.gz"}
        if self.digest is not None:
            asset["digest"] = self.digest
        asset.update(self.asset_extra)
        return {"tag_name": tag or self.tag, "draft": False, "prerelease": False, "assets": [asset]}

    def __call__(self, req, timeout=None):
        url = req.full_url
        headers = {k.lower(): v for k, v in req.header_items()}
        self.calls.append((url, headers))
        if url == API + "releases/latest":
            return Resp(json.dumps(self.release()).encode())
        if url.startswith(API + "releases/tags/"):
            return Resp(json.dumps(self.release(url.rsplit("/", 1)[1])).encode())
        if url == "https://github.com/splunk/security_content/releases/download/%s/%s" % (self.tag, ASSET):
            return Resp(self.download_body if self.download_body is not None else self.package)
        raise AssertionError("unexpected request " + url)

    @property
    def downloads(self):
        return [c for c in self.calls if "/releases/download/" in c[0]]


def provider(fake, ref="", token="", **cfg):
    config = EscuReleaseConfig(ref=ref, token=token, **cfg)
    fetcher = HttpFetcher(HttpConfig(allowed_hosts=["api.github.com", "github.com"]), sleep=lambda s: None,
                          opener=fake)
    return EscuReleaseProvider(config, fetcher=fetcher)


def run_sync(store, prov, cats=None, force=False):
    svc = S.SyncService(store, AuditService(store))
    job = S.new_job("alice", "escu", cats or ["1", "2", "4", "7"], force=force)
    svc.enqueue(job)
    return svc.run(job, prov)


class ReleaseProviderTest(unittest.TestCase):
    def test_manifest_comes_from_the_api_alone(self):
        fake = FakeRelease()
        m = provider(fake).get_manifest()
        self.assertEqual(m.provider_version, "6.11.1")
        self.assertEqual(m.pin_ref, "v6.11.1")
        self.assertEqual(m.requested_ref, "latest")
        self.assertTrue(m.source_ref.startswith("escu-release:v6.11.1:sha256:"))
        self.assertEqual([c.slug for c in m.categories][:2], ["endpoint", "network"])
        self.assertTrue(all(c.upstream_count is None and c.tree_sha for c in m.categories))
        self.assertEqual(fake.downloads, [])
        self.assertEqual(len(fake.calls), 1)

    def test_pinned_tag_uses_the_tag_endpoint_and_a_different_release_is_refused(self):
        fake = FakeRelease()
        self.assertEqual(provider(fake, ref="v6.11.1").get_manifest().requested_ref, "v6.11.1")
        self.assertTrue(fake.calls[0][0].endswith("releases/tags/v6.11.1"))
        wrong = FakeRelease(tag="v6.10.0")
        wrong.release = lambda tag=None, f=wrong: FakeRelease.release(f, "v6.10.0")
        with self.assertRaises(ProviderError):
            provider(wrong, ref="v6.11.1").get_manifest()

    def test_sync_equals_an_offline_import_of_the_same_package(self):
        remote_store, offline_store = InMemoryStore(), InMemoryStore()
        result = run_sync(remote_store, provider(FakeRelease()))
        self.assertEqual(result["status"], "succeeded", result["errors"])
        self.assertEqual(result["totals"]["added"], 4)
        bundle, _ = build_bundle(package_bytes())
        BundleImportService(S.SyncService(offline_store, AuditService(offline_store)), 50 * 1024 * 1024) \
            .import_bundle(bundle, "alice")
        keys = lambda st: sorted(d["_key"] for d in st.collections[C.CATALOG].values())
        self.assertEqual(keys(remote_store), keys(offline_store))
        self.assertEqual(len(keys(remote_store)), 4)
        sample = next(iter(remote_store.collections[C.CONTENT].values()))
        self.assertEqual(sample["provenance"]["source_url"],
                         "https://github.com/splunk/security_content/releases/tag/v6.11.1")

    def test_an_unchanged_release_downloads_nothing(self):
        store = InMemoryStore()
        first = FakeRelease()
        run_sync(store, provider(first))
        self.assertEqual(len(first.downloads), 1)
        second = FakeRelease()
        result = run_sync(store, provider(second))
        self.assertEqual(second.downloads, [])
        self.assertEqual(len(second.calls), 1)
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["totals"]["added"] + result["totals"]["updated"], 0)
        forced = FakeRelease()
        run_sync(store, provider(forced), force=True)
        self.assertEqual(len(forced.downloads), 1)

    def test_a_new_release_replaces_and_withdraws(self):
        store = InMemoryStore()
        run_sync(store, provider(FakeRelease()))
        newer = FakeRelease(tag="v6.12.0", package=package_bytes())
        result = run_sync(store, provider(newer))
        self.assertEqual(len(newer.downloads), 1)
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["provider_version"], "6.12.0")
        self.assertEqual(result["totals"]["added"], 0)

    def test_missing_digest_is_refused_before_any_download(self):
        fake = FakeRelease(digest=None)
        with self.assertRaises(IntegrityError) as ctx:
            provider(fake).get_manifest()
        self.assertIn("no sha256 digest", ctx.exception.message)
        for bad in ("md5:abcd", "sha256:short", "sha256:" + "G" * 64):
            with self.assertRaises(IntegrityError):
                provider(FakeRelease(digest=bad)).get_manifest()
        self.assertEqual(fake.downloads, [])

    def test_digest_mismatch_and_size_mismatch_are_refused_before_parsing(self):
        fake = FakeRelease()
        fake.download_body = package_bytes() + b"x"
        prov = provider(fake)
        with self.assertRaises(IntegrityError):
            prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])
        tampered = FakeRelease()
        body = bytearray(tampered.package)
        body[-5] ^= 0xFF
        tampered.download_body = bytes(body)
        prov = provider(tampered)
        with self.assertRaises(IntegrityError) as ctx:
            prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])
        self.assertIn("sha256", ctx.exception.message)
        store = InMemoryStore()
        result = run_sync(store, provider(tampered))
        self.assertEqual(result["status"], "failed")
        self.assertEqual(store.count(C.CATALOG), 0)

    def test_oversized_asset_is_refused(self):
        with self.assertRaises(ProviderError):
            provider(FakeRelease(), max_package_bytes=1024).get_manifest()
        with self.assertRaises(ProviderError):
            provider(FakeRelease(size=0)).get_manifest()

    def test_asset_must_exist_exactly_once(self):
        fake = FakeRelease(name="other.tar.gz")
        with self.assertRaises(NotFoundError):
            provider(fake).get_manifest()

    def test_download_url_is_built_from_configuration_not_from_the_api(self):
        fake = FakeRelease()
        prov = provider(fake)
        prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])
        self.assertEqual([c[0] for c in fake.downloads],
                         ["https://github.com/splunk/security_content/releases/download/v6.11.1/" + ASSET])
        self.assertTrue(all("evil.example" not in c[0] for c in fake.calls))

    def test_token_goes_to_the_api_only(self):
        fake = FakeRelease()
        prov = provider(fake, token="secret-token")
        prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])
        api, download = fake.calls[0], fake.calls[1]
        self.assertEqual(api[1].get("authorization"), "Bearer secret-token")
        self.assertNotIn("authorization", download[1])

    def test_hostile_archives_are_refused(self):
        link = tarfile.TarInfo("DA-ESS-ContentUpdate/default/savedsearches.conf")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        for package in (b"not a tar", package_bytes()[:200], self._empty_tar()):
            fake = FakeRelease(package=package)
            prov = provider(fake)
            with self.assertRaises(ProviderError):
                prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])
        fake = FakeRelease(package=self._tar_with([(link, None)]))
        prov = provider(fake)
        with self.assertRaises(ProviderError):
            prov.list_records(prov.get_manifest(), prov.get_manifest().categories[0])

    @staticmethod
    def _empty_tar():
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            info = tarfile.TarInfo("x.txt")
            tar.addfile(info, io.BytesIO(b""))
        return buf.getvalue()

    @staticmethod
    def _tar_with(members):
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            for info, data in members:
                tar.addfile(info, io.BytesIO(data) if data is not None else None)
        return buf.getvalue()

    def test_version_pins_must_be_release_tags(self):
        for ok in ("", "v6.11.1", "v10.0.0"):
            check_tag(ok)
        for bad in ("main", "6.11.1", "v6.11", "v6.11.1-rc1", "../x", "v6.11.1/../../x"):
            with self.assertRaises(ValidationError, msg=bad):
                check_tag(bad)
            with self.assertRaises(ValidationError, msg=bad):
                check_provider_ref("escu", bad, {})

    def test_configuration_cannot_point_at_other_schemes_or_odd_names(self):
        for kw in ({"api_base": "http://api.github.com"}, {"download_base": "ftp://github.com"},
                   {"owner": "a/b"}, {"asset_name": "../x"}, {"ref": "main"}):
            with self.assertRaises(ProviderError, msg=kw):
                EscuReleaseConfig(**kw).validate()

    def test_registry_builds_the_provider_and_keeps_hosts_on_the_allowlist(self):
        self.assertIn("escu", remote_provider_ids())
        self.assertIsInstance(remote_provider("escu", {}), EscuReleaseProvider)
        with self.assertRaises(ValidationError):
            remote_provider("escu", {"api_base": "https://ghe.example.com/api/v3"})
        self.assertIsInstance(remote_provider(
            "escu", {"api_base": "https://ghe.example.com", "download_base": "https://ghe.example.com",
                     "allowed_hosts": "ghe.example.com"}), EscuReleaseProvider)


class NoSplunkd(SplunkdTransport):
    def request(self, *a, **kw):
        raise AssertionError("unexpected splunkd call in unit test")


def make_ctx(store, fake=None, config=None, caps=(CAP_MANAGE_CONTENT,)):
    def factory(pid, settings, token, ref):
        if pid == "escu":
            return provider(fake or FakeRelease(), ref=ref)
        return helpers.fenre_provider(helpers.FakeGitHub())
    ctx = Context(NoSplunkd(), None, "alice", store=store, audit_store=store, config=config or AppConfig({}),
                  provider_factory=factory)
    ctx._caps = list(caps)
    return ctx


def call(ctx, method, path, query=None, body=b""):
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode("utf-8")
    resp = build_router().dispatch(ctx, Request(method, path, {k: [v] for k, v in (query or {}).items()},
                                                body, ctx.user))
    return resp.status, resp.body


class ProviderRoutesTest(unittest.TestCase):
    def setUp(self):
        self.store = InMemoryStore()

    def test_providers_list_is_built_by_the_server(self):
        status, body = call(make_ctx(self.store, caps=()), "GET", "providers")
        self.assertEqual(status, 200)
        self.assertEqual([p["id"] for p in body["providers"]], ["fenre", "escu", "sigma"])
        self.assertEqual(body["default"], "fenre")
        fenre, escu, sigma = body["providers"]
        self.assertEqual(sigma["license"], "Detection Rule License 1.1")
        self.assertEqual((fenre["license"], escu["license"]), ("MIT", "Apache-2.0"))
        self.assertEqual(escu["copyright"], "Copyright Splunk Inc.")
        self.assertTrue(escu["license_url"].startswith("https://www.apache.org/"))
        self.assertEqual(escu["configured_ref"], "latest")
        off = AppConfig({"provider:escu": {"enabled": "false"}})
        self.assertEqual([p["id"] for p in call(make_ctx(self.store, config=off), "GET", "providers")[1]["providers"]],
                         ["fenre", "sigma"])

    def test_sync_state_is_per_provider_and_defaults_to_fenre(self):
        ctx = make_ctx(self.store)
        self.assertEqual(call(ctx, "GET", "sync")[1]["provider"], "fenre")
        body = call(ctx, "GET", "sync", {"provider": "escu"})[1]
        self.assertEqual((body["provider"], body["configured_ref"]), ("escu", "latest"))
        self.assertEqual(body["provider_info"]["license"], "Apache-2.0")
        self.assertEqual(call(ctx, "GET", "sync", {"provider": "nope"})[0], 400)

    def test_manifest_and_sync_for_escu(self):
        ctx = make_ctx(self.store)
        status, body = call(ctx, "GET", "provider/manifest", {"provider": "escu"})
        self.assertEqual(status, 200, body)
        self.assertEqual((body["provider"], body["pin_ref"]), ("escu", "v6.11.1"))
        status, body = call(ctx, "POST", "sync", body={"provider": "escu", "categories": ["1"], "ref": "v6.11.1"})
        self.assertEqual((status, body["job"]["provider"], body["job"]["ref"]), (202, "escu", "v6.11.1"))
        self.assertEqual(call(ctx, "POST", "sync", body={"provider": "escu", "categories": ["1"]})[0], 400)
        events = [e["details"].get("source_ref") for e in call(ctx, "GET", "audit")[1]["events"]
                  if e["action"] == "content.provider.manifest_viewed"]
        self.assertTrue(events and events[0].startswith("escu-release:"))

    def test_escu_refuses_branches_and_unknown_providers(self):
        ctx = make_ctx(self.store)
        for ref in ("main", "v6.11", "abc1234"):
            status, body = call(ctx, "POST", "sync", body={"provider": "escu", "categories": ["1"], "ref": ref})
            self.assertEqual(status, 400, ref)
        self.assertEqual(call(ctx, "GET", "provider/manifest", {"provider": "escu", "ref": "main"})[0], 400)
        self.assertEqual(call(ctx, "POST", "sync", body={"provider": "x", "categories": ["1"]})[0], 400)

    def test_switches_apply_per_provider(self):
        cfg = AppConfig({"provider:escu": {"remote_sync_enabled": "false"}})
        ctx = make_ctx(self.store, config=cfg)
        self.assertEqual(call(ctx, "POST", "sync", body={"provider": "escu", "categories": ["1"]})[0], 409)
        self.assertEqual(call(ctx, "GET", "provider/manifest", {"provider": "escu"})[0], 409)
        self.assertEqual(call(ctx, "POST", "sync", body={"provider": "fenre", "categories": ["9"]})[0], 202)
        off = AppConfig({"provider:escu": {"enabled": "false"}})
        self.assertEqual(call(make_ctx(self.store, config=off), "GET", "sync", {"provider": "escu"})[0], 409)

    def test_viewers_cannot_use_the_provider_routes_that_change_or_contact(self):
        ctx = make_ctx(self.store, caps=())
        self.assertEqual(call(ctx, "GET", "provider/manifest", {"provider": "escu"})[0], 403)
        self.assertEqual(call(ctx, "POST", "sync", body={"provider": "escu", "categories": ["1"]})[0], 403)


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        self.store = InMemoryStore()
        self.now = datetime.datetime(2026, 1, 2, tzinfo=datetime.timezone.utc)

    def worker(self, config):
        return SyncWorker(self.store, config, lambda *a: None, lambda: "", lambda: True, now=lambda: self.now)

    def select(self, provider, last_attempt):
        from splunk_ucm.storage.repositories import SyncStateRepository
        repo = SyncStateRepository(self.store)
        state = repo.provider_state(provider)
        state.update({"selected_categories": ["1"], "last_attempt_at": last_attempt})
        repo.save_provider_state(state)

    def test_scheduled_sync_covers_escu_and_stays_off_by_default(self):
        self.select("escu", "2026-01-01T00:00:00Z")
        self.assertIsNone(self.worker(AppConfig({})).maybe_schedule())
        job = self.worker(AppConfig({"sync": {"schedule_interval_hours": "12"}})).maybe_schedule()
        self.assertEqual((job["provider"], job["source"]), ("escu", "schedule"))

    def test_not_due_disabled_and_fenre_first(self):
        cfg = AppConfig({"sync": {"schedule_interval_hours": "12"}})
        self.select("escu", "2026-01-01T23:00:00Z")
        self.assertIsNone(self.worker(cfg).maybe_schedule())
        self.select("escu", "2025-12-31T00:00:00Z")
        off = AppConfig({"sync": {"schedule_interval_hours": "12"}, "provider:escu": {"remote_sync_enabled": "false"}})
        self.assertIsNone(self.worker(off).maybe_schedule())
        self.select("fenre", "2025-12-31T00:00:00Z")
        self.assertEqual(self.worker(cfg).maybe_schedule()["provider"], "fenre")


if __name__ == "__main__":
    unittest.main()
