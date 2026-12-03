// The Phone Remote's core (quick job 173; the hub's states since issue #486): the hub's core (design.html → "The
// 3D core") with fewer rings, so it is light on a phone and small enough to leave room for the lists. The rings
// turn on the persona's gimbals (/web/core-gyro.js), drawn with perspective. The states are the hub's: listening
// lines the rings up flat (the 2D form) and the waveform follows the voice it hears; thinking turns them fast
// in 3D; speaking keeps a steady 3D turn, and only the waveform and the outer bar ring move with the voice
// (quick job 171). At the minimal look (or the phone's reduced motion) nothing moves by itself: the rings go
// flat to listen and back to their 3D pose for the other states in a short change, then stay still, with the
// still look of each state (quick job 154). If the phone draws fewer than 20 frames a second for 2 s, the core
// drops its glow and the far halves of its rings (level 1), then the next time it goes still (level 2).

import { Gyro } from "/web/core-gyro.js";

const TAU = Math.PI * 2;
const D = 420; // the eye's distance (the core is 264 across): the perspective, as on the hub
const NS = "http://www.w3.org/2000/svg";
const FLAT = [1, 0, 0, 0, 1, 0, 0, 0, 1];
const SLOW = 20; // frames a second: fewer for 2 s in a row, and the core takes the next lower level
const BARS = 72; // the outer bar ring's bars (the hub has 96)
// the state's spin, the scale of the inner rings, the breath (seconds; 0: none): the hub's STATE_MULT
const MULT = {
  idle: { m: 1, scale: 1, breathe: 5 },
  listening: { m: 0.5, scale: 0.9, breathe: 2 },
  thinking: { m: 5, scale: 1, breathe: 1.2 },
  speaking: { m: 1.4, scale: 1, breathe: 0 },
  offline: { m: 0, scale: 1, breathe: 0 },
};
// each ring: its own spin in its plane (degrees a second), and whether the state's scale draws it in
const SPIN = { bars: 0, ticks: 360 / 70, merid: 0, seg: -360 / 40, arcs: 360 / 25, thin: -360 / 55 };
const SCALED = new Set(["seg", "arcs"]);

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  parent?.appendChild(e);
  return e;
}
function arcPts(r, a0, a1) {
  const n = Math.max(2, Math.ceil((64 * (a1 - a0)) / TAU)), pts = [];
  for (let i = 0; i <= n; i++) { const a = a0 + ((a1 - a0) * i) / n; pts.push([Math.cos(a) * r, Math.sin(a) * r]); }
  return pts;
}

