"""Retrieval mode: the record is too large to read whole, so the model answers through FHIR search tools.

An in-process FHIR search server over one Bundle, with the paging and parameter behavior of a typical
Patient Access API: searchset Bundles, a 'next' link and no total. Search parameters follow CARIN BB / US Core
where they exist (ExplanationOfBenefit: type, service-date, identifier; Observation: code, date, category;
Condition: code, clinical-status; MedicationRequest: status).
"""
import json, os, sys, time, hashlib, urllib.request, random, base64
sys.path.insert(0, os.path.dirname(__file__))
import score as S

PAGE = 10
TOKEN_BUDGET = int(os.environ.get("TOKEN_BUDGET", "20000000"))  # cumulative prompt tokens per question, same for every model


class Store:
    def __init__(self, bundle, seed=0):
        self.rng = random.Random(seed)
        self.salt = seed
        self.by_type = {}
        for e in bundle["entry"]:
            r = e["resource"]
            self.by_type.setdefault(r["resourceType"], []).append(r)
        for v in self.by_type.values():
            v.sort(key=lambda r: r["id"])

    @staticmethod
    def _date_ok(val, spec):
        for part in spec.split(","):
            op, d = (part[:2], part[2:]) if part[:2] in ("ge", "le", "gt", "lt", "eq") else ("eq", part)
            v = val[:len(d)]
            if (op == "ge" and v < d) or (op == "le" and v > d) or (op == "gt" and v <= d) or (op == "lt" and v >= d) or (op == "eq" and v != d):
                return False
        return True

    def search(self, rtype, params):
        rs = list(self.by_type.get(rtype, []))
        cur = params.pop("_cursor", None) or params.pop("_page", None)
        page = 0
        if cur:  # the cursor carries the original query (as a real server's next link does), so following it continues the same search
            try:
                tok = json.loads(base64.urlsafe_b64decode(str(cur) + "=" * (-len(str(cur)) % 4)))
                page = tok[1]
                if len(tok) > 3:
                    params = dict(tok[3])
            except Exception:
                return {"resourceType": "OperationOutcome", "issue": [{"severity": "error", "code": "invalid", "diagnostics": "Invalid _cursor"}]}
        query = dict(params)
        count = min(int(params.pop("_count", PAGE) or PAGE), 50)
        els = params.pop("_elements", None)  # base FHIR: return only these top-level elements (plus id, resourceType)
        keep = None
        if els:
            keep = {"id", "resourceType"} | {e.strip() for e in (els if isinstance(els, list) else str(els).split(",")) if e.strip()}
        for k, v in params.items():
            if k == "type":
                rs = [r for r in rs if any(c["code"] == v for c in r.get("type", {}).get("coding", []))]
            elif k == "created":  # base FHIR R4 ExplanationOfBenefit search parameter
                rs = [r for r in rs if self._date_ok(r.get("created", ""), v)]
            elif k == "service-date":
                rs = [r for r in rs if self._date_ok(r.get("billablePeriod", {}).get("start", ""), v)]
            elif k == "identifier":
                rs = [r for r in rs if any(i.get("value") == v.split("|")[-1] for i in r.get("identifier", []))]
            elif k == "code":
                rs = [r for r in rs if any(c["code"] == v.split("|")[-1] for c in r.get("code", {}).get("coding", []))]
            elif k == "date":
                rs = [r for r in rs if self._date_ok(r.get("effectiveDateTime") or r.get("date", ""), v)]
            elif k == "category":
                rs = [r for r in rs if any(c["code"] == v for cat in r.get("category", []) for c in cat.get("coding", []))]
            elif k == "clinical-status":
                rs = [r for r in rs if any(c["code"] == v for c in r.get("clinicalStatus", {}).get("coding", []))]
            elif k == "status":
                rs = [r for r in rs if r.get("status") == v]
            elif k in ("patient", "subject"):
                pid = str(v).split("/")[-1]
                rs = [r for r in rs if (r.get("patient") or r.get("subject") or {}).get("reference", "").split("/")[-1] == pid]
            elif k == "_sort":
                continue
            else:
                return {"resourceType": "OperationOutcome", "issue": [{"severity": "error", "code": "not-supported", "diagnostics": f"Unsupported search parameter: {k}"}]}
        # opaque cursors; pages may hold fewer than _count entries even when more exist (as real servers do)
        start = page
        n = count if self.rng.random() < 0.7 else max(1, count - self.rng.randint(1, 4))
        chunk = rs[start:start + n]
        if keep:
            chunk = [{k: v for k, v in r.items() if k in keep} | {"meta": {"tag": [{"code": "SUBSETTED"}]}} for r in chunk]
        b = {"resourceType": "Bundle", "type": "searchset", "entry": [{"resource": r} for r in chunk],
             "link": [{"relation": "self", "url": f"{rtype}"}]}
        if start + n < len(rs):
            tok = base64.urlsafe_b64encode(json.dumps([rtype, start + n, self.salt, query]).encode()).decode().rstrip("=")
            b["link"].append({"relation": "next", "url": f"{rtype}?_cursor={tok}"})
        return b

    def read(self, rtype, rid):
        for r in self.by_type.get(rtype, []):
            if r["id"] == rid:
                return r
        return {"resourceType": "OperationOutcome", "issue": [{"severity": "error", "code": "not-found"}]}


