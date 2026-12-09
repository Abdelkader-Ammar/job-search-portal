/* Three opening sequences. Each one ends by handing every dot to its place on the map,
   so the intro is the site's first real transition, not a splash screen in front of it. */
(() => {
const SLOW = +new URLSearchParams(location.search).get("slow") || 1;   // ?slow=4 plays the intro four times slower, for checking
const wait = ms => new Promise(r => setTimeout(r, ms * SLOW));
const $ = id => document.getElementById(id);
function el(tag, cls, text, parent) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; (parent || $("intro")).appendChild(e); return e }
function shake(px = 8) { document.body.animate([{transform: "translate(0,0)"}, {transform: `translate(${px}px,${-px / 2}px)`}, {transform: `translate(${-px}px,${px / 2}px)`}, {transform: `translate(${px / 2}px,${px / 3}px)`}, {transform: "translate(0,0)"}], {duration: 260, easing: "ease-out"}) }
function count(node, to, ms) { return new Promise(res => { const t0 = performance.now(); const tick = now => { const p = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - p, 3); node.textContent = Math.round(to * e).toLocaleString("en-GB"); p < 1 ? requestAnimationFrame(tick) : res() }; requestAnimationFrame(tick) }) }
function skippable(api, run) {
  // the skip link (or any key) jumps straight to the finished page
  return new Promise(resolve => {
    let done = false; const finish = () => { if (done) return; done = true; window.KHEDMA.landAlpha = 1; api.jobs.forEach(j => { j.fresh = false; j.hide = false; j.ink = false; j.onland = null; j.f = null }); api.ghosts = []; api.snapTo("map"); $("intro").remove(); document.body.classList.remove("intro"); skip.remove(); resolve() };
    const skip = el("button", "skip", "Skip the intro", document.body); skip.onclick = finish;
    addEventListener("keydown", finish, {once: true});
    run(() => done).then(() => { if (!done) { done = true; skip.remove(); $("intro").classList.add("done"); setTimeout(() => $("intro") && $("intro").remove(), 900); resolve() } });
  });
}
function toMap(api, wave = "north") {
  const H = api.H;
  for (const j of api.jobs) { const [tx, ty] = api.posOf(j, "map"); const delay = wave === "north" ? (ty / H) * 650 + Math.random() * 260 : Math.random() * 600; api.flight(j, tx, ty, delay, 1200 + Math.random() * 400, .28) }
}
function revealUI() { document.body.classList.remove("intro") }

/* 1. TITRES: real job titles flash up one by one, each collapses into a dot; then all 2,345 burst and settle into Tunisia. */
const titles = api => skippable(api, async gone => {
  const W = api.W, H = api.H, cx = W / 2, cy = H / 2, jobs = api.jobs;
  window.KHEDMA.landAlpha = 0;
  jobs.forEach(j => { j.x = cx; j.y = cy; j.hide = true; j.f = null });
  const box = el("div", "i-titles"), num = el("div", "i-num", "0", box), cap = el("div", "i-cap", "offres d'emploi relevées ce matin en Tunisie", box), line = el("div", "i-line", "", box);
  await wait(350);
  const pick = jobs.filter(j => j.t.length < 46).sort(() => Math.random() - .5);
  let shown = 0;
  for (let i = 0; i < 26 && !gone(); i++) {
    const j = pick[i], t = el("div", "i-t", j.t, line); t.style.color = api.COLS[api.CI[j.g]];
    const speed = i < 6 ? 260 : i < 14 ? 120 : 55;
    await wait(speed * .55);
    t.classList.add("go");                    // the title squeezes into a dot...
    j.hide = false;   // ...and the real dot for that offer appears in its place
    shown++; num.textContent = shown.toLocaleString("en-GB");
    setTimeout(() => t.remove(), 500); await wait(speed * .45);
  }
  if (gone()) return;
  // everything else arrives at once: a burst into a ring around the counter
  count(num, jobs.length, 1300);
  jobs.forEach((j, i) => { j.hide = false; const a = Math.random() * Math.PI * 2, r = 150 + Math.random() * Math.min(W, H) * .32; api.flight(j, cx + Math.cos(a) * r, cy + Math.sin(a) * r * .8, i / jobs.length * 700, 900, .5) });
  await wait(1500); if (gone()) return;
  box.classList.add("leave");
  const fade = performance.now(); const fl = now => { window.KHEDMA.landAlpha = Math.min(1, (now - fade) / 1100); if (window.KHEDMA.landAlpha < 1) requestAnimationFrame(fl) }; requestAnimationFrame(fl);
  toMap(api, "north"); await wait(900); revealUI(); await wait(1000);
});

