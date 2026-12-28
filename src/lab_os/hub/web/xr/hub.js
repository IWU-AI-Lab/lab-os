// The hub in VR after the startup, laid out like the designed hub's launcher (design.html), on a gentle
// curve around you so everything faces you: the core in the middle; the callouts on the far sides
// (Current Project and AI Spend left, Commits and Devices right); the place's name top left, the status
// strip top right with ⚙ (Settings: xr/settings.js); ⏻ is under the core (xr/modules.js → WayOut); the typed log
// bottom left; the screen frame (cut corners, tabs, notches) around it all; thin traces from the core
// up to the strip and down to the log. Module buttons (xr/modules.js) between the core and the
// callouts, alternating left and right in the theme's order (hub.modules), with no traces to them
// (issue #450: in VR the traces crossed the buttons):
// Arm Control opens the arm scene without leaving VR or AR (quick job 97); Monitor and AI Control their
// holograms; Back (or B) closes them and the hub comes back.
// Pointing and pressing (xr/pointer.js): a callout opens its details page (it unfolds from the callout,
// the core docks in its corner, Back closes it); its own controls work (7d / 14d / 30d, List all, a
// device opens its card).
// Moving windows (issue #458, xr/grab.js): a details page, Settings and every module window except Arm Control
// move with the grip (anywhere on the window) or the trigger or a pinch on the grab bar under it. A details
// page and Settings share one place, kept until you leave VR or AR. The docked core stays at the window's
// bottom-right corner. In Arm Control the docked core follows your view, a little to the lower right, and
// catches up when you look far away.
// Moving the whole hub (issue #611): `place` holds the hub, the core, ⏻ and the module windows (xr-hub.js adds
// them). The hub's grab bar under the ask line, or the grip anywhere on the hub, moves it all as one. The new
// place stays in this browser (localStorage); ⏻'s menu → "Put the hub back" puts it back at its first place.
// The Arm Control window (the status box with its bar and options) moves only with the trigger or a pinch on
// its grab bar: there the grips are the clutch, and nothing moves while the clutch is held.
// Units: metres in the stage's space (you at the origin, -z ahead).
import * as THREE from "three";
import { ALL, pressStop, unsentStops } from "/web/stops.js";
import { QuestionWindow } from "/web/ai-question-xr.js";
import { resumePlane, stopLine } from "/web/stops-xr.js";
import { C, GLOW, CanvasPlane, FONT, arrive, clamp, glowText, icon, rgba, spaced } from "./draw.js";
import { minimal } from "./look.js";
import { cutRect } from "./way.js";
import { Ask } from "./ask.js";
import { CamerasModule } from "./cameras.js";
import { ArmHologram, ModuleButton, ModuleTab, PowerMenu, TeleopModule, VR_MODULES, VR_SCRIPTS } from "./modules.js";
import { Grab, GrabBar, within } from "./grab.js";
import { Callout, DetailsPage, DeviceCard, REM_M, devicesFrom, wrap } from "./panels.js";
import { ReloadNote } from "./reload-note.js";
import { SettingsPage } from "./settings.js";

/** The AI's strip words, as the flat hub's aiText(). */
const aiText = (ai) => {
  if (ai.paused) return "AI paused";
  const name = ai.where ? `${ai.setup} (${ai.where})` : ai.setup;
  return ai.connected === true ? `AI: ${name}` : ai.connected === false ? "AI not connected" : `AI: ${name}, checking`;
};

const R = 2.4; // the curve's radius = the core's distance
// degrees: the callout columns' centres, and the module buttons' (issue #450: wider, the buttons were squeezed
// between the core and the callouts)
const AZ_COL = 46;
const AZ_BUTTONS = 24;
const DEG = Math.PI / 180;
const CALLOUT_GAP = 1.9 * REM_M;
// the Status Strip's width, and its left end that stays empty while Stop All's words are there (issue #815)
const STRIP_W = 2.45, STRIP_STOP = 0.7;
// The whole hub ~15 % larger (quick job 60): easier to read and to point at. Scaled about your head and
// moved back toward you so the core stays at its distance: the panels grow and spread a little wider.
export const HUB_SCALE = 1.15;
const CORE_AHEAD = 0.3 / HUB_SCALE; // metres in front of the panels, in the hub's own space
// the docked core in Arm Control (issue #458): where it floats in your view, in metres from your eyes
// (right, up, ahead), and how far you may look away (degrees) before it catches up
const FOLLOW = { right: 0.3, up: -0.24, ahead: 1.05, yaw: 24, pitch: 18, scale: 0.11 };
const PAGE_AT = new THREE.Vector3(0, 0.02, -2.2); // where a details page and Settings open first
const TAB_IN_MODULE = { pos: new THREE.Vector3(-0.62, 1.04, 0.2), turn: 0.4 }; // the tab, in a module window's space
const TAB_ON_STAGE = { pos: new THREE.Vector3(-0.62, 0.42, -1.35), turn: 0.4 };
const wrapPi = (a) => Math.atan2(Math.sin(a), Math.cos(a));
const PLACE_KEY = "lab-os.xr.hub-place"; // where you moved the hub (issue #611): {x, y, z, yaw}, in the stage's space

/** The hub's saved place, or null (never moved, put back, or no storage here). */
export function loadPlace() {
  try {
    const p = JSON.parse(localStorage.getItem(PLACE_KEY) || "null");
    return p && ["x", "y", "z", "yaw"].every((k) => Number.isFinite(p[k])) ? p : null;
  } catch { return null; }
}
function savePlace(obj) {
  const p = obj ? { x: obj.position.x, y: obj.position.y, z: obj.position.z, yaw: obj.rotation.y } : null;
  try { if (p) localStorage.setItem(PLACE_KEY, JSON.stringify(p)); else localStorage.removeItem(PLACE_KEY); } catch { /* private window: this visit only */ }
}

// the panels beside the core: each one's side, and the name that it and its details page show
const PANELS = { project: ["left", "Current Project"], spend: ["left", "AI Spend"], commits: ["right", "Commits"], devices: ["right", "Devices"] };
/** Every page that this headset can show, for the brain (issue #795), also one whose button a person removed. */
export const xrPages = () => [
  ["hub", "VR Hub"], ...Object.entries(VR_MODULES).map(([id, [title]]) => [id, title]),
  ...Object.entries(PANELS).map(([id, [, title]]) => [id, title]), ["settings", "Settings"],
].map(([id, title]) => ({ id, title }));

/** Put `obj` on the curve at azimuth `az` (degrees, + = right), height y, facing you. */
export function onCurve(obj, az, y, r = R) {
  obj.position.set(Math.sin(az * DEG) * r, y, -Math.cos(az * DEG) * r);
  obj.rotation.set(0, -az * DEG, 0);
}

