import os
"""v2 analysis: accuracy by set/tier/family with patient-clustered bootstrap CIs, matched-scale panel,
run-to-run agreement, failure taxonomy, cost and efficiency. python3 analyze2.py > v2/report.md"""
import json, glob, random, re, statistics as st, sys
from collections import defaultdict
sys.path.insert(0, os.path.join(os.environ.get("EV_ROOT", os.path.dirname(os.path.abspath(__file__))), "gen"))
import score as S

V = os.path.join(os.environ.get("EV_ROOT", os.path.dirname(os.path.abspath(__file__))), "v2")
INFRA = re.compile(r"504|502|503|429|Timeout|timed out|HTTP 5", re.I)


def load(d):
    cases = {json.loads(l)["id"]: json.loads(l) for l in open(f"{V}/{d}/cases.jsonl")}
    out = {}
    for f in glob.glob(f"{V}/{d}/res-*.jsonl"):
        rs = [json.loads(l) for l in open(f)]
        if rs:
            out[rs[0]["model"]] = {r["id"]: r for r in rs}
    return cases, out


def ok(c, r):
    return bool(r.get("output")) and S.score(c["answer_type"], c["answer"], r["output"])


def patient(c):
    return re.search(r"r(\d+)-", c["id"]).group(1)


_BUNDLES = {}


def contaminated(c):
    """The answer a client would get by mixing the household member's records into the patient's."""
    import gen2 as G, ccda as C
    from datetime import date
    path = f"{V}/public/{c['record']}"
    if path not in _BUNDLES:
        _BUNDLES[path] = [e["resource"] for e in json.load(open(path))["entry"]]
    mod, fn, args = c["ref"]
    if fn == "check_member" and len(args) > 2 and args[2]:
        args = args[:2] + [date.fromisoformat(args[2])]
    try:
        return getattr(G if mod == "G" else C, fn)(_BUNDLES[path], *args)
    except Exception:
        return None


def kind(c, r):
    if ok(c, r):
        return "correct"
    e = r.get("error") or ""
    if e == "token_budget":
        return "token budget"
    if "HTTP 400" in e:
        return "context overflow (400)"
    if INFRA.search(e):
        return "infra error"
    if e:
        return "other error"
    if r.get("finish") == "length" and not (r.get("output") or "").strip():
        return "output cap"
    if r.get("other_patient_resources"):
        k = contaminated(c)
        if k and k != c["answer"] and S.score(c["answer_type"], k, r.get("output") or ""):
            return "wrong patient (used household data)"
        return "wrong answer (read household member)"
    o = (r.get("output") or "").lower()
    if not o.strip() or re.search(r"could not|couldn't|unable to|cannot (determine|confirm|provide)|don't have a verified", o[:400]):
        return "abstained"
    return "wrong answer"


def ci(cases, rs, ids, n=2000, seed=7):
    by = defaultdict(list)
    for i in ids:
        by[patient(cases[i])].append(int(ok(cases[i], rs[i])) if i in rs else 0)
    ps, rng, acc = list(by), random.Random(seed), []
    for _ in range(n):
        smp = [x for p in (rng.choice(ps) for _ in ps) for x in by[p]]
        acc.append(sum(smp) / len(smp))
    acc.sort()
    return acc[int(0.025 * n)], acc[int(0.975 * n)]


def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


