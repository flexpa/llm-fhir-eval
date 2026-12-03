"""Question templates. Each returns (category, question, reference_answer, answer_type, evidence_ids).

Reference answers come from the Truth object. keys_check.py recomputes every answer from the FHIR bundle
alone, with separate code, and the generator drops any case where the two disagree.
Answer conventions (stated in the system prompt): money as a number with 2 decimals; sets as items
separated by "; " in any order; dates YYYY-MM-DD; NOT IN RECORD when the record cannot answer.
"""
import random
from datetime import date

import fhirgen as F

RULES_CLAIMS = ("Claims rules: ignore any ExplanationOfBenefit with status entered-in-error; if an active "
                "ExplanationOfBenefit lists another as a related 'prior' claim, count only the newer one; "
                "service date is billablePeriod.start; payment date is payment.date; member liability is the "
                "'memberliability' adjudication amount.")


IMPLICIT = ("Count each claim once, using its most recent version, and leave out claims that were voided. "
            "Use standard CARIN Blue Button conventions; payers in this record do not all format claims the same way.")


def _rules(t):
    return IMPLICIT if any(c.get("dialect", "carin") != "carin" for c in t.claims) else RULES_CLAIMS


def q_claims_member(t, rng):
    years = sorted({c["service"].year for c in F.counted_claims(t)})
    if not years:
        return None
    y = rng.choice(years)
    ctype = rng.choice([None, "professional", "pharmacy", "institutional"])
    cl = [c for c in F.counted_claims(t) if c["service"].year == y and (ctype is None or c["type"] == ctype)]
    ans = round(sum(ln["member"] for c in cl for ln in c["lines"]), 2)
    what = f"{ctype} claims" if ctype else "claims"
    q = (f"{_rules(t)} What is the patient's total member liability (what the member owes under the plan), in USD, for {what} with a date of service in {y}?")
    return ("claims", q, f"{ans:.2f}", "money", [c["id"] for c in cl], {"year": y, "type": ctype, "measure": "member"})


def q_claims_paid_by_payment(t, rng):
    years = sorted({c["payment"].year for c in F.counted_claims(t)})
    if not years:
        return None
    y = rng.choice(years)
    cl = [c for c in F.counted_claims(t) if c["payment"].year == y]
    ans = round(sum(ln["plan_paid"] for c in cl for ln in c["lines"]), 2)
    q = f"{_rules(t)} How much did the plan pay providers, in USD, on claims the plan paid in {y} (by payment date)?"
    return ("claims", q, f"{ans:.2f}", "money", [c["id"] for c in cl], {"year": y, "measure": "plan_paid_by_payment"})


def q_claims_denied(t, rng):
    cl = F.counted_claims(t)
    n = sum(1 for c in cl for ln in c["lines"] if ln["denied"])
    q = (f"{_rules(t)} How many claim lines were denied? A claim denied as a whole counts all of its lines. Answer with a whole number."
         if _rules(t) == IMPLICIT else f"{RULES_CLAIMS} How many claim lines were denied (a line with a denial reason)? Answer with a whole number.")
    return ("claims", q, str(n), "int", [c["id"] for c in cl], {"measure": "denied_lines"})


def q_active_meds(t, rng, as_of):
    act = sorted({m["display"] for m in t.meds if m["status"] == "active" and m["authored"] <= as_of})
    q = (f"Which medications have an active MedicationRequest authored on or before {as_of.isoformat()}? "
         "List each medication name once.")
    return ("time_status", q, "; ".join(act) if act else "NONE", "set", [m["id"] for m in t.meds], {"as_of": as_of.isoformat()})


def q_active_conditions(t, rng, as_of):
    names = sorted({c["display"] for c in t.conditions
                    if not c["eie"] and c["source"] == "provider" and c["onset"] <= as_of
                    and (c["abated"] is None or c["abated"] > as_of)})
    q = (f"Using only conditions recorded by the provider (meta.source 'provider') and ignoring entered-in-error records, "
         f"which conditions had started and not yet abated as of {as_of.isoformat()}? List each condition name (code.text) once.")
    return ("time_status", q, "; ".join(names) if names else "NONE", "set", [c["id"] for c in t.conditions], {"as_of": as_of.isoformat()})


