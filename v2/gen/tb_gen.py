"""Track B tuning data: single-resource extraction cases in the style of the public core set, built from new
synthetic resources (different patients, values and codes), so prompt optimization never sees the public tests.
Answers are exact strings scored like promptfoo 'equals' (after trimming), plus a few list answers."""
import json, random, uuid
from datetime import date, timedelta

GIVEN = ["Maria", "Kwame", "Ingrid", "Tomas", "Aiko", "Ravi", "Leila", "Owen", "Sofia", "Mateo", "Hana", "Dmitri"]
FAMILY = ["Alvarez", "Mensah", "Larsen", "Kowalski", "Nakamura", "Patel", "Haddad", "Byrne", "Rossi", "Silva", "Kim", "Volkov"]
CITIES = [("Springfield", "IL", "62701"), ("Madison", "WI", "53703"), ("Albany", "NY", "12207"), ("Salem", "OR", "97301"), ("Austin", "TX", "78701")]
STREETS = ["Oak Ave", "Maple St", "Cedar Rd", "Pine Ln", "Elm Blvd", "Birch Way"]
CONDS = [("38341003", "Hypertensive disorder"), ("44054006", "Diabetes mellitus type 2"), ("195967001", "Asthma"),
         ("13645005", "Chronic obstructive lung disease"), ("49436004", "Atrial fibrillation"), ("69896004", "Rheumatoid arthritis")]
SEV = [("24484000", "Severe"), ("6736007", "Moderate"), ("255604002", "Mild")]
MEDS = [("197361", "Amlodipine 5 MG Oral Tablet"), ("860975", "Metformin 500 MG Oral Tablet"), ("314076", "Lisinopril 10 MG Oral Tablet"),
        ("617314", "Atorvastatin 10 MG Oral Tablet"), ("198211", "Simvastatin 40 MG Oral Tablet")]  # RxNorm-style ids; answers come from the resource itself


def rid(rng):
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def patient_case(rng):
    g, f, mid = rng.choice(GIVEN), rng.choice(FAMILY), rng.choice(GIVEN)
    nick = g[:3]
    city, st, zp = rng.choice(CITIES)
    num, street, unit = rng.randint(10, 9999), rng.choice(STREETS), f"Unit {rng.randint(1, 30)}"
    dob = date(1940, 1, 1) + timedelta(days=rng.randint(0, 365 * 60))
    res = {"resourceType": "Patient", "id": rid(rng),
           "name": [{"use": "official", "family": f, "given": [g, mid], "prefix": [rng.choice(["Ms.", "Mr.", "Dr."])]},
                    {"use": "nickname", "given": [nick]}],
           "gender": rng.choice(["female", "male"]), "birthDate": dob.isoformat(),
           "address": [{"use": "home", "line": [f"{num} {street}", unit], "city": city, "state": st, "postalCode": zp}],
           "telecom": [{"system": "phone", "value": f"555-{rng.randint(100,999)}-{rng.randint(1000,9999)}", "use": "mobile"}]}
    qs = [("What is the patient's date of birth?", dob.isoformat()),
          ("What is the patient's nickname?", nick),
          ("What state does the patient live in?", st),
          ("What is the patient's postal code?", zp),
          ("What is the patient's family name?", f),
          ("What is the patient's mobile phone number?", res["telecom"][0]["value"]),
          ("What is the patient's administrative gender?", res["gender"])]
    return res, qs


def condition_case(rng):
    code, disp = rng.choice(CONDS)
    sev = rng.choice(SEV + [None])
    onset = date(2015, 1, 1) + timedelta(days=rng.randint(0, 3000))
    status = rng.choice(["active", "resolved", "inactive"])
    res = {"resourceType": "Condition", "id": rid(rng),
           "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical", "code": status}]},
           "code": {"coding": [{"system": "http://snomed.info/sct", "code": code, "display": disp}], "text": disp},
           "onsetDateTime": onset.isoformat(), "subject": {"reference": "Patient/example"}}
    if sev:
        res["severity"] = {"coding": [{"system": "http://snomed.info/sct", "code": sev[0], "display": sev[1]}]}
    qs = [("When did the patient develop the condition?", onset.isoformat()),
          ("What is the SNOMED code for the condition?", code),
          ("What is the clinical status of the condition?", status),
          ("What is the severity of the condition?", sev[1] if sev else "N/A")]
    return res, qs


