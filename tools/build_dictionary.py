"""Build the Mystery Visual Dictionary (data/dictionary/*.json) from the engine data.

Every entry is usable by the engine through `engine_ref` (kit / camera / motion /
transition / atmosphere / sound), so the dictionary is not just text: choosing an
entry in the storyboard generator applies real layers, keyframes and audio.
Initial scope (per mas, 2026-11-30): 30 background, 30 camera, 50+ motion,
30 transition, 30 atmosphere, 30+ sound. Expand to 1,000+ after the engine is stable.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "dictionary")
VA = ["fact", "myth", "theory", "interpretation", "question"]
STYLE = "2D layered illustration, cinematic documentary, muted palette, vertical 9:16"


def load(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return json.load(f)


def slug(s):
    return re.sub(r"[^A-Z0-9]+", "_", s.upper()).strip("_")


def entry(prefix, key, n, category, group, name, **f):
    e = {
        "id": "%s_%s_%03d" % (prefix, slug(key), n), "category": category, "group": group, "name": name,
        "dramatic_function": "", "suitable_for": [], "evidence_compatibility": list(VA),
        "visual_description": "", "object_behavior": "", "camera_behavior": "", "motion_behavior": "",
        "transition_in": "cut", "transition_out": "cut", "lighting": "", "color_palette": [], "atmosphere": "",
        "sound_design": "", "music_design": "", "recommended_duration": [3, 6], "intensity": 5,
        "image_prompt": "", "animation_prompt": "", "avoid_when": "", "example_scene_usage": "", "keywords": [],
    }
    e.update(f)
    return e


# ---------------------------------------------------------------- backgrounds (from kits)
BG_TEXT = {  # dramatic function, example usage, avoid_when, suitable mysteries
    "sea_night_ship": ("Membuka misteri laut dengan kapal sunyi di malam hari.", "Hook interpretasi: kapal berlayar sendiri di bawah bulan.", "Waktu kejadian tercatat siang hari dan scene ditandai fakta.", ["kapal_hilang", "legenda"]),
    "sea_day_ship": ("Menampilkan kapal apa adanya, fakta penemuan.", "Dei Gratia melihat Mary Celeste, 4 Desember 1872, siang.", "Scene teori yang butuh kabut tebal.", ["kapal_hilang"]),
    "ship_deck_empty": ("Ketidakhadiran manusia sebagai bukti.", "Dek kosong, dudukan sekoci tanpa sekoci.", "Narasi menyebut awak masih ada.", ["kapal_hilang", "ekspedisi_gagal"]),
    "open_sea_empty": ("Skala dan isolasi; ruang kosong untuk pertanyaan.", "Laut lepas setelah kalimat 'tak satu pun ditemukan'.", "Butuh bukti konkret.", ["kapal_hilang", "pesawat_hilang"]),
    "open_sea_lifeboat": ("Visualisasi kemungkinan meninggalkan kapal.", "Teori: sekoci kecil menjauh di kabut.", "Scene fakta (nasib sekoci tidak diketahui).", ["kapal_hilang"]),
    "storm_sea": ("Teori cuaca ekstrem.", "Teori waterspout, dibungkus label TEORI.", "Fakta: cuaca tidak tercatat badai.", ["kapal_hilang", "pesawat_hilang"]),
    "cabin_lantern": ("Ruang pribadi yang ditinggalkan.", "Kabin kapten, barang pribadi masih tertata.", "Scene luar ruangan.", ["kapal_hilang", "rumah_terbengkalai"]),
    "cabin_doorway_dark": ("Ambang antara diketahui dan tidak.", "Kamera mengintip dari balik pintu kabin.", "Fakta klinis.", ["rumah_terbengkalai", "kapal_hilang"]),
    "ship_hold_barrels": ("Muatan sebagai petunjuk.", "1.701 tong alkohol; sembilan kosong.", "Muatan tidak relevan.", ["kapal_hilang"]),
    "evidence_table_overhead": ("Meja forensik: bukti dibaca satu per satu.", "Papan log, sekstan hilang, dokumen.", "Hook yang butuh energi.", ["semua"]),
    "map_table_overhead": ("Rute dan lokasi sebagai konteks.", "Rute New York → Genoa, posisi terakhir dekat Azores.", "Lokasi tidak relevan.", ["kapal_hilang", "pesawat_hilang", "ekspedisi_gagal", "harta_karun"]),
    "archive_room": ("Sejarah tersimpan dan penyelidikan.", "Sidang salvage di Gibraltar.", "Scene aksi.", ["sejarah", "saksi"]),
    "newspaper_desk": ("Cerita populer/media, sering memisahkan mitos.", "Cerpen Conan Doyle 1884 yang melahirkan mitos sarapan hangat.", "Scene fakta murni tanpa sumber media.", ["semua"]),
    "radio_room": ("Transmisi dan pesan terakhir.", "Pesan SOS Ourang Medan (laporan belum terverifikasi).", "Era sebelum radio.", ["pesan_radio", "pesawat_hilang"]),
    "lighthouse_island": ("Isolasi dan penjagaan.", "Flannan Isles, Desember 1900.", "Laut terbuka tanpa daratan.", ["pulau_terlarang", "orang_hilang"]),
    "lighthouse_stairs": ("Interior penjaga, benda tertinggal.", "Satu jas hujan masih tergantung.", "Scene luar.", ["orang_hilang"]),
    "harbor_fog": ("Keberangkatan atau kedatangan.", "Mary Celeste berangkat dari New York, November 1872.", "Scene tengah laut.", ["kapal_hilang"]),
    "forest_fog": ("Kehilangan arah, ruang tak terbaca.", "Jejak terakhir sebelum hutan.", "Lokasi laut.", ["orang_hilang", "desa_lenyap"]),
    "village_empty": ("Komunitas yang lenyap.", "Desa utuh tanpa penduduk.", "Kota besar.", ["desa_lenyap", "legenda"]),
    "cave_mouth": ("Masuk ke yang tersembunyi.", "Pencarian harta di gua.", "Fakta tanpa gua.", ["harta_karun", "makam_tersembunyi"]),
    "basement_cellar": ("Rahasia di bawah tanah.", "Ruang bawah rumah terbengkalai.", "Lokasi terbuka.", ["rumah_terbengkalai", "kota_bawah_tanah"]),
    "snow_slope_tent": ("Ekstrem dingin dan bukti di salju.", "Tenda Dyatlov dirobek dari dalam (catatan penyelidikan 1959).", "Iklim tropis.", ["ekspedisi_gagal"]),
    "arctic_ice_ships": ("Ekspedisi terjebak es.", "HMS Erebus dan Terror terjebak es (Franklin, 1846–48).", "Laut hangat.", ["ekspedisi_gagal"]),
    "beach_south_sea": ("Legenda pesisir dan tradisi.", "Pantai selatan Jawa, legenda Nyi Roro Kidul.", "Fakta laut lepas.", ["legenda"]),
    "underwater_wreck": ("Penemuan modern di dasar laut.", "Bangkai HMS Erebus ditemukan 2014.", "Kapal belum ditemukan.", ["ekspedisi_gagal", "kapal_hilang"]),
    "empty_horizon_dusk": ("Penutup tenang, cakrawala tanpa jawaban.", "Ending: 'Tak satu pun dari mereka ditemukan.'", "Hook.", ["semua"]),
    "office_lamp": ("Penyelidik dan laporan resmi.", "Laporan penyelidik Muirhead, Flannan Isles.", "Scene di lokasi kejadian.", ["saksi", "sejarah"]),
    "dark_room_photo": ("Wajah tanpa wajah: foto sebagai saksi.", "Foto keluarga kapten (tanpa memperlihatkan wajah jelas).", "Gaya tanpa foto.", ["orang_hilang", "foto"]),
    "night_window_rain": ("Ingatan dan penantian.", "Keluarga menunggu kabar.", "Fakta lokasi.", ["orang_hilang"]),
    "abstract_void_question": ("Ruang hampa untuk pertanyaan terbuka.", "Kalimat penutup yang masih mengganggu.", "Scene fakta yang butuh lokasi.", ["semua"]),
}


def backgrounds(kits, out):
    for i, (k, kit) in enumerate(kits.items(), 1):
        func, ex, avoid, suit = BG_TEXT.get(k, ("", "", "", []))
        layers = kit["layers"]
        roles = sorted({l["role"] for l in layers})
        moving = [l["id"] for l in layers if l.get("presets")]
        out.append(entry("BACKGROUND", k, i, "background", "background", kit["label"],
            dramatic_function=func, suitable_for=suit, evidence_compatibility=VA if kit.get("fact_safe", True) else ["theory", "interpretation", "myth", "question"],
            visual_description="%s. Layer: %s." % (kit["label"], ", ".join(l["id"] for l in layers)),
            object_behavior="Layer bergerak: %s." % (", ".join(moving) or "tidak ada"),
            camera_behavior="Disarankan: " + ", ".join(kit.get("camera_suggestions", [])),
            motion_behavior="Atmosfer paling lambat, foreground paling sedikit; subjek mengikuti preset kit.",
            transition_in="cut / match_cut", transition_out="cut / fog_wipe", lighting=kit.get("lighting") or "mengikuti kit",
            color_palette=kit.get("color_palette") or [], atmosphere=kit.get("mood", ""),
            sound_design="Ambience sesuai lokasi (lihat SOUND_*).", music_design="Drone rendah, volume <= 35% narasi.",
            recommended_duration=[4, 8], intensity=5,
            image_prompt="%s, %s, separate layers (%s), empty lower third for subtitles" % (STYLE, kit["label"].lower(), ", ".join(roles)),
            animation_prompt="layered parallax, %s, secondary motion delayed 0.1-0.4s" % (", ".join(moving[:4]) or "subtle breathing"),
            avoid_when=avoid, example_scene_usage=ex, keywords=kit.get("tags", []), engine_ref={"type": "kit", "key": k}))


def cameras(cams, out):
    for i, (k, c) in enumerate(cams.items(), 1):
        e = c["engine"]
        out.append(entry("CAMERA", k, i, "camera", "camera", c["label"],
            dramatic_function=c.get("reason", ""), suitable_for=c.get("emotions", []), evidence_compatibility=c.get("validity", VA),
            visual_description="Arah: %s." % c.get("direction", ""), object_behavior="Objek tetap; kamera yang bergerak.",
            camera_behavior="zoom %s→%s, menuju focal %.0f%%, pan %s, rotasi %s, delay %.2fs, bagian gerak %.0f%%%s" % (
                e["zoom"][0], e["zoom"][1], e["toward_focus"] * 100, e["pan"], e["rotation"], e["delay"], e["move_fraction"] * 100,
                ", rack focus" if e.get("focus_depth") else ""),
            motion_behavior="easing %s, breathing %.2f, handheld %.2f" % (c["easing"], e["breathing"], e["handheld"]),
            transition_in="cut", transition_out="cut", lighting="tidak berubah", color_palette=[], atmosphere="",
            sound_design="Tidak ada SFX gerak kamera (hindari whoosh).", music_design="", recommended_duration=c["duration"],
            intensity=int(round(c["intensity"] * 10)), image_prompt="", animation_prompt="camera: %s (%s), %s easing" % (c["label"].lower(), c.get("direction", ""), c["easing"]),
            avoid_when=c.get("avoid", ""), example_scene_usage=c.get("example", ""), keywords=[k], engine_ref={"type": "camera", "key": k}))


def motions(anim, out):
    for i, (k, m) in enumerate(anim.items(), 1):
        out.append(entry("MOTION", k, i, "motion", "motion", m["label"],
            dramatic_function=m.get("reason", ""), suitable_for=m.get("use_for", []), evidence_compatibility=VA,
            visual_description=m.get("reason", ""), object_behavior="tipe %s, kategori %s" % (m["type"], m.get("category", "")),
            camera_behavior="", motion_behavior="start %s → end %s, durasi %s, delay %s, easing %s, intensitas %s, overshoot %s, settle %s, motion blur %s" % (
                m.get("start"), m.get("end"), m.get("duration"), m.get("delay"), m.get("easing"), m.get("intensity"), m.get("overshoot"), m.get("settle"), m.get("motion_blur")),
            transition_in="", transition_out="", lighting="", color_palette=[], atmosphere="", sound_design="", music_design="",
            recommended_duration=[2, 8] if m.get("duration") == "loop" else [m.get("duration", 1), m.get("duration", 1)],
            intensity=int(round(float(m.get("intensity", 0.5)) * 10)), image_prompt="",
            animation_prompt="%s: %s" % (m["label"].lower(), m.get("reason", "")), avoid_when=m.get("avoid", "") or "Jangan dipasang di semua layer sekaligus.",
            example_scene_usage="Pasang di layer %s." % ", ".join(m.get("use_for", [])), keywords=[k], engine_ref={"type": "motion", "key": k}))


def character_actions(acts, out):
    """Rig actions continue the motion numbering (MOTION_..._060+); engine_ref type rig_action."""
    base = len(load("animation_presets.json"))
    for i, (k, a) in enumerate(acts.items(), base + 1):
        out.append(entry("MOTION", k, i, "motion", "character_action", a["label"],
            dramatic_function=a["reason"], suitable_for=["character"] + a.get("only_for", []), evidence_compatibility=VA,
            visual_description=a["reason"], object_behavior="aksi rig karakter (mha/rig_actions.py)",
            camera_behavior="uji dengan kamera diam", motion_behavior="parameter: " + "; ".join("%s = %s" % kv for kv in a["param_help"].items()),
            transition_in="", transition_out="", recommended_duration=[a["default_duration"], a["default_duration"] * 2], intensity=5,
            animation_prompt="%s: %s" % (a["label"].lower(), a["reason"]),
            avoid_when=("Hanya untuk adegan " + ", ".join(a["only_for"]) + ".") if a.get("only_for") else "Karakter tanpa rig.",
            example_scene_usage="Tambahkan ke daftar aksi layer karakter; atur start/end dan params.", keywords=[k],
            engine_ref={"type": "rig_action", "key": k, "defaults": a["params"], "duration": a["default_duration"]}))


def characters(rigs, out):
    i = 0
    extra_skins = set(load("figuran.json").get("skins", {}))
    for rid, rig in rigs.items():
        for skin, desc in rig["skins"].items():
            if skin in extra_skins:  # listed under Figuran
                continue
            i += 1
            out.append(entry("CHARACTER", rig.get("skin_ids", {}).get(skin, "%s_%s" % (rid, skin)), i, "character", "character", desc.split(":")[0],
                dramatic_function="Tokoh berangka (rig) yang bisa berjalan, berhenti, dan menoleh dengan kaki terkunci.",
                suitable_for=["character"], evidence_compatibility=["fact", "interpretation"],
                visual_description=desc, object_behavior="rig %s (%d tulang, %d bagian), skin %s" % (rig["id"], len(rig["bones"]), len(rig["parts"]), skin),
                camera_behavior="", motion_behavior="aksi: MOTION_WALK_STEPS_061, MOTION_STOP_SETTLE_062, MOTION_HEAD_TURN_063",
                transition_in="", transition_out="", recommended_duration=[3, 8], intensity=5,
                image_prompt="side view 2D cut-out character, %s, %s" % (desc, STYLE),
                avoid_when="Scene mitos/teori: tampilkan sebagai siluet.", example_scene_usage="Pakai di scene, lalu tambahkan aksi.",
                keywords=[rid, skin], engine_ref={"type": "rig", "key": rid, "skin": skin}))


PROPS = ["lifeboat_cradle_empty", "discovery_boat", "peg_rail", "oilskin_one"]


def props(objs, out):
    for i, k in enumerate(PROPS, 1):
        o = objs[k]
        out.append(entry("PROP", k, i, "prop", "prop", o["label"],
            dramatic_function="Properti bukti untuk adegan karakter." if o["role"] == "evidence" else "Properti pendukung adegan karakter.",
            suitable_for=[o["role"]], evidence_compatibility=["fact", "interpretation", "question"],
            visual_description=o["label"] + (" (sekoci yang hilang: %s)" % o["missing_object"] if o.get("missing_object") else ""),
            object_behavior="objek %s" % k, motion_behavior=", ".join(p["name"] for p in o.get("presets", [])),
            transition_in="", transition_out="", recommended_duration=[3, 8], intensity=4,
            example_scene_usage="Pakai di scene lalu geser posisinya di inspector.", keywords=list(o.get("tags", [])),
            engine_ref={"type": "object", "key": k}))


FIG_LABELS = {"figuran_rig": "Figuran · rig", "figuran_skin": "Figuran · skin", "figuran_action": "Figuran · aksi",
              "figuran_prop": "Figuran · properti"}


def figuran(fig, out):
    """Figuran (extras): rig, skin, action and prop entries kept apart so a scene JSON combines them freely
    (layer type rig + cast "extra" + skin + actions + attach)."""
    rigs = {os.path.basename(p)[:-5]: load(os.path.join("rigs", os.path.basename(p)))
            for p in sorted(__import__("glob").glob(os.path.join(DATA, "rigs", "*.json")))}
    acts = load("character_actions.json")
    n = 0
    common = dict(group="figuran", suitable_for=["figuran"], evidence_compatibility=["fact", "interpretation", "question"],
                  transition_in="", transition_out="", recommended_duration=[2, 8], intensity=3,
                  avoid_when="Jangan jadikan focal point; figuran tanpa dialog; skala maks %d%% karakter utama."
                             % round(fig["rules"]["max_scale_ratio"] * 100))
    for rid, info in fig["rigs"].items():
        n += 1
        rig = rigs[rid]
        out.append(entry("FIGURAN_RIG", rid, n, "figuran_rig", name=info["label"], dramatic_function=info["note"],
                         visual_description="%d tulang, %d bagian; skin: %s" % (len(rig["bones"]), len(rig["parts"]), ", ".join(rig["skins"])),
                         object_behavior="layer type rig, rig_id %s" % rid, motion_behavior="aksi: " + ", ".join(fig["actions"]),
                         example_scene_usage="scene_ops.add_extra(scene, '%s', <skin>, position, scale, facing, enter_time)" % rid,
                         keywords=["figuran", rid], engine_ref={"type": "rig", "key": rid}, **common))
    for skin, info in fig["skins"].items():
        n += 1
        out.append(entry("FIGURAN_SKIN", skin, n, "figuran_skin", name=info["label"],
                         dramatic_function="Mengisi dunia cerita di belakang karakter utama tanpa merebut fokus.",
                         visual_description=info["description"], object_behavior="skin %s untuk rig %s" % (skin, info["rig"]),
                         image_prompt="side view 2D cut-out background extra, %s, %s" % (info["description"], STYLE),
                         example_scene_usage="Cerita: " + ", ".join(info.get("story", [])), keywords=["figuran", skin] + info.get("story", []),
                         engine_ref={"type": "skin", "rig": info["rig"], "key": skin}, **common))
    for k in fig["actions"]:
        n += 1
        a = acts[k]
        out.append(entry("FIGURAN_ACTION", k, n, "figuran_action", name=a["label"], dramatic_function=a["reason"],
                         visual_description=a["reason"], object_behavior="aksi rig (mha/rig_actions.py)",
                         motion_behavior="parameter: " + "; ".join("%s = %s" % kv for kv in a["param_help"].items()),
                         example_scene_usage="layer.actions[] figuran; atur start/end setelah enter_time.", keywords=["figuran", k],
                         engine_ref={"type": "rig_action", "key": k, "defaults": a["params"], "duration": a["default_duration"]}, **common))
    for k, pr in fig["props"].items():
        n += 1
        how = "layer.attach (dipegang tulang %s)" % pr["attach"]["bone"] if "attach" in pr else "scene_ops.add_line(scene, a, b)"
        out.append(entry("FIGURAN_PROP", k, n, "figuran_prop", name=pr["label"], dramatic_function="Properti yang dibawa/dipakai figuran.",
                         visual_description=pr["label"], object_behavior=how, example_scene_usage=how, keywords=["figuran", k],
                         engine_ref={"type": "attach" if "attach" in pr else "line", "key": k, "asset": pr["asset"]}, **common))
    for e in out:
        e["category_label"] = FIG_LABELS[e["category"]]


def transitions(trs, out):
    for i, (k, t) in enumerate(trs.items(), 1):
        out.append(entry("TRANSITION", k, i, "transition", "transition", t["label"],
            dramatic_function=t["use_when"], suitable_for=[t.get("family", "")], evidence_compatibility=t.get("validity", VA),
            visual_description="Render: %s%s." % (t["engine"]["render"], (" dengan mask " + t["engine"]["mask"]) if t["engine"].get("mask") else ""),
            object_behavior="", camera_behavior="", motion_behavior="durasi %.2fs" % t["duration"], transition_in=k, transition_out=k,
            lighting="", color_palette=[t["engine"]["color"]] if t["engine"].get("color") else [], atmosphere="",
            sound_design=t.get("sound") or "", music_design="", recommended_duration=[t["duration"], t["duration"]], intensity=4 if t["family"] == "cut" else 5,
            image_prompt="", animation_prompt="transition: %s" % t["label"].lower(), avoid_when=t.get("avoid", ""),
            example_scene_usage=t.get("relation", "") or t["use_when"], keywords=[k], engine_ref={"type": "transition", "key": k}))


def atmospheres(atm, out):
    for i, (k, a) in enumerate(atm.items(), 1):
        out.append(entry("ATMOSPHERE", k, i, "atmosphere", "atmosphere", a["label"],
            dramatic_function=a["use_when"], suitable_for=[], evidence_compatibility=a.get("validity", VA),
            visual_description="Layer: %s." % (", ".join(l["id"] for l in a["layers"]) or "tidak ada"),
            object_behavior=", ".join(p["name"] for l in a["layers"] for p in l.get("presets", [])), camera_behavior="", motion_behavior="linear hanya untuk kabut/partikel",
            transition_in="", transition_out="", lighting=", ".join(l["id"] for l in a["layers"] if l["role"] == "light"), color_palette=[],
            atmosphere=a.get("mood", "") or a["label"], sound_design="", music_design="", recommended_duration=[3, 10], intensity=int(round(a["intensity"] * 10)),
            image_prompt="%s, %s" % (STYLE, a["label"].lower()), animation_prompt="%s drifting slowly, slower than the subject" % a["label"].lower(),
            avoid_when="Jangan menumpuk lebih dari 2 atmosfer per scene.", example_scene_usage=a["use_when"], keywords=[k], engine_ref={"type": "atmosphere", "key": k}))


def sounds(snd, out):
    for i, (k, s) in enumerate(snd["sounds"].items(), 1):
        out.append(entry("SFX", k, i, "sound", "sound", s["name"],
            dramatic_function="Suara %s untuk %s." % (s["category"], s["suitable_scene"]), suitable_for=[s["suitable_scene"]], evidence_compatibility=VA,
            visual_description="", object_behavior="", camera_behavior="", motion_behavior="", transition_in="", transition_out="",
            lighting="", color_palette=[], atmosphere="", sound_design="%s · vol %.2f · fade %.1f/%.1f · %s" % (s["filename"], s["volume_default"], s["fade_in"], s["fade_out"], "loop" if s["loopable"] else "one-shot"),
            music_design="", recommended_duration=[s["duration"], s["duration"]], intensity=s["emotional_intensity"], image_prompt="", animation_prompt="",
            avoid_when="Lebih dari 3 SFX utama per scene; saat narasi kalimat kunci (duck).", example_scene_usage=s["suitable_scene"], keywords=[k, s["category"]],
            engine_ref={"type": "sound", "key": k}))


def main():
    os.makedirs(OUT, exist_ok=True)
    groups = {
        "backgrounds": (backgrounds, load("scene_kits.json"), "Background berlapis"),
        "cameras": (cameras, load("camera_presets.json"), "Gerakan kamera"),
        "motions": (motions, load("animation_presets.json"), "Preset gerakan objek & secondary motion"),
        "transitions": (transitions, load("transitions.json"), "Transisi berdasarkan makna"),
        "atmospheres": (atmospheres, load("atmosphere_presets.json"), "Atmosfer & cahaya"),
        "sounds": (sounds, load("sound_library.json"), "Sound design"),
        "character_actions": (character_actions, load("character_actions.json"), "Aksi karakter (rig)"),
        "characters": (characters, {os.path.basename(p)[:-5]: load(os.path.join("rigs", os.path.basename(p)))
                                    for p in sorted(__import__("glob").glob(os.path.join(DATA, "rigs", "*.json")))}, "Karakter (rig)"),
        "props": (props, load("object_library.json"), "Properti adegan"),
        "figuran": (figuran, load("figuran.json"), "Figuran (rig, skin, aksi, properti)"),
    }
    total, ids = 0, set()
    for name, (fn, data, label) in groups.items():
        entries = []
        fn(data, entries)
        for e in entries:
            assert e["id"] not in ids, e["id"]
            ids.add(e["id"])
        with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8") as f:
            json.dump({"group": name, "label": label, "count": len(entries), "entries": entries}, f, ensure_ascii=False, indent=1)
        total += len(entries)
        print("%-12s %d" % (name, len(entries)))
    print("total", total)


if __name__ == "__main__":
    main()
