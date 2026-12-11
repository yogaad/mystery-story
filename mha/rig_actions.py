"""Character actions -> explicit rig keyframes and foot/hand contacts (compiled into the scene JSON).

Authoring (kept in the scene JSON, editable in the editor):
  layer.start_pose = {"pelvis": [x, y], "feet": {"L": [x, ground_y], "R": [x, ground_y]}}
  layer.actions    = ordered list, e.g.
     {"action": "walk_steps", "dict_id": "MOTION_WALK_STEPS_061", "start": 1.8, "end": 3.0,
      "params": {"steps": 2, "to": [0.6, 0.705]}}
  Foot positions are where the sole touches the ground ("titik pijak").
  layer.scale sizes the character (e.g. 1.5 for a close shot). Positions in params stay frame
  coordinates; lengths in params (lift, stride, bob, overshoot) are rig units and grow with the scale.

Compiled (rebuilt every compile, marked auto): layer.keyframes (position, rot.*, ch.*),
layer.contacts (leg_L/leg_R/arm_L/arm_R plants), layer.motions (breathing, coat follow-through),
layer.action_report (footfalls, warnings, markers).

Every action is generic: path, timing, footfalls and gaze targets come from params, so scenes in different places
share the same code. Only `climb_aboard` is ship specific.
"""
import math

ASPECT = 9.0 / 16.0  # frame width / height: W units -> relative y
AUTO = "auto"

ACTIONS = {
    "climb_aboard": {"dict_id": "MOTION_CLIMB_ABOARD_060", "label": "Naik ke dek melewati pagar"},
    "walk_steps": {"dict_id": "MOTION_WALK_STEPS_061", "label": "Berjalan beberapa langkah"},
    "stop_settle": {"dict_id": "MOTION_STOP_SETTLE_062", "label": "Berhenti dan menahan berat"},
    "head_turn": {"dict_id": "MOTION_HEAD_TURN_063", "label": "Menoleh ke target pandang"},
    "hold_line": {"dict_id": "MOTION_HOLD_LINE_064", "label": "Menahan tali (figuran)"},
    "carry_prop": {"dict_id": "MOTION_CARRY_PROP_065", "label": "Membawa properti di tangan (figuran)"},
}


def _r(v, n=5):
    if isinstance(v, (list, tuple)):
        return [round(x, n) for x in v]
    return round(v, n)


class Builder:
    def __init__(self, layer):
        self.layer = layer
        rig = layer["rig"]
        bl = {b["id"]: b for b in rig["bones"]}
        self.f = -1.0 if layer.get("facing", 1) < 0 else 1.0
        self.s = s = float(layer.get("scale", 1.0) or 1.0)
        self.leg = (bl["thigh_R"]["length"] + bl["shin_R"]["length"]) * s
        self.ankle_h = rig.get("ankle_height", 0.012) * ASPECT * s
        self.stand = rig.get("stand_ratio", 0.955) * self.leg * ASPECT  # pelvis above ankle (relative y)
        self.stand_walk = rig.get("walk_ratio", 0.94) * self.leg * ASPECT  # knees softer while walking
        self.on_ground = True
        self.torso = (bl["pelvis"]["length"] + bl["chest"]["length"]) * ASPECT * s
        self.head_up = 0.06 * ASPECT * s  # neck base -> eye height
        sp = layer.get("start_pose") or {}
        feet = sp.get("feet") or {"L": [0.45, 0.7], "R": [0.47, 0.7]}
        self.feet = {k: [v[0], v[1] - self.ankle_h] for k, v in feet.items()}  # ankle positions
        self.pelvis = list(sp.get("pelvis") or [(self.feet["L"][0] + self.feet["R"][0]) / 2,
                                                (self.feet["L"][1] + self.feet["R"][1]) / 2 - self.stand])
        self.tracks = {}
        self.cur = {"position": list(self.pelvis)}
        self.plants = {"leg_L": [], "leg_R": [], "arm_L": [], "arm_R": []}
        self.foot_since = {"L": 0.0, "R": 0.0}
        self.report = {"footfalls": [], "warnings": [], "markers": {}, "actions": []}
        self.overrides = []  # (t0, t1, {prop: value}): poses that win over other actions' keys in that window
        self.swings = []     # (t0, t1, attach id, strength): props that swing from the hand's motion

    # -- tracks
    def key(self, prop, t, v, easing="easeInOutSine"):
        self.tracks.setdefault(prop, []).append((t, v, easing))
        self.cur[prop] = v

    def hold(self, props, t):
        for p in props:
            self.key(p, t, self.cur.get(p, 0.0 if p != "position" else self.pelvis))

    def pel(self, t, x, y, easing="easeInOutSine"):
        self.pelvis = [x, y]
        self.key("position", t, [x, y], easing)

    # -- feet
    def plant_foot(self, side, t_land, pos_ankle, lift=0.022, angle=0.0, toe=22.0, easing="easeInOutSine", support=True):
        """Open a new plant of `side` at t_land (the previous one was closed by lift_foot).
        support=True: the foot carries weight, so the pelvis is kept within reach of it."""
        self.feet[side] = list(pos_ankle)
        self.plants["leg_" + side].append({"t0": t_land, "pos": list(pos_ankle), "angle": angle, "lift": lift,
                                           "toe": toe, "easing": easing, "support": support})

    def lift_foot(self, side, t_off):
        pl = self.plants["leg_" + side]
        if pl and "t1" not in pl[-1]:
            pl[-1]["t1"] = t_off
        elif not pl:
            pl.append({"t0": 0.0, "t1": t_off, "pos": list(self.feet[side]), "angle": 0.0, "support": self.on_ground})

    def ground(self, side):
        return [self.feet[side][0], self.feet[side][1] + self.ankle_h]

    def check_reach(self, t, label):
        for side in ("L", "R"):
            dx = (self.feet[side][0] - self.pelvis[0])
            dy = (self.feet[side][1] - self.pelvis[1]) / ASPECT
            if math.hypot(dx, dy) > self.leg * 0.995:
                self.report["warnings"].append("%s t=%.2f: kaki %s tidak terjangkau (langkah terlalu jauh)" % (label, t, side))

    def finish(self):
        for side in ("L", "R"):
            pl = self.plants["leg_" + side]
            if not pl:
                pl.append({"t0": 0.0, "t1": 1e6, "pos": list(self.feet[side]), "angle": 0.0, "support": self.on_ground})
            elif "t1" not in pl[-1]:
                pl[-1]["t1"] = 1e6
        for k in ("arm_L", "arm_R"):
            for p in self.plants[k]:
                p.setdefault("t1", p["t0"])


