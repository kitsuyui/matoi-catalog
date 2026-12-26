#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
source_dir="$PWD"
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
    if "$tool" verify 2>error; then
        echo "Unexpected acceptance: $1" >&2
        exit 1
    fi
    if [[ "$(cat error)" != "$2" ]]; then
        echo "Unexpected verification failure for $1" >&2
        cat error >&2
        exit 1
    fi
}
for field in schema serial; do
    python3 - "$field" "$source_dir/catalog.json" <<'CASE'
import json, sys
from pathlib import Path
document = json.loads(Path(sys.argv[2]).read_bytes())
document[sys.argv[1]] = True
Path('catalog.json').write_text(json.dumps(document))
CASE
    reject "boolean $field" "Invalid schema, dates, serial or size."
done
cp "$source_dir/catalog.json" .
# Unrelated Ed25519 public key from RFC 8032, section 7.1, test 1.
printf '%s\n' 'd75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a' | xxd -r -p | base64 > public-key.txt
reject "wrong publisher" "Signature verification failed."
cp "$source_dir/public-key.txt" .
printf '\n' >> catalog.json
reject "unsigned edit" "catalog.json and catalog.signed differ."
printf '\n' >> catalog.signed
reject "matching but tampered JSON" "Signature verification failed."
head -c 20 catalog.signed > short
mv short catalog.signed
reject "truncated signature" "Invalid signed file."
echo "Catalog checks passed."
