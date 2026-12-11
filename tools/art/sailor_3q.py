"""The mate of the boarding party in a one-off three-quarter pose: he has just stopped, leans toward the
two empty chocks, reaches toward them with his open left hand, eyes wide. Drawn in frame pixels
(1080x1920) to sit on the 3/4 deck of tools/art/mary_celeste_3q.py; saved as its own transparent PNG.

Colours follow the side-view mate skin (navy peacoat, red scarf, brown trousers, black boots) so both
versions read as the same man.
"""
from PIL import Image

from cartoon_kit import INK, Pen, rgb

C = dict(coat=rgb("#28345a"), coat_d=rgb("#18203b"), coat_l=rgb("#4d62a0"),
         vest=rgb("#5a3a25"), vest_d=rgb("#3e2717"), shirt=rgb("#efe3c8"),
         trou=rgb("#5c3b28"), trou_d=rgb("#3d2618"), trou_l=rgb("#83583b"),
         boot=rgb("#1f1816"), boot_l=rgb("#56463d"),
         skin=rgb("#eaaf88"), skin_d=rgb("#c3805f"), skin_l=rgb("#f9d2b2"),
         hair=rgb("#3a2316"), hair_l=rgb("#5e3a24"),
         cap=rgb("#1b1f33"), cap_l=rgb("#454e78"),
         scarf=rgb("#cf342b"), scarf_d=rgb("#8f1f1a"), scarf_l=rgb("#f0645a"),
         button=rgb("#e0b453"))

BOX = (40, 480, 680, 1480)  # canvas bounds in frame px
HIP = 1150   # frame y of the hips: everything above bends toward the chocks
LEAN = 0.13  # px of sideways shift per px above the hips


def lean(im, hip, k):
    """Bend the upper body toward the chocks: rows above the hips shift right in proportion to height."""
    import numpy as np
    a = np.asarray(im).copy()
    out = np.zeros_like(a)
    h, w = a.shape[:2]
    for y in range(h):
        dx = int(round(k * max(0, hip - y)))
        out[y, dx:] = a[y, :w - dx] if dx else a[y]
    return Image.fromarray(out, "RGBA")


