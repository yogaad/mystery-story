"""Build data/camera_presets.json and data/animation_presets.json.

Every preset carries both human documentation (reason, emotion, validity, example)
and engine parameters. mha/compile.py turns a preset into explicit keyframes and
motions inside the scene JSON, so the browser and the renderer never need preset
logic: the scene JSON is the single source of truth.
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V_ALL = ["fact", "myth", "theory", "interpretation", "question"]


def cam(label, *, zoom=(1.0, 1.0), toward=0.0, pan=((0, 0), (0, 0)), rot=(0, 0), focus=None, dof=0.0,
        breathing=0.35, handheld=0.0, delay=0.25, move=0.92, easing="easeInOutCubic", dur=(4, 8), intensity=0.4,
        direction="", emotions=(), validity=V_ALL, example="", reason="", avoid=""):
    return {
        "label": label, "duration": list(dur), "intensity": intensity, "easing": easing,
        "focus": "focal_point", "direction": direction, "emotions": list(emotions), "validity": list(validity),
        "example": example, "reason": reason, "avoid": avoid,
        "engine": {"zoom": list(zoom), "toward_focus": toward, "pan": [list(pan[0]), list(pan[1])],
                   "rotation": list(rot), "focus_depth": list(focus) if focus else None, "dof": dof,
                   "breathing": breathing, "handheld": handheld, "delay": delay, "move_fraction": move},
    }


CAMERA = {
    "slow_push_in": cam("Slow push in", zoom=(1.0, 1.07), toward=0.3, direction="masuk menuju focal point",
        emotions=["curiga", "fokus", "firasat"], validity=["fact", "question", "interpretation"],
        example="Kamera mendekat pelan ke buku log saat narasi menyebut catatan terakhir.",
        reason="Mengarahkan perhatian ke satu detail yang akan penting.", avoid="Jangan dipakai berturut-turut di dua scene."),
    "slow_pull_out": cam("Slow pull out", zoom=(1.08, 1.0), toward=0.0, direction="mundur dari detail ke konteks",
        emotions=["sepi", "kehilangan", "skala"], example="Dari sekoci yang hilang, mundur memperlihatkan laut kosong.",
        reason="Membuka konteks setelah detail diperlihatkan."),
    "extreme_pull_out": cam("Extreme pull out", zoom=(1.35, 1.0), easing="easeOutQuint", intensity=0.7, direction="mundur jauh",
        emotions=["kecil", "terisolasi"], validity=["fact", "question"], example="Kapal mengecil di tengah samudra.",
        reason="Menegaskan skala dan isolasi.", avoid="Hanya sekali per video."),
    "pan_left": cam("Pan kiri", pan=((0.04, 0), (-0.04, 0)), easing="easeInOutSine", direction="kanan ke kiri",
        emotions=["mengamati", "mundur ke masa lalu"], example="Menyusuri dek kosong.", reason="Membaca ruang secara berurutan."),
    "pan_right": cam("Pan kanan", pan=((-0.04, 0), (0.04, 0)), easing="easeInOutSine", direction="kiri ke kanan",
        emotions=["mengamati", "maju"], example="Menyusuri rak arsip.", reason="Membaca ruang secara berurutan."),
    "tilt_up": cam("Tilt ke atas", pan=((0, 0.05), (0, -0.04)), easing="easeInOutSine", direction="bawah ke atas",
        emotions=["kagum", "ancaman di atas"], example="Dari geladak naik ke tiang dan layar kosong.", reason="Mengungkap tinggi/skala."),
    "tilt_down": cam("Tilt ke bawah", pan=((0, -0.04), (0, 0.05)), easing="easeInOutSine", direction="atas ke bawah",
        emotions=["turun", "menemukan"], example="Dari langit ke air yang gelap.", reason="Mengantar mata ke bawah, ke bukti."),
    "lateral_tracking": cam("Lateral tracking", pan=((-0.05, 0), (0.05, 0)), easing="easeInOutSine", breathing=0.2, direction="menyamping",
        emotions=["mengikuti", "perjalanan"], example="Mengikuti siluet berjalan di dermaga.", reason="Parallax kuat memberi kedalaman."),
    "vertical_tracking": cam("Vertical tracking", pan=((0, 0.06), (0, -0.06)), easing="easeInOutSine", direction="vertikal",
        emotions=["naik", "turun ke kedalaman"], example="Turun di tangga mercusuar.", reason="Ruang vertikal 9:16 dimanfaatkan."),
    "orbital_camera": cam("Orbit perlahan", pan=((-0.03, 0), (0.03, 0)), rot=(-1.2, 1.2), easing="easeInOutSine", direction="mengitari subjek",
        emotions=["menimbang", "teka-teki"], validity=["fact", "interpretation"], example="Mengitari meja berisi bukti.",
        reason="Satu objek dilihat dari sudut yang bergeser."),
    "handheld_shake": cam("Handheld shake", handheld=1.0, breathing=0.0, intensity=0.8, direction="acak",
        emotions=["panik", "kacau"], validity=["interpretation", "myth"], example="Momen badai yang dibayangkan.",
        reason="Kekacauan subjektif.", avoid="Jangan untuk fakta atau scene bacaan."),
    "subtle_camera_breathing": cam("Subtle camera breathing", breathing=1.0, move=0.0, direction="napas halus",
        emotions=["tenang", "waspada"], example="Hold pada lokasi kosong.", reason="Frame hidup tanpa terasa bergerak."),
    "locked_off": cam("Locked off", breathing=0.0, move=0.0, intensity=0.1, direction="diam",
        emotions=["dingin", "klinis", "pertanyaan"], validity=["fact", "question"], example="Dokumen resmi ditahan diam.",
        reason="Diam total memberi bobot pada informasi."),
    "hidden_observer_camera": cam("Kamera pengintip", zoom=(1.05, 1.08), pan=((0.02, 0.01), (0.01, 0.0)), handheld=0.25, breathing=0.3,
        direction="mengintip dari balik objek", emotions=["diawasi", "curiga"], validity=["interpretation", "theory"],
        example="Mengintip kabin dari balik pintu.", reason="Penonton merasa sedang mengamati diam-diam."),
    "reveal_from_behind_object": cam("Reveal dari balik objek", zoom=(1.04, 1.0), pan=((0.06, 0), (0, 0)), easing="easeOutQuint",
        direction="bergeser keluar dari foreground", emotions=["penemuan"], example="Kamera keluar dari balik tiang, memperlihatkan dek.",
        reason="Foreground obstruction membuka informasi secara bertahap."),
    "rack_focus": cam("Rack focus", focus=(0.95, 0.55), dof=0.9, breathing=0.3, move=0.6, delay=0.8, easing="easeInOutSine",
        direction="fokus pindah dekat→jauh", emotions=["menyadari", "petunjuk"], validity=["fact", "question"],
        example="Fokus pindah dari tali ke sekoci yang hilang.", reason="Mengarahkan mata tanpa menggerakkan kamera."),
    "sudden_zoom": cam("Zoom mendadak", zoom=(1.0, 1.16), toward=0.4, easing="easeOutQuint", move=0.12, delay=0.3, intensity=0.9,
        direction="masuk cepat", emotions=["kejut"], validity=["fact", "question"], example="Satu kali pada hook.",
        reason="Aksen ritme di hook.", avoid="Maksimal satu kali per video."),
    "parallax_drift": cam("Parallax drift", pan=((-0.025, 0.005), (0.025, -0.005)), easing="easeInOutSine", breathing=0.25,
        direction="menyamping halus", emotions=["melayang", "kenangan"], example="Lanskap kabut berlapis.",
        reason="Kedalaman terbaca dari beda kecepatan layer."),
    "map_trace_camera": cam("Map trace (overhead)", zoom=(1.12, 1.18), toward=0.6, pan=((-0.06, 0.04), (0, 0)), easing="easeInOutSine",
        direction="mengikuti rute di peta", emotions=["investigasi"], validity=["fact", "theory"],
        example="Mengikuti garis rute New York → Azores.", reason="Kamera ikut garis yang sedang digambar."),
    "first_person_flashlight": cam("First-person flashlight", zoom=(1.04, 1.06), handheld=0.45, breathing=0.4, direction="subjektif",
        emotions=["takut", "mencari"], validity=["interpretation"], example="Menyusuri lorong kapal dengan senter.",
        reason="Penonton menjadi pencari.", avoid="Jangan untuk fakta yang tidak punya saksi."),
    "overhead_evidence_camera": cam("Overhead evidence", zoom=(1.02, 1.06), toward=0.35, breathing=0.2, easing="easeInOutSine",
        direction="tegak lurus dari atas", emotions=["analitis"], validity=["fact"], example="Meja bukti: log, kompas, foto.",
        reason="Sudut forensik, rapi dan terbaca."),
    "underwater_drift": cam("Underwater drift", pan=((-0.02, 0.02), (0.02, -0.01)), rot=(-0.8, 0.8), breathing=0.8, easing="easeInOutSine",
        direction="melayang", emotions=["tenggelam", "sunyi"], validity=["interpretation", "theory"], example="Kapal karam di dasar.",
        reason="Gerak lambat seperti arus."),
    "cinematic_push": cam("Cinematic push", zoom=(1.0, 1.05), toward=0.25, easing="easeInOutCubic", breathing=0.3, delay=0.4,
        direction="masuk halus lalu settle", emotions=["fokus"], example="Mendekati kapal di kabut.",
        reason="Push pendek yang berhenti sebelum scene selesai, memberi ruang tahan."),
    "cinematic_pull": cam("Cinematic pull", zoom=(1.06, 1.0), toward=0.0, easing="easeInOutCubic", breathing=0.3, delay=0.3,
        direction="mundur halus", emotions=["melepas", "kesimpulan"], example="Mundur dari pertanyaan terakhir.", reason="Penutup yang tenang."),
    "restrained_handheld": cam("Restrained handheld", handheld=0.35, breathing=0.2, move=0.0, direction="getar kecil",
        emotions=["tegang", "dokumenter"], validity=["fact", "interpretation"], example="Kesaksian awak Dei Gratia.",
        reason="Kesan kamera dokumenter tanpa kacau."),
    "focus_shift": cam("Focus shift", focus=(0.3, 0.75), dof=0.7, breathing=0.3, move=0.5, delay=1.0, easing="easeInOutSine",
        direction="fokus jauh→dekat", emotions=["menyadari"], example="Fokus berpindah dari laut ke tali di foreground.",
        reason="Fokus mengikuti kalimat narasi."),
    "camera_stops_before_object": cam("Berhenti sebelum objek", zoom=(1.0, 1.06), toward=0.18, move=0.55, easing="easeOutQuint",
        direction="masuk lalu berhenti", emotions=["ragu", "tertahan"], validity=["question", "theory"],
        example="Kamera berhenti sebelum pintu kabin terbuka.", reason="Menahan jawaban dari penonton."),
    "follow_light": cam("Kamera mengikuti cahaya", pan=((-0.03, 0.02), (0.02, -0.01)), toward=0.3, easing="easeInOutSine",
        direction="mengikuti sapuan cahaya", emotions=["harapan", "petunjuk"], example="Sapuan cahaya mercusuar.",
        reason="Cahaya dan kamera membawa mata ke tempat yang sama."),
    "push_to_detail": cam("Push to detail", zoom=(1.03, 1.12), toward=0.55, move=0.7, delay=0.5, easing="easeInOutCubic",
        direction="masuk ke detail kecil", emotions=["teliti"], validity=["fact"], example="Masuk ke angka di papan log.",
        reason="Detail kecil sebagai bukti."),
    "slow_reveal_drift": cam("Slow reveal drift", zoom=(1.03, 1.0), pan=((0, 0.03), (0, 0)), easing="easeOutQuint",
        direction="turun pelan membuka frame", emotions=["misteri terbuka"], example="Kabut membuka, kamera turun sedikit.",
        reason="Reveal tanpa zoom."),
}

# --------------------------------------------------------------------------- motion presets


def mot(label, typ, category, reason, *, channels=None, use_for=(), avoid="", easing="easeInOutSine", intensity=0.6,
        delay=0.0, ramp=1.0, duration="loop", overshoot=0.0, settle=0.0, motion_blur=False, start=None, end=None, **params):
    d = {"label": label, "type": typ, "category": category, "reason": reason, "use_for": list(use_for), "avoid": avoid,
         "easing": easing, "intensity": intensity, "delay": delay, "ramp": ramp, "duration": duration,
         "overshoot": overshoot, "settle": settle, "motion_blur": motion_blur,
         "start": start or {}, "end": end or {}}
    if channels is not None:
        d["channels"] = channels
    d.update(params)
    return d


def osc(prop, amp, period, phase=0.0, lag=0.0):
    return {"prop": prop, "amp": amp, "period": period, "phase": phase, "lag": lag}


def drift(prop, velocity):
    return {"prop": prop, "velocity": velocity}


def nz(prop, amp, speed, seed=0):
    return {"prop": prop, "amp": amp, "speed": speed, "seed": seed}


ANIM = {
    # ---- professional motion system
    "subtle_camera_breathing": mot("Subtle camera breathing", "oscillate", "camera", "Frame terasa hidup tanpa gerak yang disadari.",
        channels=[osc("zoom", 0.004, 7.1), osc("x", 0.0015, 9.3, 0.3), osc("y", 0.002, 8.2, 0.6)], use_for=["camera"]),
    "layered_parallax": mot("Layered parallax", "oscillate", "depth", "Layer bergeser sedikit berbeda sehingga kedalaman terbaca.",
        channels=[osc("x", 0.006, 14.0)], use_for=["midground", "foreground"], intensity=0.5, ramp=2.0),
    "foreground_occlusion": mot("Foreground occlusion", "envelope", "depth", "Benda dekat melintas dan menutup frame sebentar, memberi lapisan.",
        delta={"x": 0.35}, mode="out", duration=6.0, easing="easeInOutSine", use_for=["foreground"], start={"x": 0}, end={"x": 0.35}),
    "slow_reveal": mot("Slow reveal", "envelope", "reveal", "Objek muncul dari gelap dan blur, tidak langsung.",
        delta={"opacity": -1.0, "blur": 6.0, "y": 0.008}, mode="in", duration=2.2, easing="easeOutQuint", delay=0.3,
        use_for=["subject", "evidence"], start={"opacity": 0, "blur": 6}, end={"opacity": 1, "blur": 0}),
    "secondary_motion": mot("Secondary motion", "oscillate", "secondary", "Detail kecil yang bergerak setelah gerakan utama.",
        channels=[osc("rotation", 0.6, 4.8, 0, 0.25)], delay=0.25, use_for=["subject", "midground"]),
    "environmental_motion": mot("Environmental motion", "drift", "environment", "Dunia tetap bergerak walau subjek diam.",
        channels=[drift("offset_x", 0.006)], easing="linear", ramp=0, use_for=["atmosphere", "midground"]),
    "focus_shift": mot("Focus shift (layer)", "envelope", "focus", "Layer berpindah dari blur ke tajam saat narasi menyebutnya.",
        delta={"blur": 5.0}, mode="in", duration=1.6, delay=0.8, easing="easeInOutSine", use_for=["evidence", "subject"]),
    "light_sweep": mot("Light sweep", "envelope", "light", "Sapuan cahaya membawa mata ke focal point.",
        delta={"x": -0.6}, mode="in", duration=3.5, easing="easeInOutSine", use_for=["light"]),
    "atmospheric_drift": mot("Atmospheric drift", "drift", "atmosphere", "Kabut/partikel bergerak paling lambat, linear.",
        channels=[drift("offset_x", 0.004)], easing="linear", ramp=0, use_for=["atmosphere"]),
    "object_settle": mot("Object settle", "envelope", "reveal", "Objek mendarat dan diam dengan overshoot kecil.",
        delta={"scale": 0.03, "y": -0.006}, mode="in", duration=1.2, easing="gentleSpring", overshoot=0.08, settle=0.6,
        use_for=["evidence", "subject"]),
    "delayed_follow_through": mot("Delayed follow-through", "oscillate", "secondary", "Bagian lunak mengikuti gerak utama dengan terlambat.",
        channels=[osc("rotation", 0.5, 7.2, 0, 0.35)], delay=0.3, use_for=["subject"]),
    "gentle_ship_roll": mot("Gentle ship roll", "oscillate", "ship", "Kapal mengapung, naik-turun sangat halus.",
        channels=[osc("rotation", 1.1, 7.2), osc("y", 0.0035, 5.3, 0.2)], intensity=0.7, ramp=1.5, use_for=["subject"],
        avoid="Jangan dipakai bersama roda kemudi berputar sendiri."),
    "cloth_sway": mot("Cloth sway", "oscillate", "secondary", "Layar/kain mengikuti angin dengan terlambat.",
        channels=[osc("rotation", 1.4, 7.2, 0, 0.4), osc("x", 0.002, 3.1, 0.3)], delay=0.3, use_for=["subject", "midground"]),
    "rope_sway": mot("Rope sway", "oscillate", "secondary", "Tali bergerak kecil, terlambat dari badan kapal.",
        channels=[osc("rotation", 1.8, 5.4, 0, 0.3)], delay=0.2, use_for=["foreground", "midground"]),
    "lantern_flicker": mot("Lantern flicker", "flicker", "light", "Lampu minyak berkedip tidak beraturan.",
        amount=0.35, speed=5.0, ramp=0, use_for=["light"]),
    "paper_flutter": mot("Paper flutter", "oscillate", "object", "Kertas bergerak oleh angin halus.",
        channels=[osc("rotation", 0.8, 2.3), osc("y", 0.0015, 1.7, 0.3)], use_for=["evidence"]),
    "fog_depth_motion": mot("Fog depth motion", "drift", "atmosphere", "Kabut dengan kecepatan berbeda per kedalaman.",
        channels=[drift("offset_x", 0.008)], easing="linear", ramp=0, use_for=["atmosphere"]),
    "wave_motion": mot("Wave motion", "drift", "water", "Ombak bergerak konstan dan mengayun.",
        channels=[drift("offset_x", 0.012)], easing="linear", ramp=0, use_for=["midground"]),
    "dust_motion": mot("Dust motion", "drift", "atmosphere", "Debu melayang pelan.",
        channels=[drift("offset_x", 0.004), drift("y", -0.0025)], easing="linear", ramp=0, use_for=["atmosphere"]),
    "shadow_pass": mot("Shadow pass", "envelope", "light", "Bayangan melintas perlahan, memberi rasa ada yang lewat.",
        delta={"x": 0.8}, mode="out", duration=5.0, easing="easeInOutSine", use_for=["light", "foreground"]),
    "light_flicker": mot("Light flicker", "flicker", "light", "Cahaya berkedip lembut (bulan di balik awan, listrik).",
        amount=0.18, speed=1.6, ramp=0, use_for=["light"]),
    "silhouette_hold": mot("Silhouette hold", "oscillate", "character", "Siluet diam tapi bernapas.",
        channels=[osc("scale", 0.004, 4.2), osc("y", -0.0008, 4.2)], use_for=["character"]),
    "restrained_handheld": mot("Restrained handheld", "noise", "camera", "Getar kamera dokumenter kecil.",
        channels=[nz("x", 0.0025, 0.6, 1), nz("y", 0.002, 0.55, 2), nz("rotation", 0.18, 0.5, 3)], use_for=["camera"]),
    "cinematic_push": mot("Cinematic push (layer)", "envelope", "camera", "Subjek membesar halus lalu settle.",
        delta={"scale": -0.04}, mode="in", duration=4.0, easing="easeInOutCubic", use_for=["subject"]),
    "cinematic_pull": mot("Cinematic pull (layer)", "envelope", "camera", "Subjek mengecil halus lalu settle.",
        delta={"scale": 0.04}, mode="in", duration=4.0, easing="easeInOutCubic", use_for=["subject"]),
    # ---- object presets
    "floating_dust": mot("Floating dust", "drift", "atmosphere", "Partikel debu di sinar cahaya.",
        channels=[drift("offset_x", 0.003), drift("y", -0.002)], easing="linear", ramp=0, use_for=["atmosphere"]),
    "flickering_lantern": mot("Flickering lantern", "flicker", "light", "Api lampu minyak.", amount=0.4, speed=6.0, ramp=0, use_for=["light"]),
    "breathing_fog": mot("Breathing fog", "oscillate", "atmosphere", "Kabut menebal dan menipis.",
        channels=[osc("opacity", 0.15, 9.0)], use_for=["atmosphere"]),
    "rolling_wave": mot("Rolling wave", "oscillate", "water", "Ombak mengayun naik-turun.",
        channels=[osc("y", 0.004, 4.6), osc("offset_x", 0.01, 9.0, 0.25)], use_for=["midground"]),
    "swaying_rope": mot("Swaying rope", "oscillate", "secondary", "Tali menggantung berayun.",
        channels=[osc("rotation", 2.2, 4.4, 0, 0.3)], delay=0.2, use_for=["foreground"]),
    "turning_ship_wheel": mot("Ship wheel drift", "oscillate", "ship", "Roda kemudi bergeser sedikit mengikuti ombak (tidak berputar sendiri).",
        channels=[osc("rotation", 3.0, 7.2, 0, 0.5)], use_for=["subject"], avoid="Jangan berputar penuh kecuali narasi menyebutnya."),
    "moving_shadow": mot("Moving shadow", "oscillate", "light", "Bayangan bergeser perlahan mengikuti ayunan lampu.",
        channels=[osc("x", 0.01, 7.2, 0, 0.2), osc("rotation", 1.2, 7.2, 0, 0.2)], use_for=["light"]),
    "flickering_radio": mot("Flickering radio", "flicker", "light", "Lampu radio tidak stabil.", amount=0.5, speed=9.0, ramp=0, use_for=["light", "evidence"]),
    "ink_spread": mot("Ink spread", "envelope", "object", "Tinta menyebar sedikit.", delta={"scale": -0.3, "opacity": -1.0},
        mode="in", duration=2.5, easing="easeOutQuint", use_for=["evidence"]),
    "candle_extinguish": mot("Candle extinguish", "envelope", "light", "Cahaya padam perlahan.", delta={"opacity_mul": 0.0},
        mode="out", duration=1.8, easing="easeInCubic", use_for=["light"]),
    "clock_stop": mot("Clock stop", "spin_settle", "object", "Jarum jam berhenti dengan getar kecil.", amp=8.0, decay=3.0, freq=1.4, use_for=["evidence"]),
    "water_drip": mot("Water drip", "oscillate", "water", "Tetes air jatuh berulang.", channels=[osc("opacity", 0.4, 2.6)], use_for=["foreground"]),
    "distant_light": mot("Distant light", "flicker", "light", "Cahaya jauh yang tidak pasti.", amount=0.45, speed=0.9, ramp=0, use_for=["light"]),
    "signal_pulse": mot("Signal pulse", "oscillate", "light", "Denyut sinyal radio/mercusuar.",
        channels=[osc("opacity", 0.35, 1.8), osc("scale", 0.03, 1.8)], use_for=["light"]),
    "grain_flicker": mot("Grain flicker", "flicker", "texture", "Butiran film berkedip.", amount=0.3, speed=14.0, ramp=0, use_for=["overlay"]),
    "film_jitter": mot("Film jitter", "noise", "texture", "Gambar arsip sedikit goyah.",
        channels=[nz("x", 0.0015, 8.0, 4), nz("y", 0.0015, 8.0, 5)], ramp=0, use_for=["evidence", "background"]),
    "object_reveal": mot("Object reveal", "envelope", "reveal", "Objek muncul perlahan dari bayangan.",
        delta={"opacity": -1.0, "blur": 3.0}, mode="in", duration=1.6, easing="easeOutQuint", use_for=["evidence", "subject"]),
    "object_disappear": mot("Object disappear", "envelope", "reveal", "Objek memudar hilang.",
        delta={"opacity": -1.0, "blur": 4.0}, mode="out", duration=1.6, easing="easeInCubic", use_for=["subject", "character"]),
    "silhouette_crossing": mot("Silhouette crossing", "envelope", "character", "Siluet melintas jauh tanpa wajah.",
        delta={"x": 0.5}, mode="out", duration=6.0, easing="easeInOutSine", use_for=["character"]),
    "smoke_rise": mot("Smoke rise", "drift", "atmosphere", "Asap naik dan bergoyang.",
        channels=[drift("y", -0.01), drift("offset_x", 0.003)], easing="linear", ramp=0, use_for=["atmosphere"]),
    "page_turn": mot("Page turn", "envelope", "object", "Halaman berganti.", delta={"rotation": -8.0, "opacity": -1.0, "x": -0.05},
        mode="in", duration=0.9, easing="easeOutCubic", use_for=["evidence"]),
    "map_route_trace": mot("Map route trace", "keyframe", "map", "Garis rute digambar perlahan.",
        property="reveal", **{"from": 0.0, "to": 1.0}, duration=4.0, delay=0.5, easing="easeInOutSine", use_for=["evidence"]),
    "photograph_come_alive": mot("Photograph come alive", "oscillate", "object", "Foto lama bernapas sangat halus.",
        channels=[osc("scale", 0.006, 6.0), osc("rotation", 0.3, 8.0)], use_for=["evidence"]),
    "text_handwriting_reveal": mot("Handwriting reveal", "keyframe", "object", "Tulisan muncul seperti ditulis.",
        property="reveal", **{"from": 0.0, "to": 1.0}, duration=2.5, delay=0.3, easing="linear", use_for=["evidence"]),
    "debris_float": mot("Debris float", "oscillate", "water", "Puing mengapung.",
        channels=[osc("y", 0.005, 5.5), osc("rotation", 3.0, 8.0, 0.2), osc("x", 0.004, 11.0)], use_for=["midground"]),
    "rain_on_window": mot("Rain on window", "drift", "weather", "Hujan di kaca.", channels=[drift("offset_y", 0.25)],
        easing="linear", ramp=0, use_for=["foreground", "atmosphere"]),
    "lightning_flash": mot("Lightning flash", "flash", "weather", "Kilat sekejap menerangi siluet.", times=[1.2, 1.45],
        amount=0.9, decay=9.0, use_for=["light"]),
    "door_slow_open": mot("Door slow open", "envelope", "object", "Pintu terbuka pelan.", delta={"x": -0.12},
        mode="out", duration=4.0, easing="easeInOutCubic", use_for=["foreground", "midground"]),
    "curtain_move": mot("Curtain move", "oscillate", "secondary", "Tirai bergerak tertiup.",
        channels=[osc("x", 0.004, 5.0, 0, 0.3), osc("rotation", 0.8, 5.0, 0.1, 0.3)], use_for=["foreground"]),
    "boat_drift": mot("Boat drift", "oscillate", "water", "Sekoci terombang-ambing menjauh.",
        channels=[osc("y", 0.004, 4.0), osc("rotation", 2.0, 5.5, 0.2)], use_for=["subject"]),
    "ship_roll": mot("Ship roll (stronger)", "oscillate", "ship", "Kapal di laut berat.",
        channels=[osc("rotation", 2.4, 6.0), osc("y", 0.006, 4.4, 0.2)], use_for=["subject"]),
    "rope_snap": mot("Rope snap", "spin_settle", "object", "Tali putus lalu berayun dan diam.", amp=14.0, decay=2.5, freq=0.9, use_for=["foreground"]),
    "compass_spin": mot("Compass spin", "spin_settle", "object", "Jarum kompas berputar lalu tenang.", amp=40.0, decay=1.4, freq=0.8, use_for=["evidence"]),
    "needle_stop": mot("Needle stop", "spin_settle", "object", "Jarum berhenti mendadak dengan getar kecil.", amp=6.0, decay=5.0, freq=2.5, use_for=["evidence"]),
}


def main():
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    with open(os.path.join(ROOT, "data", "camera_presets.json"), "w") as f:
        json.dump(CAMERA, f, ensure_ascii=False, indent=1)
    with open(os.path.join(ROOT, "data", "animation_presets.json"), "w") as f:
        json.dump(ANIM, f, ensure_ascii=False, indent=1)
    print(len(CAMERA), "camera presets;", len(ANIM), "animation presets")


if __name__ == "__main__":
    main()
