"""Mix the project's audio (the locked narration WAV + music/ambience/SFX) and measure narration clarity.

Writes projects/<id>/mix.wav and projects/<id>/mix_report.json: per subtitle chunk, the narration level and the
level of everything else under it (dB), and the margin between them. Margin < 10 dB = flagged.
Run: python3 tools/scenes/mix_check.py <project_id>
"""
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
from mha import audio, export, store  # noqa: E402


def db(x):
    return 20 * np.log10(max(1e-6, float(np.sqrt(np.mean(x ** 2))) if len(x) else 1e-6))


def main(pid):
    p = store.load(pid)
    total = p["scenes"][-1]["end_time"]
    plan = export.audio_plan_json(p)
    narr = os.path.join(ROOT, p["audio"]["narration"]["file"])
    bed = audio.mix(plan, None, duration=total)
    full = audio.mix(plan, narr, duration=total)
    vo = audio.load_file(narr, None) * p["audio"]["narration"].get("volume", 1.0)
    SR = audio.SR
    rows = []
    for s in p["scenes"]:
        for c in s["subtitles"]["chunks"]:
            a, b = int((s["start_time"] + c["start"]) * SR), int((s["start_time"] + c["end"]) * SR)
            v, g = db(vo[a:b]), db(bed[a:b])
            rows.append({"scene": s["id"], "text": c["text"], "t": round(a / SR, 2), "narration_db": round(float(v), 1),
                         "bed_db": round(float(g), 1), "margin_db": round(float(v - g), 1)})
    path = os.path.join(ROOT, "projects", pid, "mix.wav")
    audio.write_wav(path, full)
    rep = {"min_margin_db": min(r["margin_db"] for r in rows), "flagged": [r for r in rows if r["margin_db"] < 10], "rows": rows}
    with open(os.path.join(ROOT, "projects", pid, "mix_report.json"), "w", encoding="utf-8") as fh:
        json.dump(rep, fh, indent=1, ensure_ascii=False)
    return rep


if __name__ == "__main__":
    r = main(sys.argv[1] if len(sys.argv) > 1 else "mary-celeste-rough-cut")
    print("min margin %.1f dB, flagged %d" % (r["min_margin_db"], len(r["flagged"])))
    for x in r["flagged"]:
        print(x)