# ------------------------------------------------------------------ actions
def climb_aboard(b, a):
    """Over a rail onto a deck (ship scenes). params: rail [x, cap_top_y], deck_y, land_x,
    until: 'full' | 'hands_on_rail', occluder: layer id hidden once the body is clear of the rail,
    rise_from: start this much lower (relative y) and climb the ladder into view first."""
    p = a.get("params", {})
    t0, t1 = a["start"], a["end"]
    D = t1 - t0
    f = b.f
    sk = b.s
    xr, yc = p["rail"]
    yg = p.get("deck_y", yc + 0.17 * sk)
    ah = b.ankle_h
    T = lambda u: t0 + u * D
    hands = [[xr - 0.022 * sk * f, yc - 0.004 * sk], [xr + 0.028 * sk * f, yc - 0.004 * sk]]
    until = p.get("until", "full")
    hold_end = T(0.5) if until == "full" else t1 + 1e6
    b.plants["arm_L"].append({"t0": t0, "t1": hold_end, "pos": hands[0], "angle": 10.0})
    b.plants["arm_R"].append({"t0": t0, "t1": hold_end, "pos": hands[1], "angle": 10.0})
    # start on the ladder, behind the rail
    b.feet = {"R": [xr + 0.02 * sk * f, yc + 0.13 * sk], "L": [xr - 0.005 * sk * f, yc + 0.16 * sk]}
    b.on_ground = False  # on the ladder: feet hold on, the arms pull
    rise = p.get("rise_from")  # start lower (hidden behind the rail), hands first
    if rise:
        rise = rise * sk
        b.feet = {"R": [xr + 0.02 * sk * f, yc + 0.13 * sk + rise], "L": [xr - 0.005 * sk * f, yc + 0.16 * sk + rise]}
        b.pel(t0, xr - 0.02 * sk * f, yc + 0.075 * sk + rise)
        b.key("rot.pelvis", t0, 14.0)
        b.key("rot.chest", t0, 6.0)
        t0 = t0 + 0.35 * D
        D = t1 - t0
        b.lift_foot("R", t0 - 0.3)
        b.plant_foot("R", t0, [xr + 0.02 * sk * f, yc + 0.13 * sk], lift=0.01 * sk, support=False)
        b.lift_foot("L", t0 - 0.25)
        b.plant_foot("L", t0 + 0.05, [xr - 0.005 * sk * f, yc + 0.16 * sk], lift=0.01 * sk, support=False)
    b.pel(t0, xr - 0.02 * sk * f, yc + 0.075 * sk)
    b.key("rot.pelvis", t0, 14.0)
    b.key("rot.chest", t0, 6.0)
    if until != "full":
        b.pel(T(0.6), xr - 0.012 * sk * f, yc + 0.045 * sk, "easeOutCubic")
        b.key("rot.pelvis", T(0.6), 6.0, "easeOutCubic")
        b.key("rot.chest", T(0.6), 2.0, "easeOutCubic")
        b.report["markers"]["hands_on_rail"] = t0
        return
    # A: knee up, right foot onto the cap
    b.lift_foot("R", t0 + 0.02)
    b.plant_foot("R", T(0.3), [xr + 0.012 * sk * f, yc - ah], lift=0.03 * sk, toe=8.0, support=False)
    b.pel(T(0.3), xr + 0.0 * sk * f, yc + 0.03 * sk, "easeInOutCubic")
    b.key("rot.pelvis", T(0.3), 24.0)
    # B: push up, left leg over
    b.lift_foot("L", T(0.32))
    b.plant_foot("L", T(0.56), [xr - 0.012 * sk * f, yc - ah], lift=0.075 * sk, toe=10.0, support=False)
    b.pel(T(0.56), xr + 0.018 * sk * f, yc - 0.05 * sk, "easeOutCubic")
    b.key("rot.pelvis", T(0.56), 12.0)
    b.key("rot.chest", T(0.56), 4.0)
    for k, v in (("rot.upper_arm_L", -18.0), ("rot.upper_arm_R", -26.0), ("rot.forearm_L", -16.0), ("rot.forearm_R", -18.0)):
        b.key(k, T(0.5), 0.0)
        b.key(k, T(0.62), v, "easeOutCubic")
    b.report["markers"]["clear_of_rail"] = round(T(0.58), 4)
    if p.get("occluder"):
        b.report["markers"]["occluder"] = p["occluder"]
    # C: right foot down to the deck
    land_x = p.get("land_x", xr + 0.06 * sk * f)
    b.lift_foot("R", T(0.6))
    b.plant_foot("R", T(0.8), [land_x, yg - ah], lift=0.012 * sk, toe=-6.0)
    b.on_ground = True
    b.pel(T(0.8), xr + 0.04 * sk * f, yc + 0.06 * sk, "easeInCubic")
    b.key("rot.pelvis", T(0.8), 8.0)
    # D: left foot follows, weight drops into the knees
    b.lift_foot("L", T(0.82))
    b.plant_foot("L", t1, [land_x + 0.05 * sk * f, yg - ah], lift=0.018 * sk)
    b.pel(t1, land_x + 0.03 * sk * f, yg - ah - b.stand + 0.008 * sk, "easeOutCubic")
    b.key("rot.pelvis", t1, 4.0)
    b.key("rot.chest", t1, 1.0)
    for k, v in (("rot.upper_arm_L", -6.0), ("rot.upper_arm_R", 4.0), ("rot.forearm_L", -10.0), ("rot.forearm_R", -8.0)):
        b.key(k, t1, v)
    b.report["footfalls"] += [{"foot": "R", "t": round(T(0.8), 3), "pos": _r(b.ground("R"))},
                              {"foot": "L", "t": round(t1, 3), "pos": _r(b.ground("L"))}]


