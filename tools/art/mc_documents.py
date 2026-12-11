"""Readable documents and symbolic figures for the Mary Celeste rough cut v2.

  assets/scenes/mc_docs/newspaper.png    illustrated newspaper page (readable text, clearly marked as illustration,
                                         invented masthead; no real paper is named or quoted)
  assets/scenes/mc_docs/stamp_myth.png   red rubber stamp "MITOS / FIKSI"
  assets/scenes/mc_docs/logbook.png      close-up of a log page, reconstructed: only the two documented entries
                                         (left New York 7 Nov 1872; Santa Maria, Azores, in sight 25 Nov 1872),
                                         then nothing. No ruled filler lines.
  assets/scenes/mc_docs/log_highlight.png  warm marker band laid over the 25 Nov row
  assets/scenes/mc_docs/people_<i>.png   ten silhouettes (captain, wife, small daughter, seven crew), side view,
                                         dark with a warm lantern rim; pivot = feet centre
Facts (checked 2026-11-30): 10 aboard (Capt. Benjamin Briggs, his wife Sarah, daughter Sophia aged 2, 7 crew);
last log entry 25 Nov 1872 near Santa Maria. The time of that entry differs between sources, so none is shown.
Run: python3 tools/art/mc_documents.py
"""
import json
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from cartoon_kit import smooth

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "scenes", "mc_docs")
SERIF = "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"
SERIF_B = "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"
SERIF_I = "/usr/share/fonts/truetype/liberation/LiberationSerif-Italic.ttf"
SANS_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
INK = (34, 22, 16, 255)
PAPER = (226, 214, 184, 255)


def F(path, size):
    return ImageFont.truetype(path, size)


def paper(w, h, base=PAPER, seed=3):
    im = Image.new("RGBA", (w, h), base)
    import random
    r = random.Random(seed)
    d = ImageDraw.Draw(im)
    for _ in range(1400):  # fibres and foxing
        x, y = r.randrange(w), r.randrange(h)
        c = r.randrange(-18, 8)
        d.point((x, y), fill=tuple(max(0, min(255, v + c)) for v in base[:3]) + (255,))
    spots = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(spots)
    for _ in range(10):
        x, y, s = r.randrange(w), r.randrange(h), r.randrange(10, 40)
        sd.ellipse([x - s, y - s, x + s, y + s], fill=(170, 140, 90, 28))
    im = Image.alpha_composite(im, spots.filter(ImageFilter.GaussianBlur(6))).filter(ImageFilter.GaussianBlur(0.6))
    edge = Image.new("L", (w, h), 0)
    ImageDraw.Draw(edge).rectangle([0, 0, w - 1, h - 1], outline=255, width=26)
    edge = edge.filter(ImageFilter.GaussianBlur(22))
    dark = Image.new("RGBA", (w, h), (150, 118, 70, 255))
    return Image.composite(dark, im, edge.point(lambda v: v * 0.55))


def wrap(d, text, font, width):
    words, lines, cur = text.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=font) > width and cur:
            lines.append(cur)
            cur = wd
        else:
            cur = t
    return lines + ([cur] if cur else [])


def newspaper():
    w, h = 960, 1300
    im = paper(w, h, (222, 211, 182, 255), seed=11)
    d = ImageDraw.Draw(im)
    ink = (40, 32, 26, 255)
    d.text((w / 2, 92), "THE HARBOUR CHRONICLE", font=F(SERIF_B, 58), fill=ink, anchor="mm")
    d.line([(60, 140), (w - 60, 140)], fill=ink, width=3)
    d.text((w / 2, 162), "ILUSTRASI  ·  bukan arsip asli  ·  nama koran rekaan", font=F(SERIF_I, 24), fill=(120, 40, 30, 255), anchor="mm")
    d.line([(60, 184), (w - 60, 184)], fill=ink, width=2)
    d.text((w / 2, 250), "A SHIP FOUND DESERTED", font=F(SERIF_B, 62), fill=ink, anchor="mm")
    d.text((w / 2, 316), "Not a soul aboard the brigantine", font=F(SERIF_I, 38), fill=ink, anchor="mm")
    body = F(SERIF, 30)
    col_w = (w - 60 * 2 - 40) / 2
    left = ("The brigantine was met far out in the Atlantic, her sails partly set and not one person to be found "
            "on board. The boarding party searched from the deck to the hold.")
    right = ("So the story is told: breakfast still warm upon the table, the tea not yet cold in the cups, "
             "as though the people had stepped away a moment before.")
    y0 = 380
    for i, txt in enumerate((left, right)):
        x = 60 + i * (col_w + 40)
        y = y0
        for ln in wrap(d, txt, body, col_w):
            d.text((x, y), ln, font=body, fill=ink)
            y += 40
    d.line([(w / 2, y0), (w / 2, y0 + 330)], fill=ink, width=1)
    # the line the scene points at
    box = (60 + col_w + 40 - 12, y0 - 10, w - 48, y0 + 290)
    return im, {"myth_box": [round(v / w, 4) if i % 2 == 0 else round(v / h, 4) for i, v in enumerate(box)], "size": [w, h]}