export class HubView {
  /** @param {{core: import("./core.js").Core, sfx: import("./sfx.js").Sfx, D: number}} o */
  constructor({ core, sfx, D }) {
    this.core = core; this.sfx = sfx; this.D = D;
    // the whole hub's place (issue #611): the stage holds it, it holds the hub and what moves with it
    this.place = new THREE.Group();
    this.resetPlace(loadPlace());
    this.group = new THREE.Group();
    this.place.add(this.group);
    this.group.visible = false;
    this.group.scale.setScalar(HUB_SCALE);
    this.group.position.z = D * (HUB_SCALE - 1); // the core's place stays D ahead
    this.facts = { title: "", status: null, project: null, spend: null, commits: null, devices: null };
    this.mode = "hub"; // hub | details
    this.t0 = -1e9; // the arrival
    // callouts, each in a pivot at its corner nearest the core (it unfolds from there)
    this.callouts = Object.fromEntries(Object.entries(PANELS).map(([id, [side, title]]) => [id, new Callout(id, title, side)]));
    this.cols = { left: [this.callouts.project, this.callouts.spend], right: [this.callouts.commits, this.callouts.devices] };
    for (const [side, list] of Object.entries(this.cols)) {
      const col = new THREE.Group();
      onCurve(col, side === "left" ? -AZ_COL : AZ_COL, 0);
      this.group.add(col);
      for (const c of list) {
        c.corner = new THREE.Group();
        c.mesh.position.set((side === "left" ? -1 : 1) * c.p.w / 2, -c.p.h / 2, 0);
        c.corner.add(c.mesh);
        col.add(c.corner);
      }
    }
    // the device card, beside the Devices callout toward the core
    this.card = new DeviceCard();
    onCurve(this.card.mesh, AZ_COL - 18, -0.05, R - 0.08);
    this.group.add(this.card.mesh);
    // the place's name (top left) and the strip (top right), ⚙ at its end (one ⏻: under the core, issue #450)
    // (lined up with the callout columns' outer edges, like the screen's top row)
    const edge = (13.6 * REM_M) / 2;
    this.brand = new CanvasPlane(1.4, 0.12, 1100);
    const brandHolder = new THREE.Group(); onCurve(brandHolder, -AZ_COL, 0.9); brandHolder.add(this.brand.mesh);
    this.brand.mesh.position.x = -edge + 0.7;
    this.group.add(brandHolder);
    this.strip = new CanvasPlane(STRIP_W, 0.12, 1100);
    this.gear = new CanvasPlane(0.11, 0.11, 1100); // ⚙ Settings, like the screens' (quick job 60)
    this.gear.mesh.userData.hit = { hit: () => ({ kind: "settings" }) };
    const stripHolder = new THREE.Group(); onCurve(stripHolder, AZ_COL, 0.9); stripHolder.add(this.strip.mesh, this.gear.mesh);
    this.gear.mesh.position.x = edge - 0.055;
    this.strip.mesh.position.x = edge - 0.13 - STRIP_W / 2;
    this.group.add(stripHolder);
    // the typed log, bottom left
    this.log = new CanvasPlane(1.9, 0.28, 1000);
    const logHolder = new THREE.Group(); onCurve(logHolder, -AZ_COL + 4, -0.9); logHolder.add(this.log.mesh);
    this.group.add(logHolder);
    this.logRows = []; // {time, text, t0}
    this.logIdx = 0; this.nextLog = 0;
    // the frame and the traces
    this.frame = buildFrame();
    this.group.add(this.frame);
    this.traces = new Traces(D);
    this.group.add(this.traces.group);
    // the ask line just under the core's ring, the answer under it (xr/ask.js)
    this.ask = new Ask({ sfx });
    this.ask.line.mesh.position.set(0, -0.66, -D + 0.01);
    this.ask.reply.mesh.position.set(0, -0.93, -D + 0.01); // a little lower: the hub's grab bar is between (issue #611)
    this.group.add(this.ask.line.mesh, this.ask.reply.mesh);
    // the hub's grab bar, under the ask line: moves the whole hub (issue #611)
    this.hubBar = new GrabBar(0.36, 0.045);
    this.hubBar.mesh.position.set(0, -0.735, -D + 0.012);
    this.group.add(this.hubBar.mesh);
    // over the core, while Stop All is on (A and X together): the words and Resume All (issue #750)
    this.allLine = stopLine(1.2, 0.07, () => [ALL]);
    this.allResume = resumePlane(0.5, 0.11, () => [ALL]);
    this.allResume.position.y = -0.11;
    this.all = new THREE.Group();
    onCurve(this.all, 0, 0.9);
    this.all.add(this.allLine, this.allResume);
    this.group.add(this.all);
    // the message with Reload at the top of the Core (issue #815): below Stop All's words and its Resume
    this.reloadText = ""; // what it says now, "" for nothing (xr-hub.js)
    this.reload = new ReloadNote();
    onCurve(this.reload.group, 0, 0.49, R - 0.36);
    this.reload.group.scale.setScalar(0.85); // nearer than the panels, at their size to the eye
    this.group.add(this.reload.group);
    // the question of an AI (issue #777), in front of every page: Allow or Don't Allow
    this.question = new QuestionWindow();
    this.question.group.position.set(0, -0.15, -1.15);
    this.place.add(this.question.group);
    // the assistant opens pages here when asked (decision 2026-11-14)
    this.ask.pages = () => this.pagesHere();
    this.ask.onOpen = (id) => this.showPage(id, this.ask.now?.() ?? performance.now());
    // the details page (unfolds from its callout)
    this.page = new DetailsPage(2.7, 1.6);
    this.page.mesh.visible = false;
    this.group.add(this.page.mesh);
    // where a details page and Settings stand; the grab moves it (xr/grab.js), the pages unfold to it
    this.pagePlace = new THREE.Object3D();
    this.pagePlace.position.copy(PAGE_AT);
    this.group.add(this.pagePlace);
    this.grab = new Grab();
    this.pageBar = new GrabBar(0.44, 0.065);
    this.pageBar.mesh.position.set(0, -0.8 - 0.06, 0.002);
    this.page.mesh.add(this.pageBar.mesh);
    this.pageFrom = new THREE.Vector3();
    this.pageAt = -1e9; this.pageClosing = false;
    // Settings (quick job 60): unfolds from ⚙ where the details pages open
    this.settings = new SettingsPage(2.7, 1.6);
    this.settings.mesh.visible = false;
    this.group.add(this.settings.mesh);
    this.setBar = new GrabBar(0.44, 0.065);
    this.setBar.mesh.position.set(0, -0.8 - 0.06, 0.002);
    this.settings.mesh.add(this.setBar.mesh);
    this.setFrom = new THREE.Vector3();
    this.setAt = -1e9; this.setClosing = false;
    this.hovered = [];
    // module buttons: the ones with a VR version, in the theme's order (/api/hub)
    this.buttons = [];
    this.nextModules = null; // another venue's buttons, until the open window closes (issue #815)
    this.tab = new ModuleTab();
    this.tab.mesh.visible = false;
    this.tab.mesh.position.copy(TAB_ON_STAGE.pos); // the stage adds it (it stays when the hub hides)
    this.tab.mesh.rotation.y = TAB_ON_STAGE.turn;
    this.menu = new PowerMenu(); // ⏻'s menu: the stage adds it (it shows over a module too)
    this.module = null; // {id, view}
    this.views = {};
    // the screen lock (issue #782): its small lock under the way out, on every page; pointing at it, or a press on a
    // way out of the activity, shows the words
    this.lock = null; // {mode, id, title}, from the brain (xr-hub.js)
    this.lockSaid = -1e9; this.lockTried = -1e9;
    this.lockLine = new CanvasPlane(1.5, 0.08, 1000);
    this.lockLine.mesh.position.set(0, -1.36, -D + 0.1);
    this.lockLine.mesh.userData.hit = { hit: () => ({ kind: "lock" }) };
    this.lockLine.mesh.visible = false;
    this.place.add(this.lockLine.mesh);
  }

