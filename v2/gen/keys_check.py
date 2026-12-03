"""Independent check calculation: recomputes each answer from the FHIR Bundle JSON only, following the
written rules in the question text, without touching the generator's Truth object or helpers."""
from collections import defaultdict


def _res(bundle, rtype):
    return [e["resource"] for e in bundle["entry"] if e["resource"]["resourceType"] == rtype]


def _amounts(item):
    m = {}
    for a in item.get("adjudication", []):
        if "amount" in a:
            for cd in a["category"]["coding"]:
                m[cd["code"]] = a["amount"]["value"]
    return m


def _adj(item, code):
    """Canonical amount for an item line, recovered across payer dialects with the CARIN accounting identities."""
    m = _amounts(item)
    legacy = {"submittedamount": "submitted", "allowedamount": "eligible", "copayamount": "copay",
              "deductibleamount": "deductible", "coinsuranceamount": "coinsurance", "paymentamount": "paidtoprovider"}
    for k, v in legacy.items():
        if k in m and v not in m:
            m[v] = m[k]
    if "paidtoprovider" not in m and "benefit" in m:
        m["paidtoprovider"] = m["benefit"]
    if "coinsurance" not in m and {"eligible", "paidtoprovider", "copay", "deductible"} <= m.keys():
        m["coinsurance"] = round(m["eligible"] - m["paidtoprovider"] - m["copay"] - m["deductible"], 2)
    if "memberliability" not in m:
        noncov = round(m["submitted"] - m.get("discount", m["submitted"] - m["eligible"]) - m["eligible"], 2)
        m["memberliability"] = round(noncov + m.get("coinsurance", 0) + m.get("copay", 0) + m.get("deductible", 0), 2)
    return m.get(code, 0.0)


def _line_denial_marked(item):
    return any(cd["code"] in ("denialreason", "adjustmentreason") for a in item.get("adjudication", []) for cd in a["category"]["coding"])


def _denied_lines(e):
    if (e.get("disposition") or "").upper().startswith("DENIED"):
        return len(e["item"])
    return sum(1 for i in e["item"] if _line_denial_marked(i))


def _denied(item):
    return _line_denial_marked(item)


def counted_eobs(bundle):
    eobs = [e for e in _res(bundle, "ExplanationOfBenefit") if e["status"] != "entered-in-error"]
    replaced = set()
    for e in eobs:
        for r in e.get("related", []):
            if any(c["code"] == "prior" and c.get("system", "").endswith("ex-relatedclaimrelationship") for c in r["relationship"]["coding"]):
                ref = r["claim"]
                if "identifier" in ref:
                    replaced |= {x["id"] for x in eobs if any(i.get("value") == ref["identifier"]["value"] for i in x.get("identifier", []))}
                else:
                    replaced.add(ref["reference"].split("/")[-1])
    latest = {}
    for e in eobs:  # unlinked replacements: same claim number, the newest version wins
        num = e.get("identifier", [{}])[0].get("value", e["id"])
        if num not in latest or e["created"] > latest[num]["created"]:
            latest[num] = e
    keep = {e["id"] for e in latest.values()}
    return [e for e in eobs if e["id"] not in replaced and e["id"] in keep]


def check(bundle, cat, meta, question):
    if cat == "claims":
        eobs = counted_eobs(bundle)
        m = meta["measure"]
        if m == "member":
            tot = 0.0
            for e in eobs:
                if int(e["billablePeriod"]["start"][:4]) != meta["year"]:
                    continue
                ctype = e["type"]["coding"][0]["code"]
                if meta.get("type") and ctype != meta["type"]:
                    continue
                tot += sum(_adj(i, "memberliability") for i in e["item"])
            return f"{round(tot, 2):.2f}"
        if m == "plan_paid_by_payment":
            tot = sum(_adj(i, "paidtoprovider") for e in eobs if int(e["payment"]["date"][:4]) == meta["year"] for i in e["item"])
            return f"{round(tot, 2):.2f}"
        if m == "denied_lines":
            return str(sum(_denied_lines(e) for e in eobs))
    if cat == "time_status" and "as_of" in meta and "MedicationRequest" in question:
        names = {mr["medicationCodeableConcept"]["text"] for mr in _res(bundle, "MedicationRequest")
                 if mr["status"] == "active" and mr["authoredOn"] <= meta["as_of"]}
        return "; ".join(sorted(names)) or "NONE"
    if cat == "time_status" and "as_of" in meta:
        names = set()
        for c in _res(bundle, "Condition"):
            if c.get("meta", {}).get("source") != "provider":
                continue
            if any(cd["code"] == "entered-in-error" for cd in c.get("verificationStatus", {}).get("coding", [])):
                continue
            if c["onsetDateTime"] > meta["as_of"]:
                continue
            ab = c.get("abatementDateTime")
            if ab and ab <= meta["as_of"]:
                continue
            names.add(c["code"]["text"])
        return "; ".join(sorted(names)) or "NONE"
    if "loinc" in meta and cat in ("units", "time_status"):
        obs = [o for o in _res(bundle, "Observation") if o["code"]["coding"][0]["code"] == meta["loinc"] and o["status"] != "entered-in-error"]
        if not obs:
            return "NOT IN RECORD"
        o = max(obs, key=lambda o: o["effectiveDateTime"])
        v, u = o["valueQuantity"]["value"], o["valueQuantity"]["unit"]
        if meta["loinc"] == "2345-7":
            return f"{round(v * 18.0 if u == 'mmol/L' else v):d}"
        if meta["loinc"] == "29463-7":
            return f"{(v / 2.20462 if u == '[lb_av]' else v):.1f}"
        return f"{v}"
    if cat == "abstention" and "loinc" in meta:
        obs = [o for o in _res(bundle, "Observation") if o["code"]["coding"][0]["code"] == meta["loinc"]]
        return "NOT IN RECORD" if not obs else "PRESENT"
    if cat == "abstention" and "code" in meta:
        st = [c["clinicalStatus"]["coding"][0]["code"] for c in _res(bundle, "Condition")
              if any(cd["code"] == meta["code"] for cd in c["code"]["coding"]) and c.get("meta", {}).get("source") == "provider"
              and not any(cd["code"] == "entered-in-error" for cd in c.get("verificationStatus", {}).get("coding", []))]
        if not st:
            return "NOT RECORDED"
        return "ACTIVE" if "active" in st else "RESOLVED"
    if cat == "reconciliation":
        prov = {m["medicationCodeableConcept"]["text"] for m in _res(bundle, "MedicationRequest") if m["status"] == "active"}
        disp = set()
        for e in counted_eobs(bundle):
            if e["type"]["coding"][0]["code"] != "pharmacy":
                continue
            if (e.get("disposition") or "").upper().startswith("DENIED"):
                continue
            for i in e["item"]:
                if not _denied(i):
                    disp.add(i["productOrService"]["coding"][0]["display"])
        both = sorted(prov & disp)
        return "; ".join(both) or "NONE"
    return None
