// WebXR input: reads the Quest's controllers (or bare hands) every XR frame and sends them to the
// brain, and renders the session's scene (ghost arm, hand markers, status panel: xr-scene.js).
// Message format: docs/dev/protocol.md.
//   - Controllers: right grip = clutch, trigger = gripper, A/X = stop, right thumbstick up/down =
//     speed. Left grip held = move and turn the 3D arm (e.g. onto the real one), Y = put it in
//     front of you (arm-place.js).
//   - Two arms at once (one of the brain's `arms` has the hand "left"; issue #784: any two arms): each controller drives its
//     own arm, grip = clutch, trigger = gripper, A or X stops both. Hold Y: each grip moves its own
//     3D arm instead, and the real arms hold (arm-moves.js); a short tap of Y puts both in front of
//     you, side by side. Each hand's position is sent from its own 3D arm's base. Bare hands drive
//     only the right arm.
//   - Hands (Hands chosen in the hub's Arm Control options; hand-choice.js): right wrist = the controller,
//     left pinch = clutch, right pinch = gripper. Sent as a "right controller" with grip/trigger from
//     the pinches (source "hands"). Controllers put down: the arm holds still, unless "Switch to
//     Hands by Itself" is on (quick job 114).
//   - Hand positions are sent in the 3D arm's frame (from its base, turned with it; "frame": "arm"):
//     once it sits on the real arm, the gripper moves the way the hand moves in the room, from any
//     side, and in the 1:1 mode it goes exactly where the hand is (grab the 3D gripper to start).
import * as THREE from "three";
import { stopNumber } from "/web/stop.js";
import { ALL, armNames, pressStop, sentStop } from "/web/stops.js";
import { ARM_BASE, XRScene } from "./xr-scene.js";
import { getArmFeed } from "./arm/arm-feed.js";
import { ArmMoves } from "./arm-moves.js";
import { inFront, leftOf } from "./arm-place.js";
import { loadHandChoice, pickSource, pinchInView, readPose, saveHandChoice } from "./hand-choice.js";

const clamp01 = (v) => Math.min(1, Math.max(0, v || 0));
// Pinch: thumb tip to index tip. Apart (6 cm+) = 0, touching (1.5 cm; the joints' centres) = 1.
const PINCH_OPEN_M = 0.06;
const PINCH_SHUT_M = 0.015;
const SPEED_STEP = 0.05; // per thumbstick flick
const PLACE_KEY = "lab-os.xr-arm-place"; // where the 3D arm was put, kept in this browser
const LEFT_PLACE_KEY = "lab-os.xr-arm-place-left"; // two arms: where the left 3D arm was put
const START = { x: 0, y: 0, z: 0, yaw: 0 }; // until the headset knows where you are
const Y_AXIS = new THREE.Vector3(0, 1, 0);

function loadPlace(key = PLACE_KEY) {
  try {
    const p = JSON.parse(localStorage.getItem(key));
    if (p && [p.x, p.y, p.z, p.yaw].every(Number.isFinite)) return p;
  } catch {}
  return null;
}
function savePlace(p, key = PLACE_KEY) {
  try {
    localStorage.setItem(key, JSON.stringify(p));
  } catch {}
}
// The controller's heading around the vertical (radians), for turning the 3D arm.
function yawOf(quat) {
  const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(new THREE.Quaternion().fromArray(quat));
  return Math.atan2(-fwd.x, -fwd.z);
}

function readController(src, frame, refSpace) {
  const pose = frame.getPose(src.gripSpace || src.targetRaySpace, refSpace);
  const gp = src.gamepad;
  // "xr-standard" mapping: 0 trigger, 1 squeeze (grip), 3 thumbstick press, 4 A/X, 5 B/Y.
  const btn = (i) => (gp && gp.buttons[i]) || { pressed: false, value: 0 };
  return {
    ...readPose(pose),
    trigger: clamp01(btn(0).value),
    grip: clamp01(btn(1).value),
    buttons: { thumbstick: btn(3).pressed, a: btn(4).pressed, b: btn(5).pressed },
    thumbstick: gp && gp.axes.length >= 4 ? [gp.axes[2], gp.axes[3]] : [0, 0],
  };
}

