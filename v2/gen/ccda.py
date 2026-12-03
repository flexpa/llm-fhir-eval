"""Family 4: C-CDA documents (TEFCA-style) behind DocumentReference, with versions, negation and family history.

Each document is a minimal C-CDA CCD with a Problem section (Problem Concern Act -> Problem Observation with a
Problem Status observation) and a Family History section. Versions: a newer DocumentReference lists the older one in
relatesTo with code 'replaces'. Keys come from the Truth lists and, independently, from parsing the XML.
"""
import base64, random, uuid
import xml.etree.ElementTree as ET
from datetime import date, timedelta

NS = {"h": "urn:hl7-org:v3"}
SNOMED = "2.16.840.1.113883.6.96"
ACTIVE, RESOLVED = ("55561003", "Active"), ("413322009", "Resolved")
PROBLEMS = [("44054006", "Diabetes mellitus type 2"), ("38341003", "Hypertensive disorder"), ("195967001", "Asthma"),
            ("55822004", "Hyperlipidemia"), ("35489007", "Depressive disorder"), ("49436004", "Atrial fibrillation"),
            ("13645005", "Chronic obstructive lung disease"), ("69896004", "Rheumatoid arthritis"), ("40930008", "Hypothyroidism"),
            ("90560007", "Gout"), ("230690007", "Cerebrovascular accident"), ("399211009", "History of myocardial infarction"),
            ("84114007", "Heart failure"), ("15777000", "Prediabetes"), ("271737000", "Anemia"), ("64859006", "Osteoporosis"),
            ("396275006", "Osteoarthritis"), ("26929004", "Alzheimer's disease"), ("73430006", "Sleep apnea"),
            ("235595009", "Gastroesophageal reflux disease"), ("37796009", "Migraine"), ("197480006", "Anxiety disorder"),
            ("709044004", "Chronic kidney disease"), ("414545008", "Ischemic heart disease"), ("162864005", "Body mass index 30+ - obesity"),
            ("68566005", "Urinary tract infectious disease"), ("233604007", "Pneumonia"), ("24700007", "Multiple sclerosis"),
            ("36971009", "Sinusitis"), ("239873007", "Osteoarthritis of knee"), ("200965009", "Psoriasis vulgaris"), ("427089005", "Diabetes mellitus due to cystic fibrosis")]
RELATIVES = [("MTH", "mother"), ("FTH", "father"), ("SIS", "sister"), ("BRO", "brother")]


def rid(rng):
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def make_docs(rng, n_docs, ref):
    """Truth: list of chains; each version holds entries [(code, display, status, negated)] and family [(code, display, rel)]."""
    chains = []
    pool = PROBLEMS[:]
    for i in range(n_docs):
        created = ref - timedelta(days=rng.randint(30, 1400))
        nv = 1 + (rng.randint(1, 2) if rng.random() < 0.35 else 0)
        base = rng.sample(pool, rng.randint(2, 5))
        versions = []
        for v in range(nv):
            entries = []
            for code, disp in base:
                st = rng.choice([ACTIVE, ACTIVE, RESOLVED])
                entries.append((code, disp, st[0], False))
            if rng.random() < 0.4:  # explicit absence, e.g. 'no known asthma'
                code, disp = rng.choice([p for p in pool if p not in base])
                entries.append((code, disp, ACTIVE[0], True))
            fam = [(c, d, rng.choice(RELATIVES)[1]) for c, d in rng.sample(pool, rng.randint(0, 2))]
            versions.append({"id": rid(rng), "doc_id": rid(rng), "created": created + timedelta(days=45 * v), "entries": entries, "family": fam})
            # a later version can change statuses and drop or add problems
            if rng.random() < 0.5 and len(base) > 1:
                base = base[:-1] + [rng.choice(pool)]
        chains.append({"versions": versions, "author": rng.choice(["Lakeside Clinic", "Northgate Hospital", "Riverbend Health"])})
    return chains


