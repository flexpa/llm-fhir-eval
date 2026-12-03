"""v2 generator: claims-heavy records answered through FHIR search (retrieval mode).

Task families (Astra's ranking, 23 Nov): 1 paged multi-hop anti-joins, 2 claim lifecycle reconstruction,
5 bitemporal reconstruction (as-of a date), 6 multi-level financial reconciliation.
Rules the model needs live in CONTRACT, given to every model; questions carry only scope and output format.
Keys: computed from the Truth object (truth_*) and independently from the FHIR resources (check_*).
"""
import json, random, uuid
import ccda
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

CONTRACT = """REFERENCE CONTRACT (applies to every question)
Standards: FHIR R4 (4.0.1); CARIN Blue Button 2.1.0 for ExplanationOfBenefit (EOB); US Core for clinical resources.
Claim versions: each EOB is one version of a claim, identified by EOB.identifier (system https://plan.example.org/claim-number).
  Versions form a chain through related.claim.identifier with relationship 'prior' (the newer version points to the one it
  replaces). Keep entered-in-error versions when tracing the chain. A version is SUPERSEDED only when a version that is
  not entered-in-error lists it as prior, so a later valid version can replace an intermediate void one. The claim's
  FINAL version is the newest version in its chain (by these links, not by created date) that is not superseded. If that
  final version is entered-in-error, the whole claim is void and contributes nothing. Never count more than one version.
As of a date D: use only versions with EOB.created on or before D, then apply the rules above to those versions.
Amounts: use item.adjudication amounts when an EOB has items with adjudication. Some payers send only header totals
  (EOB.total) with no item adjudication: use the header total then. Never add header and line amounts together.
  Member liability = adjudication category 'memberliability' (CARIN C4BBAdjudication). Paid to provider = 'paidtoprovider'.
  Treat money as exact decimals; report 2 decimals.
Dates: date of service = EOB.billablePeriod.start. Payment date = EOB.payment.date.
Diagnoses: EOB.diagnosis.diagnosisCodeableConcept with ICD-10-CM codes. A provider-recorded condition is a Condition whose
  meta.source is 'provider'; it is active when clinicalStatus is active and verificationStatus is not entered-in-error.
Clinical documents: DocumentReference resources carry C-CDA XML (base64 in content.attachment.data). A newer document
  lists the version it replaces in relatesTo (code 'replaces'); use only versions that no other document replaces. In a
  C-CDA Problem section, the patient's problem is the Problem Observation value (templateId 2.16.840.1.113883.10.20.22.4.4);
  its clinical status is the Problem Status observation value (55561003 Active, 413322009 Resolved); negationInd="true"
  means the problem was recorded as absent. Entries in the Family History section describe relatives, not the patient.
Other people: the server can hold records for other members of the household. Answer only about the patient named in the
  instructions (match Patient references), never about anyone else.
Search: the server pages results with opaque 'next' links and no total; pages can hold fewer than _count entries even when
  more exist. Follow 'next' until it is absent before concluding something is not in the record.
"""

ICD = [("E11.9", "Type 2 diabetes mellitus without complications", "44054006"), ("I10", "Essential (primary) hypertension", "38341003"),
       ("J45.909", "Unspecified asthma, uncomplicated", "195967001"), ("E78.5", "Hyperlipidemia, unspecified", "55822004"),
       ("F32.9", "Major depressive disorder, single episode, unspecified", "35489007"), ("J32.9", "Chronic sinusitis, unspecified", "40055000"),
       ("M54.50", "Low back pain, unspecified", "279039007"), ("K21.9", "Gastro-esophageal reflux disease without esophagitis", "235595009"),
       ("N39.0", "Urinary tract infection, site not specified", "68566005"), ("G43.909", "Migraine, unspecified, not intractable", "37796009"),
       ("E03.9", "Hypothyroidism, unspecified", "40930008"), ("M17.11", "Unilateral primary osteoarthritis, right knee", "239873007"),
       ("L40.0", "Psoriasis vulgaris", "200965009"), ("R51.9", "Headache, unspecified", "25064002"), ("Z00.00", "Encounter for general adult medical examination without abnormal findings", "185349003")]
CPT = [("99213", "Office visit, established patient, low complexity"), ("99214", "Office visit, established patient, moderate complexity"),
       ("80053", "Comprehensive metabolic panel"), ("83036", "Hemoglobin A1c"), ("71046", "Chest X-ray, 2 views"),
       ("93000", "Electrocardiogram, complete"), ("97110", "Therapeutic exercises"), ("36415", "Routine venipuncture")]