function jointPose(frame, hand, name, refSpace) {
  const space = hand.get(name);
  return space ? frame.getJointPose(space, refSpace) : null;
}
function pinch(frame, hand, refSpace) {
  const a = jointPose(frame, hand, "thumb-tip", refSpace);
  const b = jointPose(frame, hand, "index-finger-tip", refSpace);
  if (!a || !b) return 0;
  const p = a.transform.position, q = b.transform.position;
  const d = Math.hypot(p.x - q.x, p.y - q.y, p.z - q.z);
  return clamp01((PINCH_OPEN_M - d) / (PINCH_OPEN_M - PINCH_SHUT_M));
}
// A tracked hand: with finger joints (the "hand-tracking" feature) its wrist and our own pinch;
// without them (the Quest then offers the hand like a controller: profile "oculus-hand" /
// "generic-hand", trigger = its pinch) the controller pose and the Quest's pinch.
const isHand = (src) => !!src.hand || (src.profiles || []).some((p) => p.includes("hand"));
function readHand(src, frame, refSpace) {
  if (!src.hand) {
    const c = readController(src, frame, refSpace);
    return { pos: c.pos, quat: c.quat, estimated: c.estimated, pinch: c.trigger };
  }
  const w = jointPose(frame, src.hand, "wrist", refSpace);
  return {
    ...readPose(w),
    pinch: w ? pinch(frame, src.hand, refSpace) : 0,
  };
}
// Bare hands → the message's "right controller": the right wrist moves it, the left pinch is the
// clutch (a dead-man: let go and the arm holds still), the right pinch closes the gripper.
export function handsAsController(h) {
  const none = { buttons: { thumbstick: false, a: false, b: false }, thumbstick: [0, 0] };
  const out = {};
  if (h.left) out.left = { pos: h.left.pos, quat: h.left.quat, trigger: 0, grip: 0, ...none };
  if (h.right) {
    out.right = {
      pos: h.right.pos, quat: h.right.quat, estimated: h.right.estimated,
      trigger: h.right.pinch, grip: h.left && h.left.pos ? h.left.pinch : 0, ...none,
    };
  }
  return out;
}
// Room → the 3D arm's frame: measured from its base, with its turn undone, so "toward the arm's
// front" is forward and the brain knows where the hand is relative to the arm (1:1 mode).
export function toArmFrame(c, yaw, base = new THREE.Vector3()) {
  if (!c.pos) return c;
  const turn = new THREE.Quaternion().setFromAxisAngle(Y_AXIS, -yaw);
  const pos = new THREE.Vector3().fromArray(c.pos).sub(base).applyQuaternion(turn);
  const quat = turn.multiply(new THREE.Quaternion().fromArray(c.quat));
  return { ...c, pos: pos.toArray(), quat: quat.toArray() };
}

// The teleop page's options for the headset (the builder, 2026-11-21: chosen on the page, before entering)
export const STYLE_KEY = "lab-os.xr-arm-style"; // "" (full model) or "stick"; ?xrarm= in the address wins
export function armStyle() {
  const fromUrl = new URLSearchParams(location.search).get("xrarm");
  if (fromUrl) return fromUrl;
  try { return localStorage.getItem(STYLE_KEY) || undefined; } catch { return undefined; }
}
function initOptions() {
  const style = document.getElementById("xr-style"), reset = document.getElementById("xr-place-reset");
  if (style) {
    style.value = armStyle() || "";
    style.onchange = () => { try { localStorage.setItem(STYLE_KEY, style.value); } catch { /* private window */ } };
  }
  if (reset) {
    reset.onclick = () => {
      try { localStorage.removeItem(PLACE_KEY); localStorage.removeItem(LEFT_PLACE_KEY); } catch { /* nothing kept */ }
      reset.textContent = "Done: in the headset, it starts in front of you";
    };
  }
}