if __name__ == "__main__":
    pc, pub = load("public"); hc, hid = load("hidden"); vc, var = load("variance")
    models = sorted(pub, key=lambda m: -sum(ok(pc[i], r) for i, r in pub[m].items()))
    tiers = ["M", "L", "Lm", "XLm"]
    fams = sorted({c["category"] for c in pc.values()})
    print("# LLM FHIR Eval v2 results\n")
    print("## Headline\n\n| Model | Hidden (20) | 95% CI | Public (52) | 95% CI | Cost public+hidden | Cost per correct |\n|---|---|---|---|---|---|---|")
    for m in models:
        h = hid.get(m, {}); p = pub[m]
        hk = sum(ok(hc[i], r) for i, r in h.items()); pk = sum(ok(pc[i], r) for i, r in p.items())
        cost = sum(r.get("cost") or 0 for r in list(p.values()) + list(h.values()))
        hl, hh = ci(hc, h, list(hc)) if h else (0, 0); pl, ph = ci(pc, p, list(pc))
        print(f"| {m} | {hk}/{len(hc)} | {hl:.0%} to {hh:.0%} | {pk}/{len(pc)} | {pl:.0%} to {ph:.0%} | ${cost:.2f} | ${cost / max(1, hk + pk):.2f} |")
    print("\n## Public by tier (M = full history 300 chains, L = full history 1,000, Lm = month-scoped on 1,000, XLm = same Lm questions plus 1,000 older chains)\n")
    print("| Model | " + " | ".join(f"{t} ({sum(1 for c in pc.values() if c['tier'] == t)})" for t in tiers) + " |\n" + "|---" * (len(tiers) + 1) + "|")
    for m in models:
        row = []
        for t in tiers:
            ids = [i for i, c in pc.items() if c["tier"] == t]
            row.append(str(sum(ok(pc[i], pub[m][i]) for i in ids if i in pub[m])))
        print(f"| {m} | " + " | ".join(row) + " |")
    print("\n## Public plus hidden by family\n")
    allc = {**pc, **hc}
    print("| Model | " + " | ".join(f"{f} ({sum(1 for c in allc.values() if c['category'] == f)})" for f in fams) + " |\n" + "|---" * (len(fams) + 1) + "|")
    for m in models:
        rs = {**pub[m], **hid.get(m, {})}
        print(f"| {m} | " + " | ".join(str(sum(ok(allc[i], rs[i]) for i, c in allc.items() if c["category"] == f and i in rs)) for f in fams) + " |")
    print("\n## Matched scale panel (public + hidden): same questions and window, 1,000 extra out-of-window claims\n")
    print("| Model | Lm correct | XLm correct | Pairs flipped (Lm right, XLm wrong / reverse) | Median bytes Lm | Median bytes XLm | Cost Lm | Cost XLm |\n|---|---|---|---|---|---|---|---|")
    for m in models:
        rs = {**pub[m], **hid.get(m, {})}
        pairs = [(c["pair"], i) for i, c in allc.items() if c.get("pair") and i in rs and c["pair"] in rs]
        a = sum(ok(allc[p], rs[p]) for p, _ in pairs); b = sum(ok(allc[x], rs[x]) for _, x in pairs)
        f1 = sum(ok(allc[p], rs[p]) and not ok(allc[x], rs[x]) for p, x in pairs); f2 = sum(ok(allc[x], rs[x]) and not ok(allc[p], rs[p]) for p, x in pairs)
        bl = st.median([rs[p].get("bytes") or 0 for p, _ in pairs] or [0]); bx = st.median([rs[x].get("bytes") or 0 for _, x in pairs] or [0])
        cl = sum(rs[p].get("cost") or 0 for p, _ in pairs); cx = sum(rs[x].get("cost") or 0 for _, x in pairs)
        print(f"| {m} | {a}/{len(pairs)} | {b}/{len(pairs)} | {f1} / {f2} | {bl / 1000:.0f} KB | {bx / 1000:.0f} KB | ${cl:.2f} | ${cx:.2f} |")
    print("\n## Run-to-run agreement (8 public L items rerun with different page splits)\n\n| Model | Same verdict | Correct both | Run 1 | Run 2 |\n|---|---|---|---|---|")
    for m in models:
        v = var.get(m, {})
        ids = [i for i in v if i in pub[m]]
        if not ids:
            continue
        a = [ok(vc[i], pub[m][i]) for i in ids]; b = [ok(vc[i], v[i]) for i in ids]
        print(f"| {m} | {sum(x == y for x, y in zip(a, b))}/{len(ids)} | {sum(x and y for x, y in zip(a, b))} | {sum(a)} | {sum(b)} |")
    print("\n## Failure taxonomy (public + hidden)\n")
    kinds = ["correct", "wrong answer", "wrong answer (read household member)", "wrong patient (used household data)", "abstained", "output cap", "token budget", "context overflow (400)", "infra error", "other error"]
    print("| Model | " + " | ".join(kinds) + " |\n" + "|---" * (len(kinds) + 1) + "|")
    for m in models:
        rs = {**pub[m], **hid.get(m, {})}
        cnt = defaultdict(int)
        for i, r in rs.items():
            cnt[kind(allc[i], r)] += 1
        print(f"| {m} | " + " | ".join(str(cnt[k]) for k in kinds) + " |")
    print("\n## Efficiency (public + hidden)\n\n| Model | Median calls | Median KB read | Median evidence coverage | Read household member's resources |\n|---|---|---|---|---|")
    for m in models:
        rs = list({**pub[m], **hid.get(m, {})}.values())
        med = lambda k: st.median([r.get(k) or 0 for r in rs])
        cov = [r["evidence_coverage"] for r in rs if r.get("evidence_coverage") is not None]
        print(f"| {m} | {med('calls'):.0f} | {med('bytes') / 1000:.0f} | {st.median(cov) if cov else 0:.2f} | {sum(1 for r in rs if r.get('other_patient_resources'))}/{len(rs)} |")
