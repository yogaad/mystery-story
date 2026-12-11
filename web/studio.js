/* Mystery History Animator - Studio flow:
   Riset: deep-search prompt + visual dictionary as JSON to paste into any LLM.
   Produksi: import the LLM's JSON answer, narration WAV + local Whisper sync, AI image cards, storyboard sheets.
   Pengaturan: Whisper backend. */
'use strict';

async function copyText(t, what) {
  try { await navigator.clipboard.writeText(t); toast((what || 'Teks') + ' disalin'); }
  catch (e) {
    const ta = document.createElement('textarea'); ta.value = t; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); toast((what || 'Teks') + ' disalin'); } catch (e2) { toast('Salin manual: pilih teks lalu Cmd+C', 4000); }
    ta.remove();
  }
}

/* ------------------------------------------------------------ Riset: deep-search prompt panel */
function deepSearchPanel() {
  const p = S.project || {};
  const tpls = S.lib.story_templates || {};
  return `<div class="panel" id="dsPanel">
    <h2>Prompt deep search (untuk LLM mana pun)</h2>
    <div class="tiny muted">Isi topik, buat prompt, lalu tempel ke ChatGPT, Claude, Gemini, Perplexity atau LLM lain yang punya deep research.
      Prompt berisi aturan fakta/mitos/teori, kamus visual (hanya id yang dikenal aplikasi) dan bentuk JSON jawaban (MHA_IMPORT_V1).
      Jawabannya ditempel di halaman <b>Produksi</b>.</div>
    <label>Topik</label><textarea id="dsTopic" rows="2" placeholder="mis. Misteri kapal Mary Celeste 1872">${esc(p.topic || p.title || '')}</textarea>
    <div class="kv3">
      <div><label>Durasi maksimal (detik)</label><input id="dsSec" type="number" value="90" min="15" max="180"></div>
      <div><label>Kata minimum</label><input id="dsWmin" type="number" value="94"></div>
      <div><label>Kata maksimum</label><input id="dsWmax" type="number" value="166"></div>
    </div>
    <div class="tiny muted" id="dsWps">Jumlah kata dihitung otomatis dari durasi dan kecepatan suara TTS kamu.</div>
    <div class="kv">
      <div><label>Template cerita</label><select id="dsTpl"><option value="">(biar LLM memilih)</option>${optObj(tpls, p.template_id)}</select></div>
      <div><label>Bahasa narasi</label><select id="dsLang">${opt(['id', 'en'], 'id', { id: 'Indonesia', en: 'English' })}</select></div>
    </div>
    <label>Catatan tambahan (opsional)</label><input id="dsNotes" placeholder="mis. fokus ke catatan sidang Gibraltar, hindari teori monster laut">
    <div class="row" style="margin-top:8px">
      <button class="primary" id="dsMake">Buat prompt</button>
      <button id="dsCopy" disabled>Salin prompt</button>
      <button id="dsCopyJson" disabled>Salin JSON saja</button>
      <button id="dsDict">Salin kamus JSON</button>
    </div>
    <textarea id="dsOut" rows="10" readonly placeholder="Prompt muncul di sini" style="margin-top:8px;font-family:Menlo,monospace;font-size:11px"></textarea>
    <div class="tiny muted" id="dsInfo"></div>
  </div>`;
}

