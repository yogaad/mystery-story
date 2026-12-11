/* Mystery History Animator - Riset & Naskah view (phase 4).
   Sources + research notes (each tagged fact/myth/theory/interpretation/question)
   -> 60-second script (130-150 words) -> layered storyboard scenes. */
'use strict';
const R_BEATS = ['hook', 'context', 'escalation', 'evidence', 'contradiction', 'myth', 'theory', 'climax', 'open_ending'];
const RELIAB = ['primer', 'sekunder', 'tersier', 'fiksi', 'tidak jelas'];

function renderResearch() {
  const app = $('#app');
  const p = S.project;
  if (!p) { app.innerHTML = deepSearchPanel() + '<div class="panel muted" style="margin-top:12px">Untuk mengedit sumber dan naskah, buka atau buat project di Dashboard, atau import jawaban LLM di Produksi.</div>'; bindDeepSearch(); return; }
  const tpls = S.lib.story_templates || {};
  const wps = (p.settings && p.settings.words_per_second) || 2.5;
  const lines = (p.script && p.script.lines) || [];
  const wc = lines.reduce((a, l) => a + (l.text.trim() ? l.text.trim().split(/\s+/).length : 0), 0);
  const wmin = p.settings.word_min || 130, wmax = p.settings.word_max || 150;
  const srcIds = p.sources.map((s) => s.id);
  const srcRows = p.sources.map((s, i) => `<tr data-i="${i}">
      <td><input data-f="id" value="${esc(s.id)}" style="width:80px"></td>
      <td><input data-f="title" value="${esc(s.title)}"></td>
      <td><input data-f="year" value="${esc(s.year || '')}" style="width:60px"></td>
      <td><select data-f="reliability" style="width:110px">${opt(RELIAB, s.reliability)}</select></td>
      <td><input data-f="url" value="${esc(s.url || '')}" placeholder="url / arsip"></td>
      <td><button class="small danger" data-del="${i}">×</button></td></tr>`).join('');
  const noteRows = p.research_notes.map((n, i) => `<div class="note" data-i="${i}" style="border-left:4px solid var(--${n.validity || 'fact'});padding:6px 8px;margin:6px 0;background:var(--panel2)">
      <textarea data-f="text" rows="2">${esc(n.text)}</textarea>
      <div class="row tiny">
        <select data-f="validity" style="width:130px">${opt(Object.keys(VLABEL), n.validity, VLABEL)}</select>
        <select data-f="beat" style="width:130px"><option value="">beat otomatis</option>${opt(R_BEATS, n.beat)}</select>
        <select data-f="priority" style="width:110px">${opt(['1', '2', '3'], String(n.priority || 2), { 1: 'wajib', 2: 'normal', 3: 'opsional' })}</select>
        <input data-f="source_ids" value="${esc((n.source_ids || []).join(', '))}" placeholder="id sumber, pisahkan koma" style="flex:1">
        <label style="margin:0"><input type="checkbox" data-f="use" ${n.use === false ? '' : 'checked'} style="width:auto"> pakai</label>
        <button class="small danger" data-del="${i}">×</button>
      </div>
      ${n.validity === 'fact' && !(n.source_ids || []).length ? '<div class="tiny" style="color:var(--warn)">Fakta tanpa sumber.</div>' : ''}
      ${(n.source_ids || []).filter((x) => !srcIds.includes(x)).map((x) => `<div class="tiny" style="color:var(--warn)">Sumber "${esc(x)}" tidak ada di daftar.</div>`).join('')}
    </div>`).join('');
  const lineRows = lines.map((l, i) => `<div class="row" data-i="${i}" style="align-items:flex-start;margin:4px 0">
      <span class="pill v-${esc(l.validity)}" style="width:92px;text-align:center">${esc(VLABEL[l.validity] || l.validity)}</span>
      <select data-f="beat" style="width:120px">${opt(R_BEATS, l.beat)}</select>
      <textarea data-f="text" rows="2" style="flex:1">${esc(l.text)}</textarea>
      <select data-f="validity" style="width:120px">${opt(Object.keys(VLABEL), l.validity, VLABEL)}</select>
      <button class="small danger" data-del="${i}">×</button></div>`).join('');
  const warns = ((p.script && p.script.warnings) || []).map((w) => `<div class="w">${esc(w)}</div>`).join('');
  const wcColor = wc < wmin || wc > wmax ? 'var(--warn)' : 'var(--fact)';
  app.innerHTML = `
  <details class="panel" style="margin-bottom:12px" ${lines.length ? '' : 'open'}><summary><b>Prompt deep search + kamus JSON untuk LLM lain</b></summary>${deepSearchPanel()}</details>
  <div class="grid" style="grid-template-columns: minmax(0,1fr) minmax(0,1fr)">
    <div>
      <div class="panel">
        <h2>Topik</h2>
        <div class="kv"><div><label>Judul</label><input id="rTitle" value="${esc(p.title)}"></div>
          <div><label>Jenis misteri</label><input id="rType" value="${esc(p.mystery_type || '')}"></div></div>
        <label>Topik</label><textarea id="rTopic" rows="2">${esc(p.topic || '')}</textarea>
        <label>Template cerita</label><select id="rTpl"><option value="">(tanpa template)</option>${optObj(tpls, p.template_id)}</select>
        <div class="tiny muted" style="margin-top:4px">${esc((tpls[p.template_id] || {}).recommended_pacing || '')}</div>
      </div>
      <div class="panel" style="margin-top:12px">
        <h2>Sumber</h2>
        <table class="dict" id="srcTable"><tr><th>ID</th><th>Judul</th><th>Tahun</th><th>Jenis</th><th>URL</th><th></th></tr>${srcRows}</table>
        <button class="small" id="srcAdd" style="margin-top:6px">+ Sumber</button>
      </div>
      <div class="panel" style="margin-top:12px">
        <h2>Catatan riset</h2>
        <div class="tiny muted">Satu catatan = satu klaim. Tandai fakta, mitos, teori, interpretasi atau pertanyaan. Generator hanya memakai kalimat dari sini, tidak mengarang.</div>
        <div id="notes">${noteRows}</div>
        <div class="row"><button class="small" id="noteAdd">+ Catatan</button><button class="primary" id="genScript">Buat naskah 60 detik</button></div>
      </div>
    </div>
    <div>
      <div class="panel">
        <h2>Naskah</h2>
        <div class="row"><span class="pill" style="color:${wcColor}"><b id="wc">${wc}</b> kata</span>
          <span class="pill">target ${wmin}–${wmax}</span><span class="pill">≈ ${(wc / wps).toFixed(1)} dtk narasi</span></div>
        <div class="warnings">${warns}</div>
        <div id="lines">${lineRows || '<div class="muted tiny">Belum ada naskah. Buat dari catatan, atau tempel naskah di bawah.</div>'}</div>
        <details style="margin-top:8px"><summary class="tiny">Tempel naskah sendiri</summary>
          <div class="tiny muted">Satu kalimat per baris. Boleh diberi tanda [fakta] [mitos] [teori] [interpretasi] [pertanyaan] di awal.</div>
          <textarea id="pasteText" rows="6" placeholder="[fakta] Desember 1872, ..."></textarea>
          <button class="small" id="parseBtn">Pakai naskah ini</button></details>
        <div class="row" style="margin-top:10px"><button class="primary" id="genSb" ${lines.length ? '' : 'disabled'}>Buat storyboard dari naskah</button>
          <span class="tiny muted">${p.scenes.length ? p.scenes.length + ' scene sekarang akan diganti' : ''}</span></div>
      </div>
    </div>
  </div>`;

  bindDeepSearch();
  const commit = () => { setProject(p); markDirty(); };
  $('#rTitle').onchange = (e) => { p.title = e.target.value; commit(); };
  $('#rType').onchange = (e) => { p.mystery_type = e.target.value; commit(); };
  $('#rTopic').onchange = (e) => { p.topic = e.target.value; commit(); };
  $('#rTpl').onchange = (e) => { p.template_id = e.target.value || null; commit(); renderResearch(); };

  $$('#srcTable tr[data-i]').forEach((tr) => {
    const s = p.sources[+tr.dataset.i];
    $$('[data-f]', tr).forEach((el) => (el.onchange = () => { s[el.dataset.f] = el.dataset.f === 'year' ? (parseInt(el.value, 10) || el.value) : el.value; commit(); if (el.dataset.f === 'id') renderResearch(); }));
  });
  $$('#srcTable [data-del]').forEach((b) => (b.onclick = () => { p.sources.splice(+b.dataset.del, 1); commit(); renderResearch(); }));
  $('#srcAdd').onclick = () => { p.sources.push({ id: 'src_' + (p.sources.length + 1), title: '', year: '', type: '', reliability: 'sekunder', url: '' }); commit(); renderResearch(); };

  $$('#notes .note').forEach((d) => {
    const n = p.research_notes[+d.dataset.i];
    $$('[data-f]', d).forEach((el) => (el.onchange = () => {
      const f = el.dataset.f;
      if (f === 'source_ids') n.source_ids = el.value.split(',').map((x) => x.trim()).filter(Boolean);
      else if (f === 'use') n.use = el.checked;
      else if (f === 'priority') n.priority = +el.value;
      else n[f] = el.value || (f === 'beat' ? null : '');
      commit();
      if (f !== 'text') renderResearch();
    }));
  });
  $$('#notes [data-del]').forEach((b) => (b.onclick = () => { p.research_notes.splice(+b.dataset.del, 1); commit(); renderResearch(); }));
  $('#noteAdd').onclick = () => { p.research_notes.push({ id: 'n' + Date.now().toString(36), text: '', validity: 'fact', beat: null, source_ids: [], priority: 2 }); commit(); renderResearch(); };

  $$('#lines .row').forEach((d) => {
    const l = lines[+d.dataset.i];
    $$('[data-f]', d).forEach((el) => (el.onchange = () => { l[el.dataset.f] = el.value; commit(); renderResearch(); }));
  });
  $$('#lines [data-del]').forEach((b) => (b.onclick = () => { lines.splice(+b.dataset.del, 1); commit(); renderResearch(); }));

  const call = async (url, extra, okMsg, then) => {
    try {
      await saveProject();
      const r = await api('POST', url, Object.assign({ project: S.project }, extra || {}));
      setProject(r); toast(okMsg); (then || renderResearch)();
    } catch (e) { toast(e.message, 4000); }
  };
  $('#genScript').onclick = () => {
    if (lines.length && !confirm('Naskah sekarang akan diganti. Lanjut?')) return;
    call('/api/script/generate', {}, 'Naskah dibuat dari catatan riset');
  };
  $('#parseBtn').onclick = () => call('/api/script/parse', { text: $('#pasteText').value }, 'Naskah dipakai');
  $('#genSb').onclick = () => {
    if (p.scenes.length && !confirm(p.scenes.length + ' scene sekarang akan diganti oleh storyboard baru. Lanjut?')) return;
    call('/api/storyboard/generate', {}, 'Storyboard dibuat', () => { S.sceneIdx = 0; setView('editor'); });
  };
}
