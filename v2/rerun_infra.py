"""Re-run rows that failed for infrastructure reasons (provider timeouts, 5xx, 429). Same store seeds, so the
cache replays every completed turn and only the failed call is retried. python3 rerun_infra.py public|hidden|variance"""
import json, os, re, subprocess, sys
V, d = os.path.join(os.environ.get("EV_ROOT", os.path.dirname(os.path.abspath(__file__))), "v2"), sys.argv[1]
INFRA = re.compile(r"504|502|503|429|Timeout|timed out|HTTP 5", re.I)
cases = {json.loads(l)["id"]: l for l in open(f"{V}/{d}/cases.jsonl")}
env = dict(os.environ, J="4", LENGTH_RETRY="1")
if d == "variance":
    env["RUN_SALT"] = "run2"
for f in sorted(os.listdir(f"{V}/{d}")):
    if not f.startswith("res-"):
        continue
    rows = [json.loads(l) for l in open(f"{V}/{d}/{f}")]
    bad = [r for r in rows if (r.get("error") and INFRA.search(r["error"])) or (r.get("finish") == "length" and not (r.get("output") or "").strip())]
    if not bad:
        continue
    tmp = f"{V}/{d}_retry"
    os.makedirs(tmp, exist_ok=True)
    open(f"{tmp}/cases.jsonl", "w").write("".join(cases[r["id"]] for r in bad))
    subprocess.run(["python3", os.path.join(os.environ.get("EV_ROOT", os.path.dirname(os.path.abspath(__file__))), "gen", "retrieval.py"), tmp, f"{tmp}/{f}", bad[0]["model"]], env=env, cwd=os.path.join(os.environ.get("EV_ROOT", os.path.dirname(os.path.abspath(__file__))), "gen"))
    new = {json.loads(l)["id"]: json.loads(l) for l in open(f"{tmp}/{f}")}
    rows = [new.get(r["id"], r) for r in rows]
    with open(f"{V}/{d}/{f}", "w") as o:
        for r in rows:
            o.write(json.dumps(r) + "\n")
    print(d, f, "retried", len(bad), "still failing", sum(1 for r in new.values() if (r.get("error") and INFRA.search(r["error"])) or (r.get("finish") == "length" and not (r.get("output") or "").strip())))