export async function initXR(link, ui) {
  initOptions();
  const vr = document.getElementById("enter"), ar = document.getElementById("enter-ar");
  // Each button does what it says (the builder, 2026-11-21). A button this device can't use is hidden,
  // and one dim line says so (quick job 155; quick job 87 showed them grey).
  const none = document.getElementById("xr-none");
  const offer = (btn, ok, mode) => {
    btn.dataset.unavailable = ok ? "" : "1";
    btn.disabled = !ok;
    btn.hidden = !ok;
    if (ok) btn.onclick = () => start(mode, link, ui);
  };
  const hasXR = !!navigator.xr;
  const hasAR = hasXR && (await navigator.xr.isSessionSupported("immersive-ar").catch(() => false));
  const hasVR = hasXR && (await navigator.xr.isSessionSupported("immersive-vr").catch(() => false));
  offer(ar, hasAR, "immersive-ar");
  offer(vr, hasVR, "immersive-vr");
  if (none) {
    none.hidden = hasVR || hasAR;
    none.title = hasXR ? "" : "On the Quest, open the hub and choose Arm Control. On a desktop, the Immersive Web Emulator extension adds VR.";
  }
}

let renderer = null; // one WebGL renderer for every session on this page

async function start(mode, link, ui) {
  const ar = mode === "immersive-ar";
  const session = await navigator.xr.requestSession(mode, { optionalFeatures: ["local-floor", "hand-tracking"] });
  // Floor-level space if the device has one; otherwise "local" (origin at the head) and shift the
  // scene down so the table is still at table height.
  let refType = "local-floor";
  try {
    await session.requestReferenceSpace("local-floor");
  } catch {
    refType = "local";
  }

  if (!renderer) {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.xr.enabled = true;
  }
  renderer.setClearColor(0x000000, ar ? 0 : 1); // transparent in AR = passthrough
  renderer.xr.setReferenceSpaceType(refType);
  // the page's "3D arm in the headset" (or ?xrarm=stick in the address): the light model if frames drop
  const style = armStyle();
  const tele = new TeleopSession(link, { ar, style, refType });
  const camera = new THREE.PerspectiveCamera(70, 1, 0.01, 50); // replaced by the headset's cameras
  await renderer.xr.setSession(session);

  // the trigger (or a pinch) on Resume, the only button in this scene (issue #750)
  const ray = new THREE.Raycaster(), resume = tele.xrScene.resume;
  const onResume = (src, frame) => {
    const pose = resume.visible && frame.getPose(src.targetRaySpace, renderer.xr.getReferenceSpace());
    if (!pose) return false;
    const { position: p, orientation: o } = pose.transform;
    ray.set(new THREE.Vector3(p.x, p.y, p.z), new THREE.Vector3(0, 0, -1).applyQuaternion(new THREE.Quaternion(o.x, o.y, o.z, o.w)));
    return ray.intersectObject(resume, false).length > 0;
  };
  session.addEventListener("select", (e) => { if (onResume(e.inputSource, e.frame)) resume.userData.press(); });

  ui.setActive("xr");
  session.addEventListener("end", () => {
    renderer.setAnimationLoop(null);
    tele.end();
    ui.setActive(null);
    ui.showHands({}, "XR session ended");
  });

  renderer.setAnimationLoop((t, frame) => {
    if (!frame) return;
    const { hands, source } = tele.frame(t, frame, renderer.xr.getReferenceSpace());
    ui.showHands(hands, source === "hands" ? "hands: left pinch = move, right pinch = gripper" : source ? "" : "no controllers or hands in view");
    const lit = [...session.inputSources].some((src) => onResume(src, frame));
    if (lit !== resume.userData.hover) { resume.userData.hover = lit; resume.userData.show(); }
    renderer.render(tele.scene, camera);
  });
}

/**
 * One teleop session's work per XR frame: read the controllers (or hands), move the 3D arm with the
 * left grip, speed with the right thumbstick, send `xr_input` to the brain, update the scene. Used by
 * this page and by the hub in VR (its Arm Control button), which renders `scene` inside its own session.
 */
