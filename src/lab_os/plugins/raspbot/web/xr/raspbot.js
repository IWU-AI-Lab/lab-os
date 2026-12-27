// The hub's VR and AR Raspbot (quick job 107; a new window in issue #458): drive a Raspbot with its camera as
// your eyes. One window, like a cockpit, that you can move (xr/grab.js):
//   - In the middle, the camera's picture, with the window bar over it (the title, then ⏻, EXIT and ×) and the
//     status line under it. The grab bar under the status line moves the window, as the grip does anywhere on it.
//   - On the left wing, the Raspbot's 3D model (xr/raspbot-holo.js, the hologram look of the SO-101s in Monitor):
//     its head turns and its wheels turn as the real car's do. Under it: the camera's angles, the distance in
//     front, what the car does, and who has control.
//   - On the right wing, the controls, large and apart: STOP over the full width, then HEAD, CENTRE, LABELS,
//     LEGACY, PICTURE and RECORD, two to a row, each with its state. Under them, what the sticks do now.
//   - Over the left wing, with more than one Raspbot only (issue #781): the Robot list. A press on a name lets go of
//     the car that the window shows, and shows that one. The sticks must be let go before they drive it.
// Driving:
//   - The left stick drives forward, back and sideways. The right stick turns the car.
//     LEGACY switches to the earlier controls: the left stick drives and the right stick looks.
//     Both modes use /ws/raspbot, with the same input timeout as the Raspbot Control page.
//   - The window opens in front of you.
//     HEAD turns the camera's head control on or off.
//   - The direction you look when the module opens is the camera's centre. CENTRE (or a press on the
//     right stick) sets it again. The Raspbot keeps each servo inside its own limits.
//   - PICTURE saves one picture and RECORD starts and stops a recording, on the brain's computer; the
//     status line says where. STOP (or A / X) stops the car; Resume over it lets it drive again (issue #750). B closes the module, as do × and EXIT.
//   - LABELS (quick job 128; off each time the window opens) puts a thin box around each object the camera sees,
//     with its name and how sure the detector is; the object in front of the car also gets the ultrasonic
//     distance. The brain detects (lab_os/object_labels.py) and sends the boxes; `/web/object-labels.js` draws.
import * as THREE from "three";
import { C, CanvasPlane, FONT, arrive, icon, rgba, spaced } from "/hub/xr/draw.js";
import { GrabBar } from "/hub/xr/grab.js";
import { minimal } from "/hub/xr/look.js";
import { RaspbotHolo } from "./raspbot-holo.js";
import { cutRect, drawWay, wayAt, wayWidth } from "/hub/xr/way.js";
import { drawLabels, frontIndex, seeThrough } from "/web/object-labels.js";
import { stopState, unsentStops } from "/web/stops.js";
import { resumePlane, stopLine } from "/web/stops-xr.js";
import { withRobot } from "/web/robot-list.js";
import { theme } from "/web/theme.js";
import { STOP_NOT_SENT } from "/web/words.js";
import { raspbotMotion } from "/plugins/raspbot/raspbot-status.js";
const LABELS = theme.labels || {}; // config/theme.yaml → labels

const PX = 1400; // canvas pixels per metre
const DEAD = 0.15; // stick dead zone
const DRIVE_MS = 100; // a held stick is sent again this often (the brain's freeze is 300 ms)
const LOOK_MS = 50;
const STICK_DEG_S = 60; // the right stick turns the camera this fast
const LOOK_MAX = 90;
const DIST = 1.5; // the window's distance when it opens, metres
const BELOW_EYES = 0.12; // and its middle this much under your eyes, so the room ahead stays in view
const RAD = Math.PI / 180;
const LABELS_OLD_MS = 1000; // boxes older than this are not drawn (the brain sends about 6 a second)
// the window's parts, metres: the picture in the middle, a wing on each side turned toward you
const VW = 0.88, VH = 0.66, VY = 0.02; // the picture (4:3, as the camera's)
const BAR_H = 0.085, LINE_H = 0.058, GAP = 0.014;
const WING_W = 0.4, WING_TURN = 0.42; // radians
const TOP = VY + VH / 2 + GAP + BAR_H, BOTTOM = VY - VH / 2 - GAP - LINE_H;
const WING_H = TOP - BOTTOM, WING_Y = (TOP + BOTTOM) / 2;
const U = 200; // a wing is drawn 200 units across
const UH = (U * WING_H) / WING_W;
const ROW_H = 0.052; // a row of the Robot list, metres
// the controls on the right wing: STOP, then two to a row
export const TILES = [
  { kind: "rasp", op: "head", label: "HEAD", ico: "i-hand", toggle: true },
  { kind: "rasp", op: "centre", label: "CENTRE", ico: "i-target" },
  { kind: "rasp", op: "labels", label: "LABELS", ico: "i-eye", toggle: true },
  { kind: "rasp", op: "legacy", label: "LEGACY", ico: "i-pad", toggle: true },
  { kind: "rasp", op: "picture", label: "PICTURE", ico: "i-cam" },
  { kind: "rasp", op: "record", label: "RECORD", ico: "i-hist" },
];
const CTL = { pad: 12, stop: 58, gap: 10, tile: 70, hintTop: 0 };
CTL.tilesTop = CTL.pad + CTL.stop + CTL.gap * 1.6;
CTL.hintTop = CTL.tilesTop + 3 * (CTL.tile + CTL.gap) + CTL.gap * 0.6;
const clampDeg = (v) => Math.max(-LOOK_MAX, Math.min(LOOK_MAX, v));

