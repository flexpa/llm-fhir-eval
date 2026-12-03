"""Build a case set: python build.py <out_dir> <seed_start> <n_patients_per_cell> <knob grid json>"""
import json, os, sys, hashlib
sys.path.insert(0, os.path.dirname(__file__))
import fhirgen as F, questions as Q, keys_check as K, score as S


def build(out, seed0, per_cell, grid):
    os.makedirs(f"{out}/records", exist_ok=True)
    cases, dropped, mut_fail = [], [], 0
    seed = seed0
    for kd in grid:
        k = F.Knobs(**kd)
        for _ in range(per_cell):
            seed += 1
            t = F.make_truth(seed, k)
            b = F.to_bundle(t, k, seed)
            rec_path = f"records/p{seed}-{k.tag()}.json"
            json.dump(b, open(f"{out}/{rec_path}", "w"))
            for i, (cat, q, ans, typ, ev, meta) in enumerate(Q.make_questions(t, k, seed)):
                chk = K.check(b, cat, meta, q)
                ok = chk is not None and S.score(typ, ans, chk)
                if cat == "abstention" and "loinc" in meta:
                    ok = chk == "NOT IN RECORD"
                case = {"id": f"p{seed}-q{i}", "patient_seed": seed, "record": rec_path, "knobs": kd, "category": cat,
                        "question": q, "answer": ans, "answer_type": typ, "evidence": ev, "meta": meta,
                        "record_chars": len(json.dumps(b))}
                if not ok:
                    dropped.append({**case, "check": chk}); continue
                bad = [m for m in S.mutations(typ, ans) if S.score(typ, ans, m)]
                if bad:
                    mut_fail += 1; dropped.append({**case, "mutation_accepted": bad}); continue
                cases.append(case)
    with open(f"{out}/cases.jsonl", "w") as f:
        for c in cases:
            f.write(json.dumps(c, default=str) + "\n")
    json.dump(dropped, open(f"{out}/dropped.json", "w"), default=str, indent=1)
    return cases, dropped, mut_fail


if __name__ == "__main__":
    out, seed0, per, grid = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), json.loads(sys.argv[4])
    c, d, m = build(out, seed0, per, grid)
    from collections import Counter
    print("cases", len(c), "dropped", len(d), "mutation_failures", m)
    print(Counter(x["category"] for x in c))
