/* Khedma: one dot per offer. Three groupings (Où / Quoi / Quand), two views (points / liste),
   two themes, and a desk along the bottom where new offers are read before landing. */
(() => {
const CFG = window.KHEDMA = window.KHEDMA || {landAlpha: 1};
const NAMES = ["Développement & IT","Data & IA","Finance & Comptabilité","Commercial & Marketing","Service Client","Ingénierie & Industrie","RH & Administration","Santé","Autre"];
const COLS = ["#2a6fdb","#7b45d6","#c58500","#e0482f","#d23c8a","#13865a","#6b7d00","#a3172a","#7a7f87"];
const CI = Object.fromEntries(NAMES.map((n, i) => [n, i]));
// B's model outputs these French labels; they stay the keys, and only their display is in English
const EN = {"Développement & IT": "Software & IT", "Data & IA": "Data & AI", "Finance & Comptabilité": "Finance & Accounting", "Commercial & Marketing": "Sales & Marketing", "Service Client": "Customer Service", "Ingénierie & Industrie": "Engineering & Industry", "RH & Administration": "HR & Admin", "Santé": "Healthcare", "Autre": "Other"};
const dn = g => EN[g] || g;
const GOV = {"Tunis":[36.80,10.18],"Ariana":[36.86,10.19],"Ben Arous":[36.75,10.23],"Manouba":[36.81,10.10],"Nabeul":[36.45,10.73],"Zaghouan":[36.40,10.14],"Bizerte":[37.27,9.87],"Béja":[36.73,9.18],"Jendouba":[36.50,8.78],"Le Kef":[36.17,8.71],"Kef":[36.17,8.71],"Siliana":[36.08,9.37],"Sousse":[35.83,10.64],"Monastir":[35.77,10.81],"Mahdia":[35.50,11.06],"Kairouan":[35.68,10.10],"Kasserine":[35.17,8.83],"Sidi Bouzid":[35.04,9.48],"Sfax":[34.74,10.76],"Gafsa":[34.43,8.78],"Tozeur":[33.92,8.13],"Kébili":[33.70,8.97],"Gabès":[33.88,10.10],"Médenine":[33.35,10.50],"Tataouine":[32.93,10.45]};
const GRAND_TUNIS = ["Tunis","Ariana","Ben Arous","Manouba"];
const COAST = [[8.62,36.94],[8.95,37.0],[9.2,37.18],[9.55,37.33],[9.75,37.34],[9.87,37.33],[10.05,37.26],[10.2,37.18],[10.24,37.0],[10.33,36.88],[10.45,36.82],[10.55,36.86],[10.72,36.96],[10.86,37.06],[11.05,37.08],[11.12,36.92],[11.0,36.75],[10.85,36.6],[10.68,36.46],[10.55,36.37],[10.48,36.2],[10.52,36.02],[10.62,35.88],[10.78,35.8],[10.86,35.72],[11.03,35.62],[11.08,35.45],[11.04,35.25],[10.92,35.05],[10.8,34.86],[10.72,34.7],[10.55,34.56],[10.35,34.4],[10.12,34.25],[10.02,34.1],[10.08,33.9],[10.25,33.72],[10.5,33.62],[10.72,33.55],[10.92,33.5],[11.12,33.38],[11.22,33.22],[11.52,33.16],[11.5,32.9],[11.45,32.6],[11.25,32.42],[10.95,32.25],[10.6,31.95],[10.3,31.7],[10.22,31.4],[10.12,31.05],[9.85,30.6],[9.55,30.24],[9.38,30.6],[9.15,31.05],[9.02,31.5],[8.85,31.95],[8.55,32.3],[8.3,32.55],[7.95,32.95],[7.62,33.25],[7.55,33.55],[7.6,33.85],[7.9,34.0],[8.25,34.15],[8.3,34.45],[8.28,34.75],[8.25,35.05],[8.32,35.35],[8.42,35.65],[8.37,35.95],[8.33,36.25],[8.4,36.48],[8.48,36.7]];
const DJERBA = [[10.73,33.86],[10.92,33.88],[11.06,33.8],[11.07,33.66],[10.92,33.62],[10.78,33.65],[10.7,33.75]];
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const $ = id => document.getElementById(id);
const safeUrl = u => { try { const x = new URL(u, location.href); return x.protocol === "https:" || x.protocol === "http:" ? x.href : "#" } catch { return "#" } };   // only web links from scraped data

const nrm = s => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const cv = $("cv"), ctx = cv.getContext("2d"), DPR = Math.min(2, devicePixelRatio || 1);
let W, H, proj, jobs = [], incoming = [], mode = "map", view = "dots", q = "", hover = null, mouse = {x: -999, y: -999};
let latest, labels = {}, sprites = [], R = 2, cell = 5, landPath, colors = {}, introActive = false, labelsOn = false;
let ghosts = [];   // placeholder dots, only while the intro writes the word
const live = () => jobs.concat(incoming.filter(j => j.live), ghosts);
const BOTTOM = () => document.body.classList.contains("nodesk") ? 20 : (H < 820 ? 112 : 126);   // room kept free for the desk band

/* ---------- colours and sprites ---------- */
function refreshColors() { colors = {ink: css("--ink"), bg: css("--canvas"), land: css("--land"), edge: css("--land-edge"), label: css("--label"), fresh: css("--fresh")}; makeSprites() }
function makeSprites() {
  sprites = COLS.concat([colors.fresh, colors.ink]).map(c => { const s = document.createElement("canvas"), r = R * DPR, size = Math.ceil(r * 2 + 4);
    s.width = s.height = size; const g = s.getContext("2d"); g.fillStyle = c; g.beginPath(); g.arc(size / 2, size / 2, r, 0, 7); g.fill(); s.r = size / 2 / DPR; return s });
}

/* ---------- layouts ---------- */
function inPoly(x, y, P) { let c = false; for (let i = 0, j = P.length - 1; i < P.length; j = i++) { const [xi, yi] = P[i], [xj, yj] = P[j]; if (((yi > y) != (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi)) c = !c } return c }
function resize() {
  W = innerWidth; H = innerHeight; cv.width = W * DPR; cv.height = H * DPR; ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  const narrow = W < 900, left = narrow ? 10 : 380, right = narrow ? 10 : 260, top = narrow ? 130 : 92, bottom = narrow ? H * .45 : BOTTOM() + 10;
  const w = W - left - right, h = H - top - bottom, s = Math.min(w / (4.6 * .81), h / 7.25);
  const cx = left + w / 2, cy = top + h / 2;
  proj = (lon, lat) => [cx + (lon - 9.55) * s * .81, cy - (lat - 33.75) * s];
  cell = Math.max(3.2, Math.min(5.4, s / 48)); R = cell * .44;   // each dot is 88% of its cell: a hairline gap, no blending
  landPath = new Path2D(); [COAST, DJERBA].forEach(P => { P.forEach(([a, b], i) => { const [x, y] = proj(a, b); i ? landPath.lineTo(x, y) : landPath.moveTo(x, y) }); landPath.closePath() });
  refreshColors(); if (jobs.length) { layoutAll(); if (view === "dots") snapTo(mode) }
}
function layoutMap() {
  // a hex grid inside the coastline; each governorate takes the free cells nearest its city.
  // Small governorates go first so they keep their real place; Grand Tunis grows last around the capital.
  const P = COAST.map(([a, b]) => proj(a, b)), D = DJERBA.map(([a, b]) => proj(a, b));
  const xs = P.map(p => p[0]), ys = P.map(p => p[1]), cells = [];
  for (let y = Math.min(...ys), r = 0; y < Math.max(...ys); y += cell * .866, r++)
    for (let x = Math.min(...xs) + (r % 2 ? cell / 2 : 0); x < Math.max(...xs); x += cell)
      if (inPoly(x, y, P) || inPoly(x, y, D)) cells.push({x, y, used: false});
  const groups = {}, lost = [];
  for (const j of jobs.concat(incoming)) { const g = GRAND_TUNIS.includes(j.l) ? "Tunis" : j.l; if (GOV[g]) (groups[g] = groups[g] || []).push(j); else lost.push(j) }
  labels.map = [];
  for (const g of Object.keys(groups).sort((a, b) => groups[a].length - groups[b].length)) {
    const [cx, cy] = proj(GOV[g][1], GOV[g][0]);
    const free = cells.filter(c => !c.used).map(c => (c.d = (c.x - cx) ** 2 + (c.y - cy) ** 2 * 1.15, c)).sort((a, b) => a.d - b.d);
    const mine = groups[g].sort((a, b) => CI[a.g] - CI[b.g]);      // domains grow as rings around each city
    mine.forEach((j, i) => { const c = free[i]; if (!c) { j.mx = cx; j.my = cy; return } c.used = true; j.mx = c.x; j.my = c.y });
    if (mine.length >= 30) labels.map.push({ax: cx, ay: cy, n: g === "Tunis" ? "Greater Tunis" : g, of: mine, side: true});
  }
  const sea = Math.max(...xs) + 34; let yy = -1e9;
  labels.map.sort((a, b) => a.ay - b.ay).forEach(l => { l.x = sea; l.y = Math.max(l.ay, yy + 36); yy = l.y });
  const lostR = cell * Math.sqrt(lost.length), bx = sea + 60 + lostR, by = Math.min(H - BOTTOM() - lostR - 44, yy + 50 + lostR);
  lost.sort((a, b) => CI[a.g] - CI[b.g]).forEach((j, i) => { const k = i + 1, a = k * 2.39996, r = cell * .95 * Math.sqrt(k); j.mx = bx + r * Math.cos(a); j.my = by + r * Math.sin(a) });
  labels.map.push({x: bx, y: by + lostR + 18, n: "No city given", of: lost});
}
function layoutCat() {
  const narrow = W < 900, left = narrow ? 14 : 390, top = narrow ? 150 : 96, cols = narrow ? 3 : (W - left > 760 ? 5 : 3), rows = Math.ceil(9 / cols);
  const area = W - left - 30, cw = area / cols, ch = (H - top - (narrow ? H * .45 : BOTTOM() + 30)) / rows;
  const all = jobs.concat(incoming), counts = NAMES.map(n => all.filter(j => j.g === n).length), maxc = Math.max(...counts);
  const sp = Math.min(cw * .44, ch * .36) / Math.sqrt(maxc);
  labels.cat = [];
  NAMES.forEach((n, ci) => {
    const of = all.filter(j => j.g === n);
    const row = Math.floor(ci / cols), inRow = Math.min(cols, 9 - row * cols), cx = left + (area - inRow * cw) / 2 + cw * (ci % cols) + cw / 2, cy = top + ch * row + ch / 2 - 18;
    let k = 0; for (const j of all) if (j.g === n) { k++; const a = k * 2.39996, r = sp * Math.sqrt(k); j.cx = cx + r * Math.cos(a); j.cy = cy + r * Math.sin(a) }
    labels.cat.push({x: cx, y: cy + sp * Math.sqrt(counts[ci]) + 22, n: dn(n), of});
  });
}
function layoutTime() {
  const narrow = W < 900, left = narrow ? 16 : 410, right = 46, base = H - (narrow ? H * .46 : BOTTOM() + 46), days = 35, end = new Date(latest);
  const colW = (W - left - right) / (days + 2), step = cell * 1.02, per = Math.max(1, Math.floor((colW - 4) / step));
  const cols = {}; labels.time = [];
  for (const j of jobs.concat(incoming)) { const d = Math.round((end - new Date(j.d)) / 864e5), col = d > days ? days + 1 : days - d; (cols[col] = cols[col] || []).push(j) }
  for (const [col, list] of Object.entries(cols)) list.sort((a, b) => CI[a.g] - CI[b.g]).forEach((j, n) => {   // each day becomes a stacked bar by domain
    j.tx = left + col * colW + (n % per) * step + step / 2; j.ty = base - Math.floor(n / per) * step });
  for (let d = 0; d <= days; d += 7) { const dt = new Date(end - d * 864e5); labels.time.push({x: left + (days - d) * colW + colW / 2, y: base + 26, n: d === 0 ? "Today" : dt.toLocaleDateString("en-GB", {day: "numeric", month: "short"})}) }
  labels.time.push({x: left + (days + 1) * colW + colW / 2, y: base + 26, n: "Earlier", of: cols[days + 1] || []});
}
function layoutAll() { layoutMap(); layoutCat(); layoutTime() }
const posOf = (j, m) => m === "map" ? [j.mx, j.my] : m === "cat" ? [j.cx, j.cy] : [j.tx, j.ty];

/* ---------- motion ---------- */
const easeIO = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const easeOutBack = t => { const c = 1.35; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2) };
function flight(j, tx, ty, delay, dur, bend) {
  const dx = tx - j.x, dy = ty - j.y, b = (bend ?? .22) * (j.side || 1);
  const SL = introActive ? (+new URLSearchParams(location.search).get("slow") || 1) : 1;
  j.f = {x0: j.x, y0: j.y, x1: tx, y1: ty, cx: (j.x + tx) / 2 - dy * b, cy: (j.y + ty) / 2 + dx * b, t0: performance.now() + delay * SL, dur: dur * SL};
}
function morph(to) {
  mode = to; setLabels(false);
  for (const j of live()) {
    const [tx, ty] = posOf(j, to);
    const order = to === "cat" ? CI[j.g] * 70 + Math.random() * 160 : to === "time" ? (tx - 380) / W * 520 + Math.random() * 120 : (ty / H) * 420 + Math.random() * 140;
    if (reduce) { j.x = tx; j.y = ty; j.f = null } else flight(j, tx, ty, order, 1050 + Math.random() * 350);
  }
  clearTimeout(morph.t); morph.t = setTimeout(() => setLabels(true), reduce ? 0 : 1500);
}
function snapTo(m) { for (const j of live()) { const [x, y] = posOf(j, m); j.x = x; j.y = y; j.f = null } setLabels(true) }
function setLabels(show) {
  const box = $("labels"); box.replaceChildren(); labelsOn = show && view === "dots";
  if (!labelsOn) return;
  const queued = new Set(incoming);   // counted at draw time: only offers that have landed, so the numbers match the panel's total
  for (const l of labels[mode] || []) {
    if (l.of) l.c = l.of.reduce((k, j) => k + !queued.has(j), 0);
    const d = document.createElement("div"); d.className = "lab" + (l.side ? " left" : ""); d.style.left = l.x + "px"; d.style.top = l.y + "px";
    d.appendChild(Object.assign(document.createElement("b"), {textContent: l.n}));
    if (l.c !== undefined) d.appendChild(Object.assign(document.createElement("span"), {textContent: l.c.toLocaleString("en-GB") + " offers"}));
    box.appendChild(d); requestAnimationFrame(() => d.classList.add("on"));
  }
}

/* ---------- drawing ---------- */
let moving = false;
function draw(now) {
  if (moving && !reduce) { ctx.globalAlpha = .34; ctx.fillStyle = colors.bg; ctx.fillRect(0, 0, W, H); ctx.globalAlpha = 1 } else ctx.clearRect(0, 0, W, H);
  if ((mode === "map" && view === "dots") || introActive) { ctx.save(); ctx.globalAlpha = CFG.landAlpha ?? 1; ctx.fillStyle = colors.land; ctx.fill(landPath); ctx.lineWidth = 1.2; ctx.strokeStyle = colors.edge; ctx.stroke(landPath); ctx.restore() }
  moving = false; let n = 0;
  for (const j of live()) {
    if (j.f) {
      const f = j.f, p = (now - f.t0) / f.dur;
      if (p >= 1) { j.x = f.x1; j.y = f.y1; j.f = null; if (j.onland) { const cb = j.onland; j.onland = null; cb() } }
      else if (p > 0) { const t = f.ease === "back" ? easeOutBack(p) : easeIO(p), u = 1 - t; j.x = u * u * f.x0 + 2 * u * t * f.cx + t * t * f.x1; j.y = u * u * f.y0 + 2 * u * t * f.cy + t * t * f.y1; moving = true }
      else if (f.hidden) continue;
    }
    const v = visible(j); if (v) n++;
    if (j.hide) continue;
    j.a += ((v ? 1 : .07) - j.a) * .14;
    let x = j.x, y = j.y;
    const dx = x - mouse.x, dy = y - mouse.y, d2 = dx * dx + dy * dy;
    if (d2 < 4900 && !j.f && view === "dots") { const d = Math.sqrt(d2) || 1, push = (1 - d / 70) ** 2 * 10; x += dx / d * push; y += dy / d * push }
    const s = sprites[j.ink ? 10 : j.fresh ? 9 : CI[j.g]], r = s.r * (j === hover ? 2 : j.fresh ? 1.4 : 1);
    ctx.globalAlpha = j.a; ctx.drawImage(s, x - r, y - r, r * 2, r * 2);
  }
  ctx.globalAlpha = 1;
  if (mode === "map" && labelsOn && !introActive) { ctx.strokeStyle = colors.label; ctx.globalAlpha = .75; ctx.lineWidth = 2; ctx.lineCap = "round"; ctx.beginPath();
    for (const l of labels.map) if (l.ax !== undefined) { ctx.moveTo(l.ax, l.ay); ctx.lineTo(l.x - 6, l.y) } ctx.stroke(); ctx.globalAlpha = 1 }
  if (!introActive) $("n").textContent = n.toLocaleString("en-GB");
}
function loop(now) { draw(now); requestAnimationFrame(loop) }

/* ---------- list view: the dots fly into the list and become each row's bullet ---------- */
const DAY = 864e5;
function dayLabel(d) {
  const age = Math.round((new Date(latest) - new Date(d)) / DAY);
  if (age === 0) return "Today"; if (age === 1) return "Yesterday"; if (age < 7) return new Date(d).toLocaleDateString("en-GB", {weekday: "long", day: "numeric", month: "long"});
  if (age < 35) return "Week of " + new Date(new Date(d) - ((new Date(d).getDay() + 6) % 7) * DAY).toLocaleDateString("en-GB", {day: "numeric", month: "long"});
  return "Older";
}
function rel(d) { const age = Math.round((new Date(latest) - new Date(d)) / DAY); return age === 0 ? "today" : age === 1 ? "yesterday" : age < 60 ? `${age} days ago` : new Date(d).toLocaleDateString("en-GB", {month: "short", year: "numeric"}) }
function groupsFor(list) {
  const g = new Map(), add = (k, j) => { if (!g.has(k)) g.set(k, []); g.get(k).push(j) };
  if (mode === "map") { list.forEach(j => add(GRAND_TUNIS.includes(j.l) ? "Greater Tunis" : (GOV[j.l] ? j.l : "No city given"), j)); return [...g].sort((a, b) => (a[0] === "No city given") - (b[0] === "No city given") || b[1].length - a[1].length) }
  if (mode === "cat") { list.forEach(j => add(j.g, j)); return [...g].sort((a, b) => CI[a[0]] - CI[b[0]]) }
  if (mode === "all") return [["All offers", list.slice()]];
  list.slice().sort((a, b) => b.d.localeCompare(a.d)).forEach(j => add(dayLabel(j.d), j)); const days = [...g]; return sortBy.key === "d" && sortBy.dir > 0 ? days.reverse() : days;
}
let sortBy = {key: "d", dir: -1};
const CONTRACT = ["CDI", "CDD", "SIVP", "Stage", "Freelance"];
function salary(j) { if (!j.p) return null; const n = (j.p.replace(/\s/g, "").match(/\d+/g) || []).map(Number).filter(x => x > 100); if (!n.length) return null;
  const v = n.reduce((a, b) => a + b, 0) / n.length; return v > 30000 ? null : v }   // "99998 - 99999 TND" is a site placeholder, not a salary
const realPay = j => salary(j) === null ? "" : j.p;
function payText(j) {   // "Entre 500 DT et 1000 DT" and "949 - 1400 TND / Mois" both become "500 – 1 000 TND"
  if (salary(j) === null) return ""; const n = (j.p.replace(/(\d)\s+(?=\d{3}\b)/g, "$1").match(/\d+/g) || []).map(Number).filter(x => x > 100);
  const [a, b] = [Math.min(...n), Math.max(...n)]; return a === b || n.length < 2 ? `${a.toLocaleString("en-GB")} TND` : `${a.toLocaleString("en-GB")} – ${b.toLocaleString("en-GB")} TND` }
function cmp(a, b) {
  const k = sortBy.key, s = sortBy.dir;
  if (k === "p") { const x = salary(a), y = salary(b); if (x === null && y === null) return b.d.localeCompare(a.d); if (x === null) return 1; if (y === null) return -1; return (x - y) * s }   // no salary always last
  if (k === "k") { const x = CONTRACT.indexOf(a.k), y = CONTRACT.indexOf(b.k); if (x < 0 && y < 0) return 0; if (x < 0) return 1; if (y < 0) return -1; return (x - y) * s }
  if (k === "d") return a.d.localeCompare(b.d) * s || a.t.localeCompare(b.t, "fr");
  const x = k === "l" ? (a.l || "~") : a.t, y = k === "l" ? (b.l || "~") : b.t; return x.localeCompare(y, "fr", {sensitivity: "base"}) * s;
}
const SORT_SAY = {d: ["oldest first", "newest first"], p: ["lowest salary first", "highest salary first"], t: ["by job title, A to Z", "by job title, Z to A"], l: ["by city, A to Z", "by city, Z to A"], k: ["CDI first", "Freelance first"]};
const sortSay = () => SORT_SAY[sortBy.key][sortBy.dir > 0 ? 0 : 1];
function renderList() {
  const box = $("list"), vis = jobs.filter(visible);
  const head = document.createElement("div"); head.className = "lhead"; head.setAttribute("role", "row");
  head.appendChild(document.createElement("span"));
  [["t", "Job"], ["l", "City"], ["k", "Contract"], ["p", "Salary"], ["d", "Posted"]].forEach(([k, label]) => {
    const b = document.createElement("button"); b.className = "sort"; b.dataset.k = k; b.textContent = label;
    const on = sortBy.key === k; b.setAttribute("aria-sort", on ? (sortBy.dir > 0 ? "ascending" : "descending") : "none");
    const ic = document.createElementNS("http://www.w3.org/2000/svg", "svg"); ic.setAttribute("viewBox", "0 0 10 14"); ic.setAttribute("aria-hidden", "true");
    ic.innerHTML = '<path class="up" d="M2 5.5 5 2.5 8 5.5"/><path class="dn" d="M2 8.5 5 11.5 8 8.5"/>'; b.appendChild(ic);
    b.title = on ? "Reverse the order" : "Sort by " + label.toLowerCase(); head.appendChild(b) });
  const frag = [head];
  if (!vis.length) frag.push(Object.assign(document.createElement("p"), {className: "empty", textContent: "No offer matches. Remove a filter or change the search."}));
  for (const [name, list] of groupsFor(vis)) {
    list.sort(cmp);
    const sec = document.createElement("section"), gh = document.createElement("div"); gh.className = "ghead";
    if (mode === "cat") gh.appendChild(Object.assign(document.createElement("i"), {style: `background:${COLS[CI[name]]}`}));
    gh.appendChild(Object.assign(document.createElement("h3"), {textContent: mode === "cat" ? dn(name) : name[0].toUpperCase() + name.slice(1)}));
    gh.appendChild(Object.assign(document.createElement("span"), {className: "marker", textContent: list.length.toLocaleString("en-GB") + (list.length > 1 ? " offers" : " offer") + (mode === "all" ? ", " + sortSay() : "")}));
    sec.appendChild(gh);
    for (const j of list) {
      const r = document.createElement("div"); r.className = "row"; r.tabIndex = 0; r.job = j; j.row = r;
      r.innerHTML = `<span class="bul"></span><div class="t"><b></b><span></span></div><span class="v"></span><span class="k"></span><span class="p"></span><span class="d"></span>`;
      r.children[0].style.background = COLS[CI[j.g]];
      r.querySelector(".t b").textContent = j.t; r.querySelector(".t span").textContent = j.c;
      r.querySelector(".v").textContent = j.l || "Tunisia"; r.querySelector(".k").textContent = j.k || "";
      const p = r.querySelector(".p"), pay = payText(j); p.textContent = pay || "Not disclosed"; if (!pay) p.classList.add("none");
      r.querySelector(".d").textContent = rel(j.d);
      sec.appendChild(r);
    }
    frag.push(sec);
  }
  box.replaceChildren(...frag);
}
function bulletPos(j) { const b = j.row && j.row.firstElementChild; if (!b) return null; const r = b.getBoundingClientRect(), L = $("list").getBoundingClientRect();
  if (r.top < L.top + 40 || r.bottom > L.bottom) return null; return [r.left + r.width / 2, r.top + r.height / 2] }
function toList() {
  view = "list"; document.body.classList.add("listview"); setLabels(false); cv.style.pointerEvents = "none"; hover = null; $("tip").style.display = "none";
  renderList(); const L = $("list"); L.scrollTop = 0; L.classList.add("on"); L.classList.remove("settled");
  requestAnimationFrame(() => {
    let k = 0;
    for (const j of live()) {
      const p = bulletPos(j);
      if (p) flight(j, p[0], p[1], 120 + (k++) * 28, 900, .25);       // visible rows: the dot lands on the bullet, top to bottom
      else { flight(j, j.x + (Math.random() - .5) * 200, H + 40, Math.random() * 300, 800, .1); j.onland = () => { if (view === "list") j.hide = true } }
    }
    clearTimeout(toList.t); toList.t = setTimeout(() => { if (view !== "list") return; L.classList.add("settled"); live().forEach(j => j.hide = true) }, reduce ? 0 : 120 + k * 28 + 950);
  });
}
function toDots(target) {
  mode = target;
  const L = $("list");
  for (const j of live()) { j.hide = false; j.onland = null; const p = view === "list" ? bulletPos(j) : null;
    if (p) { j.x = p[0]; j.y = p[1] } else if (view === "list") { j.x = 400 + Math.random() * (W - 420); j.y = H + 30 } }
  L.classList.remove("on", "settled"); document.body.classList.remove("listview"); cv.style.pointerEvents = "";
  view = "dots"; morph(target);
}

/* ---------- controls ---------- */
function press(group, attr, val) { document.querySelectorAll(group + " button").forEach(b => b.setAttribute("aria-pressed", b.dataset[attr] === val)); moveKnob() }
function moveKnob() { const on = document.querySelector("#modes button[aria-pressed=true]"), k = document.querySelector("#modes .knob"); if (on && k) { k.style.left = on.offsetLeft + "px"; k.style.width = on.offsetWidth + "px" } }
$("modes").onclick = e => { const b = e.target.closest("button"); if (!b) return; const m = b.dataset.m; if (m === (view === "list" ? "all" : mode)) return; press("#modes", "m", m);
  if (m === "all") { mode = "all"; sortBy = {key: "d", dir: -1}; toList() }            // Tout: every offer as a list, newest first
  else if (view === "list") { mode = m; toDots(m) } else morph(m) };
$("themes").onclick = e => { const b = e.target.closest("button"); if (!b) return; const t = b.dataset.t; if (document.documentElement.dataset.theme === t) return;
  const apply = () => { document.documentElement.dataset.theme = t; localStorage.setItem("khedma-theme", t); press("#themes", "t", t); refreshColors(); draw(performance.now()) };
  document.startViewTransition && !reduce ? document.startViewTransition(apply) : apply() };
/* ---------- filters: every facet shows how many offers it would leave, given the other filters ---------- */
const F = {dom: new Set(), city: new Set(), con: new Set(), src: new Set(), days: null, pay: null, payOnly: false};
const PAY_MAX = 5000, PAY_STEP = 100;
const cityKey = j => GRAND_TUNIS.includes(j.l) ? "Greater Tunis" : (GOV[j.l] ? j.l : "No city given");
const conKey = j => CONTRACT.includes(j.k) ? j.k : "Not specified";
const age = j => Math.round((new Date(latest) - new Date(j.d)) / DAY);
const SRC = {keejob: "Keejob", tanitjobs: "Tanitjobs", farojob: "Farojob"};
const DAYS = [[0, "Today"], [2, "3 days"], [6, "7 days"], [29, "30 days"]];
function match(j, skip) {
  if (skip !== "dom" && F.dom.size && !F.dom.has(j.g)) return false;
  if (skip !== "city" && F.city.size && !F.city.has(cityKey(j))) return false;
  if (skip !== "con" && F.con.size && !F.con.has(conKey(j))) return false;
  if (skip !== "src" && F.src.size && !F.src.has(j.s)) return false;
  if (skip !== "days" && F.days !== null && age(j) > F.days) return false;
  if (skip !== "pay") { const s = salary(j);
    if (F.payOnly && s === null) return false;
    if (F.pay && s !== null && (s < F.pay[0] || (F.pay[1] < PAY_MAX && s > F.pay[1]))) return false;
    if (F.pay && s === null && !F.payOnly) { /* offers without a salary stay unless "avec salaire" is on */ } }
  if (q && !j.n.includes(q)) return false;
  return true;
}
const visible = j => match(j, null);
const fmt = n => n.toLocaleString("en-GB");
function chip(label, count, on, data) {
  const b = document.createElement("button"); b.className = "fchip"; b.setAttribute("aria-pressed", on); Object.assign(b.dataset, data);
  b.append(Object.assign(document.createElement("span"), {textContent: label}), Object.assign(document.createElement("b"), {textContent: fmt(count)}));
  if (!count && !on) b.disabled = true; return b;
}
function section(id, title, summary, open) {
  const d = document.createElement("details"); d.className = "fsec"; d.id = "f-" + id; if (open) d.open = true;
  const s = document.createElement("summary"); s.append(Object.assign(document.createElement("span"), {textContent: title}), Object.assign(document.createElement("em"), {textContent: summary}));
  if (isSet[id] && isSet[id]()) { const r = document.createElement("button"); r.className = "sreset"; r.textContent = "Clear"; r.title = "Clear this filter"; r.dataset.reset = id; s.appendChild(r) }
  d.appendChild(s); const body = document.createElement("div"); body.className = "fbody"; d.appendChild(body); return [d, body];
}
let openState = {dom: true, pay: true};
function filtersUpdate(keepPay) {
  const all = jobs, box = $("filters");
  box.querySelectorAll("details").forEach(d => openState[d.id.slice(2)] = d.open);
  const count = (skip, pred) => all.reduce((n, j) => n + (pred(j) && match(j, skip) ? 1 : 0), 0);
  const parts = [];
  // Domaine: one line per domain with a bar showing its share
  { const [d, b] = section("dom", "Field", F.dom.size ? `${F.dom.size} selected` : "All", openState.dom);
    const counts = NAMES.map(n => count("dom", j => j.g === n)), max = Math.max(1, ...counts);
    NAMES.forEach((n, i) => { const r = document.createElement("button"); r.className = "drow"; r.dataset.dom = n; r.setAttribute("aria-pressed", F.dom.has(n));
      if (F.dom.size && !F.dom.has(n)) r.classList.add("dim");
      r.innerHTML = `<i></i><span></span><b></b><u><s></s></u>`; r.querySelector("i").style.background = COLS[i]; r.querySelector("span").textContent = dn(n); r.querySelector("b").textContent = fmt(counts[i]);
      const bar = r.querySelector("s"); bar.style.width = (counts[i] / max * 100) + "%"; bar.style.background = COLS[i]; b.appendChild(r) });
    parts.push(d) }
  // Salaire: the slider track is a histogram made of dots, one dot for every few offers
  { const pays = all.filter(j => match(j, "pay")).map(salary).filter(s => s !== null);
    const lo = F.pay ? F.pay[0] : 0, hi = F.pay ? F.pay[1] : PAY_MAX;
    const sum = F.pay || F.payOnly ? `${fmt(lo)} – ${hi >= PAY_MAX ? fmt(PAY_MAX) + "+" : fmt(hi)} TND` : "All";
    const [d, b] = section("pay", "Monthly salary", sum, openState.pay);
    const BINS = 25, bins = new Array(BINS).fill(0); pays.forEach(s => bins[Math.min(BINS - 1, Math.floor(s / PAY_MAX * BINS))]++);
    const per = Math.max(1, Math.ceil(Math.max(...bins) / 9));
    const hist = document.createElement("div"); hist.className = "hist";
    bins.forEach((c, i) => { const col = document.createElement("div"); const from = i / BINS * PAY_MAX, to = (i + 1) / BINS * PAY_MAX;
      if (to <= lo || (from >= hi && hi < PAY_MAX)) col.className = "out";
      for (let k = 0; k < Math.ceil(c / per); k++) col.appendChild(document.createElement("i")); hist.appendChild(col) });
    const rng = document.createElement("div"); rng.className = "range";
    rng.innerHTML = `<input type="range" min="0" max="${PAY_MAX}" step="${PAY_STEP}" aria-label="Minimum salary"><input type="range" min="0" max="${PAY_MAX}" step="${PAY_STEP}" aria-label="Maximum salary">`;
    const [a, z] = rng.querySelectorAll("input"); a.value = lo; z.value = hi; rng.style.setProperty("--lo", lo / PAY_MAX); rng.style.setProperty("--hi", hi / PAY_MAX);
    const vals = document.createElement("div"); vals.className = "pvals";
    vals.append(Object.assign(document.createElement("b"), {textContent: fmt(lo) + " TND"}), Object.assign(document.createElement("span"), {className: "marker", textContent: `1 dot = ${per} offer${per > 1 ? "s" : ""}`}), Object.assign(document.createElement("b"), {textContent: hi >= PAY_MAX ? fmt(PAY_MAX) + "+ TND" : fmt(hi) + " TND"}));
    const only = document.createElement("label"); only.className = "only";
    only.innerHTML = `<input type="checkbox"> <span>Only offers that show a salary</span> <b></b>`;
    only.querySelector("input").checked = F.payOnly; only.querySelector("b").textContent = fmt(pays.length);
    const set = () => { let x = +a.value, y = +z.value; rng.style.setProperty("--lo", Math.min(x, y) / PAY_MAX); rng.style.setProperty("--hi", Math.max(x, y) / PAY_MAX); if (x > y) [x, y] = [y, x]; F.pay = (x === 0 && y >= PAY_MAX) ? null : [x, y]; filtersChanged(true) };
    a.oninput = set; z.oninput = set; only.querySelector("input").onchange = e => { F.payOnly = e.target.checked; filtersChanged() };
    b.append(vals, hist, rng, only); parts.push(d) }
  // Ville
  { const keys = [...new Set(all.map(cityKey))]; const counts = Object.fromEntries(keys.map(k => [k, count("city", j => cityKey(j) === k)]));
    keys.sort((x, y) => (x === "No city given") - (y === "No city given") || counts[y] - counts[x]);
    const [d, b] = section("city", "City", F.city.size ? [...F.city].join(", ") : "All", openState.city);
    const wrap = document.createElement("div"); wrap.className = "chips"; keys.forEach(k => wrap.appendChild(chip(k, counts[k], F.city.has(k), {city: k}))); b.appendChild(wrap); parts.push(d) }
  // Contrat
  { const keys = CONTRACT.concat(["Not specified"]);
    const [d, b] = section("con", "Contract", F.con.size ? [...F.con].join(", ") : "All", openState.con);
    const wrap = document.createElement("div"); wrap.className = "chips"; keys.forEach(k => wrap.appendChild(chip(k, count("con", j => conKey(j) === k), F.con.has(k), {con: k}))); b.appendChild(wrap); parts.push(d) }
  // Publiée
  { const [d, b] = section("days", "Posted", F.days === null ? "Any time" : DAYS.find(x => x[0] === F.days)[1], openState.days);
    const wrap = document.createElement("div"); wrap.className = "chips";
    DAYS.forEach(([n, label]) => wrap.appendChild(chip(label === "Today" ? label : "Last " + label, count("days", j => age(j) <= n), F.days === n, {days: n})));
    wrap.appendChild(chip("Any time", count("days", () => true), F.days === null, {days: "all"})); b.appendChild(wrap); parts.push(d) }
  // Source
  { const [d, b] = section("src", "Source site", F.src.size ? [...F.src].map(s => SRC[s]).join(", ") : "All three", openState.src);
    const wrap = document.createElement("div"); wrap.className = "chips"; Object.entries(SRC).forEach(([k, label]) => wrap.appendChild(chip(label, count("src", j => j.s === k), F.src.has(k), {src: k}))); b.appendChild(wrap); parts.push(d) }
  if (keepPay) {   // while a handle is being dragged, keep the slider itself and refresh only its histogram and values
    const oldPay = $("f-pay"), fresh = parts.find(p => p.id === "f-pay");
    if (oldPay) { oldPay.querySelector(".hist").replaceWith(fresh.querySelector(".hist")); oldPay.querySelector(".pvals").replaceWith(fresh.querySelector(".pvals"));
      oldPay.querySelector("summary em").textContent = fresh.querySelector("summary em").textContent; oldPay.querySelector(".only b").textContent = fresh.querySelector(".only b").textContent; parts[parts.indexOf(fresh)] = oldPay }
  }
  const scroll = box.scrollTop; box.replaceChildren(...parts); box.scrollTop = scroll;
  activeChips();
}
function activeChips() {
  const A = $("active"), list = [];
  const add = (label, undo) => { const b = document.createElement("button"); b.className = "achip"; b.textContent = label; b.title = "Remove this filter"; b.onclick = () => { undo(); filtersChanged() }; list.push(b) };
  if (q) add(`« ${$("q").value.trim()} »`, () => { $("q").value = ""; q = "" });
  F.dom.forEach(v => add(dn(v), () => F.dom.delete(v))); F.city.forEach(v => add(v, () => F.city.delete(v))); F.con.forEach(v => add(v, () => F.con.delete(v)));
  if (F.pay) add(`${fmt(F.pay[0])} – ${F.pay[1] >= PAY_MAX ? fmt(PAY_MAX) + "+" : fmt(F.pay[1])} TND`, () => F.pay = null);
  if (F.payOnly) add("With salary", () => F.payOnly = false);
  if (F.days !== null) add(DAYS.find(x => x[0] === F.days)[1], () => F.days = null);
  F.src.forEach(v => add(SRC[v], () => F.src.delete(v)));
  A.replaceChildren(...list); $("reset").disabled = !list.length;
}
const CLEAR = {dom: () => F.dom.clear(), pay: () => { F.pay = null; F.payOnly = false }, city: () => F.city.clear(), con: () => F.con.clear(), days: () => F.days = null, src: () => F.src.clear()};
const isSet = {dom: () => F.dom.size, pay: () => F.pay || F.payOnly, city: () => F.city.size, con: () => F.con.size, days: () => F.days !== null, src: () => F.src.size};
$("reset").onclick = () => { Object.values(CLEAR).forEach(f => f()); $("q").value = ""; q = ""; filtersChanged() };
let ft;
function filtersChanged(fromSlider) {
  // the slider keeps its DOM while it is being dragged; everything else redraws at once
  clearTimeout(ft); ft = setTimeout(() => { filtersUpdate(fromSlider); if (view === "list") { renderList(); $("list").classList.add("settled") } }, fromSlider ? 90 : 0);
}
$("filters").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return; const d = b.dataset;
  if (d.reset) { e.preventDefault(); CLEAR[d.reset](); filtersChanged(); return }
  const flip = (set, v) => set.has(v) ? set.delete(v) : set.add(v);
  if (d.dom) flip(F.dom, d.dom); else if (d.city) flip(F.city, d.city); else if (d.con) flip(F.con, d.con); else if (d.src) flip(F.src, d.src);
  else if (d.days !== undefined) F.days = d.days === "all" ? null : +d.days; else return;
  filtersChanged();
});
let qt; $("q").oninput = e => { q = nrm(e.target.value.trim()); clearTimeout(qt); qt = setTimeout(() => filtersChanged(), 140) };
function nearest(x, y) { let best = null, bd = 100; for (const j of live()) { if (j.a < .5 || j.hide) continue; const d = (j.x - x) ** 2 + (j.y - y) ** 2; if (d < bd) { bd = d; best = j } } return best }
cv.addEventListener("mousemove", e => { mouse.x = e.clientX; mouse.y = e.clientY; hover = nearest(e.clientX, e.clientY); const tip = $("tip");
  if (hover) { tip.style.display = "block"; tip.style.left = Math.min(W - 300, e.clientX + 16) + "px"; tip.style.top = (e.clientY + 18) + "px"; tip.replaceChildren(Object.assign(document.createElement("b"), {textContent: hover.t}), document.createTextNode(`${hover.c}, ${hover.l || "Tunisia"}`)); cv.style.cursor = "pointer" }
  else { tip.style.display = "none"; cv.style.cursor = "default" } });