  /** What is open now, for the brain's list: a module's, a details page's or Settings' id, or null (the hub). */
  get showing() {
    return this.mode === "module" ? this.module?.id || null : this.mode === "details" ? this.page.id : this.mode === "settings" ? "settings" : null;
  }
  /** Locked: say so, and return true: the way out does nothing. */
  refuse(now) {
    if (!this.lock) return false;
    this.lockSaid = now; this.sfx.error();
    return true;
  }
  /** Locked: come back to the activity (after a reload, or when VR or AR starts again). */
  keepOnActivity(now) {
    if (!this.lock || now - this.lockTried < 1500) return;
    const want = this.lock.id === "xr" ? null : this.lock.id;
    if (this.showing === want) return;
    this.lockTried = now;
    this._goTo(want || "hub", now);
  }
  paintLock(now, hits) {
    const l = this.lock, words = l && (now - this.lockSaid < 4000 || hits.some((h) => h.what.kind === "lock"));
    this.lockLine.mesh.visible = !!l;
    if (!l) return;
    this.lockLine.paint((g, w, h) => {
      icon(g, "i-lock", w / 2, h * 0.5, h * 0.6, C.accent, 1.8);
      if (!words) return;
      g.clearRect(0, 0, w, h);
      g.font = `600 ${h * 0.55}px ${FONT.ui}`; g.fillStyle = C.accent; g.textAlign = "center"; g.textBaseline = "middle";
      g.fillText(`This screen is locked to ${l.title}.`, w / 2, h / 2);
    }, `${l.title}|${!!words}`);
  }

  /** Another venue's buttons (issue #815): now, or when the open window closes. */
  changeModules(ids) {
    this.nextModules = ids;
    if (this.mode === "hub") this.setModules(ids);
  }
  /** The module buttons, from the hub's list (Training has no VR version). */
  setModules(ids) {
    this.nextModules = null;
    for (const b of this.buttons) this.group.remove(b.mesh);
    const ids2 = (ids || []).filter((id) => VR_MODULES[id]);
    this.buttons = ids2.map((id) => new ModuleButton(id));
    const cols = { left: [], right: [] };
    this.buttons.forEach((b, i) => { b.side = i % 2 ? "right" : "left"; cols[b.side].push(b); });
    for (const [side, list] of Object.entries(cols)) {
      const s = side === "left" ? -1 : 1, gap = 0.1, total = list.length * 0.2 + (list.length - 1) * gap;
      list.forEach((b, i) => {
        const y = total / 2 - 0.1 - i * (0.2 + gap);
        onCurve(b.mesh, s * AZ_BUTTONS, y, R - 0.02);
        this.group.add(b.mesh);
      });
    }
  }

  get callout() { return this.callouts; }
  /** What the assistant may open here: the hub, the module buttons, the callouts' pages. */
  pagesHere() {
    const out = { hub: "the hub" };
    for (const b of this.buttons) out[b.id] = b.title;
    for (const c of Object.values(this.callouts)) out[c.id] = c.title;
    return out;
  }
  /** The assistant opened a page ("pull up arm control", "go back to the hub"): like pointing at it. */
  showPage(id, now) {
    if (!this.refuse(now)) this._goTo(id, now); // locked (issue #782): the brain refused it already
  }
  /** Another device opens a page here, or closes it ("hub"; issue #795). The brain asked the lock already. Throws
   *  when the page does not open. */
  async openFor(id, now) {
    this.closeMenu();
    this.lockTried = now; // the page can take a moment to load: `keepOnActivity` waits
    await this._goTo(id, now);
    if (this.showing !== (id === "hub" ? null : id)) throw new Error(`${id} did not open`);
  }
  async _goTo(id, now) {
    const shown = this.mode === "module" ? this.module?.id : this.mode === "details" ? this.page.id : this.mode;
    if (shown === id) return;
    if (this.mode === "module") this.closeModule(now);
    else if (this.mode === "details") this.closeDetails(now);
    else if (this.mode === "settings") this.closeSettings(now);
    if (VR_MODULES[id]) await this.openModule(id, now);
    else if (this.callouts[id]) this.openDetails(this.callouts[id], now);
    else if (id === "settings") this.openSettings(now);
  }
  /** What the pointer can land on. */
  targets() {
    if (this.menu.mesh.visible) return [this.menu.mesh]; // ⏻'s menu: choose, or press beside it
    return [...this.question.targets(), ...this._pageTargets()];
  }
  _pageTargets() {
    if (this.mode === "details") return [this.page.mesh, this.pageBar.mesh];
    if (this.mode === "settings") return [this.settings.mesh, this.setBar.mesh];
    // Arm Control has its own Back and Exit beside its status box (quick job 102), and Raspbot Control on its
    // window bar (issue #458), so no tab
    if (this.mode === "module") return [...(this._hasTab() ? [this.tab.mesh] : []), ...(this.module?.view.targets?.() || [])];
    return [...Object.values(this.callouts).map((c) => c.mesh), ...this.buttons.map((b) => b.mesh), this.gear.mesh, this.card.mesh, this.ask.mesh, this.hubBar.mesh, ...(this.allResume.visible ? [this.allResume] : []), ...(this._canReload() ? [this.reload.button.mesh] : [])];
  }
  /** The message with Reload is there: the hub is in front, with no window open and no Screen Lock (issue #815). */
  _saysReload() { return !!this.reloadText && this.mode === "hub" && !this.lock; }
  /** ... and no question of an AI is in front of it. */
  _canReload() { return this._saysReload() && this.reload.group.visible && !this.question.group.visible; }

