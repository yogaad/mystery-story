"""Phase-1 demo: one layered sea/ship scene built from presets (placeholder art).

Layers (draw order): sky, moon, moon glow, back fog, far sea, moon reflection,
mid waves, ship rigging, ship hull, front waves, front fog, spray, hanging rope,
dark rail, vignette, label. Camera: slow push toward the ship + breathing.
"""
from . import models
from .compile import compile_scene

PH = "placeholder/"


def demo_scene(duration=9.0):
    L = models.new_layer
    sc = models.new_scene(1, narration="Kapal ini masih berlayar. Tapi tak ada satu pun manusia di atasnya.",
                          validity="interpretation", duration=duration, beat="hook")
    sc["evidence_level"] = "unknown"
    sc["intensity"] = 7
    sc["background"] = {"dict_id": None, "kit": "sea_night_ship", "description": "Laut malam, kapal tanpa awak di kabut (DEMO engine)"}
    sc["layers"] = [
        L("sky", "background", PH + "sky_night.png", width=1.22, position=[0.5, 0.36], depth=0.02),
        L("moon", "background", PH + "moon.png", width=0.17, position=[0.73, 0.2], depth=0.04),
        L("moon_glow", "light", PH + "moon_glow.png", width=0.75, position=[0.73, 0.2], depth=0.04, blend="screen",
          presets=[{"name": "light_flicker", "intensity": 1.0}]),
        L("fog_back", "atmosphere", PH + "fog_back.png", width=2.0, position=[0.5, 0.47], depth=0.15, tile=True, opacity=0.55,
          presets=[{"name": "atmospheric_drift", "intensity": 0.8}, {"name": "breathing_fog", "intensity": 0.6}]),
        L("sea_far", "background", PH + "sea_far.png", width=1.3, anchor=[0.5, 0.0], position=[0.5, 0.505], depth=0.2),
        L("moon_reflection", "light", PH + "moon_reflection.png", width=0.42, anchor=[0.5, 0.0], position=[0.73, 0.51],
          depth=0.22, blend="screen", opacity=0.8, presets=[{"name": "light_flicker", "intensity": 1.4}]),
        L("waves_mid", "midground", PH + "sea_waves_mid.png", width=2.0, anchor=[0.5, 0.0], position=[0.5, 0.56], depth=0.4,
          tile=True, opacity=0.85, presets=[{"name": "wave_motion", "intensity": 0.6}, {"name": "rolling_wave", "intensity": 0.5}]),
        L("ship_rigging", "subject", PH + "ship_rigging.png", name="Layar & tali", width=0.8, anchor=[0.5, 0.78],
          position=[0.45, 0.648], depth=0.55, visibility="silhouette",
          presets=[{"name": "gentle_ship_roll", "intensity": 0.7, "delay": 0.0}, {"name": "cloth_sway", "intensity": 0.6}]),
        L("ship_hull", "subject", PH + "ship_hull.png", name="Kapal", width=0.8, anchor=[0.5, 0.78],
          position=[0.45, 0.648], depth=0.55, visibility="silhouette",
          presets=[{"name": "gentle_ship_roll", "intensity": 0.7}]),
        L("waves_front", "midground", PH + "sea_waves_mid.png", width=2.3, anchor=[0.5, 0.0], position=[0.5, 0.632],
          depth=0.62, tile=True, offset=[0.37, 0.0], presets=[{"name": "wave_motion", "intensity": 0.9}, {"name": "rolling_wave", "intensity": 0.7}]),
        L("fog_front", "atmosphere", PH + "fog_front.png", width=2.2, position=[0.5, 0.66], depth=0.8, tile=True, opacity=0.42,
          presets=[{"name": "fog_depth_motion", "intensity": 1.6}, {"name": "breathing_fog", "intensity": 1.0}]),
        L("spray", "atmosphere", PH + "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=0.9, tile=True, opacity=0.5,
          presets=[{"name": "dust_motion", "intensity": 1.0}]),
        L("rope", "foreground", PH + "foreground_rope.png", width=0.2, anchor=[0.5, 0.0], position=[0.09, -0.02], depth=1.15,
          presets=[{"name": "swaying_rope", "intensity": 0.6}]),
        L("rail", "foreground", PH + "foreground_rail.png", width=1.3, anchor=[0.5, 1.0], position=[0.5, 1.03], depth=1.2,
          presets=[{"name": "layered_parallax", "intensity": 0.4}]),
        L("vignette", "light", PH + "vignette.png", width=1.0, position=[0.5, 0.5], depth=0.0, blend="multiply"),
        L("label", "overlay", None, type="text", text="DEMO ENGINE · PLACEHOLDER ART", position=[0.5, 0.06], size=0.022,
          color="#c9d3d6", opacity=0.75, tracking=0.12, enter={"preset": "slow_reveal", "start": 0.2}),
    ]
    sc["camera"] = {"preset": "cinematic_push", "intensity": 1.0, "keyframes": [], "motions": []}
    sc["staging"] = {
        "focal_point": "ship_hull", "visual_question": "Di mana orang-orangnya?",
        "eye_path": "bulan → kapal → dek kosong di foreground",
        "foreground_shape": "pagar dek gelap dan tali di kiri", "background_depth": "langit, kabut belakang, laut jauh",
        "primary_motion": "camera cinematic_push ke kapal", "secondary_motion": "layar terlambat 0.35 s, tali berayun, kabut drift",
        "emotional_pause": "tahan 1.5 s terakhir",
    }
    sc["grade"] = {"saturation": 0.8, "tint": "#9fb7bd", "tint_opacity": 0.18}
    sc["color_palette"] = ["#0b141a", "#22404a", "#9fb7bd", "#e3e6dc"]
    sc["atmosphere"] = {"mood": "sunyi, dingin", "fog_density": 0.5, "particles": "spray", "weather": "tenang"}
    sc["lighting"] = {"key": "cahaya bulan dari kanan atas", "temperature": "cool", "flicker": True}
    sc["subtitles"]["auto"] = False
    sc["subtitles"]["chunks"] = [
        {"text": "Kapal ini masih berlayar.", "start": 0.6, "end": 3.6},
        {"text": "Tapi tak ada satu pun manusia di atasnya.", "start": 3.9, "end": 8.6},
    ]
    sc["image_prompt"] = ("2D layered illustration, cinematic documentary, empty two-masted brigantine at sea at night, "
                          "moonlight, fog layers, dark deck rail foreground, muted teal palette, silhouette, vertical 9:16, no people")
    sc["animation_prompt"] = ("slow cinematic push toward ship, ship rolls gently, sails lag 0.35s, rope sways, "
                              "back fog drifts slower than front fog, moonlight flickers softly")
    sc["sound_effects"] = [{"sound_id": "wood_creak_01", "start": 2.2, "volume": 0.45, "role": "primary"}]
    sc["ambience"] = [{"sound_id": "ocean_calm_night", "volume": 0.2}]
    sc["transition_out"] = {"type": "cut", "duration": 0.0}
    return compile_scene(sc)


def demo_project():
    p = models.new_project("Demo engine laut kapal", "Demo scene berlapis untuk menguji engine animasi")
    p["id"] = "demo-engine"
    p["scenes"] = [demo_scene()]
    models.normalize_project(p)
    return p
