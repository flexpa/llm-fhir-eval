"""Memory-safe scheduler: at most MAXP retrieval processes (the 8 GB box OOM-killed 14), each job rerun until its
results file is complete. Cache makes reruns replay finished turns for free."""
import json, os, subprocess, time
V = os.path.join(os.environ.get("EV_ROOT", os.path.dirname(os.path.abspath(__file__))), "v2"); MAXP = int(os.environ.get("MAXP", "5"))
MODELS = os.environ["EVAL_MODELS"].split(",") if os.environ.get("EVAL_MODELS") else ["anthropic/claude-fable-5.2", "anthropic/claude-opus-5.5", "google/gemini-4-neon", "google/gemini-4-argon", "openai/gpt-6.2-astra",
          "anthropic/claude-sonnet-5.5", "google/gemini-3.8-flash", "anthropic/claude-haiku-5.5", "openai/gpt-6.2-sol", "openai/gpt-6-luna"]
ORACLE = ["openai/gpt-6.2-sol", "anthropic/claude-sonnet-5.5", "anthropic/claude-haiku-5.5", "openai/gpt-6-luna"]
jobs = [(s, m) for m in MODELS for s in ("public", "hidden", "variance")] + [("oracle", m) for m in ORACLE]
need = {s: sum(1 for _ in open(f"{V}/{s}/cases.jsonl")) for s in ("public", "hidden", "variance", "oracle")}
res = lambda s, m: f"{V}/{s}/res-{m.replace('/', '_').replace('.', '_')}.jsonl"
done = lambda s, m: os.path.exists(res(s, m)) and sum(1 for _ in open(res(s, m))) >= need[s]
env = dict(os.environ, J=open(f"{V}/J").read().strip() if os.path.exists(f"{V}/J") else "3", LENGTH_RETRY="1")
running, tries = {}, {}
while True:
    MAXP = int(open(f"{V}/MAXP").read()) if os.path.exists(f"{V}/MAXP") else MAXP
    for k, p in list(running.items()):
        if p.poll() is not None:
            del running[k]
    pending = [j for j in jobs if not done(*j) and j not in running and tries.get(j, 0) < 6]
    # a model's sets run in order; never two sets of one model at once
    busy = {m for _, m in running}
    for j in pending:
        if len(running) >= MAXP:
            break
        s, m = j
        if m in busy or (s == "hidden" and not done("public", m)) or (s == "variance" and not done("hidden", m)):
            continue
        e = dict(env, RUN_SALT="run2") if s == "variance" else env
        tries[j] = tries.get(j, 0) + 1
        running[j] = subprocess.Popen(["python3", os.path.join(os.environ.get("EV_ROOT", os.path.dirname(os.path.abspath(__file__))), "gen", "retrieval.py"), f"{V}/{s}", res(s, m), m], env=e, cwd=os.path.join(os.environ.get("EV_ROOT", os.path.dirname(os.path.abspath(__file__))), "gen"),
                                      stdout=open(f"{V}/{s}/log-{m.replace('/', '_')}.txt", "a"), stderr=subprocess.STDOUT)
        busy.add(m)
    if not running and not [j for j in jobs if not done(*j) and tries.get(j, 0) < 6]:
        break
    time.sleep(20)
open(f"{V}/ALLDONE", "w").write(json.dumps({"incomplete": [j for j in jobs if not done(*j)]}))