def walk_steps(b, a):
    """params: steps (n), to [x, ground_y] (where the last foot lands) or footfalls [[x, y], ...],
    lift (rig units), swing (fraction of each step in the air), bob (rig units), arm_swing (deg),
    step_times [w1, w2, ...] relative length of each step (e.g. [1, 1.4] slows into the last step),
    lean (deg, upper body forward while walking)."""
    p = a.get("params", {})
    t0, t1 = a["start"], a["end"]
    f = b.f
    ah = b.ankle_h
    falls = p.get("footfalls")
    if falls:
        targets = [[x, y - ah] for x, y in falls]
    else:
        n = int(p.get("steps", 2))
        front = max(("L", "R"), key=lambda s: b.feet[s][0] * f)
        fx, fy = b.feet[front]
        to = p.get("to") or [fx + (p.get("stride", 0.1) * b.s * n) * f, fy + ah]
        targets = [[fx + (to[0] - fx) * (i + 1) / n, fy + (to[1] - ah - fy) * (i + 1) / n] for i in range(n)]
    n = len(targets)
    wts = list(p.get("step_times") or [])[:n]
    wts += [1.0] * (n - len(wts))
    tot = sum(max(0.05, w) for w in wts)
    starts, durs, acc = [], [], t0
    for w in wts:
        d = (t1 - t0) * max(0.05, w) / tot
        starts.append(acc)
        durs.append(d)
        acc += d
    swing = p.get("swing", 0.72)
    bob = p.get("bob", 0.006) * b.s
    arm = p.get("arm_swing", 16.0)
    lift = p.get("lift", 0.022) * b.s
    lean = p.get("lean", 0.0)
    b.hold(["position", "rot.pelvis", "rot.chest", "rot.upper_arm_L", "rot.upper_arm_R", "rot.forearm_L", "rot.forearm_R"], t0)
    for i, tgt in enumerate(targets):
        ts, sd = starts[i], durs[i]
        back = min(("L", "R"), key=lambda s: b.feet[s][0] * f)
        stance = "L" if back == "R" else "R"
        sx = b.feet[stance][0]
        bx = b.feet[back][0]
        gy = b.feet[stance][1] - b.stand_walk
        b.pel(ts, bx + 0.5 * (sx - bx), gy + bob)
        b.lift_foot(back, ts)
        b.pel(ts + 0.38 * sd, sx + 0.012 * b.s * f, gy - bob)
        b.plant_foot(back, ts + swing * sd, tgt, lift=lift)
        b.pel(ts + swing * sd, sx + 0.42 * (tgt[0] - sx), min(gy, tgt[1] - b.stand_walk) + bob, "easeInOutSine")
        b.check_reach(ts + swing * sd, "walk_steps")
        b.report["footfalls"].append({"foot": back, "t": round(ts + swing * sd, 3), "pos": _r(b.ground(back))})
        sgn = 1.0 if back == "R" else -1.0
        b.key("rot.upper_arm_R", ts + 0.5 * sd, arm * sgn)
        b.key("rot.upper_arm_L", ts + 0.5 * sd, -arm * sgn)
        b.key("rot.forearm_R", ts + 0.5 * sd, -8.0 - 6.0 * (sgn < 0))
        b.key("rot.forearm_L", ts + 0.5 * sd, -8.0 - 6.0 * (sgn > 0))
        b.key("rot.pelvis", ts + 0.5 * sd, 5.0 + lean)
        b.key("rot.chest", ts + 0.5 * sd, 1.5 * sgn + lean * 0.5)
    # last contact: pelvis between the feet
    back = min(("L", "R"), key=lambda s: b.feet[s][0] * f)
    front = "L" if back == "R" else "R"
    b.pel(t1, b.feet[back][0] + 0.5 * (b.feet[front][0] - b.feet[back][0]), b.feet[front][1] - b.stand_walk + bob)


