"""Rough cut v2 of the 60 s Mary Celeste story (mas's seven notes, 2026-11-30). v1 is kept as
projects/mary-celeste-rough-cut-v1 for comparison.

  sc_01   ship in fog; title MARY CELESTE + "Atlantik Utara · 1872" fade in at the top once the hull reads
  sc_02   OSM route map: A New York, track drawn over the sea, found marker, dashed planned leg to B Genoa
          ("tujuan", never reached), "Rute ilustrasi", OSM attribution; all three labels held
  sc_03   cargo hold of a wooden ship (ribs, low beams, hatch, lashed casks); a lantern pool moves to what
          the narrator names
  sc_04a  side shot, overcast dusk: the mate's last steps; a Dei Gratia hand holds the line at the rail behind
  sc_04b  approved 3/4 shot relit for dusk, one warm lantern
  sc_05   myth: readable illustrated newspaper, "Sarapan masih hangat?", stamp MITOS / FIKSI, then the checked source
  sc_06   theory (unchanged from v1)
  sc_07   close-up log page (reconstruction); "Catatan terakhir · 25 November 1872" when the narrator says it
  sc_08a  ten silhouettes on the dusk deck (symbolic, labelled Ilustrasi)
  sc_08b  match cut to the same deck, empty; "Tak satu pun ditemukan."

Narration: espeak-ng mb-id1, synthesised PER SUBTITLE CHUNK and laid end to end, so every subtitle, every on-screen
text and every cut is timed from the audio actually placed in projects/<id>/narasi.wav (the one WAV used for the
preview, the SRT and the MP4). verify() re-detects speech in that WAV and compares it with the chunks.
Run: python3 tools/scenes/mary_celeste_v2.py
"""
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "art"))

from mha import library, models, scene_ops, store  # noqa: E402
from mha.compile import compile_scene  # noqa: E402
from mha.subtitles import split_phrases  # noqa: E402
import pelaut_sadar_cut as cut  # noqa: E402
from character_tests import CAP, DECK, move_before  # noqa: E402

PID = "mary-celeste-rough-cut"
BASE = "mary-celeste-rough-cut-v1"
VOICE, SPEED, SR = "mb-id1", 178, 22050
LEAD, TAIL = 0.3, 0.45
THUMB = 0.3   # thumbnail frame at the very start (full-screen AI image + CTA), before the first word
THUMB_CTA = ["KAPAL UTUH.", "10 ORANG HILANG", "KE MANA?"]   # 7 words, a question; the 10 aboard were never found
GAP_IN, GAP_SENT = 0.10, 0.24   # silence between chunks inside a sentence / after a sentence
REACT_HOLD = 1.2
W, H = 1080, 1920

SPOKEN = [(r"\b1\.701\b", "seribu tujuh ratus satu"), (r"\b1872\b", "delapan belas tujuh puluh dua"),
          (r"\b1884\b", "delapan belas delapan puluh empat"), (r"\b25\b", "dua puluh lima")]

# narration of each scene as the chunks it is spoken (and subtitled) in; a chunk is one TTS call, so a cut or an
# on-screen text can land on the word it belongs to ("menuju Genoa", "ditulis 25 November")
CHUNKS = {
    "sc_02": ["Namanya Mary Celeste.", "Kapal itu berangkat dari New York", "menuju Genoa", "dengan sepuluh orang di dalamnya,",
              "termasuk istri dan putri kapten Benjamin Briggs."],
    "sc_05": ["Makanan yang masih hangat di meja?", "Itu rekaan, bukan catatan sidang.", "Cerpen fiksi Conan Doyle tahun 1884",
              "membuat kisah ini terkenal."],
    "sc_08": ["Sepuluh orang itu tidak pernah ditemukan.", "Apa yang membuat mereka meninggalkan kapal", "yang masih bisa berlayar?"],
}
NARR_MYTH = " ".join(CHUNKS["sc_05"])

# map points (frame px) from tools/art/map_route.py
MAP = {"new_york": [67.4, 732.5], "santa_maria": [618.5, 785.7], "found": [705.9, 767.1], "genoa": [1000.5, 675.8]}
HOLD = {"casks": [235.9, 1260.7], "provisions": [816.9, 1207.7]}   # tools/art/ship_hold.py FOCUS


def kf(prop, a, b, s, e, easing="easeInOutSine"):
    return {"property": prop, "from": a, "to": b, "start": round(s, 3), "end": round(e, 3), "easing": easing}


def fade_in(layer, s, d=0.45, dy=0.0):
    layer["opacity"] = 1.0
    layer["keyframes"] = layer.get("keyframes", []) + [kf("opacity", 0.0, 1.0, s, s + d, "easeOutCubic")]
    if dy:
        x, y = layer["position"]
        layer["keyframes"].append(kf("position", [x, y + dy], [x, y], s, s + d + 0.2, "easeOutCubic"))
    return layer