cv.addEventListener("mouseleave", () => { mouse.x = mouse.y = -999; hover = null; $("tip").style.display = "none" });
cv.addEventListener("click", () => hover && openSheet(hover));
$("list").addEventListener("click", e => {
  const s = e.target.closest(".sort");
  if (s) { const k = s.dataset.k; sortBy = sortBy.key === k ? {key: k, dir: -sortBy.dir} : {key: k, dir: k === "d" || k === "p" ? -1 : 1};
    const L = $("list"), top = L.scrollTop; renderList(); L.classList.add("settled"); L.scrollTop = Math.min(top, 0); L.querySelector(`.sort[data-k="${k}"]`).focus(); return }
  const r = e.target.closest(".row"); if (r) openSheet(r.job) });
$("list").addEventListener("keydown", e => { const r = e.target.closest(".row"); if (r && e.key === "Enter") openSheet(r.job) });
/* the ad, laid out: the scraped text is one long line, so headings ("Missions :", "Profil recherché :") and bullets are found again */
const HEAD = /((?:Description(?: du poste)?|Le poste|Poste|Offre d[’']emploi|(?:Vos |Votre )?(?:principales? )?missions?(?: principales?)?|Responsabilités|Tâches(?: principales)?|Activités principales|Résultats? attendus?|Profils? recherchés?|Votre profil|Profil|Compétences(?: requises| techniques)?|Qualités(?: personnelles| requises)?|Qualifications(?: requises)?|Exigences(?: de l[’']emploi)?|Atouts|Formation|Diplômes?(?: demandés?)?|Niveau d[’']études?|Expérience(?: professionnelle| exigée)?|Langues|Avantages|Primes|Nous (?:vous )?(?:offrons|garantissons)|Ce que nous offrons|Conditions(?: offertes)?|Rémunération|Salaire|Type de contrat|Contrat|Horaires|Lieu(?: de travail)?|Nombre de postes|Postes à pourvoir|Entreprise|Comment postuler|Pour postuler|Candidature|About (?:us|the role)|Responsibilities|Requirements|Qualifications|What we offer|Benefits)\s*:)/gi;
function renderAd(j) {
  const box = $("sX"), clip = $("clip"), text = (j.D || j.desc || "").replace(/\s+/g, " ").trim();
  box.replaceChildren();
  if (!text) { box.appendChild(Object.assign(document.createElement("p"), {className: "none", textContent: "No description was scraped for this offer."})); $("sMore").hidden = true; clip.classList.remove("folded"); return }
  const parts = text.split(HEAD); let para = null;
  const addText = t => t.split(/\s(?=[-•●▪➢✓*]\s)|\s(?=\d\)\s)/).forEach((line, i) => { line = line.trim(); if (!line) return;
    if (i > 0 || /^[-•●▪➢✓*]\s/.test(line)) { const li = document.createElement("p"); li.className = "li"; li.textContent = line.replace(/^[-•●▪➢✓*]\s*/, ""); box.appendChild(li); para = null }
    else { const sent = line.match(/[^.!?]+(?:[.!?]+(?=\s+[A-ZÀ-ÖØ-Þ«"(]|$)|$)/g) || [line];   // long runs of text: a new paragraph every three sentences
      for (let k = 0; k < sent.length; k += 3) { para = document.createElement("p"); para.textContent = sent.slice(k, k + 3).join("").trim(); if (para.textContent) box.appendChild(para) } } });
  parts.forEach(p => { if (!p.trim()) return; if (HEAD.test(p)) { HEAD.lastIndex = 0; const h = p.replace(/\s*:$/, ""); box.appendChild(Object.assign(document.createElement("h4"), {textContent: h === h.toUpperCase() ? h[0] + h.slice(1).toLowerCase() : h[0].toUpperCase() + h.slice(1)})) } else { HEAD.lastIndex = 0; addText(p) } });
  const words = text.split(" ").length, mins = Math.max(1, Math.round(words / 200));
  const more = $("sMore"); more.dataset.read = `${mins} min read`;
  clip.classList.add("folded"); clip.style.height = "";
  requestAnimationFrame(() => { const long = box.scrollHeight > 260; more.hidden = !long; clip.classList.toggle("folded", long); setMore(false) });
}
function setMore(open) { const m = $("sMore"); m.setAttribute("aria-expanded", open); m.textContent = open ? "Fold the ad" : `Unfold the full ad · ${m.dataset.read}` }
$("sMore").onclick = () => {
  const clip = $("clip"), open = clip.classList.contains("folded"), from = clip.offsetHeight;
  clip.classList.toggle("folded", !open); const to = clip.offsetHeight; setMore(open);
  if (!reduce) clip.animate([{height: from + "px"}, {height: to + "px"}], {duration: Math.min(700, 260 + Math.abs(to - from) * .35), easing: "cubic-bezier(.32,.72,0,1)"});
  if (!open) clip.scrollIntoView({block: "nearest", behavior: reduce ? "auto" : "smooth"});
};
function openSheet(j) {
  $("sCat").replaceChildren(Object.assign(document.createElement("i"), {style: `background:${COLS[CI[j.g]]}`}), document.createTextNode(dn(j.g)));
  const sure = Math.round((j.conf || 0) * 100), sc = $("sConf"); sc.hidden = !sure; sc.textContent = sure ? `Model: ${sure}% sure` : "";
  $("sT").textContent = j.t; $("sC").textContent = j.c; $("sL").textContent = j.l || "City not given";
  const pay = payText(j); $("sK").textContent = j.k || "Not specified"; $("sP").textContent = pay || "Not disclosed";
  $("sK").classList.toggle("none", !j.k); $("sP").classList.toggle("none", !pay);
  $("sD").textContent = rel(j.d); $("sD").title = new Date(j.d).toLocaleDateString("en-GB", {day: "numeric", month: "long", year: "numeric"});
  const site = SRC[j.s] || j.s; $("sS").textContent = site;
  renderAd(j);
  $("sU").textContent = `Read the full ad on ${site}`; $("sU").href = safeUrl(j.u);
  // three other offers of the same domain, same city first
  const same = jobs.filter(o => o !== j && o.g === j.g).sort((a, b) => (b.l === j.l) - (a.l === j.l) || b.d.localeCompare(a.d)).slice(0, 3);
  $("sSameL").replaceChildren(...same.map((o, k) => { const b = document.createElement("button"); b.className = "icard"; b.style.setProperty("--c", COLS[CI[o.g]]); b.style.setProperty("--r", [-1.6, .9, -.5][k] + "deg");
    b.append(Object.assign(document.createElement("b"), {textContent: o.t}), Object.assign(document.createElement("span"), {textContent: o.c}), Object.assign(document.createElement("small"), {textContent: `${o.l || "Tunisia"}, ${rel(o.d)}`})); b.onclick = () => openSheet(o); return b }));
  $("sSame").hidden = !same.length;
  const S = $("sheet"); S.scrollTop = 0; S.classList.add("on"); $("sx").focus();
}
$("sx").onclick = () => $("sheet").classList.remove("on");
addEventListener("keydown", e => { if (e.key === "Escape") $("sheet").classList.remove("on") });

/* ---------- the desk ---------- */
const sleep = ms => new Promise(r => setTimeout(r, reduce ? 0 : ms));
function meterInit() { $("meter").replaceChildren(...NAMES.map((n, i) => Object.assign(document.createElement("i"), {style: `background:${COLS[i]}`, title: n}))) }
// the model's real answer for this offer, in NAMES order. Offers without the 9 probabilities (the replayed ones) get their
// real top confidence on their field, the rest spread evenly over the other fields
function probsOf(j) {
  if (j.probs && typeof j.probs === "object") { const p = NAMES.map(n => +j.probs[n] || 0); if (p.some(v => v > 0)) return p }
  const top = j.conf > 0 ? j.conf : 1, p = NAMES.map(() => (1 - top) / (NAMES.length - 1)); p[CI[j.g]] = top; return p;
}
async function desk(j) {
  layoutAll();   // give the newcomer its place in every grouping
  const st = $("strip"); st.classList.remove("waiting"); $("stamp").className = "stamp"; $("stamp").textContent = "";
  $("gT").textContent = j.t; $("gSrc").textContent = `${SRC[j.s] || j.s}, ${j.l || "Tunisia"}`;
  const words = (j.desc || j.t).split(/(\s+)/).slice(0, 60), txt = $("gX"); txt.replaceChildren();
  const target = probsOf(j), score = NAMES.map(() => 1 / NAMES.length), n = words.filter(w => w.trim()).length || 1;
  const show = (label = true) => { const tot = score.reduce((a, b) => a + b, 0) || 1; [...$("meter").children].forEach((m, i) => m.style.flexGrow = score[i] / tot);
    if (!label) { $("mWin").textContent = "The model reads the offer"; $("mPct").textContent = ""; return }   // nothing read yet: no winner to name
    const top = score.indexOf(Math.max(...score)); $("mWin").textContent = dn(NAMES[top]); $("mPct").textContent = Math.round(score[top] * 100) + " %" };
  const ease = t => NAMES.forEach((_, i) => score[i] = (1 - t) / NAMES.length + t * target[i]);   // uniform at 0, the model's answer at 1
  show(false); await sleep(300);
  for (let i = 0, k = 0; i < words.length; i++) {
    const s = document.createElement("span"); s.textContent = words[i]; txt.appendChild(s); while (txt.scrollWidth > txt.clientWidth && txt.childNodes.length > 1) txt.firstChild.remove();   // a ticker: the oldest words leave on the left
    if (words[i].trim()) { k++; ease(1 - (1 - k / n) ** 2); show(); await sleep(55) }
  }
  ease(1); show();
  $("stamp").textContent = dn(j.g); void $("stamp").offsetWidth; $("stamp").className = "stamp down"; await sleep(750);
  const r = $("stamp").getBoundingClientRect(); j.x = r.left + r.width / 2; j.y = r.top + r.height / 2; j.a = 1; j.live = true; j.fresh = true; j.side = -1; j.hide = false;
  let tx, ty;
  if (view === "list") { const L = $("list").getBoundingClientRect(); tx = L.left + 33; ty = L.top + 90 } else [tx, ty] = posOf(j, mode);
  flight(j, tx, ty, 0, 1400, .35); j.f.ease = "back"; setTimeout(() => j.fresh = false, reduce ? 0 : 650);
  j.onland = () => { jobs.unshift(j); const at = incoming.indexOf(j); if (at >= 0) incoming.splice(at, 1); filtersUpdate(); toast(`New offer: ${j.t}, ${j.l || "Tunisia"}`); idle();
    if (view === "list") { j.hide = true; renderList(); $("list").classList.add("settled"); j.row && j.row.classList.add("new") }
    else settle(j) };
  await sleep(1600); st.classList.add("waiting");
}
// after a newcomer lands, the few dots whose place moved (its group grew by one) slide over, and the counts are redrawn
function settle(skip) {
  for (const o of live()) { if (o === skip || o.f || o.hide) continue; const [x, y] = posOf(o, mode);
    if (Math.abs(o.x - x) + Math.abs(o.y - y) > .5) { if (reduce) { o.x = x; o.y = y } else flight(o, x, y, Math.random() * 200, 700, .15) } }
  if (labelsOn) setLabels(true);
}
function toast(msg) { if (!PREF.notif) return; const t = $("toast"); t.textContent = msg; t.classList.add("on"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("on"), 3200) }
let busy = false, reading = null, lastDesk = 0;   // reading: the offer at the desk right now (not counted as waiting)
const REPLAY_GAP = 6000;   // the held-back offers come through one every 6 s; real arrivals go first, without waiting
async function deskNext() {
  if (busy) return;
  const j = incoming.find(x => !x.live && !x.replay) || (Date.now() - lastDesk > REPLAY_GAP ? incoming.find(x => !x.live) : null);
  if (!j) return; busy = true; reading = j; idle();
  try { await desk(j) }
  catch (e) {   // one bad offer must not block the queue: drop it (it shows on the next reload if it is valid)
    console.warn(`Khedma: offer ${j.i} could not go through the desk, skipped`, e);
    const at = incoming.indexOf(j); if (at >= 0) incoming.splice(at, 1); j.live = false; j.onland = null; j.f = null; $("strip").classList.add("waiting");
  }
  finally { busy = false; reading = null; lastDesk = Date.now(); idle() }
}
// one offer at a time, only while the page is in view and no offer is open
function deskLoop() { setInterval(() => { if (!document.hidden && !$("sheet").classList.contains("on")) deskNext() }, 1500) }

/* ---------- live data: the server's status and the offers that arrived since this page loaded ---------- */
let status = null, lastSeq = null, failing = false, polling = false;
const ids = new Set();
class NetError extends Error {}   // the server could not be reached or answered badly; anything else is a bug in this page
const getJSON = url => fetch(url, {cache: "no-store"}).catch(e => { throw new NetError(`${url}: ${e.message}`) })
  .then(r => { if (!r.ok) throw new NetError(`${url}: HTTP ${r.status}`); return r.json().catch(e => { throw new NetError(`${url}: ${e.message}`) }) });
function unreachable(e) { if (!(e instanceof NetError)) throw e; if (!failing) console.warn("Khedma: server unreachable", e.message); failing = true; idle() }
function prep(j) {   // API record -> page object. "x" (excerpt) and "f" (confidence) would clash with the dot's position and flight
  j.desc = j.x; delete j.x; j.conf = +j.f || 0; j.f = null; if (!Object.hasOwn(CI, j.g)) j.g = "Autre";
  j.n = nrm(j.t + " " + j.c + " " + j.l + " " + (j.k || "")); j.a = 1; j.side = Math.random() < .5 ? 1 : -1; ids.add(j.i); return j;
}
async function poll() {
  if (polling) return; polling = true;
  try {
    const s = await getJSON("/api/status");
    if (lastSeq === null) lastSeq = s.seq;            // arrivals logged before this page loaded are already in /api/jobs
    else if (s.seq < lastSeq) lastSeq = 0;            // the log was restarted: take everything it holds now
    if (s.seq > lastSeq) {
      const a = await getJSON(`/api/arrivals?after=${lastSeq}`);
      for (const it of a.items) if (!ids.has(it.i)) incoming.push(prep(it));
      lastSeq = a.seq;
    }
    status = s; failing = false;
  } catch (e) { try { unreachable(e) } catch (bug) { console.error("Khedma: poll failed", bug) } }
  polling = false; idle();
}
const hhmm = iso => new Date(iso).toLocaleTimeString("en-GB", {hour: "2-digit", minute: "2-digit"});
function ago(iso) { const m = Math.floor((Date.now() - new Date(iso)) / 6e4); return !iso || isNaN(m) ? "" : m < 1 ? "just now" : m < 90 ? `${m} min ago` : `${Math.round(m / 60)} h ago` }
function idle() {
  const el = $("upd"), wait = incoming.filter(x => !x.live && x !== reading).length, s = status;
  let t = "", full = "";
  if (failing) t = "Server unreachable";
  else if (!s) t = "";
  else if (s.running) t = "Checking the three sites…";
  else if (s.last && !s.last.ok) { const err = String(s.last.error || "unknown error"); full = err;
    t = `Last check failed: ${err.length > 40 ? err.slice(0, 39) + "…" : err}` + (s.next_at ? ` · retrying at ${hhmm(s.next_at)}` : "") }
  else if (s.last) { const when = ago(s.last.finished_at), warn = Array.isArray(s.last.warnings) ? s.last.warnings.map(String) : [];
    const down = [...new Set(warn.map(w => w.split(":")[0].trim()).filter(Boolean))];   // "farojob: HTTP 403" -> farojob
    t = (when ? `Last check ${when}` : "Live updates on") + (down.length ? ` · ${down.join(", ")} unreachable` : "") + (s.next_at ? ` · next at ${hhmm(s.next_at)}` : "");
    if (warn.length) full = t + "\n" + warn.join("\n") }
  else if (!s.refresh) t = "Live updates off";
  else if (s.next_at) t = `First check at ${hhmm(s.next_at)}`;
  if (wait) t = `${wait} waiting` + (failing ? " · server unreachable" : s && s.running ? " · checking…" : "");   // keep it short while offers queue
  el.textContent = t; el.title = full || t;   // one line, cut with an ellipsis: hover shows it all
}
/* preferences: new-offer notices on/off, desk band shown/hidden (remembered) */
const PREF = Object.assign({notif: true, desk: true}, JSON.parse(localStorage.getItem("khedma-pref") || "{}"));
function applyPref(animate) {
  localStorage.setItem("khedma-pref", JSON.stringify(PREF));
  const n = $("tNotif"), d = $("tDesk");
  n.setAttribute("aria-pressed", PREF.notif); n.title = PREF.notif ? "Notifications on (click to mute)" : "Notifications muted (click to turn on)";
  d.setAttribute("aria-pressed", PREF.desk); d.title = PREF.desk ? "Hide the bottom desk" : "Show the bottom desk";
  if (!PREF.notif) $("toast").classList.remove("on");
  document.body.classList.toggle("nodesk", !PREF.desk);
  if (animate && jobs.length) { layoutAll(); if (view === "dots") morph(mode); else { renderList(); $("list").classList.add("settled") } }
}
$("tNotif").onclick = () => { PREF.notif = !PREF.notif; applyPref(false) };
$("tDesk").onclick = () => { PREF.desk = !PREF.desk; applyPref(true) };
applyPref(false);

/* ---------- boot ---------- */
const saved = localStorage.getItem("khedma-theme"); if (saved) document.documentElement.dataset.theme = saved;
press("#themes", "t", document.documentElement.dataset.theme || "encre");
const API = { get jobs() { return jobs }, get W() { return W }, get H() { return H }, get cell() { return cell }, get ghosts() { return ghosts }, set ghosts(v) { ghosts = v }, posOf, flight, snapTo, COLS, CI, NAMES, set introActive(v) { introActive = v } };
// the status is read before the offers, so an offer that arrives in between is fetched as an arrival (and skipped, being known).
// If the server is not there yet, try again every 20 s; a real error in this page is reported, not retried.
async function boot() {
  let s, d;
  try { s = await getJSON("/api/status"); d = (await getJSON("/api/jobs")).jobs }
  catch (e) { unreachable(e); setTimeout(() => boot().catch(bug => console.error("Khedma: boot failed", bug)), 20000); return }
  status = s; lastSeq = s.seq; failing = false;
  init(d);
}
function init(d) {
  d.forEach(prep);
  d.sort((a, b) => b.d.localeCompare(a.d));
  const now = new Date(), today = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  latest = d.length && d[0].d > today ? d[0].d : today;   // "today" is the reference for ages and the When view
  incoming = d.splice(0, 24).reverse(); incoming.forEach(j => j.replay = true);   // the 24 newest come back through the desk, oldest first
  jobs = d;
  resize(); filtersUpdate(); meterInit(); moveKnob(); $("strip").classList.add("waiting"); idle();
  requestAnimationFrame(loop);
  setInterval(poll, 20000); setInterval(idle, 30000);
  const go = () => { introActive = false; setLabels(true); deskLoop() };
  const intro = window.KHEDMA_INTROS && window.KHEDMA_INTROS.mot;
  if (intro && !reduce && !new URLSearchParams(location.search).has("nointro")) { introActive = true; setLabels(false); intro(API).then(go) }
  else { $("intro").remove(); document.body.classList.remove("intro"); snapTo("map"); go() }
  $("replay").onclick = () => location.reload();
}
boot().catch(e => console.error("Khedma: boot failed", e));
addEventListener("resize", () => { clearTimeout(resize.t); resize.t = setTimeout(() => { resize(); moveKnob(); if (view === "list") { renderList(); $("list").classList.add("settled") } }, 150) });
})();
