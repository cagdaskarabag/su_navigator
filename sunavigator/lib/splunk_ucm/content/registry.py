"""Provider registry: maps provider ids to implementations and normalizers."""

from typing import Any, Callable, Dict, List
from urllib.parse import urlparse

from ..errors import ValidationError
from .bundle import OfflineBundleProvider
from .custom.normalizer import CUSTOM_SCHEMA, CustomNormalizer, custom_validator
from .escu.normalizer import EscuNormalizer, escu_validator
from .escu.release import (DEFAULT_ASSET, DEFAULT_HOSTS, EscuReleaseConfig, EscuReleaseProvider,
                            check_tag)
from .fenre.normalizer import FenreNormalizer, fenre_validation_policy
from .fenre.provider import (FenreConfig, FenreJsonProvider, check_ref_name, load_bundled_schema,
                             parse_allowed_refs)
from .http import HttpConfig
from .sigma.normalizer import SigmaNormalizer, sigma_validator
from .sigma.release import (DEFAULT_HOSTS as SIGMA_HOSTS, PACKS as SIGMA_PACKS, SigmaReleaseConfig,
                            SigmaReleaseProvider, check_tag as check_sigma_tag, pack_asset)
from .provider import ContentProvider, Normalizer, ProviderManifest
from .validation import RecordValidator

_NORMALIZERS: Dict[str, Callable[[], Normalizer]] = {"fenre": FenreNormalizer, "escu": EscuNormalizer,
                                                      "sigma": SigmaNormalizer, "custom": CustomNormalizer}


def _fenre_validator(manifest: ProviderManifest) -> RecordValidator:
    return RecordValidator(fenre_validation_policy(), manifest.schema or load_bundled_schema())


_VALIDATORS: Dict[str, Callable[[ProviderManifest], RecordValidator]] = {"fenre": _fenre_validator,
                                                                         "escu": escu_validator,
                                                                         "sigma": sigma_validator,
                                                                         "custom": custom_validator}

# What the Administration page shows about each source that can be synchronized remotely. The page builds its
# drop-down from this list (GET providers), so a further provider needs no page change.
PROVIDER_INFO: Dict[str, Dict[str, str]] = {
    "fenre": {
        "label": "Fenre use cases", "license": "MIT", "license_url": "https://opensource.org/license/mit",
        "copyright": "Copyright (c) Fenre", "source_url": "https://github.com/fenre/splunk-monitoring-use-cases",
        "ref_kind": "branch, tag or commit", "ref_hint": "Allowed branch or tag, or a commit on one (default: configured ref)",
        "unit": "commit"},
    "escu": {
        "label": "Splunk ESCU (security_content)", "license": "Apache-2.0",
        "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
        "copyright": "Copyright Splunk Inc.", "source_url": "https://github.com/splunk/security_content",
        "ref_kind": "release tag", "ref_hint": "Release tag such as v6.11.1 (default: the latest release)",
        "unit": "release",
        "release_note": "Downloads the DA-ESS-ContentUpdate release package from GitHub and checks its SHA-256 digest "
                        "before reading it. The detections are Splunk's, under the Apache License 2.0. SUNavigator is "
                        "independent and not endorsed by Splunk. An unchanged release is not downloaded again."},
    "sigma": {
        "label": "Sigma rules (SigmaHQ)", "license": "Detection Rule License 1.1",
        "license_url": "https://github.com/SigmaHQ/Detection-Rule-License/blob/main/LICENSE.Detection.Rules.md",
        "copyright": "Copyright the Sigma rule authors, named in each rule",
        "source_url": "https://github.com/SigmaHQ/sigma",
        "ref_kind": "release tag", "ref_hint": "Release tag such as r2026-07-01 (default: the latest release)",
        "unit": "release",
        "release_note": "Downloads the Sigma rule pack attached to a SigmaHQ/sigma release from GitHub and checks its "
                        "SHA-256 digest before reading it. The rules belong to their authors, named in each rule, under "
                        "the Detection Rule License 1.1; SUNavigator translates them to SPL and keeps the author and the "
                        "licence in every translated search. SUNavigator is independent and not endorsed by SigmaHQ. An "
                        "unchanged release is not downloaded again."},
}


def supported_providers():
    return sorted(_NORMALIZERS)


def remote_provider_ids() -> List[str]:
    """Providers with a remote transport, in the order the page lists them (Fenre first, as before)."""
    return list(PROVIDER_INFO)


def check_provider_ref(provider_id: str, ref: str, settings: Dict[str, Any]) -> None:
    """Refuse a version pin the provider would not accept, before any network access."""
    if provider_id == "fenre":
        check_ref_name(ref, parse_allowed_refs(settings.get("allowed_refs", "main"), settings.get("ref", "main")))
    elif provider_id == "escu":
        check_tag(ref)
    elif provider_id == "sigma":
        check_sigma_tag(ref)
    else:
        raise ValidationError("unsupported provider", {"provider": provider_id})


def normalizer_for(provider_id: str) -> Normalizer:
    try:
        return _NORMALIZERS[provider_id]()
    except KeyError:
        raise ValidationError("unsupported provider", {"provider": provider_id})