def bp_case(rng):
    sys_, dia = rng.randint(95, 175), rng.randint(55, 105)
    d = date(2023, 1, 1) + timedelta(days=rng.randint(0, 900))
    res = {"resourceType": "Observation", "id": rid(rng), "status": "final",
           "code": {"coding": [{"system": "http://loinc.org", "code": "85354-9", "display": "Blood pressure panel with all children optional"}]},
           "effectiveDateTime": d.isoformat(), "subject": {"reference": "Patient/example"},
           "component": [{"code": {"coding": [{"system": "http://loinc.org", "code": "8480-6", "display": "Systolic blood pressure"}]},
                          "valueQuantity": {"value": sys_, "unit": "mmHg", "system": "http://unitsofmeasure.org", "code": "mm[Hg]"}},
                         {"code": {"coding": [{"system": "http://loinc.org", "code": "8462-4", "display": "Diastolic blood pressure"}]},
                          "valueQuantity": {"value": dia, "unit": "mmHg", "system": "http://unitsofmeasure.org", "code": "mm[Hg]"}}]}
    qs = [("What is the systolic blood pressure value (including unit)?", f"{sys_} mmHg"),
          ("What is the diastolic blood pressure value (including unit)?", f"{dia} mmHg"),
          ("What is the complete blood pressure reading in systolic/diastolic format?", f"{sys_}/{dia} mmHg"),
          ("What is the systolic blood pressure value?", str(sys_)),
          ("On what date was the blood pressure measured?", d.isoformat())]
    return res, qs


def med_case(rng):
    code, disp = rng.choice(MEDS)
    freq = rng.choice([1, 2, 3, 4])
    qty = rng.choice([1, 2])
    status = rng.choice(["active", "completed", "stopped", "on-hold"])
    res = {"resourceType": "MedicationRequest", "id": rid(rng), "status": status, "intent": "order",
           "medicationCodeableConcept": {"coding": [{"system": "http://www.nlm.nih.gov/research/umls/rxnorm", "code": code, "display": disp}], "text": disp},
           "subject": {"reference": "Patient/example"},
           "dosageInstruction": [{"timing": {"repeat": {"frequency": freq, "period": 1, "periodUnit": "d"}},
                                  "doseAndRate": [{"doseQuantity": {"value": qty, "unit": "tablet" if qty == 1 else "tablets"}}]}]}
    qs = [("What is the daily frequency?", str(freq)),
          ("What is the medication name and strength?", disp.replace(" Oral Tablet", "")),
          ("What is the dose quantity?", f"{qty} {'tablet' if qty == 1 else 'tablets'}"),
          ("What is the status of the medication request?", status),
          ("What is the RxNorm code for the medication?", code)]
    return res, qs


def eob_case(rng):
    sub = round(rng.uniform(200, 5000), 2)
    paid = round(sub * rng.uniform(0.2, 0.7), 2)
    mem = round(rng.choice([0, 25, 50, 100]) * 1.0, 2)
    svc = date(2022, 1, 1) + timedelta(days=rng.randint(0, 1000))
    created = svc + timedelta(days=rng.randint(2, 20))
    res = {"resourceType": "ExplanationOfBenefit", "id": rid(rng), "status": "active", "use": "claim", "outcome": "complete",
           "type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/claim-type", "code": "professional"}]},
           "billablePeriod": {"start": svc.isoformat(), "end": svc.isoformat()}, "created": created.isoformat(),
           "total": [{"category": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/adjudication", "code": "submitted"}]}, "amount": {"value": sub, "currency": "USD"}},
                     {"category": {"coding": [{"system": "http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudication", "code": "paidtoprovider"}]}, "amount": {"value": paid, "currency": "USD"}},
                     {"category": {"coding": [{"system": "http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudication", "code": "memberliability"}]}, "amount": {"value": mem, "currency": "USD"}}]}
    qs = [("What is the total submitted amount (number only)?", f"{sub:.2f}"),
          ("What is the total paid to provider (number only)?", f"{paid:.2f}"),
          ("How many days elapsed between the billable period start and the claim creation date?", str((created - svc).days)),
          ("What is the member liability (number only)?", f"{mem:.2f}")]
    return res, qs


def build(seed, n_resources=60):
    rng = random.Random(seed)
    makers = [patient_case, condition_case, bp_case, med_case, eob_case]
    out = []
    for i in range(n_resources):
        res, qs = makers[i % len(makers)](rng)
        q, a = rng.choice(qs)
        out.append({"id": f"tb{seed}-{i}", "resource": json.dumps(res, indent=2), "question": q, "answer": a, "kind": res["resourceType"]})
    return out


if __name__ == "__main__":
    import sys
    tr, sel = build(424242, 80), build(434343, 40)
    json.dump({"train": tr, "select": sel}, open(sys.argv[1], "w"), indent=1)
    print(len(tr), len(sel))