  /** The startup is over: everything flies to its place and the panels unfold out from the core. */
  arrive(now, instant = false) {
    instant ||= minimal(); // minimal: no unfolding (quick job 157)
    this.group.visible = true;
    this.t0 = instant ? now - 5000 : now;
    this.mode = "hub";
    this.page.mesh.visible = false;
    this.settings.mesh.visible = false;
    this.card.show(null);
    this.nextLog = now + 1500;
    this.logRows = [];
  }
  hide() { this.closeMenu(); this.closeModule(); this.group.visible = false; this.mode = "hub"; this.page.mesh.visible = false; this.settings.mesh.visible = false; }

  /** Lay the callout columns out from their drawn heights (centred around the core's height). */
  _layout() {
    for (const list of Object.values(this.cols)) {
      // an open device list grows downward without moving anything (its closed height lays out the column)
      for (const c of list) if (!c.open) c.closedH = c.h;
      const hOf = (c) => (c.open ? c.closedH ?? c.h : c.h) * REM_M;
      const shown = list.filter((c) => c.available);
      const total = shown.reduce((a, c) => a + hOf(c), 0) + CALLOUT_GAP * Math.max(0, shown.length - 1);
      let y = total / 2;
      for (const c of list) {
        c.corner.visible = c.available;
        if (!c.available) continue;
        c.corner.position.set((c.side === "left" ? 1 : -1) * c.p.w / 2, y, 0);
        y -= hOf(c) + CALLOUT_GAP;
      }
    }
  }

  /** ⏻'s menu, opened beside the ⏻ that was pressed (under the core, or a module tab's), facing you. */
  openMenu(from) {
    const p = new THREE.Vector3(), stage = this.group.parent;
    from.getWorldPosition(p); stage.worldToLocal(p);
    const toYou = p.clone().setY(0).normalize();
    p.addScaledVector(toYou, -0.25); // a little nearer than the button
    p.y -= this.menu.p.h / 2 + 0.1; // under it, so the button stays in view
    p.x -= Math.sign(p.x) * Math.min(0.6, Math.abs(p.x)); // and toward the middle
    this.menu.mesh.position.copy(p);
    this.menu.mesh.rotation.set(0, Math.atan2(-p.x, -p.z), 0);
    // the notch points at ⏻ (the flat hub's drop-down, quick job 154)
    this.menu.mesh.updateMatrixWorld(true);
    const b = new THREE.Vector3(); from.getWorldPosition(b); this.menu.mesh.worldToLocal(b);
    this.menu.notch = clamp(b.x / this.menu.p.w + 0.5, 0, 1);
    this.menu.mesh.visible = true;
  }
  closeMenu() { this.menu.mesh.visible = false; this.menu.hover = null; }
  /** What a press on `hit` does here. Returns "power" when the hub should go back to the start,
   *  "exit" when it should leave VR or AR (⏻'s menu), "reload" when the page should load again. */
  press(hit, now) {
    if (this.menu.mesh.visible) { // the menu is open: an item, or a press beside it closes it
      this.closeMenu(); this.sfx.blip();
      const id = hit?.what.kind === "menu" ? hit.what.id : null;
      if ((id === "start" || id === "exit") && this.refuse(now)) return null;
      if (id === "hub-home") { this.resetPlace(null); savePlace(null); return null; }
      return id === "start" ? "power" : id === "exit" ? "exit" : null;
    }
    if (!hit) return null;
    const w = hit.what;
    if (w.kind === "answer") { hit.obj.userData.press(); this.sfx.blip(); return null; }
    if (["back", "settings", "module", "open"].includes(w.kind) && this.refuse(now)) return null;
    if (w.kind === "reload") return this._canReload() ? "reload" : null;
    if (w.kind === "lock") { this.lockSaid = now; return null; }
    if (w.kind === "power") { this.sfx.blip(); this.openMenu(hit.obj); return null; }
    if (w.kind === "settings") { this.openSettings(now); return null; }
    if (w.kind === "set") { this.sfx.blip(); this.settings.press(w); return null; }
    if (w.kind === "back") { if (this.mode === "module") this.closeModule(now); else if (this.mode === "settings") this.closeSettings(now); else this.closeDetails(now); return null; }
    if (w.kind === "module") { this.openModule(w.id, now); return null; }
    if (w.kind === "next-page") { this.page.nextPage(); this.sfx.blip(); return null; }
    if (w.kind === "tele" || w.kind === "rasp") { this.sfx.blip(); this.module?.view.press?.(w); return null; } // Arm Control's options, the Raspbot's bar
    if (w.kind === "stop") { const v = this.module?.view; pressStop(v?.stops?.() || v?.stopTargets?.() || [ALL]); this.sfx.error(); return null; }
    if (w.kind === "resume") { hit.obj.userData.press(); this.sfx.blip(); return null; }
    if (w.kind === "stop-note") { unsentStops().dismiss(); this.sfx.blip(); return null; } // "STOP not sent" (issue #751)
    if (w.kind === "tab" || w.kind === "ask" || w.kind === "grab") return null; // the ask line is held, the grab bar dragged
    if (w.kind === "page" || w.kind === "card") return null;
    const c = hit.obj.userData.hit;
    if (w.kind === "control" && c.id === "commits") { c.days = +w.id.slice(4); this.sfx.blip(); return null; }
    if (w.kind === "control" && w.id === "list") { c.open = !c.open; this.card.show(null); this.sfx.blip(); return null; }
    if (w.kind === "device") { this.card.show(this.card.dev?.name === w.dev.name ? null : w.dev); this.sfx.blip(); return null; }
    if (w.kind === "open") { this.openDetails(c, now); return null; }
    return null;
  }
  openDetails(c, now) {
    this.mode = "details";
    this.card.show(null);
    this.page.id = c.id; this.page.title = c.title;
    c.mesh.getWorldPosition(this.pageFrom);
    this.group.worldToLocal(this.pageFrom);
    this.page.mesh.visible = true;
    this.pageAt = now; this.pageClosing = false;
    this.sfx.blip(); this.sfx.open();
  }
  openSettings(now) {
    this.mode = "settings";
    this.card.show(null);
    this.gear.mesh.getWorldPosition(this.setFrom);
    this.group.worldToLocal(this.setFrom);
    this.settings.mesh.visible = true;
    this.setAt = now; this.setClosing = false;
    this.settings.load();
    this.sfx.blip(); this.sfx.open();
  }
  closeSettings(now) {
    if (this.mode !== "settings") return;
    this.setClosing = true; this.setAt = now;
    this.mode = "hub";
    this.sfx.close();
  }
  closeDetails(now) {
    if (this.mode !== "details") return;
    this.pageClosing = true; this.pageAt = now;
    this.mode = "hub";
    this.sfx.close();
  }
  /** A module opens: the hub steps back, the module's view comes forward, the core docks small. */
  async openModule(id, now) {
    if (this.module) return;
    const mine = (this.opening = {}); // closed, or another page opened, while its script loads: it does not open
    this.sfx.blip(); this.sfx.open();
    this.mode = "module";
    this.card.show(null);
    this.tab.title = VR_MODULES[id][0]; this.tab.ico = VR_MODULES[id][1];
    let view;
    if (id === "teleop") {
      // the teleop page's own session inside this one (quick job 97: as before 2026-11-21, PR #204)
      view = this.views.teleop ||= new TeleopModule({ ar: this.ar, refType: this.refType });
      this.module = { id, view, at: now };
      const scene = await view.open();
      if (this.module?.view !== view) return view.close(); // closed meanwhile
      this.module.scene = scene;
      this.scene.add(scene);
    } else {
      // a robot plug-in's own window (issue #477): its script, loaded the first time
      const script = VR_SCRIPTS[id] && (await import(VR_SCRIPTS[id]).catch((e) => {
        if (this.opening === mine) this.closeModule(now);
        throw e;
      }));
      if (this.opening !== mine) return;
      view = this.views[id] ||= script ? new script.VrModule() : id === "cameras" ? new CamerasModule() : new ArmHologram(id);
      if (!VR_SCRIPTS[id]) { // a plug-in's window places itself in front of you (the Raspbot's: plugins/raspbot/web/xr/raspbot.js)
        view.group.position.set(0, -0.62, -1.55);
        view.group.rotation.set(0, 0, 0);
        this._putTab(view.group); // the tab moves with the window
      }
      this.group.parent.add(view.group);
      view.open(now);
      this.module = { id, view, at: now };
    }
  }
  closeModule(now) {
    const m = this.module;
    this.opening = null;
    if (this.mode === "module") this.mode = "hub";
    if (!m) return;
    this.module = null;
    if (m.scene) this.scene.remove(m.scene);
    this._putTab(null);
    this.grab.reset();
    this.follow = null;
    if (m.view.group) m.view.group.parent?.remove(m.view.group);
    m.view.close();
    this.sfx.close();
    this.t0 = Math.min(this.t0, (now ?? 0) - 5000); // the hub comes straight back
  }
  /** B closes what's open (issue #610: only B; Y keeps its own uses, for example Arm Control's). */
  back(now) {
    if (this.menu.mesh.visible) return this.closeMenu();
    if (this.mode !== "hub" && this.refuse(now)) return;
    if (this.mode === "module") this.closeModule(now);
    else if (this.mode === "settings") this.closeSettings(now);
    else this.closeDetails(now);
  }