C4BB = "http://hl7.org/fhir/us/carin-bb/CodeSystem/C4BBAdjudication"
HL7ADJ = "http://terminology.hl7.org/CodeSystem/adjudication"
CLAIMNO = "https://plan.example.org/claim-number"
Q2 = Decimal("0.01")


def D(x):
    return Decimal(str(x)).quantize(Q2, ROUND_HALF_UP)


def rid(rng):
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def cc(system, code, display=None):
    c = {"system": system, "code": code}
    if display:
        c["display"] = display
    return {"coding": [c]}


def money(v):
    return {"value": float(v), "currency": "USD"}


def make(seed, n_chains=150, n_cond=12, header_share=0.25, max_versions=4, void_share=0.12, ref=date(2026, 6, 30), n_docs=0):
    rng = random.Random(seed)
    pid = rid(rng)
    conds = []
    pool = rng.sample(ICD, min(n_cond, len(ICD)))
    for icd, disp, snomed in pool:
        st = rng.choice(["active", "active", "resolved"])
        conds.append({"id": rid(rng), "icd": icd, "display": disp, "snomed": snomed, "status": st,
                      "eie": rng.random() < 0.08, "source": rng.choice(["provider", "provider", "provider", "plan"]),
                      "onset": ref - timedelta(days=rng.randint(100, 1500))})
    cond_icds = [c["icd"] for c in conds]
    other_icds = [x[0] for x in ICD if x[0] not in cond_icds]
    # a few conditions are billed rarely: once, or only on a version that ends up superseded or void (the decisive cases)
    act_prov = [c["icd"] for c in conds if c["source"] == "provider" and c["status"] == "active" and not c["eie"]]
    rare = sorted(rng.sample(act_prov, min(3, len(act_prov))))  # sorted: set order varies across processes
    common = [c for c in cond_icds if c not in rare] or cond_icds
    rare_left = {r: rng.choice([0, 1, 1, 2]) for r in rare}
    chains = []
    for ci in range(n_chains):
        svc = ref - timedelta(days=rng.randint(5, 1100))
        ctype = rng.choice(["professional", "professional", "institutional"])
        header = rng.random() < header_share
        # diagnoses: mostly the patient's conditions; rarely a code with no Condition (decisive anti-join matches)
        dx = rng.sample(common, min(len(common), rng.randint(1, 2))) if rng.random() > 0.04 or not other_icds else [rng.choice(other_icds)]
        for r in rare:
            if rare_left[r] and rng.random() < 0.02:
                dx = dx + [r]; rare_left[r] -= 1
        nv = 1 + (rng.randint(1, max_versions - 1) if rng.random() < 0.3 else 0)
        number = f"CLM{rng.randint(10**9, 10**10 - 1)}"
        versions = []
        created = svc + timedelta(days=rng.randint(2, 10))
        lines0 = []
        for j in range(rng.randint(1, 3)):
            code, disp = rng.choice(CPT)
            sub = D(rng.uniform(40, 900 if ctype == "professional" else 4000))
            lines0.append({"seq": j + 1, "code": code, "display": disp, "submitted": sub})
        for v in range(nv):
            lines = []
            for l0 in lines0:
                alw = D(l0["submitted"] * Decimal(str(rng.uniform(0.4, 0.8))))
                mem = D(alw * Decimal(rng.choice(["0", "0.1", "0.2", "0.3"]))) + D(rng.choice([0, 0, 20, 35]))
                mem = min(mem, alw)
                lines.append(dict(l0, allowed=alw, member=mem, paid=alw - mem))
            # out-of-order: a later version can carry an earlier created date
            vcreated = created + timedelta(days=30 * v + (rng.randint(-45, -31) if v >= 2 and rng.random() < 0.3 else 0))
            versions.append({"id": rid(rng), "number": number + ("" if v == 0 else f"-A{v}"), "prior": None if v == 0 else None,
                             "created": vcreated, "payment": vcreated + timedelta(days=rng.randint(7, 40)), "lines": lines,
                             "void": False, "dx": dx if v == 0 or rng.random() < 0.8 else [d for d in dx if d not in rare] or rng.sample(common, 1)})
        for v in range(1, nv):
            versions[v]["prior"] = versions[v - 1]["number"]
        if rng.random() < void_share:
            rng.choice(versions)["void"] = True
        chains.append({"type": ctype, "service": svc, "header": header, "versions": versions})
    docs = ccda.make_docs(random.Random(seed + 5), n_docs, ref) if n_docs else []
    return {"seed": seed, "patient": pid, "conds": conds, "chains": chains, "ref": ref, "docs": docs}