TOOLS = [
    {"type": "function", "function": {"name": "fhir_search", "description": "Search the patient's FHIR server. Returns a searchset Bundle of up to _count resources (default 10, max 50) and a 'next' link when more pages exist; pass the _cursor value from that link to continue. Pages can hold fewer than _count entries even when more exist. There is no total. Resources are large: narrow with search parameters and _elements, because a large record's full history will not fit in your context.",
      "parameters": {"type": "object", "properties": {"resourceType": {"type": "string"},
                     "params": {"type": "object", "description": "Search parameters, e.g. {\"patient\": \"Patient/123\", \"type\": \"professional\", \"service-date\": \"ge2025-01-01,le2025-12-31\", \"_count\": 50}. To continue, pass the _cursor value from the 'next' link. Supported on all types: patient (or subject). ExplanationOfBenefit type, service-date, created, status, identifier; Observation code, date, category; Condition code, clinical-status; MedicationRequest status; DocumentReference type, date, status. Also _elements (comma-separated top-level element names, e.g. \"id,status,related,billablePeriod,total\") to return a subset of each resource.",
                                "additionalProperties": True}}, "required": ["resourceType"]}}},
    {"type": "function", "function": {"name": "sum_decimal", "description": "Exact decimal sum of a list of numbers given as strings. Use it for money totals.",
      "parameters": {"type": "object", "properties": {"numbers": {"type": "array", "items": {"type": "string"}}}, "required": ["numbers"]}}},
    {"type": "function", "function": {"name": "fhir_read", "description": "Read one resource by type and id.",
      "parameters": {"type": "object", "properties": {"resourceType": {"type": "string"}, "id": {"type": "string"}}, "required": ["resourceType", "id"]}}},
]

SYSTEM = ("You answer questions about one patient's health record by querying their FHIR R4 server with the tools. The record is "
          "large, so search deliberately and follow 'next' links to read every page you need. When done, reply with the answer only, "
          "on one line. Conventions: money as a number with 2 decimals and no currency sign; lists as items separated by '; '; "
          "if the record cannot answer, follow the question's instruction for that case.")


