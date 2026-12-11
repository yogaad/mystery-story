/* Mystery History Animator - menu Footage: our own photos, sorted by category and tags.
   Footage is used automatically: the LLM's scene asks for it by tag (footage_tags); if a photo matches it is used,
   otherwise an AI image is generated from the scene's image_prompt. Footage is never generated here or in Produksi. */
'use strict';

async function renderFootage() {
  const app = $('#app');
  app.innerHTML = '<div class="panel">Memuat footage…</div>';
  let r;
  try { r = await api('GET', '/api/footage'); } catch (e) { app.innerHTML = `<div class="panel">${esc(e.message)}</div>`; return; }
  let cat = '';
  let q = '';
  const draw = () => {
    const items = r.items.filter((i) => (!cat || i.category === cat) && (!q || (i.title + ' ' + i.tags.join(' ')).toLowerCase().includes(q)));
    $('#ftGrid').innerHTML = items.length ? items.map((i) => `<div class="panel" data-id="${i.id}" style="width:210px">
        <img src="/assets/${esc(i.file)}" style="width:100%;height:150px;object-fit:cover;border-radius:4px">
        <input class="ftTitle" value="${esc(i.title)}" style="margin-top:4px">
        <select class="ftCat">${opt(r.categories, i.category)}</select>
        <input class="ftTags" value="${esc(i.tags.join(', '))}" placeholder="tag, dipisah koma">
        <div class="row" style="margin-top:4px"><button class="ftSave">Simpan</button><button class="ftDel">Hapus</button></div>
      </div>`).join('') : '<div class="muted tiny">Belum ada footage di sini.</div>';
    $$('#ftGrid [data-id]').forEach((d) => {
      d.querySelector('.ftSave').onclick = async () => {
        try {
          await api('POST', '/api/footage/' + d.dataset.id, { title: d.querySelector('.ftTitle').value, category: d.querySelector('.ftCat').value, tags: d.querySelector('.ftTags').value });
          toast('Footage disimpan'); renderFootage();
        } catch (e) { toast(e.message, 4000); }
      };
      d.querySelector('.ftDel').onclick = async () => {
        if (!confirm('Hapus footage ini?')) return;
        try { await api('POST', '/api/footage/' + d.dataset.id + '/delete', {}); renderFootage(); } catch (e) { toast(e.message, 4000); }
      };
    });
  };
  app.innerHTML = `<div class="panel">
      <h2>Footage (foto sendiri)</h2>
      <div class="tiny muted">Unggah foto, beri kategori dan tag. Saat naskah dari LLM diimpor, tiap scene dicek ke sini lewat <code>footage_tags</code>:
        kalau ada foto yang cocok, foto itu dipakai; kalau tidak, gambar dibuat dari <code>image_prompt</code>. Footage tidak bisa dibuat atau dipilih manual di Produksi; masuknya hanya lewat prompt.
        Daftar tag di bawah ikut masuk ke <b>Salin kamus JSON</b> untuk LLM.</div>
      <div class="kv3" style="margin-top:8px">
        <div><label>Foto (boleh banyak)</label><input type="file" id="ftFile" accept="image/*" multiple></div>
        <div><label>Kategori</label><select id="ftNewCat">${opt(r.categories, 'lainnya')}</select></div>
        <div><label>Tag (koma)</label><input id="ftNewTags" placeholder="kapal, laut, 1872"></div>
      </div>
      <button class="primary" id="ftUp" style="margin-top:6px">Unggah</button>
    </div>
    <div class="panel" style="margin-top:12px">
      <div class="row"><select id="ftCatF"><option value="">Semua kategori</option>${opt(r.categories, '')}</select><input id="ftQ" placeholder="cari judul / tag" style="flex:1">
        <span class="pill">${r.items.length} foto</span></div>
      <div class="tiny muted" style="margin-top:6px">Tag terpakai: ${Object.keys(r.tags).map((t) => `${esc(t)} (${r.tags[t]})`).join(' · ') || '—'}</div>
      <div id="ftGrid" class="row" style="margin-top:8px;align-items:flex-start"></div>
    </div>`;
  draw();
  $('#ftCatF').onchange = (e) => { cat = e.target.value; draw(); };
  $('#ftQ').oninput = (e) => { q = e.target.value.toLowerCase(); draw(); };
  $('#ftUp').onclick = async () => {
    const files = Array.from($('#ftFile').files);
    if (!files.length) { toast('Pilih foto dulu'); return; }
    let n = 0;
    for (const f of files) {
      const data = await new Promise((res, rej) => { const fr = new FileReader(); fr.onload = () => res(fr.result); fr.onerror = rej; fr.readAsDataURL(f); });
      try { await api('POST', '/api/footage', { data, filename: f.name, category: $('#ftNewCat').value, tags: $('#ftNewTags').value }); n++; }
      catch (e) { toast(f.name + ': ' + e.message, 4000); }
    }
    toast(n + ' foto diunggah'); renderFootage();
  };
}
