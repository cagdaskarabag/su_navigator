"""Remote ESCU source: the ``DA-ESS-ContentUpdate`` release asset of ``splunk/security_content``.

The release package is the same file the offline route reads. The transport, the digest check and the
unchanged-release shortcut are in ``release_base``; this module supplies the ESCU specifics.
"""

import dataclasses
import re
from typing import Any, Dict, List, Tuple

from ...errors import ValidationError
from ..release_base import DIGEST_RE, NAME_RE, GithubReleaseProvider, ReleaseConfig  # noqa: F401
from .normalizer import CATEGORIES, ESCU_SCHEMA, PROVIDER, EscuNormalizer, escu_validator
from .package import build_bundle

TAG_RE = re.compile(r"^v\d+\.\d+\.\d+$")
DEFAULT_ASSET = "DA-ESS-ContentUpdate-latest.tar.gz"
DEFAULT_HOSTS = ("api.github.com", "github.com", "release-assets.githubusercontent.com")


@dataclasses.dataclass
class EscuReleaseConfig(ReleaseConfig):
    owner: str = "splunk"
    repo: str = "security_content"
    asset_name: str = DEFAULT_ASSET

    tag_re = TAG_RE
    tag_message = "an ESCU version pin is a release tag such as v6.11.1"


def check_tag(ref: str) -> None:
    """Reject a version pin that is not a release tag, without any network access."""
    if ref and not TAG_RE.match(ref):
        raise ValidationError("ref must be an ESCU release tag such as v6.11.1", {"ref": ref[:200]})


class EscuReleaseProvider(GithubReleaseProvider):
    provider_id = PROVIDER
    label = "escu"
    schema = ESCU_SCHEMA

    def category_rows(self) -> List[Tuple[str, str, str, str]]:
        return [(cid, slug, name, ("Detections in the %s domain." % name.lower() if slug != "unassigned"
                                   else "Detections without a notable security domain."))
                for cid, slug, name, _ in CATEGORIES]

    def build_bundle(self, body: bytes, release: Dict[str, Any]):
        return build_bundle(body, extra_ref="")

    def make_normalizer(self) -> EscuNormalizer:
        return EscuNormalizer()

    def make_validator(self, manifest):
        return escu_validator(manifest)
