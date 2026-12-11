/* Mystery History Animator - UI */
'use strict';
const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));
const esc = (s) => String(s === undefined || s === null ? '' : s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const VLABEL = { fact: 'Fakta', myth: 'Mitos', theory: 'Teori', interpretation: 'Interpretasi', question: 'Pertanyaan' };
const ROLES = ['background', 'midground', 'subject', 'character', 'evidence', 'foreground', 'atmosphere', 'light', 'overlay', 'subtitle'];

const api = async (method, url, body) => {
  const r = await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) });
  const j = await r.json().catch(() => ({ error: 'respon tidak valid' }));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
};
function toast(msg, ms) {
  const t = $('#toast'); t.textContent = msg; t.style.display = 'block';
  clearTimeout(toast._h); toast._h = setTimeout(() => (t.style.display = 'none'), ms || 2600);
}

const S = { view: 'dashboard', project: null, sceneIdx: 0, lib: {}, player: null, dirty: false, warnings: [] };
window.MHA = S;

async function loadLib() {
  for (const n of ['camera_presets', 'animation_presets', 'transitions', 'sound_library', 'music_library', 'story_templates', 'scene_kits', 'object_library', 'atmosphere_presets', 'validity_styles', 'rigs', 'character_actions', 'figuran']) {
    try { S.lib[n] = await api('GET', '/api/library/' + n); } catch (e) { S.lib[n] = {}; }
  }
}

function setView(v) {
  S.view = v;
  $$('#nav button').forEach((b) => b.classList.toggle('active', b.dataset.view === v));
  if (S.player) S.player.pause();
  ({ dashboard: renderDashboard, research: renderResearch, editor: renderEditor, dictionary: renderDictionary, render: renderExport, studio: renderStudio, footage: renderFootage, settings: renderSettings }[v] || renderDashboard)();
  if (v === 'editor') refreshReport();
}

function setProject(p) {
  S.project = p; try { localStorage.setItem('mha_last_project', p.id); } catch (e) { /* ignore */ }
  S.sceneIdx = Math.min(S.sceneIdx, Math.max(0, p.scenes.length - 1));
  $('#projName').textContent = p.title + ' · ' + p.scenes.length + ' scene';
}

async function openProject(id) {
  setProject(await api('GET', '/api/projects/' + id));
  S.sceneIdx = 0; setView('editor');
}

let saveTimer = null;
function markDirty(recompile) {
  S.dirty = true; $('#saveState').textContent = 'belum disimpan…';
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => saveProject(recompile), 700);
}
async function saveProject() {
  if (!S.project) return;
  try {
    const saved = await api('PUT', '/api/projects/' + S.project.id, S.project);
    const keepT = S.player ? S.player.T : 0;
    setProject(saved); S.dirty = false;
    $('#saveState').textContent = 'tersimpan ' + new Date().toLocaleTimeString();
    if (S.player) { await S.player.setProject(S.project); S.player.seek(keepT); }
    if (S.onSaved) S.onSaved();
    refreshReport();
  } catch (e) { $('#saveState').textContent = 'gagal simpan'; toast('Gagal simpan: ' + e.message); }
}

// ------------------------------------------------------------------ dashboard
async function renderDashboard() {
  const app = $('#app');
  const { projects } = await api('GET', '/api/projects');
  const tpls = S.lib.story_templates || {};
  app.innerHTML = `
  <div class="grid" style="grid-template-columns: 1fr 360px">
    <div class="panel">
      <h2>Project</h2>
      <div class="cards">${projects.map((p) => `
        <div class="card" data-id="${esc(p.id)}"><b>${esc(p.title)}</b>
          <div class="meta">${esc(p.topic || '')}</div>
          <div class="meta">${p.scenes} scene · ${esc((p.updated_at || '').slice(0, 16).replace('T', ' '))}</div></div>`).join('') ||
        '<div class="muted">Belum ada project. Buat baru, atau buka demo engine.</div>'}
      </div>
    </div>
    <div class="panel">
      <h2>Project baru</h2>
      <label>Judul</label><input id="npTitle" placeholder="Mary Celeste 1872">
      <label>Topik cerita</label><textarea id="npTopic" placeholder="Kapal ditemukan utuh tanpa awak di Atlantik"></textarea>
      <label>Template cerita</label><select id="npTpl"><option value="">(tanpa template)</option>${Object.entries(tpls).map(([k, t]) => `<option value="${k}">${esc(t.label || k)}</option>`).join('')}</select>
      <div class="row" style="margin-top:10px"><button class="primary" id="npCreate">Buat project</button><button id="demoBtn">Buka demo engine</button></div>
      <h3>Import</h3><input type="file" id="importFile" accept=".json,application/json">
      <h3>Cerita uji</h3><div class="tiny muted">Sumber + catatan riset siap pakai. Naskah dan storyboard dibuat otomatis.</div>
      <div id="stories" class="tiny"></div>
    </div>
  </div>`;
  $$('.card', app).forEach((c) => (c.onclick = () => openProject(c.dataset.id)));
  $('#npCreate').onclick = async () => {
    try {
      const p = await api('POST', '/api/projects', { title: $('#npTitle').value, topic: $('#npTopic').value, template_id: $('#npTpl').value || null });
      setProject(p); S.sceneIdx = 0; setView(S.afterCreateView || 'research');
    } catch (e) { toast(e.message); }
  };
  $('#importFile').onchange = async (e) => {
    const f = e.target.files[0]; if (!f) return;
    try { const p = await api('POST', '/api/import', JSON.parse(await f.text())); setProject(p); toast('Project diimport: ' + p.id); setView('editor'); }
    catch (err) { toast('Import gagal: ' + err.message); }
  };
  api('GET', '/api/stories').then((r) => {
    $('#stories').innerHTML = r.stories.map((s) => `<div class="row" style="margin:4px 0"><button class="small" data-story="${esc(s.id)}">Buka</button><span>${esc(s.title)} <span class="muted">· ${s.notes} catatan · ${s.sources} sumber</span></span></div>`).join('');
    $$('[data-story]').forEach((b) => (b.onclick = async () => {
      try { setProject(await api('POST', '/api/stories/' + b.dataset.story + '/load', {})); S.sceneIdx = 0; setView('research'); }
      catch (e) { toast(e.message); }
    }));
  }).catch(() => {});
  $('#demoBtn').onclick = async () => { setProject(await api('POST', '/api/demo')); S.sceneIdx = 0; setView('editor'); };
}

