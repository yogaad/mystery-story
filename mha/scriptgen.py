"""60-second script generator (rule-based, no external AI).

Input: research notes tagged by validity (fact/myth/theory/interpretation/question) +
a story template. Output: script lines that keep fact, myth, theory and interpretation
separated, with hedging added where a non-fact line does not say what it is.
Nothing is invented: every line comes from a research note written by the user.
"""
import re
import uuid

from . import library
from .models import VALIDITY, word_count

TAG_RE = re.compile(r"^\s*\[(fakta|fact|mitos|myth|fiksi|teori|theory|interpretasi|interpretation|pertanyaan|question)\]\s*", re.I)
TAG_MAP = {"fakta": "fact", "fact": "fact", "mitos": "myth", "myth": "myth", "fiksi": "myth", "teori": "theory", "theory": "theory",
           "interpretasi": "interpretation", "interpretation": "interpretation", "pertanyaan": "question", "question": "question"}
MARKERS = {
    "myth": ["mitos", "legenda", "fiksi", "konon", "menurut cerita", "cerita populer", "cerpen", "dongeng", "kepercayaan", "dipercaya",
             "percaya", "katanya", "dikisahkan", "kronik", "babad", "puisi"],
    "theory": ["teori", "dugaan", "diduga", "menduga", "mungkin", "kemungkinan", "belum terbukti", "spekulasi", "hipotesis", "bisa jadi",
               "ada yang menduga"],
    "interpretation": ["bisa jadi", "seolah", "seakan", "barangkali", "mungkin", "terasa"],
}
PREFIX = {"myth": "Menurut cerita populer, ", "theory": "Salah satu dugaan: ", "interpretation": "Barangkali, "}
BEAT_PREF = {
    "hook": ["fact", "question"], "context": ["fact"], "escalation": ["fact"], "evidence": ["fact"],
    "contradiction": ["myth", "fact"], "myth": ["myth"], "theory": ["theory"], "climax": ["fact", "interpretation"],
    "open_ending": ["question", "interpretation"],
}


def infer_validity(text):
    t = text.lower()
    if t.strip().endswith("?"):
        return "question"
    for v in ("myth", "theory"):
        if any(m in t for m in MARKERS[v]):
            return v
    return "fact"


def hedge(text, validity):
    """Make sure a non-fact line says what it is."""
    text = text.strip()
    if validity in MARKERS and not any(m in text.lower() for m in MARKERS[validity]):
        text = PREFIX[validity] + text[0].lower() + text[1:]
    if validity == "question" and not text.endswith("?"):
        text = text.rstrip(".!") + "?"
    return text


def parse_script(text):
    """Parse a pasted script. One sentence/line per entry; optional [fakta]/[mitos]/... tags."""
    lines = []
    for raw in re.split(r"\n+", text or ""):
        raw = raw.strip()
        if not raw:
            continue
        m = TAG_RE.match(raw)
        validity = TAG_MAP[m.group(1).lower()] if m else None
        body = TAG_RE.sub("", raw)
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“])", body):
            sent = sent.strip()
            if sent:
                v = validity or infer_validity(sent)
                lines.append({"id": "ln_" + uuid.uuid4().hex[:6], "text": sent, "validity": v, "beat": None,
                              "source_ids": [], "note_id": None, "tagged": bool(m)})
    return lines


def assign_beats(lines, template):
    beats = [b["beat"] for b in (template or {}).get("beats", [])] or ["hook", "context", "escalation", "evidence", "evidence",
                                                                        "contradiction", "theory", "theory", "climax", "open_ending"]
    n = len(lines)
    for i, ln in enumerate(lines):
        if ln.get("beat"):
            continue
        if i == 0:
            ln["beat"] = "hook"
        elif i == n - 1:
            ln["beat"] = "open_ending" if ln["validity"] in ("question", "interpretation") else "climax"
        elif ln["validity"] == "myth":
            ln["beat"] = "contradiction"
        elif ln["validity"] == "theory":
            ln["beat"] = "theory"
        else:
            ln["beat"] = beats[min(len(beats) - 1, int(i / max(1, n - 1) * (len(beats) - 1)))]
            if ln["beat"] in ("theory", "contradiction", "open_ending"):
                ln["beat"] = "evidence"
    return lines


