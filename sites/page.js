const themeToggle = document.getElementById('theme-toggle');
const themeOrder = ['auto', 'dark', 'light'];
const themeNames = { auto: 'Auto (follow device)', dark: 'Dark', light: 'Light' };
function applyTheme(choice) {
  if (choice === 'auto') delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = choice;
  try { localStorage.setItem('theme', choice); } catch (_) {}
  const next = themeNames[themeOrder[(themeOrder.indexOf(choice) + 1) % themeOrder.length]];
  themeToggle.setAttribute('aria-label', `Theme: ${themeNames[choice]}. Click for ${next}`);
  themeToggle.title = `Theme: ${themeNames[choice]} — click for ${next}`;
}
themeToggle.addEventListener('click', () => {
  const current = (() => { try { return localStorage.getItem('theme') || 'auto'; } catch (_) { return 'auto'; } })();
  applyTheme(themeOrder[(themeOrder.indexOf(current) + 1) % themeOrder.length]);
});
applyTheme((() => { try { return localStorage.getItem('theme') || 'auto'; } catch (_) { return 'auto'; } })());
document.getElementById('year').textContent = new Date().getFullYear();

const CATEGORY_ORDER = ['Games', 'System & Jailbreak', 'Loaders', 'Files & Saves', 'Networking & Servers', 'Monitoring & Debugging', 'Utilities & Tools'];
const state = { payloads: [], icons: {}, query: '', category: 'All', sort: 'last_update', dir: -1, open: new Set() };
const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = text; return n; };
const rowsEl = document.getElementById('rows'), listWrap = document.getElementById('list-wrap');
const filters = document.getElementById('filters'), searchEl = document.getElementById('search');
const countEl = document.getElementById('count'), emptyEl = document.getElementById('empty'), errorEl = document.getElementById('error');

