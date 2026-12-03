"""Run generated cases against models via OpenRouter. Disk-cached per (model, case) with cost and latency.
usage: python run_pilot.py <cases_dir> <out_jsonl> <model> [<model> ...]   env: OPENROUTER_API_KEY, J (threads), SPEND_CAP
"""
import hashlib, json, os, sys, time, threading, urllib.request
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(__file__))
import score as S

SYSTEM = ("You answer questions about one patient's FHIR R4 record. Use only the record. "
          "Reply with the answer only, on one line, no explanation. Conventions: money as a number with 2 decimals "
          "and no currency sign; lists as items separated by '; '; dates as YYYY-MM-DD; if the record cannot answer, "
          "follow the question's instruction for that case.")
CACHE = os.environ.get("PILOT_CACHE", os.path.expanduser("~/ev/pilot_cache"))
os.makedirs(CACHE, exist_ok=True)
lock = threading.Lock()
spent = [0.0]
CAP = float(os.environ.get("SPEND_CAP", "60"))


def call(model, case, record):
    body = {"model": model, "max_tokens": int(os.environ.get("MAX_TOKENS", "4000")), "usage": {"include": True},
            "reasoning": {"exclude": True},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": "<fhir-record>\n" + record + "\n</fhir-record>\n\n<question>\n" + case["question"] + "\n</question>"}]}
    key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    f = os.path.join(CACHE, key + ".json")
    if os.path.exists(f):
        return json.load(open(f))
    with lock:
        if spent[0] >= CAP:
            return {"error": "spend_cap"}
    last = None
    for i in range(6):
        t0 = time.time()
        try:
            req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"], "Content-Type": "application/json"})
            d = json.load(urllib.request.urlopen(req, timeout=600))
            if d.get("choices"):
                out = {"output": d["choices"][0]["message"].get("content") or "", "cost": (d.get("usage") or {}).get("cost", 0),
                       "latency_ms": int((time.time() - t0) * 1000), "usage": d.get("usage"), "finish": d["choices"][0].get("finish_reason")}
                json.dump(out, open(f, "w"))
                with lock:
                    spent[0] += out["cost"] or 0
                return out
            last = str(d)[:300]
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code} {e.read()[:300]}"
            if e.code in (400, 401, 402, 403, 404, 413):
                break
        except Exception as e:
            last = str(e)[:300]
        time.sleep(5 * (i + 1))
    return {"error": last}


def main():
    cdir, outp, models = sys.argv[1], sys.argv[2], sys.argv[3:]
    cases = [json.loads(l) for l in open(f"{cdir}/cases.jsonl")]
    recs = {}
    jobs = [(m, c) for m in models for c in cases]

    def run(mc):
        m, c = mc
        if c["record"] not in recs:
            recs[c["record"]] = open(f"{cdir}/{c['record']}").read()
        r = call(m, c, recs[c["record"]])
        ok = S.score(c["answer_type"], c["answer"], r.get("output", "")) if "output" in r else None
        return {"model": m, "id": c["id"], "category": c["category"], "knobs": c["knobs"], "size": c["knobs"]["size"],
                "correct": ok, "answer": c["answer"], "output": (r.get("output") or "")[:500], "error": r.get("error"),
                "cost": r.get("cost"), "latency_ms": r.get("latency_ms"), "finish": r.get("finish")}

    with ThreadPoolExecutor(int(os.environ.get("J", "8"))) as ex, open(outp, "w") as f:
        for res in ex.map(run, jobs):
            f.write(json.dumps(res) + "\n")
    print("new spend this run (USD):", round(spent[0], 4))


if __name__ == "__main__":
    main()
