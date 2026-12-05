// Windows you can move in VR and AR (issue #458): the hub's windows (a fact panel's window, Settings) and the
// module windows (Raspbot Control, Cameras, Monitor, AI Control); since issue #611 also the whole hub (its
// grab bar under the ask line) and the Arm Control window (its grab bar only: there the grips are the
// clutch, so `{grip: false}`, and nothing moves while the clutch is held: `blocked`). Two ways, on every
// other window:
//   - Point at the window and hold the grip (the side button).
//   - Point at its grab bar (the thin bar under the window) and hold the trigger, or pinch (a bare hand).
// The window then follows the ray at the distance where you took it, and turns to face you. Bring the
// controller toward you to pull the window nearer; push it away to send the window back. Let go: it stays.
// On a screen (the preview), drag the grab bar with the mouse.
//   const grab = new Grab();  grab.update(dt, place, rays, head)  every frame
// `place`: the Object3D that holds the window (its parents turn only about the vertical and scale evenly).
import * as THREE from "three";
import { C, CanvasPlane, rgba } from "./draw.js";

const REACH_GAIN = 2.5; // the window moves this much farther for each metre the hand moves away from you
const NEAR = 0.45, FAR = 4; // metres from your head
const wrapPi = (a) => Math.atan2(Math.sin(a), Math.cos(a));

/** The thin bar under a window: point at it and hold the trigger or pinch to move the window. */
export class GrabBar {
  constructor(w = 0.26, h = 0.04) {
    this.p = new CanvasPlane(w, h, 1600);
    this.p.mesh.userData.hit = this;
    this.hover = false; this.held = false;
  }
  get mesh() { return this.p.mesh; }
  hit() { return { kind: "grab" }; }
  paint() {
    const on = this.hover || this.held;
    this.p.paint((g, w, h) => {
      // a pill that grows a little and lights up when pointed at (the visionOS window bar, in the hub's colours)
      const bw = on ? w * 0.96 : w * 0.7, bh = h * (on ? 0.42 : 0.3), x = (w - bw) / 2, y = (h - bh) / 2;
      g.beginPath(); g.roundRect(x, y, bw, bh, bh / 2);
      g.fillStyle = on ? rgba(C.primary, this.held ? 0.95 : 0.75) : rgba(C.text, 0.45); g.fill();
      if (on) { g.shadowColor = C.primary; g.shadowBlur = h * 0.3; g.fill(); }
    }, `${this.hover}|${this.held}`);
  }
}

/** True when `obj` is `root` or inside it. */
export function within(obj, root) {
  for (let o = obj; o; o = o.parent) if (o === root) return true;
  return false;
}

export class Grab {
  constructor() {
    this.drag = null; // {key, dist, reach, local}
    this.was = {}; // each pointer's grip and pinch last frame (a grab starts on a new press only)
  }
  get active() { return !!this.drag; }
  /** Forget a grab in progress (the window closed). */
  reset() { this.drag = null; }

  /**
   * One frame. `rays`: {key: {origin, dir, grip, pinch, hit}} in world space (hit: the pointer's
   * {obj, what, point}); `head`: the head's world position. `on(hit)`: the hit is on this window.
   * `grip: false`: the grip never moves it; `blocked`: it does not move now (a grab in progress ends).
   * Returns true while the window is held.
   */
  update(dt, place, rays, head, on, { grip = true, blocked = false } = {}) {
    for (const [key, r] of Object.entries(rays)) {
      const was = this.was[key] || {};
      this.was[key] = { grip: r.grip, pinch: r.pinch };
      if (this.drag || blocked) continue;
      const gripNow = grip && r.grip && !was.grip && r.hit && on(r.hit);
      const pinchNow = r.pinch && !was.pinch && r.hit?.what.kind === "grab" && on(r.hit);
      if (!gripNow && !pinchNow) continue;
      place.updateMatrixWorld(true);
      this.drag = {
        key, by: gripNow ? "grip" : "pinch",
        dist: r.origin.distanceTo(r.hit.point),
        reach: flat(r.origin, head),
        local: place.worldToLocal(r.hit.point.clone()), // where you took it, on the window
      };
    }
    if (blocked) this.drag = null;
    const d = this.drag;
    if (!d) return false;
    const r = rays[d.key];
    if (!r || !(d.by === "grip" ? r.grip : r.pinch)) { this.drag = null; return false; }
    const dist = THREE.MathUtils.clamp(d.dist + (flat(r.origin, head) - d.reach) * REACH_GAIN, NEAR, FAR);
    const point = r.origin.clone().addScaledVector(r.dir, dist);
    const parent = place.parent;
    parent.updateMatrixWorld(true);
    const pp = parent.worldToLocal(point.clone()), hp = parent.worldToLocal(head.clone());
    // turn to face you (about the vertical only), gently, so the window never snaps
    const want = Math.atan2(hp.x - pp.x, hp.z - pp.z);
    place.rotation.set(0, place.rotation.y + wrapPi(want - place.rotation.y) * Math.min(1, dt * 12), 0);
    const off = d.local.clone().multiply(place.scale).applyEuler(place.rotation);
    place.position.copy(pp).sub(off);
    return true;
  }
}

/** The level distance from the head to a hand (how far you reach out). */
function flat(a, head) { return Math.hypot(a.x - head.x, a.z - head.z); }