def stop_settle(b, a):
    """params: weight (0 = back foot, 1 = front foot), notice [x, y] to glance at, overshoot (rig units),
    react {"at": 0..1 of the action, "lean": deg (negative = pulls back), "expression": channel set to 1,
    "hands": deg (arms lift a little), "head_up": 0..1 how much the lowered head comes up (double take)}: the beat where the character realises what it sees; the pose is then
    held still until the next action (a pause the viewer can read)."""
    p = a.get("params", {})
    t0, t1 = a["start"], a["end"]
    f = b.f
    D = t1 - t0
    back = min(("L", "R"), key=lambda s: b.feet[s][0] * f)
    front = "L" if back == "R" else "R"
    wgt = p.get("weight", 0.6)
    fx = b.feet[back][0] + wgt * (b.feet[front][0] - b.feet[back][0])
    gy = max(b.feet["L"][1], b.feet["R"][1]) - b.stand
    over = p.get("overshoot", 0.008) * b.s
    b.hold(["rot.pelvis", "rot.chest", "rot.neck", "rot.upper_arm_L", "rot.upper_arm_R", "rot.forearm_L", "rot.forearm_R"], t0)
    b.pel(t0 + 0.45 * D, fx + over * f, gy - 0.002 * b.s, "easeOutCubic")
    b.pel(t1, fx, gy, "smoothDamped")
    b.key("rot.pelvis", t0 + 0.4 * D, -3.0, "easeOutCubic")
    b.key("rot.pelvis", t1, 0.0, "smoothDamped")
    b.key("rot.chest", t1, 0.0, "smoothDamped")
    for k, v in (("rot.upper_arm_L", -3.0), ("rot.upper_arm_R", 3.0), ("rot.forearm_L", -6.0), ("rot.forearm_R", -6.0)):
        b.key(k, t0 + 0.55 * D, v * -2.0, "easeOutCubic")
        b.key(k, t1, v, "smoothDamped")
    tgt = p.get("notice")
    if tgt:
        hx, hy = b.pelvis[0], b.pelvis[1] - b.torso - b.head_up
        dx = (tgt[0] - hx) * f
        dy = (tgt[1] - hy) / ASPECT
        down = math.degrees(math.atan2(dy, abs(dx) + 1e-6))
        tilt = max(-14.0, min(22.0, down * 0.55))
        b.key("rot.neck", t0 + 0.6 * D, tilt if dx >= 0 else -tilt, "easeInOutCubic")
        b.key("rot.chest", t0 + 0.6 * D, 3.0 if down > 0 else 0.0, "easeInOutCubic")
        b.report["markers"]["notice"] = _r(tgt)
    rc = p.get("react")
    if rc:
        tr = t0 + rc.get("at", 0.6) * D
        lean = rc.get("lean", -4.0)
        ex = rc.get("expression")
        if ex:
            b.key("ch." + ex, t0, 0.0)
            b.key("ch." + ex, tr, 0.0)
            b.key("ch." + ex, tr + 0.06, 1.0, "linear")
        b.hold(["rot.chest", "rot.pelvis", "rot.neck"], tr)
        b.key("rot.neck", tr + 0.18 * (t1 - tr), b.cur.get("rot.neck", 0.0) * (1.0 - rc.get("head_up", 0.5)), "easeOutBack")
        b.key("rot.chest", tr + 0.22 * (t1 - tr), b.cur.get("rot.chest", 0.0) + lean, "easeOutBack")
        b.key("rot.pelvis", tr + 0.22 * (t1 - tr), lean * 0.4, "easeOutBack")
        hands = rc.get("hands", 0.0)
        if hands:
            for k, v in (("rot.upper_arm_L", -hands * 0.6), ("rot.upper_arm_R", -hands), ("rot.forearm_L", -hands),
                         ("rot.forearm_R", -hands * 1.4)):
                b.key(k, tr, b.cur.get(k, 0.0))
                b.key(k, tr + 0.25 * (t1 - tr), v, "easeOutCubic")
        b.report["markers"]["react"] = round(tr, 4)


