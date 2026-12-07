"""Remote sources that publish one package as a GitHub release asset (ESCU, Sigma).

The provider resolves a release through the GitHub API, downloads the one asset over the checked HTTP layer,
verifies its SHA-256 against the digest GitHub publishes **before anything is parsed**, builds the usual bundle in
memory and serves it through ``OfflineBundleProvider``. Validation, withdrawal and counts are therefore the
existing paths. A subclass supplies only what differs: tag format, package reader, categories, normalizer.

* No digest from the API: refused (fail closed). The operator pins a newer tag or imports offline.
* An unchanged release (same tag and digest) costs one API call: the category tokens are derived from the
  release, so the sync service reports "unchanged" and nothing is downloaded.
* The owner, repository, asset name and hosts come from configuration, never from a request. The download
  URL is built from them; the URL the API reports is not followed. The token is sent to the API only.
"""

import dataclasses
import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urlparse

from ..errors import IntegrityError, NotFoundError, ProviderError, ValidationError
from ..util import utc_now_iso
from .bundle import OfflineBundleProvider
from .http import HttpConfig, HttpFetcher
from .provider import (ContentProvider, ProviderCategory, ProviderManifest, ProviderRecord,
                       RecordListing)

DIGEST_RE = re.compile(r"^sha256:([0-9a-f]{64})$")
NAME_RE = re.compile(r"^[A-Za-z0-9_.+-]{1,100}$")


@dataclasses.dataclass
class ReleaseConfig:
    owner: str = ""
    repo: str = ""
    ref: str = ""
    api_base: str = "https://api.github.com"
    download_base: str = "https://github.com"
    asset_name: str = ""
    max_package_bytes: int = 64 * 1024 * 1024
    token: str = ""

    tag_re = re.compile(r"^v\d+\.\d+\.\d+$")
    tag_message = "a release tag"

    def validate(self) -> None:
        for name in ("owner", "repo", "asset_name"):
            if not NAME_RE.match(getattr(self, name)):
                raise ProviderError("invalid %s" % name)
        if self.ref and not self.tag_re.match(self.ref):
            raise ProviderError("invalid ref: %s" % self.tag_message)
        for name in ("api_base", "download_base"):
            parsed = urlparse(getattr(self, name))
            if parsed.scheme != "https" or not parsed.hostname:
                raise ProviderError("%s must be an https URL" % name)
        if not 1 <= self.max_package_bytes <= 256 * 1024 * 1024:
            raise ProviderError("max_package_mb must be 1..256")


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


