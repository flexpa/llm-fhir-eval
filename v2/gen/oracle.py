"""Oracle-evidence control: the 18 public L full-history items with the reference client's searches pre-run and
returned in the conversation, so a wrong answer means the rules were misapplied, not that data was missed."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import retrieval as R, refclient as RC

V = "/root/ev/v2"
pub = [json.loads(l) for l in open(f"{V}/public/cases.jsonl")]
os.makedirs(f"{V}/oracle", exist_ok=True)
out = []
for c in (c for c in pub if c["tier"] == "L"):
    store = R.Store(json.load(open(f"{V}/public/{c['record']}")), seed=1)
    calls = []
    orig = store.search
    def rec(rtype, params, orig=orig):
        res = orig(rtype, dict(params)); calls.append(({"resourceType": rtype, "params": params}, res)); return res
    store.search = rec
    got, st = RC.answer(c, store)
    out.append(dict(c, id=c["id"] + "-oracle", prefill=calls, oracle_ref_ok=got == c["answer"]))
with open(f"{V}/oracle/cases.jsonl", "w") as f:
    for c in out:
        f.write(json.dumps(c) + "\n")
print(len(out), "cases; ref ok", sum(c["oracle_ref_ok"] for c in out), "max KB", max(len(json.dumps(c["prefill"])) for c in out) // 1000)