function safeUrl(v) {
  try { const u = new URL(String(v || ''), window.location.href); return (u.protocol === 'https:' || u.protocol === 'http:') ? u.href : ''; }
  catch (_) { return ''; }
}
function iconNode(p) {
  const box = el('div', 'r-icon');
  const uri = p.icon_key && state.icons[p.icon_key];
  if (typeof uri === 'string' && uri.startsWith('data:image/')) {
    const img = el('img');
    img.src = uri; img.alt = ''; img.loading = 'lazy'; img.decoding = 'async';
    box.append(img);
  } else {
    box.textContent = String(p.name || p.author || '?').trim().charAt(0).toUpperCase();
  }
  return box;
}
function matches(p) {
  if (state.category !== 'All' && p.category !== state.category) return false;
  if (!state.query) return true;
  const hay = [p.name, p.id, p.author, p.description, p.source, p.filename].join(' ').toLowerCase();
  return state.query.toLowerCase().split(/\s+/).filter(Boolean).every(t => hay.includes(t));
}
function visibleList() {
  const key = state.sort;
  return state.payloads.filter(matches).sort((a, b) => {
    const av = String(a[key] || '').toLowerCase(), bv = String(b[key] || '').toLowerCase();
    const cmp = av.localeCompare(bv, undefined, { numeric: true });
    const tie = String(a.id || '').localeCompare(String(b.id || ''), undefined, { numeric: true });
    return state.dir * cmp || tie;
  });
}
function renderSort() {
  document.querySelectorAll('.list-head button[data-sort]').forEach(btn => {
    const active = btn.getAttribute('data-sort') === state.sort;
    const label = btn.firstChild.textContent;
    btn.setAttribute('aria-sort', active ? (state.dir === 1 ? 'ascending' : 'descending') : 'none');
    btn.replaceChildren(document.createTextNode(label),
      active ? el('span', 'sort-arrow', state.dir === 1 ? '▲' : '▼') : document.createTextNode(''));
  });
}
function renderFilters() {
  const counts = new Map();
  state.payloads.forEach(p => counts.set(p.category, (counts.get(p.category) || 0) + 1));
  const ordered = ['All', ...CATEGORY_ORDER.filter(c => counts.has(c)), ...Array.from(counts.keys()).filter(c => !CATEGORY_ORDER.includes(c)).sort()];
  filters.replaceChildren();
  ordered.forEach(cat => {
    const b = el('button', 'chip');
    b.type = 'button';
    b.setAttribute('aria-pressed', String(state.category === cat));
    b.append(document.createTextNode(cat === 'All' ? 'All' : cat));
    b.append(el('span', '', String(cat === 'All' ? state.payloads.length : counts.get(cat))));
    b.addEventListener('click', () => { state.category = cat; renderFilters(); renderRows(); });
    filters.append(b);
  });
}
function relativeTime(date) {
  const secs = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000));
  if (secs < 60) return 'just now';
  const mins = Math.floor(secs / 60);
  if (mins < 60) return `${mins} min${mins === 1 ? '' : 's'}`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} hr${hours === 1 ? '' : 's'}`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} day${days === 1 ? '' : 's'}`;
  const months = Math.floor(days / 30);
  if (months < 12) return `${months} mo${months === 1 ? '' : 's'}`;
  return `${Math.floor(months / 12)} yr${Math.floor(months / 12) === 1 ? '' : 's'}`;
}
const mobileQuery = matchMedia('(max-width: 760px)');
function shortDate(iso) {
  const text = formatUpdated(iso);
  return text ? text.slice(5, 16) : '';
}
function formatUpdated(iso, withTz = false) {
  if (!iso) return '';
  const d = new Date(iso);
  if (isNaN(d.getTime())) return String(iso);
  const pad = n => String(n).padStart(2, '0');
  let text = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  if (withTz) {
    const offset = -d.getTimezoneOffset();
    const sign = offset >= 0 ? '+' : '-';
    const hours = Math.abs(offset) / 60;
    text += ` GMT${sign}${Number.isInteger(hours) ? hours : hours.toFixed(1)}`;
  }
  return text;
}
function buildExpand(p) {
  const box = el('div', 'expand');
  if (p.description) box.append(el('p', 'expand-desc', p.description));
  const addGroup = (title, pairs) => {
    const group = el('div', 'expand-group');
    group.append(el('div', 'expand-group-title', title));
    const rows = el('div', 'expand-rows');
    for (const [label, val] of pairs) {
      if (!val) continue;
      const row = el('div', 'expand-row');
      row.append(el('span', 'expand-key', label), el('code', 'expand-val', val));
      rows.append(row);
    }
    if (rows.childNodes.length) group.append(rows);
    return group;
  };
  const groups = el('div', 'expand-groups');
  groups.append(
    addGroup('File', [['Filename', p.filename], ['SHA-256', p.checksum]]),
    addGroup('Upstream', [['Source', p.source], ['Updated', formatUpdated(p.last_update, true)]]),
  );
  box.append(groups);
  const act = el('div', 'expand-actions');
  const u = safeUrl(p.url);
  if (u) { const a = el('a', 'btn-blue', 'Download File'); a.href = u; a.rel = 'noopener noreferrer'; act.append(a); }
  const src = safeUrl(p.source);
  if (src) { const a = el('a', 'btn-outline', 'View Source'); a.href = src; a.rel = 'noopener noreferrer'; a.target = '_blank'; act.append(a); }
  box.append(act);
  return box;
}
function renderRows() {
  const list = visibleList();
  countEl.replaceChildren();
  if (state.category === 'All' && !state.query) {
    countEl.append(document.createTextNode(list.length + ' payloads'));
  } else {
    countEl.append(el('strong', '', String(list.length)),
      document.createTextNode(' of ' + state.payloads.length + ' payloads'));
  }
  listWrap.hidden = list.length === 0;
  emptyEl.hidden = list.length !== 0;
  rowsEl.replaceChildren();
  const frag = document.createDocumentFragment();
  list.forEach(p => {
    const id = p.id || p.source;
    const isOpen = state.open.has(id);
    const item = el('div', 'item');
    const row = el('button', 'row');
    row.type = 'button';
    row.setAttribute('aria-expanded', String(isOpen));
    const txt = el('div', 'r-text');
    txt.append(el('div', 'r-name', p.name || p.id || ''));
    const sub = el('div', 'r-sub');
    if (p.version) sub.append(el('strong', '', p.version));
    txt.append(sub);

    const chev = el('span', 'r-chev');
    const svgNS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(svgNS, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor'); svg.setAttribute('stroke-width', '2.2');
    svg.setAttribute('stroke-linecap', 'round'); svg.setAttribute('stroke-linejoin', 'round');
    const poly = document.createElementNS(svgNS, 'polyline');
    poly.setAttribute('points', '9 18 15 12 9 6');
    svg.append(poly); chev.append(svg);
    const meta = el('div', 'r-meta');
    meta.append(el('div', 'r-author', p.author || ''), el('div', 'r-cat', p.category || ''), el('div', 'r-date', mobileQuery.matches ? shortDate(p.last_update) : formatUpdated(p.last_update)));
    row.append(iconNode(p), txt, meta, chev);
    row.addEventListener('click', () => {
      if (state.open.has(id)) state.open.delete(id); else state.open.add(id);
      renderRows();
    });
    item.append(row);
    if (isOpen) item.append(buildExpand(p));
    frag.append(item);
  });
  rowsEl.append(frag);
}

document.querySelectorAll('a[href^="#"]').forEach(link => {
  link.addEventListener('click', e => {
    const id = link.getAttribute('href').slice(1);
    const target = id && document.getElementById(id);
    if (!target) return;
    e.preventDefault();
    target.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  });
});
document.querySelectorAll('.seg-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    const tab = btn.getAttribute('data-tab');
    document.querySelectorAll('.seg-btn').forEach(b => b.setAttribute('aria-pressed', String(b === btn)));
    document.getElementById('card-main').hidden = tab !== 'main';
    document.getElementById('card-cn').hidden = tab !== 'cn';
  });
});
mobileQuery.addEventListener('change', renderRows);
document.querySelectorAll('.list-head button[data-sort]').forEach(btn => {
  btn.addEventListener('click', () => {
    const key = btn.getAttribute('data-sort');
    if (state.sort === key) state.dir = -state.dir;
    else { state.sort = key; state.dir = 1; }
    renderSort();
    renderRows();
  });
});
document.addEventListener('click', async e => {
  const btn = e.target.closest('[data-copy]');
  if (!btn) return;
  const text = btn.getAttribute('data-copy') || '';
  let ok = false;
  try { await navigator.clipboard.writeText(text); ok = true; } catch (_) {}
  if (btn.classList.contains('btn-blue')) {
    const old = btn.textContent;
    btn.textContent = ok ? 'Copied' : 'Select and copy';
    setTimeout(() => { btn.textContent = old; }, 1500);
  } else if (ok) {
    const prev = Array.from(btn.childNodes).map(n => n.cloneNode(true));
    btn.replaceChildren(Object.assign(document.createElement('span'), { textContent: 'Copied', style: 'font-size:11px;color:#0071e3;font-weight:700' }));
    setTimeout(() => btn.replaceChildren(...prev), 1400);
  }
});
searchEl.addEventListener('input', () => { state.query = searchEl.value.trim(); renderRows(); });
document.addEventListener('keydown', e => {
  if (e.key === '/' && document.activeElement !== searchEl) { e.preventDefault(); searchEl.focus(); }
});