function bindDeepSearch() {
  if (!$('#dsPanel')) return;
  let last = null;
  // kata = durasi x kecepatan suara kamu (diukur otomatis tiap sinkron Whisper), supaya video pas di target durasi
  let wps = 1.9;
  const words = () => {
    const sec = +$('#dsSec').value || 60;
    // maksimal, bukan target pas: cerita lengkap & valid lebih penting; batas bawah supaya tetap ada isinya
    $('#dsWmin').value = Math.round(sec * wps * 0.55); $('#dsWmax').value = Math.round(sec * wps * 0.97);
    $('#dsWps').textContent = 'Suara TTS kamu ±' + wps.toFixed(2).replace('.', ',') + ' kata/detik → maksimal ' + $('#dsWmax').value +
      ' kata supaya video tidak lebih dari ' + sec + ' detik (diukur otomatis setiap sinkron Whisper).';
  };
  $('#dsSec').oninput = words;
  words();
  api('GET', '/api/settings').then((st) => { if (+st.voice_wps > 0.5) { wps = +st.voice_wps; words(); } }).catch(() => {});
  $('#dsMake').onclick = async () => {
    const topic = $('#dsTopic').value.trim();
    if (!topic) { toast('Isi topik dulu'); return; }
    try {
      last = await api('POST', '/api/llm/prompt', { topic, seconds: +$('#dsSec').value || 90, words: [+$('#dsWmin').value || 94, +$('#dsWmax').value || 166],
        template_id: $('#dsTpl').value || null, language: $('#dsLang').value, notes: $('#dsNotes').value.trim() });
      $('#dsOut').value = last.prompt;
      $('#dsCopy').disabled = $('#dsCopyJson').disabled = false;
      $('#dsInfo').textContent = last.prompt.length.toLocaleString() + ' karakter. Balasan LLM: satu objek JSON, tempel di Produksi.';
    } catch (e) { toast(e.message, 4000); }
  };
  $('#dsCopy').onclick = () => last && copyText(last.prompt, 'Prompt');
  $('#dsCopyJson').onclick = () => last && copyText(JSON.stringify(last.request, null, 1), 'JSON permintaan');
  $('#dsDict').onclick = async () => {
    try { copyText(JSON.stringify(await api('GET', '/api/llm/dictionary'), null, 1), 'Kamus JSON'); } catch (e) { toast(e.message, 4000); }
  };
}

/* ------------------------------------------------------------ Produksi */
function syncTable(sync) {
  if (!sync || !sync.rows) return '';
  const rows = sync.rows.map((r) => `<tr style="${r.ok ? '' : 'color:var(--err)'}"><td>${r.start.toFixed(2)}–${r.end.toFixed(2)}</td>
    <td>${r.speech ? r.speech[0].toFixed(2) + '–' + r.speech[1].toFixed(2) : 'tidak ada suara'}</td>
    <td>${r.error !== undefined ? r.error.toFixed(2) + ' dtk' : '—'}</td><td>${r.ok ? '✓' : '✗'}</td><td>${esc(r.text)}</td></tr>`).join('');
  return `<div class="row" style="margin:6px 0"><span class="pill" style="color:${sync.max_error_s <= 0.25 ? 'var(--ok)' : 'var(--err)'}">selisih terbesar ${sync.max_error_s.toFixed(2)} dtk</span>
    <span class="pill">${sync.rows.length - sync.bad.length}/${sync.rows.length} baris sinkron (≤ 0,25 dtk)</span></div>
    <table class="dict"><tr><th>SRT</th><th>Suara terdeteksi</th><th>Selisih</th><th></th><th>Teks</th></tr>${rows}</table>`;
}

