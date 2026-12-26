#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
tool="$PWD/.build/catalog-tool"
"$tool" verify
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp catalog.signed catalog.json public-key.txt "$tmp"
cd "$tmp"
python3 - <<'PY'
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
catalog = json.loads(Path('catalog.json').read_bytes())
expiration = datetime.fromisoformat(catalog['expires'].replace('Z', '+00:00'))
if expiration < datetime.now(timezone.utc) + timedelta(days=30):
    raise SystemExit("Review and renew the catalog before it expires.")
PY
reject() {
    if "$tool" verify 2>/dev/null; then
        echo "Unexpected acceptance: $1" >&2
        exit 1
    fi
}
printf '\n' >> catalog.json
reject "unsigned edit"
printf '\n' >> catalog.signed
reject "matching but tampered JSON"
head -c 20 catalog.signed > short
mv short catalog.signed
reject "truncated signature"
echo "Catalog checks passed."