export class TeleopSession {
  /** @param {{ar: boolean, style?: string, refType: string}} opts */
  constructor(link, { ar, style, refType }) {
    this.link = link;
    this.feed = getArmFeed(link);
    this.leftFeed = getArmFeed(link, "left"); // two arms at once: the left controller's arm
    this.xrScene = new XRScene(this.feed, { ar, style }, this.leftFeed);
    if (refType === "local") this.xrScene.setFloorOffset(-1.4);
    // no kept place: the 3D arms go in front of you at the first frame that knows where you are
    const kept = loadPlace();
    this.placeFirst = !kept;
    this.place = kept || { ...START };
    this.xrScene.setPlacement(this.place);
    this.placeLeft = loadPlace(LEFT_PLACE_KEY) || leftOf(this.place); // two arms at once
    this.xrScene.setPlacement(this.placeLeft, "left");
    this.head = null; // where you are and look: {pos, quat}, each frame
    // while a grip moves a 3D arm: where it and the controller started, per 3D arm
    this.drag = { right: null, left: null };
    this.moves = new ArmMoves();
    this.yWas = false;
    this.aWas = new Set(); // the hands with A or X down
    this.stopNo = ""; // the number of this press, in each frame until a button is let go
    this.flick = 0;
    this.handChoice = loadHandChoice(); // controllers or hands (quick job 114)
  }
  /** Controllers or hands, and the switch to hands by itself: the hub's Arm Control options. */
  setHandChoice(c) {
    this.handChoice = { hands: !!c.hands, auto: !!c.auto };
    saveHandChoice(this.handChoice);
  }
  /** Move and turn a 3D arm ("right" or "left") with controller `c`, from where both were at the grab. */
  _dragArm(slot, c) {
    const key = slot === "left" ? "placeLeft" : "place";
    if (!this.drag[slot]) this.drag[slot] = { place: { ...this[key] }, pos: c.pos, yaw: yawOf(c.quat) };
    const d = this.drag[slot];
    this[key] = {
      x: d.place.x + c.pos[0] - d.pos[0],
      y: d.place.y + c.pos[1] - d.pos[1],
      z: d.place.z + c.pos[2] - d.pos[2],
      yaw: d.place.yaw + yawOf(c.quat) - d.yaw,
    };
    this.xrScene.setPlacement(this[key], slot);
  }
  /** The grab ended: keep the 3D arm's place for next time. */
  _endDrag(slot) {
    if (!this.drag[slot]) return;
    this.drag[slot] = null;
    savePlace(slot === "left" ? this.placeLeft : this.place, slot === "left" ? LEFT_PLACE_KEY : PLACE_KEY);
  }
  /** Put the 3D arm in front of you (both 3D arms, side by side, with two arms): Y, and the hub's
   * Arm Control options. Only the 3D arms move; the real arms do not. */
  putInFront() {
    this._putInFront(!!this.leftFeed.status);
  }
  _putInFront(both) {
    if (!this.head) return; // the headset doesn't know where you are yet
    // in the hands' space (under the scene's root, as armBase()), so the hands stay right for the arm
    const at = inFront(this.head, ARM_BASE.toArray(), both);
    this.place = at.right;
    this.xrScene.setPlacement(this.place);
    savePlace(this.place);
    this.placeLeft = at.left;
    this.xrScene.setPlacement(this.placeLeft, "left");
    savePlace(this.placeLeft, LEFT_PLACE_KEY);
  }
  get scene() {
    return this.xrScene.scene;
  }
  /** The session is over (or the hub's Arm Control closed): the arm freezes and control is free again. */
  end() {
    this.link.send({ type: "session_end" });
  }
  /** Returns {hands, source} (what was read, for a readout). */
  frame(t, frame, refSpace) {
    const { link, feed, xrScene } = this;
    const view = frame.getViewerPose(refSpace);
    if (view) {
      const p = view.transform.position, o = view.transform.orientation;
      this.head = { pos: [p.x, p.y, p.z], quat: [o.x, o.y, o.z, o.w] };
      if (this.placeFirst) { this.placeFirst = false; this._putInFront(!!this.leftFeed.status); }
    }
    let hands = {};
    const bare = {};
    for (const src of frame.session.inputSources) {
      if (src.handedness !== "left" && src.handedness !== "right") continue;
      if (isHand(src)) bare[src.handedness] = readHand(src, frame, refSpace);
      else if (src.gamepad) hands[src.handedness] = readController(src, frame, refSpace);
    }
    // the chosen input only: controllers put down, the arm holds still (no hands, no clutch). With
    // "Switch to Hands by Itself" on, the controllers win and the hands drive while they are down.
    const source = pickSource(!!(hands.right || hands.left), !!(bare.right || bare.left), this.handChoice);
    if (source === "hands") hands = handsAsController(bare);

    const left = hands.left, right = hands.right;
    const twoArms = !!this.leftFeed.status; // the left grip is the left arm's clutch then
    const y = !!left?.buttons.b;
    let grips = null; // two arms: the grips the brain gets (0 while Y moves the 3D arms)
    if (source === "controllers" && twoArms) {
      // hold Y: each grip moves its own 3D arm; a short tap of Y alone puts both in front of you
      const m = this.moves.step(t, y, { left: left?.grip, right: right?.grip });
      for (const slot of ["left", "right"]) {
        if (m.drag[slot] && hands[slot]?.pos) this._dragArm(slot, hands[slot]);
        else this._endDrag(slot);
      }
      if (m.reset) this._putInFront(true);
      grips = m.send;
      this.moving = y;
    } else if (source === "controllers") {
      // left grip: drag and turn the 3D arm (not while the right clutch is held: no jumps)
      if (left?.pos && left.grip > 0.6 && !(right && right.grip > 0.4)) this._dragArm("right", left);
      else this._endDrag("right");
      if (y && !this.yWas) this._putInFront(false);
      this.moving = false;
    }
    this.yWas = y;
    if (source === "controllers") {
      // right thumbstick up/down: speed, one step per flick
      const sy = right ? right.thumbstick[1] : 0;
      const dir = sy < -0.7 ? 1 : sy > 0.7 ? -1 : 0; // pushed up = negative y
      if (dir && dir !== this.flick && feed.status) {
        link.send({ type: "set_speed", speed_scale: feed.status.speed_scale + dir * SPEED_STEP });
      }
      this.flick = dir;
    }

    const sent = {};
    for (const [side, c] of Object.entries(source === "hands" ? pinchInView(hands, bare.left) : hands)) {
      // two arms: each hand from its own 3D arm, so "forward" is that arm's forward
      const slot = twoArms && side === "left" ? "left" : "right";
      const p = toArmFrame(c, (slot === "left" ? this.placeLeft : this.place).yaw, xrScene.armBase(slot));
      sent[side] = grips && side in grips ? { ...p, grip: grips[side] } : p;
    }
    // A or X stops this window's arms, A and X together stop every robot (issue #750): the brain reads it in this
    // message, and answers its number (issue #772). With no connection it goes the way of the STOP button (issue #751)
    const down = new Set(Object.keys(hands).filter((side) => hands[side].buttons.a));
    const pressed = [...down].some((side) => !this.aWas.has(side));
    if (pressed) this.stopNo = stopNumber();
    else if (down.size < this.aWas.size) this.stopNo = ""; // A and X, then one of them: no longer that press
    this.aWas = down;
    const went = link.send({ type: "xr_input", t, frame: "arm", hands: sent, ...(source === "hands" ? { source } : {}), ...(this.stopNo ? { stop: this.stopNo } : {}) });
    if (pressed) {
      const targets = down.size > 1 ? [ALL] : armNames(feed.status);
      if (went) sentStop(link, targets, this.stopNo);
      else pressStop(targets, this.stopNo);
    }
    xrScene.updateHands(hands, source, source === "hands" ? { left: bare.left?.pinch || 0, right: bare.right?.pinch || 0 } : null, !!this.moving && source === "controllers");
    return { hands, source };
  }
}