/** Build the core in an empty <svg> (viewBox -132 -132 264 264, as on the hub). */
export function createCore(svg) {
  svg.setAttribute("viewBox", "-132 -132 264 264");
  const defs = el("defs", {}, svg);
  const g = el("radialGradient", { id: "rc-core" }, defs);
  for (const [o, c, op] of [[0, "var(--hot)", 1], [0.35, "var(--hot)", 0.9], [0.6, "var(--c)", 0.55], [1, "var(--c)", 0]]) {
    el("stop", { offset: o, style: `stop-color: ${c}; stop-opacity: ${op}` }, g);
  }
  const parts = {};
  const group = (id, cls = "") => { parts[id] = []; return el("g", { class: `rg ${cls}`.trim(), "data-ring": id }, svg); };
  // a curve: its near half bright, its far half dim (two paths); a dashed ring is drawn as its dashes
  const arc = (id, gr, r, a0, a1, w, dash = null) => {
    let runs = [arcPts(r, a0, a1)];
    if (dash) {
      runs = [];
      for (let s = a0 * r, i = 0; s < a1 * r; s += dash[i % dash.length], i++) {
        if (i % 2 === 0) runs.push(arcPts(r, s / r, Math.min(a1 * r, s + dash[i % dash.length]) / r));
      }
    }
    const back = el("path", { class: "ring back", "stroke-width": w }, gr), front = el("path", { class: "ring", "stroke-width": w }, gr);
    parts[id].push({ kind: "poly", runs, front, back });
  };
  const line = (id, gr, a, r1, r2, w) => parts[id].push({ kind: "line", a, r1, r2, el: el("line", { stroke: "currentColor", "stroke-width": w }, gr) });
  const dot = (id, gr, r, a, size) => parts[id].push({ kind: "dot", x: Math.cos(a) * r, y: Math.sin(a) * r, r: size, el: el("circle", { r: size, fill: "currentColor" }, gr) });

  // the outer bar ring: the voice's waveform while it speaks (the hub's r-bars)
  const bars = group("bars");
  bars.style.opacity = 0.55;
  for (let i = 0; i < BARS; i++) line("bars", bars, (i / BARS) * TAU, 118, 121, 1.4);
  const ticks = group("ticks");
  for (let i = 0; i < 48; i++) { const long = i % 4 === 0; line("ticks", ticks, (i / 48) * TAU, long ? 92 : 96, 101, long ? 1.6 : 0.8); }
  const merid = group("merid");
  arc("merid", merid, 110, 0.08 * TAU, 0.78 * TAU, 1.2);
  dot("merid", merid, 110, 0.78 * TAU, 2.6);
  const seg = group("seg");
  arc("seg", seg, 84, 0, TAU, 2, [30, 6, 4, 6]);
  const arcs = group("arcs", "glow");
  for (const [a0, len] of [[0, 0.19], [0.3, 0.09], [0.52, 0.27], [0.86, 0.05]]) arc("arcs", arcs, 70, a0 * TAU, (a0 + len) * TAU, 4);
  const thin = group("thin");
  arc("thin", thin, 58, 0, TAU, 1, [1, 4]);
  const ripple = el("path", { class: "ring glow ripple", "stroke-width": 1.5 }, svg);
  const dotG = el("g", { class: "core-dot" }, svg);
  el("circle", { r: 34, fill: "url(#rc-core)" }, dotG);

  function project(id, M, sc = 1) {
    const P = (x, y) => {
      const vx = x * sc, vy = -y * sc, X = M[0] * vx + M[1] * vy, Y = M[3] * vx + M[4] * vy, Z = M[6] * vx + M[7] * vy, k = D / (D - Z);
      return [X * k, -Y * k, Z];
    };
    const f = (n) => n.toFixed(1), dim = (z, r) => (z >= -0.5 ? 1 : Math.max(0.3, 1 + (0.7 * z) / r));
    for (const p of parts[id]) {
      if (p.kind === "poly") {
        let fd = "", bd = "";
        for (const run of p.runs) {
          let a = P(...run[0]), near = a[2] >= -0.5;
          const m = `M${f(a[0])} ${f(a[1])}`;
          if (near) fd += m; else bd += m;
          for (let i = 1; i < run.length; i++) {
            const b = P(...run[i]), bn = b[2] >= -0.5, pb = `${f(b[0])} ${f(b[1])}`;
            if (bn !== near) {  // split exactly where the ring crosses, so the bright half's ends glide
              const t = (-0.5 - a[2]) / (b[2] - a[2]), mid = `${f(a[0] + (b[0] - a[0]) * t)} ${f(a[1] + (b[1] - a[1]) * t)}`;
              if (near) { fd += `L${mid}`; bd += `M${mid}`; } else { bd += `L${mid}`; fd += `M${mid}`; }
            }
            if (bn) fd += `L${pb}`; else bd += `L${pb}`;
            a = b; near = bn;
          }
        }
        p.front.setAttribute("d", fd || "M0 0");
        p.back.setAttribute("d", bd || "M0 0");
      } else if (p.kind === "line") {
        const c = Math.cos(p.a), s = Math.sin(p.a), a = P(c * p.r1, s * p.r1), b = P(c * p.r2, s * p.r2);
        p.el.setAttribute("x1", f(a[0])); p.el.setAttribute("y1", f(a[1])); p.el.setAttribute("x2", f(b[0])); p.el.setAttribute("y2", f(b[1]));
        p.el.setAttribute("stroke-opacity", dim((a[2] + b[2]) / 2, p.r2).toFixed(2));
      } else {
        const a = P(p.x, p.y);
        p.el.setAttribute("cx", f(a[0])); p.el.setAttribute("cy", f(a[1])); p.el.setAttribute("r", f((p.r * D) / (D - a[2])));
        p.el.setAttribute("fill-opacity", dim(a[2], Math.hypot(p.x, p.y)).toFixed(2));
      }
    }
  }
  const circle = (r) => `M${r},0 A${r},${r} 0 1 1 ${-r},0 A${r},${r} 0 1 1 ${r},0Z`;

  const st = {
    state: "idle", mic: 0, voice: 0, loud: 0, target: 0, nextSyl: 0, scale: 1, spin: { ...SPIN }, ang: {}, raf: 0, last: 0,
    settled: "", level: 0, frames: 0, since: 0, slow: 0,
  };
  for (const k in SPIN) st.ang[k] = 0;
  const gyro = new Gyro("");
  const still = () => st.level >= 2 || document.documentElement.classList.contains("q-minimal") || matchMedia("(prefers-reduced-motion: reduce)").matches;

  function drawRings() {
    for (const k in SPIN) project(k, gyro.mat(k, -st.ang[k]) || FLAT, SCALED.has(k) ? st.scale : 1);
  }
  // still: the 2D form to listen, the 3D pose for the other states; frames only for the change between them
  function stillFrame(dt) {
    const m = MULT[st.state] || MULT.idle, listening = st.state === "listening";
    gyro.turn = 0; // the gimbals do not turn: only the form changes (flat ↔ 3D)
    gyro.step(dt, listening ? "listening" : "offline"); // offline: the 3D pose with no turn
    st.scale += (m.scale - st.scale) * Math.min(1, dt * 4);
    for (const p of parts.bars) p.r2 = 121;
    dotG.style.transform = "";
    dotG.style.opacity = st.state === "offline" ? 0.45 : 1;
    ripple.setAttribute("d", circle(46));
    drawRings();
    if (Math.abs(gyro.k - (listening ? 0 : 1)) < 0.004 && Math.abs(st.scale - m.scale) < 0.002) st.settled = st.state;
  }
  // the frame rate: fewer than SLOW frames a second for 2 s in a row, and the core takes the next lower level
  function count(now) {
    if (!st.since) { st.since = now; st.frames = 0; return; }
    st.frames++;
    if (now - st.since < 1000) return;
    const fps = (st.frames * 1000) / (now - st.since);
    st.since = now; st.frames = 0;
    st.slow = fps < SLOW ? st.slow + 1 : 0;
    if (st.slow >= 2 && st.level < 2) {
      st.level++; st.slow = 0;
      svg.classList.add("lite");
      svg.dataset.level = st.level;
    }
  }
  function frame(now) {
    st.raf = 0;
    if (document.hidden) return;
    const dt = Math.min(0.1, (now - (st.last || now)) / 1000);
    if (st.last && now - st.last < 30) return schedule();  // at most about 30 frames a second
    st.last = now;
    if (still()) {
      st.since = 0;
      stillFrame(dt);
      if (st.settled !== st.state) schedule();
      return;
    }
    st.settled = "";
    count(now);
    const m = MULT[st.state] || MULT.idle;
    gyro.step(dt, st.state); // the voice does not move the rings (quick job 171)
    for (const k in SPIN) {
      const target = SPIN[k] * m.m * (k === "arcs" && st.state === "thinking" ? 2 : 1);
      st.spin[k] += (target - st.spin[k]) * Math.min(1, dt * 1.5);
      st.ang[k] = (st.ang[k] + st.spin[k] * dt) % 360;
    }
    st.scale += (m.scale - st.scale) * Math.min(1, dt * 4);
    // the core's light: the voice it hears, the answer's loudness, else a breath
    let s = 1, op = 1;
    if (st.state === "speaking") {
      if (st.voice > 0.01) st.target = st.voice;  // a spoken answer: its real loudness
      else if (now > st.nextSyl) { st.target = Math.random() < 0.15 ? 0 : 0.25 + Math.random() * 0.75; st.nextSyl = now + 70 + Math.random() * 90; }
      st.loud += (st.target - st.loud) * Math.min(1, dt * 14);
      s = 1 + st.loud * 0.16;
    } else if (st.state === "listening") {
      st.loud += (Math.min(1, st.mic * 8) - st.loud) * Math.min(1, dt * 12);
      s = 0.9 + st.loud * 0.12;
    } else {
      st.loud += -st.loud * Math.min(1, dt * 6);
      if (m.breathe) s = 1 + 0.07 * Math.sin((now / 1000) * (TAU / m.breathe));
      if (st.state === "offline") { s = 0.88; op = 0.45; }
    }
    dotG.style.transform = `scale(${s.toFixed(3)})`;
    dotG.style.opacity = op;
    // the waveform: a circle that ripples with the voice
    const pts = [], t = now / 1000;
    for (let i = 0; i <= 90; i++) {
      const a = (i / 90) * TAU, r = 46 + st.loud * 7 * (0.6 * Math.sin(a * 6 + t * 9) + 0.4 * Math.sin(a * 11 - t * 6));
      pts.push(`${(Math.cos(a) * r).toFixed(1)},${(Math.sin(a) * r).toFixed(1)}`);
    }
    ripple.setAttribute("d", "M" + pts.join("L") + "Z");
    // the outer bar ring: the answer's voice, else a gentle drift (the hub's bars)
    parts.bars.forEach((b, i) => {
      const base = st.state === "speaking" ? st.loud * (0.5 + 0.5 * Math.sin(b.a * 5 + t * 7 + i)) * 10 : 1.5 + 1.5 * Math.sin(b.a * 3 + t * 0.8);
      b.r2 = 118 + (st.state === "offline" ? 1 : Math.max(0.5, base));
    });
    drawRings();
    schedule();
  }
  function schedule() { if (!st.raf) st.raf = requestAnimationFrame(frame); }
  document.addEventListener("visibilitychange", () => { st.last = 0; st.since = 0; schedule(); });
  new MutationObserver(() => { st.settled = ""; schedule(); }).observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  drawRings();
  ripple.setAttribute("d", circle(46));
  schedule();

  return {
    /** idle | listening | thinking | speaking | offline */
    setState(state) {
      if (!MULT[state]) state = "idle";
      if (state === st.state) return;
      st.state = state;
      st.settled = "";
      svg.dataset.state = state;
      schedule();
    },
    get state() { return st.state; },
    /** The microphone's level while listening (0..1). */
    mic(level) { st.mic = level || 0; },
    /** The spoken answer's loudness (0..1). */
    voice(level) { st.voice = level || 0; },
    persona(id) { gyro.setPersona(id || ""); st.settled = ""; schedule(); },
    /** The frame-rate level: 0 everything, 1 no glow and no far halves, 2 still. */
    get level() { return st.level; },
  };
}
