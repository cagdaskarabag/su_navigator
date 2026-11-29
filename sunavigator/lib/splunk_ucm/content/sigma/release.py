"""Remote Sigma source: a rule pack attached to a release of ``SigmaHQ/sigma``.

Sigma publishes quarterly releases with ready-made packs (``sigma_core.zip`` and the like). The release is
resolved, the pack is verified against the SHA-256 GitHub publishes, and the rules are read into a bundle.
Sigma itself advises alerting only from these packs, so ``master`` is not offered.
"""

import dataclasses
import re
from typing import Any, Dict, List, Tuple

from ...errors import ValidationError
from ..release_base import GithubReleaseProvider, ReleaseConfig
from . import normalizer as sn
from .package import build_bundle

TAG_RE = re.compile(r"^r\d{4}-\d{2}-\d{2}$")
DEFAULT_HOSTS = ("api.github.com", "github.com", "release-assets.githubusercontent.com")
DEFAULT_PACK = "core"
PACKS = {
    "core": ("sigma_core.zip", "Core: status testing or stable, level high or critical"),
    "core+": ("sigma_core+.zip", "Core+: Core plus level medium"),
    "core++": ("sigma_core++.zip", "Core++: Core+ plus status experimental"),
    "all": ("sigma_all_rules.zip", "All rules of the release"),
    "emerging_threats": ("sigma_emerging_threats_addon.zip", "Emerging threats add-on"),
}


def pack_asset(pack: str) -> str:
    if pack not in PACKS:
        raise ValidationError("unknown Sigma pack", {"pack": str(pack)[:40], "allowed": sorted(PACKS)})
    return PACKS[pack][0]


@dataclasses.dataclass
class SigmaReleaseConfig(ReleaseConfig):
    owner: str = "SigmaHQ"
    repo: str = "sigma"
    asset_name: str = PACKS[DEFAULT_PACK][0]
    pack: str = DEFAULT_PACK

    tag_re = TAG_RE
    tag_message = "a Sigma version pin is a release tag such as r2026-07-01"

    def validate(self) -> None:
        if self.pack not in PACKS:
            raise ValidationError("unknown Sigma pack", {"pack": str(self.pack)[:40], "allowed": sorted(PACKS)})
        if self.asset_name != PACKS[self.pack][0]:
            raise ValidationError("asset_name does not belong to the chosen pack")
        super().validate()


def check_tag(ref: str) -> None:
    if ref and not TAG_RE.match(ref):
        raise ValidationError("ref must be a Sigma release tag such as r2026-07-01", {"ref": ref[:200]})


class SigmaReleaseProvider(GithubReleaseProvider):
    provider_id = sn.PROVIDER
    label = "sigma"
    schema = sn.SIGMA_SCHEMA

    def token_extra(self) -> str:
        return self.config.pack

    def category_rows(self) -> List[Tuple[str, str, str, str]]:
        return [(cid, slug, name, note) for cid, slug, name, _, note in sn.CATEGORIES]

    def build_bundle(self, body: bytes, release: Dict[str, Any]):
        return build_bundle(body, release["tag"], self.config.pack)

    def page_url(self, tag: str) -> str:
        return "%s/releases/tag/%s" % (sn.REPO_URL, tag)

    def record_url(self, record, release: Dict[str, Any]) -> str:
        return sn.rule_link(release["tag"], record.path)

    def make_normalizer(self) -> sn.SigmaNormalizer:
        return sn.SigmaNormalizer()

    def make_validator(self, manifest):
        return sn.sigma_validator(manifest)
