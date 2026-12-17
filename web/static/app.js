// Shared helpers for the kundli pages. No framework; every server value is escaped before it reaches the DOM.
const K = {};
K.esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
K.SIGNS = ['Aries', 'Taurus', 'Gemini', 'Cancer', 'Leo', 'Virgo', 'Libra', 'Scorpio', 'Sagittarius', 'Capricorn', 'Aquarius', 'Pisces'];
K.SAMPLE = { name: 'Aarav Sharma', gender: '', date: '1990-08-15', time: '14:30', lat: 28.61390, lon: 77.20900, place: 'New Delhi, Delhi, India' };

// Birth details stay in this browser tab only (sessionStorage), never in the URL.
K.saveBirth = (b) => { try { sessionStorage.setItem('kundli.birth', JSON.stringify(b)); } catch (e) { /* private mode */ } };
K.loadBirth = () => { try { return JSON.parse(sessionStorage.getItem('kundli.birth') || 'null'); } catch (e) { return null; } };

K.api = async (path, body) => {
  const r = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  if (!r.ok) {
    let msg = `Request failed (${r.status})`;
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : (j.detail?.[0]?.msg || msg); } catch (e) { /* not json */ }
    throw new Error(msg);
  }
  return r;
};

K.toast = (msg) => {
  let t = document.querySelector('.toast');
  if (!t) { t = document.createElement('div'); t.className = 'toast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
  t.textContent = msg; t.classList.add('on');
  clearTimeout(K._tt); K._tt = setTimeout(() => t.classList.remove('on'), 2200);
};

K.copy = async (text, label = 'Copied') => {
  try { await navigator.clipboard.writeText(text); K.toast(label); } catch (e) { K.toast('Copy failed — select the text and copy it'); }
};

// ---------------------------------------------------------------- place autocomplete
K.placeSearch = (input, box, onPick) => {
  let timer, items = [], act = -1;
  const pin = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true" fill="#000"><path d="M12 2a7 7 0 0 0-7 7c0 5 7 13 7 13s7-8 7-13a7 7 0 0 0-7-7zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5z"/></svg>';
  const close = () => { box.classList.remove('on'); input.setAttribute('aria-expanded', 'false'); act = -1; };
  const draw = () => {
    box.innerHTML = items.map((p, i) => `<button type="button" role="option" data-i="${i}" class="${i === act ? 'act' : ''}"><span class="dot">${pin}</span>
      <span><span style="display:block;font-weight:600">${K.esc(p.name)}</span><span class="mut" style="font-size:14px">${K.esc([p.state, p.country].filter(Boolean).join(', '))}</span></span></button>`).join('');
    box.classList.toggle('on', items.length > 0); input.setAttribute('aria-expanded', items.length ? 'true' : 'false');
  };
  input.addEventListener('input', () => {
    onPick(null);
    clearTimeout(timer);
    const q = input.value.trim();
    if (q.length < 2) { items = []; close(); return; }
    timer = setTimeout(async () => {
      try { items = (await (await K.api('/api/places?q=' + encodeURIComponent(q))).json()).results; act = -1; draw(); } catch (e) { items = []; close(); }
    }, 160);
  });
  input.addEventListener('keydown', (e) => {
    if (!box.classList.contains('on')) return;
    if (e.key === 'ArrowDown') { act = Math.min(items.length - 1, act + 1); draw(); e.preventDefault(); }
    if (e.key === 'ArrowUp') { act = Math.max(0, act - 1); draw(); e.preventDefault(); }
    if (e.key === 'Enter' && act >= 0) { pick(act); e.preventDefault(); }
    if (e.key === 'Escape') close();
  });
  const pick = (i) => { const p = items[i]; input.value = p.label; onPick(p); close(); };
  box.addEventListener('mousedown', (e) => { const b = e.target.closest('button[data-i]'); if (b) { e.preventDefault(); pick(+b.dataset.i); } });
  input.addEventListener('blur', () => setTimeout(close, 120));
};

// ---------------------------------------------------------------- North Indian chart
// House text anchors in a 360x360 box: houses 1..12 counter-clockwise from the top diamond.
const HOUSE_XY = [[180, 92], [90, 40], [40, 92], [92, 180], [40, 270], [90, 320], [180, 268], [270, 320], [320, 270], [268, 180], [320, 92], [270, 40]];
const NUM_XY = [[180, 166], [90, 78], [76, 92], [166, 184], [76, 272], [90, 286], [180, 198], [270, 286], [284, 272], [194, 184], [284, 92], [270, 78]];
const PLANET_TOKEN = /^\(?(As|Su|Mo|Ma|Me|Ju|Ve|Sa|Ra|Ke|Ur|Ne|Pl)\)?(\d+)$/;

K.chartSVG = (lagnaSign, signs, opt = {}) => {
  const dark = !!opt.dark;
  const stroke = dark ? '#5a5a5a' : '#000', fill = dark ? '#111' : '#fff', txt = dark ? '#fff' : '#000', num = dark ? '#8a8a8a' : '#8a8a8a';
  let g = '';
  for (let h = 0; h < 12; h++) {
    const s = (lagnaSign + h) % 12;
    const toks = (signs[String(s)] || []).map((t) => t.match(PLANET_TOKEN)).filter(Boolean)
      .map((m) => (m[1] === 'As' ? 'Asc' : m[0].startsWith('(') ? m[1] + '(R)' : m[1]) + ' ' + m[2] + '°');
    const [nx, ny] = NUM_XY[h];
    g += `<text x="${nx}" y="${ny}" font-size="11" fill="${num}" text-anchor="middle">${s + 1}</text>`;
    const tri = h % 3 !== 0;  // triangles are the small houses
    const perLine = tri ? 1 : 2;
    const lines = [];
    for (let i = 0; i < toks.length; i += perLine) lines.push(toks.slice(i, i + perLine).join('  '));
    const [x, y0] = HOUSE_XY[h];
    const lh = 15, start = y0 - ((lines.length - 1) * lh) / 2;
    lines.forEach((ln, i) => {
      const isAsc = ln.startsWith('Asc');
      g += `<text x="${x}" y="${start + i * lh + 4}" font-size="${tri ? 12 : 13}" font-weight="600" fill="${isAsc && !dark ? '#000' : txt}" text-anchor="middle">${K.esc(ln)}</text>`;
    });
    if (h === 0) g += `<circle cx="180" cy="${start + lines.length * lh - 2}" r="2.5" fill="#F26A1B"/>`;
  }
  return `<svg viewBox="0 0 360 360" width="100%" role="img" aria-label="${K.esc(opt.label || 'North Indian chart')}" font-family="Instrument Sans,sans-serif">
    <rect x="1" y="1" width="358" height="358" fill="${fill}" stroke="${stroke}" stroke-width="1.5"/>
    <path d="M1 1L359 359M359 1L1 359M180 1L359 180L180 359L1 180Z" fill="none" stroke="${stroke}" stroke-width="1"/>${g}</svg>`;
};

// ---------------------------------------------------------------- downloads
K.download = async (birth, format, includePrompt = true) => {
  const r = await K.api(`/api/download?format=${format}&prompt=${includePrompt ? 'true' : 'false'}`, birth);
  const blob = await r.blob();
  const cd = r.headers.get('Content-Disposition') || '';
  const name = (cd.match(/filename="([^"]+)"/) || [])[1] || `kundli.${format === 'pdf' ? 'pdf' : 'md'}`;
  const url = URL.createObjectURL(blob);
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  return { name, text: format === 'pdf' ? null : await blob.text() };
};

K.fmtDate = (iso) => { if (!iso) return ''; const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }); };
K.fmtMonth = (iso) => { if (!iso) return ''; const [y, m] = iso.split('-').map(Number); return new Date(y, m - 1, 1).toLocaleDateString('en-GB', { month: 'short', year: 'numeric' }); };
K.fmtTime = (t) => { const [h, m] = t.split(':').map(Number); return `${((h + 11) % 12) + 1}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`; };