def text(lid, txt, x, y, size, color="#efe6d2", align="center", font="sans", tracking=0.0, name=None):
    l = models.new_layer(lid, "overlay", None, type="text", name=name or txt, position=[x, y], depth=0.0)
    l.update({"text": txt, "size": size, "color": color, "align": align, "font": font, "tracking": tracking})
    return l


def img(lid, role, asset, pos, width, anchor=(0.5, 0.5), depth=None, name=None, **kw):
    l = models.new_layer(lid, role, asset, name=name or lid, position=list(pos), width=width, anchor=list(anchor), **kw)
    if depth is not None:
        l["depth"] = depth
    return l


def before_vignette(sc, layers):
    ls = sc["layers"]
    i = next((k for k, l in enumerate(ls) if l["id"] == "k_vignette"), len(ls))
    ls[i:i] = layers


def manual_camera(sc, keyframes=(), breathing=True):
    sc["camera"] = {"preset": None, "intensity": 1.0, "keyframes": list(keyframes), "motions": []}
    if breathing:
        sc["camera"]["motions"].append({"type": "oscillate", "preset": "subtle_camera_breathing", "start": 0.0, "intensity": 0.3,
                                        "channels": [{"prop": "zoom", "amp": 0.003, "period": 7.1, "phase": 0.0, "lag": 0.0}],
                                        "ramp": 1.0})


# ------------------------------------------------------------------------------------------------ scenes
def s01(sc):
    """Title once the ship reads (the hull is legible from ~1 s)."""
    t1 = text("title", "MARY CELESTE", 0.5, 0.105, 0.074, color="#efe6d2", font="serif", tracking=0.06, name="Judul")
    t2 = text("subtitle_place", "Atlantik Utara · 1872", 0.5, 0.165, 0.034, color="#c9d3dc", font="serif", name="Keterangan")
    fade_in(t1, 1.1 + THUMB, 0.9, dy=0.01)
    fade_in(t2, 1.6 + THUMB, 0.8, dy=0.008)
    sc["layers"] += [t1, t2]


def s02_map(sc, ch):
    """ch: chunk list [{'text','start','end'}] of this scene."""
    d = "scenes/map_route/"
    full = dict(width=1.0, anchor=(0.5, 0.5))
    c_ny = next(c for c in ch if "New York" in c["text"])
    c_genoa = next(c for c in ch if "Genoa" in c["text"])
    t_a = c_ny["start"] + 0.35                       # "...dari New York"
    t_track0, t_track1 = t_a + 0.3, c_genoa["start"] - 0.1
    t_b = c_genoa["start"] + 0.25                    # "menuju Genoa"
    L = [img("map_base", "background", d + "base.png", (0.5, 0.5), 1.0, depth=0.05, name="Peta Atlantik Utara (OSM)"),
         img("route_track", "evidence", d + "route_track.png", (0.5, 0.5), 1.0, depth=0.05, name="Rute ilustrasi (dilayari)"),
         img("route_plan", "evidence", d + "route_plan.png", (0.5, 0.5), 1.0, depth=0.05, name="Sisa rute rencana ke Genoa")]
    L[1]["keyframes"] = [kf("reveal", MAP["new_york"][0] / W, MAP["found"][0] / W + 0.01, t_track0, t_track1, "easeInOutSine")]
    L[1]["reveal"] = 0.0
    L[2]["keyframes"] = [kf("reveal", MAP["found"][0] / W, 1.0, t_b, t_b + 1.1, "easeInOutSine")]
    L[2]["reveal"] = 0.0
    for lid, asset, p, t, wpx in (("marker_a", "marker_a.png", MAP["new_york"], t_a, 64),
                                  ("marker_found", "marker_found.png", MAP["found"], t_track1, 96),
                                  ("marker_b", "marker_b.png", MAP["genoa"], t_b, 64)):
        m = img(lid, "evidence", d + asset, (p[0] / W, p[1] / H), wpx / W, depth=0.05)
        m["opacity"] = 0.0
        m["keyframes"] = [kf("opacity", 0.0, 1.0, t, t + 0.2), kf("scale", 1.6, 1.0, t, t + 0.35, "easeOutBack")]
        L.append(m)
    T = [text("lbl_a", "A — New York", 0.075, MAP["new_york"][1] / H + 0.03, 0.034, align="left", name="Label A"),
         text("lbl_found", "Ditemukan · 4 Des 1872", 0.64, MAP["found"][1] / H + 0.042, 0.03, color="#ffb3a1",
              name="Label penemuan"),
         text("lbl_b", "B — Genoa (tujuan)", 0.975, MAP["genoa"][1] / H - 0.036, 0.032, align="right", name="Label B"),
         text("lbl_illus", "Rute ilustrasi", 0.33, 0.362, 0.026, color="#f2c46b", font="serif", name="Rute ilustrasi"),
         text("lbl_title", "Rute Mary Celeste, November 1872", 0.5, 0.075, 0.036, font="serif", name="Judul peta"),
         text("lbl_osm", "Peta: © kontributor OpenStreetMap (ODbL)", 0.5, 0.962, 0.019, color="#aab6c2", name="Atribusi OSM")]
    fade_in(T[0], t_a + 0.1)
    fade_in(T[1], t_track1 + 0.1)
    fade_in(T[2], t_b + 0.1)
    fade_in(T[3], t_track0 + 0.4)
    fade_in(T[4], 0.1, 0.6)
    fade_in(T[5], 0.1, 0.6)
    # a dark pill behind each place label so it reads over sea and land alike (fades in with its label)
    for t in T[:3]:
        pl = pill(t)
        pl["keyframes"] = [dict(k) for k in t["keyframes"] if k["property"] == "opacity"]
        L.append(pl)
    sc["layers"] = L + T
    sc["background"] = {"dict_id": None, "kit": None, "description": "Peta rute dari data OpenStreetMap (ODbL)"}
    manual_camera(sc, breathing=False)   # labels are screen text: keep the map still under them
    sc["staging"].update({"focal_point": "route_track", "visual_question": "Ke mana kapal ini berlayar?"})
    sc["transition_in"] = {"type": "cut", "duration": 0.0}