/* 2. DÉCHIRURE: a handwritten note on a sheet of paper; the tape is pulled, the sheet tears in two and the offers rain onto the map behind it. */
const tear = api => skippable(api, async gone => {
  const W = api.W, H = api.H, jobs = api.jobs;
  jobs.forEach(j => { const [x] = api.posOf(j, "map"); j.x = x; j.y = -40 - Math.random() * 300; j.f = null; j.a = 1 });
  const L = el("div", "i-sheet left"), R = el("div", "i-sheet right");
  const note = el("div", "i-note", null, document.getElementById("intro"));
  const tape = el("div", "i-tape", null, document.getElementById("intro"));
  const lines = ["Bonjour.", "Ce matin, on a relevé", "#", "offres d'emploi en Tunisie.", "Elles sont triées, regardez."];
  for (const s of lines) {
    if (gone()) return;
    if (s === "#") { const n = el("div", "i-big", "0", note); await count(n, jobs.length, 900); continue }
    const p = el("p", "i-hand", "", note);
    for (const ch of s) { const c = document.createElement("span"); c.textContent = ch; c.style.transform = `rotate(${(Math.random() - .5) * 6}deg)`; p.appendChild(c); await wait(ch === " " ? 18 : 34) }
    await wait(160);
  }
  await wait(500); if (gone()) return;
  tape.classList.add("pull"); await wait(450);
  note.classList.add("fall"); L.classList.add("fall"); R.classList.add("fall"); await wait(250);
  // rain: north first, each dot lands with a small bounce
  for (const j of jobs) { const [tx, ty] = api.posOf(j, "map"); api.flight(j, tx, ty, (ty / H) * 900 + Math.random() * 500, 900 + Math.random() * 300, .04); j.f.ease = "back" }
  await wait(700); revealUI(); await wait(1300);
});

/* 3. CHAÎNE: the pipeline itself. Three site stickers slam in, offers stream into the model,
   the model stamps them and they burst out, coloured, onto the map. */
const pipeline = api => skippable(api, async gone => {
  const W = api.W, H = api.H, jobs = api.jobs;
  window.KHEDMA.landAlpha = 0;
  const box = $("intro");
  const srcs = [["keejob", "Keejob"], ["tanitjobs", "Tanitjobs"], ["farojob", "Farojob"]];
  const pos = {}; const machine = el("div", "i-machine", null, box);
  el("span", "marker", "le modèle lit chaque offre", machine); const mn = el("b", "", "0", machine); el("small", "", "offres lues", machine);
  const stamp = el("div", "i-stamp", "Trié", machine);
  jobs.forEach(j => { j.hide = true; j.f = null });
  for (let i = 0; i < 3 && !gone(); i++) {
    const [k, name] = srcs[i], n = jobs.filter(j => j.s === k).length;
    const t = el("div", "i-src", null, box); el("b", "", name, t); el("span", "", n.toLocaleString("en-GB") + " offres", t);
    const x = W * (.2 + i * .3), y = H * .2; t.style.left = x + "px"; t.style.top = y + "px"; t.style.setProperty("--r", (i - 1) * 4 + "deg");
    pos[k] = [x, y + 30]; requestAnimationFrame(() => t.classList.add("in")); await wait(230); shake(6); await wait(200);
  }
  machine.classList.add("in"); await wait(500); if (gone()) return;
  const mr = machine.getBoundingClientRect(), mx = mr.left + mr.width / 2, my = mr.top + mr.height / 2;
  // stream: every offer leaves its site and dives into the model card
  const order = jobs.slice().sort(() => Math.random() - .5); let read = 0;
  order.forEach((j, i) => { const [sx, sy] = pos[j.s] || [W / 2, 0]; j.x = sx + (Math.random() - .5) * 40; j.y = sy; j.hide = false; j.fresh = true;
    api.flight(j, mx + (Math.random() - .5) * 60, my + (Math.random() - .5) * 30, i / order.length * 1900, 650, .3); j.f.hidden = true;
    j.onland = () => { j.hide = true; read++ } });
  const tick = () => { mn.textContent = read.toLocaleString("en-GB"); if (read < jobs.length && !gone()) requestAnimationFrame(tick) }; tick();
  await wait(2700); if (gone()) return;
  mn.textContent = jobs.length.toLocaleString("en-GB");
  stamp.classList.add("down"); shake(12); await wait(450);
  box.querySelectorAll(".i-src").forEach(s => s.classList.add("out")); machine.classList.add("out");
  const fade = performance.now(); const fl = now => { window.KHEDMA.landAlpha = Math.min(1, (now - fade) / 900); if (window.KHEDMA.landAlpha < 1) requestAnimationFrame(fl) }; requestAnimationFrame(fl);
  for (const j of jobs) { j.x = mx; j.y = my; j.hide = false; j.onland = null; j.fresh = false; const [tx, ty] = api.posOf(j, "map"); api.flight(j, tx, ty, Math.random() * 500, 1100 + Math.random() * 500, (Math.random() - .5) * .9) }
  await wait(800); revealUI(); await wait(1100);
});


