import * as THREE from './three.module.min.js';

const canvas = document.getElementById('atlas3d');
const hero = document.querySelector('.hero');
const visual = canvas ? canvas.parentElement : null;
const logoGhost = document.querySelector('.logo-ghost');
const card = document.getElementById('pin-card');
const cardIcon = document.getElementById('pin-icon');
const cardName = document.getElementById('pin-name');
const cardMeta = document.getElementById('pin-meta');
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

const CATEGORY_ORDER = ['Games', 'System & Jailbreak', 'Loaders', 'Files & Saves', 'Networking & Servers', 'Monitoring & Debugging', 'Utilities & Tools'];

let renderer = null;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'high-performance' });
} catch (err) {
  renderer = null;
}

function isDark() {
  const t = document.documentElement.dataset.theme;
  if (t === 'dark') return true;
  if (t === 'light') return false;
  return matchMedia('(prefers-color-scheme: dark)').matches;
}

function palette() {
  const dark = isDark();
  const accent = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() || '#0071e3';
  return {
    dark,
    accent,
    paper: dark ? '#202226' : '#f7f6f3',
    paperHi: dark ? 'rgba(255,255,255,.06)' : 'rgba(255,255,255,.65)',
    paperLo: dark ? 'rgba(0,0,0,.3)' : 'rgba(29,29,31,.07)',
    grid: dark ? 'rgba(245,245,247,.10)' : 'rgba(29,29,31,.085)',
    landFill: dark ? 'rgba(255,255,255,.045)' : 'rgba(29,29,31,.04)',
    landLine: dark ? 'rgba(245,245,247,.14)' : 'rgba(29,29,31,.12)',
    landStipple: dark ? 'rgba(245,245,247,.11)' : 'rgba(29,29,31,.09)',
    contour: dark ? 'rgba(245,245,247,.15)' : 'rgba(29,29,31,.13)',
    compass: dark ? 'rgba(245,245,247,.64)' : 'rgba(29,29,31,.56)',
    pinRing: dark ? '#f5f5f7' : '#ffffff',
    pinCore: dark ? '#0b0c0e' : '#ffffff',
  };
}

function closedSmoothPath(g, pts) {
  const n = pts.length;
  g.beginPath();
  g.moveTo(pts[0][0], pts[0][1]);
  for (let i = 0; i < n; i++) {
    const p0 = pts[(i - 1 + n) % n];
    const p1 = pts[i];
    const p2 = pts[(i + 1) % n];
    const p3 = pts[(i + 2) % n];
    g.bezierCurveTo(
      p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6,
      p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6,
      p2[0], p2[1],
    );
  }
  g.closePath();
}