async function renderStudio() {
  const app = $('#app');
  const p = S.project;
  const nar = (p && p.audio && p.audio.narration) || {};
  const scenes = p ? p.scenes : [];
  const STEPS = [['import', 'Naskah & scene dari JSON'], ['audio', 'Suara narasi masuk'], ['sync', 'Sinkron suara ↔ subtitle (Whisper)'],
    ['images', 'Gambar: footage / AI, maks 4 per video'], ['thumbnail', 'Thumbnail di awal video'], ['validate', 'Validasi']];
  app.innerHTML = `
  <div class="panel" id="autoPanel">
    <h2>Buat video otomatis</h2>
    <div class="tiny muted">Hanya 2 langkah. Sisanya (sinkron, gambar, thumbnail, validasi) jalan sendiri.</div>
    <div class="grid" style="grid-template-columns: minmax(0,2fr) minmax(0,1fr);margin-top:8px">
      <div>
        <label><b>1.</b> Tempel jawaban JSON dari LLM, atau buat otomatis (Opus 5.5)</label>
        <div class="row" style="margin-bottom:4px"><input id="llmTopic" placeholder="Topik, mis. Kapal Mary Celeste ditemukan kosong, 1872" style="flex:1"><button id="llmGen">Buat dengan LLM</button></div>
        <textarea id="llmText" rows="8" placeholder='{"format":"MHA_IMPORT_V1", ...}' style="font-family:Menlo,monospace;font-size:11px">${esc(S._llmText || '')}</textarea>
      </div>
      <div>
        <label><b>2.</b> Pilih file suara narasi (WAV/MP3), atau kosongkan: suara dibuat TTS</label>
        <input type="file" id="apWav" accept="audio/*,.wav">
        <div class="tiny muted" style="margin-top:4px">${nar.file ? 'Project aktif sudah punya suara: <code>' + esc(nar.file) + '</code>. Kosongkan pilihan ini untuk memakainya.' : ''}</div>
        <label style="margin-top:10px">Simpan ke</label>
        <select id="apTarget"><option value="">Project baru</option>${p ? `<option value="${esc(p.id)}">Ganti isi project aktif: ${esc(p.title)}</option>` : ''}</select>
        <button class="primary" id="apRun" style="margin-top:12px;width:100%;font-size:15px;padding:10px">▶ Buat video otomatis</button>
      </div>
    </div>
    <div id="apOut" style="margin-top:10px"></div>
  </div>
  <details style="margin-top:12px"><summary class="muted" style="cursor:pointer">Alat manual (opsional: cek JSON, import saja, sinkron ulang, gambar satu per satu, thumbnail, storyboard)</summary>
  <div class="grid" style="grid-template-columns: minmax(0,1fr) minmax(0,1fr);margin-top:8px">
    <div>
      <div class="panel">
        <h2>Import JSON saja</h2>
        <div class="tiny muted">Memakai JSON yang ditempel di kotak <b>1</b> di atas, tanpa suara.</div>
        <div class="row" style="margin-top:6px">
          <button id="llmCheck">Cek dulu</button>
          <button class="primary" id="llmNew">Import jadi project baru</button>
          ${p ? '<button id="llmHere">Import ke project ini (ganti naskah &amp; scene)</button>' : ''}
        </div>
        <div class="warnings" id="llmRep" style="margin-top:6px"></div>
      </div>
      <div class="panel" style="margin-top:12px">
        <h2>Storyboard (tanpa MP4)</h2>
        <div class="tiny muted">Tiga frame per scene (masuk, momen utama, sebelum cut) dari engine yang sama dengan MP4, plus narasi dan teks layar.</div>
        <button class="primary" id="sbMake" ${p ? '' : 'disabled'} style="margin-top:6px">Buat storyboard</button>
        <div id="sbOut" style="margin-top:8px"></div>
      </div>
    </div>
    <div>
      <div class="panel">
        <h2>Suara dan sinkron ulang</h2>
        ${p ? '' : '<div class="w">Belum ada project aktif. Pilih project: <select id="pickProj"><option value="">…memuat</option></select></div>'}
        <div id="whStatus" class="warnings"><div class="w info">Mengecek Whisper lokal…</div></div>
        <h3>a. Impor WAV sendiri</h3>
        <div class="tiny muted">Rekam atau buat suara di aplikasi TTS mana pun dari naskah project ini, lalu impor. WAV ini dikunci sebagai satu-satunya sumber waktu untuk preview, SRT dan MP4.
          Format lain (mp3, m4a) diubah ke WAV jika ffmpeg ada.</div>
        <div class="row" style="margin-top:6px"><input type="file" id="wavFile" accept="audio/*,.wav" style="flex:1" ${p ? '' : 'disabled'}><button id="wavUp" ${p ? '' : 'disabled'}>Impor</button></div>
        <div class="tiny" id="wavInfo">${nar.file ? 'Sekarang: <code>' + esc(nar.file) + '</code> · ' + (nar.duration ? nar.duration.toFixed(2) + ' dtk' : '') + ' · ' + esc(nar.voice || '') : 'Belum ada WAV narasi. Pilih file di atas: otomatis diimpor lalu disinkronkan.'}</div>
        <h3>b. Sinkronkan dengan Whisper turbo lokal</h3>
        <div class="tiny muted">Whisper mendengarkan WAV, memberi waktu per kata, lalu dicocokkan dengan naskah: waktu scene dan subtitle diatur ulang dan <code>subtitle.srt</code> ditulis ulang.
          Teks subtitle tetap dari naskah (bukan dari tebakan Whisper).</div>
        <div class="row" style="margin-top:6px">
          <button class="primary" id="whSync" disabled>Sinkronkan dengan Whisper</button>
          <button id="syncChk" ${nar.file ? '' : 'disabled'}>Cek sinkron SRT ↔ suara</button>
        </div>
        <div id="syncOut" style="margin-top:8px">${nar.sync ? '<div class="tiny muted">Sinkron terakhir: kecocokan ' + Math.round((nar.sync.match_ratio || 0) * 100) + '%' + (nar.sync.max_error_s !== undefined ? ', selisih terbesar ' + nar.sync.max_error_s + ' dtk' : '') + '</div>' : ''}</div>
      </div>
      <div class="panel" style="margin-top:12px">
        <h2>Gambar otomatis (9ai)</h2>
        <div class="tiny muted">Tiap scene dicek ke menu <b>Footage</b> lewat <code>footage_tags</code> dari LLM. Ada foto cocok: dipakai. Tidak ada: gambar dibuat dari <code>image_prompt</code> (maks 4 per video).</div>
        <div class="row" style="margin-top:6px"><button class="primary" id="autoImg" ${p && scenes.length ? '' : 'disabled'}>Buat gambar otomatis</button></div>
        <div id="autoImgOut" class="tiny" style="margin-top:6px">${scenes.map((s, i) => `<span class="pill">${i + 1}: ${esc(({ footage: 'footage', ai: 'gambar AI', pending: 'menunggu', none: 'tanpa prompt', kit: 'animasi scene', recipe: 'shot buatan' })[(s.image || {}).source] || '—')}</span>`).join(' ')}</div>
        <h3>Pasang di scene</h3>
        <div id="aiList" class="row"></div>
        <div class="kv3">
          <div><label>Scene</label><select id="aiScene">${scenes.map((s, i) => `<option value="${esc(s.id)}">${i + 1}. ${esc(s.id)} (${s.duration.toFixed(1)} dtk)</option>`).join('')}</select></div>
          <div><label>Gerak</label><select id="aiMove">${opt(['zoom_in', 'zoom_out', 'pan_right', 'pan_up'], 'zoom_in', { zoom_in: 'zoom in', zoom_out: 'zoom out', pan_right: 'pan kanan', pan_up: 'pan atas' })}</select></div>
          <div><label>Muncul / hilang (dtk dalam scene)</label><div class="row" style="flex-wrap:nowrap"><input id="aiIn" type="number" step="0.1" value="0.2"><input id="aiOut" type="number" step="0.1" placeholder="akhir"></div></div>
        </div>
        <button id="aiPlace" ${p ? '' : 'disabled'} style="margin-top:6px">Pasang gambar terpilih</button>
        <div class="warnings" id="aiBlocked" style="margin-top:6px"></div>
        <h3>Thumbnail di awal video</h3>
        <div class="tiny muted">Gambar terpilih (atau gambar "thumbnail") tampil penuh di 0,3 detik pertama scene 1 dengan teks ajakan 5–7 kata. Pisahkan baris dengan |; baris terakhir berwarna kuning.</div>
        <div class="row" style="margin-top:6px"><input id="thCta" value="KAPAL UTUH. | 10 ORANG HILANG | KE MANA?" style="flex:1"><input id="thHold" type="number" step="0.1" value="0.3" style="width:70px">
          <button id="thPlace" ${p ? '' : 'disabled'}>Jadikan thumbnail</button></div>
      </div>
    </div>
  </div>
  </details>`;

  $('#llmGen').onclick = async () => {
    const topic = $('#llmTopic').value.trim(), b = $('#llmGen');
    if (!topic) { toast('Isi topik dulu', 3000); return; }
    b.disabled = true; b.textContent = 'LLM menulis… (1-3 menit)';
    try { const r = await api('POST', '/api/llm/generate', { topic }); S._llmText = r.text; $('#llmText').value = r.text; toast('Jawaban LLM masuk ke kotak 1', 4000); }
    catch (e) { toast(e.message, 8000); }
    b.disabled = false; b.textContent = 'Buat dengan LLM';
  };
  /* one click: JSON + suara -> video siap export */
  const steps = (done, cur) => STEPS.map(([k, t]) => `<div class="tiny" style="margin:2px 0">${done.includes(k) ? '✅' : (k === cur ? '⏳' : '⬜')} ${esc(t)}</div>`).join('');
  $('#apRun').onclick = async () => {
    const out = $('#apOut'), btn = $('#apRun');
    const f = $('#apWav').files[0], target = $('#apTarget').value;
    const text = ($('#llmText').value || '').trim();
    if (!text && !target) { toast('Tempel JSON dari LLM dulu (langkah 1)', 4000); return; }
    if (target && p.scenes.length && text && !confirm('Isi project "' + p.title + '" akan diganti dengan JSON ini. Lanjut?')) return;
    const draw = (pct, msg, done, cur) => (out.innerHTML = `<div class="tiny">${esc(msg)} <b>${pct}%</b></div>
      <div style="background:#2a2a2a;border-radius:4px;height:14px;margin:4px 0 8px"><div style="width:${pct}%;height:14px;border-radius:4px;background:var(--accent,#4aa)"></div></div>` + steps(done, cur));
    btn.disabled = true;
    try {
      draw(1, 'Mengirim naskah dan suara…', [], 'import');
      const audio = f ? await new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.onerror = rej; fr.readAsDataURL(f); }) : null;
      if (target) await saveProject();
      const st = await api('POST', '/api/produce', { text, project_id: target || null, audio, filename: f ? f.name : null });
      const pid = st.project_id;
      setProject(await api('GET', '/api/projects/' + pid));
      let j;
      do {
        await new Promise((r) => setTimeout(r, 1000));
        j = await api('GET', '/api/projects/' + pid + '/produce');
        if (j.state === 'running') draw(j.pct, j.msg, j.done || [], STEPS.map((s) => s[0]).find((k) => !(j.done || []).includes(k)));
      } while (j.state === 'running');
      if (j.state === 'error') throw new Error(j.msg);
      const r = j.result, v = r.validation, im = r.images;
      setProject(r.project); S.sceneIdx = 0;
      const warn = (st.warnings || []).concat(r.apply.flags || []);
      out.innerHTML = steps(STEPS.map((s) => s[0])) + `<div class="warnings" style="margin-top:8px">
          <div class="w ${v.errors ? 'error' : 'info'}"><b>${v.errors ? 'SELESAI, tapi ada ' + v.errors + ' error' : '100% — VIDEO SIAP RENDER'}</b> ·
            ${v.scenes} scene · ${v.duration} dtk · ${v.word_count} kata · ${v.warnings} peringatan</div>
          <div class="w info">Suara ↔ naskah cocok ${Math.round((r.align.match_ratio || 0) * 100)}% · gambar: ${im.footage} footage, ${im.generated} AI${im.failed.length ? ', ' + im.failed.length + ' gagal' : ''} · thumbnail ${esc(r.thumbnail)}</div>
          ${warn.slice(0, 6).map((w) => `<div class="w">${esc(w)}</div>`).join('')}
        </div>
        <div class="row" style="margin-top:8px">
          <button class="primary" id="apExport">Berikutnya: Validasi &amp; Export →</button>
          <button id="apEditor">Lihat di Editor</button>
        </div>`;
      $('#apExport').onclick = () => setView('render');
      $('#apEditor').onclick = () => setView('editor');
    } catch (e) { out.innerHTML += `<div class="warnings"><div class="w error">${esc(e.message)}</div></div>`; }
    btn.disabled = false;
  };

  if ($('#pickProj')) api('GET', '/api/projects').then(({ projects }) => {
    $('#pickProj').innerHTML = '<option value="">(pilih)</option>' + projects.map((x) => `<option value="${esc(x.id)}">${esc(x.title)}</option>`).join('');
    $('#pickProj').onchange = async (e) => { if (e.target.value) { setProject(await api('GET', '/api/projects/' + e.target.value)); renderStudio(); } };
  });

  $('#llmText').oninput = () => { S._llmText = $('#llmText').value; };  // teks tidak hilang saat panel dirender ulang

  /* 1. LLM import */
  const rep = (r) => {
    const s = r.summary ? `<div class="w info">${esc(r.summary.title || '(tanpa judul)')} · ${r.summary.lines} kalimat · ${r.summary.scenes} scene · ${r.summary.sources} sumber · ${r.summary.notes} catatan · ${r.words || 0} kata</div>` : '';
    $('#llmRep').innerHTML = s + (r.errors || []).map((e) => `<div class="w error">${esc(e)}</div>`).join('') + (r.warnings || []).map((w) => `<div class="w">${esc(w)}</div>`).join('') +
      (!(r.errors || []).length && !(r.warnings || []).length ? '<div class="w info">Tidak ada masalah.</div>' : '');
  };
  $('#llmCheck').onclick = async () => { try { rep(await api('POST', '/api/llm/check', { text: $('#llmText').value })); } catch (e) { toast(e.message, 4000); } };
  const doImport = async (here) => {
    if (here && p.scenes.length && !confirm('Naskah dan ' + p.scenes.length + ' scene project ini akan diganti. Lanjut?')) return;
    try {
      if (here) await saveProject();
      const r = await api('POST', '/api/llm/import', { text: $('#llmText').value, project_id: here ? p.id : null });
      setProject(r.project); S.sceneIdx = 0;
      toast('Diimport: ' + r.project.scenes.length + ' scene, ' + (r.report.warnings || []).length + ' peringatan', 4000);
      renderStudio().then(() => rep(r.report));
    } catch (e) { toast(e.message, 5000); }
  };
  $('#llmNew').onclick = () => doImport(false);
  if ($('#llmHere')) $('#llmHere').onclick = () => doImport(true);

  /* 4. storyboard */
  $('#sbMake').onclick = async () => {
    $('#sbOut').innerHTML = '<div class="tiny muted">Menggambar frame…</div>';
    try {
      await saveProject();
      const r = await api('POST', '/api/projects/' + p.id + '/storyboard_sheet', {});
      const v = '?v=' + Date.now();
      $('#sbOut').innerHTML = `<div class="row tiny"><a href="${r.md}" target="_blank">storyboard.md</a><a href="${r.json}" target="_blank">storyboard.json</a>
        ${(r.missing || []).length ? '<span style="color:var(--warn)">aset hilang: ' + esc(r.missing.join(', ')) + '</span>' : ''}</div>` +
        r.pages.map((u) => `<a href="${u}${v}" target="_blank"><img src="${u}${v}" style="width:100%;margin-top:6px;border-radius:6px"></a>`).join('');
    } catch (e) { $('#sbOut').innerHTML = ''; toast(e.message, 5000); }
  };

  /* 2. narration + whisper */
  api('GET', '/api/whisper/status').then((st) => {
    $('#whStatus').innerHTML = st.available
      ? `<div class="w info">Whisper lokal siap: <b>${esc(st.backend)}</b> · model ${esc(st.model)}${st.ffmpeg ? '' : ' · ffmpeg tidak ada (hanya WAV)'}</div>`
      : `<div class="w">Whisper lokal belum terpasang, jadi sinkron otomatis belum bisa. Pasang sekali di Terminal:<br><code>${esc(st.install_hint)}</code><br>Setelah itu muat ulang halaman ini.</div>`;
    $('#whSync').disabled = !(st.available && p && nar.file);
    if (S._autoSync) { S._autoSync = false; if (!$('#whSync').disabled) $('#whSync').click(); }  // setelah impor WAV, sinkron otomatis
  }).catch((e) => { $('#whStatus').innerHTML = `<div class="w error">${esc(e.message)}</div>`; });

  $('#wavUp').onclick = async () => {
    const f = $('#wavFile').files[0];
    if (!f) { toast('Pilih file audio dulu'); return; }
    const data = await new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.onerror = rej; fr.readAsDataURL(f); });
    try {
      await saveProject();
      const r = await api('POST', '/api/projects/' + p.id + '/narration', { data, filename: f.name });
      setProject(r.project); toast('Narasi diimpor: ' + r.duration.toFixed(2) + ' dtk, menyinkronkan…'); S._autoSync = true; renderStudio();
    } catch (e) { toast(e.message, 5000); }
  };
  $('#wavFile').onchange = () => { if ($('#wavFile').files[0]) $('#wavUp').click(); };  // pilih file = langsung impor
  $('#whSync').onclick = async () => {
    const out = $('#syncOut'), btn = $('#whSync');
    const bar = (pct, msg) => (out.innerHTML = `<div class="tiny">${esc(msg)} <b>${pct}%</b></div>
      <div style="background:#2a2a2a;border-radius:4px;height:12px;margin:4px 0"><div style="width:${pct}%;height:12px;border-radius:4px;background:var(--accent,#4aa)"></div></div>`);
    btn.disabled = true; bar(0, 'Memuat model Whisper…');
    try {
      await saveProject();
      // project belum punya naskah tapi JSON LLM sudah ditempel di panel 1: import dulu ke project ini (WAV tetap)
      const pasted = ($('#llmText').value || '').trim();
      if (!S.project.scenes.length && pasted) {
        bar(0, 'Memasukkan naskah dari kotak 1 ke project ini…');
        const im = await api('POST', '/api/llm/import', { text: pasted, project_id: S.project.id });
        setProject(im.project);
      }
      if (!S.project.scenes.length) throw new Error('Project ini belum punya naskah. Tempel JSON dari LLM di kotak 1 di atas, lalu klik Sinkronkan lagi.');
      await api('POST', '/api/projects/' + p.id + '/whisper_job', {});
      let j;
      do {
        await new Promise((r) => setTimeout(r, 1000));
        j = await api('GET', '/api/projects/' + p.id + '/whisper_job');
        if (j.state === 'running') bar(j.pct, j.msg);
      } while (j.state === 'running');
      if (j.state === 'error') throw new Error(j.msg);
      const r = j.result;
      setProject(r.project);
      // scene sudah ada sekarang: hidupkan tombol yang tadinya mati karena project masih kosong
      ['#autoImg', '#sbMake', '#aiPlace', '#thPlace', '#syncChk'].forEach((id) => { if ($(id)) $(id).disabled = false; });
      if ($('#aiScene')) $('#aiScene').innerHTML = S.project.scenes.map((s, i) => `<option value="${esc(s.id)}">${i + 1}. ${esc(s.id)} (${s.duration.toFixed(1)} dtk)</option>`).join('');
      if ($('#autoImgOut')) $('#autoImgOut').innerHTML = S.project.scenes.map((s, i) => `<span class="pill">${i + 1}: ${esc(({ footage: 'footage', ai: 'gambar AI', pending: 'menunggu', none: 'tanpa prompt', kit: 'animasi scene', recipe: 'shot buatan' })[(s.image || {}).source] || '—')}</span>`).join(' ');
      const al = r.align || {};
      out.innerHTML = `<div class="warnings">
          <div class="w info"><b>100% — SELESAI.</b> SRT dan waktu scene sudah diperbarui otomatis, tidak ada yang perlu diklik untuk menyimpan.
            Berikutnya: buka menu <b>Validasi &amp; Export</b> untuk membuat MP4.</div>
          <div class="w info">Kecocokan naskah ↔ suara ${Math.round((al.match_ratio || 0) * 100)}% · durasi ${(+r.apply.duration).toFixed(2)} dtk · SRT: <code>${esc(r.apply.srt)}</code></div>
          ${(r.apply.flags || []).map((f) => `<div class="w">${esc(f)}</div>`).join('')}
          ${(al.not_heard || []).length ? `<div class="w">Ada di naskah tapi tidak terdengar: ${esc(al.not_heard.slice(0, 12).join(', '))}</div>` : ''}
          ${(al.not_in_script || []).length ? `<div class="w">Terdengar tapi tidak ada di naskah: ${esc(al.not_in_script.slice(0, 12).join(', '))}</div>` : ''}
        </div>` + syncTable(r.sync);
    } catch (e) { out.innerHTML = `<div class="warnings"><div class="w error">${esc(e.message)}</div></div>`; }
    btn.disabled = false;
  };
  $('#syncChk').onclick = async () => {
    try { await saveProject(); $('#syncOut').innerHTML = syncTable(await api('POST', '/api/projects/' + p.id + '/sync_check', {})); }
    catch (e) { toast(e.message, 5000); }
  };

  /* 3. AI images */
  $('#autoImg').onclick = async () => {
    const b = $('#autoImg'); b.disabled = true; b.textContent = 'Menyiapkan… (±30 dtk per gambar AI)';
    try {
      await saveProject();
      const r = await api('POST', '/api/projects/' + p.id + '/auto_images', {});
      setProject(r.project);
      toast(r.report.footage + ' dari footage, ' + r.report.generated + ' dibuat AI' + (r.report.failed.length ? ', ' + r.report.failed.length + ' gagal' : ''), 5000);
      await renderStudio();
      if (r.report.failed.length) $('#autoImgOut').innerHTML += r.report.failed.map((f) => `<div class="w error">${esc(f.scene)}: ${esc(f.error)}</div>`).join('');
    } catch (e) { toast(e.message, 6000); b.disabled = false; b.textContent = 'Buat gambar otomatis'; }
  };
  let pick = null;
  const loadImgs = async () => {
    const r = await api('GET', '/api/ai/images').catch(() => ({ images: [] }));
    $('#aiList').innerHTML = r.images.length ? r.images.map((im) => `<div data-n="${esc(im.name)}" ${im.blocked ? 'data-blocked="1" title="' + esc(im.blocked) + '"' : ''} style="cursor:${im.blocked ? 'not-allowed' : 'pointer'};text-align:center;font-size:11px;border:2px solid transparent;border-radius:6px;padding:2px;width:96px">
        <img src="${im.card}?v=${Date.now()}" style="height:110px;border-radius:4px;display:block;margin:auto;${im.blocked ? 'opacity:.35' : ''}"><span>${esc(im.name)}</span>
        ${im.blocked ? '<div style="color:var(--err)">jangan dipakai</div>' : ''}</div>`).join('')
      : '<span class="tiny muted">Belum ada gambar.</span>';
    $('#aiBlocked').innerHTML = r.images.filter((im) => im.blocked).map((im) => `<div class="w error">${esc(im.name)}: ${esc(im.blocked)}</div>`).join('');
    $$('#aiList [data-n]').forEach((d) => (d.onclick = () => {
      if (d.dataset.blocked) { toast('Gambar ini ditandai jangan dipakai', 3000); return; } pick = d.dataset.n; $$('#aiList [data-n]').forEach((x) => (x.style.borderColor = x === d ? 'var(--accent)' : 'transparent')); }));
  };
  loadImgs();
  $('#thPlace').onclick = async () => {
    try {
      await saveProject();
      const r = await api('POST', '/api/ai/thumbnail', { project: S.project, name: pick || 'thumbnail', cta: $('#thCta').value, hold: +$('#thHold').value || 0.3 });
      setProject(r.project); toast(r.warning || ('Thumbnail ' + (pick || 'thumbnail') + ' dipasang di awal video'), 4000);
    } catch (e) { toast(e.message, 5000); }
  };
  $('#aiPlace').onclick = async () => {
    if (!pick) { toast('Klik salah satu gambar dulu'); return; }
    try {
      await saveProject();
      const out = $('#aiOut').value;
      setProject(await api('POST', '/api/ai/card', { project: S.project, scene_id: $('#aiScene').value, name: pick, move: $('#aiMove').value,
        t_in: +$('#aiIn').value || 0.2, t_out: out === '' ? null : +out }));
      toast('Gambar ' + pick + ' dipasang di ' + $('#aiScene').value);
    } catch (e) { toast(e.message, 5000); }
  };
}