def pill(t):
    """Write a rounded dark backing sized to text layer t and return an image layer for it."""
    from PIL import Image, ImageDraw, ImageFont
    size = t["size"] * W
    f = ImageFont.truetype(os.path.join(ROOT, "assets", "fonts", "Montserrat-VF.ttf"), int(round(size)))
    f.set_variation_by_axes([t.get("weight") or 600])
    tw = f.getlength(t["text"])
    w, h = int(tw + size * 1.1), int(size * 1.75)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(14, 20, 28, 190))
    rel = "scenes/map_route/pill_%s.png" % t["id"]
    im.save(os.path.join(ROOT, "assets", rel))
    x, y = t["position"]
    cx = {"left": x * W + tw / 2, "right": x * W - tw / 2}.get(t["align"], x * W)
    return img("bg_" + t["id"], "overlay", rel, (cx / W, y), w / W, depth=0.05, name="Latar label " + t["text"])


def s03_hold(sc, ch):
    d = "scenes/ship_hold/"
    c_casks = next(c for c in ch if "tong" in c["text"])
    c_food = next(c for c in ch if "makanan" in c["text"].lower())
    dur = sc["duration"]
    pool = img("lantern_pool", "light", d + "light_pool.png", (HOLD["casks"][0] / W, HOLD["casks"][1] / H), 0.78, depth=0.6,
               name="Cahaya lentera (mengikuti narasi)", blend="screen")
    pool["keyframes"] = [kf("opacity", 0.0, 0.95, 0.0, c_casks["start"] + 0.2, "easeOutCubic"),
                         kf("position", [HOLD["casks"][0] / W, HOLD["casks"][1] / H], [HOLD["provisions"][0] / W, HOLD["provisions"][1] / H],
                            c_food["start"] - 0.25, c_food["start"] + 0.6, "easeInOutCubic")]
    pool["opacity"] = 0.0
    pool["motions"] = [{"type": "oscillate", "preset": "lantern_flicker", "start": 0.0, "intensity": 0.5,
                        "channels": [{"prop": "opacity", "amp": 0.05, "period": 0.9, "phase": 0.0, "lag": 0.0}], "ramp": 0.5}]
    dust = img("dust", "atmosphere", "placeholder/dust_particles.png", (0.5, 0.5), 2.0, depth=0.5, opacity=0.35)
    dust["motions"] = [{"type": "drift", "preset": "atmospheric_drift", "start": 0.0, "intensity": 0.6,
                        "channels": [{"prop": "offset_x", "velocity": 0.004}], "ramp": 0}]
    t1 = text("lbl_casks", "1.701 tong alkohol", 0.27, 0.535, 0.038, color="#ffd9a0", name="Label tong")
    t2 = text("lbl_food", "Makanan & air · ±6 bulan", 0.73, 0.515, 0.034, color="#ffd9a0", name="Label persediaan")
    fade_in(t1, c_casks["start"] + 0.5, dy=0.006)
    fade_in(t2, c_food["start"] + 0.4, dy=0.006)
    sc["layers"] = [img("hold", "background", d + "hold.png", (0.5, 0.5), 1.0, depth=0.5, name="Palka kapal kayu"),
                    pool, dust, img("k_vignette", "overlay", "placeholder/vignette.png", (0.5, 0.5), 1.0, depth=0.0,
                                    blend="multiply", opacity=0.7), t1, t2]
    manual_camera(sc, [kf("zoom", 1.0, 1.06, 0.2, dur - 0.2, "easeInOutCubic"),
                       kf("center", [0.47, 0.5], [0.53, 0.5], c_food["start"] - 0.3, dur - 0.2, "easeInOutCubic")])
    sc["background"] = {"dict_id": None, "kit": None, "description": "Palka kapal kayu: rusuk lambung, balok rendah, bukaan palka, tong terikat"}
    sc["staging"].update({"focal_point": "lantern_pool", "visual_question": "Apa yang masih ada di palka?"})


