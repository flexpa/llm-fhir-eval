"""Track B: GEPA optimizes a system prompt for an open medical model on generated core-style cases only.
usage: python gepa_run.py <hf_model> <out_dir> [max_metric_calls]
The public core tests are never loaded here."""
import json, os, sys, time, urllib.request, hashlib, re
import gepa
from gepa.adapters.default_adapter.default_adapter import DefaultAdapter, EvaluationResult

MINIMALIST = "Extract the answer to the question from the FHIR resource.\n\n<fhir-resource>\n{resource}\n</fhir-resource>\n\n<question>\n{question}\n</question>"
SEED = "You extract answers from FHIR resources."
SPECIALIST = 'You are a FHIR data extraction specialist.\nGiven a FHIR resource and a question, extract the requested information.\nReturn only the specific answer without explanation.\nIf the question cannot be answered with the information provided, return "N/A".\nDo not infer or make assumptions.\nWhen the question is about a specific value, return the value only.\nWhen the value exists literally in the FHIR resource, return the value only.\nIf a unit is specified, return the value with unit, in the normally expected format.\nDo not return extra text or formatting including unnecesary quotes around strings.\nDo not append or prepend any newlines.\n\n<fhir-resource>\n{resource}\n</fhir-resource>\n\n<question>\n{question}\n</question>\n'
CACHE = os.path.expanduser("~/ev/gepa_cache"); os.makedirs(CACHE, exist_ok=True)


def _post(url, key, body, timeout=300):
    for i in range(8):
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            return json.load(urllib.request.urlopen(req, timeout=timeout))
        except urllib.error.HTTPError as e:
            if e.code not in (408, 429, 500, 502, 503, 504):
                return {"error": f"HTTP {e.code} {e.read()[:200]}"}
        except Exception as e:
            pass
        time.sleep(5 * (i + 1))
    return {"error": "retries exhausted"}


def task_lm_factory(model):
    def call(messages):
        body = {"model": model, "messages": list(messages), "max_tokens": 1000}
        k = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        f = os.path.join(CACHE, k + ".json")
        if os.path.exists(f):
            return json.load(open(f))["out"]
        d = _post("https://router.huggingface.co/v1/chat/completions", os.environ["HF_TOKEN"], body)
        out = (d.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        out = re.sub(r"<think>[\s\S]*?</think>", "", out).strip()
        json.dump({"out": out}, open(f, "w"))
        return out
    return call


REFLECT_COST = [0.0]


def reflection_lm(prompt):
    body = {"model": os.environ.get("REFLECT_MODEL", "openai/gpt-6.2-sol"), "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 8000, "usage": {"include": True}}
    d = _post("https://openrouter.ai/api/v1/chat/completions", os.environ["OPENROUTER_API_KEY"], body, timeout=600)
    REFLECT_COST[0] += (d.get("usage") or {}).get("cost", 0) or 0
    return (d.get("choices") or [{}])[0].get("message", {}).get("content") or ""


def norm(s):
    # same cleanup as the published provider transform: drop <think> blocks, <Answer> tags and code fences
    s = re.sub(r"<think>[\s\S]*?</think>", "", s or "", flags=re.I)
    s = re.sub(r"<\s*/?\s*Answer\s*>", "", s, flags=re.I).strip()
    s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.I); s = re.sub(r"\s*```$", "", s).strip()
    s = s.strip("`").strip()
    s = re.sub(r"^(answer|final answer)\s*[:\-]\s*", "", s, flags=re.I)
    return s.strip().strip('"').strip("'").strip()


def evaluator(data, response):
    ok = norm(response) == data["answer"]
    fb = ("Correct." if ok else
          f"Incorrect. Expected exactly '{data['answer']}' and nothing else. The response was '{response[:300]}'. "
          f"Kind of resource: {data['additional_context'].get('kind')}. The grader compares the whole response to the expected string.")
    return EvaluationResult(score=1.0 if ok else 0.0, feedback=fb, objective_scores=None)


TEMPLATE = MINIMALIST


def to_inst(c):
    return {"input": TEMPLATE.format(resource=c["resource"], question=c["question"]), "answer": c["answer"],
            "additional_context": {"kind": c["kind"]}}


if __name__ == "__main__":
    model, out = sys.argv[1], sys.argv[2]
    budget = int(sys.argv[3]) if len(sys.argv) > 3 else 400
    if len(sys.argv) > 4 and sys.argv[4] == "specialist":
        TEMPLATE = SPECIALIST
    os.makedirs(out, exist_ok=True)
    data = json.load(open(os.path.expanduser("~/ev/tb_data.json")))
    train, val = [to_inst(c) for c in data["train"]], [to_inst(c) for c in data["select"]]
    adapter = DefaultAdapter(model=task_lm_factory(model), evaluator=evaluator)
    res = gepa.optimize(seed_candidate={"system_prompt": SEED}, trainset=train, valset=val, adapter=adapter,
                        reflection_lm=reflection_lm, max_metric_calls=budget, run_dir=out, seed=0)
    best = res.best_candidate
    json.dump({"model": model, "best": best, "val_scores": getattr(res, "val_aggregate_scores", None),
               "reflection_cost_usd": REFLECT_COST[0]}, open(f"{out}/result.json", "w"), indent=1, default=str)
    print("best:", json.dumps(best)[:2000]); print("reflection cost", REFLECT_COST[0])