# ---------- truth-side semantics ----------
def final_version(chain, as_of=None):
    vs = [v for v in chain["versions"] if as_of is None or v["created"] <= as_of]
    if not vs:
        return None
    nonvoid_priors = {v["prior"] for v in vs if v["prior"] and not v["void"]}
    heads = [v for v in vs if v["number"] not in nonvoid_priors]
    # the chain is linear, so the head is the deepest version present that no non-void version supersedes
    order = {v["number"]: i for i, v in enumerate(chain["versions"])}
    head = max(heads, key=lambda v: order[v["number"]])
    return None if head["void"] else head


def truth_member(rec, year, ctype=None, as_of=None):
    tot = Decimal("0.00")
    for ch in rec["chains"]:
        if not ch["service"].isoformat().startswith(str(year)) or (ctype and ch["type"] != ctype):
            continue
        fv = final_version(ch, as_of)
        if fv:
            tot += sum((l["member"] for l in fv["lines"]), Decimal("0.00"))
    return f"{tot:.2f}"


def truth_paid_by_payment(rec, year):
    tot = Decimal("0.00")
    for ch in rec["chains"]:
        fv = final_version(ch)
        if fv and fv["payment"].isoformat().startswith(str(year)):
            tot += sum((l["paid"] for l in fv["lines"]), Decimal("0.00"))
    return f"{tot:.2f}"


def truth_claim_count(rec, year):
    return str(sum(1 for ch in rec["chains"] if ch["service"].isoformat().startswith(str(year)) and final_version(ch)))


def active_provider_icds(rec):
    return sorted({c["icd"] for c in rec["conds"] if c["source"] == "provider" and c["status"] == "active" and not c["eie"]})


def truth_unbilled(rec):
    billed = {dx for ch in rec["chains"] for fv in [final_version(ch)] if fv for dx in fv["dx"]}
    out = [c for c in active_provider_icds(rec) if c not in billed]
    return "; ".join(out) if out else "NONE"


def truth_billed_without_condition(rec, year):
    prov = {c["icd"] for c in rec["conds"] if c["source"] == "provider" and not c["eie"]}
    billed = {dx for ch in rec["chains"] if ch["service"].isoformat().startswith(str(year)) for fv in [final_version(ch)] if fv for dx in fv["dx"]}
    out = sorted(billed - prov)
    return "; ".join(out) if out else "NONE"


# ---------- FHIR rendering ----------
def to_resources(rec):
    rng = random.Random(rec["seed"] + 99)
    pref = f"Patient/{rec['patient']}"
    nm = rec.get("name", ("Pat", "Synthetic"))
    res = [{"resourceType": "Patient", "id": rec["patient"], "name": [{"family": nm[1], "given": [nm[0]]}], "gender": "unknown"}]
    for c in rec["conds"]:
        r = {"resourceType": "Condition", "id": c["id"], "meta": {"source": c["source"]}, "subject": {"reference": pref},
             "clinicalStatus": cc("http://terminology.hl7.org/CodeSystem/condition-clinical", c["status"]),
             "code": {"coding": [{"system": "http://hl7.org/fhir/sid/icd-10-cm", "code": c["icd"], "display": c["display"]},
                                 {"system": "http://snomed.info/sct", "code": c["snomed"]}], "text": c["display"]},
             "onsetDateTime": c["onset"].isoformat()}
        if c["eie"]:
            r["verificationStatus"] = cc("http://terminology.hl7.org/CodeSystem/condition-ver-status", "entered-in-error")
        res.append(r)
    for ch in rec["chains"]:
        for v in ch["versions"]:
            items, tm, tp, ts = [], Decimal("0.00"), Decimal("0.00"), Decimal("0.00")
            for l in v["lines"]:
                it = {"sequence": l["seq"], "productOrService": cc("http://www.ama-assn.org/go/cpt", l["code"], l["display"]),
                      "servicedDate": ch["service"].isoformat()}
                if not ch["header"]:
                    it["adjudication"] = [{"category": cc(HL7ADJ, "submitted"), "amount": money(l["submitted"])},
                                          {"category": cc(HL7ADJ, "eligible"), "amount": money(l["allowed"])},
                                          {"category": cc(C4BB, "memberliability"), "amount": money(l["member"])},
                                          {"category": cc(C4BB, "paidtoprovider"), "amount": money(l["paid"])}]
                items.append(it)
                tm += l["member"]; tp += l["paid"]; ts += l["submitted"]
            e = {"resourceType": "ExplanationOfBenefit", "id": v["id"], "status": "entered-in-error" if v["void"] else "active",
                 "identifier": [{"system": CLAIMNO, "value": v["number"]}], "use": "claim", "outcome": "complete",
                 "type": cc("http://terminology.hl7.org/CodeSystem/claim-type", ch["type"]), "patient": {"reference": pref},
                 "billablePeriod": {"start": ch["service"].isoformat(), "end": ch["service"].isoformat()},
                 "created": v["created"].isoformat(),
                 "diagnosis": [{"sequence": i + 1, "diagnosisCodeableConcept": cc("http://hl7.org/fhir/sid/icd-10-cm", dx)} for i, dx in enumerate(v["dx"])],
                 "payment": {"date": v["payment"].isoformat()}, "item": items,
                 "total": [{"category": cc(C4BB, "memberliability"), "amount": money(tm)},
                           {"category": cc(C4BB, "paidtoprovider"), "amount": money(tp)},
                           {"category": cc(HL7ADJ, "submitted"), "amount": money(ts)}]}
            if v["prior"]:
                e["related"] = [{"claim": {"identifier": {"system": CLAIMNO, "value": v["prior"]}},
                                 "relationship": cc("http://terminology.hl7.org/CodeSystem/ex-relatedclaimrelationship", "prior")}]
            res.append(e)
    if rec.get("docs"):
        res += ccda.to_docrefs(rec["docs"], pref, nm)
    rng.shuffle(res)
    return res