def dusk_side(sc):
    """Swap the side-view set to its dusk version and add the lantern spill."""
    for l in sc["layers"]:
        a = l.get("asset") or ""
        if a.startswith("scenes/ship_side/"):
            l["asset"] = a.replace("scenes/ship_side/", "scenes/ship_side_dusk/")
        elif a in ("scenes/objects/discovery_boat.png", "scenes/objects/lifeboat_cradle_empty.png"):
            l["asset"] = "scenes/ship_side_dusk/" + os.path.basename(a)
        if l["id"] in ("k_mist_far", "k_dust_far"):
            l["opacity"] = min(l.get("opacity", 1.0), 0.3)
        if l.get("type") == "rig" and not l["skin"].endswith("_dusk"):
            l["skin"] += "_dusk"
    glow = img("lantern_glow", "light", "scenes/ship_side_dusk/lantern_glow.png", (0.5, 0.5), 1.0, depth=0.0,
               name="Lentera hangat (kanan, dari kabin)")
    glow["motions"] = [{"type": "oscillate", "preset": "lantern_flicker", "start": 0.0, "intensity": 0.5,
                        "channels": [{"prop": "opacity", "amp": 0.06, "period": 0.8, "phase": 0.0, "lag": 0.0}], "ramp": 0.3}]
    before_vignette(sc, [glow])
    sc["grade"] = {"saturation": 1.0, "tint": None, "tint_opacity": 0.0}


LINE_ANCHOR = [0.03, CAP + 0.004]
LINE_TAIL = [0.21, 0.815]


def on_line(u):
    return [LINE_ANCHOR[0] + (LINE_TAIL[0] - LINE_ANCHOR[0]) * u, LINE_ANCHOR[1] + (LINE_TAIL[1] - LINE_ANCHOR[1]) * u]


def s04a(p):
    sc = cut.shot_side(p)
    dur = cut.SHOT1
    crew = scene_ops.add_extra(sc, "sailor", "crew", position=[0.13, DECK], scale=1.2, facing=-1, layer_id="extra_crew",
                               name="Awak Dei Gratia (figuran) menahan tali")
    crew["start_pose"] = {"feet": {"L": [0.10, DECK], "R": [0.16, DECK]}}
    scene_ops.add_line(sc, LINE_ANCHOR, LINE_TAIL, layer_id="crew_line", before="char_mate", name="Tali perahu Dei Gratia")
    scene_ops.add_action(sc, "extra_crew", "hold_line", 0.0, dur, {"grip": [on_line(0.40), on_line(0.30)], "lean": 14.0,
                                                                  "tug": {"period": 1.3, "amp": 3.5}})
    for lid in ("crew_line", "extra_crew"):
        move_before(sc, lid, "char_mate")
    dusk_side(sc)
    sc["staging"]["secondary_motion"] = "figuran awak Dei Gratia menahan tali di pagar kiri, menyentak pelan"
    sc["dictionary_refs"] += ["FIGURAN_RIG_SAILOR_001", "FIGURAN_SKIN_CREW_002", "FIGURAN_ACTION_HOLD_LINE_004"]
    compile_scene(sc)
    return sc


def s04b(p):
    sc = cut.shot_3q(p)
    for l in sc["layers"]:
        l["asset"] = l["asset"].replace("scenes/mary_celeste_3q/", "scenes/mary_celeste_3q_dusk/")
    glow = img("q_lantern_glow", "light", "scenes/mary_celeste_3q_dusk/lantern_glow.png", (0.5, 0.5), 1.0, depth=1.0,
               name="Lentera hangat (kanan, dari kabin)")
    glow["motions"] = [{"type": "oscillate", "preset": "lantern_flicker", "start": 0.0, "intensity": 0.5,
                        "channels": [{"prop": "opacity", "amp": 0.06, "period": 0.8, "phase": 0.0, "lag": 0.0}], "ramp": 0.3}]
    sc["layers"].append(glow)
    sc["grade"] = {"saturation": 1.0, "tint": None, "tint_opacity": 0.0}
    return sc