  /** The tab on a module window (`holder`), or back on the stage (null). */
  _putTab(holder) {
    const at = holder ? TAB_IN_MODULE : TAB_ON_STAGE;
    (holder || this.group.parent)?.add(this.tab.mesh);
    this.tab.mesh.position.copy(at.pos);
    this.tab.mesh.rotation.set(0, at.turn, 0);
  }
  _hasTab() { return !!this.module && this.module.id !== "teleop" && !VR_SCRIPTS[this.module.id]; }

  /** Put the whole hub at `p` ({x, y, z, yaw} in the stage's space), or back at its first place (null). */
  resetPlace(p) {
    this.place.position.set(p?.x ?? 0, p?.y ?? 0, p?.z ?? 0);
    this.place.rotation.set(0, p?.yaw ?? 0, 0);
    this.grab?.reset();
  }

  /** The window that a grab moves now: {place, on(hit), opts?}, or null (xr/grab.js). */
  movable() {
    if (this.menu.mesh.visible) return null;
    // the whole hub: the grip anywhere on it, or the trigger or a pinch on its grab bar (issue #611)
    if (this.mode === "hub") return { place: this.place, on: (h) => within(h.obj, this.place) };
    if (this.mode === "details" || this.mode === "settings") {
      const mesh = this.mode === "details" ? this.page.mesh : this.settings.mesh;
      return { place: this.pagePlace, on: (h) => within(h.obj, mesh) };
    }
    if (!this.module) return null; // a plug-in's window that still loads
    const v = this.module.view;
    if (this.mode === "module" && this.module.id !== "teleop" && v?.group) return { place: v.group, on: (h) => within(h.obj, v.group) };
    // the Arm Control window: only the trigger or a pinch on its grab bar (the grips are the clutch there), and
    // never while the clutch is held, so moving it never moves the arm (issue #611)
    if (this.mode === "module" && this.module.id === "teleop" && v?.win) return { place: v.win, on: (h) => within(h.obj, v.win), opts: { grip: false, blocked: !!v.clutch } };
    return null;
  }
  /** Each frame (xr-hub.js): the grip, or a held trigger or pinch on a grab bar, moves the open window. */
  moveWindows(dt, rays, head) {
    const m = this.movable();
    if (m?.place !== this._grabbing) this.grab.reset(); // another window now: a grab in progress ends
    this._grabbing = m?.place;
    if (!m) return false;
    const held = this.grab.update(dt, m.place, rays, head, m.on, m.opts);
    this.pageBar.held = this.setBar.held = held && m.place === this.pagePlace;
    this.hubBar.held = held && m.place === this.place;
    if (this.module?.view.grabBar) this.module.view.grabBar.held = held && m.place !== this.pagePlace;
    if (this._hubHeld && !this.hubBar.held) savePlace(this.place); // let go of the hub: it stays there next time
    this._hubHeld = this.hubBar.held;
    return held;
  }

