#!/usr/bin/env bash
# Build dist/sunavigator-<version>.tar.gz for installation or AppInspect.
# Excludes local configuration, user metadata and Python bytecode.
set -euo pipefail
# macOS tar adds ._* metadata files to the archive unless this is set
export COPYFILE_DISABLE=1

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP=sunavigator
VERSION="$(sed -n 's/^version *= *//p' "$ROOT/$APP/default/app.conf" | head -1)"
OUT="$ROOT/dist/$APP-$VERSION.tar.gz"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$ROOT/dist"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --exclude 'local/' --exclude 'local.meta' --exclude '__pycache__/' --exclude '*.pyc' \
        --exclude '.DS_Store' "$ROOT/$APP/" "$STAGE/$APP/"
else
  tar -C "$ROOT" --exclude='local' --exclude='local.meta' --exclude='__pycache__' --exclude='*.pyc' \
      --exclude='.DS_Store' -cf - "$APP" | tar -C "$STAGE" -xf -
fi
find "$STAGE/$APP" -type d -exec chmod 755 {} +
find "$STAGE/$APP" -type f -exec chmod 644 {} +
chmod 755 "$STAGE/$APP"/bin/*.py
tar -C "$STAGE" --owner=0 --group=0 -czf "$OUT" "$APP"
echo "$OUT"