def head_turn(b, a):
    """params: target [x, y] or "camera" (gaze), turn (fraction of the action used to turn),
    shoulders 0..1 (how far the upper body follows the head; >= 0.5 swaps to the turned torso drawing
    when the rig has a torso_turn channel), gesture {"arm": "R"|"L", "toward": [x, y]} (open hand toward
    what was found)."""
    p = a.get("params", {})
    t0, t1 = a["start"], a["end"]
    f = b.f
    D = t1 - t0
    tt = t0 + p.get("turn", 0.55) * D
    tgt = p.get("target", "camera")
    b.hold(["ch.head_turn", "rot.neck", "rot.chest", "rot.upper_arm_R", "rot.forearm_R", "rot.hand_R",
            "rot.upper_arm_L", "rot.forearm_L", "rot.hand_L"], t0)
    hx, hy = b.pelvis[0], b.pelvis[1] - b.torso - b.head_up
    sh = p.get("shoulders", 0.0)
    if tgt == "camera":
        b.key("ch.head_turn", tt, 0.5, "easeInOutCubic")
        b.key("rot.neck", tt, 0.0, "easeInOutCubic")
    else:
        dx = (tgt[0] - hx) * f
        dy = (tgt[1] - hy) / ASPECT
        behind = dx < 0
        down = math.degrees(math.atan2(dy, abs(dx) + 1e-6))
        tilt = max(-16.0, min(20.0, down * 0.5))
        b.key("ch.head_turn", tt, 1.0 if behind else 0.0, "easeInOutCubic")
        b.key("rot.neck", tt, -tilt if behind else tilt, "easeInOutCubic")
        b.key("rot.chest", tt, -3.0 if behind else 0.0, "easeInOutCubic")
        if sh > 0:
            b.hold(["ch.torso_turn"], t0)
            b.key("ch.torso_turn", tt, 0.0)
            b.key("ch.torso_turn", min(t1, tt + 0.12 * D), 1.0 if (behind and sh >= 0.5) else 0.0, "linear")
            b.key("rot.chest", min(t1, tt + 0.2 * D), (-6.0 if behind else 2.0) * sh, "easeOutCubic")
        b.report["markers"]["gaze"] = {"target": _r(tgt), "behind": behind}
    g = p.get("gesture")
    if g:
        side = g.get("arm", "R")
        tw = g["toward"]
        sx, sy = b.pelvis[0], b.pelvis[1] - b.torso * 0.92
        ang = math.degrees(math.atan2((tw[1] - sy) / ASPECT, (tw[0] - sx) * f))
        ang = max(25.0, min(80.0, ang))  # forward and down, never above the shoulder
        chest_world = -90.0 + b.cur.get("rot.pelvis", 0.0) + b.cur.get("rot.chest", 0.0)
        up = ang + 12.0 - chest_world - 180.0
        b.key("rot.upper_arm_" + side, t0 + 0.2 * D, up * 0.4, "easeInOutSine")
        b.key("rot.upper_arm_" + side, tt + 0.1 * D, up, "easeOutCubic")
        b.key("rot.forearm_" + side, tt + 0.1 * D, -16.0, "easeOutCubic")
        b.key("rot.hand_" + side, tt + 0.1 * D, -18.0, "easeOutCubic")
        b.report["markers"]["gesture"] = {"arm": side, "toward": _r(tw)}