  /** Arm Control: the docked core floats at the lower right of your view. It stays put while you look
   *  around a little, and glides back when you look farther away than FOLLOW.yaw or FOLLOW.pitch. */
  _followView() {
    const cam = this.cameraPos, q = this.cameraQuat;
    if (!cam || !q) return { pos: new THREE.Vector3(FOLLOW.right, FOLLOW.up, -FOLLOW.ahead), scale: FOLLOW.scale };
    const f = new THREE.Vector3(0, 0, -1).applyQuaternion(q);
    const yaw = Math.atan2(-f.x, -f.z), pitch = clamp(Math.asin(clamp(f.y, -1, 1)), -40 * DEG, 10 * DEG);
    const far = !this.follow || Math.abs(wrapPi(yaw - this.follow.yaw)) > FOLLOW.yaw * DEG || Math.abs(pitch - this.follow.pitch) > FOLLOW.pitch * DEG;
    if (far) this.follow = { yaw, pitch };
    const look = new THREE.Quaternion().setFromEuler(new THREE.Euler(this.follow.pitch, this.follow.yaw, 0, "YXZ"));
    return { pos: new THREE.Vector3(FOLLOW.right, FOLLOW.up, -FOLLOW.ahead).applyQuaternion(look).add(cam), scale: FOLLOW.scale };
  }

  /** Where the core should be: in the middle, docked at the open window's corner, or following your view in Arm Control. */
  coreTarget() {
    const stage = this.group.parent;
    const local = (obj, at = new THREE.Vector3()) => { obj.updateWorldMatrix(true, false); return stage.worldToLocal(obj.localToWorld(at)); };
    if (this.mode === "module") {
      const dock = this.module?.view.coreDock;
      return dock ? { pos: local(dock), scale: 0.12 } : this._followView();
    }
    const open = (this.page.mesh.visible && !this.pageClosing) || (this.settings.mesh.visible && !this.setClosing);
    // the open window's bottom-right corner, where the window is now (you may have moved it)
    if (open) return { pos: local(this.pagePlace, new THREE.Vector3(1.18, -0.68, 0.03)), scale: 0.26 * HUB_SCALE };
    // on the hub the core floats about 0.3 m in front of the panels, at the same size to the eye (quick job 158)
    const near = (this.D - CORE_AHEAD) / this.D;
    const t = { pos: new THREE.Vector3(0, 0, -this.D * near), scale: near };
    // in the hub's own space, which is HUB_SCALE larger (quick job 60): the same place on the page
    t.pos.multiplyScalar(HUB_SCALE); t.pos.z += this.D * (HUB_SCALE - 1);
    t.scale *= HUB_SCALE;
    return t;
  }

  step(dt, now, hits) {
    if (!this.group.visible) return;
    if (this.nextModules && this.mode === "hub") this.setModules(this.nextModules); // the window closed
    const f = this.facts, t = now - this.t0;
    // data into the callouts
    this.callouts.project.data = f.project;
    this.callouts.spend.data = f.spend;
    this.callouts.commits.data = f.commits;
    this.callouts.devices.data = devicesFrom(f.devices?.devices);
    // hover: what any pointer is on
    for (const c of Object.values(this.callouts)) c.hover = null;
    this.page.hover = null;
    this.tab.hover = null;
    this.settings.hover = null;
    this.menu.hover = null;
    for (const b of this.buttons) b.hover = false;
    let askHover = false, gearHover = false;
    for (const h of hits) {
      const o = h.obj.userData.hit;
      if (o instanceof Callout) o.hover = h.what;
      else if (o === this.page) this.page.hover = h.what;
      else if (o === this.settings) this.settings.hover = h.what;
      else if (o === this.menu) this.menu.hover = h.what;
      else if (h.what.kind === "settings") gearHover = true;
      else if (o === this.tab) this.tab.hover = h.what;
      else if (h.what.kind === "module") o.hover = true;
      else if (h.what.kind === "ask") askHover = true;
    }
    this.question.step(hits);
    // a module: the hub steps back (hidden), the module's view and its tab come forward
    if (this.menu.mesh.visible) this.menu.paint();
    const inModule = this.mode === "module";
    this.tab.mesh.visible = inModule && this._hasTab();
    if (inModule) {
      this.tab.paint();
      const v = this.module?.view;
      if (v?.step) v.step(dt, now, this.cameraPos || new THREE.Vector3(), hits);
      this.traces.group.visible = false;
      for (const o of this.group.children) o.visible = false;
      this.group.visible = true;
      return;
    }
    for (const o of this.group.children) if (o !== this.page.mesh && o !== this.settings.mesh) o.visible = true;
    const hoverKey = hits.map((h) => `${h.obj.id}:${h.what.kind}:${h.what.id || ""}`).join("|");
    if (hoverKey !== this._hoverKey) { if (hoverKey) this.sfx.hover(); this._hoverKey = hoverKey; }
    for (const c of Object.values(this.callouts)) c.paint(now);
    this._layout();
    // the panels unfold one after another, spreading out from the core (their delay grows with distance)
    const dim = this.mode === "details" || this.mode === "settings" || (this.page.mesh.visible && !this.pageClosing) || (this.settings.mesh.visible && !this.setClosing) ? 0.12 : 1;
    this._dim = (this._dim ?? 1) + (dim - (this._dim ?? 1)) * Math.min(1, dt * 8);
    for (const c of Object.values(this.callouts)) {
      const delay = 450 + (c === this.callouts.project || c === this.callouts.commits ? 380 : 470);
      const k = arrive((t - delay) / 600);
      c.corner.scale.set(Math.max(0.001, k), Math.max(0.001, k), 1);
      c.p.opacity = clamp((t - delay) / 300, 0, 1) * this._dim;
      c.back.opacity = c.p.opacity; // its fill, 4 cm behind (quick job 158)
    }
    const early = clamp((t - 300) / 600, 0, 1) * this._dim;
    this.buttons.forEach((b, i) => { // the buttons unfold after the core settles, nearest first
      const k = arrive((t - 600 - i * 60) / 600);
      b.mesh.scale.set(Math.max(0.001, k), Math.max(0.001, k), 1);
      b.p.opacity = clamp((t - 600 - i * 60) / 300, 0, 1) * this._dim;
      b.step(dt);
    });
    this.paintBrand(); this.brand.opacity = clamp((t - 900) / 300, 0, 1) * this._dim;
    this.paintStrip(now); this.strip.opacity = early;
    this.paintGear(gearHover); this.gear.opacity = early;
    this.stepLog(now); this.log.opacity = early;
    this.ask.step(now, askHover);
    this.ask.line.opacity = clamp((t - 700) / 400, 0, 1) * this._dim;
    this.hubBar.hover = this.mode === "hub" && hits.some((h) => h.obj === this.hubBar.mesh);
    this.allResume.userData.hover = hits.some((h) => h.obj === this.allResume);
    this.allResume.userData.show();
    const reloadIn = clamp((t - 900) / 300, 0, 1) * this._dim;
    this.reload.show(this._saysReload() && reloadIn > 0 ? this.reloadText : "", reloadIn, hits.some((h) => h.obj === this.reload.button.mesh));
    this.hubBar.paint(); this.hubBar.p.opacity = this.ask.line.opacity;
    if (this._dim < 1) this.ask.reply.opacity = Math.min(this.ask.reply.opacity, this._dim);
    this.card.p.opacity = this.card.dev ? this._dim : 0;
    this.frame.userData.set(clamp(t / 700, 0, 1) * (0.4 + 0.6 * this._dim));
    this.traces.step(dt, now, clamp((t - 450) / 800, 0, 1) * this._dim, this.core.state);
    // the details page: unfolds from its callout (0.6 s), closes back toward it quickly (0.25 s)
    if (this.page.mesh.visible) {
      const k = this.pageClosing ? (minimal() ? 0 : 1 - clamp((now - this.pageAt) / 250, 0, 1)) : minimal() ? 1 : arrive((now - this.pageAt) / 600);
      this.page.mesh.position.lerpVectors(this.pageFrom, this.pagePlace.position, k);
      this.page.mesh.rotation.set(0, this.pagePlace.rotation.y * k, 0);
      this.page.mesh.scale.setScalar(Math.max(0.01, 0.2 + 0.8 * k));
      this.pageBar.hover = hits.some((h) => h.obj === this.pageBar.mesh);
      this.pageBar.paint();
      this.page.p.opacity = this.pageClosing ? k : clamp(k * 1.6, 0, 1);
      this.page.paint(this.page.id, { ...f, devices: devicesFrom(f.devices?.devices) }, this.page.title || "", now);
      if (this.pageClosing && k <= 0) { this.page.mesh.visible = false; this.pageClosing = false; }
    }
    // Settings: the same unfolding, from ⚙
    if (this.settings.mesh.visible) {
      const k = this.setClosing ? (minimal() ? 0 : 1 - clamp((now - this.setAt) / 250, 0, 1)) : minimal() ? 1 : arrive((now - this.setAt) / 600);
      this.settings.mesh.position.lerpVectors(this.setFrom, this.pagePlace.position, k);
      this.settings.mesh.rotation.set(0, this.pagePlace.rotation.y * k, 0);
      this.settings.mesh.scale.setScalar(Math.max(0.01, 0.2 + 0.8 * k));
      this.setBar.hover = hits.some((h) => h.obj === this.setBar.mesh);
      this.setBar.paint();
      this.settings.p.opacity = this.setClosing ? k : clamp(k * 1.6, 0, 1);
      this.settings.paint(now);
      if (this.setClosing && k <= 0) { this.settings.mesh.visible = false; this.setClosing = false; }
    }
  }

