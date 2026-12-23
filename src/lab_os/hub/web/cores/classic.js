// Classic: the hub's first Core, an armillary sphere of rings around a glowing center (quick jobs 159 to 161;
// its own file since issue #755). The interface: cores.js. The rings' turns: /web/core-gyro.js.
import { Gyro } from "/web/core-gyro.js";

const TAU = Math.PI * 2;
const NS = "http://www.w3.org/2000/svg";
const rand = (a, b) => a + Math.random() * (b - a);
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
function el(tag, attrs, parent) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent && parent.appendChild(e); return e; }

const CSS = `
#orb .glow { filter: drop-shadow(0 0 4px var(--c)) drop-shadow(0 0 14px color-mix(in srgb, var(--c) 40%, transparent)); }
#orb .ring { fill: none; stroke: currentColor; }
#orb .ring.back { opacity: 0.3; }  /* the far half of a ring (the 3D core, quick job 160) */
#orb .rg { opacity: 0; scale: var(--from, 1.4); rotate: var(--spin0, 0deg); transition: opacity 0.35s, scale 0.8s var(--arrive), rotate 1.1s var(--arrive); }
#orb .rg.on { opacity: var(--op, 1); scale: 1; rotate: 0deg; }
#orb .rg.hit { filter: brightness(2) drop-shadow(0 0 4px var(--hot)); }
#orb .lockwave { fill: none; stroke: var(--hot); stroke-width: 1.5; opacity: 0; pointer-events: none; animation: lockwave 0.7s ease-out 1 both; }
@keyframes lockwave { from { opacity: 0.9; scale: 1; stroke-width: 2.5; } to { opacity: 0; scale: 1.35; stroke-width: 0.3; } }
body:not(.q-maximal) #orb .mx { display: none; }
#core-dot { transform-origin: 0 0; }
body.q-reduced #orb .glow { filter: drop-shadow(0 0 4px var(--c)); }
body.q-minimal #orb .glow { filter: none !important; }
body.q-minimal #core-dot circle { fill: var(--c); r: 15px; }
/* minimal: the rings stay still, and each state has its own still look (choice 3) */
body.q-minimal [data-state="listening"] #orb .rg.on { opacity: 1; }
body.q-minimal [data-state="listening"] #orb { color: color-mix(in srgb, var(--c) 55%, var(--hot)); }
body.q-minimal [data-state="thinking"] #orb #ripple { stroke-dasharray: 6 6; stroke-width: 2.5; }
body.q-minimal [data-state="thinking"] #orb #r-seg .ring { stroke-dasharray: 3 9; }
body.q-minimal [data-state="speaking"] #orb { --c: var(--hot); }
`;
const SVG = `
      <defs>
        <radialGradient id="coreG">
          <stop offset="0" style="stop-color: var(--hot)"/>
          <stop offset="0.35" style="stop-color: var(--hot); stop-opacity: 0.9"/>
          <stop offset="0.6" style="stop-color: var(--c); stop-opacity: 0.55"/>
          <stop offset="1" style="stop-color: var(--c); stop-opacity: 0"/>
        </radialGradient>
      </defs>
      <g id="r-bars" class="rg mx" style="--op:.55"></g>
      <g id="r-cross" class="rg mx" style="--op:.6"></g>
      <g id="r-ticks" class="rg" style="--op:.5"></g>
      <g id="r-merid" class="rg" style="--op:.6"></g>
      <g id="r-band" class="rg" style="--op:.55"></g>
      <g id="r-seg" class="rg"><circle class="ring" r="84" stroke-width="2" stroke-dasharray="30 6 4 6"/></g>
      <g id="r-sat" class="rg mx" style="--op:.75"><circle class="ring" r="77" stroke-width="0.8" stroke-dasharray="0.5 3"/><circle r="2.2" cx="77" cy="0" fill="currentColor"/></g>
      <g id="r-arcs" class="rg glow"></g>
      <g id="r-tri" class="rg mx" style="--op:.8"></g>
      <g id="r-thin" class="rg" style="--op:.45"><circle class="ring" r="58" stroke-width="1" stroke-dasharray="1 4"/></g>
      <path id="ripple" class="ring glow rg" stroke-width="1.5"/>
      <g id="core-dot"><circle r="34" fill="url(#coreG)"/></g>
`;