async function init() {
  let lastModified = '';
  try {
    const r = await fetch('payloads.json');
    if (!r.ok) throw new Error('HTTP ' + r.status);
    lastModified = r.headers.get('last-modified') || '';
    const doc = await r.json();
    state.payloads = Array.isArray(doc) ? doc : (doc.payloads || []);
  } catch (err) {
    countEl.textContent = '';
    errorEl.hidden = false;
    errorEl.textContent = 'Could not load payloads.json (' + err.message + '). You can open it directly from the raw file links above.';
    return;
  }
  try {
    const ri = await fetch('icons.json');
    if (ri.ok) { const d = await ri.json(); state.icons = (d && d.icons) || {}; }
  } catch (_) {}
  const cats = new Set(state.payloads.map(p => p.category).filter(Boolean)).size;
  const hm = document.getElementById('hero-meta');
  hm.replaceChildren();
  const countStat = el('span', 'hero-stat');
  countStat.append(el('strong', '', String(state.payloads.length)), document.createTextNode(' payloads'));
  const catStat = el('span', 'hero-stat');
  catStat.append(el('strong', '', String(cats)), document.createTextNode(' categories'));
  const updatedStat = el('span', 'hero-stat');
  const stamp = lastModified ? new Date(lastModified) : null;
  const rel = stamp && !isNaN(stamp.getTime()) ? relativeTime(stamp) : '';
  updatedStat.append(document.createTextNode('updated '), el('strong', '', rel || 'recently'), document.createTextNode(rel === 'just now' ? '' : ' ago'));
  if (stamp && !isNaN(stamp.getTime())) updatedStat.title = formatUpdated(stamp.toISOString());
  hm.append(countStat, document.createTextNode(' · '), catStat, document.createTextNode(' · '), updatedStat);
  document.getElementById('freshness').replaceChildren(document.createTextNode('Catalogue updated '), el('strong', '', formatUpdated(lastModified)));
  renderFilters();
  renderSort();
  renderRows();
}
init();