  paintBrand() {
    const title = this.facts.title || "";
    this.brand.paint((g, w, h) => {
      g.textBaseline = "middle"; g.textAlign = "left";
      g.font = `700 ${h * 0.5}px ${FONT.title}`; spaced(g, 0.16);
      glowText(g, title.toUpperCase(), h * 0.1, h / 2, C.hot, rgba(C.primary, 0.6), h * 0.15);
    }, title);
  }
  paintStrip(now) {
    const st = this.facts.status, ai = st?.ai, clock = this.clock?.() || "";
    const items = [];
    if (st?.venue) items.push(["i-pin", st.venue, true]); // the venue in use (issue #815)
    if (st?.persona?.display_name) items.push(["i-user", st.persona.display_name, true]);
    if (st) items.push(["i-globe", st.internet === true ? "Online" : st.internet === false ? "Offline" : "Checking", st.internet === true]);
    if (ai) items.push(["i-chip", aiText(ai), !!ai.connected && !ai.paused]);
    const wake = this.ask.wakeOn; // listening for the wake word: a small dot, separate from the core
    const from = this.allLine.visible ? STRIP_STOP / STRIP_W : 0;
    const key = JSON.stringify([items, clock, from, wake, wake && Math.floor(now / 250)]);
    this.strip.paint((g, w, h) => {
      g.textBaseline = "middle";
      // right to left: the clock, then the facts
      g.font = `${h * 0.42}px ${FONT.digits}`; g.textAlign = "right"; g.fillStyle = C.primary;
      g.fillText(clock, w - h * 0.2, h / 2);
      let x = w - h * 0.2 - g.measureText(clock).width - h * 0.75;
      if (wake) {
        g.fillStyle = rgba(C.primary, 0.15 + 0.35 * (0.5 + 0.5 * Math.cos((now / 4000) * Math.PI * 2)));
        g.beginPath(); g.arc(x - h * 0.1, h / 2, h * 0.09, 0, Math.PI * 2); g.fill();
        x -= h * 0.6;
      }
      g.font = `${FONT.linesW} ${h * 0.4}px ${FONT.lines}`;
      for (const [ico, words, ok] of items.reverse()) {
        // only the venue's name can be too long for what is left: it ends with "…"
        const text = ico === "i-pin" ? wrap(g, words, Math.max(0, x - w * from - h * 0.55), 1)[0] : words;
        const tw = g.measureText(text).width;
        g.fillStyle = ok ? C.text : C.offline; g.textAlign = "right"; g.fillText(text, x, h / 2);
        icon(g, ico, x - tw - h * 0.3, h / 2, h * 0.36, ok ? C.primary : C.offline, 1.6);
        x -= tw + h * 0.45 + h * 0.62;
      }
    }, key);
  }
  paintGear(hover) {
    this.gear.paint((g, w, h) => {
      cutRect(g, 1.5, 1.5, w - 3, h - 3, h * 0.22); // cut corners (quick job 157)
      if (hover) { g.fillStyle = rgba(C.primary, 0.16); g.fill(); }
      g.strokeStyle = hover ? C.primary : rgba(C.primary, 0.4); g.lineWidth = 3; g.stroke();
      icon(g, "i-gear", w / 2, h / 2, w * 0.5, hover ? C.hot : C.text, 1.8); // the text colour (quick job 154)
    }, hover);
  }
  /** The typed log: real lines (the latest commits, the current step), one every ~9 s. */
  stepLog(now) {
    const lines = this.logLines();
    if (lines.length && now > this.nextLog) {
      this.logRows.push({ time: this.clock?.() || "", text: lines[this.logIdx++ % lines.length], t0: now });
      while (this.logRows.length > 4) this.logRows.shift();
      this.nextLog = now + 9000;
    }
    const last = this.logRows[this.logRows.length - 1], typed = last ? Math.min(last.text.length, Math.floor((now - last.t0) / 22)) : 0;
    this.log.paint((g, w, h) => {
      const rh = h / 4;
      this.logRows.forEach((r, i, all) => {
        const y = h - (all.length - i - 0.5) * rh, cur = i === all.length - 1;
        g.globalAlpha = 0.35 + (0.65 * (i + 1)) / all.length;
        g.textBaseline = "middle"; g.textAlign = "left";
        g.font = `${rh * 0.42}px ${FONT.digits}`; g.fillStyle = rgba(C.primary, 0.8); g.fillText(r.time, 0, y);
        g.font = `${FONT.linesW} ${rh * 0.48}px ${FONT.lines}`; g.fillStyle = cur ? C.text : C.dim;
        g.fillText(cur ? r.text.slice(0, typed) : r.text, rh * 2.9, y);
      });
    }, `${this.logRows.length}|${last?.t0}|${typed}`);
  }
  logLines() {
    const c = this.facts.commits, p = this.facts.project;
    const lines = (c?.recent || []).map((x) => `git ${x.hash} ${x.subject}`);
    if (p?.available) {
      const now = p.steps.find((s) => !s.done), done = [...p.steps].reverse().find((s) => s.done);
      if (now) lines.splice(1, 0, `focus  Step ${now.n}: ${now.title}`);
      if (done) lines.splice(4, 0, `focus  Step ${done.n} done: ${done.title}`);
    }
    return lines;
  }
}

