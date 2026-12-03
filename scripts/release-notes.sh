#!/usr/bin/env bash
# Print one version's section of CHANGELOG.md (the release notes), or fail if it has none.
# Usage: scripts/release-notes.sh <version> | --unreleased
source "$(dirname "$0")/_common.sh"
require python3

python3 - "${1:?usage: scripts/release-notes.sh <version>|--unreleased}" "$ROOT/CHANGELOG.md" <<'PY'
import re, sys
version, path = sys.argv[1], sys.argv[2]
text = open(path, encoding="utf-8").read()
heading = r"\[Unreleased\]" if version == "--unreleased" else re.escape(f"[{version}]")
match = re.search(rf"^## {heading}[^\n]*\n(.*?)(?=^## |^\[[^\]]+\]: |\Z)", text, re.S | re.M)
if not match or not match.group(1).strip():
    sys.exit(f"CHANGELOG.md has no section for {version}: add '## [{version}] — <date>' first")
print(match.group(1).strip())
PY