def generate(project, word_min=None, word_max=None):
    s = project.get("settings", {})
    wmin = word_min or s.get("word_min", 130)
    wmax = word_max or s.get("word_max", 150)
    template = library.story_templates().get(project.get("template_id") or "", None)
    notes = [n for n in project.get("research_notes", []) if (n.get("text") or "").strip() and n.get("use", True) is not False]
    warnings = []
    if not notes:
        return {"lines": [], "word_count": 0, "warnings": ["Belum ada catatan riset. Tambahkan catatan bertanda fakta/mitos/teori/pertanyaan."]}
    for n in notes:
        n["validity"] = n.get("validity") if n.get("validity") in VALIDITY else infer_validity(n["text"])
    beats = [b["beat"] for b in template["beats"]] if template else ["hook", "context", "escalation", "evidence", "evidence",
                                                                     "contradiction", "theory", "theory", "climax", "open_ending"]
    used, plan = set(), []
    # 1. notes pinned to a beat by the user
    for b in beats:
        pick = next((n for n in notes if n.get("beat") == b and n["id"] not in used), None)
        if pick is None:
            for v in BEAT_PREF.get(b, ["fact"]):
                pick = next((n for n in notes if n["validity"] == v and not n.get("beat") and n["id"] not in used), None)
                if pick:
                    break
        if pick:
            used.add(pick["id"])
            plan.append((b, pick))
    # 2. keep note order within the narrative: hook first, ending last, the rest by beat order
    lines = [{"id": "ln_" + uuid.uuid4().hex[:6], "text": hedge(n["text"], n["validity"]), "validity": n["validity"], "beat": b,
              "source_ids": list(n.get("source_ids", [])), "note_id": n["id"], "priority": n.get("priority", 2)} for b, n in plan]
    wc = sum(word_count(l["text"]) for l in lines)
    # 2b. always end on the open question when the notes have one (templates without an open_ending beat too)
    if not any(l["validity"] == "question" for l in lines):
        q = next((n for n in notes if n["validity"] == "question" and n["id"] not in used), None)
        if q:
            used.add(q["id"])
            lines.append({"id": "ln_" + uuid.uuid4().hex[:6], "text": hedge(q["text"], "question"), "validity": "question",
                          "beat": "open_ending", "source_ids": list(q.get("source_ids", [])), "note_id": q["id"], "priority": q.get("priority", 2)})
    wc = sum(word_count(l["text"]) for l in lines)

    # 3. too short: add unused notes that still fit (facts first, then myth/theory/interpretation),
    #    each in the part of the story where its kind belongs
    def insert_at(v):
        if v == "fact":
            return next((i for i, l in enumerate(lines) if l["beat"] in ("contradiction", "theory", "climax", "open_ending")), len(lines))
        if v in ("myth", "theory"):
            same = [i for i, l in enumerate(lines) if l["validity"] == v]
            if same:
                return same[-1] + 1
            return next((i for i, l in enumerate(lines) if l["beat"] in (("theory", "climax", "open_ending") if v == "myth"
                                                                           else ("climax", "open_ending"))), len(lines))
        return next((i for i, l in enumerate(lines) if l["beat"] in ("open_ending",)), len(lines))
    beat_for = {"fact": "evidence", "myth": "contradiction", "theory": "theory", "interpretation": "climax"}
    order = {"fact": 0, "myth": 1, "theory": 2, "interpretation": 3}
    spare = sorted([n for n in notes if n["id"] not in used and n["validity"] in order], key=lambda n: (order[n["validity"]], n.get("priority", 2)))
    for n in spare:
        if wc >= wmin:
            break
        w = word_count(hedge(n["text"], n["validity"]))
        if wc + w > wmax:
            continue
        idx = insert_at(n["validity"])
        lines.insert(idx, {"id": "ln_" + uuid.uuid4().hex[:6], "text": hedge(n["text"], n["validity"]), "validity": n["validity"],
                           "beat": beat_for[n["validity"]], "source_ids": list(n.get("source_ids", [])), "note_id": n["id"],
                           "priority": n.get("priority", 2)})
        used.add(n["id"])
        wc += w
    # 4. too long: drop optional lines; never hook/climax/ending, keep the first evidence lines
    #    order: priority 3 > interpretation > second theory > escalation > context > extra evidence > myth
    drop_rank = {"interpretation": 0, "theory": 1, "escalation": 2, "context": 3, "evidence": 4, "contradiction": 5, "myth": 5}
    while wc > wmax:
        cands = [l for l in lines if l["beat"] not in ("hook", "open_ending", "climax")]
        theories = [l for l in lines if l["validity"] == "theory"]
        if len(theories) == 1:
            cands = [l for l in cands if l is not theories[0]]
        if not cands:
            break
        over = wc - wmax

        def key(l):
            rank = drop_rank.get("interpretation" if l["validity"] == "interpretation" else l["beat"], 3)
            # prefer a line whose removal lands inside the range
            lands = 0 if wc - word_count(l["text"]) >= wmin else 1
            return (-l.get("priority", 2), lands, rank, abs(word_count(l["text"]) - over))
        cands.sort(key=key)
        lines.remove(cands[0])
        wc = sum(word_count(l["text"]) for l in lines)
    if wc < wmin:
        warnings.append("Naskah %d kata, di bawah %d. Tambahkan catatan fakta." % (wc, wmin))
    if wc > wmax:
        warnings.append("Naskah %d kata, di atas %d." % (wc, wmax))
    if not any(l["validity"] == "question" for l in lines):
        warnings.append("Tidak ada pertanyaan terbuka untuk ending.")
    for l in lines:
        if l["validity"] == "fact" and not l["source_ids"]:
            warnings.append("Baris fakta tanpa sumber: \"%s\"" % l["text"][:60])
    return {"title": project.get("title"), "lines": lines, "word_count": wc, "warnings": warnings, "template_id": project.get("template_id")}