// Pins are scattered across the three panels rather than strung along a line:
// payloads are independent entries, not a route or a chain of dependencies.
function randomLayout() {
  let seed = (Math.random() * 0xffffffff) >>> 0;
  const rand = () => {
    seed |= 0;
    seed = (seed + 0x6D2B79F5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  const range = (a, b) => a + rand() * (b - a);

  function blob(cx, cy, rx, ry, rot, jitter, n) {
    const pts = [];
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2;
      const wobble = 1 + (rand() - 0.5) * jitter;
      const ex = Math.cos(a) * rx * wobble;
      const ey = Math.sin(a) * ry * wobble;
      pts.push([
        cx + ex * Math.cos(rot) - ey * Math.sin(rot),
        cy + ex * Math.sin(rot) + ey * Math.cos(rot),
      ]);
    }
    return pts;
  }

  const islands = [];
  const panelMain = [[], [], []];
  const splits = [];
  for (let a = 1; a <= 4; a++) {
    for (let b = 1; b <= 4; b++) {
      const c = 7 - a - b;
      if (c >= 1 && c <= 4) splits.push([a, b, c]);
    }
  }
  const perPanel = splits[Math.floor(rand() * splits.length)];
  for (let panel = 0; panel < 3; panel++) {
    const x0 = panel * 512;
    const mainCount = Math.max(perPanel[panel], panel === 2 ? 3 : (rand() < 0.5 ? 2 : 3));
    const isletCount = rand() < 0.65 ? 2 : 1;
    let attempts = 0;
    while (panelMain[panel].length < mainCount && attempts++ < 200) {
      const rx = range(64, 126);
      const ry = range(52, 104);
      const cx = x0 + range(rx * 0.65, 512 - rx * 0.65);
      const cy = range(110, 620);
      if (panel === 0 && Math.hypot(cx - 86, cy - 636) < rx + 75) continue;
      if (panelMain[panel].some((sp) => Math.hypot(cx - sp.cx, cy - sp.cy) < (rx + sp.rx) * 0.74)) continue;
      const spec = { cx, cy, rx, ry, poly: blob(cx, cy, rx, ry, range(-0.9, 0.9), 0.46, 10 + Math.floor(rand() * 3)) };
      panelMain[panel].push(spec);
      islands.push(spec.poly);
    }
    // Guarantee enough main islands for the pins assigned to this panel.
    const fallback = [[148, 190], [364, 190], [148, 450], [364, 450], [256, 320]];
    for (const [ox, oy] of fallback) {
      if (panelMain[panel].length >= mainCount) break;
      const rx = 80;
      const ry = 66;
      const cx = x0 + ox;
      const cy = oy;
      if (panel === 0 && Math.hypot(cx - 86, cy - 636) < rx + 75) continue;
      if (panelMain[panel].some((sp) => Math.hypot(cx - sp.cx, cy - sp.cy) < rx + sp.rx)) continue;
      const spec = { cx, cy, rx, ry, poly: blob(cx, cy, rx, ry, 0.2, 0.3, 10) };
      panelMain[panel].push(spec);
      islands.push(spec.poly);
    }
    while (panelMain[panel].length < mainCount) {
      const rx = 80;
      const ry = 66;
      const index = panelMain[panel].length;
      const cx = x0 + 148 + (index % 2) * 216;
      const cy = 190 + Math.floor(index / 2) * 260;
      const spec = { cx, cy, rx, ry, poly: blob(cx, cy, rx, ry, 0.2, 0.3, 10) };
      panelMain[panel].push(spec);
      islands.push(spec.poly);
    }
    let islets = 0;
    attempts = 0;
    while (islets < isletCount && attempts++ < 140) {
      const rx = range(16, 38);
      const ry = range(14, 30);
      const cx = x0 + range(30, 482);
      const cy = range(70, 660);
      if (panel === 0 && Math.hypot(cx - 86, cy - 636) < rx + 46) continue;
      if (panelMain[panel].some((sp) => Math.hypot(cx - sp.cx, cy - sp.cy) < sp.rx + rx + 24)) continue;
      islands.push(blob(cx, cy, rx, ry, range(0, Math.PI), 0.34, 7 + Math.floor(rand() * 2)));
      islets++;
    }
  }

  // One pin per main island, placed somewhere on its contour terrain so the
  // markers read as places on the map rather than unrelated scatter.
  const pins = [];
  for (let panel = 0; panel < 3; panel++) {
    const x0 = panel * 512;
    for (let k = 0; k < perPanel[panel]; k++) {
      const island = panelMain[panel][k] || panelMain[panel][panelMain[panel].length - 1];
      let placed = false;
      for (let attempts = 0; attempts < 160; attempts++) {
        const ang = rand() * Math.PI * 2;
        const rad = 0.22 + Math.sqrt(rand()) * 0.5;
        const gx = island.cx + Math.cos(ang) * island.rx * rad;
        const gy = island.cy + Math.sin(ang) * island.ry * rad;
        if (gx < x0 + 38 || gx > x0 + 512 - 38 || gy < 70 || gy > 648) continue;
        if (panel === 0 && Math.hypot(gx - 86, gy - 636) < 72) continue;
        if (pins.some(([px, py]) => Math.hypot(gx - px, gy - py) < 78)) continue;
        pins.push([gx, gy]);
        placed = true;
        break;
      }
      if (!placed) pins.push([island.cx, island.cy]);
    }
  }
  return { islands, pins };
}

const MAP_LAYOUT = randomLayout();
const MAP_ISLANDS = MAP_LAYOUT.islands;
const PIN_POINTS = MAP_LAYOUT.pins;

function makeMapTexture(panel, pal) {
  const cw = 512;
  const ch = 720;
  const c = document.createElement('canvas');
  c.width = cw;
  c.height = ch;
  const g = c.getContext('2d');

  g.fillStyle = pal.paper;
  g.fillRect(0, 0, cw, ch);
  const shade = g.createLinearGradient(0, 0, cw, ch);
  shade.addColorStop(0, pal.paperHi);
  shade.addColorStop(1, pal.paperLo);
  g.fillStyle = shade;
  g.fillRect(0, 0, cw, ch);

  g.save();
  g.translate(-panel * cw, 0);
  const gw = cw * 3;

  g.strokeStyle = pal.grid;
  g.lineWidth = 1.5;
  for (let i = 1; i < 9; i++) {
    const x = (gw * i) / 9 + Math.sin(i * 1.7) * 18;
    g.beginPath();
    g.moveTo(x, 0);
    g.lineTo(x + 22, ch);
    g.stroke();
  }
  for (let j = 1; j < 7; j++) {
    const y = (ch * j) / 7 + Math.sin(j) * 10;
    g.beginPath();
    g.moveTo(0, y);
    g.bezierCurveTo(gw * 0.33, y + 16, gw * 0.66, y - 16, gw, y);
    g.stroke();
  }

  for (const island of MAP_ISLANDS) {
    closedSmoothPath(g, island);
    g.fillStyle = pal.landFill;
    g.fill();
    g.save();
    g.clip();
    g.fillStyle = pal.landStipple;
    for (let yy = 0; yy < ch; yy += 15) {
      for (let xx = -((yy / 15) % 2) * 7; xx < gw; xx += 15) {
        g.beginPath();
        g.arc(xx, yy, 0.9, 0, Math.PI * 2);
        g.fill();
      }
    }
    g.restore();
    closedSmoothPath(g, island);
    g.strokeStyle = pal.landLine;
    g.lineWidth = 1.6;
    g.stroke();

    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const [x, y] of island) {
      minX = Math.min(minX, x); maxX = Math.max(maxX, x);
      minY = Math.min(minY, y); maxY = Math.max(maxY, y);
    }
    const bw = maxX - minX;
    const bh = maxY - minY;
    const scales = (bw > 200 && bh > 150) ? [0.72, 0.46, 0.24] : (bw > 80 && bh > 60 ? [0.5] : []);
    if (scales.length) {
      const cx = (minX + maxX) / 2;
      const cy = (minY + maxY) / 2;
      g.save();
      g.strokeStyle = pal.contour;
      g.lineWidth = 1.4;
      for (const k of scales) {
        closedSmoothPath(g, island.map(([x, y]) => [cx + (x - cx) * k, cy + (y - cy) * k]));
        g.stroke();
      }
      g.restore();
    }
  }

  // Small compass rose in the lower-left corner of the left panel.
  g.save();
  g.translate(86, 636);
  g.strokeStyle = pal.compass;
  g.fillStyle = pal.compass;
  g.lineWidth = 1.8;
  g.beginPath();
  g.arc(0, 0, 24, 0, Math.PI * 2);
  g.stroke();
  g.beginPath();
  g.arc(0, 0, 17, 0, Math.PI * 2);
  g.stroke();
  for (let i = 0; i < 4; i++) {
    const a = (i * Math.PI) / 2;
    const len = i === 0 ? 24 : 15;
    g.beginPath();
    g.moveTo(0, 0);
    g.lineTo(Math.sin(a) * len, -Math.cos(a) * len);
    g.stroke();
  }
  g.beginPath();
  g.moveTo(0, -29);
  g.lineTo(4, -19);
  g.lineTo(-4, -19);
  g.closePath();
  g.fill();
  g.font = '600 13px -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif';
  g.textAlign = 'center';
  g.fillText('N', 0, -35);
  g.restore();

  g.restore();

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  return tex;
}

