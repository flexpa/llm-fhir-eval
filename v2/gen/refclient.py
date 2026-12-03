"""Deterministic reference client: answers every case through the same paged search API the models get,
then scores with the check-side functions. Proves each key is retrievable and measures the minimum
calls and bytes a careful client needs. python refclient.py casedir [casedir ...]"""
import json, os, sys
from datetime import date
sys.path.insert(0, os.path.dirname(__file__))
import retrieval as R, gen2 as G, ccda as C, score as S

EOB_EL = "id,identifier,status,related,type,billablePeriod,created,diagnosis,payment,total,patient"
YEAR_SCOPED = {"check_member", "check_claim_count", "check_billed_without_condition"}


def pull(store, rtype, params, stats):
    out, cur = [], None
    while True:
        p = dict(params, _count=50)
        if cur:
            p["_cursor"] = cur
        b = store.search(rtype, p)
        stats["calls"] += 1
        stats["bytes"] += len(json.dumps(b, separators=(",", ":")))
        out += [e["resource"] for e in b.get("entry", [])]
        nxt = [l["url"] for l in b.get("link", []) if l["relation"] == "next"]
        if not nxt:
            return out
        cur = nxt[0].split("_cursor=")[1]


def answer(case, store):
    mod, fn, args = case["ref"]
    pid = case["patient_ref"]
    st = {"calls": 0, "bytes": 0}
    res = [store.read("Patient", pid.split("/")[1])]
    if mod == "C":
        res += pull(store, "DocumentReference", {"patient": pid}, st)
    else:
        lean = fn in ("check_unbilled", "check_billed_without_condition", "check_claim_count")
        q = {"patient": pid, "_elements": "id,identifier,status,related,type,billablePeriod,created,diagnosis,patient" if lean else EOB_EL}
        if fn == "check_paid_by_payment":  # payment follows service, so a two-year service window is enough
            q["service-date"] = f"ge{int(args[0]) - 1}-01-01,le{args[0]}-12-31"
        if fn in YEAR_SCOPED:
            a = str(args[0])
            q["service-date"] = f"ge{a}-01-01,le{a}-12-31" if len(a) == 4 else f"ge{a}-01,le{a}-31"
        res += pull(store, "ExplanationOfBenefit", q, st)
        if "condition" in fn or fn == "check_unbilled":
            res += pull(store, "Condition", {"patient": pid}, st)
    if fn == "check_member" and len(args) > 2 and args[2]:
        args = args[:2] + [date.fromisoformat(args[2])]
    got = getattr(G if mod == "G" else C, fn)(res, *args)
    return got, st


if __name__ == "__main__":
    tot, bad = 0, []
    for d in sys.argv[1:]:
        stores = {}
        for l in open(f"{d}/cases.jsonl"):
            c = json.loads(l)
            if c["record"] not in stores:
                stores[c["record"]] = R.Store(json.load(open(f"{d}/{c['record']}")), seed=1)
            got, st = answer(c, stores[c["record"]])
            ok = S.score(c["answer_type"], c["answer"], got if isinstance(got, str) else got)
            tot += 1
            if not ok:
                bad.append(c["id"])
            print(json.dumps({"id": c["id"], "fn": c["ref"][1], "chains": c["knobs"]["chains"], "ok": ok, **st}))
    print("TOTAL", tot, "FAIL", len(bad), bad[:20], file=sys.stderr)
