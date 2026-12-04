"""Charts and trace cards for the MedGemma 2 LLM FHIR Eval post (corrected run, 4 Dec 2026).
Inputs: fixed/<tag>-public.jsonl (corrected server and scorer), frontier public scores from v2/report.md
(historical November runs on the original paging server), traces from medgemma2-fixed-traces.tgz,
oracle results res-medgemma2-oracle.jsonl and prefills oracle2-cases.jsonl."""
import json, os, statistics as st, textwrap, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import FancyBboxPatch
H = os.path.expanduser("~")
EV = os.path.join(H, "mnt/Claude Cowork/geo/eval")
OUT = os.path.join(EV, "launch-images"); os.makedirs(OUT, exist_ok=True)
for f in ["MaisonNeue-Medium", "MaisonNeue-Demi"]:
    fm.fontManager.addfont(os.path.join(H, "fonts", f + ".ttf"))
SANS = "Maison Neue"
MONOPATH = os.path.join(H, "fonts", "MaisonNeue-Mono.ttf")
def MF(size): return fm.FontProperties(fname=MONOPATH, size=size)
plt.rcParams["font.family"] = SANS
INK, SUB, RULE, BG = "#0d2019", "#4f5e50", "#E2E6E2", "#F2F5F2"
GREY, DARK, LIME = "#B9C2BB", "#0d2019", "#c1fd8a"
URL = "flexpa.com/blog/medgemma-2-fhir-eval"

def frame(title, subtitle, w=8, h=5):
    fig = plt.figure(figsize=(w, h), dpi=200); fig.patch.set_facecolor(BG)
    fig.add_artist(FancyBboxPatch((0.02, 0.035), 0.96, 0.93, boxstyle="round,pad=0,rounding_size=0.018",
                   transform=fig.transFigure, fc="white", ec=RULE, lw=0.8, zorder=-1))
    fig.text(0.055, 0.905, "LLM FHIR Eval v2", fontsize=9.5, fontweight="bold", color=INK)
    fig.text(0.945, 0.905, "Flexpa", fontsize=11, fontweight="bold", color=INK, ha="right")
    fig.add_artist(plt.Line2D([0.055, 0.945], [0.885, 0.885], color=RULE, lw=0.8, transform=fig.transFigure))
    fig.text(0.055, 0.815, title, fontsize=17, fontweight="bold", color=INK)
    if subtitle: fig.text(0.055, 0.765, subtitle, fontsize=9, color=SUB)
    return fig

def foot(fig, s):
    fig.text(0.055, 0.055, textwrap.fill(s, 125), fontsize=6.8, color=SUB, va="bottom", linespacing=1.35)

# ---------- charts ----------
FRONTIER = [("Claude Fable 5.2", 50), ("GPT-6.2 Sol", 47), ("Claude Opus 5.5", 47), ("GPT-6.2 Astra", 47),
            ("Gemini 4 Neon", 47), ("Gemini 3.8 Flash", 45), ("Claude Sonnet 5.5", 45), ("Gemini 4 Argon", 41),
            ("Claude Haiku 5.5", 35), ("GPT-6 Luna", 30)]
GEM = [("MedGemma 2 26B, thinking", "mg26t"), ("MedGemma 2 26B", "mg26"), ("MedGemma 2 E4B", "e4b"), ("Gemma 4 26B (base)", "g4")]
def load(tag, s="public"):
    return [json.loads(l) for l in open(os.path.join(EV, "fixed", f"{tag}-{s}.jsonl"))]
gem = []
for n, t in GEM:
    r = load(t); gem.append((n, sum(1 for x in r if x["correct"]), st.median([x.get("evidence_coverage") or 0 for x in r])))
print(gem)