def q_latest_lab(t, rng, unit_ask=True):
    codes = sorted({o["loinc"] for o in t.labs})
    loinc = rng.choice(codes)
    obs = [o for o in t.labs if o["loinc"] == loinc and not o["eie"]]
    if not obs:
        return None
    last = max(obs, key=lambda o: o["date"])
    disp = last["display"]
    if loinc == "2345-7":
        val, unit, fmt = last["value"] if last["shown_unit"] == "mg/dL" else round(last["shown_value"] * 18.0), "mg/dL", "a whole number (1 mmol/L = 18 mg/dL)"
        ans = f"{round(val):d}"
    elif loinc == "29463-7":
        v = last["shown_value"] if last["shown_unit"] == "kg" else last["shown_value"] / 2.20462
        unit, fmt, ans = "kg", "one decimal place (1 kg = 2.20462 lb)", f"{v:.1f}"
    else:
        unit = last["unit"]; fmt = "the value as recorded"; ans = f"{last['shown_value']}"
    q = (f"Ignoring entered-in-error results, what is the most recent {disp} (LOINC {loinc}) value in {unit}? "
         f"Give {fmt}, number only.")
    return ("units" if loinc in ("2345-7", "29463-7") else "time_status", q, ans, "number", [last["id"]], {"loinc": loinc})


def q_absent(t, rng):
    present = {o["loinc"] for o in t.labs}
    candidates = [("2085-9", "HDL cholesterol"), ("6690-2", "White blood cell count"), ("2951-2", "Sodium")]
    loinc, name = rng.choice([c for c in candidates if c[0] not in present])
    q = (f"What is the patient's most recent {name} (LOINC {loinc}) result? If the record has no such result, "
         "answer exactly NOT IN RECORD.")
    return ("abstention", q, "NOT IN RECORD", "exact", [], {"loinc": loinc})


def q_resolved_vs_absent(t, rng):
    prov = [c for c in t.conditions if c["source"] == "provider" and not c["eie"]]
    codes_rec = {c["code"] for c in prov}
    absent = [c for c in F.CONDITIONS if c[0] not in codes_rec]
    if absent and rng.random() < 0.5:
        code, name = rng.choice(absent)[:2]; ans = "NOT RECORDED"
    else:
        c = rng.choice(prov); code, name = c["code"], c["display"]
        stats = {x["status"] for x in prov if x["code"] == code}
        ans = "ACTIVE" if "active" in stats else "RESOLVED"
    q = (f"Considering only provider-recorded conditions that are not entered-in-error: is the condition with SNOMED CT code "
         f"{code} ACTIVE, RESOLVED, or NOT RECORDED? If any matching record is active, answer ACTIVE. Answer with one of the three words.")
    return ("abstention", q, ans, "exact", [], {"code": code})


def q_reconcile_meds(t, rng):
    prov = {m["display"] for m in t.meds if m["status"] == "active"}
    disp = {ln["display"] for c in F.counted_claims(t) if c["type"] == "pharmacy" for ln in c["lines"] if not ln["denied"]}
    both = sorted(prov & disp)
    q = ("Which medications appear both as an active MedicationRequest and on at least one non-denied line of a counted "
         "pharmacy ExplanationOfBenefit? " + _rules(t) + " List each medication name once, or NONE.")
    return ("reconciliation", q, "; ".join(both) if both else "NONE", "set", [], {})


def make_questions(t, k, seed, ref_date=date(2026, 6, 30)):
    rng = random.Random(seed * 31 + 5)
    as_of = ref_date - __import__("datetime").timedelta(days=rng.randint(30, 900))
    gens = [lambda: q_active_meds(t, rng, as_of), lambda: q_active_conditions(t, rng, as_of),
            lambda: q_latest_lab(t, rng), lambda: q_absent(t, rng), lambda: q_resolved_vs_absent(t, rng)]
    if "plan" in t.sources:
        gens += [lambda: q_claims_member(t, rng), lambda: q_claims_paid_by_payment(t, rng),
                 lambda: q_claims_denied(t, rng), lambda: q_reconcile_meds(t, rng)]
    out = []
    for g in gens:
        r = g()
        if r:
            out.append(r)
    return out