def hold_line(b, a):
    """Hold a line (rope) with both hands and keep it taut: hands locked on the line, body leaning back
    against it, a small rhythmic tug. params: grip [[x, y] near hand, [x, y] far hand] (points on the line),
    lean deg (body back from the line), tug {"period": s, "amp": deg}, weight 0..1 (toward the back foot)."""
    p = a.get("params", {})
    t0, t1 = a["start"], a["end"]
    f = b.f
    grip = p.get("grip")
    if not grip:
        b.report["warnings"].append("hold_line: grip belum diisi")
        return
    near, far = grip
    b.plants["arm_R"].append({"t0": t0, "t1": t1, "pos": list(near), "angle": 20.0})
    b.plants["arm_L"].append({"t0": t0, "t1": t1, "pos": list(far), "angle": 20.0})
    lean = p.get("lean", 12.0)
    back = min(("L", "R"), key=lambda s_: b.feet[s_][0] * f)
    front = "L" if back == "R" else "R"
    w = p.get("weight", 0.35)
    gx = b.feet[back][0] + w * (b.feet[front][0] - b.feet[back][0])
    gy = max(b.feet["L"][1], b.feet["R"][1]) - b.stand * 0.97  # knees a little bent
    b.hold(["rot.pelvis", "rot.chest", "rot.neck"], t0)
    settle = min(t1, t0 + 0.35)
    b.pel(settle, gx, gy, "easeOutCubic")
    # rig space: positive rot.pelvis / rot.chest = upper body forward, so leaning back is negative
    b.key("rot.pelvis", settle, -lean * 0.6, "easeOutCubic")
    b.key("rot.chest", settle, -lean * 0.4, "easeOutCubic")
    b.key("rot.neck", settle, lean * 0.25, "easeOutCubic")  # head stays level, eyes on the line
    tug = p.get("tug") or {}
    per, amp = tug.get("period", 1.6), tug.get("amp", 3.0)
    t = settle
    k = 0
    while amp and t + per <= t1 + 1e-6:
        b.key("rot.pelvis", t + per * 0.35, -lean * 0.6 - amp, "easeOutCubic")
        b.key("rot.chest", t + per * 0.35, -lean * 0.4 - amp * 0.6, "easeOutCubic")
        b.pel(t + per * 0.35, gx - 0.004 * b.s * f, gy + 0.002 * b.s, "easeOutCubic")
        b.key("rot.pelvis", t + per, -lean * 0.6, "easeInOutSine")
        b.key("rot.chest", t + per, -lean * 0.4, "easeInOutSine")
        b.pel(t + per, gx, gy, "easeInOutSine")
        t += per
        k += 1
    b.report["markers"]["hold_line"] = {"grip": [_r(near), _r(far)], "tugs": k}


def carry_prop(b, a):
    """Carry a prop in one hand while other actions run (walk_steps, stop_settle): that arm keeps a carrying
    pose instead of swinging, and the prop swings from the hand's motion. Runs alongside other actions.
    params: arm "R"|"L", prop (attach id), hold [upper_arm deg, forearm deg], swing (strength, 0 = still)."""
    p = a.get("params", {})
    t0, t1 = a["start"], a["end"]
    side = p.get("arm", "R")
    up, fore = p.get("hold", [-12.0, -38.0])
    b.overrides.append((t0, t1, {"rot.upper_arm_" + side: up, "rot.forearm_" + side: fore, "rot.hand_" + side: 0.0}))
    if p.get("prop"):
        b.swings.append((t0, t1, p["prop"], p.get("swing", 1.0)))
    b.report["markers"]["carry"] = {"arm": side, "prop": p.get("prop")}


def _apply_overrides(b):
    """Carry poses win over other actions' keys for the same props inside their window."""
    for t0, t1, pose in b.overrides:
        for prop, v in pose.items():
            keys = [k for k in b.tracks.get(prop, []) if not (t0 - 1e-6 <= k[0] <= t1 + 1e-6)]
            before = [k for k in keys if k[0] < t0]
            ramp = min(0.25, (t1 - t0) / 4)
            keys += [(t0, before[-1][1] if before else v, "easeInOutSine"), (t0 + ramp, v, "easeOutCubic"), (t1, v, "linear")]
            b.tracks[prop] = sorted(keys, key=lambda k: k[0])


def _prop_swing(b, duration, aid, t0, t1, strength):
    """A carried prop as a damped pendulum driven by the pelvis acceleration -> rot.<aid> keyframes."""
    from .engine.evaluate import eval_keyframes
    kfs = _segments(b.tracks.get("position", []), "position")
    dt = 1.0 / 60.0
    ang = vel = 0.0
    prev_v = prev_x = None
    out = []
    for i in range(int(duration / dt) + 1):
        t = i * dt
        x = eval_keyframes(kfs, "position", b.pelvis, t)[0] * b.f
        v = 0.0 if prev_x is None else (x - prev_x) / dt
        acc = 0.0 if prev_v is None else (v - prev_v) / dt
        prev_x, prev_v = x, v
        drive = -acc * 260.0 * strength if t0 <= t <= t1 else 0.0  # the hand speeds up -> the lantern lags behind
        vel += (drive - 38.0 * ang - 2.6 * vel) * dt  # pendulum ~1 s period, light damping
        ang += vel * dt
        if i % 4 == 0:
            out.append((round(t, 4), round(max(-24.0, min(24.0, ang)), 3)))
    return [{"property": "rot." + aid, "from": a_[1], "to": c[1], "start": a_[0], "end": c[0], "easing": "easeInOutSine",
             AUTO: True, "action": "prop_swing"} for a_, c in zip(out, out[1:])]


