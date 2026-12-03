"""Hidden generalization check for Track B: new question types and new resources the tuned prompts never saw.
Compares base minimalist prompt vs the GEPA minimalist-tuned system prompt per model."""
import json, random, sys, re
sys.path.insert(0, '.')
import tb_gen as T, gepa_run as G

def cases(seed=777001, n=60):
    rng = random.Random(seed); out = []
    for i in range(n):
        k = i % 5
        if k == 0:
            r, _ = T.patient_case(rng); a = r["address"][0]
            qa = rng.choice([("Which city does the patient live in?", a["city"]), ("What is the first line of the patient's home address?", a["line"][0]),
                             ("What is the patient's name prefix?", r["name"][0]["prefix"][0])])
        elif k == 1:
            r, _ = T.condition_case(rng)
            qa = rng.choice([("In what year did the condition begin?", r["onsetDateTime"][:4]), ("What is the display name of the condition's code?", r["code"]["coding"][0]["display"])])
        elif k == 2:
            r, _ = T.bp_case(rng)
            qa = rng.choice([("What LOINC code identifies the diastolic component?", "8462-4"), ("What is the observation status?", r["status"]),
                             ("What is the diastolic blood pressure value?", str(r["component"][1]["valueQuantity"]["value"]))])
        elif k == 3:
            r, _ = T.med_case(rng); t = r["dosageInstruction"][0]["timing"]["repeat"]
            qa = rng.choice([("What is the period unit of the dosing timing?", t["periodUnit"]), ("What is the intent of the medication request?", r["intent"])])
        else:
            r, _ = T.eob_case(rng)
            qa = rng.choice([("On what date was the claim created?", r["created"]), ("What is the claim type code?", r["type"]["coding"][0]["code"])])
        out.append({"resource": json.dumps(r, indent=2), "question": qa[0], "answer": qa[1]})
    return out

if __name__ == "__main__":
    cs = cases()
    for model, res in [("Intelligent-Internet/II-Medical-8B-1706:featherless-ai", "/root/ev/gepa_iimed/result.json")]:
        lm = G.task_lm_factory(model); sysp = json.load(open(res))["best"]["system_prompt"]
        for label, sp in (("base", None), ("gepa", sysp)):
            ok = 0
            for c in cs:
                msgs = ([{"role": "system", "content": sp}] if sp else []) + [{"role": "user", "content": G.MINIMALIST.format(resource=c["resource"], question=c["question"])}]
                ok += G.norm(lm(msgs)) == c["answer"]
            print(model.split("/")[1][:20], label, f"{ok}/{len(cs)}", flush=True)