def stamp():
    w, h = 760, 240
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    red = (196, 44, 34, 235)
    d.rounded_rectangle([10, 10, w - 10, h - 10], radius=18, outline=red, width=12)
    d.rounded_rectangle([30, 30, w - 30, h - 30], radius=10, outline=red, width=4)
    d.text((w / 2, h / 2), "MITOS / FIKSI", font=F(SANS_B, 72), fill=red, anchor="mm")
    # worn ink: knock holes out of it
    import random
    r = random.Random(7)
    a = im.split()[3]
    ad = ImageDraw.Draw(a)
    for _ in range(260):
        x, y, s = r.randrange(w), r.randrange(h), r.random() * 5 + 1
        ad.ellipse([x - s, y - s, x + s, y + s], fill=0)
    im.putalpha(a)
    return im.rotate(-8, expand=True, resample=Image.BICUBIC)


LOG_ROWS = [("7 Nov 1872", "Berangkat dari New York, tujuan Genoa."),
            ("25 Nov 1872", "Pulau Santa Maria (Azores) terlihat."),
            ("", "— tidak ada catatan sesudahnya —")]


def logbook():
    w, h = 1000, 1240
    im = paper(w, h, (219, 205, 170, 255), seed=25)
    d = ImageDraw.Draw(im)
    ink = (52, 40, 34, 255)
    d.text((w / 2, 80), "BUKU LOG", font=F(SERIF_B, 58), fill=ink, anchor="mm")
    d.text((w / 2, 136), "Rekonstruksi ilustrasi · bukan halaman asli", font=F(SERIF_I, 28), fill=(120, 40, 30, 255), anchor="mm")
    d.line([(70, 176), (w - 70, 176)], fill=ink, width=3)
    d.text((80, 212), "Tanggal", font=F(SERIF_B, 32), fill=ink, anchor="lm")
    d.text((330, 212), "Catatan", font=F(SERIF_B, 32), fill=ink, anchor="lm")
    d.line([(70, 240), (w - 70, 240)], fill=ink, width=2)
    d.line([(305, 186), (305, 760)], fill=ink, width=2)
    rows = {}
    y = 320
    hand = F(SERIF_I, 40)
    for date, txt in LOG_ROWS:
        if date:
            d.text((84, y), date, font=hand, fill=ink, anchor="lm")
        lines = wrap(d, txt, hand, w - 330 - 80)
        yy = y
        for ln in lines:
            d.text((330, yy), ln, font=hand, fill=ink if date else (110, 96, 80, 255), anchor="lm")
            yy += 52
        rows[date or "end"] = [70, y - 40, w - 70, yy - 52 + 40]
        y = yy + 90
    return im, {"rows": {k: [round(v[0] / w, 4), round(v[1] / h, 4), round(v[2] / w, 4), round(v[3] / h, 4)] for k, v in rows.items()},
                "size": [w, h]}


def highlight(w=860, h=120):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([12, 14, w - 12, h - 14], radius=24, fill=150)
    m = m.filter(ImageFilter.GaussianBlur(6))
    col = Image.new("RGBA", (w, h), (255, 196, 90, 255))
    col.putalpha(m)
    return col


# --- ten silhouettes: (kind, height px, facing) -------------------------------------------------------------
PEOPLE = [("crew_cap", 300, 1), ("crew_beanie", 292, 1), ("crew_cap", 306, -1), ("captain", 318, 1),
          ("woman", 284, 1), ("child", 290, 1), ("crew_beanie", 296, -1), ("crew_bare", 302, 1),
          ("crew_cap", 298, -1), ("crew_beanie", 304, 1)]
