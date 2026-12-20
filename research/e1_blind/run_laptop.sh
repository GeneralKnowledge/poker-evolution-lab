#!/usr/bin/env bash
# E1 blind diagnosis laptop run (~25 min): needs an OpenAI-compatible Bonsai-9B server at $URL.
set -euo pipefail
URL=${URL:-http://127.0.0.1:8080/v1}
cd "$(dirname "$0")/../.."
curl -sf "${URL%/v1}/health" >/dev/null || curl -sf "$URL/models" >/dev/null || { echo "NO SERVER at $URL"; exit 2; }
out=results/e1_blind/llm_$(date -u +%Y%m%dT%H%MZ)
python3 research/e1_blind/diagnose.py --url "$URL" --out "$out" > "$out.log" 2>&1
grep -E "^S[123] |^FILE" "$out.log"
python3 - "$out.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for s, v in d["samples"].items():
    for a, x in v["llm"].items():
        print(s, a, "DIAG", json.dumps(x["diagnosis"])[:500])
PY
