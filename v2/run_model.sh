#!/usr/bin/env bash
# Add one or more models to LLM FHIR Eval v2 on the frozen public 52 + hidden 20 questions.
# usage: EVAL_API_KEY=... [EVAL_BASE_URL=https://.../v1] bash run_model.sh provider/model[,provider/model2]
# Default endpoint is OpenRouter. Any OpenAI-compatible chat endpoint with tool calling works
# (Hugging Face Inference Endpoint, Vertex, vLLM, Ollama, llama.cpp server).
set -euo pipefail
[ -d v2/build ] || bash unpack.sh
cd "$(dirname "$0")"; export EV_ROOT="$PWD" EVAL_MODELS="$1" LENGTH_RETRY=1
[ -n "${EVAL_API_KEY:-${OPENROUTER_API_KEY:-}}" ] || { echo "set EVAL_API_KEY (or OPENROUTER_API_KEY)"; exit 1; }
python3 - <<'P'
import os, subprocess, sys
V = os.environ["EV_ROOT"] + "/v2"
for m in os.environ["EVAL_MODELS"].split(","):
    for s in [x for x in ("public", "hidden") if os.path.exists(f"{V}/{x}/cases.jsonl")]:
        out = f"{V}/{s}/res-{m.replace('/', '_').replace('.', '_')}.jsonl"
        subprocess.run([sys.executable, "gen/retrieval.py", f"{V}/{s}", out, m], cwd=".", check=False, env=dict(os.environ, J=os.environ.get("J", "3")))
P
for s in public hidden; do [ -f v2/$s/cases.jsonl ] || continue; python3 rerun_infra.py $s >> v2/rerun.log 2>&1 || true; done
python3 analyze2.py > v2/report.md
echo "report: v2/report.md"
