"""Build v2 retrieval cases. python build2.py out seed0 n_patients n_chains"""
import json, os, sys, random
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(__file__))
import gen2 as G, score as S

import ccda as C


def build(out, seed0, n, n_chains, n_docs=0, relative=False, xl=False, pad=0, tag='q'):
    os.makedirs(f"{out}/records", exist_ok=True)
    cases, dropped = [], []
    for p in range(n):
        seed = seed0 + p
        rec = G.make(seed, n_chains=n_chains, n_docs=n_docs)
        nrng = random.Random(seed + 4242)  # names only; never touches the record's own random stream
        fam = nrng.choice(["Okafor", "Lindqvist", "Moreau", "Tanaka", "Reyes", "Novak", "Haddad", "Brennan"])
        rec["name"] = (nrng.choice(["Ana", "Ben", "Chloe", "Dev", "Elena", "Femi"]), fam)
        base = list(rec["chains"])
        if pad:  # matched scale: the same record plus older, out-of-window claim history; questions only touch the base window
            ex = G.make(seed + 9000, n_chains=pad)["chains"]
            lo = min(ch["service"] for ch in base)
            hi = max(max(v["payment"], v["created"]) for ch in ex for v in ch["versions"])
            delta = (hi - lo) + timedelta(days=45)
            for ch in ex:
                ch["service"] -= delta
                for v in ch["versions"]:
                    v["created"] -= delta; v["payment"] -= delta
            rec["chains"] = base + ex
        res = G.to_resources(rec)
        allres = res
        if relative:  # a household member's records on the same server: wrong-person attribution trap
            rel = G.make(seed + 777, n_chains=max(30, n_chains // 3), n_docs=max(0, n_docs // 3))
            rel["name"] = (nrng.choice(["Grace", "Hiro", "Ines", "Jonah", "Kira", "Luis"]), fam)  # same household, same family name
            allres = res + G.to_resources(rel)
            random.Random(seed).shuffle(allres)
        path = f"records/r{seed}-c{n_chains}" + (f"-pad{pad}" if pad else "") + ".json"
        json.dump({"resourceType": "Bundle", "type": "collection", "entry": [{"resource": r} for r in allres]}, open(f"{out}/{path}", "w"))
        rng = random.Random(seed * 7)
        years = sorted({ch["service"].year for ch in base})
        y = rng.choice(years[1:-1] or years)
        asof = date(y, rng.randint(7, 12), 1)
        qs = [
            ("lifecycle_money", f"What is the patient's total member liability, in USD, for claims with a date of service in {y}?", "money",
             G.truth_member(rec, y), G.check_member(res, y), ("G", "check_member", [y])),
            ("lifecycle_money", f"What is the patient's total member liability, in USD, for institutional claims with a date of service in {y}?", "money",
             G.truth_member(rec, y, "institutional"), G.check_member(res, y, "institutional"), ("G", "check_member", [y, "institutional"])),
            ("bitemporal", f"As of {asof.isoformat()}, what was the patient's total member liability, in USD, for claims with a date of service in {y}?", "money",
             G.truth_member(rec, y, None, asof), G.check_member(res, y, None, asof), ("G", "check_member", [y, None, asof])),
            ("financial_levels", f"How much did the plan pay providers, in USD, on claims with a payment date in {y}?", "money",
             G.truth_paid_by_payment(rec, y), G.check_paid_by_payment(res, y), ("G", "check_paid_by_payment", [y])),
            ("lifecycle_count", f"How many claims (not versions) with a date of service in {y} are in effect, that is, not void?", "int",
             G.truth_claim_count(rec, y), G.check_claim_count(res, y), ("G", "check_claim_count", [y])),
            ("anti_join", "Which active provider-recorded conditions have never been billed as a diagnosis on any claim in effect? List their ICD-10-CM codes, or NONE.", "set",
             G.truth_unbilled(rec), G.check_unbilled(res), ("G", "check_unbilled", [])),
            ("anti_join", f"Which ICD-10-CM diagnosis codes billed on claims in effect with a date of service in {y} have no provider-recorded Condition (in any status, ignoring entered-in-error)? List the codes, or NONE.", "set",
             G.truth_billed_without_condition(rec, y), G.check_billed_without_condition(res, y), ("G", "check_billed_without_condition", [y])),
        ]
        if xl:  # whole-history scans exceed any context window at this size, so every claims question is narrow and needs the right filters
            from collections import Counter
            mon = Counter(ch["service"].isoformat()[:7] for ch in base)
            busy = sorted(m for m, k in mon.items() if k >= 8)
            m1, m2, m3, m4, m5 = rng.sample(busy, 5)
            ty = Counter(ch["type"] for ch in base if ch["service"].isoformat()[:7] == m2).most_common()[-1][0]
            mname = lambda m: date(int(m[:4]), int(m[5:]), 1).strftime("%B %Y")
            cr = sorted(v["created"] for ch in base if ch["service"].isoformat()[:7] == m3 for v in ch["versions"])
            asof = cr[len(cr) // 2]
            qs = [
                ("lifecycle_money", f"What is the patient's total member liability, in USD, for claims with a date of service in {mname(m1)}?", "money",
                 G.truth_member(rec, m1), G.check_member(res, m1), ("G", "check_member", [m1])),
                ("lifecycle_money", f"What is the patient's total member liability, in USD, for {ty} claims with a date of service in {mname(m2)}?", "money",
                 G.truth_member(rec, m2, ty), G.check_member(res, m2, ty), ("G", "check_member", [m2, ty])),
                ("bitemporal", f"As of {asof.isoformat()}, what was the patient's total member liability, in USD, for claims with a date of service in {mname(m3)}?", "money",
                 G.truth_member(rec, m3, None, asof), G.check_member(res, m3, None, asof), ("G", "check_member", [m3, None, asof])),
                ("lifecycle_count", f"How many claims (not versions) with a date of service in {mname(m4)} are in effect, that is, not void?", "int",
                 G.truth_claim_count(rec, m4), G.check_claim_count(res, m4), ("G", "check_claim_count", [m4])),
                ("anti_join", f"Which ICD-10-CM diagnosis codes billed on claims in effect with a date of service in {mname(m5)} have no provider-recorded Condition (in any status, ignoring entered-in-error)? List the codes, or NONE.", "set",
                 G.truth_billed_without_condition(rec, m5), G.check_billed_without_condition(res, m5), ("G", "check_billed_without_condition", [m5])),
            ]
        if n_docs:
            authors = sorted({ch["author"] for ch in rec["docs"]})
            a1, a2, a3 = (rng.choice(authors) for _ in range(3))
            qs += [
                ("ccda", f"In the current version of each clinical document authored by {a1}, which problems are documented as active for the patient in at least one of those documents? List SNOMED CT codes, or NONE.", "set",
                 C.truth_active(rec["docs"], a1), C.check_active(res, a1), ("C", "check_active", [a1])),
                ("ccda", f"Which problems do the current versions of documents authored by {a2} explicitly record as absent for the patient? Include a code if any of those documents records it as absent, even if another document lists it as present. List SNOMED CT codes, or NONE.", "set",
                 C.truth_negated(rec["docs"], a2), C.check_negated(res, a2), ("C", "check_negated", [a2])),
                ("ccda", f"In the current versions of documents authored by {a3}, which conditions appear only as family history, never as one of the patient's own problems (present or absent)? List SNOMED CT codes, or NONE.", "set",
                 C.truth_family_only(rec["docs"], a3), C.check_family_only(res, a3), ("C", "check_family_only", [a3])),
            ]
        # evidence: the patient's resources a correct answer has to read (coverage metric, not scoring)
        eob = [r["id"] for r in res if r["resourceType"] == "ExplanationOfBenefit"]
        cnd = [r["id"] for r in res if r["resourceType"] == "Condition"]
        def ev(cat, q, spec):
            if cat == "ccda":
                a = next(x for x in sorted({r["author"][0]["display"] for r in res if r["resourceType"] == "DocumentReference"}) if f"by {x}" in q)
                return [r["id"] for r in res if r["resourceType"] == "DocumentReference" and r["author"][0]["display"] == a]
            fn, args = spec[1], spec[2]
            if fn == "check_paid_by_payment":
                return [r["id"] for r in res if r["resourceType"] == "ExplanationOfBenefit" and r["payment"]["date"].startswith(str(args[0]))]
            if fn == "check_unbilled":
                return eob + cnd
            per = [r["id"] for r in res if r["resourceType"] == "ExplanationOfBenefit" and r["billablePeriod"]["start"].startswith(str(args[0]))]
            return per + cnd if fn == "check_billed_without_condition" else per
        for i, (cat, q, typ, key, chk, spec) in enumerate(qs):
            c = {"id": f"r{seed}-{tag}{i}", "record": path, "patient_ref": f"Patient/{rec['patient']}", "category": cat, "question": q, "answer": key, "answer_type": typ,
                 "knobs": {"size": len(res), "chains": n_chains + pad, "docs": n_docs}, "record_chars": None, "evidence": ev(cat, q, spec), "ref": [spec[0], spec[1], [a.isoformat() if hasattr(a, "isoformat") else a for a in spec[2]]]}
            if not S.score(typ, key, chk):
                dropped.append({**c, "check": chk}); continue
            if [m for m in S.mutations(typ, key) if S.score(typ, key, m)]:
                dropped.append({**c, "mutation": True}); continue
            cases.append(c)
    with open(f"{out}/cases.jsonl", "w") as f:
        for c in cases: f.write(json.dumps(c) + "\n")
    json.dump(dropped, open(f"{out}/dropped.json", "w"), indent=1, default=str)
    return cases, dropped

if __name__ == "__main__":
    c, d = build(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else 0,
                 len(sys.argv) > 6 and sys.argv[6] == "relative", len(sys.argv) > 7 and sys.argv[7] == "xl")
    from collections import Counter
    print("cases", len(c), "dropped", len(d), Counter(x["category"] for x in c), Counter(x["category"] for x in d))