/** Your head's turn (yaw, + = left) and tilt (pitch, + = up), in degrees, from its orientation. */
export function headAngles(q) {
  const f = new THREE.Vector3(0, 0, -1).applyQuaternion(q);
  return { yaw: (Math.atan2(-f.x, -f.z) * 180) / Math.PI, pitch: (Math.asin(Math.max(-1, Math.min(1, f.y))) * 180) / Math.PI };
}
const wrap180 = (d) => ((((d + 180) % 360) + 360) % 360) - 180;

/** Which control of the right wing is at (x, y), in wing units: {kind, op?} or null. */
export function controlAt(x, y) {
  const { pad, stop, gap, tile, tilesTop } = CTL;
  if (x < pad || x > U - pad) return null;
  if (y >= pad && y <= pad + stop) return { kind: "stop" };
  const row = Math.floor((y - tilesTop) / (tile + gap)), inRow = (y - tilesTop) % (tile + gap);
  if (y < tilesTop || row > 2 || inRow > tile) return null;
  const tw = (U - 2 * pad - gap) / 2, col = x < pad + tw ? 0 : x > pad + tw + gap ? 1 : -1;
  if (col < 0) return null;
  const t = TILES[row * 2 + col];
  return { kind: t.kind, op: t.op };
}

export class RaspbotModule {
  constructor() {
    this.group = new THREE.Group();
    // the picture, its window bar and its status line
    this.video = new CanvasPlane(VW, VH, 640 / VW);
    this.video.mesh.position.set(0, VY, 0);
    this.video.mesh.userData.hit = { hit: () => ({ kind: "page" }) };
    this.bar = new CanvasPlane(VW, BAR_H, PX);
    this.bar.mesh.position.set(0, TOP - BAR_H / 2, 0);
    this.bar.mesh.userData.hit = { hit: (u, v) => this._barAt(u, v) };
    this.line = new CanvasPlane(VW, LINE_H, PX);
    this.line.mesh.position.set(0, BOTTOM + LINE_H / 2, 0);
    this.line.mesh.userData.hit = { hit: () => ({ kind: unsentStops().closable ? "stop-note" : "page" }) };
    this.tally = new CanvasPlane(0.2, 0.055, PX);
    this.tally.mesh.position.set(-VW / 2 + 0.125, VY + VH / 2 - 0.045, 0.004);
    this.tally.mesh.visible = false;
    this.grabBar = new GrabBar();
    this.grabBar.mesh.position.set(0, BOTTOM - 0.035, 0.002);
    this.group.add(this.video.mesh, this.bar.mesh, this.line.mesh, this.tally.mesh, this.grabBar.mesh);
    // the wings, hinged at the picture's sides
    const wing = (side) => {
      const hinge = new THREE.Group();
      hinge.position.set(side * (VW / 2 + GAP), 0, 0);
      hinge.rotation.y = -side * WING_TURN;
      const p = new CanvasPlane(WING_W, WING_H, PX);
      p.mesh.position.set(side * (WING_W / 2), WING_Y, 0);
      hinge.add(p.mesh);
      this.group.add(hinge);
      return { hinge, p };
    };
    this.info = wing(-1);
    this.info.p.mesh.userData.hit = { hit: () => ({ kind: "page" }) };
    this.ctl = wing(1);
    this.ctl.p.mesh.userData.hit = { hit: (u, v) => controlAt(u * U, (1 - v) * UH) || { kind: "page" } };
    // over the right wing's STOP: what is stopped, and Resume (issue #750)
    this.stopLine = stopLine(WING_W, 0.042, () => this.stopTargets());
    this.stopLine.position.set(WING_W / 2, TOP + GAP + 0.021, 0);
    this.resume = resumePlane(WING_W, 0.08, () => this.stopTargets());
    this.resume.position.set(WING_W / 2, TOP + GAP + 0.042 + GAP + 0.04, 0);
    this.ctl.hinge.add(this.stopLine, this.resume);
    // the 3D model, standing in front of the left wing's upper half
    this.holo = new RaspbotHolo();
    this.holo.group.position.set(-WING_W / 2, (TOP + BOTTOM) / 2 - 0.02, 0.1);
    this.holo.group.rotation.x = 0.32; // its top toward you, so the floor grid and the head read from your eyes
    this.info.hinge.add(this.holo.group);
    // the docked core sits at the window's bottom-right corner (hub.js → coreTarget)
    this.coreDock = new THREE.Object3D();
    this.coreDock.position.set(VW / 2 - 0.04, BOTTOM - 0.05, 0.03);
    this.group.add(this.coreDock);
    this.hover = null;
    this.robot = ""; // the Raspbot that a person chose, or that the brain gave first
    this.list = null; // the Robot list's plane
  }
  /** What STOP on the right wing (hub.js presses it) and A or X (xr-hub.js) stop: the car. */
  stopTargets() { return this.status?.name ? [this.status.name] : []; }
  /** A stick drives the car now: no page opens over this window from another device (issue #795). */
  get driving() { return !!this.sent?.driving; }
  targets() { return [...(this.resume.visible ? [this.resume] : []), ...(this.list ? [this.list.mesh] : []), this.bar.mesh, this.ctl.p.mesh, this.video.mesh, this.info.p.mesh, this.line.mesh, this.grabBar.mesh]; }
  /** The window bar: ⏻, EXIT and × at its right end (hub.js does what they do), the title elsewhere. */
  _barAt(u, v) {
    const bh = BAR_H * 0.74, x0 = VW - wayWidth(bh) - BAR_H * 0.13;
    return (v > 0.13 && v < 0.87 && wayAt(u * VW - x0, bh) && { kind: wayAt(u * VW - x0, bh) }) || { kind: "tab" };
  }