RUNNERS = {"climb_aboard": climb_aboard, "walk_steps": walk_steps, "stop_settle": stop_settle, "head_turn": head_turn,
           "hold_line": hold_line, "carry_prop": carry_prop}
# actions that run alongside the others (no ordering warning)
PARALLEL = {"carry_prop"}


def _coat_follow(b, duration):
    """Coat tail as a damped spring driven by pelvis acceleration -> rot.coat keyframes (follow-through)."""
    from .engine.evaluate import eval_keyframes
    kfs = _segments(b.tracks.get("position", []), "position")
    dt = 1.0 / 60.0
    ang = vel = 0.0
    prev_x = None
    out = []
    n = int(duration / dt) + 1
    for i in range(n):
        t = i * dt
        x = eval_keyframes(kfs, "position", b.pelvis, t)[0] * b.f
        v = 0.0 if prev_x is None else (x - prev_x) / dt
        prev_x = x
        target = max(-12.0, min(12.0, 55.0 * v))  # forward speed trails the coat back
        vel += (60.0 * (target - ang) - 9.0 * vel) * dt
        ang += vel * dt
        if i % 6 == 0:
            out.append((round(t, 4), round(max(-14.0, min(14.0, ang)), 3)))
    return [{"property": "rot.coat", "from": a[1], "to": c[1], "start": a[0], "end": c[0], "easing": "easeInOutSine",
             AUTO: True, "action": "coat_follow_through"} for a, c in zip(out, out[1:])]


def _segments(keys, prop, action=None):
    keys = sorted(keys, key=lambda k: k[0])
    ded = []
    for k in keys:
        if ded and abs(ded[-1][0] - k[0]) < 1e-9:
            ded[-1] = k
        else:
            ded.append(k)
    segs = []
    for (ta, va, _), (tb, vb, eb) in zip(ded, ded[1:]):
        segs.append({"property": prop, "from": _r(va), "to": _r(vb), "start": round(ta, 4), "end": round(tb, 4),
                     "easing": eb, AUTO: True})
    if len(ded) == 1:
        segs.append({"property": prop, "from": _r(ded[0][1]), "to": _r(ded[0][1]), "start": round(ded[0][0], 4),
                     "end": round(ded[0][0], 4), "easing": "linear", AUTO: True})
    return segs


def compile_rig_layer(layer, scene_duration):
    """Rebuild the auto keyframes / contacts / motions of a rig layer from its action list."""
    layer["keyframes"] = [k for k in layer.get("keyframes", []) if not k.get(AUTO)]
    layer["motions"] = [m for m in layer.get("motions", []) if not m.get(AUTO)]
    b = Builder(layer)
    acts = sorted(layer.get("actions", []), key=lambda a: (a.get("action") in PARALLEL, a["start"]))
    seq = [a for a in acts if a.get("action") not in PARALLEL]
    for i, a in enumerate(acts):
        run = RUNNERS.get(a.get("action"))
        if run is None:
            b.report["warnings"].append("aksi tidak dikenal: %s" % a.get("action"))
            continue
        a.setdefault("dict_id", ACTIONS[a["action"]]["dict_id"])
        j = seq.index(a) if a in seq else -1
        if j > 0 and a["start"] < seq[j - 1]["end"] - 1e-6:
            b.report["warnings"].append("%s mulai sebelum aksi sebelumnya selesai" % a["action"])
        run(b, a)
        b.report["actions"].append({"order": i + 1, "action": a["action"], "dict_id": a["dict_id"],
                                    "start": a["start"], "end": a["end"]})
    _apply_overrides(b)
    b.finish()
    if "position" not in b.tracks:
        b.key("position", 0.0, b.pelvis)
    solved = _solve_pelvis(b, scene_duration)
    for prop, keys in b.tracks.items():
        if prop == "position" and solved:
            layer["keyframes"].extend(solved)
        else:
            layer["keyframes"].extend(_segments(keys, prop))
    layer["keyframes"].extend(_coat_follow(b, scene_duration))
    for t0, t1, aid, strength in b.swings:
        layer["keyframes"].extend(_prop_swing(b, scene_duration, aid, t0, t1, strength))
    enter = layer.get("enter_time")
    if enter:  # a figuran that comes into the shot later: hidden until then, quick fade in
        layer["keyframes"].append({"property": "opacity", "from": 0.0, "to": layer.get("opacity", 1.0), "start": round(enter, 4),
                                   "end": round(enter + 0.2, 4), "easing": "easeOutSine", AUTO: True, "action": "enter_time"})
    layer["contacts"] = {
        "leg_L": {"mode": "always", "plants": [_round_plant(p) for p in b.plants["leg_L"]]},
        "leg_R": {"mode": "always", "plants": [_round_plant(p) for p in b.plants["leg_R"]]},
        "arm_L": {"mode": "plants", "blend": 0.18, "plants": [_round_plant(p) for p in b.plants["arm_L"]]},
        "arm_R": {"mode": "plants", "blend": 0.18, "plants": [_round_plant(p) for p in b.plants["arm_R"]]},
    }
    _trim_unreachable(layer, b, scene_duration)
    seed = sum(ord(c) for c in layer.get("id", "")) % 97
    layer["motions"] += [
        {"type": "oscillate", "preset": "breathing", "start": 0.0, "intensity": 1.0, "ramp": 0.5, AUTO: True,
         "channels": [{"prop": "rot.chest", "amp": 0.8, "period": 3.6, "phase": 0.0},
                      {"prop": "rot.neck", "amp": 0.5, "period": 3.6, "phase": 0.0, "lag": 0.35}]},
        {"type": "noise", "preset": "head_micro", "start": 0.0, "intensity": 1.0, "ramp": 0.5, "seed": seed, AUTO: True,
         "channels": [{"prop": "rot.head", "amp": 1.2, "speed": 0.7}]},
    ]
    layer["action_report"] = b.report
    return b.report