def sailor(path):
    x0, y0, x1, y1 = BOX
    pen = Pen(x1 - x0, y1 - y0, x0, y0)
    S = dict(sd=(-14, 10), ld=(5, -5))
    # ---- back (near) arm, held back and tense
    pen.shape([(214, 742), (250, 760), (238, 840), (214, 905), (196, 975), (168, 985), (172, 900), (186, 820)],
              C["coat"], C["coat_d"], C["coat_l"], **S)
    pen.shape([(170, 968), (198, 972), (204, 1000), (196, 1040), (178, 1060), (160, 1048), (154, 1010), (158, 984)],
              C["skin"], C["skin_d"], C["skin_l"], sd=(-6, 5), ld=(3, -3), ink=(2, 4.5))
    for a, b in (((176, 1052), (172, 1072)), ((186, 1050), (186, 1074)), ((196, 1040), (200, 1062))):
        pen.stroke([a, b], 9, 7, color=INK, smooth_pts=False)
        pen.stroke([a, b], 5, 4, color=C["skin"], smooth_pts=False)
    pen.shape([(163, 958), (203, 962), (203, 982), (163, 980)], C["coat_d"], ink=(2, 4), smooth_pts=False)  # cuff
    sole = rgb("#0f0b0a")
    # ---- back leg (his right): trailing after the step, knee forward, rolled onto the ball of the foot
    # boot first (the trouser hem overlaps its shaft); toe points down-right toward the rail, heel lifted ~30 px
    pen.shape([(162, 1372), (194, 1382), (192, 1396), (164, 1388)], sole, ink=(1.5, 3), smooth_pts=False)  # heel underside
    pen.shape([(174, 1316), (220, 1320), (222, 1350), (246, 1370), (272, 1384), (284, 1396), (276, 1406), (242, 1402),
               (206, 1388), (166, 1376), (160, 1350)], C["boot"], None, C["boot_l"], ld=(3, -4), ink=(2.2, 5.5))
    pen.stroke([(166, 1380), (206, 1392), (242, 1404), (278, 1408)], 6, 4, color=sole)  # sole edge
    pen.stroke([(250, 1372), (262, 1394)], 2.5, 1, color=C["boot_l"])  # toe-cap seam
    pen.stroke([(170, 1352), (186, 1372)], 2.5, 1, color=C["boot_l"])  # heel counter
    pen.shape([(210, 1160), (262, 1160), (258, 1222), (254, 1268), (236, 1314), (220, 1348), (176, 1344), (190, 1310),
               (202, 1264), (204, 1220)], C["trou"], C["trou_d"], C["trou_l"], sd=(-10, 8), ld=(4, -4), ink=(2.5, 6))
    pen.stroke([(242, 1264), (228, 1280)], 3, 1, color=C["trou_d"])  # knee fold
    pen.stroke([(180, 1338), (216, 1342)], 3, 1.5, color=C["trou_d"])  # hem
    # ---- front leg (his left): weight just landed, foot flat, knee a little bent, hips stacked over it
    # boot planted flat, toe down-right: heel and ball both on the deck, arch gap between them
    pen.shape([(302, 1452), (346, 1460), (346, 1474), (302, 1468)], sole, ink=(1.5, 3), smooth_pts=False)  # heel
    pen.shape([(366, 1462), (432, 1472), (452, 1462), (456, 1474), (436, 1486), (366, 1476)], sole, ink=(1.5, 3),
              smooth_pts=False)  # forefoot sole
    pen.shape([(312, 1374), (366, 1376), (372, 1406), (400, 1422), (432, 1434), (452, 1448), (452, 1464), (434, 1474),
               (394, 1468), (370, 1466), (346, 1462), (316, 1460), (304, 1452), (304, 1418)],
              C["boot"], None, C["boot_l"], ld=(4, -5), ink=(2.5, 6))
    pen.stroke([(404, 1426), (414, 1452), (410, 1468)], 2.5, 1, color=C["boot_l"])  # toe-cap seam
    pen.stroke([(374, 1408), (384, 1424)], 2.5, 1, color=C["boot_l"])  # lacing
    pen.shape([(298, 1160), (358, 1160), (376, 1226), (386, 1286), (372, 1340), (366, 1390), (316, 1392), (316, 1340),
               (312, 1294), (300, 1230)], C["trou"], C["trou_d"], C["trou_l"], sd=(-12, 8), ld=(4, -4), ink=(2.5, 6.5))
    pen.stroke([(314, 1290), (328, 1304), (322, 1320)], 3, 1, color=C["trou_d"])  # crease behind the knee
    pen.stroke([(374, 1256), (384, 1286)], 3, 1, color=C["trou_l"])  # knee catching the light
    pen.stroke([(320, 1384), (364, 1386)], 3, 1.5, color=C["trou_d"])  # hem
    # ---- peacoat: back skirt panel (lining shows), body
    pen.shape([(232, 1000), (220, 1100), (210, 1204), (264, 1208), (264, 1100), (250, 1000)], C["coat_d"], None, None, ink=(2.5, 6.5),
              smooth_pts=False)  # coat tail behind, hem level with the front
    body = [(232, 726), (268, 704), (322, 696), (372, 716), (394, 752), (392, 820), (380, 900), (372, 990), (386, 1100),
            (400, 1196), (400, 1196), (330, 1210), (262, 1208), (262, 1208), (270, 1100), (236, 1000), (214, 900), (210, 800)]
    pen.shape(body, C["coat"], C["coat_d"], C["coat_l"], sd=(-22, 12), ld=(6, -6), ink=(2.5, 7.5))
    # open front: vest + shirt, lapels
    pen.shape([(318, 716), (346, 724), (360, 820), (362, 930), (366, 992), (336, 1000), (326, 900), (318, 800)],
              C["vest"], C["vest_d"], None, sd=(-8, 4), ink=(2, 4.5))
    for y in (790, 845, 900, 955):
        pen.ellipse(352, y, 4.5, 4.5, C["button"], ink=(1, 2))
    pen.shape([(296, 712), (322, 712), (330, 790), (318, 880), (300, 820)], C["coat_l"], None, None, ink=(2, 5))  # lapel near
    pen.shape([(350, 722), (380, 736), (374, 800), (360, 830), (356, 780)], C["coat_l"], None, None, ink=(1.8, 4))  # lapel far
    for (bx, by) in ((300, 880), (304, 940), (310, 1000), (268, 880), (270, 940), (274, 1000)):
        pen.ellipse(bx, by, 6.5, 6.5, C["button"], ink=(1.2, 2.5))
    pen.stroke([(240, 1010), (300, 1018), (370, 1004)], 4, 2, color=C["coat_d"])  # waist seam
    pen.stroke([(330, 1010), (340, 1110), (352, 1200)], 4, 1.5, color=C["coat_d"])  # front edge of the skirt
    pen.stroke([(226, 1030), (224, 1120), (214, 1196)], 3.5, 1, color=C["coat_d"])
    pen.stroke([(372, 760), (368, 840)], 3, 1, color=C["coat_l"])
    # pocket flap
    pen.shape([(276, 1060), (322, 1062), (322, 1082), (278, 1080)], C["coat"], None, None, ink=(1.5, 3.5), smooth_pts=False)
    # ---- scarf: wraps the neck, knot under the chin, tail blown back by the wind
    pen.shape([(286, 690), (330, 682), (374, 696), (386, 722), (350, 740), (310, 738), (280, 722)],
              C["scarf"], C["scarf_d"], C["scarf_l"], sd=(-6, 6), ld=(3, -3), ink=(2, 5.5))
    pen.shape([(340, 726), (366, 724), (372, 760), (360, 806), (344, 812), (346, 770)], C["scarf"], C["scarf_d"], C["scarf_l"],
              sd=(-5, 4), ld=(3, -2), ink=(2, 5))
    pen.shape([(292, 708), (262, 716), (214, 742), (170, 744), (140, 760), (156, 734), (128, 728), (176, 712), (232, 696), (282, 694)],
              C["scarf"], C["scarf_d"], C["scarf_l"], sd=(-4, 6), ld=(2, -3), ink=(2, 5))
    pen.stroke([(200, 728), (160, 738)], 2.5, 1, color=C["scarf_d"])
    # ---- head (3/4 right, tipped down toward the chocks)
    pen.shape([(300, 606), (318, 560), (360, 548), (402, 560), (418, 600), (414, 632), (420, 646), (408, 652), (404, 676),
               (380, 694), (350, 698), (322, 684), (304, 654)], C["skin"], C["skin_d"], C["skin_l"], sd=(-16, 6), ld=(4, -3), ink=(2.5, 6.5))
    pen.shape([(300, 610), (296, 574), (320, 548), (344, 560), (324, 596), (318, 640), (306, 650)], C["hair"], None, C["hair_l"],
              ld=(3, -3), ink=(2, 5))  # hair at the back of the head
    pen.shape([(342, 608), (350, 604), (352, 656), (344, 664), (340, 640)], C["hair"], None, None, ink=(1, 2))  # sideburn
    pen.shape([(318, 616), (334, 610), (340, 630), (334, 652), (320, 650), (312, 632)], C["skin"], C["skin_d"], None,
              sd=(-4, 2), ink=(2, 4.5))  # ear
    pen.stroke([(326, 624), (330, 638), (324, 646)], 2.2, 1, color=C["skin_d"])
    pen.shape([(404, 610), (426, 636), (430, 648), (418, 652), (410, 646)], C["skin"], C["skin_d"], None, sd=(-3, 3), ink=(1.8, 4))  # nose
    # eyes: wide open, pupils down-right toward the chocks
    for (ex, ey, rx, ry) in ((378, 614, 11, 13), (406, 612, 7, 11)):
        pen.ellipse(ex, ey, rx, ry, rgb("#fffaf2"), ink=(1.4, 2.8))
        pen.ellipse(ex + rx * 0.35, ey + ry * 0.3, rx * 0.5, ry * 0.5, rgb("#2b1a12"))
        pen.ellipse(ex + rx * 0.45, ey + ry * 0.1, rx * 0.16, rx * 0.16, rgb("#ffffff"))
    pen.stroke([(364, 590), (378, 582), (392, 588)], 7, 3)   # raised brows
    pen.stroke([(400, 588), (410, 584), (418, 590)], 5, 2)
    pen.stroke([(372, 650), (378, 656)], 2.5, 1, color=C["skin_d"])  # cheek line
    pen.shape([(390, 662), (402, 660), (406, 674), (396, 680), (388, 672)], rgb("#6a2a22"), None, None, ink=(1.5, 3))  # open mouth
    pen.stroke([(356, 676), (372, 688), (392, 690)], 2.5, 1, color=C["skin_d"])  # stubble hint on the jaw
    # cap: crown and peak, tipped with the head
    pen.shape([(296, 586), (302, 560), (330, 540), (380, 534), (416, 552), (420, 574), (402, 586), (350, 590)],
              C["cap"], None, C["cap_l"], ld=(5, -6), ink=(2.5, 6.5))
    pen.shape([(372, 582), (420, 572), (452, 584), (442, 596), (400, 598), (370, 594)], rgb("#0e1020"), None, rgb("#3a4366"),
              ld=(2, -3), ink=(2, 5))
    pen.stroke([(304, 576), (350, 584), (404, 578)], 3, 1.5, color=rgb("#0e1020"))
    # ---- front (far) arm reaching toward the chocks, open hand
    pen.shape([(366, 742), (400, 758), (440, 820), (472, 868), (512, 900), (500, 934), (458, 916), (414, 872), (376, 820), (360, 776)],
              C["coat"], C["coat_d"], C["coat_l"], sd=(-10, 12), ld=(4, -5), ink=(2.5, 7))
    pen.stroke([(420, 840), (440, 860)], 3, 1, color=C["coat_d"])  # elbow fold
    pen.shape([(498, 896), (520, 900), (518, 938), (496, 936)], C["coat_d"], ink=(1.8, 4), smooth_pts=False)  # cuff
    hand = [(516, 902), (540, 906), (562, 916), (588, 926), (590, 936), (566, 934), (586, 948), (584, 958), (560, 950),
            (576, 966), (570, 974), (548, 960), (556, 978), (546, 982), (528, 962), (514, 948), (512, 930)]
    pen.shape(hand, C["skin"], C["skin_d"], C["skin_l"], sd=(-4, 5), ld=(2, -3), ink=(1.8, 4.5))
    pen.shape([(520, 904), (530, 890), (548, 884), (552, 892), (536, 904)], C["skin"], C["skin_d"], None, sd=(-2, 3), ink=(1.6, 3.5))  # thumb
    im = lean(pen.out(), HIP - y0, LEAN)
    full = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    full.paste(im, (x0, y0))
    full.save(path, optimize=True)
    return path
