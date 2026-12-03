"""Synthetic patient-record generator for llm-fhir-eval v2 (Track A and Track B tuning data).

Everything is synthetic and seeded. A record is a FHIR R4 Bundle built from a plain Python "truth" object,
so answer keys can be computed from the truth (reference calculation) and, independently, from the FHIR
JSON itself (check calculation in keys_check.py). Difficulty is set by knobs:

  size        number of clinical resources (10, 100, 1000 ...)
  sources     1 = one source, 2 = provider + plan, 3 = + a TEFCA-style C-CDA document reference
  claims      0 clean, 1 + denied lines, 2 + reversals (entered-in-error) and replacements
  distractors 0 none, 1 similar codes and dates, 2 + conflicting duplicate records
  units       0 native, 1 mixed units (mg/dL and mmol/L glucose, lb and kg weight)

Codes come from small curated tables. Questions are about the record's own content, so a key never depends
on an external terminology lookup.
"""
import json
import random
import uuid
from dataclasses import dataclass, field
from datetime import date, timedelta

# ---------- curated code tables (display strings as commonly used; keys never depend on them) ----------
CONDITIONS = [
    ("44054006", "Diabetes mellitus type 2", "E11.9"),
    ("38341003", "Hypertensive disorder, systemic arterial", "I10"),
    ("195967001", "Asthma", "J45.909"),
    ("55822004", "Hyperlipidemia", "E78.5"),
    ("35489007", "Depressive disorder", "F32.9"),
    ("40055000", "Chronic sinusitis", "J32.9"),
    ("399211009", "History of myocardial infarction", "I25.2"),
    ("73211009", "Diabetes mellitus", "E11.9"),  # distractor: near-duplicate of 44054006
]
LABS = [  # loinc, display, unit, low, high, decimals
    ("2345-7", "Glucose [Mass/volume] in Serum or Plasma", "mg/dL", 70, 99, 0),
    ("4548-4", "Hemoglobin A1c/Hemoglobin.total in Blood", "%", 4.0, 5.6, 1),
    ("2093-3", "Cholesterol [Mass/volume] in Serum or Plasma", "mg/dL", 125, 200, 0),
    ("718-7", "Hemoglobin [Mass/volume] in Blood", "g/dL", 12.0, 17.5, 1),
    ("2160-0", "Creatinine [Mass/volume] in Serum or Plasma", "mg/dL", 0.6, 1.3, 2),
]
VITALS = [
    ("29463-7", "Body weight", "kg", 50, 110, 1),
    ("8302-2", "Body height", "cm", 150, 195, 1),
]
MEDS = [  # local id, display (RxNorm-style text). Codes are synthetic local ids on purpose.
    ("med-metformin-500", "metformin hydrochloride 500 MG Oral Tablet"),
    ("med-lisinopril-10", "lisinopril 10 MG Oral Tablet"),
    ("med-atorvastatin-20", "atorvastatin 20 MG Oral Tablet"),
    ("med-albuterol-inh", "albuterol 0.09 MG/ACTUAT Metered Dose Inhaler"),
    ("med-sertraline-50", "sertraline 50 MG Oral Tablet"),
    ("med-amlodipine-5", "amlodipine 5 MG Oral Tablet"),
]
PROC_CPT = [("99213", "Office visit, established patient, low complexity"),
            ("99214", "Office visit, established patient, moderate complexity"),
            ("80053", "Comprehensive metabolic panel"), ("83036", "Hemoglobin A1c"),
            ("71046", "Chest X-ray, 2 views"), ("93000", "Electrocardiogram, complete")]
GIVEN = ["Ana", "Ben", "Chloe", "Dev", "Elena", "Femi", "Grace", "Hiro", "Ines", "Jonah", "Kira", "Luis"]
FAMILY = ["Okafor", "Lindqvist", "Moreau", "Tanaka", "Reyes", "Novak", "Haddad", "Brennan", "Ivanova", "Sato"]
CITIES = [("Columbus", "OH", "43215"), ("Tucson", "AZ", "85701"), ("Raleigh", "NC", "27601"), ("Boise", "ID", "83702")]


def rid(rng):
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def d(x):
    return x.isoformat()