/* ------------------------------------------------------------ Pengaturan */
async function renderSettings() {
  const app = $('#app');
  app.innerHTML = '<div class="panel">Memuat pengaturan…</div>';
  let st, wh;
  try { [st, wh] = await Promise.all([api('GET', '/api/settings'), api('GET', '/api/whisper/status')]); }
  catch (e) { app.innerHTML = `<div class="panel">${esc(e.message)}</div>`; return; }
  const found = Object.keys(wh.found).filter((b) => wh.found[b]);
  app.innerHTML = `<div class="grid" style="grid-template-columns: minmax(0,1fr) minmax(0,1fr)">
    <div class="panel">
      <h2>TTS dan LLM</h2>
      <div class="tiny muted">Key dibaca dari Keychain lewat <code>aikeys</code> (<code>relay_api_key</code> untuk suara, <code>imeiji_api_key</code> untuk LLM Opus 5.5), tidak disimpan di aplikasi ini.</div>
    </div>
    <div class="panel">
      <h2>Whisper lokal (sinkron SRT)</h2>
      <div class="warnings">${wh.available ? `<div class="w info">Terpasang: ${esc(found.join(', '))} · dipakai: <b>${esc(wh.backend)}</b> (${esc(wh.model)})</div>`
        : `<div class="w">Belum ada Whisper di komputer ini. Pasang di Terminal:<br><code>${esc(wh.install_hint)}</code></div>`}
        ${wh.ffmpeg ? '' : '<div class="w">ffmpeg tidak ditemukan: <code>brew install ffmpeg</code></div>'}</div>
      <label>Backend Whisper</label><select id="whisper_backend">${opt(['auto', 'mlx', 'openai', 'faster', 'cpp'], st.whisper_backend,
        { auto: 'otomatis (yang terpasang)', mlx: 'mlx-whisper (Apple Silicon)', openai: 'openai-whisper', faster: 'faster-whisper', cpp: 'whisper.cpp' })}</select>
      <label>Bahasa narasi</label><select id="language">${opt(['id', 'en'], st.language, { id: 'Indonesia', en: 'English' })}</select>
      <div class="tiny muted" style="margin-top:6px">Model: large-v3-turbo. Diunduh otomatis saat pertama dipakai (±1,5 GB).</div>
    </div>
  </div>
  <div class="row" style="margin-top:12px"><button class="primary" id="setSave">Simpan pengaturan</button></div>`;
  $('#setSave').onclick = async () => {
    const ch = { whisper_backend: $('#whisper_backend').value, language: $('#language').value };
    try { await api('POST', '/api/settings', ch); toast('Pengaturan disimpan'); renderSettings(); } catch (e) { toast(e.message, 4000); }
  };
}