def bundle_provider(bundle: Dict[str, Any]) -> OfflineBundleProvider:
    provider_id = bundle.get("provider") if isinstance(bundle, dict) else None
    if provider_id not in _NORMALIZERS:
        raise ValidationError("unsupported provider in bundle", {"provider": provider_id})
    if provider_id == "custom":
        # A bundle of your own use cases adds and updates records; it never withdraws the ones it does not list.
        bundle = dict(bundle, partial=True, schema=CUSTOM_SCHEMA)
    return OfflineBundleProvider(bundle, normalizer_for(provider_id), _VALIDATORS[provider_id])


def remote_provider(provider_id: str, settings: Dict[str, Any], token: str = "",
                    ref_override: str = "") -> ContentProvider:
    if provider_id == "escu":
        return _escu_release_provider(settings, token, ref_override)
    if provider_id == "sigma":
        return _sigma_release_provider(settings, token, ref_override)
    if provider_id != "fenre":
        raise ValidationError("unsupported remote provider", {"provider": provider_id})
    cfg = FenreConfig(
        owner=settings.get("owner", "fenre"), repo=settings.get("repo", "splunk-monitoring-use-cases"),
        ref=ref_override or settings.get("ref", "main"),
        api_base=settings.get("api_base", "https://api.github.com"),
        raw_base=settings.get("raw_base", "https://raw.githubusercontent.com"),
        content_root=settings.get("content_root", "content"),
        schema_path=settings.get("schema_path", "schemas/uc.schema.json"),
        version_path=settings.get("version_path", "VERSION"),
        fetch_concurrency=int(settings.get("fetch_concurrency", 4)), token=token,
        allowed_refs=parse_allowed_refs(settings.get("allowed_refs", "main"), settings.get("ref", "main")))
    hosts = [urlparse(cfg.api_base).hostname or "", urlparse(cfg.raw_base).hostname or ""]
    extra = [h.strip() for h in str(settings.get("allowed_hosts", "")).split(",") if h.strip()]
    allowed = set(extra or hosts)
    if not set(hosts) <= allowed:
        raise ValidationError("provider hosts are not in allowed_hosts", {"hosts": hosts})
    http = HttpConfig(allowed_hosts=sorted(allowed), timeout=float(settings.get("timeout", 30)),
                      max_attempts=int(settings.get("max_attempts", 4)),
                      proxy_url=settings.get("proxy_url", ""), ca_bundle=settings.get("ca_bundle", ""))
    return FenreJsonProvider(cfg, http_config=http)


def _escu_release_provider(settings: Dict[str, Any], token: str, ref_override: str) -> ContentProvider:
    max_bytes = int(float(settings.get("max_package_mb", 64)) * 1024 * 1024)
    cfg = EscuReleaseConfig(
        owner=settings.get("owner", "splunk"), repo=settings.get("repo", "security_content"),
        ref=ref_override or settings.get("ref", ""),
        api_base=settings.get("api_base", "https://api.github.com"),
        download_base=settings.get("download_base", "https://github.com"),
        asset_name=settings.get("asset_name", DEFAULT_ASSET), max_package_bytes=max_bytes, token=token)
    cfg.validate()
    hosts = [urlparse(cfg.api_base).hostname or "", urlparse(cfg.download_base).hostname or ""]
    extra = [h.strip() for h in str(settings.get("allowed_hosts", "")).split(",") if h.strip()]
    allowed = set(extra or DEFAULT_HOSTS)
    if not set(hosts) <= allowed:
        raise ValidationError("provider hosts are not in allowed_hosts", {"hosts": hosts})
    http = HttpConfig(allowed_hosts=sorted(allowed), timeout=float(settings.get("timeout", 60)),
                      max_attempts=int(settings.get("max_attempts", 4)), max_bytes=max_bytes,
                      proxy_url=settings.get("proxy_url", ""), ca_bundle=settings.get("ca_bundle", ""))
    return EscuReleaseProvider(cfg, http_config=http)


def _sigma_release_provider(settings: Dict[str, Any], token: str, ref_override: str) -> ContentProvider:
    max_bytes = int(float(settings.get("max_package_mb", 32)) * 1024 * 1024)
    pack = str(settings.get("pack", "core")).strip().lower()
    cfg = SigmaReleaseConfig(
        owner=settings.get("owner", "SigmaHQ"), repo=settings.get("repo", "sigma"),
        ref=ref_override or settings.get("ref", ""),
        api_base=settings.get("api_base", "https://api.github.com"),
        download_base=settings.get("download_base", "https://github.com"),
        asset_name=pack_asset(pack), pack=pack, max_package_bytes=max_bytes, token=token)
    cfg.validate()
    hosts = [urlparse(cfg.api_base).hostname or "", urlparse(cfg.download_base).hostname or ""]
    extra = [h.strip() for h in str(settings.get("allowed_hosts", "")).split(",") if h.strip()]
    allowed = set(extra or SIGMA_HOSTS)
    if not set(hosts) <= allowed:
        raise ValidationError("provider hosts are not in allowed_hosts", {"hosts": hosts})
    http = HttpConfig(allowed_hosts=sorted(allowed), timeout=float(settings.get("timeout", 60)),
                      max_attempts=int(settings.get("max_attempts", 4)), max_bytes=max_bytes,
                      proxy_url=settings.get("proxy_url", ""), ca_bundle=settings.get("ca_bundle", ""))
    return SigmaReleaseProvider(cfg, http_config=http)