/* The 3D core (quick job 160): every ring is a circle in 3D, turned by its gimbal (/web/core-gyro.js) and drawn
   with perspective each frame, so the rings cross through the middle like an armillary sphere. Each ring group
   keeps a list of parts: a curve (its near half and a dimmer far half), a radial line, a dot or a filled shape. */
const ORB_D = 420;  // the eye's distance, in the core's units (the core is 264 across): the perspective
const ORB_ARCS = [[0, 0.19], [0.3, 0.09], [0.52, 0.27], [0.86, 0.05]];
const ORB_PARTS = new Map();  // of the Classic that runs (one at a time)
function part(g, p) { if (!ORB_PARTS.has(g.id)) ORB_PARTS.set(g.id, []); ORB_PARTS.get(g.id).push(p); return p; }
function ringPts(r, a0 = 0, a1 = TAU) {
  const n = Math.max(1, Math.ceil((96 * (a1 - a0)) / TAU)), pts = [];
  for (let i = 0; i <= n; i++) { const a = a0 + ((a1 - a0) * i) / n; pts.push([Math.cos(a) * r, Math.sin(a) * r]); }
  return pts;
}
/* A ring's arc from a0 to a1 (radians), as runs of points. A dashed ring (stroke-dasharray) becomes one run for
   each dash, so the dashes stay fixed to the ring as it turns (quick job 161: the SVG's own dashes slid in steps). */
function orbArc(g, r, a0, a1, at) {
  const { "stroke-dasharray": dash, ...rest } = at;
  let runs = [ringPts(r, a0, a1)];
  if (dash) {
    const pat = dash.trim().split(/[\s,]+/).map(Number), end = a1 * r;
    if (pat.length % 2) pat.push(...pat);
    runs = [];
    for (let s = a0 * r, i = 0; s < end; s += pat[i % pat.length], i++) if (i % 2 === 0) runs.push(ringPts(r, s / r, Math.min(end, s + pat[i % pat.length]) / r));
  }
  const back = el("path", { ...rest, class: `${rest.class || "ring"} back` }, g), front = el("path", rest, g);
  return part(g, { kind: "poly", front, back, runs });
}
function orbLine(g, a, r1, r2, w) {
  const l = el("line", { stroke: "currentColor", "stroke-width": w }, g);
  return (l._part = part(g, { kind: "line", el: l, a, r1, r2 }));
}
function orbDot(g, r, a, size) {
  const c = el("circle", { r: size, fill: "currentColor" }, g);
  return (c._part = part(g, { kind: "dot", el: c, x: Math.cos(a) * r, y: Math.sin(a) * r, r: size }));
}
function orbFill(g, pts) { const e = el("path", { fill: "currentColor" }, g); return (e._part = part(g, { kind: "fill", el: e, pts })); }
const ORB_FLAT = [1, 0, 0, 0, 1, 0, 0, 0, 1];
/* Draw one ring group turned by M (3 rows of 3, y up) and scaled by sc. An SVG point (x, y down) is turned in 3D,
   then seen from ORB_D away: the near side larger, the far side smaller and dimmer. */