def s05_myth(sc, ch):
    d = "scenes/mc_docs/"
    dur = sc["duration"]
    keep = [l for l in sc["layers"] if l["id"] in ("k_table", "k_shadow_drift", "k_dust_far", "k_vignette")]
    paper = img("newspaper", "evidence", d + "newspaper.png", (0.5, 0.48), 0.8, depth=0.6, rotation=-1.5,
                name="Koran ilustrasi (bukan arsip asli)")
    stamp = img("stamp", "overlay", d + "stamp_myth.png", (0.6, 0.4), 0.56, depth=0.6, name="Cap MITOS / FIKSI")
    c_q, c_fake, c_doyle = ch[0], ch[1], next(c for c in ch if "Doyle" in c["text"])
    ts = c_fake["start"] + 0.15
    stamp["opacity"] = 0.0
    stamp["keyframes"] = [kf("opacity", 0.0, 1.0, ts, ts + 0.12), kf("scale", 1.45, 1.0, ts, ts + 0.22, "easeOutQuad")]
    q = text("q", "Sarapan masih hangat?", 0.5, 0.075, 0.06, color="#ffe6b8", font="serif", name="Pertanyaan")
    fade_in(q, c_q["start"] + 0.05, 0.35, dy=0.01)
    s1 = text("src1", "Fiksi: A. Conan Doyle, “J. Habakuk Jephson's Statement”", 0.5, 0.64, 0.026, color="#3a2a1c",
              name="Sumber 1")
    s2 = text("src2", "Cornhill Magazine, Januari 1884 (terbit tanpa nama)", 0.5, 0.67, 0.026, color="#3a2a1c", name="Sumber 2")
    fade_in(s1, c_doyle["start"] + 0.2)
    fade_in(s2, c_doyle["start"] + 0.35)
    lab = text("lbl_illus", "ILUSTRASI · bukan arsip asli", 0.5, 0.125, 0.022, color="#c9b48c", tracking=0.05, name="Label ilustrasi")
    fade_in(lab, 0.2)
    sc["layers"] = keep[:-1] + [paper, stamp] + keep[-1:] + [q, lab, s1, s2]
    manual_camera(sc, [kf("zoom", 1.0, 1.06, 0.2, dur - 0.2, "easeInOutCubic"),
                       kf("center", [0.5, 0.5], [0.53, 0.5], 0.2, dur - 0.2, "easeInOutCubic")])
    sc["staging"].update({"focal_point": "stamp", "visual_question": "Benarkah sarapannya masih hangat?"})


def s07_log(sc, ch):
    d = "scenes/mc_docs/"
    dur = sc["duration"]
    meta = json.load(open(os.path.join(ROOT, "assets", "scenes", "mc_docs", "meta.json")))["logbook"]
    keep = [l for l in sc["layers"] if l["id"] in ("k_table", "k_shadow_drift", "k_dust_far", "k_lamp_glow", "k_dust", "k_vignette")]
    pw, py = 0.92, 0.45
    pw_px = pw * W
    ph_px = pw_px * meta["size"][1] / meta["size"][0]
    top = py * H - ph_px / 2
    r = meta["rows"]["25 Nov 1872"]
    row_y = (top + (r[1] + r[3]) / 2 * ph_px) / H
    page = img("logbook", "evidence", d + "logbook.png", (0.5, py), pw, depth=0.6, name="Buku log (rekonstruksi ilustrasi)")
    hl = img("log_highlight", "evidence", d + "log_highlight.png", (0.5, row_y), 0.84, depth=0.6, blend="multiply",
             name="Sorotan baris 25 Nov 1872")
    c_date = next(c for c in ch if "25 November" in c["text"])
    th = c_date["start"] + 0.15
    hl["opacity"] = 0.0
    hl["reveal"] = 0.0
    hl["keyframes"] = [kf("opacity", 0.0, 1.0, th, th + 0.15), kf("reveal", 0.0, 1.0, th, th + 0.5, "easeOutCubic")]
    t = text("lbl_last", "Catatan terakhir · 25 November 1872", 0.5, 0.10, 0.042, color="#ffe6b8", font="serif",
             name="Catatan terakhir")
    fade_in(t, c_date["start"] + 0.25, 0.4, dy=0.008)
    lab = text("lbl_illus", "Rekonstruksi ilustrasi · bukan halaman asli", 0.5, 0.86, 0.022, color="#c9b48c", name="Label rekonstruksi")
    fade_in(lab, 0.2)
    sc["layers"] = keep[:-1] + [page, hl] + keep[-1:] + [t, lab]
    zc = min(row_y, 0.5)
    manual_camera(sc, [kf("zoom", 1.0, 1.12, 0.2, dur - 0.1, "easeInOutCubic"),
                       kf("center", [0.5, 0.5], [0.5, max(0.5 / 1.12, zc)], 0.2, dur - 0.1, "easeInOutCubic")])
    sc["staging"].update({"focal_point": "log_highlight", "visual_question": "Apa yang terakhir ditulis?"})


PEOPLE_X = [0.10, 0.19, 0.27, 0.37, 0.47, 0.53, 0.62, 0.71, 0.80, 0.90]


def ending_set(p, sid, duration):
    sc = models.new_scene(1, narration="", validity="question", duration=duration, beat="ending")
    sc["id"] = sid
    scene_ops.apply_entry(sc, "BACKGROUND_SHIP_DECK_EMPTY_003")
    cr = next(l for l in sc["layers"] if l["id"] == "k_davits")
    cr.update({"name": "Dua penyangga sekoci kosong", "library_id": "lifeboat_cradle_empty"})
    dusk_side(sc)
    manual_camera(sc, breathing=False)
    sc["subtitles"].update({"auto": False, "chunks": []})
    lab = text("lbl_illus", "Ilustrasi simbolis", 0.5, 0.06, 0.022, color="#c9d3dc", tracking=0.05, name="Label ilustrasi")
    lab["opacity"] = 0.8
    sc["layers"].append(lab)
    sc["source_ids"] = ["src_gib", "src_begg"]
    return sc