@dataclass
class Knobs:
    size: int = 10
    sources: int = 1
    claims: int = 0
    distractors: int = 0
    units: int = 0
    dialects: int = 0   # 0 canonical CARIN BB; 1 mixed payer styles (legacy codes, gaps, payer-specific denials, unlinked replacements)

    def tag(self):
        return f"s{self.size}-src{self.sources}-c{self.claims}-d{self.distractors}-u{self.units}-p{self.dialects}"


@dataclass
class Truth:
    """Plain-Python ground truth for one patient, kept alongside the FHIR bundle."""
    patient: dict = field(default_factory=dict)
    conditions: list = field(default_factory=list)   # dicts: id, code, display, icd, status, onset, abated, eie, source
    labs: list = field(default_factory=list)         # dicts: id, loinc, display, value_mgdl_or_native, unit, shown_value, shown_unit, date, eie
    meds: list = field(default_factory=list)         # dicts: id, code, display, status, authored, source
    claims: list = field(default_factory=list)       # dicts: see make_claims
    coverage: dict = field(default_factory=dict)
    sources: list = field(default_factory=list)


# ---------- truth generation ----------
def make_truth(seed: int, k: Knobs, ref_date=date(2026, 6, 30)) -> Truth:
    rng = random.Random(seed)
    t = Truth()
    g = rng.choice(["female", "male"])
    city = rng.choice(CITIES)
    t.patient = {
        "id": rid(rng), "given": rng.choice(GIVEN), "family": rng.choice(FAMILY), "gender": g,
        "birthDate": d(date(1950, 1, 1) + timedelta(days=rng.randint(0, 365 * 50))),
        "city": city[0], "state": city[1], "postal": city[2],
        "marital": rng.choice(["M", "S", "D", "W"]), "member_id": f"MBR{rng.randint(10**7, 10**8 - 1)}",
    }
    t.sources = ["provider"] + (["plan"] if k.sources >= 2 else []) + (["tefca"] if k.sources >= 3 else [])
    start = ref_date - timedelta(days=365 * 4)

    def rdate(lo=start, hi=ref_date):
        return lo + timedelta(days=rng.randint(0, (hi - lo).days))

    # budget resources by size: ~15% conditions, 55% labs/vitals, 10% meds, 20% claims
    n_cond = max(2, k.size * 15 // 100)
    n_obs = max(3, k.size * 55 // 100)
    n_med = max(2, k.size * 10 // 100)
    n_claim = max(3, k.size * 20 // 100)

    pool = CONDITIONS if k.distractors >= 1 else [c for c in CONDITIONS if c[0] != "73211009"]
    for i in range(n_cond):
        code, disp, icd = pool[i % len(pool)] if i < len(pool) else rng.choice(pool)
        onset = rdate()
        abated = rdate(onset, ref_date) if rng.random() < 0.3 else None
        t.conditions.append({"id": rid(rng), "code": code, "display": disp, "icd": icd,
                             "status": "resolved" if abated else "active", "onset": onset, "abated": abated,
                             "eie": rng.random() < (0.1 if k.distractors >= 1 else 0), "source": "provider"})
    if k.distractors >= 2 and t.conditions:  # conflicting duplicate from the plan side
        c = rng.choice(t.conditions)
        t.conditions.append(dict(c, id=rid(rng), status="resolved" if c["status"] == "active" else "active",
                                 abated=None if c["status"] != "active" else rdate(c["onset"], ref_date),
                                 eie=False, source="plan", conflict_of=c["id"]))

    for i in range(n_obs):
        loinc, disp, unit, lo, hi, dec = (LABS + VITALS)[i % len(LABS + VITALS)] if i < len(LABS + VITALS) else rng.choice(LABS + VITALS)
        val = round(rng.uniform(lo * 0.8, hi * 1.3), dec)
        shown_val, shown_unit = val, unit
        if k.units >= 1 and loinc == "2345-7" and rng.random() < 0.5:
            shown_val, shown_unit = round(val / 18.0, 1), "mmol/L"
        if k.units >= 1 and loinc == "29463-7" and rng.random() < 0.5:
            shown_val, shown_unit = round(val * 2.20462, 1), "[lb_av]"
        t.labs.append({"id": rid(rng), "loinc": loinc, "display": disp, "value": val, "unit": unit,
                       "shown_value": shown_val, "shown_unit": shown_unit, "date": rdate(),
                       "eie": rng.random() < (0.08 if k.distractors >= 1 else 0)})
    # make sure 'latest' lookups are unambiguous: no two non-eie results of a code on the same day
    seen = set()
    for o in sorted(t.labs, key=lambda o: o["date"]):
        while (o["loinc"], o["date"]) in seen:
            o["date"] += timedelta(days=1)
        seen.add((o["loinc"], o["date"]))

    for i in range(n_med):
        code, disp = MEDS[i % len(MEDS)] if i < len(MEDS) else rng.choice(MEDS)
        authored = rdate()
        status = rng.choice(["active", "active", "stopped", "completed"])
        end = None if status == "active" else rdate(authored, ref_date)
        t.meds.append({"id": rid(rng), "code": code, "display": disp, "status": status, "authored": authored,
                       "end": end, "source": "provider"})

    t.coverage = {"id": rid(rng), "payer": rng.choice(["Example Health Plan", "Sample Mutual", "Demo Care Alliance"]),
                  "plan": rng.choice(["Silver PPO", "Gold HMO", "Bronze EPO"]),
                  "start": d(date(ref_date.year - 4, 1, 1))}
    if k.sources >= 2:
        make_claims(t, rng, n_claim, k, rdate)
    return t


def make_claims(t, rng, n, k, rdate):
    """Each claim: lines with submitted, allowed, plan_paid, member_liability (copay+coinsurance+deductible).
    Rules (also stated in every claims question):
      - an EOB with status entered-in-error never counts;
      - if an active EOB lists another as related 'prior', the prior one is replaced and does not count;
      - a denied line has allowed = plan_paid = member_liability = 0;
      - 'service date' is billablePeriod.start, 'payment date' is payment.date."""
    for i in range(n):
        ctype = rng.choice(["professional", "professional", "institutional", "pharmacy"])
        svc = rdate()
        lines = []
        for j in range(rng.randint(1, 3) if ctype != "pharmacy" else 1):
            if ctype == "pharmacy":
                act = [m for m in t.meds if m["status"] == "active"]
                med = rng.choice(act if act and rng.random() < 0.7 else t.meds) if t.meds else {"code": MEDS[0][0], "display": MEDS[0][1]}
                code, disp = med["code"], med["display"]
            else:
                code, disp = rng.choice(PROC_CPT)
            sub = round(rng.uniform(40, 900 if ctype != "institutional" else 4000), 2)
            denied = k.claims >= 1 and rng.random() < 0.15
            if denied:
                allowed = paid = copay = coins = ded = 0.0
            else:
                allowed = round(sub * rng.uniform(0.4, 0.8), 2)
                copay = float(rng.choice([0, 10, 20, 35])) if ctype != "institutional" else 0.0
                ded = round(min(allowed - copay, rng.choice([0, 0, 50, 150])), 2) if allowed > copay else 0.0
                coins = round((allowed - copay - ded) * rng.choice([0, 0.1, 0.2]), 2)
                paid = round(allowed - copay - ded - coins, 2)
            lines.append({"seq": j + 1, "code": code, "display": disp, "submitted": sub, "allowed": allowed,
                          "copay": copay, "deductible": ded, "coinsurance": coins,
                          "member": round(copay + ded + coins, 2), "plan_paid": paid, "denied": denied})
        pay = svc + timedelta(days=rng.randint(10, 75))
        dialect = "carin" if k.dialects == 0 else rng.choice(["carin", "legacy", "gap", "anthem", "uhc"])
        if dialect == "uhc" and any(l["denied"] for l in lines):  # UHC-style: denial is claim-level only
            for l in lines:
                l.update(denied=True, allowed=0.0, copay=0.0, deductible=0.0, coinsurance=0.0, member=0.0, plan_paid=0.0)
        t.claims.append({"id": rid(rng), "type": ctype, "service": svc, "payment": pay, "lines": lines,
                         "status": "active", "prior": None, "dialect": dialect,
                         "number": f"CLM{rng.randint(10**9, 10**10 - 1)}", "created": svc + timedelta(days=2)})
    if k.claims >= 2 and len(t.claims) >= 3:
        # one reversal (entered-in-error) and one replacement
        eie = rng.choice(t.claims)
        eie["status"] = "entered-in-error"
        orig = rng.choice([c for c in t.claims if c["status"] == "active"])
        rep = json.loads(json.dumps(orig, default=str))
        rep.update(id=rid(rng), prior=orig["id"], service=orig["service"], payment=orig["payment"] + timedelta(days=30),
                   created=orig["created"] + timedelta(days=30), number=orig["number"] + "-A1", prior_number=orig["number"], dialect=orig["dialect"],
                   linked=True)  # unlinked supersession is not defensible without a documented payer policy (Astra, 23 Nov)
        for ln in rep["lines"]:  # corrected amounts
            if not ln["denied"]:
                ln["coinsurance"] = round(ln["coinsurance"] + 5.0, 2)
                ln["member"] = round(ln["copay"] + ln["deductible"] + ln["coinsurance"], 2)
                ln["plan_paid"] = round(ln["allowed"] - ln["member"], 2)
        t.claims.append(rep)


def counted_claims(t):
    replaced = {c["prior"] for c in t.claims if c["status"] == "active" and c["prior"]}
    return [c for c in t.claims if c["status"] == "active" and c["id"] not in replaced]


# ---------- FHIR rendering ----------
def _cc(system, code, display, text=None):
    out = {"coding": [{"system": system, "code": code, "display": display}]}
    if text:
        out["text"] = text
    return out


def _money(v):
    return {"value": v, "currency": "USD"}


def to_bundle(t: Truth, k: Knobs, seed: int) -> dict:
    rng = random.Random(seed + 7)
    P = t.patient
    pref = f"Patient/{P['id']}"
    ents = []

    def add(res):
        ents.append({"fullUrl": f"urn:uuid:{res['id']}", "resource": res})

    add({"resourceType": "Patient", "id": P["id"],
         "identifier": [{"system": "https://plan.example.org/member-id", "value": P["member_id"]}],
         "name": [{"family": P["family"], "given": [P["given"]]}], "gender": P["gender"], "birthDate": P["birthDate"],
         "address": [{"city": P["city"], "state": P["state"], "postalCode": P["postal"]}],
         "maritalStatus": _cc("http://terminology.hl7.org/CodeSystem/v3-MaritalStatus", P["marital"],
                              {"M": "Married", "S": "Never Married", "D": "Divorced", "W": "Widowed"}[P["marital"]])})
    org = {"provider": rid(rng), "plan": rid(rng)}
    add({"resourceType": "Organization", "id": org["provider"], "name": "Riverside Family Medicine"})
    if "plan" in t.sources:
        add({"resourceType": "Organization", "id": org["plan"], "name": t.coverage["payer"]})
        add({"resourceType": "Coverage", "id": t.coverage["id"], "status": "active", "beneficiary": {"reference": pref},
             "payor": [{"reference": f"Organization/{org['plan']}"}], "period": {"start": t.coverage["start"]},
             "class": [{"type": _cc("http://terminology.hl7.org/CodeSystem/coverage-class", "plan", "Plan"),
                        "value": t.coverage["plan"], "name": t.coverage["plan"]}],
             "subscriberId": P["member_id"]})
    for c in t.conditions:
        res = {"resourceType": "Condition", "id": c["id"], "subject": {"reference": pref},
               "clinicalStatus": _cc("http://terminology.hl7.org/CodeSystem/condition-clinical", c["status"], c["status"].title()),
               "code": {"coding": [{"system": "http://snomed.info/sct", "code": c["code"], "display": c["display"]},
                                   {"system": "http://hl7.org/fhir/sid/icd-10-cm", "code": c["icd"]}], "text": c["display"]},
               "onsetDateTime": d(c["onset"]), "meta": {"source": c["source"]}}
        if c["abated"]:
            res["abatementDateTime"] = d(c["abated"])
        if c["eie"]:
            res["verificationStatus"] = _cc("http://terminology.hl7.org/CodeSystem/condition-ver-status", "entered-in-error", "Entered in Error")
        add(res)
    for o in t.labs:
        cat = "vital-signs" if o["loinc"] in ("29463-7", "8302-2") else "laboratory"
        add({"resourceType": "Observation", "id": o["id"], "status": "entered-in-error" if o["eie"] else "final",
             "category": [_cc("http://terminology.hl7.org/CodeSystem/observation-category", cat, cat.title())],
             "code": _cc("http://loinc.org", o["loinc"], o["display"]), "subject": {"reference": pref},
             "effectiveDateTime": d(o["date"]),
             "valueQuantity": {"value": o["shown_value"], "unit": o["shown_unit"], "system": "http://unitsofmeasure.org", "code": o["shown_unit"]}})
    for m in t.meds:
        res = {"resourceType": "MedicationRequest", "id": m["id"], "status": m["status"], "intent": "order",
               "medicationCodeableConcept": _cc("https://example.org/local-med", m["code"], m["display"], m["display"]),
               "subject": {"reference": pref}, "authoredOn": d(m["authored"])}
        if m["end"]:
            res["dispenseRequest"] = {"validityPeriod": {"start": d(m["authored"]), "end": d(m["end"])}}
        add(res)
    for c in t.claims:
        add(render_eob(c, t, org, pref))
    rng.shuffle(ents)
    ents.sort(key=lambda e: e["resource"]["resourceType"] != "Patient")  # Patient first, rest shuffled
    return {"resourceType": "Bundle", "type": "collection", "entry": ents}


C4BB = "http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudication"
HL7ADJ = "http://terminology.hl7.org/CodeSystem/adjudication"
LEGACY = "http://hl7.org/fhir/us/carin-bb/CodeSystem/carin-bb-adjudicationcategory"  # early-draft v0.1.0 codes some payers still send
CARC = "https://x12.org/codes/claim-adjustment-reason-codes"


def _a(system, code, display, amount=None, reason=None):
    x = {"category": _cc(system, code, display)}
    if amount is not None:
        x["amount"] = _money(amount)
    if reason:
        x["reason"] = _cc(CARC, reason[0], reason[1])
    return x


def render_eob(c, t, org, pref):
    """Render one claim in its payer dialect. Facts are identical across dialects; only the representation changes."""
    dia = c.get("dialect", "carin")
    items, tot = [], {"submitted": 0.0, "member": 0.0, "paid": 0.0}
    all_denied = all(l["denied"] for l in c["lines"])
    any_denied = any(l["denied"] for l in c["lines"])
    for ln in c["lines"]:
        sub, alw, cp, ded, co, mem, paid = (ln[k] for k in ("submitted", "allowed", "copay", "deductible", "coinsurance", "member", "plan_paid"))
        disc = round(sub - alw, 2)
        if dia == "carin":
            adj = [_a(HL7ADJ, "submitted", "Submitted Amount", sub), _a(HL7ADJ, "eligible", "Eligible Amount", alw),
                   _a(HL7ADJ, "copay", "CoPay", cp), _a(HL7ADJ, "deductible", "Deductible", ded),
                   _a(C4BB, "coinsurance", "Co-insurance", co), _a(C4BB, "memberliability", "Member liability", mem),
                   _a(C4BB, "paidtoprovider", "Paid to provider", paid)]
            if ln["denied"]:
                adj.append(_a("http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudicationDiscriminator", "denialreason", "Denial Reason",
                              reason=("50", "Not deemed a medical necessity")))
        elif dia == "legacy":  # early-draft codes; no member liability stated (derive copay + deductible + coinsurance)
            adj = [_a(LEGACY, "submittedamount", "Submitted Amount", sub), _a(LEGACY, "allowedamount", "Allowed Amount", alw),
                   _a(LEGACY, "copayamount", "Copay Amount", cp), _a(LEGACY, "deductibleamount", "Deductible Amount", ded),
                   _a(LEGACY, "coinsuranceamount", "Coinsurance Amount", co), _a(LEGACY, "paymentamount", "Payment Amount", paid)]
            if ln["denied"]:
                adj.append(_a(LEGACY, "denialreason", "Denial Reason", reason=("97", "Payment included in another service")))
        elif dia == "gap":  # coinsurance and member liability left out; identities recover them
            adj = [_a(HL7ADJ, "submitted", "Submitted Amount", sub), _a(C4BB, "discount", "Discount", disc if not ln["denied"] else sub),
                   _a(HL7ADJ, "eligible", "Eligible Amount", alw), _a(HL7ADJ, "benefit", "Benefit Amount", paid),
                   _a(HL7ADJ, "copay", "CoPay", cp), _a(HL7ADJ, "deductible", "Deductible", ded)]
            if ln["denied"]:
                adj.append(_a("http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudicationDiscriminator", "denialreason", "Denial Reason",
                              reason=("50", "Not deemed a medical necessity")))
        elif dia == "anthem":  # denial as an adjustment-reason adjudication with an X12 CARC
            adj = [_a(HL7ADJ, "submitted", "Submitted Amount", sub), _a(HL7ADJ, "eligible", "Eligible Amount", alw),
                   _a(HL7ADJ, "copay", "CoPay", cp), _a(HL7ADJ, "deductible", "Deductible", ded),
                   _a(C4BB, "coinsurance", "Co-insurance", co), _a(C4BB, "memberliability", "Member liability", mem),
                   _a(C4BB, "paidtoprovider", "Paid to provider", paid)]
            if ln["denied"]:
                adj.append(_a(C4BB, "adjustmentreason", "Adjustment Reason", reason=("204", "This service/equipment/drug is not covered under the patient's current benefit plan")))
        else:  # uhc: amounts only; denial shown only in claim-level disposition
            adj = [_a(HL7ADJ, "submitted", "Submitted Amount", sub), _a(HL7ADJ, "eligible", "Eligible Amount", alw),
                   _a(HL7ADJ, "copay", "CoPay", cp), _a(HL7ADJ, "deductible", "Deductible", ded),
                   _a(C4BB, "coinsurance", "Co-insurance", co), _a(C4BB, "memberliability", "Member liability", mem),
                   _a(C4BB, "paidtoprovider", "Paid to provider", paid)]
        sys_ = "https://example.org/local-med" if c["type"] == "pharmacy" else "http://www.ama-assn.org/go/cpt"
        items.append({"sequence": ln["seq"], "productOrService": _cc(sys_, ln["code"], ln["display"]),
                      "servicedDate": d(c["service"]), "adjudication": adj})
        tot["submitted"] += sub; tot["member"] += mem; tot["paid"] += paid
    status = c["status"]
    # Anthem has said it marks some denied claims 'cancelled', but FHIR defines cancelled as withdrawn, and without
    # knowing the payer a reader can't tell the two apart. Pilot 2 showed every model reading it as voided, so the
    # generator no longer uses it: Anthem-style denials are line-level adjustment reasons only.
    res = {"resourceType": "ExplanationOfBenefit", "id": c["id"], "status": status, "use": "claim", "outcome": "complete",
           "identifier": [{"type": _cc("http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBIdentifierType", "uc", "Unique Claim ID"),
                           "system": "https://plan.example.org/claim-number", "value": c.get("number", c["id"][:10])}],
           "type": _cc("http://terminology.hl7.org/CodeSystem/claim-type", c["type"], c["type"].title()),
           "patient": {"reference": pref}, "insurer": {"reference": f"Organization/{org['plan']}"},
           "provider": {"reference": f"Organization/{org['provider']}"},
           "billablePeriod": {"start": d(c["service"]), "end": d(c["service"])},
           "created": d(c.get("created", c["service"] + timedelta(days=2))),
           "insurance": [{"focal": True, "coverage": {"reference": f"Coverage/{t.coverage['id']}"}}],
           "payment": {"date": d(c["payment"]), "amount": _money(round(tot["paid"], 2))}, "item": items}
    if dia in ("carin", "legacy"):
        res["payment"]["type"] = _cc("http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBPayerAdjudicationStatus",
                                     "denied" if all_denied else ("partiallypaid" if any_denied else "paid"), None)
        del res["payment"]["type"]["coding"][0]["display"]
    if dia == "uhc" and all_denied:
        res["disposition"] = "DENIED"
    if dia == "carin":
        res["total"] = [_a(HL7ADJ, "submitted", "Submitted Amount", round(tot["submitted"], 2)),
                        _a(C4BB, "memberliability", "Member liability", round(tot["member"], 2)),
                        _a(C4BB, "paidtoprovider", "Paid to provider", round(tot["paid"], 2))]
    if c["prior"] and c.get("linked", True):
        # R4 related.claim is Reference(Claim); no Claim resources exist here, so link by the prior claim's identifier
        res["related"] = [{"claim": {"identifier": {"system": "https://plan.example.org/claim-number", "value": c["prior_number"]}},
                           "relationship": _cc("http://terminology.hl7.org/CodeSystem/ex-relatedclaimrelationship", "prior", "Prior Claim")}]
    return res