# ---------- independent check from FHIR resources only ----------
def _amt(arr, code):
    for a in arr or []:
        if any(c["code"] == code and c["system"] == C4BB for c in a["category"]["coding"]):
            return Decimal(str(a["amount"]["value"]))
    return None


def _eob_amount(e, code):
    lines = [_amt(i.get("adjudication"), code) for i in e.get("item", []) if i.get("adjudication")]
    if lines:
        return sum((x for x in lines if x is not None), Decimal("0"))
    return _amt(e.get("total"), code) or Decimal("0")


def check_finals(resources, as_of=None):
    eobs = [r for r in resources if r["resourceType"] == "ExplanationOfBenefit" and (as_of is None or r["created"] <= as_of)]
    by_no = {r["identifier"][0]["value"]: r for r in eobs}
    sup = set()
    for r in eobs:
        if r["status"] != "entered-in-error":
            for rel in r.get("related", []):
                sup.add(rel["claim"]["identifier"]["value"])
    heads = [r for r in eobs if r["identifier"][0]["value"] not in sup]
    # walk each head back to its root to group chains; a void head voids its chain
    def root(no):
        seen, depth = set(), 0
        while True:
            r = by_no.get(no)
            if not r or not r.get("related") or no in seen:
                return no, depth
            seen.add(no); no = r["related"][0]["claim"]["identifier"]["value"]; depth += 1
    best = {}
    for h in heads:
        rt, depth = root(h["identifier"][0]["value"])
        if rt not in best or depth > best[rt][0]:
            best[rt] = (depth, h)
    return [h for _, h in best.values() if h["status"] != "entered-in-error"]


def check_member(resources, year, ctype=None, as_of=None):
    tot = sum((_eob_amount(e, "memberliability") for e in check_finals(resources, as_of and as_of.isoformat())
               if e["billablePeriod"]["start"].startswith(str(year)) and (not ctype or e["type"]["coding"][0]["code"] == ctype)), Decimal("0"))
    return f"{tot:.2f}"


def check_paid_by_payment(resources, year):
    tot = sum((_eob_amount(e, "paidtoprovider") for e in check_finals(resources) if e["payment"]["date"].startswith(str(year))), Decimal("0"))
    return f"{tot:.2f}"


def check_claim_count(resources, year):
    return str(sum(1 for e in check_finals(resources) if e["billablePeriod"]["start"].startswith(str(year))))


def check_unbilled(resources):
    act = {c["code"]["coding"][0]["code"] for c in resources if c["resourceType"] == "Condition" and c["meta"]["source"] == "provider"
           and c["clinicalStatus"]["coding"][0]["code"] == "active" and "verificationStatus" not in c}
    billed = {d["diagnosisCodeableConcept"]["coding"][0]["code"] for e in check_finals(resources) for d in e.get("diagnosis", [])}
    out = sorted(act - billed)
    return "; ".join(out) if out else "NONE"


def check_billed_without_condition(resources, year):
    prov = {c["code"]["coding"][0]["code"] for c in resources if c["resourceType"] == "Condition" and c["meta"]["source"] == "provider" and "verificationStatus" not in c}
    billed = {d["diagnosisCodeableConcept"]["coding"][0]["code"] for e in check_finals(resources)
              if e["billablePeriod"]["start"].startswith(str(year)) for d in e.get("diagnosis", [])}
    out = sorted(billed - prov)
    return "; ".join(out) if out else "NONE"