def s08a(p):
    sc = ending_set(p, "sc_08a", 1.6)
    people = []
    for i, x in enumerate(PEOPLE_X):
        l = img("person_%d" % i, "character", "scenes/mc_docs/people_%d.png" % i, (x, DECK + 0.004), 220 / W * 1.25,
                anchor=(0.5, 334 / 340), depth=0.5, name="Siluet orang ke-%d (simbolis)" % (i + 1))
        l["motions"] = [{"type": "oscillate", "preset": "breathing", "start": 0.0, "intensity": 0.4,
                         "channels": [{"prop": "y", "amp": 0.0012, "period": 3.2 + 0.23 * i, "phase": 0.13 * i, "lag": 0.0}],
                         "ramp": 0.0}]
        people.append(l)
    rail = next(i for i, l in enumerate(sc["layers"]) if l["id"] == "k_rail")
    sc["layers"][rail:rail] = people
    sc["transition_out"] = {"type": "match_cut", "duration": 0.0}
    sc["staging"].update({"focal_point": "person_4", "visual_question": "Siapa saja yang ada di kapal?",
                          "note": "simbolis: 10 orang (kapten, istri, putri 2 th, 7 awak); tidak menggambarkan mereka lenyap, tenggelam, atau naik perahu"})
    sc["ambience"] = [{"sound_id": "ocean_calm_night", "volume": 0.2}]
    sc["sound_effects"] = [{"sound_id": "wood_creak_01", "start": 0.4, "volume": 0.3, "role": "secondary"}]
    sc["music"] = {"track_id": "ending_suspended", "volume": 0.14, "silence_drop": False}
    return sc


def s08b(p, old, ch, dur):
    sc = ending_set(p, "sc_08b", dur)
    for k in ("narration", "music", "ambience", "sound_effects", "source_ids", "validity", "image_prompt", "animation_prompt"):
        sc[k] = copy.deepcopy(old[k])
    sc["transition_in"] = {"type": "match_cut", "duration": 0.0}
    for a in sc["ambience"]:   # the drone sits in the voice's range: keep it low under the closing lines
        a["volume"] = 0.05
    c1 = ch[0]
    t = text("lbl_none", "Tak satu pun ditemukan.", 0.5, 0.25, 0.05, color="#efe6d2", font="serif", name="Tak satu pun ditemukan")
    fade_in(t, max(0.3, c1["end"] - 0.55), 0.5, dy=0.008)
    sc["layers"].append(t)
    manual_camera(sc, [kf("zoom", 1.0, 1.05, 0.6, dur - 0.1, "easeInOutSine")], breathing=False)
    sc["staging"].update({"focal_point": "k_davits", "visual_question": "Ke mana mereka pergi?"})
    return sc


# ------------------------------------------------------------------------------------------------ AI collage inserts
COLLAGE = os.path.join(ROOT, "assets", "scenes", "collage")


def collage(sc, name, t_in, t_out, move="zoom_in", **kw):
    """AI collage card (mha.ai_images) over the scene; skipped until the image exists."""
    if not os.path.exists(os.path.join(ROOT, "assets", "scenes", "collage", name + "_card.png")):
        return None
    return scene_ops.add_ai_card(sc, name, t_in, t_out, move, **kw)


def add_collages(scenes):
    S = {x["id"]: x for x in scenes}
    ch = lambda sid: S[sid]["subtitles"]["chunks"]  # noqa: E731
    c = ch("sc_01")
    collage(S["sc_01"], "discovery", c[1]["start"] - 0.1, c[2]["start"] + 0.35, "zoom_in", width=0.74, y=0.48)
    c = ch("sc_06")
    collage(S["sc_06"], "opening", 0.15, c[2]["start"] + 0.3, "pan_right")
    c = ch("sc_07")
    d = next(x for x in c if "25 November" in x["text"])
    collage(S["sc_07"], "logbook", 0.1, d["start"] + 0.1, "pan_up")
    # "ending" is not used: the generated deck shows a boat still aboard, but the yawl was missing
    if os.path.exists(os.path.join(COLLAGE, "thumbnail.png")):
        scene_ops.add_thumbnail(S["sc_01"], "thumbnail", THUMB_CTA, THUMB)


# ------------------------------------------------------------------------------------------------ audio
def spoken(t):
    for pat, rep in SPOKEN:
        t = re.sub(pat, rep, t)
    return t


def tts(text_, path):
    subprocess.run(["espeak-ng", "-v", VOICE, "-s", str(SPEED), "-w", path, spoken(text_)], check=True)
    with wave.open(path) as w:
        sr, raw = w.getframerate(), w.readframes(w.getnframes())
    x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    if sr != SR:
        x = np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x).astype(np.float32)
    nz = np.where(np.abs(x) > 0.01)[0]
    x = x[max(0, nz[0] - 100): nz[-1] + 200] if len(nz) else x
    return x / max(1e-6, np.abs(x).max()) * 0.8