function init() {
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(28, 1, 0.1, 50);
  camera.position.set(0, 0.14, 7.4);
  camera.lookAt(0, 0, 0);

  const hemi = new THREE.HemisphereLight(0xffffff, 0x8d93a1, 1.15);
  const key = new THREE.DirectionalLight(0xffffff, 2.1);
  key.position.set(-2.6, 3.4, 4.4);
  const fill = new THREE.DirectionalLight(0xffffff, 0.5);
  fill.position.set(3.2, -1.0, 2.4);
  scene.add(hemi, key, fill);

  const map = new THREE.Group();
  map.rotation.order = 'YXZ';
  scene.add(map);

  const W = 1.44;
  const H = 2.0;
  const geo = new THREE.PlaneGeometry(W, H, 1, 1);
  const materials = [0, 1, 2].map(() => new THREE.MeshStandardMaterial({
    roughness: 0.9, metalness: 0, side: THREE.DoubleSide,
  }));

  const centerMesh = new THREE.Mesh(geo, materials[1]);
  map.add(centerMesh);
  const leftPivot = new THREE.Group();
  leftPivot.position.x = -W / 2;
  const leftMesh = new THREE.Mesh(geo, materials[0]);
  leftMesh.position.x = -W / 2;
  leftPivot.add(leftMesh);
  map.add(leftPivot);
  const rightPivot = new THREE.Group();
  rightPivot.position.x = W / 2;
  const rightMesh = new THREE.Mesh(geo, materials[2]);
  rightMesh.position.x = W / 2;
  rightPivot.add(rightMesh);
  map.add(rightPivot);
  const panelMeshes = [leftMesh, centerMesh, rightMesh];

  const FOLD_COLLAPSED = 1.18;
  const FOLD_OPEN = 0.08;
  const SCALE_COLLAPSED = 0.5;

  let openNow = 0;
  let px = 0;
  let py = 0;
  let targetPx = 0;
  let targetPy = 0;
  let elapsed = 0;
  let last = performance.now();
  let raf = 0;
  let heroVisible = true;
  let openRange = 40;
  let themeKey = '';
  let pins = [];
  let hoveredPin = null;
  let touchedPin = null;
  let pointer = { x: 0, y: 0, has: false };

  const tmpVec = new THREE.Vector3();

  function panelPosition(gx, gy) {
    const panel = Math.min(2, Math.max(0, Math.floor(gx / 512)));
    const u = (gx - panel * 512) / 512;
    return {
      panel,
      x: (u - 0.5) * W,
      y: (0.5 - gy / 720) * H,
    };
  }

  function pinWorldGeom(payloadIndex) {
    return panelPosition(PIN_POINTS[payloadIndex][0], PIN_POINTS[payloadIndex][1]);
  }

  function createPin(payload, index, pal) {
    const pos = pinWorldGeom(index);
    const group = new THREE.Group();
    group.position.set(pos.x, pos.y, 0.025);
    const ringMat = new THREE.MeshBasicMaterial({ color: pal.pinRing, transparent: true, opacity: 0.95, depthWrite: false });
    const dotMat = new THREE.MeshBasicMaterial({ color: pal.accent, transparent: true, opacity: 1, depthWrite: false });
    const coreMat = new THREE.MeshBasicMaterial({ color: pal.pinCore, transparent: true, opacity: 1, depthWrite: false });
    const ring = new THREE.Mesh(new THREE.CircleGeometry(0.072, 32), ringMat);
    const dot = new THREE.Mesh(new THREE.CircleGeometry(0.05, 32), dotMat);
    dot.position.z = 0.001;
    const core = new THREE.Mesh(new THREE.CircleGeometry(0.016, 20), coreMat);
    core.position.z = 0.002;
    group.add(ring, dot, core);
    panelMeshes[pos.panel].add(group);
    return { group, payload, index, ringMat, dotMat, coreMat, hoverK: 0, appear: 0, visible: false };
  }

  function loadPayloads() {
    Promise.all([
      fetch('payloads.json').then((r) => r.json()),
      fetch('icons.json').then((r) => r.json()).catch(() => ({ icons: {} })),
    ]).then(([doc, iconDoc]) => {
      const payloads = Array.isArray(doc) ? doc : (doc.payloads || []);
      const icons = iconDoc.icons || {};
      const eligible = payloads.filter((x) => x.icon_key && icons[x.icon_key]);
      const chosen = CATEGORY_ORDER.map((category) => {
        const pool = eligible.filter((x) => x.category === category);
        if (!pool.length) return null;
        const p = pool[Math.floor(Math.random() * pool.length)];
        return {
          id: p.id, name: p.name || p.id, version: p.version || '', category: p.category, icon: icons[p.icon_key],
        };
      }).filter(Boolean);
      for (let i = chosen.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [chosen[i], chosen[j]] = [chosen[j], chosen[i]];
      }
      const pal = palette();
      for (const pin of pins) panelMeshes[pinWorldGeom(pin.index).panel].remove(pin.group);
      pins = chosen.map((p, i) => createPin(p, i, pal));
      hoveredPin = null;
      touchedPin = null;
      if (card) card.classList.remove('visible');
      if (reducedMotion.matches) renderStatic();
    }).catch(() => {});
  }

  function applyTheme() {
    const pal = palette();
    const themeNow = `${pal.dark}|${pal.accent}`;
    if (themeNow === themeKey) return;
    themeKey = themeNow;
    materials.forEach((m, i) => {
      if (m.map) m.map.dispose();
      m.map = makeMapTexture(i, pal);
      m.needsUpdate = true;
    });
    hemi.color.set(pal.dark ? 0x8fa0c4 : 0xffffff);
    hemi.groundColor.set(pal.dark ? 0x0c0d10 : 0x8d93a1);
    hemi.intensity = pal.dark ? 0.95 : 1.15;
    key.intensity = pal.dark ? 1.7 : 2.1;
    fill.intensity = pal.dark ? 0.4 : 0.5;
    for (const pin of pins) {
      pin.ringMat.color.set(pal.pinRing);
      pin.dotMat.color.set(pal.accent);
      pin.coreMat.color.set(pal.pinCore);
    }
    if (reducedMotion.matches) renderStatic();
  }

  function measureOpenRange() {
    const cs = getComputedStyle(hero);
    const padTop = parseFloat(cs.paddingTop) || 0;
    const padBottom = parseFloat(cs.paddingBottom) || 0;
    openRange = Math.max(1, Math.max(padTop, padBottom) * (2 / 3));
  }

  function resize() {
    measureOpenRange();
    const w = Math.max(1, Math.round(visual.clientWidth));
    const h = Math.max(1, Math.round(visual.clientHeight));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    if (reducedMotion.matches) renderStatic();
  }

  function renderOnce() {
    renderer.render(scene, camera);
  }

  function renderStatic() {
    openNow = 1;
    applyOpenState(1, 0);
    renderOnce();
    updateCardPosition();
  }

  function easeInOutCubic(t) {
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }

  function clamp01(v) {
    return Math.min(1, Math.max(0, v));
  }

  function applyOpenState(open, time) {
    const fold = FOLD_COLLAPSED + (FOLD_OPEN - FOLD_COLLAPSED) * open;
    leftPivot.rotation.y = fold;
    rightPivot.rotation.y = -fold;
    const scale = SCALE_COLLAPSED + (1 - SCALE_COLLAPSED) * open;
    map.scale.setScalar(scale);
    map.position.y = Math.sin(time * 0.8) * 0.045 * open;
    map.rotation.y = 0.26 + Math.sin(time * 0.35) * 0.15 * open + px * 0.22;
    map.rotation.x = -0.32 + Math.sin(time * 0.27) * 0.025 * open + py * 0.06;

    if (logoGhost) logoGhost.style.opacity = String(1 - clamp01(open / 0.3));
    canvas.style.opacity = String(clamp01(open / 0.16));

    const pinSpan = Math.max(1, pins.length - 1);
    for (const pin of pins) {
      const start = 0.56 + (pin.index / pinSpan) * 0.24;
      const local = clamp01((open - start) / 0.2);
      pin.appear = local;
      pin.hoverK += ((hoveredPin === pin ? 1 : 0) - pin.hoverK) * 0.18;
      const s = local * (1 + 0.38 * pin.hoverK);
      pin.visible = local > 0.01;
      pin.group.visible = pin.visible;
      pin.group.scale.setScalar(s);
    }
    if (open < 0.56 && hoveredPin) setHovered(null);
  }

  function updateCardPosition() {
    if (!card || !hoveredPin) return;
    const rect = visual.getBoundingClientRect();
    hoveredPin.group.getWorldPosition(tmpVec);
    tmpVec.project(camera);
    const x = (tmpVec.x * 0.5 + 0.5) * rect.width;
    const y = (-tmpVec.y * 0.5 + 0.5) * rect.height;
    card.style.left = `${Math.min(rect.width - card.offsetWidth / 2 - 8, Math.max(card.offsetWidth / 2 + 8, x))}px`;
    card.style.top = `${y}px`;
    card.classList.toggle('below', y < 92);
  }

  function setHovered(pin) {
    if (hoveredPin === pin) {
      if (pin) updateCardPosition();
      return;
    }
    hoveredPin = pin;
    if (!card) return;
    if (!pin) {
      card.classList.remove('visible');
      visual.style.cursor = '';
      return;
    }
    cardIcon.src = pin.payload.icon || '';
    cardName.textContent = pin.payload.name;
    cardMeta.textContent = [pin.payload.category, pin.payload.version].filter(Boolean).join(' · ');
    card.classList.add('visible');
    visual.style.cursor = 'pointer';
    updateCardPosition();
  }

  function pickPin(clientX, clientY) {
    if (!pins.length) return null;
    const rect = visual.getBoundingClientRect();
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    let best = null;
    let bestDist = 34;
    for (const pin of pins) {
      if (!pin.visible) continue;
      pin.group.getWorldPosition(tmpVec);
      tmpVec.project(camera);
      const px2 = (tmpVec.x * 0.5 + 0.5) * rect.width;
      const py2 = (-tmpVec.y * 0.5 + 0.5) * rect.height;
      const d = Math.hypot(px2 - x, py2 - y);
      if (d < bestDist) {
        bestDist = d;
        best = pin;
      }
    }
    return best;
  }

  function updateHoverFromPointer() {
    if (!pointer.has) return;
    const p = pickPin(pointer.x, pointer.y);
    if (!touchedPin) setHovered(p);
  }

  hero.addEventListener('pointermove', (e) => {
    if (e.pointerType === 'touch') return;
    const r = hero.getBoundingClientRect();
    targetPx = ((e.clientX - r.left) / r.width) * 2 - 1;
    targetPy = ((e.clientY - r.top) / r.height) * 2 - 1;
    pointer.x = e.clientX;
    pointer.y = e.clientY;
    const vr = visual.getBoundingClientRect();
    pointer.has = pointer.x >= vr.left && pointer.x <= vr.right && pointer.y >= vr.top && pointer.y <= vr.bottom;
    updateHoverFromPointer();
  });
  hero.addEventListener('pointerleave', () => {
    targetPx = 0;
    targetPy = 0;
    pointer.has = false;
    if (!touchedPin) setHovered(null);
  });

  visual.addEventListener('pointerdown', (e) => {
    if (e.pointerType === 'mouse') return;
    const p = pickPin(e.clientX, e.clientY);
    if (p && p !== touchedPin) {
      touchedPin = p;
      setHovered(p);
    } else if (p === touchedPin) {
      touchedPin = null;
      setHovered(null);
    } else {
      touchedPin = null;
      setHovered(null);
    }
  });
  document.addEventListener('pointerdown', (e) => {
    if (!touchedPin) return;
    if (visual.contains(e.target)) return;
    touchedPin = null;
    setHovered(null);
  });

  function computeOpen() {
    if (reducedMotion.matches) return 1;
    const y = window.scrollY;
    if (y <= 0) return 0;
    const t = clamp01(y / openRange);
    return t * t * (3 - 2 * t);
  }

  function step(now) {
    raf = 0;
    if (!heroVisible || document.hidden) return;
    const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000));
    last = now;
    elapsed += dt;

    const targetOpen = computeOpen();
    openNow += (targetOpen - openNow) * Math.min(1, dt * 12);
    if (Math.abs(targetOpen - openNow) < 0.0006) openNow = targetOpen;

    px += (targetPx - px) * Math.min(1, dt * 4);
    py += (targetPy - py) * Math.min(1, dt * 4);

    applyOpenState(openNow, elapsed);
    updateCardPosition();
    renderOnce();

    const collapsed = targetOpen === 0 && openNow === 0;
    if (!reducedMotion.matches && !collapsed) raf = requestAnimationFrame(step);
  }

  function start() {
    if (raf || reducedMotion.matches || !heroVisible) return;
    last = performance.now();
    raf = requestAnimationFrame(step);
  }

  window.addEventListener('scroll', () => { if (heroVisible) start(); }, { passive: true });

  new IntersectionObserver((entries) => {
    heroVisible = entries[0].isIntersecting;
    if (heroVisible) {
      start();
    } else if (raf) {
      cancelAnimationFrame(raf);
      raf = 0;
    }
  }, { threshold: 0 }).observe(hero);

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
    } else {
      last = performance.now();
      start();
    }
  });

  new MutationObserver(applyTheme).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', applyTheme);
  reducedMotion.addEventListener('change', () => {
    if (raf) cancelAnimationFrame(raf);
    raf = 0;
    if (reducedMotion.matches) {
      renderStatic();
    } else {
      last = performance.now();
      start();
    }
  });

  new ResizeObserver(resize).observe(visual);

  new ResizeObserver(measureOpenRange).observe(hero);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(measureOpenRange);

  resize();
  applyTheme();
  loadPayloads();

  if (reducedMotion.matches) {
    renderStatic();
  } else {
    renderOnce();
    start();
  }
}

if (!renderer) {
  canvas.remove();
  if (card) card.remove();
  if (logoGhost) logoGhost.style.opacity = '1';
} else {
  init();
}
