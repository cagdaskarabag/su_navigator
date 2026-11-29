"""Read a Sigma release pack (``sigma_core.zip`` and the like) into a ``ucm-content-bundle``.

The zip is untrusted input: member count, member size and total size are capped, paths are checked, every rule is
parsed with the restricted YAML reader, and anything that is not a rule with an id, title, log source and
detection is skipped and counted. Each record carries the rule as parsed JSON, so the bundle keeps what Sigma
published; translation happens later, in the normalizer.
"""

import collections
import io
import json
import re
import zipfile
from typing import Any, Dict, Tuple

from ...errors import ValidationError
from ...util import git_blob_sha
from .. import bundle as bundle_format
from .. import yamlsafe
from .normalizer import (CATEGORIES, CATEGORY_BY_SLUG, ID_PATTERN, PROVIDER, SIGMA_SCHEMA, bundle_notices,
                         category_slug_for)

MAX_MEMBERS = 12000
MAX_MEMBER_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 96 * 1024 * 1024
_ID = re.compile(ID_PATTERN)
_SAFE_PATH = re.compile(r"^(rules|rules-emerging-threats)/[A-Za-z0-9_./\-+ ]{1,300}\.ya?ml$")


def _version(zf: zipfile.ZipFile) -> str:
    try:
        text = zf.read("version.txt").decode("utf-8", "replace")
    except KeyError:
        return "unknown"
    match = re.search(r"Release Date:\s*(\d{4}-\d{2}-\d{2})", text)
    return match.group(1) if match else "unknown"


def build_bundle(body: bytes, tag: str, pack: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    try:
        zf = zipfile.ZipFile(io.BytesIO(body))
    except (zipfile.BadZipFile, OSError, EOFError, NotImplementedError) as exc:
        raise ValidationError("package is not a readable zip archive") from exc
    infos = zf.infolist()
    if len(infos) > MAX_MEMBERS:
        raise ValidationError("package has too many files", {"limit": MAX_MEMBERS})
    if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
        raise ValidationError("package is larger than the unpacked size limit")
    skipped: collections.Counter = collections.Counter()
    records: Dict[Tuple[str, str], Dict[str, Any]] = {}
    seen = set()
    for info in infos:
        name = info.filename
        if info.is_dir() or not name.lower().endswith((".yml", ".yaml")):
            continue
        if ".." in name.split("/") or not _SAFE_PATH.match(name):
            skipped["unexpected_path"] += 1
            continue
        if info.file_size > MAX_MEMBER_BYTES:
            skipped["too_large"] += 1
            continue
        raw_bytes = zf.read(info)
        if len(raw_bytes) != info.file_size:
            skipped["size_mismatch"] += 1
            continue
        try:
            rule = yamlsafe.load(raw_bytes)
        except ValidationError:
            skipped["unreadable_yaml"] += 1
            continue
        if not isinstance(rule, dict) or not all(isinstance(rule.get(k), (str, dict)) for k in
                                                 ("id", "title", "logsource", "detection")):
            skipped["not_a_rule"] += 1
            continue
        rid = rule["id"].strip() if isinstance(rule["id"], str) else ""
        if not _ID.match(rid):
            skipped["invalid_id"] += 1
            continue
        if rid in seen:
            skipped["duplicate_id"] += 1
            continue
        seen.add(rid)
        slug = category_slug_for(name)
        cat_id = CATEGORY_BY_SLUG[slug][0]
        try:
            content = json.dumps(rule, sort_keys=True, indent=2, ensure_ascii=False, default=str) + "\n"
        except (TypeError, ValueError):
            skipped["not_json"] += 1
            continue
        records[(cat_id, rid)] = {
            "category_id": cat_id, "record_id": rid, "path": name,
            "blob_sha": git_blob_sha(content.encode("utf-8")), "content": content}
    if not records:
        raise ValidationError("the package holds no Sigma rules")
    ordered = [records[key] for key in sorted(records)]
    counts = collections.Counter(r["category_id"] for r in ordered)
    categories = []
    for cid, slug, name, _, note in CATEGORIES:
        if counts[cid]:
            categories.append({"category_id": cid, "slug": slug, "path": "rules/" + slug,
                               "metadata": {"name": name, "description": note, "useCaseCount": counts[cid]}})
    version = _version(zf)
    bundle = {
        "format": bundle_format.BUNDLE_FORMAT, "format_version": bundle_format.BUNDLE_VERSION,
        "provider": PROVIDER, "provider_version": tag, "source_ref": "sigma:%s:%s" % (tag, pack),
        "schema": SIGMA_SCHEMA, "categories": categories, "records": ordered,
        "notices": bundle_notices(tag, pack)}
    report = {"provider_version": None, "release_date": version, "records": len(ordered),
              "skipped": dict(sorted(skipped.items())),
              "categories": {c["slug"]: c["metadata"]["useCaseCount"] for c in categories}}
    return bundle, report