function download(name, obj) {
  const blob = new Blob([JSON.stringify(obj, null, 1)], { type: 'application/json' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

// ------------------------------------------------------------------ editor
function fmt(t) { return (Math.round(t * 10) / 10).toFixed(1) + 's'; }

function renderEditor() {
  const app = $('#app');
  if (!S.project) { app.innerHTML = '<div class="panel">Pilih atau buat project dulu di Dashboard.</div>'; return; }
  app.innerHTML = `
  <div class="editor">
    <div class="panel" id="leftCol"></div>
    <div class="stage panel">
      <canvas id="cv" width="540" height="960"></canvas>
      <div class="controls">
        <button id="pp">▶</button>
        <input type="range" id="scrub" min="0" max="1000" value="0">
        <span id="tlabel" class="tiny muted" style="width:92px;text-align:right">0.0s</span>
      </div>
      <div class="row tiny"><label style="margin:0"><input type="checkbox" id="loopScene" style="width:auto"> loop scene terpilih</label>
        <span class="muted" id="perf"></span><button class="small" id="expProj">Export project.json</button></div>
      <div class="layers" id="layerToggles"></div>
    </div>
    <div class="panel" id="rightCol"></div>
  </div>
  <div class="timeline" id="timeline"></div>`;
  const cv = $('#cv');
  S.player = new MHAPlayer(cv, { onTime: onPlayerTime });
  S.player.setProject(S.project);
  $('#pp').onclick = () => { S.player.toggle(); $('#pp').textContent = S.player.playing ? '❚❚' : '▶'; };
  $('#scrub').oninput = (e) => { S.player.seek((e.target.value / 1000) * S.player.total()); };
  $('#expProj').onclick = () => download('project.json', S.project);
  $('#loopScene').onchange = (e) => { setLoopRange(e.target.checked); };
  $('#layerToggles').innerHTML = ROLES.map((r) => `<label><input type="checkbox" data-role="${r}" checked>${r}</label>`).join('');
  $$('#layerToggles input').forEach((i) => (i.onchange = () => {
    S.player.hiddenRoles = $$('#layerToggles input').filter((x) => !x.checked).map((x) => x.dataset.role); S.player.draw();
  }));
  renderLeft(); renderRight(); renderTimeline();
}

function setLoopRange(on) {
  const sc = S.project.scenes[S.sceneIdx];
  S.player.range = on && sc ? [sc.start_time, sc.end_time] : null;
  if (on && sc) S.player.seek(sc.start_time);
}

function onPlayerTime(T, fp) {
  const tot = S.player.total() || 1;
  const sc = $('#scrub'); if (sc && document.activeElement !== sc) sc.value = Math.round((T / tot) * 1000);
  const tl = $('#tlabel'); if (tl) tl.textContent = fmt(T) + ' / ' + fmt(tot);
  const ph = $('#playhead'); if (ph) ph.style.left = (T / tot) * 100 + '%';
  const pf = $('#perf'); if (pf) pf.textContent = 'scene ' + ((fp.scene_index || 0) + 1) + ' · ' + (S.player.drawMs || 0).toFixed(0) + ' ms/frame';
  if (S.player.playing && fp.scene_index !== undefined && fp.scene_index !== S.sceneIdx && !S.player.range) {
    S.sceneIdx = fp.scene_index; highlightScene();
  }
}

function highlightScene() {
  $$('.scene-list .item').forEach((el, i) => el.classList.toggle('sel', i === S.sceneIdx));
  $$('.clip').forEach((el, i) => el.classList.toggle('sel', i === S.sceneIdx));
}

function selectScene(i, seek) {
  i = Math.max(0, Math.min(i, S.project.scenes.length - 1));
  S.sceneIdx = i; highlightScene(); renderRight();
  const sc = S.project.scenes[i];
  if (seek !== false && sc && S.player) { S.player.seek(sc.start_time + 0.01); if ($('#loopScene') && $('#loopScene').checked) setLoopRange(true); }
}

const BEATS = ['hook', 'context', 'escalation', 'evidence', 'contradiction', 'myth', 'theory', 'climax', 'open_ending'];
const EVID = ['documented', 'reported', 'disputed', 'fictional', 'speculative', 'unknown'];
const EASE = ['easeInOutSine', 'easeInOutCubic', 'easeOutQuint', 'easeOutCubic', 'easeInCubic', 'easeInOutQuad', 'gentleSpring', 'smoothDamped', 'linear'];
const BLENDS = ['normal', 'screen', 'multiply'];
const VISIB = ['clear', 'partial', 'silhouette', 'hidden'];
const FALLBACK_TRANSITIONS = ['cut', 'match_cut', 'sound_bridge', 'pull_out', 'dissolve', 'dip', 'light_fade', 'fog_wipe', 'fog_reveal', 'page_turn', 'paper_texture', 'ink', 'radio_interference', 'shadow', 'water_ripple', 'light_wipe'];
const KF_PROPS = { position: 2, offset: 2, scale: 1, rotation: 1, opacity: 1, blur: 1, reveal: 1 };
const CAM_PROPS = { center: 2, zoom: 1, rotation: 1, focus_depth: 1, dof: 1 };
S.tab = 'narasi'; S.layerSel = null;

const opt = (list, cur, labels) => list.map((v) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(labels ? labels[v] || v : v)}</option>`).join('');
const optObj = (obj, cur, labelKey) => Object.entries(obj || {}).map(([k, v]) => `<option value="${esc(k)}" ${k === cur ? 'selected' : ''}>${esc((v && v[labelKey || 'label']) || k)}</option>`).join('');
const curScene = () => S.project && S.project.scenes[S.sceneIdx];

async function op(name, extra) {
  clearTimeout(saveTimer);
  const p = await api('POST', '/api/ops/' + name, Object.assign({ project: S.project }, extra || {}));
  const keep = S.player ? S.player.T : 0;
  setProject(p); if (S.player) { await S.player.setProject(p); S.player.seek(keep); }
  renderLeft(); renderRight(); renderTimeline();
  $('#saveState').textContent = 'tersimpan ' + new Date().toLocaleTimeString();
  return p;
}

// edit helpers: bind inputs with data-k="path.to.field" to object
function getPath(o, path) { return path.split('.').reduce((a, k) => (a == null ? a : a[k]), o); }
function setPath(o, path, v) { const ks = path.split('.'); const last = ks.pop(); const t = ks.reduce((a, k) => (a[k] = a[k] || {}), o); t[last] = v; }
function bindInputs(root, target, onChange) {
  $$('[data-k]', root).forEach((el) => {
    const ev = el.tagName === 'SELECT' || el.type === 'checkbox' ? 'change' : 'input';
    el.addEventListener(ev, () => {
      let v = el.type === 'checkbox' ? el.checked : el.value;
      if (el.dataset.num !== undefined) { v = parseFloat(v); if (isNaN(v)) return; }
      if (el.dataset.json !== undefined) { try { v = JSON.parse(v); } catch (e) { el.style.borderColor = 'var(--err)'; return; } el.style.borderColor = ''; }
      if (el.dataset.nullable !== undefined && v === '') v = null;
      setPath(target, el.dataset.k, v);
      onChange(el.dataset.k, v, el);
    });
  });
}

function sceneIssues(id) {
  return ((S.lastReport && S.lastReport.issues) || []).filter((x) => x.scene_id === id && x.severity !== 'info').slice(0, 3);
}
async function refreshReport() {
  if (!S.project || !S.project.scenes.length) return;
  try { S.lastReport = await api('POST', '/api/validate', { project: S.project }); if (S.view === 'editor' && $('#leftCol')) renderLeft(); } catch (e) { /* ignore */ }
}

function renderLeft() {
  const p = S.project;
  $('#leftCol').innerHTML = `<div class="row" style="justify-content:space-between"><h2 style="margin:0">Scene</h2>
      <div class="row"><button class="small" id="addSc">+ Scene</button><button class="small" id="dupSc">Duplikat</button><button class="small danger" id="delSc">Hapus</button></div></div>
    <div class="tiny muted" style="margin:6px 0">Seret untuk mengubah urutan.</div>
    <div class="scene-list">${p.scenes.map((sc, i) => `
    <div class="item ${i === S.sceneIdx ? 'sel' : ''}" data-i="${i}" draggable="true">
      <div class="row"><b>${i + 1}. ${esc(sc.beat || '')}</b><span class="pill v-${sc.validity}">${VLABEL[sc.validity] || sc.validity}</span><span class="tiny muted">int ${sc.intensity}</span></div>
      <div class="t">${fmt(sc.start_time)}–${fmt(sc.end_time)} · ${esc((sc.narration || '(narasi kosong)').slice(0, 80))}</div>
      <div class="t">${esc((sc.background || {}).kit || '-')} · ${esc((sc.camera || {}).preset || '-')} · ${esc((sc.transition_in || {}).type || 'cut')}</div>
      ${sceneIssues(sc.id).map((x) => `<div class="tiny" style="color:var(${x.severity === 'error' ? '--err' : '--warn'})">${esc(x.code)} ${esc(x.message)}</div>`).join('')}
    </div>`).join('')}</div>`;
  $$('.scene-list .item').forEach((el) => {
    el.onclick = () => selectScene(+el.dataset.i);
    el.ondragstart = (e) => { e.dataTransfer.setData('text/plain', el.dataset.i); };
    el.ondragover = (e) => { e.preventDefault(); el.classList.add('dragover'); };
    el.ondragleave = () => el.classList.remove('dragover');
    el.ondrop = (e) => { e.preventDefault(); reorder(+e.dataTransfer.getData('text/plain'), +el.dataset.i); };
  });
  $('#addSc').onclick = () => op('add_scene', { after_index: S.sceneIdx, kit_id: (curScene() && curScene().background.kit) || 'open_sea_empty' }).then(() => selectScene(S.sceneIdx + 1));
  $('#dupSc').onclick = () => curScene() && op('duplicate_scene', { scene_id: curScene().id }).then(() => selectScene(S.sceneIdx + 1));
  $('#delSc').onclick = () => {
    const sc = curScene(); if (!sc) return;
    const btn = $('#delSc');
    if (btn.dataset.confirm !== '1') { btn.dataset.confirm = '1'; btn.textContent = 'Yakin hapus?'; setTimeout(() => { btn.dataset.confirm = ''; btn.textContent = 'Hapus'; }, 2500); return; }
    op('delete_scene', { scene_id: sc.id }).then(() => selectScene(Math.max(0, S.sceneIdx - 1)));
  };
}

function reorder(from, to) {
  if (from === to || isNaN(from)) return;
  const sc = S.project.scenes[from];
  op('move_scene', { scene_id: sc.id, index: to }).then(() => selectScene(to));
}

function sceneChanged(redrawOnly) {
  // local retime so preview + timeline update instantly; server recompiles on save
  let t = 0; for (const sc of S.project.scenes) { sc.start_time = t; sc.end_time = t + sc.duration; t += sc.duration; }
  if (S.player) S.player.draw();
  renderTimeline(); if (!redrawOnly) renderLeft();
  markDirty();
}

function renderRight() {
  const el = $('#rightCol'); if (!el) return;
  const sc = curScene();
  if (!sc) { el.innerHTML = '<div class="muted">Belum ada scene. Klik + Scene.</div>'; return; }
  const tabs = { narasi: 'Narasi', visual: 'Visual & layer', kamera: 'Kamera', transisi: 'Transisi', audio: 'Audio', prompt: 'Prompt', staging: 'Staging' };
  el.innerHTML = `<h2>Scene ${S.sceneIdx + 1} <span class="pill v-${sc.validity}">${VLABEL[sc.validity]}</span></h2>
    <div class="tabs">${Object.entries(tabs).map(([k, v]) => `<button class="small ${S.tab === k ? 'active' : ''}" data-tab="${k}">${v}</button>`).join('')}</div>
    <div id="tabBody"></div>`;
  $$('[data-tab]', el).forEach((b) => (b.onclick = () => { S.tab = b.dataset.tab; renderRight(); }));
  ({ narasi: tabNarasi, visual: tabVisual, kamera: tabKamera, transisi: tabTransisi, audio: tabAudio, prompt: tabPrompt, staging: tabStaging }[S.tab] || tabNarasi)(sc, $('#tabBody'));
}

function tabNarasi(sc, el) {
  const wc = (sc.narration.match(/[\wÀ-ÿ'’-]+/g) || []).length;
  el.innerHTML = `
    <label>Narasi (${wc} kata · ${(wc / Math.max(0.1, sc.duration)).toFixed(1)} kata/dtk)</label><textarea data-k="narration" rows="4">${esc(sc.narration)}</textarea>
    <div class="kv"><div><label>Validitas</label><select data-k="validity">${opt(Object.keys(VLABEL), sc.validity, VLABEL)}</select></div>
      <div><label>Tingkat bukti</label><select data-k="evidence_level">${opt(EVID, sc.evidence_level)}</select></div>
      <div><label>Beat</label><select data-k="beat">${opt(BEATS, sc.beat)}</select></div>
      <div><label>Durasi (detik)</label><input type="number" step="0.1" min="0.5" data-k="duration" data-num value="${sc.duration}"></div></div>
    <label>Intensitas emosi: <b id="intv">${sc.intensity}</b></label><input type="range" min="1" max="10" data-k="intensity" data-num value="${sc.intensity}">
    <label>Sumber (id, pisahkan koma)</label><input data-k="_src" value="${esc((sc.source_ids || []).join(', '))}">
    <label class="row"><input type="checkbox" data-k="subtitles.auto" ${sc.subtitles.auto !== false ? 'checked' : ''} style="width:auto"> subtitle otomatis dari narasi</label>
    <div class="tiny muted">${(sc.subtitles.chunks || []).map((c) => `${c.start.toFixed(1)}–${c.end.toFixed(1)}s: ${esc(c.text)}`).join('<br>')}</div>`;
  bindInputs(el, sc, (k, v) => {
    if (k === '_src') { sc.source_ids = String(v).split(',').map((x) => x.trim()).filter(Boolean); delete sc._src; }
    if (k === 'intensity') $('#intv').textContent = v;
    sceneChanged(k === 'narration');
  });
}

function layerRow(l, i) {
  return `<div class="item ${S.layerSel === l.id ? 'sel' : ''}" data-l="${esc(l.id)}" style="padding:4px 6px">
    <div class="row" style="justify-content:space-between"><span><b>${esc(l.name || l.id)}</b> <span class="tiny muted">${l.role} · d${l.depth}</span></span>
    <span class="row"><button class="small" data-up="${i}">↑</button><button class="small" data-dn="${i}">↓</button>
    <input type="checkbox" data-vis="${i}" ${l.visible === false ? '' : 'checked'} style="width:auto" title="tampil"></span></div>
    <div class="tiny muted">${l.type === 'rig' ? esc('karakter · ' + (l.actions || []).map((a) => a.action).join(' → ')) : esc((l.presets || []).map((p) => p.name).join(', ') || 'tanpa motion')}${l.from_kit ? ' · kit' : ''}</div></div>`;
}

function tabVisual(sc, el) {
  const kits = S.lib.scene_kits || {}, objs = S.lib.object_library || {};
  el.innerHTML = `
    <div class="kv"><div><label>Background (kit berlapis)</label><select id="kitSel">${optObj(kits, sc.background.kit)}</select></div>
    <div><label>&nbsp;</label><button id="kitApply">Terapkan kit</button></div></div>
    <div class="kv"><div><label>Tambah objek / karakter</label><select id="objSel">${optObj(objs, null)}</select></div>
    <div><label>&nbsp;</label><button id="objAdd">Tambah</button></div></div>
    <div class="kv"><div><label>Tambah karakter (rig)</label><select id="charSel">${Object.entries(S.lib.rigs || {}).map(([rid, r]) => Object.entries(r.skins || {}).map(([sk, d]) => `<option value="${esc(rid + '|' + sk)}">${esc(d.split(':')[0])}</option>`).join('')).join('')}</select></div>
    <div><label>&nbsp;</label><button id="charAdd">Tambah</button></div></div>
    <div class="kv"><div><label>Tambah atmosfer</label><select id="atmSel">${optObj(S.lib.atmosphere_presets || {}, null)}</select></div>
    <div><label>&nbsp;</label><button id="atmAdd">Tambah</button></div></div>
    <label>Focal point</label><select data-k="staging.focal_point"><option value="">(tengah)</option>${sc.layers.map((l) => `<option value="${esc(l.id)}" ${sc.staging.focal_point === l.id ? 'selected' : ''}>${esc(l.name || l.id)}</option>`).join('')}</select>
    <div class="kv3"><div><label>Saturasi</label><input type="number" step="0.05" data-k="grade.saturation" data-num value="${sc.grade.saturation}"></div>
      <div><label>Tint</label><input type="color" data-k="grade.tint" value="${sc.grade.tint || '#ffffff'}"></div>
      <div><label>Tint opacity</label><input type="number" step="0.02" data-k="grade.tint_opacity" data-num value="${sc.grade.tint_opacity || 0}"></div></div>
    <h3>Layer (atas = paling belakang)</h3><div class="scene-list" id="layerList">${sc.layers.map(layerRow).join('')}</div>
    <div id="layerEd"></div>`;
  $('#kitApply').onclick = () => op('apply_kit', { scene_id: sc.id, kit_id: $('#kitSel').value });
  $('#objAdd').onclick = () => op('add_object', { scene_id: sc.id, object_id: $('#objSel').value });
  $('#atmAdd').onclick = () => op('apply_atmosphere', { scene_id: sc.id, atmosphere_id: $('#atmSel').value });
  $('#charAdd').onclick = () => { const [rig_id, skin] = $('#charSel').value.split('|'); op('add_character', { scene_id: sc.id, rig_id, skin }); };
  bindInputs(el, sc, () => sceneChanged(true));
  $$('#layerList .item').forEach((it) => (it.onclick = (e) => { if (e.target.tagName === 'BUTTON' || e.target.tagName === 'INPUT') return; S.layerSel = it.dataset.l; tabVisual(sc, el); }));
  $$('[data-up]', el).forEach((b) => (b.onclick = () => moveLayer(sc, +b.dataset.up, -1)));
  $$('[data-dn]', el).forEach((b) => (b.onclick = () => moveLayer(sc, +b.dataset.dn, 1)));
  $$('[data-vis]', el).forEach((c) => (c.onchange = () => { sc.layers[+c.dataset.vis].visible = c.checked; sceneChanged(true); }));
  const layer = sc.layers.find((l) => l.id === S.layerSel);
  if (layer && layer.type === 'rig') characterEditor(sc, layer, $('#layerEd'));
  else if (layer) layerEditor(sc, layer, $('#layerEd'));
}

function moveLayer(sc, i, d) {
  const j = i + d; if (j < 0 || j >= sc.layers.length) return;
  [sc.layers[i], sc.layers[j]] = [sc.layers[j], sc.layers[i]];
  sceneChanged(true); tabVisual(sc, $('#tabBody'));
}

function layerEditor(sc, l, el) {
  const anim = S.lib.animation_presets || {};
  const num = (k, v, step) => `<div><label>${k}</label><input type="number" step="${step || 0.01}" data-k="${k}" data-num value="${v}"></div>`;
  el.innerHTML = `<h3>Layer: ${esc(l.id)}</h3>
    <div class="kv"><div><label>Nama</label><input data-k="name" value="${esc(l.name || '')}"></div>
      <div><label>Role</label><select data-k="role">${opt(ROLES.filter((r) => r !== 'subtitle'), l.role)}</select></div>
      <div><label>Asset</label><input data-k="asset" value="${esc(l.asset || '')}"></div>
      <div><label>Visibilitas</label><select data-k="visibility">${opt(VISIB, l.visibility)}</select></div></div>
    <div class="kv3">
      <div><label>x</label><input type="number" step="0.005" data-k="position.0" data-num value="${l.position[0]}"></div>
      <div><label>y</label><input type="number" step="0.005" data-k="position.1" data-num value="${l.position[1]}"></div>
      ${num('width', l.width)}${num('scale', l.scale)}${num('rotation', l.rotation, 0.5)}${num('opacity', l.opacity)}
      ${num('blur', l.blur, 0.5)}${num('depth', l.depth)}
      <div><label>blend</label><select data-k="blend">${opt(BLENDS, l.blend)}</select></div></div>
    <label class="row"><input type="checkbox" data-k="tile" ${l.tile ? 'checked' : ''} style="width:auto"> tile horizontal (kabut, ombak, partikel)</label>
    <h3>Motion preset (secondary / loop)</h3>
    ${(l.presets || []).map((p, i) => `<div class="row tiny"><b>${esc(p.name)}</b> intensitas <input style="width:60px" type="number" step="0.1" data-pi="${i}" data-f="intensity" value="${p.intensity === undefined || p.intensity === null ? '' : p.intensity}">
       delay <input style="width:60px" type="number" step="0.05" data-pi="${i}" data-f="delay" value="${p.delay === undefined || p.delay === null ? '' : p.delay}"><button class="small" data-prm="${i}">×</button></div>`).join('') || '<div class="tiny muted">belum ada</div>'}
    <div class="kv"><select id="presetSel">${optObj(anim, null)}</select><button id="presetAdd">Tambah preset</button></div>
    <div class="kv"><div><label>Enter</label><select id="enterSel"><option value="">-</option>${optObj(anim, l.enter && l.enter.preset)}</select></div>
      <div><label>Exit</label><select id="exitSel"><option value="">-</option>${optObj(anim, l.exit && l.exit.preset)}</select></div></div>
    <h3>Keyframe</h3>${kfTable(l.keyframes || [], KF_PROPS, 'lkf')}
    <div class="row" style="margin-top:10px"><button class="small danger" id="delLayer">Hapus layer</button></div>`;
  bindInputs(el, l, () => { sceneChanged(true); });
  $$('[data-pi]', el).forEach((inp) => (inp.oninput = () => { const v = inp.value === '' ? null : parseFloat(inp.value); l.presets[+inp.dataset.pi][inp.dataset.f] = v; markDirty(); }));
  $$('[data-prm]', el).forEach((b) => (b.onclick = () => { l.presets.splice(+b.dataset.prm, 1); markDirty(); layerEditor(sc, l, el); }));
  $('#presetAdd').onclick = () => { (l.presets = l.presets || []).push({ name: $('#presetSel').value }); markDirty(); layerEditor(sc, l, el); };
  $('#enterSel').onchange = (e) => { l.enter = e.target.value ? { preset: e.target.value } : null; markDirty(); };
  $('#exitSel').onchange = (e) => { l.exit = e.target.value ? { preset: e.target.value } : null; markDirty(); };
  $('#delLayer').onclick = () => { sc.layers = sc.layers.filter((x) => x !== l); S.layerSel = null; sceneChanged(true); tabVisual(sc, $('#tabBody')); };
  wireKf(el, l, 'lkf', KF_PROPS, () => layerEditor(sc, l, el));
}

// ------------------------------------------------------------------ character (rig) editor
// Actions, timing, footfalls and gaze targets are plain scene JSON: edit here, the server
// recompiles on save (mha/rig_actions.py) and the preview plays the compiled keys.
function characterEditor(sc, l, el) {
  const acts = S.lib.character_actions || {};
  const rig = l.rig || {};
  const rep = l.action_report || {};
  const feet = (l.start_pose && l.start_pose.feet) || {};
  const pend = () => { S.dirty = true; $('#saveState').textContent = 'aksi belum diterapkan'; };
  const row = (a, i) => `<div class="item" style="padding:6px">
      <div class="kv3"><div><label>#${i + 1} aksi</label><select data-ai="${i}" data-f="action">${optObj(acts, a.action)}</select></div>
        <div><label>mulai (dtk)</label><input type="number" step="0.05" data-ai="${i}" data-f="start" value="${a.start}"></div>
        <div><label>selesai (dtk)</label><input type="number" step="0.05" data-ai="${i}" data-f="end" value="${a.end}"></div></div>
      <div class="tiny muted">${esc(a.dict_id || '')} · ${esc(Object.entries((acts[a.action] || {}).param_help || {}).map(([k, v]) => k + ': ' + v).join(' · '))}</div>
      <label>params (JSON: jalur, titik pijak, target pandang)</label>
      <textarea rows="3" data-ai="${i}" data-f="params" data-json>${esc(JSON.stringify(a.params || {}))}</textarea>
      <div class="row"><button class="small" data-aup="${i}">↑</button><button class="small" data-adn="${i}">↓</button><button class="small danger" data-adel="${i}">Hapus aksi</button></div></div>`;
  el.innerHTML = `<h3>Karakter: ${esc(l.name || l.id)}</h3>
    <div class="tiny muted">rig ${esc(rig.id || '')} · ${(rig.bones || []).length} tulang · ${(rig.parts || []).length} bagian</div>
    <div class="kv3"><div><label>Skin</label><select data-k="skin">${opt(Object.keys(rig.skins || {}), l.skin)}</select></div>
      <div><label>Arah hadap</label><select data-k="facing" data-num>${opt(['1', '-1'], String(l.facing || 1), { '1': 'kanan', '-1': 'kiri' })}</select></div>
      <div><label>depth</label><input type="number" step="0.01" data-k="depth" data-num value="${l.depth}"></div></div>
    <label>Titik pijak awal kaki kiri / kanan [x, y]</label>
    <div class="kv"><input data-k="start_pose.feet.L" data-json value='${esc(JSON.stringify(feet.L || [0.45, 0.7]))}'>
      <input data-k="start_pose.feet.R" data-json value='${esc(JSON.stringify(feet.R || [0.49, 0.7]))}'></div>
    <h3>Urutan aksi</h3>
    <div class="scene-list">${(l.actions || []).map(row).join('') || '<div class="tiny muted">belum ada aksi</div>'}</div>
    <div class="kv"><select id="actSel">${optObj(acts, 'walk_steps')}</select><button id="actAdd">+ Aksi</button></div>
    <div class="row" style="margin-top:8px"><button class="primary" id="actApply">Terapkan & compile</button></div>
    <h3>Hasil compile</h3>
    <div class="tiny">${(rep.footfalls || []).map((f) => `kaki ${f.foot} menapak ${f.t.toFixed(2)} dtk di [${f.pos.map((v) => v.toFixed(3)).join(', ')}]`).join('<br>') || '<span class="muted">-</span>'}</div>
    <div class="tiny" style="color:var(--err)">${(rep.warnings || []).map(esc).join('<br>')}</div>
    <div class="row" style="margin-top:10px"><button class="small danger" id="delLayer">Hapus karakter</button></div>`;
  bindInputs(el, l, () => pend());
  $$('[data-ai]', el).forEach((inp) => {
    const ev = inp.tagName === 'SELECT' ? 'change' : 'input';
    inp.addEventListener(ev, () => {
      const a = l.actions[+inp.dataset.ai], f = inp.dataset.f;
      if (f === 'params') {
        try { a.params = JSON.parse(inp.value); inp.style.borderColor = ''; } catch (e) { inp.style.borderColor = 'var(--err)'; return; }
      } else if (f === 'action') { a.action = inp.value; a.dict_id = (acts[inp.value] || {}).dict_id || a.dict_id; a.params = JSON.parse(JSON.stringify((acts[inp.value] || {}).params || {})); }
      else { const v = parseFloat(inp.value); if (isNaN(v)) return; a[f] = v; }
      pend();
    });
  });
  const re = () => characterEditor(sc, l, el);
  $$('[data-adel]', el).forEach((b) => (b.onclick = () => { l.actions.splice(+b.dataset.adel, 1); pend(); re(); }));
  $$('[data-aup]', el).forEach((b) => (b.onclick = () => { const i = +b.dataset.aup; if (i > 0) [l.actions[i - 1], l.actions[i]] = [l.actions[i], l.actions[i - 1]]; pend(); re(); }));
  $$('[data-adn]', el).forEach((b) => (b.onclick = () => { const i = +b.dataset.adn; if (i < l.actions.length - 1) [l.actions[i + 1], l.actions[i]] = [l.actions[i], l.actions[i + 1]]; pend(); re(); }));
  $('#actAdd').onclick = () => op('add_action', { scene_id: sc.id, layer_id: l.id, action: $('#actSel').value });
  $('#actApply').onclick = async () => { await saveProject(); renderRight(); };
  $('#delLayer').onclick = () => { sc.layers = sc.layers.filter((x) => x !== l); S.layerSel = null; sceneChanged(true); tabVisual(sc, $('#tabBody')); };
}

function kfTable(kfs, props, key) {
  const own = kfs.map((k, i) => [k, i]).filter(([k]) => !k.auto);
  const auto = kfs.filter((k) => k.auto);
  return `<div class="tiny muted">${auto.length ? 'Dari preset (otomatis): ' + auto.map((k) => `${k.property} ${k.start}–${k.end}s ${k.easing}`).join('; ') : ''}</div>
    ${own.map(([k, i]) => `<div class="kv3" style="margin-top:4px">
      <select data-${key}="${i}" data-f="property">${opt(Object.keys(props), k.property)}</select>
      <input data-${key}="${i}" data-f="from" data-json value='${esc(JSON.stringify(k.from))}' title="from">
      <input data-${key}="${i}" data-f="to" data-json value='${esc(JSON.stringify(k.to))}' title="to">
      <input type="number" step="0.1" data-${key}="${i}" data-f="start" value="${k.start}" title="start">
      <input type="number" step="0.1" data-${key}="${i}" data-f="end" value="${k.end}" title="end">
      <span class="row"><select data-${key}="${i}" data-f="easing">${opt(EASE, k.easing)}</select><button class="small" data-${key}del="${i}">×</button></span></div>`).join('')}
    <button class="small" id="${key}Add" style="margin-top:6px">+ Keyframe</button>`;
}

function wireKf(el, target, key, props, rerender) {
  const kfs = (target.keyframes = target.keyframes || []);
  $$(`[data-${key}]`, el).forEach((inp) => {
    inp.addEventListener(inp.tagName === 'SELECT' ? 'change' : 'input', () => {
      const k = kfs[+inp.dataset[key]]; const f = inp.dataset.f;
      if (f === 'from' || f === 'to') { try { k[f] = JSON.parse(inp.value); inp.style.borderColor = ''; } catch (e) { inp.style.borderColor = 'var(--err)'; return; } }
      else if (f === 'start' || f === 'end') { const v = parseFloat(inp.value); if (isNaN(v)) return; k[f] = v; }
      else k[f] = inp.value;
      if (f === 'property') { const n = props[k.property]; k.from = n === 2 ? [0.5, 0.5] : 1; k.to = n === 2 ? [0.5, 0.5] : 1; rerender(); }
      sceneChanged(true);
    });
  });
  $$(`[data-${key}del]`, el).forEach((b) => (b.onclick = () => { kfs.splice(+b.dataset[key + 'del'], 1); sceneChanged(true); rerender(); }));
  const add = $('#' + key + 'Add', el);
  if (add) add.onclick = () => {
    const isCam = props === CAM_PROPS;
    const cur = isCam ? (target.center || [0.5, 0.5]) : (target.position || [0.5, 0.5]);
    kfs.push({ property: isCam ? 'center' : 'position', from: cur.slice(), to: [cur[0] + 0.02, cur[1] - 0.01], start: 0, end: Math.max(1, (curScene().duration || 5) - 1), easing: 'easeInOutSine' });
    sceneChanged(true); rerender();
  };
}

function tabKamera(sc, el) {
  const cams = S.lib.camera_presets || {}; const c = cams[sc.camera.preset] || {};
  el.innerHTML = `
    <div class="kv"><div><label>Preset kamera</label><select data-k="camera.preset"><option value="">(manual)</option>${optObj(cams, sc.camera.preset)}</select></div>
    <div><label>Intensitas</label><input type="number" step="0.1" min="0" max="2" data-k="camera.intensity" data-num value="${sc.camera.intensity === undefined ? 1 : sc.camera.intensity}"></div></div>
    <div class="tiny" style="margin-top:8px">${c.label ? `<b>${esc(c.label)}</b> · ${esc(c.direction || '')}<br><span class="muted">Alasan:</span> ${esc(c.reason || '')}<br>
      <span class="muted">Emosi:</span> ${esc((c.emotions || []).join(', '))} · <span class="muted">Validitas:</span> ${esc((c.validity || []).join(', '))}<br>
      <span class="muted">Easing:</span> ${esc(c.easing)} · <span class="muted">Durasi ideal:</span> ${esc((c.duration || []).join('–'))}s<br><span class="muted">Contoh:</span> ${esc(c.example || '')}
      ${c.avoid ? `<br><span class="muted">Hindari:</span> ${esc(c.avoid)}` : ''}` : ''}</div>
    <h3>Motion scene</h3>
    <label>Gerakan utama</label><input data-k="staging.primary_motion" value="${esc(sc.staging.primary_motion || '')}">
    <label>Gerakan sekunder (terlambat 100–400 ms)</label><input data-k="staging.secondary_motion" value="${esc(sc.staging.secondary_motion || '')}">
    <h3>Keyframe kamera manual</h3>${kfTable(sc.camera.keyframes || [], CAM_PROPS, 'ckf')}`;
  bindInputs(el, sc, (k) => { if (k === 'camera.preset') { markDirty(); tabKamera(sc, el); } else sceneChanged(true); });
  wireKf(el, sc.camera, 'ckf', CAM_PROPS, () => tabKamera(sc, el));
}

function tabTransisi(sc, el) {
  const lib = S.lib.transitions || {};
  const types = Object.keys(lib).length ? Object.keys(lib) : FALLBACK_TRANSITIONS;
  const desc = (t) => (lib[t] ? `${esc(lib[t].label || t)}: ${esc(lib[t].use_when || lib[t].dramatic_function || '')}` : '');
  el.innerHTML = `
    <h3>Masuk (dari scene sebelumnya)</h3>
    <div class="kv"><select data-k="transition_in.type">${opt(types, sc.transition_in.type)}</select>
    <input type="number" step="0.05" min="0" data-k="transition_in.duration" data-num value="${sc.transition_in.duration || 0}" title="durasi"></div>
    <div class="tiny muted">${desc(sc.transition_in.type)}</div>
    <h3>Keluar</h3>
    <div class="kv"><select data-k="transition_out.type">${opt(types, sc.transition_out.type)}</select>
    <input type="number" step="0.05" min="0" data-k="transition_out.duration" data-num value="${sc.transition_out.duration || 0}"></div>
    <div class="tiny muted" style="margin-top:8px">Transisi masuk scene ini yang dirender. Cut, match cut, sound bridge, dan pull out dirender sebagai potongan langsung (sound bridge mengatur audio).</div>`;
  bindInputs(el, sc, () => { sceneChanged(false); tabTransisi(sc, el); });
}

function tabAudio(sc, el) {
  const snd = S.lib.sound_library || {}, mus = S.lib.music_library || {};
  const sounds = snd.sounds || snd;
  el.innerHTML = `
    <h3>SFX utama (maks 3)</h3>
    ${(sc.sound_effects || []).map((f, i) => `<div class="kv3" style="margin-top:4px"><select data-sfx="${i}" data-f="sound_id">${optObj(sounds, f.sound_id, 'name')}</select>
      <input type="number" step="0.1" data-sfx="${i}" data-f="start" value="${f.start || 0}" title="mulai (detik scene)">
      <span class="row"><input type="number" step="0.05" data-sfx="${i}" data-f="volume" value="${f.volume === undefined ? 0.5 : f.volume}" title="volume"><button class="small" data-sfxdel="${i}">×</button></span></div>`).join('')}
    <button class="small" id="sfxAdd" style="margin-top:6px">+ SFX</button>
    <h3>Ambience</h3>
    ${(sc.ambience || []).map((f, i) => `<div class="kv"><select data-amb="${i}" data-f="sound_id">${optObj(sounds, f.sound_id, 'name')}</select>
      <span class="row"><input type="number" step="0.05" data-amb="${i}" data-f="volume" value="${f.volume === undefined ? 0.2 : f.volume}"><button class="small" data-ambdel="${i}">×</button></span></div>`).join('')}
    <button class="small" id="ambAdd" style="margin-top:6px">+ Ambience</button>
    <h3>Musik</h3>
    <div class="kv"><select data-k="music.track_id" data-nullable><option value="">(lanjut dari scene sebelumnya / tanpa)</option>${optObj(mus.tracks || mus, sc.music.track_id, 'name')}</select>
      <input type="number" step="0.05" data-k="music.volume" data-num value="${sc.music.volume === undefined ? 0.3 : sc.music.volume}"></div>
    <label class="row"><input type="checkbox" data-k="music.silence_drop" ${sc.music.silence_drop ? 'checked' : ''} style="width:auto"> silence drop sebelum scene ini (fakta penting)</label>`;
  bindInputs(el, sc, () => markDirty());
  const wire = (key, arr) => {
    $$(`[data-${key}]`, el).forEach((inp) => (inp.oninput = inp.onchange = () => { const f = inp.dataset.f; arr[+inp.dataset[key]][f] = f === 'sound_id' ? inp.value : parseFloat(inp.value); markDirty(); }));
    $$(`[data-${key}del]`, el).forEach((b) => (b.onclick = () => { arr.splice(+b.dataset[key + 'del'], 1); markDirty(); tabAudio(sc, el); }));
  };
  sc.sound_effects = sc.sound_effects || []; sc.ambience = sc.ambience || [];
  wire('sfx', sc.sound_effects); wire('amb', sc.ambience);
  const first = Object.keys(sounds)[0] || '';
  $('#sfxAdd').onclick = () => { sc.sound_effects.push({ sound_id: first, start: 0.5, volume: 0.5, role: 'primary' }); markDirty(); tabAudio(sc, el); };
  $('#ambAdd').onclick = () => { sc.ambience.push({ sound_id: first, volume: 0.2 }); markDirty(); tabAudio(sc, el); };
}

function tabPrompt(sc, el) {
  el.innerHTML = `<label>Prompt gambar (image generator)</label><textarea data-k="image_prompt" rows="6">${esc(sc.image_prompt)}</textarea>
    <label>Prompt animasi (video generator)</label><textarea data-k="animation_prompt" rows="5">${esc(sc.animation_prompt)}</textarea>
    <div class="row" style="margin-top:8px"><button class="small" id="autoPrompt">Buat ulang otomatis dari scene</button></div>`;
  bindInputs(el, sc, () => markDirty());
  $('#autoPrompt').onclick = async () => {
    try { const r = await api('POST', '/api/prompt', { project: S.project, scene_id: sc.id }); sc.image_prompt = r.image_prompt; sc.animation_prompt = r.animation_prompt; markDirty(); tabPrompt(sc, el); }
    catch (e) { toast(e.message); }
  };
}

function tabStaging(sc, el) {
  const labels = { focal_point: 'Focal point (id layer)', visual_question: 'Pertanyaan visual', eye_path: 'Jalur mata', foreground_shape: 'Bentuk foreground',
    background_depth: 'Kedalaman background', primary_motion: 'Gerakan utama', secondary_motion: 'Gerakan sekunder', emotional_pause: 'Jeda emosional' };
  el.innerHTML = Object.entries(labels).map(([k, v]) => `<label>${v}</label><input data-k="staging.${k}" value="${esc(sc.staging[k] || '')}">`).join('') +
    `<h3>Atmosfer & cahaya</h3><div class="kv"><div><label>Mood</label><input data-k="atmosphere.mood" value="${esc(sc.atmosphere.mood || '')}"></div>
     <div><label>Cahaya</label><input data-k="lighting.key" value="${esc(sc.lighting.key || '')}"></div></div>
     <label>Palet warna (JSON)</label><input data-k="color_palette" data-json value='${esc(JSON.stringify(sc.color_palette || []))}'>`;
  bindInputs(el, sc, () => markDirty());
}

function renderTimeline() {
  const p = S.project, tot = p.scenes.reduce((a, s) => a + s.duration, 0) || 1;
  const tl = $('#timeline'); if (!tl) return;
  tl.innerHTML = `
    <div class="row" style="justify-content:space-between"><b>Timeline</b><span class="muted tiny">total ${fmt(tot)} · target ${p.settings.target_duration}s · seret clip untuk urutan, tarik tepi kanan untuk durasi</span></div>
    <div class="track" id="track">${p.scenes.map((sc, i) => `
      <div class="clip v-${sc.validity} ${i === S.sceneIdx ? 'sel' : ''}" data-i="${i}" draggable="true" style="width:${(sc.duration / tot) * 100}%">
        ${i + 1}. ${esc(sc.beat)}<br><span class="muted">${fmt(sc.duration)} · ${esc((sc.camera || {}).preset || '')}</span><div class="handle" data-h="${i}"></div></div>`).join('')}
      <div class="playhead" id="playhead"></div></div>
    <div class="subtrack" title="transisi masuk">${p.scenes.map((sc) => `<div style="width:${(sc.duration / tot) * 100}%">${esc((sc.transition_in || {}).type || 'cut')}</div>`).join('')}</div>
    <div class="subtrack" title="subtitle">${p.scenes.map((sc) => `<div style="width:${(sc.duration / tot) * 100}%;position:relative">${(sc.subtitles.chunks || []).map((c) => `<span style="position:absolute;left:${(c.start / sc.duration) * 100}%;width:${((c.end - c.start) / sc.duration) * 100}%;background:#28343a;border-radius:2px;height:12px;top:2px"></span>`).join('')}</div>`).join('')}</div>
    <div class="subtrack" title="SFX">${p.scenes.map((sc) => `<div style="width:${(sc.duration / tot) * 100}%;position:relative">${(sc.sound_effects || []).map((f) => `<span title="${esc(f.sound_id)}" style="position:absolute;left:${(f.start / sc.duration) * 100}%;top:3px;width:6px;height:10px;background:var(--accent2);border-radius:2px"></span>`).join('')}</div>`).join('')}</div>
    <div class="ruler">${Array.from({ length: 7 }, (_, k) => `<span>${fmt((tot * k) / 6)}</span>`).join('')}</div>`;
  const track = $('#track');
  track.onclick = (e) => {
    if (e.target.classList.contains('handle')) return;
    const r = track.getBoundingClientRect(); const T = ((e.clientX - r.left) / r.width) * tot;
    if (S.player) S.player.seek(T);
    const i = p.scenes.findIndex((sc) => sc.start_time <= T && T < sc.end_time);
    if (i >= 0 && i !== S.sceneIdx) { S.sceneIdx = i; highlightScene(); renderRight(); }
  };
  $$('.clip', tl).forEach((c) => {
    c.ondragstart = (e) => { if (S._resizing) { e.preventDefault(); return; } e.dataTransfer.setData('text/plain', c.dataset.i); };
    c.ondragover = (e) => { e.preventDefault(); c.classList.add('dragover'); };
    c.ondragleave = () => c.classList.remove('dragover');
    c.ondrop = (e) => { e.preventDefault(); reorder(+e.dataTransfer.getData('text/plain'), +c.dataset.i); };
  });
  $$('.handle', tl).forEach((h) => {
    h.onmousedown = (e) => {
      e.preventDefault(); e.stopPropagation(); S._resizing = true;
      const sc = p.scenes[+h.dataset.h]; const x0 = e.clientX, d0 = sc.duration; const pxPerSec = track.getBoundingClientRect().width / tot;
      const move = (ev) => { sc.duration = Math.max(0.5, Math.round((d0 + (ev.clientX - x0) / pxPerSec) * 10) / 10); h.parentElement.querySelector('.muted').textContent = fmt(sc.duration); };
      const up = () => { document.removeEventListener('mousemove', move); document.removeEventListener('mouseup', up); S._resizing = false; sceneChanged(false); renderRight(); };
      document.addEventListener('mousemove', move); document.addEventListener('mouseup', up);
    };
  });
}

// placeholders for later phases
async function renderDictionary() {
  const app = $('#app');
  S.dict = S.dict || { category: '', q: '', validity: '', sel: null };
  const D = S.dict;
  const qs = new URLSearchParams({ category: D.category, q: D.q, validity: D.validity, limit: 400 });
  const r = await api('GET', '/api/dictionary?' + qs);
  const sel = r.entries.find((e) => e.id === D.sel) || r.entries[0];
  const FIELDS = ['dramatic_function', 'suitable_for', 'evidence_compatibility', 'visual_description', 'object_behavior', 'camera_behavior', 'motion_behavior',
    'transition_in', 'transition_out', 'lighting', 'color_palette', 'atmosphere', 'sound_design', 'music_design', 'recommended_duration', 'intensity',
    'image_prompt', 'animation_prompt', 'avoid_when', 'example_scene_usage', 'keywords', 'engine_ref'];
  const show = (v) => (Array.isArray(v) ? v.join(', ') : typeof v === 'object' && v ? JSON.stringify(v) : v);
  const useBtn = S.project && curScene()
    ? `<div class="row" style="margin:8px 0"><button class="primary" id="useEntry">Pakai di scene ${S.sceneIdx + 1} (${esc(S.project.title)})</button></div>`
    : '<div class="tiny muted">Buka project untuk memakai entri.</div>';
  const detail = sel ? `<h2>${esc(sel.name)}</h2><div class="tiny muted">${esc(sel.id)} · ${esc(sel.category)}</div>${useBtn}` +
    FIELDS.map((f) => `<div class="tiny" style="margin-top:5px"><span class="muted">${f}:</span> ${esc(show(sel[f]))}</div>`).join('') : '';
  const cats = r.categories.map((c) => `<div data-c="${esc(c.category)}" class="${D.category === c.category ? 'sel' : ''}"><span>${esc(c.category)}</span><span>${c.count}</span></div>`).join('');
  const rows = r.entries.map((e) => `<tr data-id="${esc(e.id)}" style="cursor:pointer;${sel && e.id === sel.id ? 'background:var(--panel2)' : ''}"><td class="tiny">${esc(e.id)}</td><td>${esc(e.name)}</td><td class="tiny muted">${esc(e.dramatic_function)}</td></tr>`).join('');
  app.innerHTML = `<div class="dict-layout">
    <div class="panel"><h2>Kamus visual</h2><div class="muted tiny">${r.total} entri</div>
      <div class="catlist"><div data-c="" class="${D.category ? '' : 'sel'}"><span>Semua</span><span>${r.total}</span></div>${cats}</div></div>
    <div class="grid" style="grid-template-columns: minmax(0,1fr) 420px">
      <div class="panel"><div class="row"><input id="dq" placeholder="cari nama / id / visual" value="${esc(D.q)}" style="flex:1">
        <select id="dv" style="width:170px"><option value="">semua validitas</option>${opt(Object.keys(VLABEL), D.validity, VLABEL)}</select></div>
        <div class="tiny muted" style="margin:6px 0">${r.matched} cocok</div>
        <div style="max-height:72vh;overflow:auto"><table class="dict"><tr><th>ID</th><th>Nama</th><th>Fungsi dramatis</th></tr>${rows}</table></div></div>
      <div class="panel">${detail}</div>
    </div></div>`;
  $$('.catlist div', app).forEach((d) => (d.onclick = () => { D.category = d.dataset.c; D.sel = null; renderDictionary(); }));
  $$('tr[data-id]', app).forEach((tr) => (tr.onclick = () => { D.sel = tr.dataset.id; renderDictionary(); }));
  let h;
  $('#dq').oninput = (e) => { clearTimeout(h); h = setTimeout(() => { D.q = e.target.value; renderDictionary().then(() => { const i = $('#dq'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }); }, 250); };
  $('#dv').onchange = (e) => { D.validity = e.target.value; renderDictionary(); };
  if ($('#useEntry')) $('#useEntry').onclick = async () => {
    try {
      const p = await api('POST', '/api/ops/apply_entry', { project: S.project, scene_id: curScene().id, entry_id: sel.id, layer_id: S.layerSel });
      setProject(p); toast(sel.id + ' dipakai di scene ' + (S.sceneIdx + 1));
    } catch (e) { toast(e.message); }
  };
}


// ------------------------------------------------------------------ boot
document.addEventListener('DOMContentLoaded', async () => {
  $$('#nav button').forEach((b) => (b.onclick = () => setView(b.dataset.view)));
  document.addEventListener('keydown', (e) => {
    if (e.code === 'Space' && S.view === 'editor' && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
      e.preventDefault(); $('#pp') && $('#pp').click();
    }
  });
  try { await Promise.all([document.fonts.load('600 20px Montserrat'), document.fonts.load('800 20px Montserrat')]); } catch (e) { /* fallback fonts */ }
  await loadLib();
  const q = new URLSearchParams(location.search);
  if (q.get('project')) await openProject(q.get('project'));
  else {
    // ingat project terakhir supaya muat ulang halaman tidak menghilangkan project aktif
    let last = null; try { last = localStorage.getItem('mha_last_project'); } catch (e) { /* ignore */ }
    if (last) { try { setProject(await api('GET', '/api/projects/' + last)); } catch (e) { /* project sudah tidak ada */ } }
    setView('dashboard');
  }
  if (q.get('play') && S.player) { S.player.play(); }
});
