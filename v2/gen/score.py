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


_MONEY = re.compile(r"(?<![\d.])-?\$?\d[\d,]*\.\d{2}(?![\d])")
_ICD = re.compile(r"\b[A-Z]\d{2}(?:\.[0-9A-Z]{1,4})?\b")
_SCT = re.compile(r"(?<![\d.])\d{6,18}(?![\d.])")


def _fallback(answer_type, key, a):
    """Sentence answers ("E11.9 (type 2 diabetes) is the only one.", "...in 2024 was 11691.56."): accept only one unambiguous value."""
    if answer_type == "money":
        vals = {float(m.replace("$", "").replace(",", "")) for m in _MONEY.findall(a)}
        return len(vals) == 1 and abs(vals.pop() - float(key)) <= 0.005 + 1e-9
    if answer_type == "int":
        t = re.sub(r"\d{4}-\d{2}(-\d{2})?", " ", a)
        t = re.sub(r"\b(19|20)\d{2}\b", " ", t)
        vals = {int(x.replace(",", "")) for x in re.findall(r"(?<![\d.])\d[\d,]*(?![\d.])", t)}
        return len(vals) == 1 and vals.pop() == int(key)
    if answer_type == "set":
        rx = _SCT if key != "NONE" and key.replace("; ", "").isdigit() else _ICD
        got = set(rx.findall(a)) if rx is _SCT else {m for m in rx.findall(a)}
        if key == "NONE":
            return bool(re.match(r"^none\b", a, flags=re.I)) and not _ICD.findall(a) and not _SCT.findall(a)
        parts = [x for x in a.split(";") if x.strip()]
        if len(parts) > 1 and not all(rx.search(x) for x in parts):  # a list with a non-code item is not an unambiguous answer
            return False
        return got == set(key.split("; "))
    return False


def score(answer_type, key, output):
    ok = _strict(answer_type, key, output)
    if not ok and answer_type == "set" and key == "NONE":  # reasoning first, bare NONE on the last line
        last = [l.strip() for l in (output or "").splitlines() if l.strip()]
        ok = bool(last) and _clean(last[-1]).upper() == "NONE"
    if ok or answer_type not in ("money", "int", "set") or key.upper() == "NOT IN RECORD":
        return ok
    return _fallback(answer_type, key, _clean(output))


def _strict(answer_type, key, output):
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
        if key == "NONE":  # an empty or missing answer is not an answer of NONE
            return a.upper() == "NONE"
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
