"""Remote ESCU source: the ``DA-ESS-ContentUpdate`` release asset of ``splunk/security_content``.

The release package is the same file the offline route reads. This provider resolves a release through the
GitHub API, downloads the one asset over the checked HTTP layer, verifies its SHA-256 against the digest
GitHub publishes **before anything is parsed**, builds the usual bundle in memory and serves it through
``OfflineBundleProvider``. Validation, withdrawal and counts are therefore the existing paths.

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

from ...errors import IntegrityError, NotFoundError, ProviderError, ValidationError
from ...log import get_logger
from ...util import utc_now_iso
from .. import bundle as bundle_format
from ..bundle import OfflineBundleProvider
from ..http import HttpConfig, HttpFetcher
from ..provider import (ContentProvider, ProviderCategory, ProviderManifest, ProviderRecord,
                        RecordListing)
from .normalizer import CATEGORIES, ESCU_SCHEMA, PROVIDER, EscuNormalizer, escu_validator
from .package import build_bundle

log = get_logger(__name__)

TAG_RE = re.compile(r"^v\d+\.\d+\.\d+$")
DIGEST_RE = re.compile(r"^sha256:([0-9a-f]{64})$")
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
DEFAULT_ASSET = "DA-ESS-ContentUpdate-latest.tar.gz"
DEFAULT_HOSTS = ("api.github.com", "github.com", "release-assets.githubusercontent.com")


@dataclasses.dataclass
class EscuReleaseConfig:
    owner: str = "splunk"
    repo: str = "security_content"
    ref: str = ""
    api_base: str = "https://api.github.com"
    download_base: str = "https://github.com"
    asset_name: str = DEFAULT_ASSET
    max_package_bytes: int = 64 * 1024 * 1024
    token: str = ""

    def validate(self) -> None:
        for name in ("owner", "repo", "asset_name"):
            if not NAME_RE.match(getattr(self, name)):
                raise ProviderError("invalid %s" % name)
        if self.ref and not TAG_RE.match(self.ref):
            raise ProviderError("invalid ref: an ESCU version pin is a release tag such as v6.11.1")
        for name in ("api_base", "download_base"):
            parsed = urlparse(getattr(self, name))
            if parsed.scheme != "https" or not parsed.hostname:
                raise ProviderError("%s must be an https URL" % name)
        if not 1 <= self.max_package_bytes <= 256 * 1024 * 1024:
            raise ProviderError("max_package_mb must be 1..256")


def check_tag(ref: str) -> None:
    """Reject a version pin that is not a release tag, without any network access."""
    if ref and not TAG_RE.match(ref):
        raise ValidationError("ref must be an ESCU release tag such as v6.11.1", {"ref": ref[:200]})


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


class EscuReleaseProvider(ContentProvider):
    provider_id = PROVIDER

    def __init__(self, config: EscuReleaseConfig, fetcher: Optional[HttpFetcher] = None,
                 http_config: Optional[HttpConfig] = None):
        config.validate()
        self.config = config
        if fetcher is None:
            hosts = [_host(config.api_base), _host(config.download_base)]
            fetcher = HttpFetcher(http_config or HttpConfig(allowed_hosts=hosts,
                                                            max_bytes=config.max_package_bytes))
        self.fetcher = fetcher
        self._normalizer = EscuNormalizer()
        self._release: Optional[Dict[str, Any]] = None
        self._inner: Optional[OfflineBundleProvider] = None
        self._manifest: Optional[ProviderManifest] = None
        self.downloads = 0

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
        if not isinstance(tag, str) or not TAG_RE.match(tag):
            raise ProviderError("release tag is not of the form v<major>.<minor>.<patch>",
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
                         "page": "https://github.com/%s/%s/releases/tag/%s" % (
                             quote(self.config.owner), quote(self.config.repo), quote(tag))}
        return self._release

    # -- provider interface ------------------------------------------------
    def get_manifest(self) -> ProviderManifest:
        if self._manifest is not None:
            return self._manifest
        rel = self.resolve_release()
        token = "escu-release:%s:%s" % (rel["tag"], rel["digest"][:16])
        cats = [ProviderCategory(
            category_id=cid, name=name, slug=slug, path="detections/" + slug, tree_sha="%s:%s" % (token, slug),
            metadata={"name": name, "description": ("Detections in the %s domain." % name.lower()
                                                    if slug != "unassigned"
                                                    else "Detections without a notable security domain.")},
            upstream_count=None) for cid, slug, name, _ in CATEGORIES]
        self._manifest = ProviderManifest(
            provider=PROVIDER, provider_version=rel["tag"][1:],
            source_ref="escu-release:%s:sha256:%s" % (rel["tag"], rel["digest"]),
            requested_ref=self.config.ref or "latest", schema=ESCU_SCHEMA,
            schema_version=str(ESCU_SCHEMA.get("version", "unknown")), categories=cats,
            retrieved_at=utc_now_iso(),
            warnings=["Record counts per category are known after the package is downloaded."],
            pin_ref=rel["tag"])
        return self._manifest

    def _provider(self) -> OfflineBundleProvider:
        if self._inner is not None:
            return self._inner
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
            bundle, report = build_bundle(body, extra_ref="")
        except ValidationError as exc:
            raise ProviderError("the downloaded package could not be read: " + exc.message,
                                exc.details) from exc
        bundle["source_ref"] = self.get_manifest().source_ref
        bundle["notices"]["components"][0]["component"] += " (GitHub release %s)" % rel["tag"]
        if report["provider_version"] not in ("unknown", rel["tag"][1:]):
            self.get_manifest().warnings.append(
                "package content version %s differs from release tag %s" % (report["provider_version"], rel["tag"]))
        self._inner = OfflineBundleProvider(bundle, self._normalizer, escu_validator)
        return self._inner

    def list_records(self, manifest: ProviderManifest, category: ProviderCategory) -> List[RecordListing]:
        return self._provider().list_records(manifest, category)

    def fetch_record(self, manifest: ProviderManifest, category: ProviderCategory,
                     listing: RecordListing) -> ProviderRecord:
        record = self._provider().fetch_record(manifest, category, listing)
        record.source_url = self.resolve_release()["page"]
        return record

    def get_use_case(self, manifest: ProviderManifest, record_id: str) -> ProviderRecord:
        record = self._provider().get_use_case(manifest, record_id)
        record.source_url = self.resolve_release()["page"]
        return record

    def normalizer(self) -> EscuNormalizer:
        return self._normalizer

    def validator(self, manifest: ProviderManifest):
        return escu_validator(manifest)