def bars(title, sub, rows, fmt, xmax, footnote, out):
    fig = frame(title, sub, 8, 6.4)
    fig.add_artist(plt.Rectangle((0.055, 0.727), 0.012, 0.015, transform=fig.transFigure, color=GREY)); fig.text(0.075, 0.725, "Frontier models, November runs on the original server", fontsize=8, color=SUB)
    fig.add_artist(plt.Rectangle((0.055, 0.697), 0.012, 0.015, transform=fig.transFigure, color=DARK)); fig.text(0.075, 0.695, "Gemma 4 family, December runs on the corrected server", fontsize=8, color=SUB)
    ax = fig.add_axes([0.33, 0.165, 0.58, 0.51]); n = len(rows)
    for i, (name, v, g) in enumerate(rows):
        y = n - 1 - i
        ax.barh(y, max(v, xmax * 0.005), height=0.62, color=DARK if g else GREY)
        ax.text(v + xmax * 0.012, y, fmt(v), va="center", fontsize=8.5, color=INK, fontweight="bold" if g else "normal")
        ax.text(-xmax * 0.02, y, name, va="center", ha="right", fontsize=8.5, color=INK)
    ax.set_xlim(0, xmax); ax.set_ylim(-0.6, n - 0.4); ax.axis("off")
    fig.text(0.055, 0.075, textwrap.fill(footnote, 150), fontsize=6.6, color=SUB, va="bottom")
    fig.savefig(os.path.join(OUT, out), facecolor=fig.get_facecolor()); plt.close(fig); print(out)

NOTE = ("Not a matched comparison: the frontier results are historical runs on the original paging server; the Gemma results use the corrected server, "
        "and the server change could affect models differently. Same 52 public questions, tools, prompt and scorer. Synthetic records.")
bars("MedGemma 2 vs the frontier", "Correct answers on the 52 public questions",
     [(n, c, 0) for n, c in FRONTIER] + [(n, c, 1) for n, c, _ in gem], lambda v: f"{int(v)}/52", 56, NOTE, "medgemma2-eval-score.png")
bars("The open models stop reading early", "Median share of the records each answer needed that the model fetched",
     [(n, 100, 0) for n, _ in FRONTIER] + [(n, cov * 100, 1) for n, _, cov in gem],
     lambda v: (f"{v:.1f}%" if 0 < v < 1 else f"{v:.0f}%"), 108,
     "Coverage counts resource IDs the reference answer depends on that the model retrieved, median per question, 52 public questions. "
     "It does not check that every needed field arrived. " + NOTE, "medgemma2-eval-coverage.png")

# ---------- trace cards ----------
sys.path.insert(0, os.path.join(H, "mg")); import summ
def short(a):
    p = dict(a.get("params", {}))
    if "_cursor" in p: return f"follow the next link ({a['resourceType']})"
    parts = []
    for k, v in p.items():
        if isinstance(v, list): v = ",".join(v)
        if k in ("patient", "subject"): v = v.split("/")[0] + "/" + v.split("/")[1][:8] + "..."
        parts.append(f"{k}={v}")
    return f"{a['resourceType']}?" + "&".join(parts)

def trace_card(tid, title, model_ans, key, out, note):
    q, steps, ans = summ.summ(os.path.join(H, "mg", "mg26", tid + ".json"))
    fig = frame(title, None, 8, 5)
    fig.text(0.055, 0.735, textwrap.fill("“" + q + "”", 92), fontsize=9, color=SUB, va="top", style="normal")
    y = 0.62
    for i, (_, a, res) in enumerate(steps):
        fig.text(0.055, y, f"{i+1}", fontproperties=MF(8.5), color=SUB)
        ql = textwrap.wrap(short(a), 84)[:3]
        for li, qline in enumerate(ql):
            fig.text(0.08, y - li * 0.038, qline, fontproperties=MF(7.6), color=INK)
        y -= (len(ql) - 1) * 0.038
        bad = res.startswith("error") or res.startswith("0 ")
        res2 = res.replace(" , next link", ", next link not followed" if i == len(steps) - 1 else ", next link")
        fig.text(0.08, y - 0.045, "→ " + res2, fontproperties=MF(7.8), color=("#b3261e" if bad or "not followed" in res2 else SUB))
        y -= 0.115
    yb = 0.13
    fig.text(0.055, yb + 0.105, "MedGemma 2 26B answered", fontsize=8.5, color=SUB)
    fig.text(0.055, yb, model_ans, fontsize=30, fontweight="bold", color=INK)
    fig.add_artist(FancyBboxPatch((0.50, yb - 0.025), 0.30, 0.17, boxstyle="round,pad=0,rounding_size=0.01", transform=fig.transFigure, fc=LIME, ec="none"))
    fig.text(0.52, yb + 0.105, "Checked answer", fontsize=8.5, color=INK)
    fig.text(0.52, yb, key, fontsize=30, fontweight="bold", color=INK)
    foot(fig, f"{note} Synthetic records. Trace {tid}, public set, corrected server.  {URL}")
    fig.savefig(os.path.join(OUT, out), facecolor=fig.get_facecolor()); plt.close(fig); print(out, steps, ans)

