"""Storyboard sheets from a project's timeline, without rendering video: three frames per scene (enter, key moment,
hold) drawn with the same engine as the MP4, next to narration, on-screen text and timing.
build(pid, out) writes <out>/<id>-storyboard-pN.png (4 scenes per page), <id>-storyboard.json and .md.
"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

from . import store
from .engine import raster
from .engine.evaluate import frame_plan

TW, TH = 240, 427
_VF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "fonts", "Montserrat-VF.ttf")
FONTS = [_VF, "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
         "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc"]
FONTS_B = [_VF + "#700", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
           "/Library/Fonts/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"]


def _font(cands, size):
    for c in cands:
        path, _, w = c.partition("#")
        if os.path.exists(path):
            try:
                f = ImageFont.truetype(path, size)
                if path.endswith("-VF.ttf"):
                    f.set_variation_by_axes([int(w or 500)])
                return f
            except OSError:
                continue
    return ImageFont.load_default()
VALIDITY = {"fact": ("FAKTA", (92, 160, 110)), "myth": ("MITOS", (200, 70, 60)), "theory": ("TEORI", (210, 160, 60)),
            "question": ("PERTANYAAN", (120, 140, 200))}


def key_times(sc):
    """Enter, the moment the main on-screen element arrives (else mid), and the hold before the cut."""
    d = sc["duration"]
    ev = sorted({k["start"] for l in sc["layers"] for k in l.get("keyframes", []) if k["property"] == "opacity" and k["to"] > k["from"]
                 and 0.3 < k["start"] < d - 0.6})
    mid = ev[len(ev) // 2] + 0.5 if ev else d / 2
    ai = [k for l in sc["layers"] if l["id"].startswith("ai_") and not l["id"].startswith("ai_dim")
          for k in l.get("keyframes", []) if k["property"] == "opacity" and k["to"] > k["from"]]
    if ai:  # show the AI collage card while it is fully up
        mid = ai[0]["end"] + 0.6
    return [round(min(0.6, d * 0.2), 2), round(min(mid, d - 0.5), 2), round(d - 0.25, 2)]


def scene_info(sc):
    texts = [l["text"] for l in sc["layers"] if l.get("type") == "text"]
    ai = [l["name"] for l in sc["layers"] if l["id"].startswith("ai_") and not l["id"].startswith("ai_dim")]
    return {"id": sc["id"], "start": sc["start_time"], "end": sc["end_time"], "duration": sc["duration"],
            "validity": sc.get("validity"), "narration": sc.get("narration", ""),
            "subtitles": sc["subtitles"].get("chunks", []), "on_screen_text": texts, "ai_inserts": ai,
            "focal_point": (sc.get("staging") or {}).get("focal_point"),
            "transition_out": (sc.get("transition_out") or {}).get("type"), "frames": key_times(sc)}


def wrap(d, text, font, width):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) > width and cur:
            out.append(cur)
            cur = w
        else:
            cur = t
    return out + ([cur] if cur else [])


def subtitle_at(sc, t):
    return next((c["text"] for c in sc["subtitles"].get("chunks", []) if c["start"] - 0.05 <= t <= c["end"] + 0.25), "")


def build(pid, out):
    p = store.load(pid)
    os.makedirs(out, exist_ok=True)
    A = raster.Assets()
    rows = []
    for sc in p["scenes"]:
        info = scene_info(sc)
        thumbs = [raster.draw_frame(frame_plan(p, sc["start_time"] + t, TW * 2, TH * 2), TW * 2, TH * 2, A).resize((TW, TH), Image.LANCZOS)
                  for t in info["frames"]]
        rows.append((info, thumbs))
    f, fb, fs = _font(FONTS, 17), _font(FONTS_B, 20), _font(FONTS, 14)
    pages, per = [], 4
    W = 16 + 3 * (TW + 10) + 520
    RH = TH + 60
    for pi in range(0, len(rows), per):
        chunk = rows[pi:pi + per]
        im = Image.new("RGB", (W, 70 + RH * len(chunk)), (22, 22, 26))
        d = ImageDraw.Draw(im)
        d.text((16, 22), "%s · storyboard %d/%d · %.1f dtk" % (p["title"], pi // per + 1, (len(rows) + per - 1) // per,
                                                               p["scenes"][-1]["end_time"]), font=fb, fill=(235, 230, 218))
        for r, (info, thumbs) in enumerate(chunk):
            y = 70 + r * RH
            for k, (th, t) in enumerate(zip(thumbs, info["frames"])):
                x = 16 + k * (TW + 10)
                im.paste(th, (x, y))
                d.text((x, y + TH + 6), "+%.2f dtk (%.2f)" % (t, info["start"] + t), font=fs, fill=(170, 170, 176))
            x = 16 + 3 * (TW + 10) + 10
            lab, col = VALIDITY.get(info["validity"], (str(info["validity"]).upper(), (150, 150, 150)))
            d.rectangle([x, y, x + 12, y + 24], fill=col)
            d.text((x + 20, y), "%s  %.2f–%.2f  (%s)" % (info["id"], info["start"], info["end"], lab), font=fb, fill=(235, 230, 218))
            yy = y + 36
            blocks = [("Narasi", info["narration"] or "— tanpa narasi —"),
                      ("Teks layar", " · ".join(info["on_screen_text"]) or "—"),
                      ("Kolase AI", ", ".join(info["ai_inserts"]) or "—"),
                      ("Fokus / transisi", "%s / %s" % (info["focal_point"], info["transition_out"]))]
            for head, body in blocks:
                d.text((x, yy), head, font=fs, fill=(150, 150, 156))
                yy += 18
                for ln in wrap(d, body, f, 500)[:6]:
                    d.text((x, yy), ln, font=f, fill=(225, 222, 214))
                    yy += 22
                yy += 6
        path = os.path.join(out, "%s-storyboard-p%d.png" % (pid, pi // per + 1))
        im.save(path, optimize=True)
        pages.append(path)
    data = {"project": pid, "title": p["title"], "duration": p["scenes"][-1]["end_time"],
            "narration_wav": p["audio"]["narration"].get("file"), "scenes": [r[0] for r in rows]}
    with open(os.path.join(out, "%s-storyboard.json" % pid), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    md = ["# %s — storyboard\n" % p["title"], "Durasi %.1f dtk · narasi `%s`\n" % (data["duration"], data["narration_wav"])]
    for info in data["scenes"]:
        md.append("## %s · %.2f–%.2f dtk · %s\n" % (info["id"], info["start"], info["end"], info["validity"]))
        md.append("- Narasi: %s" % (info["narration"] or "—"))
        md.append("- Teks layar: %s" % (" · ".join(info["on_screen_text"]) or "—"))
        if info["ai_inserts"]:
            md.append("- Kolase AI: %s" % ", ".join(info["ai_inserts"]))
        md.append("- Subtitle: " + " | ".join("%.2f–%.2f %s" % (c["start"] + info["start"], c["end"] + info["start"], c["text"])
                                              for c in info["subtitles"]) + "\n")
    with open(os.path.join(out, "%s-storyboard.md" % pid), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))
    return pages, A.missing

