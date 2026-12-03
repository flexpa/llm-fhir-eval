"""Compose the frozen v2 sets: public (48), hidden (20), variance (16, a public L/XL subset rerun with new page splits).
Tiers: M = 300 claim chains, L = 1,000, XL = 2,000 (narrow month-scoped questions). Balanced by family within each tier."""
import json, os, random, shutil, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(__file__))
from build2 import build

ROOT = "/root/ev/v2"
# name: (chains, docs, month-scoped, pad, public seeds, hidden seeds, public take, hidden take)
TIERS = {
    "M": (300, 12, False, 0, range(50000, 50006), range(59000, 59002), 10, 4),          # full history, small
    "L": (1000, 24, False, 0, range(51000, 51006), range(59500, 59502), 18, 6),         # full history, large
    "Lm": (1000, 24, True, 0, range(51000, 51002), range(59500, 59502), 12, 5),         # month-scoped, large
}
PAIR = ("XLm", 1000)  # the Lm items again on the same records plus 1,000 older out-of-window chains


def stratified(cases, k, rng):
    by = defaultdict(list)
    for c in cases:
        by[c["category"]].append(c)
    for v in by.values():
        rng.shuffle(v)
    out, cats = [], sorted(by)
    while len(out) < k and any(by.values()):
        for cat in cats:
            if by[cat] and len(out) < k:
                out.append(by[cat].pop())
    return out


def tier_cases(name, seeds, tag, pad=None):
    ch, docs, month, p0, *_ = TIERS["Lm" if name == "XLm" else name]
    pad = p0 if pad is None else pad
    d = f"{ROOT}/build/{tag}-{name}"
    shutil.rmtree(d, ignore_errors=True)
    allc = []
    for s in seeds:
        cs, _ = build(d, s, 1, ch, docs, True, month, pad, {"M": "q", "L": "q", "Lm": "m", "XLm": "x"}[name])
        os.rename(f"{d}/cases.jsonl", f"{d}/cases-{s}.jsonl")
        allc += [dict(c, tier=name, record=f"../build/{tag}-{name}/{c['record']}") for c in cs]
    return allc


def write(name, cases):
    d = f"{ROOT}/{name}"
    os.makedirs(d, exist_ok=True)
    with open(f"{d}/cases.jsonl", "w") as f:
        for c in cases:
            f.write(json.dumps(c) + "\n")


if __name__ == "__main__":
    rng = random.Random(20261123)
    pub, hid = [], []
    for name, (_, _, _, _, ps, hs, pk, hk) in TIERS.items():
        for out, seeds, k, tag in ((pub, ps, pk, "pub"), (hid, hs, hk, "hid")):
            pick = stratified(tier_cases(name, seeds, tag), k, rng)
            out += pick
            if name == "Lm":  # matched pair: identical questions and base records, padded history
                xl = {c["id"].replace("-x", "-m"): c for c in tier_cases("XLm", seeds, tag, PAIR[1])}
                for c in pick:
                    x = xl[c["id"]]
                    assert x["question"] == c["question"] and x["answer"] == c["answer"], c["id"]
                    out.append(dict(x, pair=c["id"]))
    var = stratified([c for c in pub if c["tier"] == "L"], 8, rng) + stratified([c for c in pub if c["tier"] == "XLm"], 8, rng)
    write("public", pub); write("hidden", hid); write("variance", var)
    from collections import Counter
    for n, cs in (("public", pub), ("hidden", hid), ("variance", var)):
        print(n, len(cs), dict(Counter(c["tier"] for c in cs)), dict(Counter((c["tier"], c["category"]) for c in cs)))