function projectRing(id, M, sc = 1) {
  const parts = ORB_PARTS.get(id);
  if (!parts) return;
  const P = (x, y) => {
    const vx = x * sc, vy = -y * sc, X = M[0] * vx + M[1] * vy, Y = M[3] * vx + M[4] * vy, Z = M[6] * vx + M[7] * vy, k = ORB_D / (ORB_D - Z);
    return [X * k, -Y * k, Z];
  };
  const f = (n) => n.toFixed(1), dim = (z, r) => (z >= -0.5 ? 1 : Math.max(0.3, 1 + (0.7 * z) / r));
  for (const p of parts) {
    if (p.kind === "poly") {
      // the near and far halves split exactly where the ring crosses z = -0.5 (not at a point of the ring), so
      // the bright half's ends glide (quick job 161)
      let fd = "", bd = "";
      for (const run of p.runs) {
        let a = P(...run[0]), an = a[2] >= -0.5;
        if (an) fd += `M${f(a[0])} ${f(a[1])}`; else bd += `M${f(a[0])} ${f(a[1])}`;
        for (let i = 1; i < run.length; i++) {
          const b = P(...run[i]), bn = b[2] >= -0.5, pb = `${f(b[0])} ${f(b[1])}`;
          if (bn !== an) {
            const t = (-0.5 - a[2]) / (b[2] - a[2]), m = `${f(a[0] + (b[0] - a[0]) * t)} ${f(a[1] + (b[1] - a[1]) * t)}`;
            if (an) { fd += `L${m}`; bd += `M${m}`; } else { bd += `L${m}`; fd += `M${m}`; }
          }
          if (bn) fd += `L${pb}`; else bd += `L${pb}`;
          a = b; an = bn;
        }
      }
      p.front.setAttribute("d", fd || "M0 0"); p.back.setAttribute("d", bd || "M0 0");
    } else if (p.kind === "line") {
      const c = Math.cos(p.a), s = Math.sin(p.a), a = P(c * p.r1, s * p.r1), b = P(c * p.r2, s * p.r2);
      p.el.setAttribute("x1", f(a[0])); p.el.setAttribute("y1", f(a[1])); p.el.setAttribute("x2", f(b[0])); p.el.setAttribute("y2", f(b[1]));
      p.el.setAttribute("stroke-opacity", dim((a[2] + b[2]) / 2, p.r2).toFixed(2));
    } else if (p.kind === "dot") {
      const a = P(p.x, p.y);
      p.el.setAttribute("cx", f(a[0])); p.el.setAttribute("cy", f(a[1])); p.el.setAttribute("r", f((p.r * ORB_D) / (ORB_D - a[2])));
      p.el.setAttribute("fill-opacity", dim(a[2], Math.hypot(p.x, p.y)).toFixed(2));
    } else {
      const q = p.pts.map((v) => P(...v));
      p.el.setAttribute("d", "M" + q.map((v) => `${f(v[0])} ${f(v[1])}`).join("L") + "Z");
      p.el.setAttribute("fill-opacity", dim(q[0][2], 64).toFixed(2));
    }
  }
}
function buildOrb($, $$) {
  const ticks = $("#r-ticks");
  for (let i = 0; i < 72; i++) {
    const a = (i / 72) * TAU, long = i % 6 === 0, r1 = long ? 92 : 96, r2 = 101;
    el("line", { x1: Math.cos(a) * r1, y1: Math.sin(a) * r1, x2: Math.cos(a) * r2, y2: Math.sin(a) * r2, stroke: "currentColor", "stroke-width": long ? 1.6 : 0.8 }, ticks);
  }
  const bars = $("#r-bars");
  for (let i = 0; i < 96; i++) {
    const a = (i / 96) * TAU;
    el("line", { x1: Math.cos(a) * 118, y1: Math.sin(a) * 118, x2: Math.cos(a) * 121, y2: Math.sin(a) * 121, stroke: "currentColor", "stroke-width": 1.4, "data-a": a }, bars);
  }
  const cross = $("#r-cross");
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU + Math.PI / 4;
    for (const [r1, r2] of [[104, 114], [124, 130]]) el("line", { x1: Math.cos(a) * r1, y1: Math.sin(a) * r1, x2: Math.cos(a) * r2, y2: Math.sin(a) * r2, stroke: "currentColor", "stroke-width": 1 }, cross);
  }
  // the arcs are uneven (the references' asymmetry, quick job 160): [start, length] in turns
  for (const [a0, len] of ORB_ARCS) orbArc($("#r-arcs"), 70, a0 * TAU, (a0 + len) * TAU, { class: "ring", "stroke-width": 4 });
  // the meridian: an open ring with a bright end (like the armillary's half rings)
  orbArc($("#r-merid"), 110, 0.08 * TAU, 0.78 * TAU, { class: "ring", "stroke-width": 1.2 });
  orbDot($("#r-merid"), 110, 0.78 * TAU, 2.4);
  // the band: two close rings joined by short bars, with a gap (the armillary's wide band)
  orbArc($("#r-band"), 87, 0, TAU, { class: "ring", "stroke-width": 1 });
  orbArc($("#r-band"), 91, 0, TAU, { class: "ring", "stroke-width": 1, "stroke-dasharray": "40 4 8 4" });
  for (let i = 0; i < 40; i++) if (i % 40 < 31) orbLine($("#r-band"), (i / 40) * TAU, 87, 91, 0.9);
  const tri = $("#r-tri");
  for (let i = 0; i < 3; i++) {
    const a = (i / 3) * TAU + Math.PI / 6, r = 64, tip = 58, p = (ang, rad) => [Math.cos(ang) * rad, Math.sin(ang) * rad];
    orbFill(tri, [p(a, tip), p(a - 0.06, r + 2), p(a + 0.06, r + 2)]);
  }
  // every other ring: its circles become 3D rings, its lines and dots 3D parts
  for (const g of $$(".rg")) {
    if (g.id === "ripple") continue;
    for (const c of [...g.children]) {
      if (c.tagName === "circle" && c.classList.contains("ring")) {
        const at = Object.fromEntries([...c.attributes].filter((a) => a.name !== "r").map((a) => [a.name, a.value]));
        orbArc(g, +c.getAttribute("r"), 0, TAU, at); c.remove();
      } else if (c.tagName === "circle" && !c._part) {
        const cx = +c.getAttribute("cx") || 0, cy = +c.getAttribute("cy") || 0;
        c._part = { kind: "dot", el: c, x: cx, y: cy, r: +c.getAttribute("r") }; part(g, c._part);
      } else if (c.tagName === "line" && !c._part) {
        const x1 = +c.getAttribute("x1"), y1 = +c.getAttribute("y1"), x2 = +c.getAttribute("x2"), y2 = +c.getAttribute("y2");
        c._part = { kind: "line", el: c, a: Math.atan2(y2, x2), r1: Math.hypot(x1, y1), r2: Math.hypot(x2, y2) }; part(g, c._part);
      }
    }
  }
}
const RING_ORDER = ["r-thin", "r-arcs", "r-seg", "r-sat", "r-tri", "r-band", "r-ticks", "r-merid", "r-cross", "r-bars", "ripple"];
// each ring's own spin in its plane, in degrees a second
const SPIN = { ticks: 360 / 70, seg: -360 / 40, arcs: 360 / 25, thin: -360 / 55, sat: 360 / 12, tri: -360 / 90, cross: 360 / 160, band: 360 / 150, merid: 0, bars: 0 };
const ORB_SCALED = new Set(["tri", "seg", "arcs"]);  // the state's scale (listening draws them in)
const STATE_MULT = {
  idle: { m: 1, scale: 1, breathe: 5 },
  listening: { m: 0.5, scale: 0.9, breathe: 2 },
  thinking: { m: 5, scale: 1, breathe: 1.2 },
  speaking: { m: 1.4, scale: 1, breathe: 0 },
  offline: { m: 0, scale: 1, breathe: 0 },
  error: { m: 0, scale: 1, breathe: 0 },
};
// where each ring flies in from (scale) and how far it's turned; the sizes of the rings for their flash of light
const RING_FROM = { "r-thin": [0.35, -200], "r-arcs": [1.9, 170], "r-seg": [0.5, -120], "r-sat": [1.7, 240], "r-tri": [0.2, 180], "r-band": [0.6, 150], "r-ticks": [1.5, -90], "r-merid": [1.4, -160], "r-cross": [2.3, 45], "r-bars": [1.3, 0], ripple: [0.5, 0] };
const RING_R = { "r-thin": 58, "r-arcs": 70, "r-seg": 84, "r-sat": 77, "r-tri": 64, "r-band": 89, "r-ticks": 101, "r-merid": 110, "r-cross": 127, "r-bars": 120, ripple: 46 };