  open(now) {
    this.t0 = now;
    this.placed = false;
    this.headOn = true;
    this.legacy = false;
    this.waitForNeutral = false;
    this.lastT = now;
    this.status = null;
    this.said = { text: "", t: -Infinity, bad: false };
    this.btn = {};
    this.group.position.set(0, -BELOW_EYES, -DIST);
    this.group.rotation.set(0, 0, 0);
    this.group.scale.setScalar(0.4);
    this.centre = null; // the next head pose is the centre
    this.stick = { pan: 0, tilt: 0 };
    this.look = { ...this.stick };
    this.labels = { on: false, found: [], t: -Infinity };
    this.holo.load();
    this._connect();
    this.img = document.createElement("img");
    this.img.style.cssText = "position:fixed;left:0;top:0;width:2px;height:2px;opacity:0;pointer-events:none";
    this.img.onerror = () => { this.imgOk = false; this.retry = setTimeout(() => this._camera(), 3000); };
    this.img.onload = () => { this.imgOk = true; };
    document.body.appendChild(this.img); // its picture comes with the first status, which names the car
  }
  close() {
    this.closed = true;
    clearTimeout(this.retry);
    if (this.ws) { this._send({ type: "release" }); this.ws.close(); this.ws = null; } // the car stops
    if (this.img) { this.img.onload = this.img.onerror = null; this.img.removeAttribute("src"); this.img.remove(); this.img = null; }
  }
  _camera() {
    if (!this.img || !this.status) return;
    this.imgOk = false;
    this.img.src = withRobot(`/api/raspbot/camera.mjpg?t=${Date.now()}`, this.status.name);
  }
  _connect() {
    this.closed = false;
    this.sent = { look: null, lookT: 0, driveT: 0, driving: false };
    const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${withRobot("/ws/raspbot", this.robot)}`);
    ws.onmessage = (e) => { if (this.ws === ws) this._message(JSON.parse(e.data)); }; // not from a car that was let go
    ws.onopen = () => { if (this.labels.on) this._send({ type: "labels", on: true }); }; // after a reconnect
    ws.onclose = () => {
      if (this.ws !== ws || this.closed) return;
      this.status = null;
      this.waitForNeutral = true; // the brain forgot this window: a stick still held must not drive after a STOP
      setTimeout(() => this.ws === ws && this._connect(), 2000);
    };
    this.ws = ws;
  }
  /** Another Raspbot in this window: the old one is let go and holds still; nothing of it stays here. */
  _choose(name) {
    if (name === this.status?.name) return;
    this._send({ type: "release" });
    const old = this.ws;
    this.ws = null;
    old?.close();
    clearTimeout(this.retry);
    this.img?.removeAttribute("src");
    Object.assign(this, { robot: name, status: null, imgOk: false, waitForNeutral: true, centre: null, stick: { pan: 0, tilt: 0 } });
    this.labels = { on: false, found: [], t: -Infinity };
    this._say(`${name}: let go of the sticks, then drive.`);
    this._connect();
  }
  _send(m) { if (this.ws?.readyState !== WebSocket.OPEN) return false;
    this.ws.send(JSON.stringify(m));
    return true; }
  _say(text, bad = false) { this.said = { text, t: performance.now(), bad }; }
  _message(m) {
    if (m.type === "raspbot_status") {
      const hadCam = this.status?.camera;
      this.status = m;
      this.robots = m.robots || [];
      if (this.robots.length > 1) this.robot = m.name; // after a lost connection, the same car
      if (m.camera && !hadCam && !this.imgOk) this._camera();
    } else if (m.type === "no_robot") { // this car is gone from devices.yaml: a person chooses another one
      this.robots = m.robots;
      this._say(m.message, true);
      this.ws = null;
    } else if (m.type === "labels") this._labels(m);
    else if (m.type === "error") this._say(m.message, true);
    else if (m.type === "saved") {
      if (m.what === "picture") this._say(`Picture saved: ${m.path}`);
      else if (m.on) this._say(`Recording to ${m.path}`);
      else this._say(m.path ? `Recording saved: ${m.path}` : "No recording was on.");
    }
  }

  /** The brain's labels: its detector's state, and the objects in the newest picture. */
  _labels(m) {
    if (!this.labels.on) return;
    if (m.found?.length || m.state === "ready") Object.assign(this.labels, { found: m.found || [], t: performance.now() });
    if (m.state === this.labels.state && m.why === this.labels.why) return;
    Object.assign(this.labels, { state: m.state, why: m.why });
    if (m.state === "loading") this._say("Loading the object detector…");
    else if (m.state === "failed") this._say(`No labels: ${m.why}`, true);
    else if (m.why) this._say(m.why, true);
    else if (m.state === "ready") this._say("Labels on.");
  }

  /** A press on a control (`what`: {kind: "rasp", op}). STOP goes through hub.js. */
  press(what) {
    if (what.op === "robot") this._choose(what.name);
    else if (what.op === "centre") {
      this.centre = null;
      this.stick = { pan: 0, tilt: 0 };
      this._say(this.headOn ? "The camera's centre is where you look now." : "Camera centred.");
    } else if (what.op === "head") {
      this.headOn = !this.headOn;
      this.stick = { ...this.look }; // switching modes keeps the camera's current direction
      this.centre = null;
    } else if (what.op === "legacy") {
      this.legacy = !this.legacy;
      this.waitForNeutral = true;
      if (this.sent.driving) {
        this._send({ type: "release" });
        this.sent.driving = false;
      }
      this._say(this.legacy ? "Left stick drives. Right stick turns the camera." :
        "Left stick moves the car. Right stick turns the car.");
    } else if (what.op === "picture") this._send({ type: "picture" });
    else if (what.op === "record") this._send({ type: "record", on: !this.status?.recording });
    else if (what.op === "labels") {
      const on = !this.labels.on;
      this.labels = { on, found: [], t: -Infinity };
      if (!this._send({ type: "labels", on }) && on) this._say("Labels on, when the brain answers.");
      else if (!on) this._say("Labels off.");
    }
  }

  /** Each XR frame (xr-hub.js): the head turns the camera, the sticks drive and turn it. */
  input(frame, ref, now) {
    const pose = frame.getViewerPose(ref);
    if (!pose) return;
    const o = pose.transform.orientation, p = pose.transform.position;
    const head = headAngles(new THREE.Quaternion(o.x, o.y, o.z, o.w));
    if (!this.placed) this.placeAt(new THREE.Vector3(p.x, p.y, p.z), head.yaw);
    const dt = Math.min(0.1, (now - (this.lastT || now)) / 1000);
    this.lastT = now;
    let forward = 0, sideways = 0, turn = 0, rightStickActive = false;
    for (const src of frame.session.inputSources) {
      const gp = src.gamepad, key = src.handedness;
      if (!gp || (key !== "left" && key !== "right")) continue;
      const x = gp.axes[2] || 0, y = gp.axes[3] || 0;
      if (key === "left") {
        if (Math.hypot(x, y) > DEAD) {
          forward = -y;
          if (this.legacy) turn = x;
          else sideways = x;
        }
      } else {
        rightStickActive = Math.hypot(x, y) > DEAD;
        if (this.legacy) {
          if (Math.abs(x) > DEAD) this.stick.pan = clampDeg(this.stick.pan - x * STICK_DEG_S * dt);
          if (Math.abs(y) > DEAD) this.stick.tilt = clampDeg(this.stick.tilt - y * STICK_DEG_S * dt);
        } else if (Math.abs(x) > DEAD) turn = x;
        const press = !!gp.buttons[3]?.pressed; // the right stick, pressed: the centre again
        if (press && !this.btn.stick) this.press({ op: "centre" });
        this.btn.stick = press;
      }
    }
    // stopped: nothing goes out. After Resume nothing moves by itself: the camera stays where it is, with your head's
    // direction as its new centre, and the sticks must be let go first (the brain asks it too)
    if (stopState(this.stopTargets()).stopped) {
      this.stick = { ...this.look }; this.centre = head;
      this.waitForNeutral = true; this.sent.driving = false;
      return;
    }
    this.centre ||= head;
    this.look = {
      pan: clampDeg(this.stick.pan + (this.headOn ? wrap180(head.yaw - this.centre.yaw) : 0)),
      tilt: clampDeg(this.stick.tilt + (this.headOn ? head.pitch - this.centre.pitch : 0)),
    };
    const s = this.sent;
    const moved = !s.look || Math.abs(s.look.pan - this.look.pan) > 0.5 || Math.abs(s.look.tilt - this.look.tilt) > 0.5;
    if (moved && now - s.lookT > LOOK_MS && this._send({ type: "look", ...this.look })) {
      s.look = { ...this.look }; s.lookT = now;
    }
    const driving = !!(forward || sideways || turn);
    if (this.waitForNeutral) {
      if (driving || rightStickActive) return;
      this.waitForNeutral = false;
    }
    if (driving && now - s.driveT > DRIVE_MS) {
      const stick = this.legacy ? [forward, turn] : [forward, sideways, turn];
      if (this._send({ type: "drive", dir: "stick", stick })) {
        s.driveT = now;
        s.driving = true;
      }
    } else if (!driving && s.driving) {
      this._send({ type: "release" });
      s.driving = false;
    }
  }
  /** The window in front of the head (world position `p`, turned `yaw` degrees), a little under the eyes. */
  placeAt(p, yaw) {
    const a = yaw * RAD, parent = this.group.parent;
    const at = new THREE.Vector3(p.x - DIST * Math.sin(a), p.y - BELOW_EYES, p.z - DIST * Math.cos(a));
    this.group.position.copy(parent.worldToLocal(at));
    // the parent's turn in the room: the stage's and the hub's place (it can be moved, issue #611)
    const turn = new THREE.Euler().setFromQuaternion(parent.getWorldQuaternion(new THREE.Quaternion()), "YXZ").y;
    this.group.rotation.set(0, a - turn, 0);
    this.placed = true;
  }

  step(dt, now, cameraPos, hits) {
    const k = minimal() ? 1 : arrive((now - this.t0) / 600);
    this.group.scale.setScalar(0.4 + 0.6 * k);
    this.holo.step(dt, now, this.status);
    this._paintVideo(now);
    this.hover = hits.find((h) => h.obj === this.ctl.p.mesh)?.what || null;
    this.barHover = hits.find((h) => h.obj === this.bar.mesh)?.what || null;
    this.grabBar.hover = hits.some((h) => h.obj === this.grabBar.mesh);
    this.grabBar.paint();
    this._paintBar();
    this._paintControls();
    this._paintInfo();
    this._paintRobots(hits);
    this._paintTally();
    this._paintLine();
    this.resume.userData.hover = hits.some((h) => h.obj === this.resume);
    this.resume.userData.show(); this.stopLine.userData.show();
  }
  _paintVideo(now) {
    if (now - (this.vidT || 0) < 90) return;
    this.vidT = now;
    const g = this.video.g, w = this.video.canvas.width, h = this.video.canvas.height;
    if (this.imgOk && this.img?.naturalWidth) {
      try {
        g.drawImage(this.img, 0, 0, w, h);
        if (this.labels.on && performance.now() - this.labels.t < LABELS_OLD_MS) {
          const found = this.labels.found, s = this.status;
          drawLabels(g, w, h, found, { front: frontIndex(found, s?.pan_deg), distanceMm: s?.distance_mm ?? null, color: C.primary, bg: seeThrough(LABELS.background || C.bg, LABELS.background_opacity ?? 0.85), border: seeThrough(LABELS.border || "#ffffff", LABELS.border_opacity ?? 0.45), font: FONT.ui });
        }
        frameMarks(g, w, h);
        this.video.tex.needsUpdate = true; this.video.key = null; return;
      } catch { /* not decoded yet */ }
    }
    this.video.paint((g2) => {
      g2.fillStyle = rgba(C.bg, 0.96); g2.fillRect(0, 0, w, h);
      frameMarks(g2, w, h);
      icon(g2, "i-cam", w / 2, h / 2 - 30, 60, C.dim, 1.6);
      g2.font = `${FONT.linesW} 22px ${FONT.lines}`; g2.fillStyle = C.dim; g2.textAlign = "center"; g2.textBaseline = "middle";
      g2.fillText(this.status && !this.status.camera ? "This Raspbot sends no camera picture." : "Waiting for the camera's picture…", w / 2, h / 2 + 40);
    }, `none|${this.status?.camera}`);
  }
  _paintBar() {
    const over = this.barHover?.kind || "";
    this.bar.paint((g, w, h) => {
      const c = h * 0.22;
      cutRect(g, 0, 0, w, h, c); g.fillStyle = rgba(C.bg, 0.9); g.fill();
      g.fillStyle = C.primary; g.fillRect(0, c, 3, h * 0.4); g.fillRect(c, 0, h * 0.4, 3);
      icon(g, "i-cam", h * 0.5, h / 2, h * 0.46, C.primary, 1.6);
      g.font = `700 ${h * 0.32}px ${FONT.title}`; spaced(g, 0.18); g.fillStyle = C.hot; g.textBaseline = "middle"; g.textAlign = "left";
      g.fillText("RASPBOT CONTROL", h * 0.95, h / 2); spaced(g, 0);
      const bh = h * 0.74;
      drawWay(g, w - wayWidth(bh) - h * 0.13, h * 0.13, bh, over);
    }, over);
  }
  /** The right wing: STOP, the six controls with their states, and what the sticks do now. */
  _paintControls() {
    const s = this.status, rec = !!s?.recording, over = this.hover ? `${this.hover.kind}${this.hover.op || ""}` : "";
    const state = { head: this.headOn, legacy: this.legacy, labels: this.labels.on, record: rec };
    const stopWord = `STOP ${(s?.name || "").toUpperCase()}`.trim();
    const key = JSON.stringify([over, state, rec && s.recording_seconds, stopWord]);
    this.ctl.p.paint((g, cw) => {
      const u = cw / U; g.scale(u, u);
      const { pad, stop, gap, tile, tilesTop, hintTop } = CTL;
      wingBack(g);
      // STOP over the full width: the biggest thing to press, always red
      const sOn = over === "stop";
      cutRect(g, pad, pad, U - 2 * pad, stop, 9);
      g.fillStyle = rgba(C.danger, sOn ? 0.5 : 0.26); g.fill();
      g.strokeStyle = C.danger; g.lineWidth = sOn ? 2.4 : 1.6; g.stroke();
      icon(g, "i-stop", pad + 26, pad + stop / 2, 24, sOn ? C.hot : C.text, 1.8);
      g.font = `700 14px ${FONT.ui}`; spaced(g, 0.08); g.fillStyle = sOn ? C.hot : C.text; g.textAlign = "left"; g.textBaseline = "middle";
      g.fillText(stopWord, pad + 44, pad + stop / 2 - 1, U - 2 * pad - 90); spaced(g, 0);
      g.font = `600 9.5px ${FONT.ui}`; g.textAlign = "right"; g.fillStyle = rgba(C.hot, 0.75);
      g.fillText("A / X", U - pad - 10, pad + stop / 2);
      // the six, two to a row
      const tw = (U - 2 * pad - gap) / 2;
      TILES.forEach((t, i) => {
        const x = pad + (i % 2) * (tw + gap), y = tilesTop + Math.floor(i / 2) * (tile + gap);
        const on = over === `${t.kind}${t.op}`, active = !!state[t.op], red = t.op === "record" && rec;
        const col = red ? C.danger : C.primary;
        cutRect(g, x, y, tw, tile, 7);
        g.fillStyle = rgba(C.bg, 0.92); g.fill();
        if (on || active) { g.fillStyle = rgba(col, on ? 0.34 : 0.18); g.fill(); }
        g.strokeStyle = on || active ? col : rgba(C.primary, 0.42); g.lineWidth = on ? 2 : 1.2; g.stroke();
        icon(g, t.ico, x + 18, y + 20, 18, on ? C.hot : col, 1.7);
        g.font = `700 13.5px ${FONT.ui}`; spaced(g, 0.14); g.fillStyle = on ? C.hot : C.text; g.textAlign = "left"; g.textBaseline = "middle";
        g.fillText(t.label, x + 10, y + tile - 31, tw - 16); spaced(g, 0);
        let sub = "";
        if (t.toggle) sub = active ? "On" : "Off";
        else if (t.op === "record") sub = rec ? `Recording, ${s.recording_seconds ?? 0} s` : "Off";
        else if (t.op === "centre") sub = this.headOn ? "Look ahead" : "Straight ahead";
        else if (t.op === "picture") sub = "Save one";
        g.font = `${FONT.linesW} 11px ${FONT.lines}`; g.fillStyle = red ? C.danger : active ? C.primary : C.dim;
        g.fillText(sub, x + 10, y + tile - 13, tw - 16);
        if (t.toggle || t.op === "record") switchMark(g, x + tw - 30, y + 13, active, col);
      });
      // what the sticks do now, with their buttons
      const rows = this.legacy
        ? [["i-pad", "Left stick", "Drives the car"], ["i-pad", "Right stick", "Turns the camera"]]
        : [["i-pad", "Left stick", "Moves the car"], ["i-pad", "Right stick", "Turns the car"]];
      rows.push(["i-back", "B", "Closes this window"]);
      g.fillStyle = rgba(C.line, 1); g.fillRect(pad, hintTop, U - 2 * pad, 0.6);
      rows.forEach(([ico, a, b], i) => {
        const y = hintTop + 14 + i * 16;
        icon(g, ico, pad + 7, y, 11, C.primary, 1.6);
        g.font = `600 10.5px ${FONT.ui}`; g.fillStyle = C.text; g.textAlign = "left"; g.textBaseline = "middle"; g.fillText(a, pad + 18, y);
        g.font = `${FONT.linesW} 10.5px ${FONT.lines}`; g.fillStyle = C.dim; g.fillText(b, pad + 80, y);
      });
    }, key);
  }
  /** The left wing: the Raspbot's name and state, room for its 3D model, then its facts. */
  _paintInfo() {
    const s = this.status, pan = Math.round(this.look.pan), tilt = Math.round(this.look.tilt);
    const mm = s?.distance_mm, who = { free: "Free", you: "You", other: "Another page" }[s?.control] || "";
    const conn = !s ? "Connecting" : s.connected ? (s.fake ? "Fake Raspbot" : "Connected") : "Not connected";
    const facts = [
      ["CAMERA", s ? `${pan}°  ${tilt}°` : "--"],
      ["IN FRONT", mm == null ? "--" : `${Math.round(mm / 10)} cm`],
      ["MOTION", s ? raspbotMotion(s) : "--"],
      ["CONTROL", who || "--"],
    ];
    const key = JSON.stringify([s?.name, conn, facts, this.holo.failed]);
    this.info.p.paint((g, cw) => {
      const u = cw / U; g.scale(u, u);
      const pad = 12;
      wingBack(g);
      g.textAlign = "left"; g.textBaseline = "middle";
      g.font = `700 15px ${FONT.title}`; spaced(g, 0.12); g.fillStyle = C.hot;
      g.fillText((s?.name || "Raspbot").toUpperCase(), pad, pad + 12, U - 2 * pad); spaced(g, 0);
      const ok = !!s?.connected;
      g.fillStyle = ok ? C.ok : s ? C.accent : C.dim;
      g.beginPath(); g.arc(pad + 4, pad + 32, 3.4, 0, Math.PI * 2); g.fill();
      g.font = `${FONT.linesW} 10.5px ${FONT.lines}`; g.fillStyle = ok ? C.text : C.dim; g.fillText(conn, pad + 13, pad + 32);
      if (this.holo.failed) {
        g.font = `${FONT.linesW} 10px ${FONT.lines}`; g.fillStyle = C.dim; g.textAlign = "center";
        g.fillText("The 3D model did not load.", U / 2, 150); g.textAlign = "left";
      }
      // the facts, at the foot of the wing
      const rowH = 30, top = UH - pad - rowH * facts.length;
      facts.forEach(([name, value], i) => {
        const y = top + i * rowH;
        g.fillStyle = rgba(C.line, 1); g.fillRect(pad, y, U - 2 * pad, 0.6);
        g.font = `600 9px ${FONT.ui}`; spaced(g, 0.16); g.fillStyle = C.dim; g.textAlign = "left";
        g.fillText(name, pad, y + rowH / 2); spaced(g, 0);
        g.font = `600 13px ${FONT.ui}`; g.fillStyle = C.text; g.textAlign = "right";
        g.fillText(value, U - pad, y + rowH / 2, U - 2 * pad - 70);
      });
    }, key);
  }
  /** The Robot list over the left wing: a row for each Raspbot. With one car there is none. */
  _paintRobots(hits) {
    const robots = this.robots || [], n = robots.length > 1 || (robots.length && !this.ws) ? robots.length : 0;
    if ((this.list?.rows || 0) !== n) {
      if (this.list) { this.list.mesh.removeFromParent(); this.list.mesh.geometry.dispose(); this.list.mat.dispose(); this.list.tex.dispose(); }
      this.list = null;
      if (n) {
        const h = ROW_H * (n + 0.7);
        this.list = new CanvasPlane(WING_W, h, PX);
        this.list.rows = n;
        this.list.mesh.position.set(-WING_W / 2, TOP + GAP + h / 2, 0);
        this.list.mesh.userData.hit = { hit: (u, v) => {
          const row = Math.floor(((1 - v) * h) / ROW_H - 0.7), r = this.robots[row];
          return r ? { kind: "rasp", op: "robot", name: r.name } : { kind: "page" };
        } };
        this.info.hinge.add(this.list.mesh);
      }
    }
    if (!this.list) return;
    const over = hits.find((h) => h.obj === this.list.mesh)?.what?.name || "", now = this.status?.name || this.robot;
    this.list.paint((g, w, h) => {
      const row = h / (n + 0.7), pad = row * 0.25;
      cutRect(g, 0, 0, w, h, row * 0.22); g.fillStyle = rgba(C.bg, 0.9); g.fill();
      g.textBaseline = "middle"; g.textAlign = "left";
      g.font = `600 ${row * 0.3}px ${FONT.ui}`; spaced(g, 0.16); g.fillStyle = C.dim;
      g.fillText("ROBOT", pad, row * 0.4); spaced(g, 0);
      robots.forEach((r, i) => {
        const y = row * (i + 0.7), on = r.name === now;
        cutRect(g, pad / 2, y + 3, w - pad, row - 6, row * 0.16);
        g.fillStyle = rgba(C.primary, r.name === over ? 0.34 : on ? 0.2 : 0.04); g.fill();
        g.strokeStyle = on ? C.primary : rgba(C.primary, 0.42); g.lineWidth = on ? 2.4 : 1.2; g.stroke();
        g.fillStyle = r.connected ? C.ok : C.dim;
        g.beginPath(); g.arc(pad * 2, y + row / 2, row * 0.1, 0, Math.PI * 2); g.fill();
        g.font = `600 ${row * 0.38}px ${FONT.ui}`; g.fillStyle = on ? C.hot : C.text;
        g.fillText(r.connected ? r.name : `${r.name} (Not connected)`, pad * 3, y + row / 2, w - pad * 4);
      });
    }, JSON.stringify([robots, now, over]));
  }
  _paintTally() {
    this.tally.mesh.visible = !!this.status?.recording;
    if (!this.tally.mesh.visible) return;
    const seconds = this.status.recording_seconds ?? 0;
    this.tally.paint((g, w, h) => {
      cutRect(g, 0, 0, w, h, h * 0.22); g.fillStyle = rgba(C.bg, 0.88); g.fill();
      g.fillStyle = C.danger;
      g.beginPath(); g.arc(h / 2, h / 2, h * 0.16, 0, Math.PI * 2); g.fill();
      g.font = `700 ${h * 0.42}px ${FONT.ui}`; spaced(g, 0.14);
      g.fillStyle = C.text; g.textBaseline = "middle";
      g.fillText(`REC ${seconds} s`, h * 0.95, h / 2);
    }, seconds);
  }
  _paintLine() {
    const s = this.status, fresh = performance.now() - this.said.t < 6000;
    const { notSent, closable } = unsentStops();
    let text, bad = false;
    if (notSent) text = closable ? `${STOP_NOT_SENT}   ×` : STOP_NOT_SENT; // × : a press closes it (issue #751)
    else if (fresh) ({ text, bad } = this.said);
    else if (!s) text = "Connecting to the brain…";
    else if (!s.connected) { text = s.message || `${s.name} is not connected.`; bad = true; }
    else if (!s.may_drive) { text = `View only: the Command Center does not permit ${s.name} for ${s.address || "this headset"}.`; bad = true; }
    else {
      // the Raspbot Control page's words, with capital letters (quick jobs 53, 153): "Free", "You", "Another page"
      const who = { free: "Free", you: "You", other: "Another page" }[s.control] || "Free";
      const pan = Math.round(this.look.pan), tilt = Math.round(this.look.tilt);
      text = `${s.name}: ${raspbotMotion(s)}. Control: ${who}. Camera ${pan}°, ${tilt}°.`;
    }
    this.line.paint((g, w, h) => {
      cutRect(g, 0, 0, w, h, h * 0.22); g.fillStyle = rgba(C.bg, 0.88); g.fill();
      g.fillStyle = notSent ? C.danger : bad ? C.accent : C.primary; g.fillRect(0, h * 0.25, 3, h * 0.5);
      g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = notSent ? C.danger : bad ? C.accent : C.text;
      let size = h * 0.4;
      g.font = `${FONT.linesW} ${size}px ${FONT.lines}`;
      const tw = g.measureText(text).width;
      if (tw > w * 0.94) { size *= (w * 0.94) / tw; g.font = `${FONT.linesW} ${size}px ${FONT.lines}`; }
      g.fillText(text, w / 2, h / 2);
    }, `${text}|${bad}`);
  }
}

/** A wing's fill: cut corners, a nearly opaque fill, a bright lead-in at the top left (the status box's look). */
function wingBack(g) {
  cutRect(g, 0.5, 0.5, U - 1, UH - 1, 9);
  g.fillStyle = rgba(C.bg, 0.9); g.fill();
  g.strokeStyle = rgba(C.primary, 0.32); g.lineWidth = 0.8; g.stroke();
  g.strokeStyle = C.primary; g.lineWidth = 1.4;
  g.beginPath(); g.moveTo(0.7, 30); g.lineTo(0.7, 9); g.lineTo(9, 0.7); g.lineTo(70, 0.7); g.stroke();
}
/** A small switch: a pill with its knob at the right when on. */
function switchMark(g, x, y, on, col) {
  g.beginPath(); g.roundRect(x, y - 5, 20, 10, 5);
  g.fillStyle = on ? rgba(col, 0.55) : rgba(C.dim, 0.25); g.fill();
  g.strokeStyle = on ? col : rgba(C.dim, 0.7); g.lineWidth = 0.8; g.stroke();
  g.fillStyle = on ? C.hot : C.dim;
  g.beginPath(); g.arc(on ? x + 15 : x + 5, y, 3.4, 0, Math.PI * 2); g.fill();
}
/** Corner brackets and a faint centre mark on the camera's picture. */
function frameMarks(g, w, h) {
  const b = w * 0.05, m = w * 0.012;
  g.save();
  g.strokeStyle = rgba(C.primary, 0.85); g.lineWidth = Math.max(2, w * 0.004);
  for (const [x, y, sx, sy] of [[m, m, 1, 1], [w - m, m, -1, 1], [m, h - m, 1, -1], [w - m, h - m, -1, -1]]) {
    g.beginPath(); g.moveTo(x, y + sy * b); g.lineTo(x, y); g.lineTo(x + sx * b, y); g.stroke();
  }
  const r = w * 0.018;
  g.strokeStyle = rgba(C.hot, 0.35); g.lineWidth = Math.max(1, w * 0.002);
  g.beginPath(); g.moveTo(w / 2 - r, h / 2); g.lineTo(w / 2 - r * 0.4, h / 2); g.moveTo(w / 2 + r * 0.4, h / 2); g.lineTo(w / 2 + r, h / 2);
  g.moveTo(w / 2, h / 2 - r); g.lineTo(w / 2, h / 2 - r * 0.4); g.moveTo(w / 2, h / 2 + r * 0.4); g.lineTo(w / 2, h / 2 + r); g.stroke();
  g.restore();
}
export { RaspbotModule as VrModule };