SIL = (24, 28, 40, 255)
RIM = (255, 176, 96, 255)


def person(kind, hpx, facing):
    w, h = 220, 340
    S = 3
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    k = hpx / 300.0
    cx, base = w / 2, h - 6

    def P(x, y):  # x right, y up from the feet, in "300 px person" units
        return ((cx + x * k * facing) * S, (base - y * k) * S)

    def poly(pts):
        d.polygon([P(*p) for p in pts], fill=SIL)

    def circ(x, y, r):
        (a, b) = P(x, y)
        d.ellipse([a - r * k * S, b - r * k * S, a + r * k * S, b + r * k * S], fill=SIL)

    def spoly(pts):
        d.polygon([P(*p) for p in smooth(pts, closed=True, n=8)], fill=SIL)

    if kind == "woman":
        spoly([(-50, 0), (50, 0), (50, 0), (30, 90), (18, 165), (22, 205), (14, 236), (-14, 236), (-24, 205), (-22, 165),
               (-34, 90), (-50, 0)])                                                     # long dress, fitted waist
        poly([(-7, 230), (7, 230), (6, 246), (-6, 246)])                                 # neck
        circ(1, 262, 20)
        spoly([(-14, 284), (12, 286), (24, 270), (20, 252), (8, 262), (-16, 266)])       # hair up
        spoly([(14, 228), (28, 190), (30, 150), (22, 150), (18, 188), (6, 222)])         # arm down toward the child
    elif kind == "child":
        spoly([(-24, 0), (24, 0), (24, 0), (18, 70), (14, 112), (-14, 112), (-18, 70), (-24, 0)])  # small dress
        poly([(-5, 108), (5, 108), (5, 120), (-5, 120)])
        circ(1, 140, 26)                                                                 # big head of a two-year-old
        spoly([(-20, 160), (14, 166), (26, 148), (16, 140), (-22, 150)])
    else:
        coat = kind == "captain"
        poly([(2, 0), (26, 0), (18, 138), (-2, 138)])                                    # front leg
        poly([(-24, 0), (-4, 0), (6, 138), (-16, 138)])                                  # back leg
        poly([(-2, 0), (34, 0), (32, 11), (0, 13)])                                      # boots
        poly([(-26, 0), (4, 0), (2, 12), (-26, 11)])
        hem = 105 if coat else 128
        spoly([(-30, hem), (30, hem), (30, hem), (28, 200), (34, 238), (16, 252), (-16, 252), (-32, 238), (-28, 200), (-30, hem)])
        poly([(-7, 248), (8, 248), (7, 258), (-6, 258)])                                 # neck
        spoly([(28, 238), (40, 196), (36, 140), (26, 140), (26, 194), (18, 230)])        # arm
        circ(3, 272, 20)
        if kind in ("crew_cap", "captain"):
            spoly([(-20, 283), (20, 283), (20, 283), (38, 286), (22, 293), (14, 300), (-18, 298), (-20, 283)])
        elif kind == "crew_beanie":
            spoly([(-21, 278), (23, 278), (23, 278), (16, 302), (-14, 302), (-21, 278)])
    al = im.split()[3]
    rim = Image.new("L", al.size, 0)
    shift = (4 * S) * facing
    from PIL import ImageChops
    rim = ImageChops.subtract(al, ImageChops.offset(al, -shift, 3 * S))  # edge toward the lantern (screen right)
    rim = rim.filter(ImageFilter.GaussianBlur(1.2 * S)).point(lambda v: int(v * 0.8))
    lay = Image.new("RGBA", al.size, RIM[:3] + (0,))
    lay.putalpha(ImageChops.multiply(rim, al))
    im = Image.alpha_composite(im, lay)
    return im.resize((w, h), Image.LANCZOS)


def save(im, name):
    os.makedirs(OUT, exist_ok=True)
    im.save(os.path.join(OUT, name), optimize=True)


def main():
    meta = {}
    im, meta["newspaper"] = newspaper()
    save(im, "newspaper.png")
    save(stamp(), "stamp_myth.png")
    im, meta["logbook"] = logbook()
    save(im, "logbook.png")
    save(highlight(), "log_highlight.png")
    for i, (kind, hp, f) in enumerate(PEOPLE):
        save(person(kind, hp, f), "people_%d.png" % i)
    with open(os.path.join(OUT, "meta.json"), "w") as fh:
        json.dump(meta, fh, indent=1)
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