export default class Classic {
  constructor(box, { quality, state, persona }) {
    ORB_PARTS.clear();
    this.style = document.head.appendChild(document.createElement("style"));
    this.style.textContent = CSS;
    this.svg = el("svg", { class: "orb-art", viewBox: "-132 -132 264 264" });
    this.svg.innerHTML = SVG;
    box.prepend(this.svg);
    this.$ = (q) => this.svg.querySelector(q);
    buildOrb(this.$, (q) => this.svg.querySelectorAll(q));
    this.q = quality; this.st = state; this.l = 0; this.live = false;
    this.spinBoost = 1; this.igniteAt = 0; this.scaleNow = 1; this.relock = null; this.stillKey = ""; this.arrived = 0;
    this.gyro = new Gyro(persona);
    this.rings = {};
    for (const k in SPIN) {
      this.rings[k] = { el: this.$(`#r-${k}`), a: 0, v: SPIN[k], cur: SPIN[k] };
      projectRing(`r-${k}`, ORB_FLAT);  // drawn flat until the first frame
    }
    for (const id of RING_ORDER) {
      const g = this.$("#" + id), [sc, rot] = RING_FROM[id];
      g.style.setProperty("--from", sc); g.style.setProperty("--spin0", rot + "deg");
    }
  }
  stop() { this.svg.remove(); this.style.remove(); }
  state(st) { this.st = st; }
  loudness(l, live) { this.l = l; this.live = live; }
  size() {}  // an SVG: the browser scales it
  level(q) { this.q = q; this.stillKey = ""; }  // minimal draws its still core again
  persona(id) { this.gyro.setPersona(id); }
  light(at) { this.igniteAt = at; }
  nudge() { this.relock = { to: Math.round((this.rings.ticks.a + 30) / 30) * 30 }; }
  /** The rings lock on one by one; more than one at a time come in together, with no flash. */
  start(k) {
    const n = Math.round(k * RING_ORDER.length);
    if (!n) this.spinBoost = 12;
    if (n === this.arrived + 1) this.lock(RING_ORDER[n - 1]);
    else RING_ORDER.forEach((id, i) => this.$("#" + id).classList.toggle("on", i < n));
    this.arrived = n;
  }
  lock(id) {
    const g = this.$("#" + id);
    g.classList.add("on", "hit"); setTimeout(() => g.classList.remove("hit"), 260);
    if (g.classList.contains("mx") && this.q !== "maximal") return;
    // the tick and bar rings sweep around like a radar instead of appearing at once
    if (id === "r-ticks" || id === "r-bars") {
      const ls = [...g.children];
      ls.forEach((l, i) => { l.style.transition = "none"; l.style.opacity = 0; });
      g.getBoundingClientRect();
      ls.forEach((l, i) => { l.style.transition = `opacity 0.15s ${Math.round((i / ls.length) * 450)}ms`; l.style.opacity = ""; });
    }
    const w = el("circle", { r: RING_R[id], class: "lockwave" }, this.svg);
    setTimeout(() => w.remove(), 800);
  }
  frame(dt, now) {
    if (this.q === "minimal") { this.still(); return; }
    const m = STATE_MULT[this.st];
    this.gyro.step(dt, this.st); // the voice does not move the rings (quick job 171)
    this.spinBoost += (1 - this.spinBoost) * Math.min(1, dt * 1.3);
    for (const k in this.rings) {
      const r = this.rings[k], target = r.v * m.m * (k === "arcs" && this.st === "thinking" ? 2 : 1) * this.spinBoost;
      r.cur += (target - r.cur) * Math.min(1, dt * 1.5);
      r.a = (r.a + r.cur * dt) % 360;
    }
    if (this.relock) {
      const r = this.rings.ticks, diff = ((this.relock.to - r.a + 540) % 360) - 180;
      r.a += diff * Math.min(1, dt * 10);
      if (Math.abs(diff) < 0.3) this.relock = null;
    }
    this.scaleNow += (m.scale - this.scaleNow) * Math.min(1, dt * 4);
    // breathing / loudness
    let s = 1, op = 1;
    if (this.live) s = this.st === "speaking" ? 1 + this.l * 0.16 : 0.9 + this.l * 0.12;  // follows the voice
    else {
      if (m.breathe) s = 1 + 0.07 * Math.sin((now / 1000) * (TAU / m.breathe));
      if (this.st === "offline") { s = 0.88; op = 0.45; }
    }
    const ig = this.igniteAt ? clamp((now - this.igniteAt) / 800, 0, 1) : 0, ige = 1 - Math.pow(1 - ig, 3);
    const cd = this.$("#core-dot");
    const igb = ig >= 1 ? 1 : 1 + 3.2 * Math.pow(ig - 1, 3) + 2.2 * Math.pow(ig - 1, 2);  // overshoots, then settles
    cd.style.transform = `scale(${s * Math.max(0.05, igb)})`; cd.style.opacity = op * ige;
    // speaking ripple: a circular sound wave
    const pts = [], n = 120, t = now / 1000;
    for (let i = 0; i <= n; i++) {
      const a = (i / n) * TAU, r = 46 + this.l * 7 * (0.6 * Math.sin(a * 6 + t * 9) + 0.4 * Math.sin(a * 11 - t * 6));
      pts.push(`${(Math.cos(a) * r).toFixed(2)},${(Math.sin(a) * r).toFixed(2)}`);
    }
    this.$("#ripple").setAttribute("d", "M" + pts.join("L") + "Z");
    // maximal: the outer bar ring follows the voice, or drifts gently
    const maxi = this.q === "maximal";
    if (maxi) {
      ORB_PARTS.get("r-bars").forEach((b, i) => {
        const a = b.a, base = this.st === "speaking" ? this.l * (0.5 + 0.5 * Math.sin(a * 5 + t * 7 + i)) * 10 : 1.5 + 1.5 * Math.sin(a * 3 + t * 0.8);
        b.r2 = 118 + (this.st === "offline" || this.st === "error" ? 1 : Math.max(0.5, base));
      });
    }
    // each ring: its gimbal's turn, then its own spin in its plane (the SVG's clockwise is the 3D's negative)
    for (const k in this.rings) {
      if (!maxi && this.rings[k].el.classList.contains("mx")) continue;
      projectRing(this.rings[k].el.id, this.gyro.mat(k, -this.rings[k].a), ORB_SCALED.has(k) ? this.scaleNow : 1);
    }
  }
  // minimal: drawn once per state, not 60 times a second (quick job 154)
  still() {
    const key = `${this.st}`;
    if (key === this.stillKey) return;
    this.stillKey = key;
    for (const p of ORB_PARTS.get("r-bars")) p.r2 = 121;
    for (const k in this.rings) projectRing(this.rings[k].el.id, ORB_FLAT);  // minimal: a flat core (quick job 159)
    const cd = this.$("#core-dot");
    cd.style.transform = ""; cd.style.opacity = this.st === "offline" ? 0.45 : 1;
    this.$("#ripple").setAttribute("d", "M46,0 A46,46 0 1 1 -46,0 A46,46 0 1 1 46,0Z");
  }
}