/* 4. LE MOT: the offers pour in from their three sites and write خدمة in ink, one dot per offer.
   The word turns into "Khedma" (Arabic read right to left lands on Latin read left to right), each dot
   takes its domain colour as it lands, then the letters break and fall north to south onto Tunisia. */
function sampleWord(text, font, W, H, cy, maxW, step, rtl) {
  // the word always has the same size and dot spacing, whatever the number of offers
  const c = document.createElement("canvas"); c.width = W; c.height = H; const g = c.getContext("2d", {willReadFrequently: true});
  g.font = font.replace("@", "300px"); const size = Math.min(300 * maxW / g.measureText(text).width, H * .34);
  g.font = font.replace("@", size + "px"); g.direction = rtl ? "rtl" : "ltr"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = "#000"; g.fillText(text, W / 2, cy);
  const px = g.getImageData(0, 0, W, H).data, pts = [];
  for (let y = 0, r = 0; y < H; y += step * .87, r++) for (let x = r % 2 ? step / 2 : 0; x < W; x += step) if (px[((y | 0) * W + (x | 0)) * 4 + 3] > 140) pts.push([x, y]);
  const ys = pts.map(p => p[1]); return {pts, top: Math.min(...ys), bottom: Math.max(...ys)};
}
const pad = (pts, n) => { const out = pts.slice(); while (out.length < n) { const p = pts[(Math.random() * pts.length) | 0]; out.push([p[0] + Math.random() * 1.6 - .8, p[1] + Math.random() * 1.6 - .8]) } return out };
const mot = api => skippable(api, async gone => {
  const {jobs, W, H} = api, n = Math.max(1, jobs.length), CFG = window.KHEDMA; CFG.landAlpha = 0;
  await Promise.race([Promise.all([document.fonts.load('700 120px "Noto Kufi Arabic"', "خدمة"), document.fonts.load('800 120px "Bricolage Grotesque"', "Khedma")]), wait(900)]);
  const cy = H * .42, step = Math.max(4.6, (api.cell || 5) * 1.05);
  const ar = sampleWord("خدمة", '700 @ "Noto Kufi Arabic"', W, H, cy, Math.min(W * .5, 640), step, true);
  const la = sampleWord("Khedma", '800 @ "Bricolage Grotesque"', W, H, cy, Math.min(W * .62, 820), step, false);
  // one slot per dot of the word. Real offers take the slots; if there are fewer offers than slots,
  // placeholder dots fill the rest for the animation only and melt into real dots when the word breaks.
  const P = Math.max(ar.pts.length, la.pts.length); ar.pts = pad(ar.pts, P); la.pts = pad(la.pts, P);
  const ghosts = []; for (let k = n; k < P; k++) { const o = jobs[k % n]; ghosts.push({g: o.g, s: o.s, l: "", d: o.d, t: "", c: "", n: "", a: 1, side: Math.random() < .5 ? 1 : -1, ghost: true}) }
  api.ghosts = ghosts;
  // reading order to reading order: the rightmost Arabic dot becomes the leftmost Latin dot
  const arOrd = ar.pts.slice().sort((a, b) => b[0] - a[0]), laOrd = la.pts.slice().sort((a, b) => a[0] - b[0]);
  const all = jobs.concat(ghosts), order = all.slice().sort(() => Math.random() - .5);
  const slot = i => i % P;   // more offers than slots: several offers share a slot
  // the three sites, each on its own edge
  const SRC = {keejob: ["Keejob", "left"], tanitjobs: ["Tanitjobs", "top"], farojob: ["Farojob", "right"]};
  const from = s => SRC[s] ? SRC[s][1] : "top";
  const tags = {}; Object.entries(SRC).forEach(([k, [name, side]]) => { const t = el("div", "i-src i-" + side); el("span", "", name, t); const b = el("b", "", "0", t); tags[k] = {t, b, total: jobs.filter(j => j.s === k).length} });
  order.forEach((j, i) => {
    const side = from(j.s), r = Math.random();
    j.x = side === "left" ? -30 : side === "right" ? W + 30 : W * (.2 + r * .6); j.y = side === "top" ? -30 : H * (.15 + r * .6);
    j.ink = true; j.fresh = false; j.a = 1; j.hide = false; j.wordI = i;
    const [tx, ty] = arOrd[slot(i)]; api.flight(j, tx, ty, Math.random() * 620, 680 + Math.random() * 260, .35); j.f.hidden = true;
  });
  requestAnimationFrame(() => Object.values(tags).forEach(x => { x.t.classList.add("on"); count(x.b, x.total, 900) }));
  const cap = el("div", "i-cap2"); cap.style.top = (ar.bottom + 26) + "px"; const capT = el("span", "marker", "khedma: “work”, in Tunisian", cap);
  await wait(1080); if (gone()) return;
  Object.values(tags).forEach(x => x.t.classList.remove("on"));
  cap.classList.add("on");
  await wait(520); if (gone()) return;
  // the word turns
  order.forEach((j, i) => { const [tx, ty] = laOrd[slot(i)]; api.flight(j, tx, ty, Math.random() * 120 + (slot(i) / P) * 260, 620, .55); j.onland = () => { j.ink = false } });
  cap.classList.remove("on");
  setTimeout(() => { if (gone()) return; cap.style.top = (la.bottom + 26) + "px"; capT.textContent = ""; const b = el("b", "", "0", capT); capT.append(" job offers, one dot each"); count(b, n, 700); cap.classList.add("on") }, 380);
  await wait(1250); if (gone()) return;
  // the letters break and fall onto the country, north first
  cap.classList.remove("on");
  for (const j of jobs) { j.ink = false; const [tx, ty] = api.posOf(j, "map"); api.flight(j, tx, ty, (ty / H) * 420 + Math.random() * 160, 900 + Math.random() * 260, .3) }
  for (const gh of ghosts) { const host = jobs[(Math.random() * n) | 0], [tx, ty] = api.posOf(host, "map"); gh.ink = false; api.flight(gh, tx, ty, (ty / H) * 420 + Math.random() * 160, 900 + Math.random() * 260, .3); gh.onland = () => { const i = ghosts.indexOf(gh); if (i >= 0) ghosts.splice(i, 1) } }
  const t0 = performance.now(); const fade = now => { const p = Math.min(1, (now - t0) / 800); CFG.landAlpha = p; if (p < 1 && !gone()) requestAnimationFrame(fade) }; requestAnimationFrame(fade);
  $("n").textContent = n.toLocaleString("en-GB"); setTimeout(revealUI, 380 * SLOW);
  await wait(1250); CFG.landAlpha = 1;
});
window.KHEDMA_INTROS = {titles, tear, pipeline, mot};
})();
