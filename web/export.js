/* Mystery History Animator - Validasi & Export view (phase 5). */
'use strict';
const SEV = { error: 'Error', warning: 'Peringatan', info: 'Info' };

async function renderExport() {
  const app = $('#app');
  const p = S.project;
  if (!p) { app.innerHTML = '<div class="panel">Pilih atau buat project dulu di Dashboard.</div>'; return; }
  app.innerHTML = '<div class="panel">Memvalidasi…</div>';
  if (S.dirty) await saveProject();
  let rep;
  try { rep = await api('POST', '/api/validate', { project: S.project }); }
  catch (e) { app.innerHTML = `<div class="panel">Validasi gagal: ${esc(e.message)}</div>`; return; }
  S.lastReport = rep;
  const sm = rep.summary;
  const scIdx = (id) => S.project.scenes.findIndex((s) => s.id === id);
  const issues = rep.issues.map((i, k) => `<div class="w ${i.severity}" data-k="${k}" style="cursor:${i.scene_id ? 'pointer' : 'default'}">
      <b>${esc(i.code)}</b> · ${esc(SEV[i.severity])}${i.scene_id ? ' · scene ' + (scIdx(i.scene_id) + 1) : ''} — ${esc(i.message)}
      ${i.hint ? `<div class="tiny muted">${esc(i.hint)}</div>` : ''}</div>`).join('') || '<div class="muted">Tidak ada masalah.</div>';
  const check = rep.checklist.map((c) => `<div class="tiny" style="margin:2px 0"><span style="color:var(${c.pass ? '--ok' : '--warn'})">${c.pass ? '✓' : '✗'}</span> <b>${esc(c.id)}</b> ${esc(c.text)}</div>`).join('');
  app.innerHTML = `
  <div class="grid" style="grid-template-columns: minmax(0,1fr) 420px">
    <div class="panel">
      <h2>Validasi</h2>
      <div class="row">
        <span class="pill" style="color:var(${sm.ok ? '--ok' : '--err'})">${sm.ok ? 'Siap render' : 'Perlu diperbaiki'}</span>
        <span class="pill">${sm.scenes} scene</span><span class="pill">${sm.duration.toFixed(1)} dtk</span><span class="pill">${sm.word_count} kata</span>
        <span class="pill" style="color:var(--err)">${sm.errors} error</span><span class="pill" style="color:var(--warn)">${sm.warnings} peringatan</span><span class="pill">${sm.info} info</span>
        <button class="small" id="revalidate">Validasi ulang</button>
      </div>
      <div class="warnings" id="issues" style="margin-top:10px">${issues}</div>
    </div>
    <div>
      <div class="panel">
        <h2>Export</h2>
        <div class="tiny muted">9 file JSON dari satu scene JSON: project, script, storyboard, assets, visual_dictionary, audio_plan, timeline, validation_report, render_config.</div>
        <div class="row" style="margin-top:8px"><button class="primary" id="doExport">Export semua</button></div>
        <div id="exportOut" class="tiny" style="margin-top:8px"></div>
      </div>
      <div class="panel" style="margin-top:12px">
        <h2>Render MP4 (lokal di Mac)</h2>
        <div class="tiny muted">Jalankan di Terminal, di folder aplikasi:</div>
        <pre class="json">./render.sh ${esc(p.id)} --preview   # 5 scene pertama, setengah resolusi
./render.sh ${esc(p.id)}             # 1080x1920, ${sm.duration.toFixed(0)} dtk</pre>
        <div class="tiny muted">Hasil: projects/${esc(p.id)}/render/. Atau jalankan dari sini (server lokal yang merender):</div>
        <div class="row" style="margin-top:6px"><button class="small" id="rPrev">Render preview 5 scene</button><button class="small" id="rFull">Render penuh 1080x1920</button></div>
        <pre class="json" id="rLog" style="max-height:180px;overflow:auto;display:none"></pre><div id="rFiles" class="tiny"></div>
      </div>
      <div class="panel" style="margin-top:12px"><h2>Checklist gerak &amp; staging</h2>${check}</div>
    </div>
  </div>`;
  $$('#issues .w').forEach((d) => (d.onclick = () => {
    const i = rep.issues[+d.dataset.k];
    if (!i.scene_id) return;
    S.sceneIdx = Math.max(0, scIdx(i.scene_id)); setView('editor');
  }));
  $('#revalidate').onclick = () => renderExport();
  const poll = async () => {
    if (S.view !== 'render' || !$('#rLog')) return;
    try {
      const st = await api('GET', '/api/render/' + encodeURIComponent(p.id));
      if (st.log) { $('#rLog').style.display = 'block'; $('#rLog').textContent = st.log; }
      $('#rFiles').innerHTML = st.files.map((f) => `<div><a href="${esc(f.url)}" target="_blank">${esc(f.name)}</a> <span class="muted">${(f.bytes / 1048576).toFixed(1)} MB</span></div>`).join('');
      $('#rPrev').disabled = $('#rFull').disabled = st.running;
      if (st.running) setTimeout(poll, 1500);
    } catch (e) { /* ignore */ }
  };
  const start = async (preview) => {
    if (!preview && sm.errors && !confirm(sm.errors + ' error validasi. Tetap render?')) return;
    try { await api('POST', '/api/render/' + encodeURIComponent(p.id), { preview }); toast('Render dimulai'); setTimeout(poll, 500); }
    catch (e) { toast(e.message, 4000); }
  };
  $('#rPrev').onclick = () => start(true);
  $('#rFull').onclick = () => start(false);
  poll();
  $('#doExport').onclick = async () => {
    try {
      const m = await api('POST', '/api/export', { project: S.project });
      $('#exportOut').innerHTML = `<div>Tersimpan di <code>${esc(m.dir)}</code></div>` +
        m.files.map((f) => `<div><a href="${esc(f.url)}" target="_blank">${esc(f.name)}</a> <span class="muted">${(f.bytes / 1024).toFixed(1)} KB</span></div>`).join('') +
        `<div style="margin-top:6px"><a href="${esc(m.zip)}" download>Unduh semua (.zip)</a></div>`;
      toast('Export selesai');
    } catch (e) { toast('Export gagal: ' + e.message, 4000); }
  };
}