REACH = 0.975  # keep a planted leg slightly bent: never fully straight


def _solve_pelvis(b, duration, fps=30):
    """Keep the pelvis within reach of every weight-bearing planted foot (no foot slides because the
    leg is too short). Returns dense position keyframes if any correction was needed, else None."""
    from .engine.evaluate import eval_keyframes
    coarse = _segments(b.tracks.get("position", []), "position")
    n = int(round(duration * fps))
    pts, changed = [], False
    L = REACH * b.leg
    for i in range(n + 1):
        t = i / fps
        x, y = eval_keyframes(coarse, "position", b.pelvis, t)
        for side in ("L", "R"):
            for pl in b.plants["leg_" + side]:
                if pl.get("support") and pl["t0"] <= t <= pl["t1"]:
                    dx = abs(pl["pos"][0] - x)
                    if dx < L:
                        ymin = pl["pos"][1] - math.sqrt(L * L - dx * dx) * ASPECT
                        if y < ymin - 1e-7:
                            y, changed = ymin, True
        pts.append((t, [x, y]))
    if not changed:
        return None
    return [{"property": "position", "from": _r(a[1], 6), "to": _r(c[1], 6), "start": round(a[0], 4), "end": round(c[0], 4),
             "easing": "linear", AUTO: True, "solver": "reach"} for a, c in zip(pts, pts[1:])]


def _trim_unreachable(layer, b, duration, W=1080, H=1920):
    """Hands and non-weight-bearing feet let go once the body moves out of reach (e.g. the hands on a
    rail while climbing past it): the plant window is cut to the part the limb can really hold."""
    from .engine.evaluate import eval_layer, eval_keyframes, eval_motions
    from .engine.rig import eval_rig
    dt = 1.0 / 60.0
    for limb, track in layer["contacts"].items():
        keep = []
        for pl in track["plants"]:
            arm = limb.startswith("arm")
            if not arm and pl.get("support", True):
                keep.append(pl)
                continue
            t0, t1 = pl["t0"], min(pl["t1"], duration)
            ts = [t0 + k * dt for k in range(int((t1 - t0) / dt) + 1)]
            ok = []
            for t in ts:
                st = eval_layer(layer, t)
                ok.append(eval_rig(layer, st, t, W, H, eval_keyframes, eval_motions)["limbs"][limb]["reach_error"] < 0.25)
            if not any(ok):
                b.report["warnings"].append("%s %.2f–%.2f: tidak terjangkau, dilepas" % (limb, t0, t1))
                continue
            i0 = ok.index(True) if arm else 0
            i1 = next((i for i in range(i0, len(ok)) if not ok[i]), None)
            q = dict(pl)
            q["t0"] = round(ts[i0], 4)
            if i1 is not None:
                q["t1"] = round(ts[max(i0, i1 - 1)], 4)
            keep.append(q)
        track["plants"] = keep


def _round_plant(p):
    q = dict(p)
    q["pos"] = _r(p["pos"])
    q["t0"] = round(p["t0"], 4)
    q["t1"] = round(p.get("t1", p["t0"]), 4)
    return q


def apply_occluders(scene):
    """A rig climbing over a rail hides behind a copy of the rail until it is clear of it."""
    by_id = {l["id"]: l for l in scene.get("layers", [])}
    for l in scene.get("layers", []):
        rep = l.get("action_report") or {}
        occ = rep.get("markers", {}).get("occluder")
        t = rep.get("markers", {}).get("clear_of_rail")
        if occ and t is not None and occ in by_id:
            o = by_id[occ]
            o["keyframes"] = [k for k in o.get("keyframes", []) if not k.get(AUTO)] + [
                {"property": "opacity", "from": 1.0, "to": 0.0, "start": t, "end": round(t + 0.04, 4),
                 "easing": "linear", AUTO: True, "action": "climb_aboard"}]
