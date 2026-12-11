"""Build data/scene_kits.json (30 layered backgrounds) and data/object_library.json.

A kit is a reusable layered environment: background, midground, (optional default
subject), foreground obstruction, atmosphere and light layers, each with depth,
blend and motion presets. Applying a kit to a scene replaces the layers that came
from a kit and keeps the user's own subject/evidence/character layers.
All art referenced is PLACEHOLDER art in assets/placeholder/ (replace with final art).
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = "placeholder/"


def A(id, role, asset, **kw):
    """Layer with final art (path relative to assets/, not a placeholder)."""
    d = {"id": id, "role": role, "asset": asset}
    d.update(kw)
    return d


def L(id, role, asset, **kw):
    d = {"id": id, "role": role, "asset": P + asset if asset else None}
    d.update(kw)
    return d


def pr(*names, **inten):
    return [{"name": n, "intensity": inten.get(n, None)} if n in inten else {"name": n} for n in names]


# reusable atmosphere / light / finishing layers
def fog_back(op=0.5, y=0.47, speed=0.8):
    return L("fog_back", "atmosphere", "fog_back.png", width=2.0, position=[0.5, y], depth=0.15, tile=True, opacity=op,
             presets=[{"name": "atmospheric_drift", "intensity": speed}, {"name": "breathing_fog", "intensity": 0.6}])


def fog_front(op=0.4, y=0.66, speed=1.6):
    return L("fog_front", "atmosphere", "fog_front.png", width=2.2, position=[0.5, y], depth=0.8, tile=True, opacity=op,
             presets=[{"name": "fog_depth_motion", "intensity": speed}, {"name": "breathing_fog", "intensity": 1.0}])


def dust(op=0.45, depth=0.9):
    return L("dust", "atmosphere", "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=depth, tile=True, opacity=op,
             presets=[{"name": "dust_motion", "intensity": 0.8}])


def vignette(strength=1.0):
    return L("vignette", "light", "vignette.png", width=1.0, position=[0.5, 0.5], depth=0.0, blend="multiply", opacity=strength)


def grain():
    return L("grain", "light", "film_grain.png", width=2.0, position=[0.5, 0.5], depth=0.0, tile=True, blend="screen",
             opacity=0.25, presets=[{"name": "grain_flicker"}, {"name": "film_jitter", "intensity": 0.5}])


def sky(asset, y=0.36):
    return L("sky", "background", asset, width=1.22, position=[0.5, y], depth=0.02)


def sea(asset="sea_far.png", y=0.505):
    return L("sea", "background", asset, width=1.3, anchor=[0.5, 0.0], position=[0.5, y], depth=0.2)


def waves(id="waves_mid", y=0.56, depth=0.4, op=0.85, width=2.0, speed=0.6, offset=0.0):
    return L(id, "midground", "sea_waves_mid.png", width=width, anchor=[0.5, 0.0], position=[0.5, y], depth=depth, tile=True,
             opacity=op, offset=[offset, 0.0], presets=[{"name": "wave_motion", "intensity": speed}, {"name": "rolling_wave", "intensity": 0.6}])


def ship(x=0.45, y=0.648, width=0.8, roll="gentle_ship_roll", inten=0.7, tone=None):
    rig = L("ship_rigging", "subject", "ship_rigging.png", name="Layar & tali", width=width, anchor=[0.5, 0.78], position=[x, y],
            depth=0.55, visibility="silhouette", presets=[{"name": roll, "intensity": inten}, {"name": "cloth_sway", "intensity": 0.6}])
    hull = L("ship_hull", "subject", "ship_hull.png", name="Kapal", width=width, anchor=[0.5, 0.78], position=[x, y], depth=0.55,
             visibility="silhouette", presets=[{"name": roll, "intensity": inten}])
    return [rig, hull]


def rail():
    return [L("rope", "foreground", "foreground_rope.png", width=0.2, anchor=[0.5, 0.0], position=[0.09, -0.02], depth=1.15,
              presets=[{"name": "swaying_rope", "intensity": 0.6}]),
            L("rail", "foreground", "foreground_rail.png", width=1.3, anchor=[0.5, 1.0], position=[0.5, 1.03], depth=1.2,
              presets=[{"name": "layered_parallax", "intensity": 0.4}])]


def wall(asset):
    return L("wall", "background", asset, width=1.2, position=[0.5, 0.5], depth=0.1)


def table(asset="table_wood.png"):
    return L("table", "background", asset, width=1.2, position=[0.5, 0.5], depth=0.05)


GRADE = {
    "night": {"saturation": 0.8, "tint": "#9fb7bd", "tint_opacity": 0.18},
    "overcast": {"saturation": 0.75, "tint": "#a9b8ba", "tint_opacity": 0.15},
    "warm": {"saturation": 0.85, "tint": "#d9b27f", "tint_opacity": 0.12},
    "cold": {"saturation": 0.6, "tint": "#9eb3cc", "tint_opacity": 0.2},
    "neutral": {"saturation": 0.85, "tint": None, "tint_opacity": 0.0},
    "sunny": {"saturation": 1.0, "tint": "#ffe2b0", "tint_opacity": 0.05},
}


def kit(label, group, layers, *, grade="night", focal=None, camera=("cinematic_push", "slow_pull_out", "parallax_drift"),
        mood="", light="", palette=(), tags=(), fact_safe=True):
    return {"label": label, "group": group, "layers": layers, "grade": GRADE[grade], "focal_hint": focal,
            "camera_suggestions": list(camera), "mood": mood, "lighting": light, "color_palette": list(palette),
            "tags": list(tags), "fact_safe": fact_safe}


KITS = {
    "sea_night_ship": kit("Laut malam + kapal", "laut", [
        sky("sky_night.png"), L("moon", "background", "moon.png", width=0.17, position=[0.73, 0.2], depth=0.04),
        L("moon_glow", "light", "moon_glow.png", width=0.75, position=[0.73, 0.2], depth=0.04, blend="screen", presets=[{"name": "light_flicker"}]),
        fog_back(0.55), sea(), L("moon_reflection", "light", "moon_reflection.png", width=0.42, anchor=[0.5, 0.0], position=[0.73, 0.51], depth=0.22,
                                  blend="screen", opacity=0.8, presets=[{"name": "light_flicker", "intensity": 1.4}]),
        waves(), *ship(), waves("waves_front", 0.632, 0.62, 1.0, 2.3, 0.9, 0.37), fog_front(), dust(0.5), *rail(), vignette()],
        focal="ship_hull", mood="sunyi, dingin", light="bulan kanan atas", palette=("#0b141a", "#22404a", "#9fb7bd"), tags=("kapal", "laut", "malam", "ship", "sea")),
    "sea_day_ship": kit("Laut siang mendung + kapal", "laut", [
        sky("sky_overcast.png"), fog_back(0.5), sea("sea_day.png"), waves(op=0.7), *ship(0.52, 0.65, 0.72),
        waves("waves_front", 0.633, 0.62, 0.9, 2.3, 0.9, 0.37), fog_front(0.3), vignette(0.8)],
        grade="overcast", focal="ship_hull", mood="tenang tapi salah", light="siang mendung merata", palette=("#46525a", "#8a979b", "#c9cfcf"),
        tags=("kapal", "laut", "siang", "atlantik", "ship", "sea")),
    # final art (tools/art/scene_sets.py); layout shared by character scenes: rail cap y=0.535, ground y=0.705
    "ship_deck_empty": kit("Dek kapal kosong (kartun, tampak samping)", "kapal", [
        A("sky", "background", "scenes/ship_side/sky.png", width=1.2, anchor=[0.5, 0.0], position=[0.5, 0.0], depth=0.02),
        A("sea", "background", "scenes/ship_side/sea.png", width=1.2, anchor=[0.5, 0.0], position=[0.5, 0.0], depth=0.2),
        A("waves_mid", "midground", "scenes/ship_side/waves.png", width=1.0, anchor=[0.5, 0.0], position=[0.5, 0.462], depth=0.3,
          tile=True, opacity=0.6, offset=[0.0, 0.0], presets=[{"name": "wave_motion", "intensity": 0.5}]),
        A("shrouds", "midground", "scenes/ship_side/rigging.png", name="Layar, boom dan tali temali", width=1.2, anchor=[0.5, 0.0],
          position=[0.5, 0.0], depth=0.45),
        A("deck", "midground", "scenes/ship_side/deck.png", name="Pagar kapal dan dek", width=1.2, anchor=[0.5, 0.0], position=[0.5, 0.0],
          depth=0.5),
        A("davits", "midground", "scenes/objects/lifeboat_cradle_empty.png", name="Dua penyangga sekoci kosong", width=0.42,
          anchor=[0.5, 1.0], position=[0.765, 0.80], depth=0.5, visibility="clear"),
        A("rail", "foreground", "scenes/ship_side/fore_props.png", name="Gulungan tali dan tong (latar depan)", width=1.2,
          anchor=[0.5, 0.0], position=[0.5, 0.0], depth=1.2),
        vignette(0.45)],
        grade="sunny", focal="davits", mood="kosong di siang terang", light="matahari sore dari kanan, bayangan pagar di dek",
        palette=("#5f9bd0", "#c48a50", "#25304f", "#c8322a"), tags=("dek", "sekoci", "kosong", "deck", "lifeboat", "kartun"),
        camera=("locked_off", "slow_push_in", "lateral_tracking")),
    "open_sea_empty": kit("Laut lepas kosong", "laut", [
        sky("sky_overcast.png"), fog_back(0.6), sea("sea_day.png"), waves(op=0.8), waves("waves_front", 0.62, 0.65, 1.0, 2.3, 1.0, 0.4),
        fog_front(0.45), vignette()], grade="overcast", focal="fog_back", mood="hampa", tags=("laut", "kosong", "horizon", "sea"),
        camera=("slow_pull_out", "parallax_drift", "locked_off")),
    "open_sea_lifeboat": kit("Sekoci di laut lepas", "laut", [
        sky("sky_overcast.png"), fog_back(0.65), sea("sea_day.png"), waves(op=0.8),
        L("lifeboat", "subject", "lifeboat.png", name="Sekoci", width=0.16, position=[0.6, 0.57], depth=0.45, visibility="silhouette",
          presets=[{"name": "boat_drift", "intensity": 0.8}]),
        waves("waves_front", 0.62, 0.65, 1.0, 2.3, 1.0, 0.4), fog_front(0.5), vignette()], grade="cold", focal="lifeboat",
        mood="terombang-ambing", tags=("sekoci", "lifeboat", "laut", "meninggalkan kapal"), camera=("extreme_pull_out", "slow_push_in"), fact_safe=False),
    "storm_sea": kit("Laut badai", "laut", [
        sky("sky_night.png"), L("lightning", "light", "moon_glow.png", width=2.2, position=[0.4, 0.2], depth=0.03, blend="screen", opacity=0.0,
                                 presets=[{"name": "lightning_flash"}]),
        fog_back(0.7, speed=2.0), sea(), waves(op=0.95, speed=1.5), *ship(0.5, 0.65, 0.7, "ship_roll", 0.9),
        waves("waves_front", 0.625, 0.62, 1.0, 2.3, 1.8, 0.37),
        L("rain", "atmosphere", "rain_streaks.png", width=1.3, position=[0.5, 0.5], depth=0.95, tile=True, opacity=0.6, presets=[{"name": "rain_on_window"}]),
        vignette()], grade="cold", focal="ship_hull", mood="kacau", tags=("badai", "storm", "hujan", "waterspout"), camera=("restrained_handheld", "handheld_shake"), fact_safe=False),
    "cabin_lantern": kit("Kabin kapal, lampu minyak", "interior", [
        wall("cabin_wall.png"),
        L("window_view", "background", "cabin_window_view.png", width=0.3, position=[0.74, 0.32], depth=0.12),
        L("window", "midground", "cabin_window_frame.png", width=0.34, position=[0.74, 0.32], depth=0.15),
        L("shadow", "light", "shadow_shape.png", width=1.4, position=[0.45, 0.55], depth=0.2, blend="multiply", opacity=0.7, presets=[{"name": "moving_shadow"}]),
        L("table", "midground", "table_wood.png", width=1.3, anchor=[0.5, 0.0], position=[0.5, 0.7], depth=0.5),
        L("lantern", "subject", "lantern.png", name="Lampu minyak", width=0.22, anchor=[0.5, 0.0], position=[0.3, 0.38], depth=0.45,
          presets=[{"name": "swaying_rope", "intensity": 0.25}]),
        L("lantern_glow", "light", "warm_glow.png", width=0.9, position=[0.3, 0.47], depth=0.45, blend="screen", opacity=0.75,
          presets=[{"name": "lantern_flicker"}]),
        dust(0.35, 0.7), L("door", "foreground", "door_frame.png", width=1.4, position=[0.5, 0.5], depth=1.2, opacity=0.9), vignette()],
        grade="warm", focal="table", mood="ditinggalkan", light="lampu minyak berkedip", palette=("#2b1e14", "#6b4a2c", "#e0b070"),
        tags=("kabin", "cabin", "interior", "barang pribadi", "meja"), camera=("cinematic_push", "hidden_observer_camera", "rack_focus")),
    "cabin_doorway_dark": kit("Pintu kabin gelap", "interior", [
        wall("cabin_wall.png"), L("lantern_glow", "light", "warm_glow.png", width=0.7, position=[0.6, 0.5], depth=0.3, blend="screen", opacity=0.45,
                                   presets=[{"name": "flickering_lantern"}]),
        dust(0.3, 0.6), L("door", "foreground", "door_frame.png", width=1.5, position=[0.5, 0.5], depth=1.25, presets=[{"name": "door_slow_open", "intensity": 0.6}]),
        vignette()], grade="warm", focal="lantern_glow", tags=("pintu", "door", "kabin", "masuk"), camera=("reveal_from_behind_object", "first_person_flashlight")),
    "ship_hold_barrels": kit("Palka kapal, tong muatan", "kapal", [
        wall("basement_wall.png"),
        *[L("barrel_%d" % i, "midground", "barrel.png", width=0.22, anchor=[0.5, 1.0], position=[x, y], depth=d)
          for i, (x, y, d) in enumerate([(0.2, 0.62, 0.35), (0.4, 0.64, 0.38), (0.62, 0.63, 0.36), (0.82, 0.65, 0.4)])],
        L("barrel_front", "subject", "barrel.png", name="Tong alkohol", width=0.32, anchor=[0.5, 1.0], position=[0.44, 0.8], depth=0.6,
          presets=[{"name": "gentle_ship_roll", "intensity": 0.35}]),
        L("lantern", "midground", "lantern.png", name="Lentera gantung", width=0.12, anchor=[0.5, 0.0], position=[0.7, 0.18], depth=0.45,
          presets=[{"name": "rope_sway", "intensity": 0.7}]),
        L("beam_fg", "foreground", "foreground_rope.png", width=0.2, anchor=[0.5, 0.0], position=[0.1, -0.02], depth=1.15, opacity=0.9,
          presets=[{"name": "swaying_rope", "intensity": 0.25}]),
        L("light_shaft", "light", "light_beam.png", width=1.2, position=[0.75, 0.2], rotation=60, depth=0.3, blend="screen", opacity=0.5,
          presets=[{"name": "light_flicker"}]),
        dust(0.5, 0.75), vignette()], grade="warm", focal="barrel_front", mood="pengap", tags=("palka", "tong", "alkohol", "muatan", "barrel", "cargo")),
    "evidence_table_overhead": kit("Meja bukti (overhead)", "arsip", [
        table(), L("paper_tex", "light", "paper_texture.png", width=1.0, position=[0.5, 0.5], depth=0.0, blend="multiply", opacity=0.25),
        L("lamp_glow", "light", "warm_glow.png", width=1.2, position=[0.45, 0.42], depth=0.1, blend="screen", opacity=0.35, presets=[{"name": "light_flicker"}]),
        dust(0.25, 0.6), vignette()], grade="warm", focal=None, tags=("bukti", "evidence", "meja", "overhead"),
        camera=("overhead_evidence_camera", "push_to_detail", "rack_focus")),
    "map_table_overhead": kit("Peta di meja (overhead)", "peta", [
        table(), L("map", "midground", "paper_map.png", width=0.95, position=[0.5, 0.48], rotation=-2, depth=0.2),
        L("route", "evidence", "map_route.png", name="Rute", width=0.95, position=[0.5, 0.48], rotation=-2, depth=0.2,
          presets=[{"name": "map_route_trace"}]),
        L("compass", "evidence", "compass_body.png", name="Kompas", width=0.24, position=[0.8, 0.63], depth=0.4),
        L("compass_needle", "evidence", "compass_needle.png", name="Jarum kompas", width=0.24, position=[0.8, 0.63], depth=0.4,
          presets=[{"name": "compass_spin", "intensity": 0.3}]),
        L("lamp_glow", "light", "warm_glow.png", width=1.3, position=[0.4, 0.4], depth=0.1, blend="screen", opacity=0.3),
        vignette()], grade="warm", focal="route", tags=("peta", "map", "rute", "route", "azores", "navigasi", "menuju", "berangkat", "pelayaran", "jalur"),
        camera=("map_trace_camera", "overhead_evidence_camera")),
    "archive_room": kit("Ruang arsip", "arsip", [
        wall("archive_shelves.png"), L("light_shaft", "light", "light_beam.png", width=1.6, position=[0.85, 0.15], rotation=115, depth=0.2,
                                       blend="screen", opacity=0.45, presets=[{"name": "light_flicker"}]),
        dust(0.55, 0.7), L("shelf_fg", "foreground", "door_frame.png", width=1.6, position=[0.5, 0.5], depth=1.2, opacity=0.8), vignette()],
        grade="neutral", focal="light_shaft", tags=("arsip", "archive", "dokumen", "penyelidikan", "inquiry"), camera=("lateral_tracking", "pan_right", "slow_push_in")),
    "newspaper_desk": kit("Koran di meja", "arsip", [
        table(), L("newspaper", "evidence", "newspaper_page.png", name="Koran", width=0.8, position=[0.5, 0.47], rotation=3, depth=0.3,
                   presets=[{"name": "paper_flutter", "intensity": 0.3}]),
        L("paper_tex", "light", "paper_texture.png", width=1.0, position=[0.5, 0.5], depth=0.0, blend="multiply", opacity=0.3), vignette()],
        grade="warm", focal="newspaper", tags=("koran", "newspaper", "cerita", "fiksi", "laporan"), camera=("push_to_detail", "overhead_evidence_camera")),
    "radio_room": kit("Ruang radio", "interior", [
        wall("basement_wall.png"), L("panel", "midground", "radio_panel.png", width=1.0, position=[0.5, 0.45], depth=0.4),
        L("dial_glow", "light", "warm_glow.png", width=0.8, position=[0.5, 0.5], depth=0.4, blend="screen", opacity=0.5, presets=[{"name": "flickering_radio"}]),
        L("signal", "light", "moon_glow.png", width=0.5, position=[0.5, 0.36], depth=0.4, blend="screen", opacity=0.3, presets=[{"name": "signal_pulse"}]),
        dust(0.3, 0.7), vignette()], grade="cold", focal="panel", tags=("radio", "sinyal", "pesan", "sos", "transmisi"), camera=("slow_push_in", "rack_focus", "locked_off")),
    "lighthouse_island": kit("Mercusuar di pulau", "pantai", [
        sky("sky_night.png"), fog_back(0.5), sea(y=0.6), L("island", "midground", "lighthouse_island.png", width=0.85, anchor=[0.5, 1.0], position=[0.5, 0.78], depth=0.4),
        L("beam", "light", "light_beam.png", width=1.4, position=[0.53, 0.47], depth=0.4, blend="screen", opacity=0.0,
          keyframes=[{"property": "opacity", "from": 0.0, "to": 0.0, "start": 0, "end": 0.1}]),
        waves("waves_front", 0.72, 0.6, 1.0, 2.3, 1.0), fog_front(0.45, 0.7), vignette()], focal="island",
        mood="sepi, terisolasi", tags=("mercusuar", "lighthouse", "penjaga", "penjaga mercusuar"), camera=("slow_push_in", "extreme_pull_out", "locked_off")),
    # final art (tools/art/scene_sets.py); floor meets the wall at y=0.655, ground line y=0.70
    "lighthouse_stairs": kit("Ruang dalam mercusuar", "interior", [
        A("wall", "background", "scenes/lighthouse_room/room.png", width=1.2, anchor=[0.5, 0.0], position=[0.5, 0.0], depth=0.1),
        L("shadow_drift", "light", "shadow_shape.png", width=1.7, position=[0.42, 0.45], depth=0.25, blend="multiply", opacity=0.25,
          presets=[{"name": "moving_shadow"}]),
        A("glow", "light", "scenes/lighthouse_room/door_light.png", width=0.9, position=[0.86, 0.5], depth=0.3, blend="screen", opacity=0.45,
          presets=[{"name": "light_flicker", "intensity": 0.4}]),
        A("pegs", "evidence", "scenes/objects/peg_rail.png", name="Gantungan jas: dua kosong", width=0.42, anchor=[0.0, 0.0],
          position=[0.1, 0.34], depth=0.5),
        A("coat", "evidence", "scenes/objects/oilskin_one.png", name="Satu jas hujan tergantung", width=0.12, anchor=[0.5, 0.02],
          position=[0.173, 0.383], depth=0.5, presets=[{"name": "cloth_sway", "intensity": 0.3}]),
        dust(0.35, 0.7), vignette()],
        grade="overcast", focal="coat", tags=("mercusuar", "interior", "jas", "penjaga"), camera=("slow_push_in", "rack_focus", "locked_off")),
    "harbor_fog": kit("Pelabuhan berkabut", "pantai", [
        sky("sky_overcast.png"), fog_back(0.7), sea("sea_day.png", 0.55), L("pier", "midground", "harbor_pier.png", width=1.1, anchor=[0.5, 1.0], position=[0.45, 0.68], depth=0.45),
        waves("waves_front", 0.66, 0.6, 1.0, 2.3, 0.6), fog_front(0.55), vignette()], grade="overcast", focal="pier",
        tags=("pelabuhan", "harbor", "dermaga", "berangkat", "new york", "gibraltar"), camera=("lateral_tracking", "parallax_drift")),
    "forest_fog": kit("Hutan berkabut", "darat", [
        sky("sky_overcast.png"), fog_back(0.75), L("forest_back", "background", "forest_back.png", width=1.4, anchor=[0.5, 1.0], position=[0.5, 0.9], depth=0.25),
        fog_back(0.4, 0.6, 1.2) | {"id": "fog_mid"}, L("forest_mid", "midground", "forest_mid.png", width=1.6, anchor=[0.5, 1.0], position=[0.5, 1.02], depth=0.55),
        fog_front(0.5, 0.75), dust(0.3), vignette()], grade="cold", focal="forest_mid", tags=("hutan", "forest", "kabut", "jalan setapak"),
        camera=("parallax_drift", "lateral_tracking", "hidden_observer_camera")),
    "village_empty": kit("Desa kosong", "darat", [
        sky("sky_dusk.png"), fog_back(0.5), L("village", "midground", "village_houses.png", width=1.4, anchor=[0.5, 1.0], position=[0.5, 0.98], depth=0.45),
        fog_front(0.4, 0.72), dust(0.3), vignette()], grade="cold", focal="village", tags=("desa", "village", "kosong", "penduduk"), camera=("slow_push_in", "pan_right")),
    "cave_mouth": kit("Mulut gua", "darat", [
        wall("cave_wall.png"), L("glow", "light", "warm_glow.png", width=0.8, position=[0.5, 0.5], depth=0.3, blend="screen", opacity=0.3, presets=[{"name": "distant_light"}]),
        dust(0.4, 0.6), L("mouth", "foreground", "cave_mouth.png", width=1.5, position=[0.5, 0.5], depth=1.15), vignette()],
        grade="warm", focal="glow", tags=("gua", "cave", "lorong"), camera=("first_person_flashlight", "slow_push_in")),
    "basement_cellar": kit("Ruang bawah tanah", "interior", [
        wall("basement_wall.png"), L("glow", "light", "warm_glow.png", width=0.9, position=[0.35, 0.3], depth=0.3, blend="screen", opacity=0.45, presets=[{"name": "flickering_lantern"}]),
        L("shadow", "light", "shadow_shape.png", width=1.4, position=[0.6, 0.6], depth=0.2, blend="multiply", opacity=0.6, presets=[{"name": "shadow_pass"}]),
        dust(0.45, 0.7), vignette()], grade="warm", focal="glow", tags=("ruang bawah tanah", "basement", "gudang"), camera=("hidden_observer_camera", "slow_push_in")),
    "snow_slope_tent": kit("Lereng salju + tenda", "darat", [
        sky("sky_snow.png"), L("mountains", "background", "mountains_far.png", width=1.4, anchor=[0.5, 1.0], position=[0.5, 0.6], depth=0.15),
        fog_back(0.5, 0.52, 1.6), L("slope", "midground", "snow_slope.png", width=1.5, anchor=[0.5, 1.0], position=[0.5, 1.02], depth=0.4),
        L("tent", "subject", "tent_torn.png", name="Tenda sobek", width=0.5, anchor=[0.5, 1.0], position=[0.42, 0.72], depth=0.5),
        L("footprints", "evidence", "footprints.png", name="Jejak kaki", width=0.25, anchor=[0.5, 0.0], position=[0.62, 0.72], depth=0.55, opacity=0.8),
        L("snow", "atmosphere", "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=0.9, tile=True, opacity=0.8, presets=[{"name": "dust_motion", "intensity": 2.0}]),
        vignette()], grade="cold", focal="tent", tags=("salju", "snow", "gunung", "tenda", "tent", "pendaki", "ural", "dyatlov")),
    "arctic_ice_ships": kit("Es Arktik + kapal terjebak", "laut", [
        sky("sky_snow.png"), fog_back(0.5, 0.48), L("ice", "midground", "ice_field.png", width=1.5, anchor=[0.5, 1.0], position=[0.5, 1.0], depth=0.4),
        *[dict(l, position=[0.5, 0.6]) for l in ship(0.5, 0.6, 0.55, "gentle_ship_roll", 0.15)],
        L("snow", "atmosphere", "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=0.9, tile=True, opacity=0.7, presets=[{"name": "dust_motion", "intensity": 1.5}]),
        vignette()], grade="cold", focal="ship_hull", tags=("es", "ice", "arktik", "arctic", "ekspedisi", "franklin", "erebus", "terror")),
    "beach_south_sea": kit("Pantai laut selatan", "pantai", [
        sky("sky_dusk.png"), fog_back(0.4), sea("sea_day.png", 0.52), waves(y=0.58, op=0.8, speed=1.0),
        L("beach", "midground", "beach_sand.png", width=1.5, anchor=[0.5, 1.0], position=[0.5, 1.02], depth=0.5),
        L("jungle", "foreground", "jungle_edge.png", width=1.2, anchor=[0.0, 1.0], position=[-0.05, 1.0], depth=1.05, presets=[{"name": "curtain_move", "intensity": 0.5}]),
        fog_front(0.3, 0.62), vignette()], grade="warm", focal="sea", tags=("pantai", "beach", "laut selatan", "ombak", "legenda", "jawa")),
    "underwater_wreck": kit("Bangkai kapal bawah air", "laut", [
        L("deep", "background", "sky_night.png", width=1.25, position=[0.5, 0.5], depth=0.02),
        L("light_shaft", "light", "light_beam.png", width=1.8, position=[0.4, 0.05], rotation=80, depth=0.1, blend="screen", opacity=0.35, presets=[{"name": "light_flicker"}]),
        *[dict(l, rotation=18, position=[0.5, 0.82]) for l in ship(0.5, 0.82, 0.75, "debris_float", 0.2)],
        L("particles", "atmosphere", "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=0.8, tile=True, opacity=0.6, presets=[{"name": "debris_float"}, {"name": "dust_motion"}]),
        vignette()], grade="cold", focal="ship_hull", tags=("bawah air", "underwater", "karam", "wreck", "tenggelam"), camera=("underwater_drift",)),
    "empty_horizon_dusk": kit("Cakrawala senja kosong", "laut", [
        sky("sky_dusk.png"), fog_back(0.45), sea("sea_day.png"), waves(op=0.7, speed=0.4), fog_front(0.35), vignette()],
        grade="warm", focal="sky", tags=("cakrawala", "horizon", "akhir", "ending", "senja"), camera=("locked_off", "subtle_camera_breathing", "cinematic_pull")),
    "office_lamp": kit("Meja penyelidik + lampu", "arsip", [
        wall("basement_wall.png"), L("glow", "light", "warm_glow.png", width=1.0, position=[0.4, 0.45], depth=0.3, blend="screen", opacity=0.55, presets=[{"name": "light_flicker"}]),
        L("desk", "midground", "table_wood.png", width=1.3, anchor=[0.5, 0.0], position=[0.5, 0.58], depth=0.5),
        L("letter", "evidence", "letter.png", name="Surat/laporan", width=0.3, position=[0.55, 0.64], rotation=-6, depth=0.55,
          presets=[{"name": "paper_flutter", "intensity": 0.3}]), vignette()],
        grade="warm", focal="letter", tags=("penyelidik", "investigator", "laporan", "sidang", "inquiry", "kantor")),
    "dark_room_photo": kit("Ruang gelap + foto lama", "arsip", [
        L("black", "background", "basement_wall.png", width=1.2, position=[0.5, 0.5], depth=0.05, opacity=0.4),
        L("photo", "evidence", "photo_old.png", name="Foto lama", width=0.55, position=[0.5, 0.45], rotation=-3, depth=0.4,
          presets=[{"name": "photograph_come_alive", "intensity": 0.6}]),
        L("glow", "light", "warm_glow.png", width=1.1, position=[0.5, 0.45], depth=0.35, blend="screen", opacity=0.3), dust(0.3, 0.7), vignette()],
        grade="warm", focal="photo", tags=("foto", "photo", "keluarga", "kenangan", "korban")),
    "night_window_rain": kit("Jendela malam berhujan", "interior", [
        L("view", "background", "sky_night.png", width=1.2, position=[0.5, 0.4], depth=0.05),
        L("rain", "atmosphere", "rain_streaks.png", width=1.2, position=[0.5, 0.5], depth=0.3, tile=True, opacity=0.6, presets=[{"name": "rain_on_window"}]),
        L("frame", "foreground", "cabin_window_frame.png", width=1.3, position=[0.5, 0.45], depth=0.9), vignette()],
        grade="cold", focal="view", tags=("jendela", "hujan", "malam", "window", "rain")),
    "abstract_void_question": kit("Ruang hampa (pertanyaan)", "abstrak", [
        L("void", "background", "sky_night.png", width=1.25, position=[0.5, 0.5], depth=0.02, opacity=0.6),
        fog_back(0.6, 0.55, 0.4), L("single_light", "light", "moon_glow.png", width=0.6, position=[0.5, 0.42], depth=0.1, blend="screen", opacity=0.5,
                                     presets=[{"name": "distant_light"}]),
        fog_front(0.35, 0.7, 0.6), vignette()], focal="single_light", tags=("pertanyaan", "question", "akhir", "ending", "tidak terjawab"),
        camera=("locked_off", "camera_stops_before_object", "subtle_camera_breathing")),
}

# lighthouse beam: rotating sweep approximated with signal pulse
KITS["lighthouse_island"]["layers"][4] = L("beam", "light", "light_beam.png", width=1.4, position=[0.53, 0.47], depth=0.4, blend="screen",
                                           opacity=0.45, presets=[{"name": "signal_pulse", "intensity": 0.8}])


# Motion-design rule MQ01: every kit needs >= 3 layers with their own positional motion at
# different speeds, so a scene never reads as one still picture being panned. Kits that
# fall short get slow secondary layers that fit the place (shadow drift indoors, far mist outdoors).
MOVING = {"atmospheric_drift", "fog_depth_motion", "dust_motion", "floating_dust", "moving_shadow", "rope_sway", "swaying_rope",
          "gentle_ship_roll", "ship_roll", "wave_motion", "rolling_wave", "debris_float", "smoke_rise", "rain_on_window", "paper_flutter",
          "film_jitter", "compass_spin", "cloth_sway", "boat_drift", "curtain_move", "door_slow_open", "breathing_fog"}
INDOOR = {"interior", "arsip", "peta"}


def _moving(layers):
    return [l for l in layers if any(p["name"] in MOVING for p in l.get("presets") or [])]


def ensure_secondary_motion(kits):
    for k, v in kits.items():
        layers = v["layers"]
        extra = []
        if v.get("group") in INDOOR:
            pool = [L("shadow_drift", "light", "shadow_shape.png", width=1.7, position=[0.42, 0.45], depth=0.25, blend="multiply", opacity=0.28,
                      presets=[{"name": "moving_shadow", "intensity": 0.8}]),
                    L("dust_far", "atmosphere", "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=0.3, tile=True, opacity=0.3,
                      presets=[{"name": "floating_dust", "intensity": 0.5}]),
                    L("dust", "atmosphere", "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=0.85, tile=True, opacity=0.4,
                      presets=[{"name": "dust_motion", "intensity": 0.8}])]
        else:
            pool = [L("mist_far", "atmosphere", "fog_back.png", width=2.0, position=[0.5, 0.45], depth=0.12, tile=True, opacity=0.3,
                      presets=[{"name": "atmospheric_drift", "intensity": 0.5}]),
                    L("dust_far", "atmosphere", "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=0.3, tile=True, opacity=0.25,
                      presets=[{"name": "floating_dust", "intensity": 0.5}]),
                    L("fog_front", "atmosphere", "fog_front.png", width=2.2, position=[0.5, 0.7], depth=0.8, tile=True, opacity=0.25,
                      presets=[{"name": "fog_depth_motion", "intensity": 1.2}])]
        ids = {l["id"] for l in layers}
        for cand in pool:
            if len(_moving(layers + extra)) >= 3:
                break
            if cand["id"] not in ids:
                extra.append(cand)
        if not extra:
            continue
        # back layers go right after the background, front ones before the vignette
        vig = next((i for i, l in enumerate(layers) if l["id"] == "vignette"), len(layers))
        last_bg = max([i for i, l in enumerate(layers) if l["role"] == "background"] or [0])
        for e in extra:
            if e["depth"] < 0.5:
                layers.insert(last_bg + 1, e)
                last_bg += 1
                vig += 1
            else:
                layers.insert(vig, e)
                vig += 1


ensure_secondary_motion(KITS)


def O(label, role, asset, width, *, anchor=(0.5, 0.5), presets=(), tags=(), parts=None, visibility=None):
    d = {"label": label, "role": role, "asset": P + asset, "width": width, "anchor": list(anchor), "presets": [{"name": p} for p in presets],
         "tags": list(tags), "visibility": visibility or ("silhouette" if role == "character" else "clear")}
    if parts:
        d["parts"] = parts
    return d


OBJECTS = {
    "logbook": O("Buku log", "evidence", "logbook.png", 0.55, presets=["object_reveal", "paper_flutter"], tags=("log", "logbook", "catatan", "jurnal")),
    "slate_log": O("Papan log (slate)", "evidence", "slate_log.png", 0.55, presets=["object_reveal", "text_handwriting_reveal"], tags=("papan log", "slate", "catatan terakhir")),
    "compass": O("Kompas", "evidence", "compass_body.png", 0.35, presets=["object_settle"], tags=("kompas", "compass", "arah"),
                 parts=[{"asset": P + "compass_needle.png", "presets": ["compass_spin"], "suffix": "needle"}]),
    "sextant": O("Sekstan", "evidence", "sextant.png", 0.5, presets=["object_reveal"], tags=("sekstan", "sextant", "navigasi")),
    "barrel": O("Tong", "evidence", "barrel.png", 0.3, anchor=(0.5, 1.0), tags=("tong", "barrel", "alkohol", "muatan")),
    "lifeboat": O("Sekoci", "subject", "lifeboat.png", 0.3, presets=["boat_drift"], tags=("sekoci", "lifeboat", "yawl")),
    "lifeboat_cradle_empty": dict(O("Dua penyangga sekoci kosong", "evidence", "", 0.42, anchor=(0.5, 1.0), tags=("dudukan sekoci", "sekoci hilang", "chock", "penyangga")),
                                  asset="scenes/objects/lifeboat_cradle_empty.png", missing_object="lifeboat"),
    "discovery_boat": dict(O("Perahu tim penemu (perahu dayung kayu)", "subject", "", 0.26, anchor=(0.5, 0.8), presets=["boat_drift"],
                             tags=("perahu dayung", "tim penemu", "dei gratia")), asset="scenes/objects/discovery_boat.png", visibility="clear"),
    "peg_rail": dict(O("Gantungan jas", "evidence", "", 0.42, anchor=(0.0, 0.0), tags=("gantungan", "jas", "pasak")),
                     asset="scenes/objects/peg_rail.png"),
    "oilskin_one": dict(O("Jas hujan tergantung", "evidence", "", 0.12, anchor=(0.5, 0.02), presets=["cloth_sway"], tags=("jas hujan", "oilskin")),
                        asset="scenes/objects/oilskin_one.png"),
    "lantern": O("Lampu minyak", "subject", "lantern.png", 0.22, presets=["swaying_rope"], tags=("lampu", "lantern"),
                 parts=[{"asset": P + "warm_glow.png", "presets": ["lantern_flicker"], "suffix": "glow", "blend": "screen", "width_mul": 4.0, "role": "light"}]),
    "pocket_watch": O("Jam saku", "evidence", "pocket_watch.png", 0.3, presets=["object_reveal"], tags=("jam", "watch", "waktu")),
    "letter": O("Surat", "evidence", "letter.png", 0.4, presets=["paper_flutter"], tags=("surat", "letter", "dokumen")),
    "photo_old": O("Foto lama", "evidence", "photo_old.png", 0.45, presets=["photograph_come_alive"], tags=("foto", "photo")),
    "radio_set": O("Radio", "evidence", "radio_set.png", 0.5, presets=["object_reveal"], tags=("radio", "pesan", "sinyal")),
    "tent_torn": O("Tenda sobek", "subject", "tent_torn.png", 0.5, anchor=(0.5, 1.0), tags=("tenda", "tent")),
    "footprints": O("Jejak kaki", "evidence", "footprints.png", 0.25, anchor=(0.5, 0.0), tags=("jejak", "footprints")),
    "key_old": O("Kunci tua", "evidence", "key_old.png", 0.3, presets=["object_reveal"], tags=("kunci", "key")),
    "oilskin_coat": O("Jas hujan", "evidence", "oilskin_coat.png", 0.3, anchor=(0.5, 0.0), presets=["cloth_sway"], tags=("jas", "coat", "oilskin")),
    "bottle_message": O("Botol pesan", "evidence", "bottle_message.png", 0.2, presets=["debris_float"], tags=("botol", "bottle", "pesan dalam botol")),
    "ship_wheel": O("Roda kemudi", "evidence", "ship_wheel.png", 0.5, presets=["turning_ship_wheel"], tags=("kemudi", "wheel")),
    "anchor": O("Jangkar", "evidence", "anchor.png", 0.35, tags=("jangkar", "anchor")),
    "newspaper": O("Koran", "evidence", "newspaper_page.png", 0.7, presets=["paper_flutter"], tags=("koran", "newspaper")),
    "map_route": O("Garis rute", "evidence", "map_route.png", 0.95, presets=["map_route_trace"], tags=("rute", "route", "peta")),
    "silhouette_standing": O("Siluet berdiri", "character", "silhouette_standing.png", 0.3, anchor=(0.5, 1.0), presets=["silhouette_hold"], tags=("orang", "saksi", "awak")),
    "silhouette_captain": O("Siluet kapten", "character", "silhouette_captain.png", 0.3, anchor=(0.5, 1.0), presets=["silhouette_hold"], tags=("kapten", "captain")),
    "silhouette_back_far": O("Siluet jauh dari belakang", "character", "silhouette_back_far.png", 0.12, anchor=(0.5, 1.0), presets=["silhouette_hold"], tags=("siluet", "jauh")),
    "silhouette_seated_writing": O("Siluet menulis", "character", "silhouette_seated_writing.png", 0.45, anchor=(0.5, 1.0), presets=["silhouette_hold"], tags=("menulis", "penyelidik")),
    "silhouette_group": O("Kelompok siluet", "character", "silhouette_group.png", 0.7, anchor=(0.5, 1.0), presets=["silhouette_hold"], tags=("awak", "kelompok", "pendaki")),
    "silhouette_robed_far": O("Sosok berjubah jauh", "character", "silhouette_robed_far.png", 0.1, anchor=(0.5, 1.0), presets=["silhouette_hold", "breathing_fog"], tags=("legenda", "sosok")),
    "hands_reach": O("Tangan meraih", "character", "hands_reach.png", 0.5, presets=["silhouette_hold"], tags=("tangan", "hand")),
}


def main():
    for k, v in KITS.items():
        assert len(v["layers"]) >= 4, k
    with open(os.path.join(ROOT, "data", "scene_kits.json"), "w") as f:
        json.dump(KITS, f, ensure_ascii=False, indent=1)
    with open(os.path.join(ROOT, "data", "object_library.json"), "w") as f:
        json.dump(OBJECTS, f, ensure_ascii=False, indent=1)
    print(len(KITS), "kits;", len(OBJECTS), "objects")


if __name__ == "__main__":
    main()