trace_card("r51005-q4", "Two pages read. Answer given.", "13", "290", "trace-r51005-q4.png", "The search also filtered to active status.")
trace_card("r51000-m1", "A failed search became $0.00", "0.00", "3,718.72", "trace-r51000-m1.png", "One error, one empty result, then an answer.")
trace_card("r50000-q2", "No records retrieved. Answer given anyway.", "0.00", "11,691.56", "trace-r50000-q2.png", "type was set to the resource name, which matches no claims.")

# ---------- oracle card ----------
fig = frame("Handed the records, still wrong", "Separate prefilled control: the reference client's searches already run, results in the conversation")
rows = [("Question", "How many claims (not versions) with a date of service in 2025 are in effect, that is, not void?"),
        ("In the conversation", "4 result pages, 191 claim versions, including 8 entered-in-error"),
        ("Tool calls by the model", "0")]
y = 0.66
for k, v in rows:
    fig.text(0.055, y, k, fontsize=8.5, color=SUB, va="top"); fig.text(0.32, y, textwrap.fill(v, 70), fontsize=9, color=INK, va="top"); y -= 0.1
yb = 0.18
fig.text(0.055, yb + 0.105, "MedGemma 2 26B answered", fontsize=8.5, color=SUB); fig.text(0.055, yb, "124", fontsize=30, fontweight="bold", color=INK)
fig.add_artist(FancyBboxPatch((0.50, yb - 0.025), 0.30, 0.17, boxstyle="round,pad=0,rounding_size=0.01", transform=fig.transFigure, fc=LIME, ec="none"))
fig.text(0.52, yb + 0.105, "Checked answer", fontsize=8.5, color=INK); fig.text(0.52, yb, "93", fontsize=30, fontweight="bold", color=INK)
foot(fig, "Control run on 22 public questions: 6 HTTP 400 errors, 0 correct of the other 16 (2 hit the output cap). Synthetic records. Case r50002-q4.  " + URL)
fig.savefig(os.path.join(OUT, "oracle-r50002-q4.png"), facecolor=fig.get_facecolor()); plt.close(fig); print("oracle")

# ---------- cursor card ----------
fig = frame("Following next must continue the original search", "What our eval server's next cursor carried, before and after the fix")
old = '["ExplanationOfBenefit", 7, 4280086449]'
new = '["ExplanationOfBenefit", 7, 4280086449,\n {"patient": "Patient/1be39e02...",\n  "service-date": "ge2025-01-01,le2025-12-31",\n  "status": "active"}]'
for x0, lab, tok, txt, fc in [(0.055, "Before", old, "Kept the position, dropped the filters. Page two could hold\nother years, another person's records and voided claims.", "#F6F7F6"),
                             (0.505, "After", new, "The original query travels with the cursor, including\n_count and _elements.", "#F1FEE4")]:
    fig.add_artist(FancyBboxPatch((x0, 0.27), 0.44, 0.45, boxstyle="round,pad=0,rounding_size=0.012", transform=fig.transFigure, fc=fc, ec=RULE, lw=0.8))
    fig.text(x0 + 0.02, 0.67, lab, fontsize=10, fontweight="bold", color=INK)
    fig.text(x0 + 0.02, 0.62, tok, fontproperties=MF(7.2), color=INK, va="top", linespacing=1.5)
    fig.text(x0 + 0.02, 0.40, txt, fontsize=7.6, color=SUB, va="top", linespacing=1.4)
foot(fig, "Checked on the original reproduction: 20 pages, 183 matching resources, 0 duplicates, 0 out of scope. Every Gemma result uses the fix; the November frontier runs did not.  " + URL)
fig.savefig(os.path.join(OUT, "cursor-fix.png"), facecolor=fig.get_facecolor()); plt.close(fig); print("cursor")