class GithubReleaseProvider(ContentProvider):
    """One release asset as a content source. Subclasses set the class attributes and the hooks."""

    provider_id = ""
    label = ""                      # "escu" -> token prefix "escu-release"
    schema: Dict[str, Any] = {}
    tag_example = "v1.2.3"

    def __init__(self, config: ReleaseConfig, fetcher: Optional[HttpFetcher] = None,
                 http_config: Optional[HttpConfig] = None):
        config.validate()
        self.config = config
        if fetcher is None:
            hosts = [host_of(config.api_base), host_of(config.download_base)]
            fetcher = HttpFetcher(http_config or HttpConfig(allowed_hosts=hosts,
                                                            max_bytes=config.max_package_bytes))
        self.fetcher = fetcher
        self._release: Optional[Dict[str, Any]] = None
        self._inner: Optional[OfflineBundleProvider] = None
        self._unreadable: Optional[ProviderError] = None
        self._manifest: Optional[ProviderManifest] = None
        self.downloads = 0

    # -- hooks -------------------------------------------------------------
    def category_rows(self) -> List[Tuple[str, str, str, str]]:
        """``(category_id, slug, name, description)`` for every category the package can hold."""
        raise NotImplementedError

    def build_bundle(self, body: bytes, release: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Read the verified package bytes into a ``ucm-content-bundle`` and a report."""
        raise NotImplementedError

    def token_extra(self) -> str:
        """Extra text that must change the category tokens when it changes (for example the Sigma pack)."""
        return ""

    def record_url(self, record: ProviderRecord, release: Dict[str, Any]) -> str:
        return release["page"]

    def page_url(self, tag: str) -> str:
        return "https://github.com/%s/%s/releases/tag/%s" % (quote(self.config.owner), quote(self.config.repo),
                                                              quote(tag))

    def make_normalizer(self):
        raise NotImplementedError

    def make_validator(self, manifest: ProviderManifest):
        raise NotImplementedError

    def version_of(self, tag: str) -> str:
        return tag[1:] if tag.startswith("v") else tag

    # -- release resolution ------------------------------------------------
    def _api_json(self, path: str) -> Any:
        url = "%s/repos/%s/%s/%s" % (self.config.api_base.rstrip("/"), quote(self.config.owner),
                                     quote(self.config.repo), path)
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self.config.token:
            headers["Authorization"] = "Bearer " + self.config.token
        resp = self.fetcher.get(url, headers)
        try:
            return json.loads(resp.body.decode("utf-8"))
        except ValueError as exc:
            raise ProviderError("invalid JSON from provider API", {"url": url}) from exc

    def resolve_release(self) -> Dict[str, Any]:
        if self._release is not None:
            return self._release
        path = "releases/tags/" + quote(self.config.ref) if self.config.ref else "releases/latest"
        data = self._api_json(path)
        if not isinstance(data, dict):
            raise ProviderError("unexpected release response")
        tag = data.get("tag_name")
        if not isinstance(tag, str) or not self.config.tag_re.match(tag):
            raise ProviderError("release tag is not of the expected form (%s)" % self.config.tag_message,
                                {"tag": str(tag)[:50]})
        if self.config.ref and tag != self.config.ref:
            raise ProviderError("provider returned a different release than the one pinned",
                                {"pinned": self.config.ref, "returned": tag})
        if data.get("draft") is True:
            raise ProviderError("release is a draft", {"tag": tag})
        assets = [a for a in (data.get("assets") or []) if isinstance(a, dict)
                  and a.get("name") == self.config.asset_name]
        if len(assets) != 1:
            raise NotFoundError("the release has no single asset named %s" % self.config.asset_name,
                                {"tag": tag, "found": len(assets)})
        asset = assets[0]
        match = DIGEST_RE.match(str(asset.get("digest") or ""))
        if not match:
            raise IntegrityError("the release asset has no sha256 digest from the provider; refusing to download "
                                 "an unverifiable package (pin a newer tag or import offline)", {"tag": tag})
        size = asset.get("size")
        if not isinstance(size, int) or size <= 0:
            raise ProviderError("the release asset reports no size", {"tag": tag})
        if size > self.config.max_package_bytes:
            raise ProviderError("release asset exceeds the size limit",
                                {"tag": tag, "size": size, "limit": self.config.max_package_bytes})
        self._release = {"tag": tag, "digest": match.group(1), "size": size,
                         "url": "%s/%s/%s/releases/download/%s/%s" % (
                             self.config.download_base.rstrip("/"), quote(self.config.owner),
                             quote(self.config.repo), quote(tag), quote(self.config.asset_name)),
                         "page": self.page_url(tag), "published_at": str(data.get("published_at") or "")}
        return self._release

    # -- provider interface ------------------------------------------------
    def get_manifest(self) -> ProviderManifest:
        if self._manifest is not None:
            return self._manifest
        rel = self.resolve_release()
        extra = self.token_extra()
        token = "%s-release:%s:%s%s" % (self.label, rel["tag"], rel["digest"][:16], (":" + extra) if extra else "")
        cats = [ProviderCategory(
            category_id=cid, name=name, slug=slug, path="detections/" + slug, tree_sha="%s:%s" % (token, slug),
            metadata={"name": name, "description": description}, upstream_count=None)
            for cid, slug, name, description in self.category_rows()]
        self._manifest = ProviderManifest(
            provider=self.provider_id, provider_version=self.version_of(rel["tag"]),
            source_ref="%s-release:%s:sha256:%s%s" % (self.label, rel["tag"], rel["digest"],
                                                     (":" + extra) if extra else ""),
            requested_ref=self.config.ref or "latest", schema=self.schema,
            schema_version=str(self.schema.get("version", "unknown")), categories=cats,
            retrieved_at=utc_now_iso(),
            warnings=["Record counts per category are known after the package is downloaded."],
            pin_ref=rel["tag"])
        return self._manifest

    def _provider(self) -> OfflineBundleProvider:
        if self._inner is not None:
            return self._inner
        if self._unreadable is not None:
            # The release asset is immutable: a package that was downloaded and could not be read will not read
            # differently on the next category. Transient and integrity failures are not remembered; they retry.
            raise self._unreadable
        rel = self.resolve_release()
        self.downloads += 1
        resp = self.fetcher.get(rel["url"], {"Accept": "application/octet-stream"},
                                self.config.max_package_bytes)
        body = resp.body
        if len(body) != rel["size"]:
            raise IntegrityError("downloaded package size differs from the size the provider reported",
                                 {"tag": rel["tag"], "reported": rel["size"], "received": len(body)})
        if hashlib.sha256(body).hexdigest() != rel["digest"]:
            raise IntegrityError("downloaded package does not match the sha256 digest the provider published",
                                 {"tag": rel["tag"]})
        try:
            bundle, report = self.build_bundle(body, rel)
        except ValidationError as exc:
            self._unreadable = ProviderError("the downloaded package could not be read: " + exc.message, exc.details)
            raise self._unreadable from exc
        bundle["source_ref"] = self.get_manifest().source_ref
        bundle["notices"]["components"][0]["component"] += " (GitHub release %s)" % rel["tag"]
        if report.get("provider_version") not in (None, "unknown", self.version_of(rel["tag"])):
            self.get_manifest().warnings.append(
                "package content version %s differs from release tag %s" % (report["provider_version"], rel["tag"]))
        self._inner = OfflineBundleProvider(bundle, self.make_normalizer(), self.make_validator)
        self.report = report
        return self._inner

    def list_records(self, manifest: ProviderManifest, category: ProviderCategory) -> List[RecordListing]:
        return self._provider().list_records(manifest, category)

    def fetch_record(self, manifest: ProviderManifest, category: ProviderCategory,
                     listing: RecordListing) -> ProviderRecord:
        record = self._provider().fetch_record(manifest, category, listing)
        record.source_url = self.record_url(record, self.resolve_release())
        return record

    def get_use_case(self, manifest: ProviderManifest, record_id: str) -> ProviderRecord:
        record = self._provider().get_use_case(manifest, record_id)
        record.source_url = self.record_url(record, self.resolve_release())
        return record

    def normalizer(self):
        return self._normalizer_instance()

    def _normalizer_instance(self):
        if getattr(self, "_normalizer", None) is None:
            self._normalizer = self.make_normalizer()
        return self._normalizer

    def validator(self, manifest: ProviderManifest):
        return self.make_validator(manifest)
