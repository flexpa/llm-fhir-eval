# MedGemma 2 on LLM FHIR Eval v2 (corrected run, December 2026)

Write-up: https://www.flexpa.com/blog/medgemma-2-fhir-eval

## Results (correct answers)

| Model | Public (52) | Hidden (20) | Total (72) |
|---|---|---|---|
| MedGemma 2 26B (`google/medgemma-2-26B-A4B-it`) | 1 | 0 | 1 |
| MedGemma 2 26B, thinking on | 1 | 0 | 1 |
| MedGemma 2 E4B (`google/medgemma-2-E4B-it`) | 1 | 0 | 1 |
| Gemma 4 26B base (`google/gemma-4-26B-A4B-it`) | 0 | 0 | 0 |

Base Gemma 4 had six HTTP 400 errors (three public, three hidden), counted wrong. Hidden-set outputs are not published, so the 20 hidden questions stay a holdout.

**Not a matched comparison.** The published frontier results (`../report.md`) are historical November 2026 runs on the original paging server. These Gemma runs use the corrected server described below. The server change could affect models differently.

## What changed in the harness

`eval-v2-fix-cursor-scorer.diff`, applied to `gen/retrieval.py` and `gen/score.py` in this commit:

- **Paging.** The `next` cursor used to keep the position but drop the original search filters, so a client following it could get resources outside the requested patient, dates or status. Following a FHIR next link must continue the original search, and the cursor now preserves the original query (filters, `_count`, `_elements`); parameters sent alongside a cursor are ignored. Older three-field cursors are still accepted.
- **Scoring.** An empty or missing answer no longer scores as NONE. For NONE keys, a bare NONE on the last line of the output scores. All 52 public keys score correct against themselves. Known limit: the last-line rule does not detect a conflicting final answer (for example a code on one line and NONE on the next).

`gen/retrieval.py` also reads `EVAL_EXTRA_BODY` (JSON merged into each request). The thinking run used `EVAL_EXTRA_BODY='{"chat_template_kwargs": {"enable_thinking": true}}'`.

## Setup

- Hugging Face Inference Endpoints, vLLM 0.32.0, bf16, `--max-model-len 131072 --enable-auto-tool-choice --tool-call-parser gemma4 --reasoning-parser gemma4`, server-default sampling (operator-reported).
- `MAX_TOKENS=16384` (the frontier runs had 32,000 with a 64,000 retry, which cannot fit in a 128K window). Same 72 questions, tools, system prompt and corrected scorer.

## Files

- `results/<tag>-public.jsonl`: per-question results on the 52 public questions (`mg26`, `mg26t`, `e4b`, `g4`). The `output` field is truncated to 300 characters.
- `oracle/res-medgemma2-oracle.jsonl`: a separate prefilled control on 22 public questions, where the reference client's search results were placed in the conversation before MedGemma 2 26B answered. Six attempts returned HTTP 400 errors; the other 16 produced no correct answer (two hit the output cap). The prefill resources reproduce all 22 reference answers.
- `charts/`: the charts and trace cards used in the write-up, and `medgemma2-images.py`, the script that generated them (paths point at our working folder; edit `EV` to run it here).

All patient records are synthetic.