def run_case(model, case, store, cache_dir, max_calls=80, contract=None):
    who = f"\n\nThe patient is {case['patient_ref']}." if case.get("patient_ref") else ""
    msgs = [{"role": "system", "content": SYSTEM + ("\n\n" + contract if contract else "") + who}, {"role": "user", "content": case["question"]}]
    if case.get("prefill"):  # oracle-evidence control: the exact searches a correct client needs, already run and returned
        msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": f"pre{i}", "type": "function", "function": {"name": "fhir_search", "arguments": json.dumps(a)}} for i, (a, _) in enumerate(case["prefill"])]})
        msgs += [{"role": "tool", "tool_call_id": f"pre{i}", "content": json.dumps(o, separators=(",", ":"))} for i, (_, o) in enumerate(case["prefill"])]
    cost, calls, t0, nbytes, ptok = 0.0, 0, time.time(), 0, 0
    fetched, other = set(), 0
    length_retry = False
    target = (case.get("patient_ref") or "").split("/")[-1]
    def track(out):
        nonlocal other
        rs = [e["resource"] for e in out.get("entry", [])] if out.get("resourceType") == "Bundle" else ([out] if out.get("id") else [])
        for r in rs:
            fetched.add(r["id"])
            ref = (r.get("patient") or r.get("subject") or {}).get("reference", "")
            if target and ref and not ref.endswith(target):
                other += 1
    def extra():
        ev = set(case.get("evidence") or [])
        return {"fetched": len(fetched), "other_patient_resources": other,
                "evidence_coverage": (len(ev & fetched) / len(ev)) if ev else None, "length_retry": length_retry}
    for turn in range(max_calls + 1):
        send = msgs
        if model.startswith("anthropic/"):  # explicit prompt-cache breakpoints (system + newest message); other providers cache automatically
            send = [dict(m) for m in msgs]
            for idx in {0, len(send) - 1}:
                c = send[idx].get("content")
                if isinstance(c, str) and c:
                    send[idx]["content"] = [{"type": "text", "text": c, "cache_control": {"type": "ephemeral"}}]
        body = {"model": model, "messages": send, "tools": TOOLS, "max_tokens": int(os.environ.get("MAX_TOKENS", "32000")), "usage": {"include": True}, "reasoning": {"exclude": True}}
        if os.environ.get("EVAL_EXTRA_BODY"):  # extra request fields, e.g. {"chat_template_kwargs": {"enable_thinking": true}} for the MedGemma 2 thinking run
            body.update(json.loads(os.environ["EVAL_EXTRA_BODY"]))
        key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
        f = os.path.join(cache_dir, key + ".json")
        if os.path.exists(f):
            d = json.load(open(f))
        else:
            d = None
            for i in range(30):
                try:
                    req = urllib.request.Request(os.environ.get("EVAL_BASE_URL", "https://openrouter.ai/api/v1") + "/chat/completions", data=json.dumps(body).encode(),
                                                 headers={"Authorization": "Bearer " + (os.environ.get("EVAL_API_KEY") or os.environ["OPENROUTER_API_KEY"]), "Content-Type": "application/json"})
                    d = json.load(urllib.request.urlopen(req, timeout=600))
                    if d.get("choices"):
                        json.dump(d, open(f, "w")); break
                except urllib.error.HTTPError as e:
                    d = {"error": f"HTTP {e.code}"}
                    if e.code == 402:  # balance below this request's worst-case cost; auto top-up refills it, so wait
                        time.sleep(90); continue
                except Exception as e:
                    d = {"error": str(e)[:200]}
                if i >= 5:
                    break
                time.sleep(5 * (i + 1))
        if not d or not d.get("choices"):
            return {"error": str(d)[:300], "cost": cost, "calls": calls}
        cost += (d.get("usage") or {}).get("cost", 0) or 0
        ptok = ptok + ((d.get("usage") or {}).get("prompt_tokens", 0) or 0)
        if ptok > TOKEN_BUDGET:  # same budget for every model: a runaway search ends as a wrong answer
            return {"output": "", "error": "token_budget", "cost": cost, "calls": calls, "bytes": nbytes, **extra()}
        m = d["choices"][0]["message"]
        tcs = m.get("tool_calls") or []
        if os.environ.get("LENGTH_RETRY") and not tcs and d["choices"][0].get("finish_reason") == "length" and not body.get("_retried"):
            # uniform rule for every model: a turn cut off at the 32k output cap is retried once at 64k
            body2 = dict(body, max_tokens=64000)
            f2 = os.path.join(cache_dir, hashlib.sha256(json.dumps(body2, sort_keys=True).encode()).hexdigest() + ".json")
            d2 = json.load(open(f2)) if os.path.exists(f2) else None
            for i in range(6):
                if d2 and d2.get("choices"):
                    break
                try:
                    req = urllib.request.Request(os.environ.get("EVAL_BASE_URL", "https://openrouter.ai/api/v1") + "/chat/completions", data=json.dumps(body2).encode(),
                                                 headers={"Authorization": "Bearer " + (os.environ.get("EVAL_API_KEY") or os.environ["OPENROUTER_API_KEY"]), "Content-Type": "application/json"})
                    d2 = json.load(urllib.request.urlopen(req, timeout=900))
                    if d2.get("choices"):
                        json.dump(d2, open(f2, "w"))
                except Exception as e:
                    d2 = {"error": str(e)[:200]}; time.sleep(10 * (i + 1))
            if d2 and d2.get("choices"):
                d = d2; length_retry = True
                cost += (d.get("usage") or {}).get("cost", 0) or 0
                ptok += (d.get("usage") or {}).get("prompt_tokens", 0) or 0
                m = d["choices"][0]["message"]; tcs = m.get("tool_calls") or []
        if not tcs or calls >= max_calls:
            return {"output": m.get("content") or "", "finish": d["choices"][0].get("finish_reason"), "cost": cost, "calls": calls, "bytes": nbytes, "latency_ms": int((time.time() - t0) * 1000), **extra()}
        a = {"role": "assistant", "content": m.get("content") or "", "tool_calls": tcs}
        if m.get("reasoning_details"):
            a["reasoning_details"] = m["reasoning_details"]
        msgs.append(a)
        for tc in tcs:
            calls += 1
            try:
                args = json.loads(tc["function"].get("arguments") or "{}")
                if tc["function"]["name"] == "sum_decimal":
                    from decimal import Decimal
                    out = {"sum": str(sum((Decimal(str(x)) for x in args.get("numbers", [])), Decimal("0")))}
                elif tc["function"]["name"] == "fhir_search":
                    out = store.search(args.get("resourceType", ""), dict(args.get("params") or {}))
                else:
                    out = store.read(args.get("resourceType", ""), args.get("id", ""))
            except Exception as e:
                out = {"resourceType": "OperationOutcome", "issue": [{"severity": "error", "diagnostics": str(e)[:200]}]}
            track(out)
            txt = json.dumps(out, separators=(",", ":")); nbytes += len(txt)
            msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": txt})
    return {"error": "max_turns", "cost": cost, "calls": calls}


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor
    cdir, outp, models = sys.argv[1], sys.argv[2], sys.argv[3:]
    cases = [json.loads(l) for l in open(f"{cdir}/cases.jsonl")]
    cache = os.environ.get("EVAL_CACHE", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "retrieval_cache")); os.makedirs(cache, exist_ok=True)
    stores = {}

    def job(mc):
        m, c = mc
        if c["record"] not in stores:
            stores[c["record"]] = json.load(open(f"{cdir}/{c['record']}"))
        salt = os.environ.get("RUN_SALT", "")  # a second run uses a new salt: different page splits, so fresh calls
        st = Store(stores[c["record"]], seed=int(hashlib.sha256((m + c["id"] + salt).encode()).hexdigest()[:8], 16))
        import gen2
        r = run_case(m, c, st, cache, contract=gen2.CONTRACT)
        ok = S.score(c["answer_type"], c["answer"], r.get("output", "")) if "output" in r else None
        return {"model": m, "id": c["id"], "category": c["category"], "tier": c.get("tier"), "pair": c.get("pair"), "size": c["knobs"]["size"], "correct": ok,
                "answer": c["answer"], "output": (r.get("output") or "")[:300], "error": r.get("error"),
                "finish": r.get("finish"), "cost": r.get("cost"), "calls": r.get("calls"), "bytes": r.get("bytes"), "latency_ms": r.get("latency_ms"),
                "fetched": r.get("fetched"), "other_patient_resources": r.get("other_patient_resources"), "evidence_coverage": r.get("evidence_coverage"), "length_retry": r.get("length_retry")}

    with ThreadPoolExecutor(int(os.environ.get("J", "6"))) as ex, open(outp, "w") as f:
        for res in ex.map(job, [(m, c) for m in models for c in cases]):
            f.write(json.dumps(res) + "\n"); f.flush()
