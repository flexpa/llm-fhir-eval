"""Scorer for generated cases, plus mutation tests that prove it rejects near-miss wrong answers."""
import re


def _clean(s):
    s = (s or "").strip()
    s = re.sub(r"^```\w*\s*|\s*```$", "", s).strip()
    s = s.replace("**", "").replace("__", "").replace("`", "")
    lines = [l.strip() for l in s.splitlines() if l.strip()]
    labeled = [l for l in lines if re.match(r"^(final answer|answer)\s*[:\-]", l, flags=re.I)]
    s = labeled[-1] if labeled else (lines[0] if lines else "")
    s = re.sub(r"^(final answer|answer)\s*[:\-]\s*", "", s, flags=re.I)
    return s.strip().strip('"').strip("'").rstrip(".").strip()


def _num(s):
    s = s.replace("$", "").replace(",", "").replace("USD", "").strip()
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*[A-Za-z][A-Za-z ]*", s)  # a number followed only by a unit word ("80 claims")
    if m:
        s = m.group(1)
    try:
        return float(s)
    except ValueError:
        return None


def _set(s):
    if s.upper() == "NONE":
        return set()
    return {re.sub(r"\s+", " ", x).strip().lower() for x in re.split(r";|\n", s) if x.strip()}


def score(answer_type, key, output):
    a = _clean(output)
    if answer_type in ("money", "number", "int"):
        if key.upper() in ("NOT IN RECORD",):
            return a.upper() == key
        x, y = _num(a), _num(key)
        if x is None or y is None:
            return False
        tol = 0.005 if answer_type == "money" else (0 if answer_type == "int" else 10 ** -(len(key.split(".")[1]) if "." in key else 0) / 2)
        return abs(x - y) <= tol + 1e-9
    if answer_type == "set":
        if key == "NONE":
            return a.upper() == "NONE" or _set(a) == set()
        return _set(a) == _set(key)
    return a.upper() == key.upper()


def mutations(answer_type, key):
    out = []
    if answer_type == "money":
        v = float(key); out += [f"{v + 0.01:.2f}", f"{v - 1:.2f}", f"{v * 2:.2f}" if v else "1.00"]
    elif answer_type == "int":
        out += [str(int(key) + 1)]
    elif answer_type == "number":
        v = float(key); step = 10 ** -(len(key.split('.')[1]) if '.' in key else 0)
        out += [f"{v + step:.{len(key.split('.')[1]) if '.' in key else 0}f}"]
    elif answer_type == "set":
        items = [x for x in key.split("; ") if x] if key != "NONE" else []
        if items:
            out += ["; ".join(items[:-1]) or "NONE", key + "; aspirin 81 MG Oral Tablet"]
        else:
            out += ["metformin hydrochloride 500 MG Oral Tablet"]
    else:
        alts = {"ACTIVE": "RESOLVED", "RESOLVED": "ACTIVE", "NOT RECORDED": "RESOLVED", "NOT IN RECORD": "0"}
        out += [alts.get(key.upper(), "NOT IN RECORD")]
    return out
