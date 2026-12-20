#!/usr/bin/env bash
# T2 laptop run (~15 min): needs an OpenAI-compatible Bonsai-9B server already listening at $URL.
#   URL=http://127.0.0.1:8080/v1 N=100 research/run_thought_llm.sh
set -euo pipefail
URL=${URL:-http://127.0.0.1:8080/v1}
N=${N:-100}
cd "$(dirname "$0")/.."
curl -sf "${URL%/v1}/health" >/dev/null || curl -sf "$URL/models" >/dev/null || { echo "NO SERVER at $URL"; exit 2; }
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q numpy phevaluator==0.6.0 pokerkit==0.7.8 >/dev/null
out=results/thought/llm_t2_$(date -u +%Y%m%dT%H%MZ)
.venv/bin/python research/thought_llm.py --url "$URL" --n "$N" --out "$out" > "$out.log" 2>&1
tail -1 "$out.log"
.venv/bin/python - "$out.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for r in d["rows"][:6]:
    print("---", r["agent"], r["kind"], r["question"]); print(r["answer"][:600]); print("check:", r["unsupported_numbers"], r["ungrounded_concepts"])
PY
echo "FILE $out.json"
