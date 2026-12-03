# LLM FHIR Eval v2

The harness behind [LLM FHIR Eval v2](https://www.flexpa.com/eval#v2). Each question names one synthetic patient on an in-process FHIR server, which returns paged searchset Bundles with a `next` link and no totals. The model has to find the evidence itself, using FHIR search tools.

The v1 eval (TypeScript, promptfoo) is at the repo root and tagged `v1`.

## Contents

- `gen/`: the generator (`gen2.py` claims and CARIN version chains, `ccda.py` C-CDA documents, `build2.py`, `compose.py`), the scorer (`score.py`), the reference client (`refclient.py`) and the retrieval runner (`retrieval.py`).
- `v2/public/cases.jsonl`: the 52 public questions, with keys and evidence.
- `v2/report.md`: the published results table.
- `v2/FROZEN_HASHES.txt`: hashes of the frozen question sets.
- `data/v2-data.tgz.part-*`: generated patient records, plus per-model results for the public, variance, meter and oracle runs. Run `bash unpack.sh` to restore them into `v2/`.

The 20 hidden questions and their patients are not in this repo, so they stay a true holdout. Flexpa keeps them privately and drops them into `v2/hidden/` when we run a new model. The published hidden scores come from that set.

## Add a model

```
EVAL_API_KEY=... bash run_model.sh provider/model
```

- The default endpoint is OpenRouter. For any OpenAI-compatible endpoint with tool calling (Hugging Face Inference Endpoints, Vertex, vLLM, Ollama, a llama.cpp server), also set `EVAL_BASE_URL=https://host/v1`.
- The script runs the public set (plus the hidden set, if it is present), retries infrastructure failures under the same uniform rules, and rewrites `v2/report.md`.
- The rules match the published run: a 20M cumulative prompt-token budget per question, at most 80 tool calls, and an answer cut off at the 32k output cap retried once at 64k.

`variance/cases.jsonl` and `gen/retrieval.py` differ from `FROZEN_HASHES.txt` by design. The variance set was trimmed to 8 items after the freeze, with its questions unchanged. `retrieval.py` gained the uniform retry rule and configurable endpoints.