def voice_scene(narr, tmp, sid):
    """TTS per subtitle chunk, laid end to end. Returns (audio, chunks relative to the audio start)."""
    phrases = CHUNKS.get(sid) or split_phrases(narr)
    assert " ".join(phrases) == narr, sid
    parts, chunks, t = [], [], 0.0
    for i, ph in enumerate(phrases):
        x = tts(ph, os.path.join(tmp, "%s_%02d.wav" % (sid, i)))
        chunks.append({"text": ph, "start": round(t, 3), "end": round(t + len(x) / SR, 3)})
        parts.append(x)
        t += len(x) / SR
        if i < len(phrases) - 1:
            g = GAP_SENT if re.search(r"[.!?…]$", ph) else GAP_IN
            parts.append(np.zeros(int(g * SR), np.float32))
            t += g
    return np.concatenate(parts), chunks


def build():
    library.clear_cache()
    src = store.load(BASE)
    p = copy.deepcopy(src)
    p["id"] = PID
    p["title"] = "Mary Celeste (rough cut v2, tujuh catatan)"
    old = {s["id"]: s for s in src["scenes"]}
    tmp = tempfile.mkdtemp(prefix="mha_vo2_")
    narr = {sid: old[sid]["narration"] for sid in ("sc_01", "sc_02", "sc_03", "sc_04b", "sc_06", "sc_07", "sc_08")}
    narr["sc_05"] = NARR_MYTH
    voice = {sid: voice_scene(n, tmp, sid) for sid, n in narr.items()}
    words = sum(len(n.split()) for n in narr.values())
    wps = round(words / sum(len(v[0]) / SR for v in voice.values()), 2)

    def timing(sid, lead=LEAD, minimum=0.0):
        x, ch = voice[sid]
        sp = len(x) / SR
        dur = max(lead + sp + TAIL, len(narr[sid].split()) / wps - 0.25, minimum)
        chunks = [{"text": c["text"], "start": round(c["start"] + lead, 3), "end": round(c["end"] + lead, 3)} for c in ch]
        return round(dur, 3), chunks, lead

    scenes, placed = [], {}

    def take(sid_old, sid_new=None, lead=LEAD, minimum=0.0):
        sc = copy.deepcopy(old[sid_old])
        sc["id"] = sid_new or sid_old
        key = "sc_08" if sc["id"] == "sc_08b" else sc["id"]
        sc["narration"] = narr[key]
        dur, ch, ld = timing(key, lead, minimum)
        sc["duration"] = dur
        sc["subtitles"].update({"auto": False, "chunks": ch})
        placed[sc["id"]] = (ld, voice[key][0])
        return sc, ch

    sc, ch = take("sc_01", lead=LEAD + THUMB)
    s01(sc)
    scenes.append(sc)
    sc, ch = take("sc_02")
    s02_map(sc, ch)
    scenes.append(sc)
    sc, ch = take("sc_03")
    s03_hold(sc, ch)
    scenes.append(sc)
    a = s04a(p)
    a.update({"id": "sc_04a", "narration": "", "ambience": [{"sound_id": "ocean_hull_lap", "volume": 0.2}],
              "sound_effects": [{"sound_id": "footsteps_wood", "start": 0.0, "volume": 0.35, "role": "primary"}],
              "music": {"track_id": None, "volume": 0.3}})
    scenes.append(a)
    b = s04b(p)
    dur, ch, ld = timing("sc_04b", REACT_HOLD, cut.SHOT2)
    for k in b["camera"]["keyframes"]:
        k["end"] = round(dur - 0.2, 3)
    b.update({"id": "sc_04b", "narration": narr["sc_04b"], "duration": dur,
              "ambience": [{"sound_id": "ocean_hull_lap", "volume": 0.2}],
              "sound_effects": [{"sound_id": "wood_creak_01", "start": 0.2, "volume": 0.3, "role": "secondary"}],
              "music": old["sc_04b"].get("music"), "source_ids": old["sc_04b"].get("source_ids", [])})
    b["subtitles"].update({"auto": False, "chunks": ch})
    placed["sc_04b"] = (ld, voice["sc_04b"][0])
    scenes.append(b)
    sc, ch = take("sc_05")
    s05_myth(sc, ch)
    scenes.append(sc)
    sc, ch = take("sc_06")
    scenes.append(sc)
    sc, ch = take("sc_07")
    s07_log(sc, ch)
    scenes.append(sc)
    scenes.append(s08a(p))
    dur, ch, ld = timing("sc_08")
    e = s08b(p, old["sc_08"], ch, dur)
    e["narration"] = narr["sc_08"]
    e["subtitles"].update({"auto": False, "chunks": ch})
    placed["sc_08b"] = (ld, voice["sc_08"][0])
    scenes.append(e)
    add_collages(scenes)
    for s in scenes:
        if s["id"] not in ("sc_04a", "sc_04b"):
            compile_scene(s)
        tame_sfx(s)
    p["scenes"] = scenes
    total = models.retime(p)
    vo = np.zeros(int(np.ceil(total * SR)) + SR, np.float32)
    for s in scenes:
        if s["id"] in placed:
            ld, x = placed[s["id"]]
            i = int(round((s["start_time"] + ld) * SR))
            vo[i:i + len(x)] += x
    vo = vo[:int(np.ceil(total * SR))]
    rel = os.path.join("projects", PID, "narasi.wav")
    os.makedirs(os.path.join(ROOT, "projects", PID), exist_ok=True)
    with wave.open(os.path.join(ROOT, rel), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(vo, -1, 1) * 32767).astype(np.int16).tobytes())
    p["settings"].update({"target_duration": 60.0, "duration_tolerance": 5.0, "words_per_second": wps})
    p["audio"]["narration"] = {"file": rel, "volume": 1.3, "voice": "espeak-ng %s, %d wpm (sintetis, sementara)" % (VOICE, SPEED),
                               "locked": True, "note": "satu WAV untuk preview, SRT dan MP4; timestamp dari WAV ini"}
    return p, total