def latest_versions(chains, author=None):
    return [ch["versions"][-1] for ch in chains if author is None or ch["author"] == author]


def truth_active(chains, author=None):
    s = {code for v in latest_versions(chains, author) for code, _, st, neg in v["entries"] if st == ACTIVE[0] and not neg}
    return "; ".join(sorted(s)) if s else "NONE"


def truth_negated(chains, author=None):
    s = {code for v in latest_versions(chains, author) for code, _, _, neg in v["entries"] if neg}
    return "; ".join(sorted(s)) if s else "NONE"


def truth_family_only(chains, author=None):
    pat = {code for v in latest_versions(chains, author) for code, _, _, neg in v["entries"] if not neg}
    fam = {code for v in latest_versions(chains, author) for code, _, _ in v["family"]}
    s = fam - pat
    return "; ".join(sorted(s)) if s else "NONE"


def _ccd(v, patient_name, author):
    def problem(code, disp, st, neg):
        neg_attr = ' negationInd="true"' if neg else ""
        stc, std = (ACTIVE if st == ACTIVE[0] else RESOLVED)
        return f"""<entry><act classCode="ACT" moodCode="EVN"><templateId root="2.16.840.1.113883.10.20.22.4.3"/>
<code code="CONC" codeSystem="2.16.840.1.113883.5.6"/><statusCode code="{'active' if st == ACTIVE[0] else 'completed'}"/>
<entryRelationship typeCode="SUBJ"><observation classCode="OBS" moodCode="EVN"{neg_attr}><templateId root="2.16.840.1.113883.10.20.22.4.4"/>
<code code="55607006" codeSystem="{SNOMED}" displayName="Problem"/><statusCode code="completed"/>
<value xsi:type="CD" code="{code}" codeSystem="{SNOMED}" displayName="{disp}"/>
<entryRelationship typeCode="REFR"><observation classCode="OBS" moodCode="EVN"><templateId root="2.16.840.1.113883.10.20.22.4.6"/>
<code code="33999-4" codeSystem="2.16.840.1.113883.6.1" displayName="Status"/><statusCode code="completed"/>
<value xsi:type="CD" code="{stc}" codeSystem="{SNOMED}" displayName="{std}"/></observation></entryRelationship>
</observation></entryRelationship></act></entry>"""

    def famrow(code, disp, rel):
        return f"""<entry><organizer classCode="CLUSTER" moodCode="EVN"><templateId root="2.16.840.1.113883.10.20.22.4.45"/>
<subject><relatedSubject classCode="PRS"><code code="{rel.upper()[:3]}" codeSystem="2.16.840.1.113883.5.111" displayName="{rel}"/></relatedSubject></subject>
<component><observation classCode="OBS" moodCode="EVN"><templateId root="2.16.840.1.113883.10.20.22.4.46"/>
<code code="64572001" codeSystem="{SNOMED}" displayName="Disease"/>
<value xsi:type="CD" code="{code}" codeSystem="{SNOMED}" displayName="{disp}"/></observation></component></organizer></entry>"""

    narrative = "; ".join(f"{'No ' if n else ''}{d} ({'active' if s == ACTIVE[0] else 'resolved'})" for _, d, s, n in v["entries"])
    fam_narr = "; ".join(f"{rel}: {d}" for _, d, rel in v["family"]) or "No family history recorded"
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<ClinicalDocument xmlns="urn:hl7-org:v3" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
<templateId root="2.16.840.1.113883.10.20.22.1.2"/><id root="{v['doc_id']}"/>
<code code="34133-9" codeSystem="2.16.840.1.113883.6.1" displayName="Summary of episode note"/>
<effectiveTime value="{v['created'].strftime('%Y%m%d')}"/>
<recordTarget><patientRole><patient><name><given>{patient_name[0]}</given><family>{patient_name[1]}</family></name></patient></patientRole></recordTarget>
<author><assignedAuthor><representedOrganization><name>{author}</name></representedOrganization></assignedAuthor></author>
<component><structuredBody>
<component><section><templateId root="2.16.840.1.113883.10.20.22.2.5.1"/><code code="11450-4" codeSystem="2.16.840.1.113883.6.1" displayName="Problem list"/>
<text>{narrative}</text>{''.join(problem(*e) for e in v['entries'])}</section></component>
<component><section><templateId root="2.16.840.1.113883.10.20.22.2.15"/><code code="10157-6" codeSystem="2.16.840.1.113883.6.1" displayName="Family history"/>
<text>{fam_narr}</text>{''.join(famrow(*f) for f in v['family'])}</section></component>
</structuredBody></component></ClinicalDocument>"""
    return xml


def to_docrefs(chains, patient_ref, patient_name):
    out = []
    for ch in chains:
        prev = None
        for v in ch["versions"]:
            xml = _ccd(v, patient_name, ch["author"])
            dr = {"resourceType": "DocumentReference", "id": v["id"], "status": "current",
                  "type": {"coding": [{"system": "http://loinc.org", "code": "34133-9", "display": "Summary of episode note"}]},
                  "subject": {"reference": patient_ref}, "date": v["created"].isoformat() + "T00:00:00Z",
                  "author": [{"display": ch["author"]}],
                  "content": [{"attachment": {"contentType": "application/xml", "data": base64.b64encode(xml.encode()).decode()},
                               "format": {"system": "http://ihe.net/fhir/ihe.formatcode.fhir/CodeSystem/formatcode", "code": "urn:hl7-org:sdwg:ccda-structuredBody:2.1"}}]}
            if prev:
                dr["relatesTo"] = [{"code": "replaces", "target": {"reference": f"DocumentReference/{prev}"}}]
            out.append(dr)
            prev = v["id"]
    return out


# ---------- independent check from the FHIR + XML ----------
def _latest(resources, author=None):
    drs = [r for r in resources if r["resourceType"] == "DocumentReference"]
    replaced = {rt["target"]["reference"].split("/")[-1] for r in drs for rt in r.get("relatesTo", []) if rt["code"] == "replaces"}
    return [r for r in drs if r["id"] not in replaced and (author is None or r["author"][0]["display"] == author)]


def _parse(dr):
    root = ET.fromstring(base64.b64decode(dr["content"][0]["attachment"]["data"]))
    probs, fam = [], []
    for obs in root.iter("{urn:hl7-org:v3}observation"):
        tid = obs.find("h:templateId", NS)
        if tid is None:
            continue
        if tid.get("root") == "2.16.840.1.113883.10.20.22.4.4":
            val = obs.find("h:value", NS).get("code")
            st = None
            for er in obs.findall("h:entryRelationship/h:observation", NS):
                t = er.find("h:templateId", NS)
                if t is not None and t.get("root") == "2.16.840.1.113883.10.20.22.4.6":
                    st = er.find("h:value", NS).get("code")
            probs.append((val, st, obs.get("negationInd") == "true"))
        elif tid.get("root") == "2.16.840.1.113883.10.20.22.4.46":
            fam.append(obs.find("h:value", NS).get("code"))
    return probs, fam


def check_active(resources, author=None):
    s = {c for dr in _latest(resources, author) for c, st, neg in _parse(dr)[0] if st == ACTIVE[0] and not neg}
    return "; ".join(sorted(s)) if s else "NONE"


def check_negated(resources, author=None):
    s = {c for dr in _latest(resources, author) for c, st, neg in _parse(dr)[0] if neg}
    return "; ".join(sorted(s)) if s else "NONE"


def check_family_only(resources, author=None):
    pat, fam = set(), set()
    for dr in _latest(resources, author):
        p, f = _parse(dr)
        pat |= {c for c, _, neg in p if not neg}
        fam |= set(f)
    s = fam - pat
    return "; ".join(sorted(s)) if s else "NONE"
