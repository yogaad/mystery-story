"""Props for the figuran (extras) examples, in the cartoon line style of cartoon_kit:

  assets/props/lantern_hand.png   storm lantern carried by its bail; pivot at the top of the bail (it hangs)
  assets/props/line_taut.png      a straight length of rope, drawn horizontally; a scene stretches and rotates it
                                  between two points (scene_ops.add_line)

Run: python3 tools/art/props_extras.py
"""
import os

from cartoon_kit import INK, Pen, rgb

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "assets", "props")

# lantern metrics, used by the dictionary entry (pivot = top of the bail, width in frame widths at scale 1)
LANTERN_PX = (120, 210)
LANTERN_PIVOT = [0.5, 0.04]
LANTERN_WIDTH = 0.042
LINE_PX = (1600, 12)


def lantern():
    w, h = LANTERN_PX
    pen = Pen(w, h)
    brass, brass_d, brass_l = rgb("#b8873a"), rgb("#7d5a22"), rgb("#e5bd6b")
    glass, glow = rgb("#ffd98a"), rgb("#fff3c9")
    pen.stroke([(38, 40), (40, 14), (60, 8), (80, 14), (82, 40)], 6, 5, color=INK, taper_both=False)  # bail
    pen.stroke([(38, 40), (40, 14), (60, 8), (80, 14), (82, 40)], 3, 2.5, color=brass_d, taper_both=False)
    pen.shape([(36, 44), (84, 44), (92, 60), (28, 60)], brass, brass_d, brass_l, sd=(-4, 3), ld=(2, -2), ink=(1.6, 3.5),
              smooth_pts=False)  # hood
    pen.shape([(34, 60), (86, 60), (92, 150), (28, 150)], glass, rgb("#e6ac55"), glow, sd=(-8, 0), ld=(4, 0), ink=(1.6, 3.6))
    pen.ellipse(60, 110, 9, 16, rgb("#fffbe8"))  # flame
    for x in (40, 60, 80):
        pen.stroke([(x, 62), (x + (x - 60) * 0.1, 148)], 3.2, 2.6, color=brass_d, smooth_pts=False, taper_both=False)  # guards
    pen.shape([(24, 150), (96, 150), (98, 172), (22, 172)], brass, brass_d, brass_l, sd=(-5, 3), ld=(2, -2), ink=(1.8, 4),
              smooth_pts=False)  # fount
    pen.shape([(30, 172), (90, 172), (84, 184), (36, 184)], brass_d, None, None, ink=(1.5, 3), smooth_pts=False)
    im = pen.out()
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "lantern_hand.png")
    im.save(p, optimize=True)
    return p


def line_taut():
    # fixed thickness: a scene shows only the first part of it (layer.reveal), so the rope never gets thicker
    # or thinner with its length (LINE_PX at frame width 1080)
    w, h = LINE_PX
    pen = Pen(w, h)
    rope, rope_d, rope_l = rgb("#c9ad78"), rgb("#8f7448"), rgb("#ead3a1")
    pen.shape([(0, 2), (w, 2), (w, h - 2), (0, h - 2)], rope, rope_d, rope_l, sd=(0, 2), ld=(0, -1), ink=(1.2, 2.0), smooth_pts=False)
    for x in range(-6, w, 9):  # lay of the strands
        pen.stroke([(x, h - 3), (x + 7, 3)], 1.6, 1.1, color=rope_d, smooth_pts=False)
    im = pen.out()
    p = os.path.join(OUT, "line_taut.png")
    im.save(p, optimize=True)
    return p


if __name__ == "__main__":
    print(lantern(), line_taut())
