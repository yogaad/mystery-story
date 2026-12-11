"""Build data/: transitions, atmosphere_presets, sound_library, music_library,
validity_styles, staging_rules, motion_quality_checklist, story_templates."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = "placeholder/"
VA = ["fact", "myth", "theory", "interpretation", "question"]


def dump(name, obj):
    with open(os.path.join(ROOT, "data", name), "w") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)


# ------------------------------------------------------------------ transitions (30)
def T(label, render, dur, use_when, *, mask=None, color=None, kind="cut", relation="", validity=VA, avoid="", sfx=None):
    eng = {"render": render}
    if mask:
        eng["mask"] = P + mask
    if color:
        eng["color"] = color
    return {"label": label, "duration": dur, "family": kind, "use_when": use_when, "relation": relation,
            "validity": list(validity), "avoid": avoid, "sound": sfx, "engine": eng}


TRANSITIONS = {
    "cut": T("Cut", "cut", 0.0, "Default. Informasi berganti tanpa ornamen.", kind="cut"),
    "match_cut": T("Match cut", "cut", 0.0, "Bentuk/posisi sama di dua scene (peta→laut, roda→kompas).", kind="cut", relation="bentuk serupa"),
    "sound_bridge": T("Sound bridge", "cut", 0.0, "Suara scene berikut masuk 0,5–1 dtk sebelum gambar berganti.", kind="cut", relation="suara memimpin", sfx="lead_in"),
    "pull_out": T("Pull out (movement)", "cut", 0.0, "Close-up benda → lokasi luas: scene berikut dibuka kamera mundur.", kind="movement", relation="detail→konteks"),
    "impact_cut": T("Impact cut", "cut", 0.0, "Fakta penting jatuh di beat musik; satu kali.", kind="cut", avoid="Lebih dari 1 kali per video.", sfx="bass_hit"),
    "silence_drop": T("Silence drop", "cut", 0.0, "Semua suara hilang sesaat sebelum fakta penting.", kind="cut", sfx="silence"),
    "reverse_reveal": T("Reverse reveal", "cut", 0.0, "Scene berikut dibuka dari sudut yang membalik asumsi.", kind="movement"),
    "freeze_frame": T("Freeze frame", "cut", 0.0, "Tahan frame terakhir (atur kamera locked_off di akhir scene).", kind="cut", validity=["fact", "question"]),
    "evidence_montage": T("Evidence montage", "cut", 0.0, "Rangkaian bukti pendek 1–1,5 dtk per scene.", kind="cut", validity=["fact"]),
    "dissolve": T("Dissolve", "dissolve", 0.8, "Perubahan waktu yang memang perlu dilembutkan.", kind="soft", avoid="Lebih dari 2 kali per video."),
    "dip": T("Dip to black", "dip", 0.9, "Pergantian bab/waktu besar.", kind="soft", color="#000000"),
    "time_jump": T("Time jump", "dip", 1.0, "Lompat tahun/tanggal; kombinasikan dengan label tanggal.", kind="soft", color="#000000"),
    "light_fade": T("Light fade", "light_fade", 0.8, "Kabin gelap → arsip terang; masuk ke ingatan.", kind="soft", color="#f3e6c8"),
    "flashback": T("Flashback", "light_fade", 0.9, "Masuk ke masa lalu (cahaya hangat).", kind="soft", color="#e9d4ae", validity=["fact", "interpretation"]),
    "flash_forward": T("Flash forward", "light_fade", 0.7, "Lompat ke masa depan (cahaya dingin).", kind="soft", color="#cfdbe0"),
    "light_wipe": T("Light wipe", "mask", 0.8, "Sapuan cahaya dari atas, berpindah lokasi terang.", mask="mask_light.png", kind="wipe"),
    "fog_wipe": T("Fog wipe", "mask", 0.9, "Pindah lokasi melalui kabut; radio noise → kabut.", mask="mask_fog_wipe.png", kind="wipe", relation="kabut ada di kedua scene"),
    "fog_reveal": T("Fog reveal", "mask", 1.1, "Teori → pertanyaan: kabut membuka scene berikut.", mask="mask_fog_wipe.png", kind="wipe", validity=["theory", "question", "interpretation"]),
    "page_turn": T("Page turn", "mask", 0.7, "Halaman buku → adegan sejarah; perpindahan waktu.", mask="mask_page_turn.png", kind="wipe", relation="buku/kertas"),
    "paper_texture": T("Paper texture", "mask", 0.8, "Fakta → mitos: dunia berubah jadi kertas cetak.", mask="mask_page_turn.png", kind="wipe", validity=["myth"]),
    "ink": T("Ink bleed", "mask", 0.9, "Noda tinta → peta / tulisan.", mask="mask_ink.png", kind="wipe", validity=["myth", "fact"]),
    "radio_interference": T("Radio interference", "mask", 0.5, "Berpindah kesaksian / transmisi.", mask="mask_radio.png", kind="wipe", relation="radio"),
    "shadow": T("Shadow pass", "mask", 0.8, "Bayangan melintas menutup frame lalu membuka scene baru.", mask="mask_shadow.png", kind="wipe"),
    "object_wipe": T("Object wipe", "mask", 0.6, "Objek foreground menutup frame (tiang, pintu).", mask="mask_shadow.png", kind="movement"),
    "silhouette_reveal": T("Silhouette reveal", "mask", 1.0, "Siluet terungkap dari gelap.", mask="mask_shadow.png", kind="wipe", validity=["interpretation", "myth"]),
    "water_ripple": T("Water ripple", "mask", 0.9, "Permukaan air → kenangan / bawah air.", mask="mask_ripple.png", kind="wipe"),
    "keyhole": T("Keyhole / iris", "mask", 0.8, "Lubang kunci menjadi ruangan baru.", mask="mask_ink.png", kind="wipe"),
    "focus_dissolve": T("Focus dissolve", "dissolve", 0.6, "Blur keluar dari satu objek dan masuk ke objek berikut.", kind="soft"),
    "smash_to_black": T("Smash to black", "dip", 0.3, "Akhir cerita mendadak sebelum kalimat terakhir.", kind="cut", color="#000000", validity=["question"]),
    "ending_hold": T("Ending hold", "cut", 0.0, "Akhiri dengan frame tertahan dan suara yang tetap berbunyi.", kind="cut", validity=["question"]),
}

# ------------------------------------------------------------------ atmosphere presets (30): layers added to a scene
def A(label, layers, use, *, validity=VA, intensity=0.5, mood=""):
    return {"label": label, "layers": layers, "use_when": use, "validity": list(validity), "intensity": intensity, "mood": mood}


def lay(id, role, asset, **kw):
    d = {"id": id, "role": role, "asset": P + asset}
    d.update(kw)
    return d


def fogl(op, y, speed, depth, id="fog"):
    return lay(id, "atmosphere", "fog_back.png" if depth < 0.5 else "fog_front.png", width=2.2, position=[0.5, y], depth=depth, tile=True, opacity=op,
               presets=[{"name": "fog_depth_motion" if depth >= 0.5 else "atmospheric_drift", "intensity": speed}, {"name": "breathing_fog"}])


def dustl(op, speed=1.0, depth=0.85, id="dust"):
    return lay(id, "atmosphere", "dust_particles.png", width=2.0, position=[0.5, 0.5], depth=depth, tile=True, opacity=op,
               presets=[{"name": "dust_motion", "intensity": speed}])


def glow(id, asset, x, y, w, op, preset=None, blend="screen"):
    return lay(id, "light", asset, width=w, position=[x, y], depth=0.4, blend=blend, opacity=op, presets=[{"name": preset}] if preset else [])


ATMOS = {
    "fog_light": A("Kabut tipis", [fogl(0.3, 0.55, 0.8, 0.3)], "Lokasi terbuka, rasa sunyi.", mood="sunyi"),
    "fog_dense_low": A("Kabut tebal rendah", [fogl(0.6, 0.7, 1.0, 0.3, "fog_low"), fogl(0.5, 0.75, 1.6, 0.8, "fog_low_front")], "Objek tertutup sebagian; teori.", validity=["theory", "interpretation", "question"]),
    "fog_bank_front": A("Dinding kabut depan", [fogl(0.7, 0.6, 1.2, 0.85)], "Kabut melintas di depan subjek (occlusion).", validity=["theory", "interpretation"]),
    "sea_mist_horizon": A("Kabut cakrawala", [fogl(0.5, 0.47, 0.6, 0.15)], "Memisahkan laut dan langit.", mood="jauh"),
    "rain_light": A("Hujan ringan", [lay("rain", "atmosphere", "rain_streaks.png", width=1.3, position=[0.5, 0.5], depth=0.9, tile=True, opacity=0.35, presets=[{"name": "rain_on_window", "intensity": 0.7}])], "Murung tanpa drama.", mood="murung"),
    "rain_storm": A("Hujan badai", [lay("rain", "atmosphere", "rain_streaks.png", width=1.3, position=[0.5, 0.5], depth=0.95, tile=True, opacity=0.7, presets=[{"name": "rain_on_window", "intensity": 1.4}]),
                                      glow("lightning", "moon_glow.png", 0.4, 0.2, 2.2, 0.0, "lightning_flash")], "Teori badai / waterspout (bukan fakta).", validity=["theory", "interpretation", "myth"], intensity=0.9),
    "drizzle_window": A("Gerimis di jendela", [lay("drizzle", "foreground", "rain_streaks.png", width=1.2, position=[0.5, 0.5], depth=1.0, tile=True, opacity=0.3, presets=[{"name": "rain_on_window", "intensity": 0.4}])], "Interior, ingatan."),
    "dust_motes_beam": A("Debu di berkas cahaya", [glow("beam", "light_beam.png", 0.8, 0.15, 1.6, 0.4, "light_flicker"), dustl(0.5, 0.6, 0.7)], "Arsip, ruang tua; bukti.", validity=["fact", "question"]),
    "dust_heavy": A("Debu tebal", [dustl(0.75, 1.0, 0.8)], "Ruang tertutup lama."),
    "snow_light": A("Salju turun ringan", [dustl(0.6, 1.4, 0.85, "snow")], "Pegunungan, dingin."),
    "blizzard": A("Badai salju", [dustl(0.9, 3.0, 0.95, "snow"), fogl(0.5, 0.6, 2.5, 0.8, "whiteout")], "Kondisi ekstrem (interpretasi).", validity=["interpretation", "theory"], intensity=0.9),
    "smoke_column": A("Kolom asap", [lay("smoke", "atmosphere", "smoke_column.png", width=0.8, position=[0.5, 0.45], depth=0.4, opacity=0.6, presets=[{"name": "smoke_rise", "intensity": 0.5}])], "Api/asap jauh.", validity=["fact", "theory"]),
    "smoke_thin": A("Asap tipis", [lay("smoke", "atmosphere", "smoke_column.png", width=1.2, position=[0.5, 0.5], depth=0.7, opacity=0.3, presets=[{"name": "smoke_rise", "intensity": 0.3}])], "Kabin, lampu padam."),
    "sea_spray": A("Percikan laut", [dustl(0.5, 1.6, 0.9, "spray")], "Dek kapal, angin."),
    "god_rays": A("Berkas cahaya", [glow("rays", "light_beam.png", 0.7, 0.05, 2.0, 0.35, "light_flicker")], "Mengarahkan mata ke focal point.", validity=["fact", "question"]),
    "lantern_warm": A("Cahaya lampu minyak", [glow("lantern_glow", "warm_glow.png", 0.35, 0.45, 0.9, 0.6, "lantern_flicker")], "Interior malam."),
    "moonlight": A("Cahaya bulan", [glow("moon_glow", "moon_glow.png", 0.72, 0.2, 0.75, 0.8, "light_flicker")], "Laut malam (interpretasi bila waktu tidak tercatat).", validity=["interpretation", "myth", "theory"]),
    "lightning_distant": A("Kilat jauh", [glow("lightning", "moon_glow.png", 0.3, 0.15, 2.0, 0.0, "lightning_flash")], "Ancaman jauh.", validity=["theory", "interpretation"]),
    "candle_flicker": A("Lilin berkedip", [glow("candle", "warm_glow.png", 0.5, 0.55, 0.5, 0.6, "flickering_lantern")], "Ruang sempit, kesaksian."),
    "radio_glow": A("Cahaya radio", [glow("radio_glow", "warm_glow.png", 0.5, 0.5, 0.7, 0.45, "flickering_radio")], "Ruang radio, transmisi."),
    "flashlight_cone": A("Kerucut senter", [glow("flashlight", "light_beam.png", 0.5, 0.95, 1.4, 0.5, "restrained_handheld")], "Menyusuri ruang gelap (subjektif).", validity=["interpretation"]),
    "shadow_pass": A("Bayangan lewat", [lay("shadow", "light", "shadow_shape.png", width=1.4, position=[0.5, 0.5], depth=0.3, blend="multiply", opacity=0.6, presets=[{"name": "shadow_pass"}])], "Ada sesuatu yang lewat (tanpa sosok).", validity=["interpretation", "myth"]),
    "darkness_closing": A("Gelap menutup", [lay("vig2", "light", "vignette.png", width=1.0, position=[0.5, 0.5], depth=0.0, blend="multiply", opacity=1.0,
                                                 keyframes=[{"property": "scale", "from": 1.3, "to": 1.0, "start": 0, "end": 4, "easing": "easeInOutSine"}])], "Klimaks, ruang menyempit.", validity=["question", "interpretation"]),
    "film_grain": A("Grain film", [lay("grain", "light", "film_grain.png", width=2.0, position=[0.5, 0.5], depth=0.0, tile=True, blend="screen", opacity=0.2, presets=[{"name": "grain_flicker"}])], "Arsip lama, foto."),
    "archive_noise": A("Noise arsip", [lay("grain", "light", "film_grain.png", width=2.0, position=[0.5, 0.5], depth=0.0, tile=True, blend="screen", opacity=0.3, presets=[{"name": "grain_flicker"}, {"name": "film_jitter"}]),
                                         lay("paper", "light", "paper_texture.png", width=1.0, position=[0.5, 0.5], depth=0.0, blend="multiply", opacity=0.25)], "Dokumen, koran, mitos.", validity=["myth", "fact"]),
    "paper_overlay_myth": A("Tekstur kertas (mitos)", [lay("paper", "light", "paper_texture.png", width=1.0, position=[0.5, 0.5], depth=0.0, blend="multiply", opacity=0.55)], "Wajib untuk scene mitos/fiksi.", validity=["myth"]),
    "underwater_particles": A("Partikel bawah air", [dustl(0.6, 0.5, 0.8, "particles"), glow("shaft", "light_beam.png", 0.4, 0.05, 1.8, 0.3, "light_flicker")], "Bawah air, bangkai kapal."),
    "heat_shimmer_none": A("Udara diam", [], "Tanpa atmosfer: fakta klinis, dokumen.", validity=["fact", "question"], intensity=0.1),
    "cold_breath": A("Udara dingin", [fogl(0.25, 0.8, 0.5, 0.9, "cold")], "Salju, malam, interior dingin."),
    "single_light_void": A("Satu cahaya di kegelapan", [glow("single", "moon_glow.png", 0.5, 0.42, 0.6, 0.5, "distant_light")], "Ending, pertanyaan terbuka.", validity=["question"]),
}

# ------------------------------------------------------------------ sound library
def SND(name, cat, dur, vol, fi, fo, loop, scene, emo, synth, **kw):
    d = {"name": name, "category": cat, "filename": "audio/%s/%s.wav" % (cat, "%s"), "duration": dur, "volume_default": vol,
         "fade_in": fi, "fade_out": fo, "loopable": loop, "suitable_scene": scene, "emotional_intensity": emo, "synth": synth}
    d.update(kw)
    return d


SOUNDS = {
    "ocean_calm_night": SND("Ombak tenang malam", "ocean", 20, 0.2, 1.5, 1.5, True, "laut malam, dek", 3, {"type": "noise_swell", "lp": 700, "rate": 0.12}),
    "ocean_open_day": SND("Laut lepas siang", "ocean", 20, 0.22, 1.5, 1.5, True, "laut, dek siang", 3, {"type": "noise_swell", "lp": 1100, "rate": 0.15}),
    "ocean_hull_lap": SND("Air menampar lambung", "ocean", 12, 0.25, 0.5, 1.0, True, "dek, sekoci", 4, {"type": "noise_swell", "lp": 500, "rate": 0.4}),
    "wind_low": SND("Angin rendah", "wind", 20, 0.18, 2, 2, True, "laut, gunung, desa", 4, {"type": "wind", "lp": 400}),
    "wind_rigging_whistle": SND("Angin di tali-temali", "wind", 15, 0.15, 2, 2, True, "kapal, layar", 5, {"type": "wind", "lp": 900, "tone": 620}),
    "ship_hull_groan": SND("Lambung kayu mengerang", "ship", 4, 0.4, 0.2, 0.8, False, "kapal kosong", 6, {"type": "creak", "f": 90, "len": 2.5},
                             disabled=True, disabled_reason="Sintesis creak terdengar seperti kentut; tidak dipakai."),
    "ship_bell_distant": SND("Lonceng kapal jauh", "bell", 5, 0.3, 0, 2, False, "kapal, pelabuhan", 5, {"type": "bell", "f": 520}),
    "wood_creak_01": SND("Kayu berderit", "wood", 2.5, 0.45, 0.05, 0.5, False, "dek, kabin, pintu", 5, {"type": "creak", "f": 180, "len": 1.5},
                          disabled=True, disabled_reason="Sintesis creak terdengar seperti kentut; tidak dipakai."),
    "wood_door_slow": SND("Pintu perlahan terbuka", "wood", 3.5, 0.45, 0.1, 0.6, False, "kabin, rumah", 6, {"type": "creak", "f": 140, "len": 3.0},
                          disabled=True, disabled_reason="Sintesis terdengar seperti kentut; jangan dipakai otomatis."),
    "metal_chain": SND("Rantai logam", "metal", 2.5, 0.35, 0.05, 0.5, False, "kapal, ruang bawah", 6, {"type": "metal", "f": 900, "hits": 6}),
    "metal_hatch_clank": SND("Palka logam", "metal", 1.5, 0.45, 0.0, 0.6, False, "palka, kapal", 7, {"type": "metal", "f": 300, "hits": 1}),
    "radio_static": SND("Radio static", "radio", 10, 0.25, 0.2, 0.5, True, "ruang radio, transisi", 6, {"type": "static"}),
    "radio_tuning": SND("Frekuensi radio dicari", "radio", 4, 0.3, 0.1, 0.5, False, "radio", 6, {"type": "tuning"}),
    "radio_signal_lost": SND("Sinyal terputus", "radio", 2, 0.35, 0, 0.3, False, "akhir pesan radio", 8, {"type": "beep_cut", "f": 1000}),
    "paper_page_turn": SND("Halaman dibalik", "paper", 1.2, 0.4, 0, 0.3, False, "buku, arsip, log", 3, {"type": "paper", "n": 1}),
    "paper_rustle": SND("Kertas berdesir", "paper", 2.5, 0.3, 0.1, 0.4, False, "surat, peta", 3, {"type": "paper", "n": 4}),
    "ink_pen_scratch": SND("Pena menulis", "paper", 3, 0.3, 0.1, 0.3, False, "log, surat", 4, {"type": "scratch"}),
    "footsteps_wood": SND("Langkah di kayu", "footsteps", 4, 0.35, 0.1, 0.3, False, "dek, rumah (interpretasi)", 5, {"type": "steps", "f": 120}),
    "breath_short": SND("Napas pendek", "breathing", 3, 0.25, 0.2, 0.5, False, "subjektif, takut", 7, {"type": "breath"}),
    "clock_tick": SND("Detak jam", "clock", 8, 0.3, 0.1, 0.4, True, "waktu, menunggu", 5, {"type": "tick", "bpm": 60}),
    "clock_stop": SND("Jam berhenti", "clock", 2, 0.35, 0, 0.2, False, "waktu berhenti", 7, {"type": "tick_stop"}),
    "water_drip": SND("Tetes air", "water", 6, 0.3, 0.1, 0.4, True, "gua, palka, bawah tanah", 4, {"type": "drip"}),
    "water_bilge_slosh": SND("Air di palka", "water", 8, 0.3, 0.5, 1, True, "palka berisi air", 5, {"type": "noise_swell", "lp": 350, "rate": 0.3}),
    "radio_sos_morse": SND("Sinyal SOS (Morse)", "radio", 4.5, 0.35, 0.05, 0.4, False, "panggilan darurat, ruang radio", 8, {"type": "morse_sos", "f": 720}),
    "war_distant": SND("Perang di kejauhan (meriam, tembakan)", "war", 5.5, 0.4, 0.1, 1.2, False, "perang, serangan (teori)", 8, {"type": "war_distant"}),
    "thunder_distant": SND("Guntur jauh", "thunder", 5, 0.4, 0.1, 2.5, False, "badai (teori)", 7, {"type": "thunder"}),
    "impact_low_hit": SND("Bass hit", "impact", 2.5, 0.55, 0, 1.8, False, "fakta penting, hook", 8, {"type": "hit", "f": 48}),
    "impact_knock_three": SND("Ketukan tiga kali", "impact", 2.5, 0.45, 0, 0.3, False, "pintu, misteri", 8, {"type": "knock", "n": 3}),
    "tension_riser": SND("Riser tegang", "tension", 4, 0.3, 1.5, 0.3, False, "menjelang klimaks", 8, {"type": "riser"}),
    "tension_pulse": SND("Denyut tegang", "tension", 8, 0.25, 1, 1, True, "investigasi", 6, {"type": "pulse", "f": 55, "bpm": 72}),
    "silence_room_tone": SND("Room tone (hampir sunyi)", "silence", 6, 0.06, 0.3, 0.3, True, "silence drop, pertanyaan", 2, {"type": "roomtone"}),
    "reverse_swell": SND("Reverse swell", "reverse", 2.5, 0.4, 2.0, 0.05, False, "sebelum transisi / reveal", 7, {"type": "reverse_swell"}),
    "low_drone_sea": SND("Drone rendah laut", "low_drone", 20, 0.22, 3, 3, True, "laut, misteri", 6, {"type": "drone", "f": 55}),
    "low_drone_sub": SND("Sub-bass rumble", "low_drone", 15, 0.25, 2, 2, True, "klimaks, gua", 7, {"type": "drone", "f": 38}),
    "archive_crackle": SND("Crackle arsip", "archive_noise", 10, 0.15, 0.5, 0.5, True, "foto, koran, mitos", 3, {"type": "crackle"}),
    "distant_whisper_wind": SND("Bisik angin jauh (ambigu)", "wind", 6, 0.12, 1.5, 1.5, False, "legenda, interpretasi", 6, {"type": "wind", "lp": 1500, "tone": 300}),
}
for k, v in SOUNDS.items():
    v["filename"] = "audio/%s/%s.wav" % (v["category"], k)

MUSIC = {
    "tracks": {
        "drone_cold_sea": {"name": "Drone laut dingin", "filename": "audio/music/drone_cold_sea.wav", "mood": "misteri dingin", "bpm": None,
                           "synth": {"type": "pad", "root": 55, "chord": [1, 1.5, 2.0], "lfo": 0.05}, "volume_default": 0.28},
        "pulse_investigation": {"name": "Denyut investigasi", "filename": "audio/music/pulse_investigation.wav", "mood": "investigasi", "bpm": 72,
                                "synth": {"type": "pulse_pad", "root": 65.4, "chord": [1, 1.2, 1.5], "bpm": 72}, "volume_default": 0.25},
        "strings_unease": {"name": "Ketegangan halus", "filename": "audio/music/strings_unease.wav", "mood": "tegang", "bpm": None,
                           "synth": {"type": "pad", "root": 61.7, "chord": [1, 1.06, 1.5, 2.12], "lfo": 0.08}, "volume_default": 0.25},
        "music_box_memory": {"name": "Kotak musik kenangan (mitos)", "filename": "audio/music/music_box_memory.wav", "mood": "kenangan, mitos", "bpm": 60,
                             "synth": {"type": "plucks", "root": 523, "scale": [1, 1.189, 1.335, 1.498, 1.782], "bpm": 60}, "volume_default": 0.2},
        "low_choir_legend": {"name": "Pad paduan suara rendah (legenda)", "filename": "audio/music/low_choir_legend.wav", "mood": "legenda", "bpm": None,
                             "synth": {"type": "pad", "root": 98, "chord": [1, 1.2, 1.5], "lfo": 0.04}, "volume_default": 0.22},
        "ending_suspended": {"name": "Akhir menggantung", "filename": "audio/music/ending_suspended.wav", "mood": "pertanyaan", "bpm": None,
                             "synth": {"type": "pad", "root": 73.4, "chord": [1, 1.414, 2.0], "lfo": 0.03}, "volume_default": 0.22},
    }
}

AUDIO_RULES = {
    "narration_volume": 1.0, "music_max_ratio": 0.35, "music_min_ratio": 0.25, "ambience_max_ratio": 0.25, "ambience_min_ratio": 0.15,
    "sfx_peak_max": 0.8, "max_primary_sfx_per_scene": 3, "duck_db_under_narration": -8,
    "silence_drop_before_key_fact": {"duration": 0.6, "music_to": 0.0},
}

# ------------------------------------------------------------------ validity styles
VALIDITY = {
    "fact": {"label": "FAKTA", "grade": {"saturation": 0.8, "tint": "#a3b8ba", "tint_opacity": 0.12}, "palette": ["#3d5257", "#7f9597", "#c9d0cf"],
             "camera_allowed": ["locked_off", "slow_push_in", "cinematic_push", "cinematic_pull", "slow_pull_out", "overhead_evidence_camera", "push_to_detail",
                                "rack_focus", "pan_left", "pan_right", "tilt_up", "tilt_down", "lateral_tracking", "map_trace_camera", "subtle_camera_breathing",
                                "restrained_handheld", "parallax_drift", "extreme_pull_out", "sudden_zoom", "reveal_from_behind_object", "slow_reveal_drift", "follow_light", "vertical_tracking", "orbital_camera", "focus_shift"],
             "camera_forbidden": ["handheld_shake", "first_person_flashlight", "underwater_drift"],
             "transitions": ["cut", "match_cut", "sound_bridge", "pull_out", "impact_cut", "evidence_montage"],
             "required_prompt_words": ["documentary"], "forbidden_prompt_words": ["possible", "imagined", "legend says"],
             "label_required": False, "max_fog": 0.5, "rules": ["visual lebih jelas", "kamera stabil", "arsip, peta, benda, lokasi nyata", "jangan menambah kejadian yang tidak tercatat"]},
    "myth": {"label": "MITOS / FIKSI", "grade": {"saturation": 0.0, "tint": "#c9a06b", "tint_opacity": 0.55}, "palette": ["#3b2a18", "#8a6a43", "#d8c39a"],
             "camera_allowed": None, "camera_forbidden": ["restrained_handheld"],
             "transitions": ["paper_texture", "page_turn", "ink", "cut"], "required_prompt_words": ["illustration", "myth"],
             "forbidden_prompt_words": ["photograph", "documentary footage"], "label_required": True, "overlay_atmosphere": "paper_overlay_myth",
             "rules": ["sepia", "tekstur kertas", "ilustrasi/halaman cetak", "label mitos atau fiksi", "transisi halaman atau tinta"]},
    "theory": {"label": "TEORI · BELUM TERBUKTI", "grade": {"saturation": 0.55, "tint": "#5c74a8", "tint_opacity": 0.35}, "palette": ["#0e1730", "#2c3f66", "#7f93b8"],
               "camera_allowed": None, "camera_forbidden": ["locked_off", "sudden_zoom", "overhead_evidence_camera"],
               "transitions": ["fog_wipe", "fog_reveal", "cut", "sound_bridge"], "required_prompt_words": ["possible", "unconfirmed"],
               "forbidden_prompt_words": ["proven", "confirmed", "actual event"], "label_required": True, "min_fog": 0.3, "overlay_atmosphere": "fog_dense_low",
               "rules": ["biru gelap", "kabut", "objek sebagian tertutup", "tidak boleh tampil sebagai kejadian pasti", "kata possible/suggested/unconfirmed"]},
    "interpretation": {"label": "INTERPRETASI", "grade": {"saturation": 0.25, "tint": "#8c8f94", "tint_opacity": 0.2}, "palette": ["#141618", "#4a4e52", "#a3a7ab"],
                       "camera_allowed": None, "camera_forbidden": ["overhead_evidence_camera", "push_to_detail"],
                       "transitions": ["cut", "shadow", "silhouette_reveal", "fog_wipe"], "required_prompt_words": ["symbolic"], "forbidden_prompt_words": ["face", "portrait"],
                       "label_required": False, "character_visibility_max": "silhouette",
                       "rules": ["desaturasi", "siluet", "simbol", "tidak literal", "ruang kosong dan framing ambigu"]},
    "question": {"label": "", "grade": {"saturation": 0.6, "tint": "#9aa3a8", "tint_opacity": 0.15}, "palette": ["#0c0f11", "#3a4246", "#a9b1b4"],
                 "camera_allowed": ["locked_off", "subtle_camera_breathing", "camera_stops_before_object", "cinematic_pull", "slow_pull_out"],
                 "camera_forbidden": ["handheld_shake", "sudden_zoom", "orbital_camera"], "transitions": ["cut", "fog_reveal", "ending_hold", "smash_to_black"],
                 "required_prompt_words": ["unresolved"], "forbidden_prompt_words": ["solved", "answer revealed"], "label_required": False, "min_duration": 4.0,
                 "rules": ["kamera statis", "informasi dikurangi", "tahan frame lebih lama", "akhiri dengan objek yang tidak terjawab"]},
}

STAGING = {
    "fields": ["focal_point", "visual_question", "eye_path", "foreground_shape", "background_depth", "primary_motion", "secondary_motion", "emotional_pause"],
    "rules": [
        {"id": "ST01", "rule": "Satu focal point utama per scene.", "check": "focal_point_set"},
        {"id": "ST02", "rule": "Kamera bergerak menuju focal point.", "check": "camera_toward_focus"},
        {"id": "ST03", "rule": "Gerakan utama terjadi lebih dulu.", "check": "primary_first"},
        {"id": "ST04", "rule": "Gerakan sekunder terlambat 100–400 ms.", "check": "secondary_delay", "min": 0.1, "max": 0.4},
        {"id": "ST05", "rule": "Atmosfer bergerak paling lambat.", "check": "atmosphere_slowest"},
        {"id": "ST06", "rule": "Foreground bergerak paling sedikit (selain parallax kamera).", "check": "foreground_least"},
        {"id": "ST07", "rule": "Sisakan ruang kosong untuk subtitle (y 0.72–0.9).", "check": "subtitle_zone_clear", "zone": [0.72, 0.9]},
        {"id": "ST08", "rule": "Jangan menaruh objek penting di belakang teks.", "check": "focal_not_under_subtitle"},
        {"id": "ST09", "rule": "Tidak semua scene zoom; maksimal 2 scene berturut-turut dengan preset zoom.", "check": "zoom_streak", "max": 2},
        {"id": "ST10", "rule": "Satu gerakan kamera per scene.", "check": "single_camera_move"},
    ],
    "pacing": {"hook": "cepat dan kuat", "context": "stabil dan mudah dibaca", "evidence": "perlahan, beri ruang mengamati", "theory": "ambigu dan berkabut",
               "climax": "kurangi gerakan", "open_ending": "tahan frame, jangan buru-buru cut"},
    "emotion_curve_10": [7, 4, 5, 6, 8, 7, 5, 8, 9, 8],
    "layer_order": ["background", "midground", "subject", "foreground", "atmosphere", "light", "camera", "subtitle"],
}

CHECKLIST = {
    "items": [
        {"id": "MQ01", "text": "Tidak ada gambar statis yang hanya digeser: tiap scene punya >= 3 layer bergerak dengan kecepatan berbeda.", "auto": "layer_speed_spread"},
        {"id": "MQ02", "text": "Zoom tidak monoton: preset kamera tidak sama di 2 scene berurutan.", "auto": "camera_repeat"},
        {"id": "MQ03", "text": "Animasi tidak sama di semua scene: variasi preset kamera >= 50% jumlah scene.", "auto": "camera_variety"},
        {"id": "MQ04", "text": "Dissolve tidak berulang: maks 2 dissolve, >= 60% transisi cut/match cut/sound bridge/movement.", "auto": "transition_mix"},
        {"id": "MQ05", "text": "Objek tidak berpindah tanpa alasan: keyframe posisi besar butuh alasan (staging.primary_motion).", "auto": "unmotivated_move"},
        {"id": "MQ06", "text": "Karakter tidak terasa cutout: karakter punya secondary motion (silhouette_hold / follow-through).", "auto": "character_secondary"},
        {"id": "MQ07", "text": "Background punya kedalaman: ada layer background + midground/atmosphere + foreground.", "auto": "depth_layers"},
        {"id": "MQ08", "text": "Gerakan tidak kaku: kamera tidak pakai easing linear.", "auto": "camera_easing"},
        {"id": "MQ09", "text": "Kamera punya fokus dramatis: focal point diisi.", "auto": "focal_point"},
        {"id": "MQ10", "text": "Motion tidak terlalu cepat: zoom per detik <= 0.04 kecuali sudden_zoom.", "auto": "camera_speed"},
        {"id": "MQ11", "text": "Tidak semua elemen bergerak bersamaan: ada delay sekunder 0.1–0.4 dtk.", "auto": "secondary_delay"},
        {"id": "MQ12", "text": "Intensitas tidak datar: maksimal 30% scene di intensitas 8–9.", "auto": "intensity_curve"},
    ]
}

# ------------------------------------------------------------------ story templates (15)
def beat(name, share, validity, kits, cams, trans, atmos, sfx, note):
    return {"beat": name, "share": share, "validity": validity, "kits": kits, "camera": cams, "transition_in": trans,
            "atmosphere": atmos, "sfx": sfx, "note": note}


def tpl(label, mystery, scenes, hook, esc, ev, contra, theory, climax, ending, beats, vocab, pacing="hook 3–5 dtk, bukti 6–8 dtk, ending 6–8 dtk"):
    return {"label": label, "mystery_type": mystery, "recommended_scene_count": scenes, "recommended_pacing": pacing,
            "structure": {"hook": hook, "escalation": esc, "evidence": ev, "contradiction": contra, "theory": theory, "climax": climax, "open_ending": ending},
            "beats": beats, "recommended_visual_vocabulary": vocab, "emotion_curve": [7, 4, 5, 6, 8, 7, 5, 8, 9, 8][:scenes] + [8] * max(0, scenes - 10)}


def std_beats(sea=True, hook_kit="sea_day_ship", place_kit="open_sea_empty", evidence_kit="evidence_table_overhead", archive_kit="archive_room",
              theory_kit="storm_sea", end_kit="abstract_void_question", inside_kit="cabin_lantern"):
    return [
        beat("hook", 0.08, "fact", [hook_kit], ["cinematic_push", "sudden_zoom"], "cut", "sea_mist_horizon", ["impact_low_hit"], "Gambar paling aneh dulu; 1 kalimat."),
        beat("context", 0.10, "fact", [place_kit, "map_table_overhead"], ["map_trace_camera", "slow_pull_out"], "match_cut", "fog_light", ["paper_rustle"], "Siapa, kapan, di mana."),
        beat("escalation", 0.10, "fact", [inside_kit], ["hidden_observer_camera", "lateral_tracking"], "sound_bridge", "lantern_warm", ["wood_creak_01"], "Detail yang tidak cocok."),
        beat("evidence", 0.12, "fact", [evidence_kit], ["overhead_evidence_camera", "rack_focus"], "cut", "dust_motes_beam", ["paper_page_turn"], "Bukti perlahan, tahan frame."),
        beat("evidence", 0.10, "fact", [evidence_kit, archive_kit], ["push_to_detail", "locked_off"], "cut", "heat_shimmer_none", ["clock_tick"], "Bukti kedua / yang hilang."),
        beat("contradiction", 0.10, "myth", ["newspaper_desk"], ["slow_push_in", "parallax_drift"], "paper_texture", "paper_overlay_myth", ["archive_crackle"], "Mitos populer vs catatan."),
        beat("theory", 0.10, "theory", [theory_kit], ["parallax_drift", "camera_stops_before_object"], "fog_wipe", "fog_dense_low", ["thunder_distant"], "Teori 1, ditandai belum terbukti."),
        beat("theory", 0.10, "theory", [theory_kit, "open_sea_lifeboat"], ["slow_pull_out", "underwater_drift"], "cut", "fog_bank_front", ["low_drone_sea"], "Teori 2."),
        beat("climax", 0.10, "fact", [hook_kit, "ship_deck_empty"], ["locked_off", "cinematic_pull"], "silence_drop", "fog_light", ["impact_low_hit"], "Fakta yang tetap mengganggu; kurangi gerak."),
        beat("open_ending", 0.10, "question", [end_kit, "empty_horizon_dusk"], ["locked_off", "subtle_camera_breathing"], "fog_reveal", "single_light_void", ["silence_room_tone"], "Pertanyaan; tahan frame."),
    ]


def custom(kits):
    b = std_beats()
    for i, k in kits.items():
        b[i]["kits"] = [k] + b[i]["kits"][1:]
    return b


TEMPLATES = {
    "ship_vanished": tpl("Kapal hilang / ditemukan kosong", "kapal_hilang", 10, "Kapal ditemukan berlayar tanpa awak", "Kondisi kapal normal, orang hilang",
                         "Log, sekoci hilang, muatan", "Mitos populer vs catatan resmi", "Uap muatan, cuaca, pompa", "Satu fakta yang tidak cocok", "Ke mana mereka pergi?",
                         std_beats(), ["sea_day_ship", "ship_deck_empty", "slate_log", "map_table_overhead", "fog_wipe", "low_drone_sea"]),
    "plane_vanished": tpl("Pesawat hilang", "pesawat_hilang", 10, "Pesan radio terakhir", "Jejak radar/radio menghilang", "Rute, cuaca, sinyal", "Laporan saksi bertentangan",
                          "Kerusakan, navigasi, cuaca", "Pencarian tanpa hasil", "Sinyal yang tidak pernah dijawab",
                          custom({0: "radio_room", 2: "radio_room", 9: "empty_horizon_dusk"}), ["radio_room", "map_table_overhead", "radio_interference", "radio_static"]),
    "person_missing": tpl("Orang hilang", "orang_hilang", 9, "Benda terakhir yang ditinggalkan", "Jejak terakhir", "Saksi terakhir, foto", "Kesaksian berbeda",
                          "Kecelakaan, pergi sendiri", "Detail yang hilang", "Benda masih menunggu pemiliknya",
                          custom({0: "dark_room_photo", 1: "village_empty", 2: "night_window_rain"})[:9], ["dark_room_photo", "photo_old", "silhouette_back_far"]),
    "village_empty": tpl("Desa kosong", "desa_lenyap", 10, "Desa utuh tanpa penduduk", "Rumah masih berisi", "Catatan penduduk, arsip", "Cerita lokal vs arsip",
                         "Wabah, migrasi, konflik", "Lokasi masih kosong", "Siapa yang terakhir pergi?", custom({0: "village_empty", 1: "village_empty", 2: "basement_cellar"}),
                         ["village_empty", "forest_fog", "archive_room"]),
    "last_radio": tpl("Pesan radio terakhir", "pesan_radio", 9, "Kutipan pesan terakhir", "Transmisi terputus", "Log radio, koordinat", "Tidak ada catatan registrasi",
                      "Gas beracun, kebakaran, hoaks", "Pesan terakhir diulang", "Siapa pengirimnya?", custom({0: "radio_room", 2: "radio_room", 3: "radio_room"})[:9],
                      ["radio_room", "radio_interference", "radio_signal_lost"]),
    "failed_expedition": tpl("Ekspedisi gagal", "ekspedisi_gagal", 10, "Benda ekspedisi ditemukan", "Rute ke tempat ekstrem", "Catatan terakhir, peta", "Kesaksian penduduk lokal",
                             "Penyakit, cuaca, salah navigasi", "Penemuan modern", "Apa yang terjadi di hari-hari terakhir?",
                             custom({0: "arctic_ice_ships", 1: "map_table_overhead", 2: "snow_slope_tent", 6: "arctic_ice_ships"}), ["arctic_ice_ships", "snow_slope_tent", "letter"]),
    "treasure": tpl("Harta karun", "harta_karun", 9, "Peta dengan tanda", "Pencarian berulang", "Dokumen, koin, catatan", "Klaim vs bukti", "Lokasi alternatif",
                    "Penggalian terakhir", "Masih di bawah sana?", custom({0: "map_table_overhead", 2: "cave_mouth"})[:9], ["map_table_overhead", "cave_mouth", "key_old"]),
    "forbidden_island": tpl("Pulau terlarang", "pulau_terlarang", 9, "Pulau dari kejauhan", "Larangan berkunjung", "Catatan kunjungan", "Legenda lokal vs catatan",
                            "Alasan ekologis/politik", "Kapal yang kembali", "Apa yang dijaga di sana?", custom({0: "lighthouse_island", 1: "harbor_fog"})[:9], ["lighthouse_island", "harbor_fog"]),
    "abandoned_house": tpl("Rumah terbengkalai", "rumah_terbengkalai", 9, "Pintu yang terbuka", "Ruangan yang ditinggal", "Benda pribadi", "Cerita tetangga",
                           "Penjelasan rasional", "Satu ruangan terkunci", "Mengapa tidak ada yang kembali?", custom({0: "cabin_doorway_dark", 2: "basement_cellar", 3: "dark_room_photo"})[:9],
                           ["cabin_doorway_dark", "basement_cellar", "door_slow_open"]),
    "local_legend": tpl("Legenda lokal", "legenda", 10, "Larangan atau pantangan", "Asal-usul cerita", "Fakta tempat dan tradisi", "Versi cerita berbeda",
                        "Penjelasan alam/sosial", "Tradisi yang masih hidup", "Apa yang membuat cerita bertahan?",
                        custom({0: "beach_south_sea", 1: "beach_south_sea", 5: "newspaper_desk"}), ["beach_south_sea", "paper_texture", "silhouette_robed_far"]),
    "mysterious_artifact": tpl("Artefak misterius", "benda_terkutuk", 9, "Benda di vitrin", "Asal-usul", "Analisis, catatan museum", "Klaim kutukan vs data", "Pemalsuan, salah identifikasi",
                               "Satu detail yang tidak terjelaskan", "Benda itu masih di sana", custom({0: "dark_room_photo", 2: "evidence_table_overhead"})[:9], ["evidence_table_overhead", "object_reveal"]),
    "impossible_photo": tpl("Foto yang tidak masuk akal", "foto", 8, "Foto diperbesar", "Konteks foto", "Metadata, saksi", "Interpretasi berbeda", "Paparan ganda, editing",
                            "Detail di sudut foto", "Siapa di foto itu?", custom({0: "dark_room_photo", 1: "dark_room_photo", 3: "dark_room_photo"})[:8], ["dark_room_photo", "push_to_detail", "rack_focus"]),
    "last_witness": tpl("Saksi terakhir", "saksi", 9, "Kalimat saksi", "Siapa saksi itu", "Catatan sidang", "Kesaksian berubah", "Salah ingat, tekanan", "Saksi menghilang",
                        "Apa yang sebenarnya ia lihat?", custom({0: "office_lamp", 2: "office_lamp", 3: "archive_room"})[:9], ["office_lamp", "silhouette_seated_writing"]),
    "found_object": tpl("Benda yang ditemukan", "benda_ditemukan", 8, "Benda di tempat yang salah", "Penemuan", "Analisis benda", "Asal tidak cocok", "Hanyut, dibuang, ditanam",
                        "Pemilik tidak ditemukan", "Bagaimana benda itu sampai di sana?", custom({0: "beach_south_sea", 2: "evidence_table_overhead"})[:8], ["bottle_message", "beach_south_sea"]),
    "unsolved_history": tpl("Misteri sejarah belum terpecahkan", "sejarah", 10, "Tanggal dan tempat", "Kejadian utama", "Dokumen resmi", "Versi yang dihapus/berbeda", "Teori sejarawan",
                            "Bukti modern", "Satu pertanyaan tersisa", custom({0: "archive_room", 1: "map_table_overhead"}), ["archive_room", "newspaper_desk", "time_jump"]),
}


def main():
    dump("transitions.json", TRANSITIONS)
    dump("atmosphere_presets.json", ATMOS)
    dump("sound_library.json", {"rules": AUDIO_RULES, "sounds": SOUNDS})
    dump("music_library.json", MUSIC)
    dump("validity_styles.json", VALIDITY)
    dump("staging_rules.json", STAGING)
    dump("motion_quality_checklist.json", CHECKLIST)
    dump("story_templates.json", TEMPLATES)
    print(len(TRANSITIONS), "transitions,", len(ATMOS), "atmosphere,", len(SOUNDS), "sounds,", len(MUSIC["tracks"]), "music,", len(TEMPLATES), "templates")


if __name__ == "__main__":
    main()
