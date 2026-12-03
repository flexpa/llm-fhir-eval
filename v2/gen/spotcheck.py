"""Spot-check packet: 20 random public cases with question, key and the evidence a reviewer needs to recompute it."""
import json, random, sys, re
sys.path.insert(0, '.')
import gen2 as G, ccda as C
cs = [json.loads(l) for l in open('/root/ev/public/cases.jsonl')]
rng = random.Random(4242); pick = rng.sample(cs, 20)
out = ["# LLM FHIR Eval v2: answer-key spot check (20 random public cases)\n",
       "For each case, recompute the answer from the evidence and the reference contract (gen2.CONTRACT, included at the end). "
       "Mark AGREE, DISAGREE (with your answer), or AMBIGUOUS (the question or contract allows more than one answer). "
       "Records are synthetic. Full records: Claude Cowork/geo/eval/spotcheck-records/.\n"]
for n, c in enumerate(pick, 1):
    b = json.load(open('/root/ev/public/' + c['record']))
    pid = c['patient_ref'].split('/')[-1]
    res = [e['resource'] for e in b['entry'] if (e['resource'].get('patient') or e['resource'].get('subject') or {}).get('reference', '').endswith(pid) or e['resource'].get('id') == pid]
    out.append(f"\n## {n}. {c['id']} ({c['category']}, tier {c['tier']})\n\n**Patient:** {c['patient_ref']}\n\n**Question:** {c['question']}\n\n**Key:** `{c['answer']}`\n\n**Evidence:**\n")
    q = c['question']
    y = re.search(r"(20\d\d)", q); y = int(y.group(1)) if y else None
    if c['category'] in ('lifecycle_money', 'bitemporal', 'financial_levels', 'lifecycle_count'):
        asof = re.search(r"As of (\d{4}-\d\d-\d\d)", q)
        fin = G.check_finals(res, asof.group(1) if asof else None)
        code = 'paidtoprovider' if 'pay providers' in q else 'memberliability'
        rows = []
        for e in fin:
            if c['category'] == 'financial_levels':
                if e['payment']['date'][:4] != str(y): continue
            elif e['billablePeriod']['start'][:4] != str(y): continue
            if 'institutional' in q and e['type']['coding'][0]['code'] != 'institutional': continue
            lvl = 'line' if any(i.get('adjudication') for i in e['item']) else 'header'
            rows.append(f"| {e['identifier'][0]['value']} | {e['billablePeriod']['start']} | {e['payment']['date']} | {e['created']} | {lvl} | {G._eob_amount(e, code):.2f} |")
        out.append(f"Final claim versions in scope ({len(rows)}). Amount column = {code}.\n\n| Claim number | Service | Payment | Created | Level | Amount |\n| --- | --- | --- | --- | --- | --- |\n" + "\n".join(rows) + "\n")
        out.append("Claim chains in scope that were void or superseded are excluded; check any chain by its related.claim links in the record.\n")
    elif c['category'] == 'anti_join':
        act = sorted({x['code']['coding'][0]['code'] for x in res if x['resourceType'] == 'Condition' and x['meta']['source'] == 'provider' and 'verificationStatus' not in x and x['clinicalStatus']['coding'][0]['code'] == 'active'})
        prov = sorted({x['code']['coding'][0]['code'] for x in res if x['resourceType'] == 'Condition' and x['meta']['source'] == 'provider' and 'verificationStatus' not in x})
        fin = G.check_finals(res)
        billed = sorted({d['diagnosisCodeableConcept']['coding'][0]['code'] for e in fin for d in e.get('diagnosis', []) if (y is None or e['billablePeriod']['start'][:4] == str(y))})
        out.append(f"- Active provider-recorded conditions (ICD-10): {', '.join(act)}\n- All provider-recorded conditions, not entered-in-error: {', '.join(prov)}\n- Diagnoses billed on claims in effect{' with service in '+str(y) if y else ''}: {', '.join(billed)}\n")
    else:
        a = next((x for x in ("Lakeside Clinic", "Northgate Hospital", "Riverbend Health") if "authored by " + x in q), None)
        for dr in C._latest(res, a):
            p, f = C._parse(dr)
            out.append(f"- Document {dr['id'][:8]} ({dr['date'][:10]}): problems " + ", ".join(f"{cd}{' NEGATED' if ng else ''} [{'active' if st == C.ACTIVE[0] else 'resolved'}]" for cd, st, ng in p) + f"; family history: {', '.join(f) or 'none'}\n")
out.append("\n## Reference contract\n\n```\n" + G.CONTRACT + "\n```\n")
open('/root/ev/spotcheck.md', 'w').write("".join(out))
print(len("".join(out)))