def tame_sfx(sc, under=0.06):
    """Narration first: an effect that would land on a spoken chunk is pulled down to a bed level, or moved into
    the lead-in when it is the scene's opening hit; music and ambience sit lower under the synthetic voice."""
    ch = sc["subtitles"].get("chunks", [])
    if sc.get("music"):
        sc["music"]["volume"] = min(sc["music"].get("volume", 0.3), 0.2)
    for a in sc.get("ambience", []):
        a["volume"] = min(a.get("volume", 0.2), 0.12)
    lib = library.sound_library()["sounds"]
    for x in sc.get("sound_effects", []):
        if x.get("role") == "primary" and x["start"] < 0.5 and ch:
            x["start"] = 0.0   # the opening hit goes in the lead-in, before the first word
        end = x["start"] + float(lib.get(x["sound_id"], {}).get("duration", 2.0))
        if any(c["start"] - 0.1 <= end and x["start"] <= c["end"] for c in ch):
            x["volume"] = min(x["volume"], under if x["start"] > 0.05 else 0.14)


def srt(p, path):
    def ts(t):
        ms = int(round(t * 1000))
        return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
    n, out = 0, []
    for s in p["scenes"]:
        for c in s["subtitles"]["chunks"]:
            n += 1
            out.append("%d\n%s --> %s\n%s\n" % (n, ts(s["start_time"] + c["start"]), ts(s["start_time"] + c["end"]), c["text"]))
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))
    return n


def verify(p):
    """Detect speech segments in the final WAV and match them to the subtitle chunks (absolute times)."""
    with wave.open(os.path.join(ROOT, p["audio"]["narration"]["file"])) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    hop = int(0.01 * SR)
    env = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2)) for i in range(0, len(x) - hop, hop)])
    on = env > 0.015
    chunks = [(s["start_time"] + c["start"], s["start_time"] + c["end"], c["text"]) for s in p["scenes"] for c in s["subtitles"]["chunks"]]
    rows, worst = [], 0.0
    for k, (a, b, t) in enumerate(chunks):
        # speech frames in the chunk's own window (a little either side, never into the neighbours)
        lo = max(a - 0.05, chunks[k - 1][1] + 0.1 if k else 0.0)
        hi = min(b + 0.15, chunks[k + 1][0] if k + 1 < len(chunks) else len(on) * 0.01)
        idx = [i for i in range(int(lo * 100), min(len(on), int(hi * 100))) if on[i]]
        s0, s1 = (idx[0] * 0.01, (idx[-1] + 1) * 0.01) if idx else (None, None)
        e0 = abs(s0 - a) if idx else 9.9
        e1 = abs(s1 - b) if idx else 9.9
        worst = max(worst, e0, e1)
        rows.append({"text": t, "start": round(a, 3), "end": round(b, 3), "speech_start": s0 and round(s0, 2),
                     "speech_end": s1 and round(s1, 2), "err_start": round(e0, 3), "err_end": round(e1, 3)})
    segs = chunks
    return {"chunks": len(chunks), "speech_segments": len(segs), "max_error_s": round(worst, 3), "rows": rows}


if __name__ == "__main__":
    pr, T = build()
    store.save(pr)
    d = os.path.join(ROOT, "projects", PID)
    n = srt(pr, os.path.join(d, "subtitle.srt"))
    v = verify(pr)
    with open(os.path.join(d, "sync_report.json"), "w", encoding="utf-8") as fh:
        json.dump(v, fh, indent=1, ensure_ascii=False)
    for s in pr["scenes"]:
        print("%-6s %5.2f-%5.2f  %s" % (s["id"], s["start_time"], s["end_time"], s.get("narration", "")[:60]))
    print("total %.2f s, wps %.2f, srt %d, sync max err %.3f s" % (T, pr["settings"]["words_per_second"], n, v["max_error_s"]))