/* ---------- the screen frame, on the curve: cut corners, a raised tab top and bottom, notches ---------- */
function buildFrame() {
  const A = 52, Y = 1.08, cut = 0.07, tab = 14, tabH = 0.035, notch = 0.025, nY = 0.32;
  const pt = (az, y, r = R + 0.25) => new THREE.Vector3(Math.sin(az * DEG) * r, y, -Math.cos(az * DEG) * r);
  const arc = (a0, a1, y, n = 24) => Array.from({ length: n + 1 }, (_, i) => pt(a0 + ((a1 - a0) * i) / n, y));
  const cutA = (cut / R) / DEG, tabS = (tabH / R) / DEG;
  const top = [pt(-A, Y - cut), ...arc(-A + cutA, -tab - tabS, Y), ...arc(-tab, tab, Y + tabH, 16), ...arc(tab + tabS, A - cutA, Y), pt(A, Y - cut)];
  const bottom = top.map((p) => new THREE.Vector3(p.x, -p.y, p.z));
  const side = (s) => [pt(s * A, Y - cut), pt(s * A, nY + notch), pt(s * (A - 0.6), nY), pt(s * (A - 0.6), -nY), pt(s * A, -nY - notch), pt(s * A, -Y + cut)];
  const toSegs = (pts) => pts.slice(1).flatMap((p, i) => [pts[i], p]);
  const base = [...toSegs(top), ...toSegs(bottom), ...toSegs(side(-1)), ...toSegs(side(1))];
  const lineMat = new THREE.LineBasicMaterial({ color: new THREE.Color(C.line), transparent: true, depthWrite: false });
  const hiMat = new THREE.LineBasicMaterial({ color: new THREE.Color(C.primary), transparent: true, depthWrite: false, ...GLOW });
  const g = new THREE.Group();
  g.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(base), lineMat));
  // bright brackets on the corners and the tabs
  const hi = [];
  for (const s of [-1, 1]) for (const v of [-1, 1]) {
    const c = [pt(s * (A - 6), v * Y), pt(s * (A - cutA), v * Y), pt(s * A, v * (Y - cut)), pt(s * A, v * (Y - 0.22))];
    hi.push(...toSegs(c));
  }
  for (const v of [-1, 1]) hi.push(...toSegs(arc(-tab, tab, v * (Y + tabH), 16)));
  for (const s of [-1, 1]) hi.push(...toSegs([pt(s * (A - 0.6), nY), pt(s * (A - 0.6), -nY)]));
  g.add(new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(hi), hiMat));
  g.userData.set = (k) => { lineMat.opacity = k; hiMat.opacity = k; g.visible = k > 0.01; };
  return g;
}

/* ---------- traces: from the core to what you can press, ending on its edge with a dot; pulses run along ---------- */
export class Traces {
  constructor(D) {
    this.D = D;
    this.group = new THREE.Group();
    this.paths = []; // each: array of Vector3 (stage space)
    this.mat = new THREE.LineBasicMaterial({ color: new THREE.Color(C.line), transparent: true, depthWrite: false });
    this.dotMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(C.line), transparent: true, depthWrite: false });
    this.pulseMat = new THREE.MeshBasicMaterial({ color: new THREE.Color(C.hot), transparent: true, depthWrite: false, ...GLOW });
    this.pulses = [];
    this.next = 0;
    // up to the strip, down to the log: the hub's vertical line through the core
    this.base = [[new THREE.Vector3(0, 0.56, -D), new THREE.Vector3(0, 0.98, -D)], [new THREE.Vector3(0, -0.56, -D), new THREE.Vector3(0, -0.61, -D)]];
    this.set(this.base);
  }
  /** Replace the traces with these polylines (stage space). */
  set(paths, extra = []) {
    for (const o of [...this.group.children]) this.group.remove(o);
    this.paths = [...paths, ...extra];
    const segs = this.paths.flatMap((p) => p.slice(1).flatMap((q, i) => [p[i], q]));
    this.lines = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(segs), this.mat);
    this.group.add(this.lines);
    const dot = new THREE.CircleGeometry(0.008, 12);
    for (const p of this.paths) for (const e of [p[0], p[p.length - 1]]) { const m = new THREE.Mesh(dot, this.dotMat); m.position.copy(e); this.group.add(m); }
    this.pulses = [];
  }
  step(dt, now, show, state) {
    this.group.visible = show > 0.01;
    this.mat.opacity = show; this.dotMat.opacity = show;
    // a pulse now and then; toward the core while it thinks, away while it speaks
    if (now > this.next && this.paths.length && show > 0.5 && !minimal()) {
      const p = this.paths[Math.floor(Math.random() * this.paths.length)];
      const m = new THREE.Mesh(new THREE.CircleGeometry(0.006, 10), this.pulseMat);
      this.group.add(m);
      this.pulses.push({ m, p, k: 0, inward: state !== "speaking" });
      this.next = now + (state === "thinking" || state === "speaking" ? 600 : 2500 + Math.random() * 4000);
    }
    for (const u of [...this.pulses]) {
      u.k += dt * 0.9;
      if (u.k >= 1) { this.group.remove(u.m); this.pulses.splice(this.pulses.indexOf(u), 1); continue; }
      const k = u.inward ? 1 - u.k : u.k, pts = u.p, seg = k * (pts.length - 1), i = Math.min(pts.length - 2, Math.floor(seg));
      u.m.position.lerpVectors(pts[i], pts[i + 1], seg - i);
      this.pulseMat.opacity = show;
    }
  }
}
