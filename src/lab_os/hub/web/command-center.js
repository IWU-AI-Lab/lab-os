// The Command Center (quick job 134; the spec: docs/design/command-center.md).
//
// Items: a *device* (a computer or screen with the hub open, by its device name, or a device of the live
// list: an arm, a camera, raspbot1, the Quest) and a *screen* (one hub window of a device: one per
// monitor). A device's monitors are grouped under it by themselves; a person can group a screen under
// another device, or put it on its own, by dragging it. That, the places and what is hidden is the
// workspace's layout: only the picture, kept by the brain, never a change to a device.
//
// Highlight and focus are different: a press highlights (Ctrl or Shift adds more), in the workspace and in
// the list on the left; ⤢ focuses one device in a modal with its screens, actions, modules and settings.
// The inspector on the right (quick job 148) shows the highlighted items: one item's details, settings,
// actions and modules; for several, only the actions that apply to every item, with the number of screens
// or devices they change. Real changes carry the cast mark; workspace-only ones are dashed.
//
// The Pages list (quick job 148) has a tile for each page that can open on another screen. Drag a tile onto
// a screen or a device (in the workspace or in the list on the left) to open it there, as Open on… does.
// The drag is one "carrier" with four steps (start, move, drop, cancel) at screen coordinates: the mouse and
// touch use it through pointer events, and a webcam hand can use it later (docs/plan/ideas.md → "Hand gestures").
//
// Quick job 149: the workspace zooms to fit its items (until a person pans or zooms; Fit goes back to it), a
// device seen before but off now is a dim card that lights up when it connects, and the activity list under
// the devices shows what happened, newest first (the brain keeps it: /api/command-center/activity).
//
// The positions are plain 2D numbers in the workspace's own units, kept apart from the drawing, so a 3D
// view of the lab can use the same layout later (the spec's "keep the design open to 3D").

import { KEEP_OPEN, PAGE_GROUPS, VIEW_ICON } from "./page-groups.js";
import { PLUGINS } from "/plugins.js";
import { withRobot } from "/web/robot-list.js";
import { screenPreview, screenTitle as shows } from "/hub/screen-preview.js";
import { getLink } from "/static/link.js";
import { swipeKeys } from "./card-keys.js";

// "lab-os is off" (issue 441): on its own (not inside the hub, which says it for the page in it), the page
// watches the brain's link, as Arm Control and AI Control do. Shut down and Ctrl+C then cover it, and it
// reloads once the brain answers again.
if (window.self === window.top) getLink("monitor");

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const ico = (id) => `<svg class="ico"><use href="/web/design/icons.svg#${id}"/></svg>`;
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const POLL_MS = 1500;
const SHOT_W = 320, GAP = 24;  // workspace units (px at zoom 1); issue #456: previews 320 px wide (before: 160)
const FIT_MIN = 0.6;  // issue #456: Fit zooms out no further, so a preview stays at least 192 px wide; then pan
const KIND_ICON = { hub: "i-pc", arm: "i-arm", leader: "i-leader", camera: "i-cam", robot: "i-pi", headset: "i-headset", usb: "i-chip" };
const KIND_WORD = { hub: "Computer or screen", arm: "Arm", leader: "Leader arm", camera: "Camera", robot: "Robot", headset: "Headset", usb: "USB device" };
// the modules that match a kind of device (examples from the spec; only views the brain has are shown)
// (quick job 135: every device has Diagnostics, made to fit it: /diagnostics?show=<id>)
// (issue #477: a robot plug-in adds its own first: an arm kind's Monitor page, the Raspbot's Raspbot Control)
const KIND_MODULES = { hub: ["diagnostics"], arm: ["teleop", "ai", "diagnostics"], leader: ["teleop", "diagnostics"], robot: ["diagnostics"],
  camera: ["cameras", "diagnostics"], headset: ["teleop", "diagnostics"], usb: ["diagnostics"] };
// the Pages list: its groups, in order (a page in none goes in "Other"), the pages that cannot open on
// another screen, and the short names of the tiles (the full name is the tile's title)
const NOT_ELSEWHERE = new Set(["xr", "remote", "pages", "command"]);
// each page tile says the page's own title, as All Pages and the hub do (quick job 153: shorter names here
// made "Monitors" and "SO-101" of "Monitor" and "SO-101 Monitor")
// "This device" settings the modal can change (the rest stay in ⚙ → This device on that device)
const SETTINGS = [
  { key: "quality", label: "Level of detail", choices: [["", "Default"], ["maximal", "Maximal"], ["full", "Full"], ["reduced", "Reduced"], ["minimal", "Minimal"]] },
  { key: "voice", label: "Way in to voice", choices: [["", "Default"], ["push-to-talk", "Push-to-talk"], ["dictation", "Dictation"], ["wake word", "Wake word"]] },
];

const S = {
  hub: [], live: [], views: [], drive: {}, robots: [], startOff: new Set(), events: [], seenEvent: 0, wasOff: new Set(),
  layout: { places: {}, hidden: [], groups: {} },
  sel: new Set(), search: "", pageSearch: "", group: "",
  access: { pin: false, lock_after: 0, cards: [], readers: [], plain: {} },  // the lock (issue #785)
  view: { x: 40, y: 40, z: 1 }, autoFit: true, fitKey: "", drag: null, msg: "", msgBad: false, last: "",
};

// ---------- the brain ----------
// locked (issue #785: Lock Now in another window, Lock After, or the brain started again): this address gives the
// unlock view now
let leaving = false;
function toUnlock() {
  if (!leaving) location.replace(`/command-center${location.search}`);
  leaving = true;
}
async function getJSON(url) {
  const r = await fetch(url, { cache: "no-store" });
  if (r.status === 403 && url.startsWith("/api/command-center") && (await r.json().catch(() => ({}))).locked) toUnlock();
  if (!r.ok) throw new Error(`${r.status}`);
  return r.json();
}
async function postJSON(url, body) {
  try {
    const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const ct = r.headers.get("Content-Type") || "";
    const out = ct.includes("json") ? await r.json() : { ok: false, message: await r.text() };
    if (r.status === 403 && out.locked === true) toUnlock();
    return out;
  } catch (e) {
    return { ok: false, message: `The brain didn't answer (${e.message}).` };
  }
}
let saveTimer = 0;
function saveLayout() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(async () => {
    const r = await postJSON("/api/command-center/layout", S.layout);
    if (!r.ok) say(`The layout was not kept: ${r.message}`, true);
  }, 400);
}
function say(text, bad = false) {
  S.msg = text; S.msgBad = bad;
  renderInspector(true);
  const f = $(".veil .fsay");  // the focus window hides the inspector: it shows the message too
  if (f) { f.textContent = text; f.classList.toggle("ok", !bad); }
  // what went well goes after a few seconds; a problem stays until the next action (quick job 165: it stayed)
  clearTimeout(S.msgTimer);
  if (text && !bad) S.msgTimer = setTimeout(() => { if (S.msg === text) { S.msg = ""; renderInspector(true); const g = $(".veil .fsay"); if (g) g.textContent = ""; } }, 6000);
}

// ---------- the items ----------
function devices() {
  const out = [];
  for (const d of S.hub) {
    out.push({
      // the display name, with the device name under it; with no name, "Unnamed device" over its address key (quick job 169)
      key: `d:${d.name}`, kind: "hub", id: d.name, title: d.named ? (d.display_name || d.name) : d.title,
      // a fake device of the Simulation page (issue #564) says "Simulated" under its name, as the robots do
      sub: d.simulated ? "Simulated" : !d.named ? d.name : d.display_name && d.display_name !== d.name ? d.name : "", named: d.named, address: d.address, here: d.here,
      what: d.simulated ? "A fake device of the Simulation page." : d.here ? "The brain's own computer." : `At ${d.address || "an unknown address"}.`, hub: d,
    });
  }
  for (const d of S.live) {
    if (!d.connected || d.kind === "screen") continue;  // the screens are the hub's devices above
    // a simulated device (the test mode, issue #563) says so under its name on every card
    const kind = d.leader ? "leader" : KIND_ICON[d.kind] ? d.kind : "usb";
    out.push({ key: `l:${d.id}`, kind, id: d.id, title: d.name || d.id, sub: d.simulated ? "Simulated" : "", what: d.problem || d.what || "", bad: !!d.problem, live: d });
  }
  // a device that is off is not shown (quick job 169; quick job 149 showed it as a dim card)
  return out;
}
function screens(devs) {
  const keys = new Set(devs.map((d) => d.key));
  const out = [];
  for (const d of S.hub) {
    d.windows.forEach((w, i) => {
      const key = `s:${d.name}#${i + 1}`;
      const want = S.layout.groups[key];
      const group = want && (want === key || keys.has(want)) ? want : `d:${d.name}`;
      out.push({ key, device: d, w, n: i + 1, count: d.windows.length, group });
    });
  }
  return out;
}
const isHidden = (key) => S.layout.hidden.includes(key);
const viewTitle = (id) => S.views.find((v) => v.id === id)?.title || id;
const devTitle = (d) => (d.named ? (d.display_name || d.name) : d.title);
function resolution(w) {
  const s = w.screen || {}, r = s.ratio || 1;
  return s.width ? `${Math.round(s.width * r)} × ${Math.round(s.height * r)}` : "";
}
function matches(text) {
  const want = S.search.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const have = text.toLowerCase();
  return want.every((w) => have.includes(w));
}
const devText = (d) => `${d.title} ${d.id} ${d.sub} ${d.what} ${KIND_WORD[d.kind]}`;
const scrText = (s) => `${devTitle(s.device)} ${s.device.name} screen ${s.n} ${shows(s.w)}`;

// the screens a highlighted item stands for (a device: the screens grouped under it) and the hub
// devices it stands for (for the teleop permission)
function screensOf(key, scr) {
  if (key.startsWith("s:")) return scr.filter((s) => s.key === key);
  return scr.filter((s) => s.group === key);
}
function hubOf(key, devs, scr) {
  if (key.startsWith("s:")) {
    const s = scr.find((x) => x.key === key);
    return s ? devs.find((d) => d.key === `d:${s.device.name}`) : null;
  }
  return devs.find((d) => d.key === key && d.kind === "hub") || null;
}
// issue #777: the robots that each screen may drive: "all" (also one that is added later) or their names
const drivesOf = (d) => (d.here ? "all" : (d.address && S.drive[d.address]) || []);
const mayDrive = (d) => drivesOf(d).length > 0;
const drivesRobot = (d, robot) => drivesOf(d) === "all" || drivesOf(d).includes(robot);
const driveTitle = (d) => `May drive ${drivesOf(d) === "all" ? "all robots" : drivesOf(d).join(", ")}`;
// issue #531: every device may start lab-os from its start screen, unless the Command Center's key switch is off
const mayStart = (d) => d.here || !(d.address && S.startOff.has(d.address));
// the words of the switch: it is only an icon and a switch, so its tooltip and screen reader label say it
const START_LABEL = "May start lab-os";

// ---------- a headset in VR or AR (issue #795) ----------
// It sends its own list of the pages that it can show (`pages`: id → title; an old page there sends none). No list of
// VR pages is written here. Its hub is the view "xr".
const atHub = (w) => !w.showing || ("pages" in w && w.showing.id === "xr");
const showsPages = (w) => !w.remote || !!w.pages;
/** The pages for these screens when each one is a headset: the ones in their lists. Else null: every page. */
function headsetPages(targets) {
  return targets?.length && targets.every((s) => s.w.pages) ? Object.assign({}, ...targets.map((s) => s.w.pages)) : null;
}

// ---------- the screen lock (issue #782) ----------
// Unlocked, Visitor Lock or Fully Locked, for the whole device. A lock is only about where the screen can go. The
// brain's own computer has none: its menu does not show it.
const LOCKS = [["unlocked", "Unlocked"], ["visitor", "Visitor Lock"], ["full", "Fully Locked"]];
const lockMode = (d) => d.hub?.lock?.mode || "unlocked";
const lockName = (d) => LOCKS.find(([id]) => id === lockMode(d))[1];
/** A locked device's mark: a lock and the mode; the tooltip says the activity. `word`: with the mode's name. */
function lockMark(d, word) {
  if (d.kind !== "hub" || d.gone || !d.hub?.lock) return "";
  const title = `${lockName(d)}, to ${d.hub.lock.title}`;
  return `<span class="lck" title="${esc(title)}" role="img" aria-label="${esc(title)}">${ico("i-lock")}${word ? esc(lockName(d)) : ""}</span>`;
}
async function setScreenLock(hubs, mode) {
  const devs = hubs.filter((d) => !d.here), left = hubs.length > devs.length;
  const r = await postJSON("/api/command-center/lock", { devices: devs.map((d) => d.hub.name), mode });
  await refresh();
  say(`${r.message}${r.ok && left ? " The brain's own computer has no screen lock, so it is left out." : ""}`, !r.ok);
}

// ---------- where each device's sounds play (issue #457; it replaces mute, solo and cover) ----------
// Each card and each row of the list has a microphone button and a speaker button. The speaker button opens the
// "Plays on" list: one switch for each device. The device's answers, greeting and start sounds play on each device
// that is on. The icon says the choice with no words: a plain speaker (on itself), a speaker with an arrow (on
// another device too), red and struck through (nowhere, or Mute all), grey (a chosen device is not there: its
// sounds play on itself until it comes back). Kept in each device's settings. The Quest keeps its own sound.
// a page with no name too, under its address key (quick job 169)
const hasSound = (d) => d.kind === "hub" && !d.gone && !d.hub?.own_sound;
// the microphone (quick job 174): on (filled), this device listens for the wake word and takes a spoken question;
// off (struck through), it hears nothing, and TALK there says so. Every page of the hub, the Quest too. A device with
// no microphone (issue #457): dim and struck through, no press, and the tooltip says why.
const hasMic = (d) => d.kind === "hub" && !d.gone;
function micButton(d) {
  const none = d.hub.no_mic, off = d.hub.mic === false;
  const title = none ? `No microphone: ${none}` : off ? "Microphone off: this device hears nothing. Press to turn it on." : "Microphone on: this device listens for the wake word. Press to turn it off.";
  const cls = none ? " none" : off ? " off" : "";
  return `<button class="snd mic${cls}" type="button" data-snd="mic" title="${esc(title)}" aria-label="${none ? "No microphone" : "Microphone"}" aria-pressed="${!off && !none}"${none ? ' aria-disabled="true"' : ""}><svg class="ico" aria-hidden="true"><use href="/web/design/icons.svg#${none || off ? "i-mic-off" : "i-mic"}"/></svg></button>`;
}
// the device names (keys) where its sounds play: its choice, else itself; [] = nowhere
const playsOn = (h) => (Array.isArray(h.plays_on) ? h.plays_on : [h.name]);
const soundNames = () => devices().filter(hasSound).map((d) => d.hub.name);
const titleOf = (name) => devices().find((d) => d.hub?.name === name)?.title || name;
// "own", "out", "none" (nowhere or muted) or "gone" (a chosen device is not there)
function playState(h) {
  const on = playsOn(h), there = soundNames();
  if (h.sound === false || !on.length) return "none";
  if (on.some((n) => n !== h.name && !there.includes(n))) return "gone";
  return on.some((n) => n !== h.name) ? "out" : "own";
}
const PLAY_ICON = { own: "i-speaker", out: "i-speaker-out", none: "i-speaker-off", gone: "i-speaker-out" };
function playTitle(d) {
  const h = d.hub, st = playState(h), names = playsOn(h).map(titleOf).join(", ");
  if (h.sound === false) return "Muted (Mute all): nothing plays here. Press to choose where its sounds play.";
  if (st === "none") return "Plays nowhere. Press to choose where its sounds play.";
  if (st === "gone") return `Plays on ${names}. A chosen device is not there: its sounds play here. Press to choose.`;
  return `Plays on ${names}. Press to choose where its sounds play.`;
}
function soundButtons(d) {
  if (!hasMic(d)) return "";
  if (!hasSound(d)) return `<span class="sndg">${micButton(d)}</span>`;
  const st = playState(d.hub);
  return `<span class="sndg">${micButton(d)}<button class="snd out ${st}" type="button" data-snd="out" title="${esc(playTitle(d))}" aria-label="Plays on" aria-haspopup="true">`
    + `<svg class="ico" aria-hidden="true"><use href="/web/design/icons.svg#${PLAY_ICON[st]}"/></svg></button></span>`;
}
// the inspector and the focus window: the buttons, and what they mean now in words (quick job 167)
function soundWords(d) {
  const mic = d.hub.no_mic ? " No microphone." : d.hub.mic === false ? " Microphone off: it hears nothing." : "";
  return (hasSound(d) ? playWords(d) : "Keeps its own sound.") + mic;
}
function playWords(d) {
  const h = d.hub, st = playState(h);
  if (h.sound === false) return "Muted: nothing plays here.";
  if (st === "none") return "Plays nowhere.";
  if (st === "own") return "Plays its own sounds.";
  return `Plays on ${playsOn(h).map(titleOf).join(", ")}.`;
}
const soundBlock = (d) => `<div class="sndrow" data-dev="${esc(d.key)}">${soundButtons(d)}<span class="hint">${soundWords(d)}</span></div>`;
// the "Plays on" list: one switch for each device that is there, and for each chosen device that is not
function openPlaysOn(key, btn) {
  const d = devices().find((x) => x.key === key);
  if (!d || !hasSound(d)) return;
  const was = document.querySelector(".menu.plays");
  closeMenu();
  if (was?.dataset.dev === key) return;  // a second press closes it
  const m = document.createElement("div");
  m.className = "menu plays"; m.dataset.dev = key;
  m.setAttribute("aria-label", `${d.title} plays on`);
  const fill = () => {
    const h = d.hub, on = playsOn(h), there = soundNames();
    const names = [h.name, ...there.filter((n) => n !== h.name), ...on.filter((n) => n !== h.name && !there.includes(n))];  // itself first
    m.innerHTML = "";
    for (const name of names) {
      const b = document.createElement("button"), sel = on.includes(name) && h.sound !== false, gone = !there.includes(name);
      b.type = "button";
      b.className = `btn small perm ${sel ? "on" : "off"}${gone ? " gone" : ""}`;
      b.setAttribute("aria-pressed", String(sel));
      b.title = gone ? `${titleOf(name)} is not there` : titleOf(name);
      b.innerHTML = `<span class="pname">${esc(titleOf(name))}</span><span class="sw" aria-hidden="true"><span></span></span>`;
      b.addEventListener("click", async () => {
        const now = h.sound === false ? [] : playsOn(h);
        const next = now.includes(name) ? now.filter((n) => n !== name) : [...now, name];
        const own = next.length === 1 && next[0] === h.name;
        const r = await postJSON(`/api/hub-devices/${encodeURIComponent(h.name)}/settings`, { plays_on: own ? "" : next, sound: "" });
        if (!r.ok) return say(r.message, true);
        h.sound = r.settings.sound; h.plays_on = r.settings.plays_on ?? null;  // at once; the next poll says the same
        say(`${d.title}: ${playWords(d)}`);
        fill();
        render(true);
      });
      m.append(b);
    }
  };
  fill();
  document.body.append(m);
  const r = btn.getBoundingClientRect();
  m.style.left = `${Math.max(8, Math.min(innerWidth - m.offsetWidth - 8, r.left))}px`;
  m.style.top = `${Math.min(innerHeight - m.offsetHeight - 8, r.bottom + 4)}px`;
}
// the list's own buttons: mute or unmute every device, show or hide every item
async function muteAll() {
  const hubs = devices().filter(hasSound);
  if (!hubs.length) return;
  const all = hubs.every((d) => d.hub.sound === false);
  const results = [];  // one after another: the brain writes one file for every device
  for (const d of hubs) results.push(await postJSON(`/api/hub-devices/${encodeURIComponent(d.hub.name)}/settings`, { sound: all ? "" : false }));
  const bad = results.find((r) => !r.ok);
  await refresh();
  say(bad ? bad.message : all ? `${plural(hubs.length, "device")} not muted.` : `${plural(hubs.length, "device")} muted.`, !!bad);
  render(true);
}
function eyeAll() {
  const devs = devices(), keys = [...devs.map((d) => d.key), ...screens(devs).map((s) => s.key)];
  S.layout.hidden = S.layout.hidden.length ? [] : keys;
  saveLayout();
  render(true);
}
function renderListTools() {
  const hubs = devices().filter(hasSound), muted = hubs.length && hubs.every((d) => d.hub.sound === false);
  const m = $("#mute-all"), e = $("#eye-all"), hidden = S.layout.hidden.length > 0;
  m.hidden = !hubs.length;
  m.querySelector("span").textContent = muted ? "Unmute all" : "Mute all";
  m.title = muted ? "Let every device play sound again, where it played before" : "Mute every computer and screen (not the Quest)";
  e.querySelector("span").textContent = hidden ? "Show all" : "Hide all";
  e.querySelector("use").setAttribute("href", `/web/design/icons.svg#${hidden ? "i-eye" : "i-eye-off"}`);
  e.title = hidden ? "Show every item in the workspace" : "Hide every item from the workspace (the devices do not change)";
}
async function toggleSound(key, which, btn) {
  if (which === "out") return openPlaysOn(key, btn);
  const d = devices().find((x) => x.key === key);
  if (!d || which !== "mic" || !hasMic(d) || d.hub.no_mic) return;
  const h = d.hub;
  const r = await postJSON(`/api/hub-devices/${encodeURIComponent(h.name)}/settings`, { mic: h.mic === false ? "" : false });
  if (!r.ok) return say(r.message, true);
  h.mic = r.settings.mic !== false;  // at once; the next poll says the same
  say(h.mic ? `${d.title}'s microphone is on.` : `${d.title}'s microphone is off: it hears nothing.`);
  render(true);
}

// ---------- drawing: the preview of a screen ----------
// quick job 169: "Screen 1", "Screen 2", …, then the resolution; the device's name is on the card's head. A screen
// on its own card has no head: its device's name goes first.
function under(s, withDevice = false) {
  const d = s.device, res = resolution(s.w);
  const dev = withDevice ? `<span class="dev">${esc(devTitle(d))}</span>` : "";
  return `<div class="under">${dev}<b>Screen ${s.n}</b>${res ? `<span class="res num">${res}</span>` : ""}</div>`;
}

// ---------- the list on the left: each device, with the screens grouped under it ----------
function eye(key) {
  const off = isHidden(key);
  return `<button class="iconbtn eye${off ? "" : " on"}" type="button" title="${off ? "Show in the workspace" : "Hide from the workspace"}">${ico(off ? "i-eye-off" : "i-eye")}</button>`;
}
function devRow(d) {
  const r = document.createElement("div");
  r.className = `row${S.sel.has(d.key) ? " sel" : ""}${isHidden(d.key) ? " off" : ""}${d.gone ? " gone" : ""}${lit(d) ? " lit" : ""}`;
  r.tabIndex = 0;
  r.dataset.key = d.key;
  // the game controller comes before the name, so the "…" of a long name cannot hide it (issues #514, #531)
  const drive = d.kind === "hub" && !d.gone && mayDrive(d) ? `<span class="drv" title="${esc(driveTitle(d))}" role="img" aria-label="${esc(driveTitle(d))}">${ico("i-pad")}</span>` : "";
  // one line (quick job 166): the device name after a display name; ⤢ is on the card in the workspace
  r.title = KIND_WORD[d.kind];
  r.innerHTML = `<span class="k">${ico(KIND_ICON[d.kind])}</span><b class="dn" title="${esc(d.title)}">${drive}${lockMark(d)}<span class="nm">${esc(d.title)}${d.sub ? `<span class="sub"> ${esc(d.sub)}</span>` : ""}</span></b>`
    + soundButtons(d) + eye(d.key);
  return r;
}
function scrRow(s, under) {
  // under its own device: "Screen 2" (or what it shows, when the device has one screen); elsewhere: its device too
  const n = s.count > 1 ? `Screen ${s.n}` : "";
  const own = s.group === `d:${s.device.name}`;
  const name = own ? n || shows(s.w) : `${devTitle(s.device)}${n ? ` ${n}` : ""}`;
  const r = document.createElement("div");
  r.className = `row${under ? " scr" : ""}${S.sel.has(s.key) ? " sel" : ""}${isHidden(s.key) ? " off" : ""}`;
  r.tabIndex = 0;
  r.dataset.key = s.key;
  const sub = own && !n ? resolution(s.w) || "Screen" : shows(s.w);
  // under its device: one line, "Screen 2, Arm Control" (quick job 161: compact)
  r.innerHTML = `<span class="k">${ico(VIEW_ICON[s.w.showing?.id] || "i-screen")}</span>`
    + (under ? `<b title="${esc(`${name}, ${sub}`)}">${esc(name)}<span class="sub">, ${esc(sub)}</span></b>` : `<b title="${esc(name)}">${esc(name)}</b>`)
    + eye(s.key)
    + (under ? "" : `<small>${esc(sub)}</small>`);
  return r;
}
function renderLists(devs, scr) {
  const dl = $("#devices");
  dl.innerHTML = "";
  const lone = scr.filter((s) => s.group === s.key);
  // the same order as the workspace: screens' devices, screens on their own, the other devices
  for (const item of itemOrder(devs, lone)) {
    if (item.device) { if (matches(scrText(item))) dl.append(scrRow(item, false)); continue; }
    const mine = scr.filter((s) => s.group === item.key && s.key !== s.group && matches(scrText(s)));
    if (!mine.length && !matches(devText(item))) continue;
    if (!mine.length) { dl.append(devRow(item)); continue; }
    // a device and its screens in one group: a line joins the device to each screen (quick job 161)
    const g = document.createElement("div");
    g.className = "dgrp";
    g.append(devRow(item), ...mine.map((s) => scrRow(s, true)));
    dl.append(g);
  }
  if (!dl.children.length) dl.innerHTML = `<div class="empty">${devs.length ? "No device or screen matches the search." : "No device is connected."}</div>`;
  $("#dev-count").textContent = `${plural(devs.length, "device")}, ${plural(scr.length, "screen")}`;
  renderListTools();
}

// ---------- the Pages list ----------
function pages(only = null) {
  let views = [{ id: "hub", title: "The Hub" }, ...S.views].filter((v) => !NOT_ELSEWHERE.has(v.id));
  if (only) views = views.filter((v) => Object.hasOwn(only, v.id));
  const groups = PAGE_GROUPS.map(([name, ids]) => [name, ids.map((id) => views.find((v) => v.id === id)).filter(Boolean)]);
  const known = new Set(PAGE_GROUPS.flatMap(([, ids]) => ids));
  groups.push(["Other", views.filter((v) => !known.has(v.id))]);
  return groups.filter(([, vs]) => vs.length);
}
function pageFade() {
  const list = $("#pages");
  list.classList.toggle("more", list.scrollHeight > list.clientHeight + list.scrollTop + 2);
}
$("#pages").addEventListener("scroll", pageFade);
new ResizeObserver(pageFade).observe($("#pages"));
function renderPages() {
  const box = $("#pages"), want = S.pageSearch.trim().toLowerCase();
  const only = headsetPages(selectedScreens(screens(devices())));
  S.pagesFor = JSON.stringify(only);
  box.innerHTML = "";
  for (const [name, vs] of pages(only)) {
    const shown = vs.filter((v) => !want || `${v.title} ${name}`.toLowerCase().includes(want));
    if (!shown.length) continue;
    box.insertAdjacentHTML("beforeend", `<div class="grp">${esc(name)}</div>`);
    const tiles = document.createElement("div");
    tiles.className = "tiles";
    for (const v of shown) {
      tiles.insertAdjacentHTML("beforeend", `<div class="tile" tabindex="0" role="button" data-view="${esc(v.id)}"`
        + ` title="${esc(v.title)}: press it to open it on the highlighted screens, or drag it onto a screen or a device">${ico(VIEW_ICON[v.id] || "i-test")}<span>${esc(v.title)}</span></div>`);
    }
    box.append(tiles);
  }
  if (!box.children.length) box.innerHTML = `<div class="empty">No page matches the search.</div>`;
  markTiles();
  pageFade();
}
// the screens that the highlight stands for, or null when an item has no screen (quick job 167)
function selectedScreens(scr) {
  if (!S.sel.size) return null;
  const out = new Map();
  for (const k of S.sel) {
    const mine = screensOf(k, scr);
    if (!mine.length) return null;
    for (const s of mine) out.set(s.key, s);
  }
  return [...out.values()];
}
const pageOf = (w) => (atHub(w) ? "hub" : w.showing.id);
function shownPage(targets) {
  const ids = new Set(targets.map((s) => pageOf(s.w)));
  return ids.size === 1 ? [...ids][0] : "";
}
// the tile of the page the highlighted screens show is marked; it follows a change from another device
function markTiles() {
  const targets = selectedScreens(screens(devices())), now = targets ? shownPage(targets) : "";
  for (const t of document.querySelectorAll("#pages .tile")) t.classList.toggle("on", !!now && t.dataset.view === now);
}
// a press on a page opens it at once on the highlighted screens (quick job 167; before, it chose the page for Open)
function choosePage(id) {
  const targets = selectedScreens(screens(devices()));
  if (!targets) return say(S.sel.size ? "Only a screen, or a device with screens, can show a page." : "Press a screen first, then the page. Or drag the page onto a screen.", true);
  openOn(targets, id);
}
const SHUT_KEY = "lab-os-command-center-pages-shut";
function shutPages(shut) {
  $("#pages-card").classList.toggle("shut", shut);
  $("#pages-shut").setAttribute("aria-expanded", String(!shut));
  try { localStorage.setItem(SHUT_KEY, shut ? "1" : ""); } catch { /* private mode: not kept */ }
}
$("#pages-shut").addEventListener("click", () => shutPages(!$("#pages-card").classList.contains("shut")));
$("#page-search").addEventListener("input", (e) => { S.pageSearch = e.target.value; renderPages(); });
try { shutPages(!!localStorage.getItem(SHUT_KEY)); } catch { /* not kept */ }

// ---------- drag a page onto a screen or a device: one carrier for every kind of pointer ----------
// start(view, x, y) lifts a page, move(x, y) follows the pointer and marks the target under it, drop(x, y)
// opens the page there (as Open on… does), cancel() puts it back. x and y are screen coordinates, so a
// webcam hand (hover, close the hand, move, open the hand) can call the same steps later.
function dropTargetAt(x, y) {
  for (const el of document.elementsFromPoint(x, y)) {
    const t = el.closest?.("#stage .shot, #stage .node, #devices .row");
    if (t) return t;
  }
  return null;
}
const carry = {
  view: "", ghost: null, over: null,
  start(view, x, y) {
    this.cancel();
    this.view = view;
    const v = pages().flatMap(([, vs]) => vs).find((p) => p.id === view);
    this.ghost = document.createElement("div");
    this.ghost.className = "tile ghost";
    this.ghost.innerHTML = `${ico(VIEW_ICON[view] || "i-test")}<span>${esc(v?.title || view)}</span>`;
    document.body.append(this.ghost);
    this.move(x, y);
  },
  move(x, y) {
    if (!this.view) return;
    this.ghost.style.left = `${x + 8}px`; this.ghost.style.top = `${y + 8}px`;
    const t = dropTargetAt(x, y);
    if (t !== this.over) { this.over?.classList.remove("drop"); t?.classList.add("drop"); this.over = t; }
  },
  drop(x, y) {
    const view = this.view, t = this.view ? dropTargetAt(x, y) : null;
    this.cancel();
    if (view && t) openPageOn(view, t.dataset.key);
  },
  cancel() {
    this.over?.classList.remove("drop");
    this.ghost?.remove();
    this.view = ""; this.ghost = null; this.over = null;
  },
};
// the mouse and touch: a press and a move of a few pixels lifts the page; a press alone chooses it
let press = null;
$("#pages").addEventListener("pointerdown", (e) => {
  const tile = e.target.closest(".tile");
  if (!tile || e.button !== 0) return;
  press = { view: tile.dataset.view, sx: e.clientX, sy: e.clientY, id: e.pointerId, moved: false };
  tile.setPointerCapture(e.pointerId);
});
$("#pages").addEventListener("pointermove", (e) => {
  if (!press || e.pointerId !== press.id) return;
  if (matchMedia("(max-width: 1100px)").matches) return; // the other panels are behind their tabs
  if (!press.moved && Math.hypot(e.clientX - press.sx, e.clientY - press.sy) < 6) return;
  if (!press.moved) { press.moved = true; carry.start(press.view, e.clientX, e.clientY); } else carry.move(e.clientX, e.clientY);
});
$("#pages").addEventListener("pointerup", (e) => {
  if (!press || e.pointerId !== press.id) return;
  const p = press;
  press = null;
  if (p.moved) carry.drop(e.clientX, e.clientY);
  else choosePage(p.view);
});
$("#pages").addEventListener("pointercancel", () => { press = null; carry.cancel(); });
$("#pages").addEventListener("keydown", (e) => {
  const tile = e.target.closest(".tile");
  if (tile && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); choosePage(tile.dataset.view); }
});
// a page dropped on an item: on its screens (a device: the screens grouped under it)
function openPageOn(view, key) {
  const devs = devices(), scr = screens(devs);
  const targets = screensOf(key, scr);
  const name = key.startsWith("s:") ? "That screen" : devs.find((d) => d.key === key)?.title || "That device";
  if (!targets.length) return say(`${name} has no screen with the hub open.`, true);
  return view === "hub" ? backToHub(targets) : openOn(targets, view);
}

// ---------- the workspace ----------
// Issue #456: a new item takes the first free spot (top row first, then left to right) and never covers
// another item, or the place of a hidden one. A person may still drag an item onto another.
const sizes = new Map();  // each item's last size in workspace units: [w, h]
const hits = (a, b, gap = GAP) => a.x < b.x + b.w + gap && b.x < a.x + a.w + gap && a.y < b.y + b.h + gap && b.y < a.y + a.h + gap;
function boxOf(el) {
  const [x, y] = S.layout.places[el.dataset.key] || [el.offsetLeft, el.offsetTop];
  return { x, y, w: el.offsetWidth, h: el.offsetHeight };
}
function freeSpot(w, h, others, rowWidth) {
  const xs = [0, ...others.map((o) => o.x + o.w + GAP)], ys = [0, ...others.map((o) => o.y + o.h + GAP)];
  const spots = [];
  for (const y of ys) for (const x of xs) if (x === 0 || x + w <= rowWidth) spots.push({ x, y });
  spots.sort((a, b) => a.y - b.y || a.x - b.x);
  for (const p of spots) if (!others.some((o) => hits({ ...p, w, h }, o))) return p;
  return { x: 0, y: Math.max(0, ...others.map((o) => o.y + o.h + GAP)) };
}
function placeNew(els) {
  const rowWidth = Math.max(340, ($("#ws").clientWidth - 60) / Math.min(1, S.view.z));
  const others = [...$("#stage").children].filter((el) => !els.includes(el)).map(boxOf);
  for (const key of S.layout.hidden) {
    const at = S.layout.places[key], size = sizes.get(key);
    if (at && size) others.push({ x: at[0], y: at[1], w: size[0], h: size[1] });
  }
  for (const el of els) {
    const w = el.offsetWidth, h = el.offsetHeight, p = freeSpot(w, h, others, rowWidth);
    el.style.left = `${p.x}px`; el.style.top = `${p.y}px`;
    S.layout.places[el.dataset.key] = [p.x, p.y];
    others.push({ ...p, w, h });
  }
  if (els.length) saveLayout();
}
// a card that grew by itself (a new screen under its device) moves the items it covers now to free spots
function moveCovered() {
  const els = [...$("#stage").children], covered = [];
  for (const el of els) {
    const was = sizes.get(el.dataset.key);
    if (!was || (el.offsetWidth <= was[0] && el.offsetHeight <= was[1])) continue;
    const now = boxOf(el), before = { ...now, w: was[0], h: was[1] };
    for (const o of els) {
      if (o === el || covered.includes(o)) continue;
      const box = boxOf(o);
      if (hits(now, box, 0) && !hits(before, box, 0)) covered.push(o);
    }
  }
  placeNew(covered);
  for (const el of els) sizes.set(el.dataset.key, [el.offsetWidth, el.offsetHeight]);
}
// screens' devices first, then screens on their own, then the other devices, then the ones off now (the
// order new ones get places in, and the list's order)
function itemOrder(devs, lone) {
  const on = devs.filter((d) => !d.gone);
  return [...on.filter((d) => d.kind === "hub"), ...lone, ...on.filter((d) => d.kind !== "hub"), ...devs.filter((d) => d.gone)];
}
// an item that was off a moment ago and is connected now lights up once
const lit = (d) => !d.gone && S.wasOff.has(d.key);
function renderWorkspace(devs, scr) {
  const stage = $("#stage");
  const lone = scr.filter((s) => s.group === s.key);
  stage.innerHTML = "";
  const fresh = [];
  const put = (el, key) => {
    el.tabIndex = 0;
    const at = S.layout.places[key];
    if (at && !(S.wasOff.has(key) && !el.classList.contains("gone"))) { el.style.left = `${at[0]}px`; el.style.top = `${at[1]}px`; } else fresh.push(el);
    stage.append(el);
  };
  for (const item of itemOrder(devs, lone)) {
    if (isHidden(item.key)) continue;
    if (item.device) {  // a screen on its own
      const el = document.createElement("div");
      el.className = `node lone${S.sel.has(item.key) ? " sel" : ""}${matches(scrText(item)) ? "" : " dim"}`;
      el.dataset.key = item.key;
      el.append(shotEl(item));
      put(el, item.key);
      continue;
    }
    const d = item;
    const el = document.createElement("div");
    el.className = `node${S.sel.has(d.key) ? " sel" : ""}${matches(devText(d)) ? "" : " dim"}${d.gone ? " gone" : ""}${lit(d) ? " lit" : ""}`;
    el.dataset.key = d.key;
    const mine = scr.filter((s) => s.group === d.key && !isHidden(s.key));
    // the game controller keeps its space when it may not drive, so the card keeps one size (issues #445, #531)
    const may = !d.gone && mayDrive(d);
    const drive = d.kind === "hub" ? `<span class="drv${may ? "" : " off"}"${may ? ` title="${esc(driveTitle(d))}" role="img" aria-label="${esc(driveTitle(d))}"` : ' aria-hidden="true"'}>${ico("i-pad")}</span>` : "";
    el.innerHTML = `<div class="head"><span class="k">${ico(KIND_ICON[d.kind])}</span><span class="nm"><b>${esc(d.title)}</b>${d.sub ? `<small>${esc(d.sub)}</small>` : ""}</span>${drive}${lockMark(d, true)}<span class="grow"></span>`
      + soundButtons(d)
      + (d.gone ? "" : `<button class="iconbtn more" type="button" title="Settings and actions">⋯</button>`
        + `<button class="iconbtn foc" type="button" title="Focus: its screens, actions and modules">${ico("i-open")}</button>`) + `</div>`
      + (mine.length || d.gone ? "" : `<div class="what${d.bad ? " bad" : ""}">${esc(d.what || KIND_WORD[d.kind])}</div>`);
    if (mine.length) {
      const row = document.createElement("div");
      row.className = "shots";
      for (const s of mine) row.append(shotEl(s));
      el.append(row);
    }
    put(el, d.key);
  }
  placeNew(fresh);
  moveCovered();
  applyView();
}
function shotEl(s) {
  const el = document.createElement("div");
  el.className = `shot${S.sel.has(s.key) ? " sel" : ""}${matches(scrText(s)) ? "" : " dim"}`;
  el.tabIndex = 0;
  el.dataset.key = s.key;
  el.innerHTML = screenPreview(s.w, SHOT_W) + under(s, s.group === s.key);
  return el;
}
function applyView() {
  $("#stage").style.transform = `translate(${S.view.x}px, ${S.view.y}px) scale(${S.view.z})`;
}
function fit(glide = false) {
  const nodes = [...$("#stage").children];
  if (!nodes.length || !$("#ws").clientWidth) return;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const n of nodes) {
    const x = n.offsetLeft, y = n.offsetTop;
    x0 = Math.min(x0, x); y0 = Math.min(y0, y);
    x1 = Math.max(x1, x + n.offsetWidth); y1 = Math.max(y1, y + n.offsetHeight);
  }
  const ws = $("#ws").getBoundingClientRect(), pad = 30;
  // Keep previews at their native size when the workspace has room.
  const z = Math.max(FIT_MIN, Math.min(1, (ws.width - 2 * pad) / (x1 - x0), (ws.height - 2 * pad) / (y1 - y0)));
  S.view = { z, x: pad - x0 * z + Math.max(0, (ws.width - 2 * pad - (x1 - x0) * z) / 2), y: pad - y0 * z + Math.max(0, (ws.height - 2 * pad - (y1 - y0) * z) / 2) };
  if (glide) {  // issue #456: Fit glides there
    const stage = $("#stage");
    stage.classList.add("glide");
    clearTimeout(fit.timer);
    fit.timer = setTimeout(() => stage.classList.remove("glide"), 400);
  }
  applyView();
}
// fit again when items come or go, or the workspace changes size, until a person pans or zooms
function autoFit(force = false, glide = false) {
  const r = $("#ws").getBoundingClientRect();
  const key = `${[...$("#stage").children].map((n) => n.dataset.key).join(" ")}|${Math.round(r.width)}x${Math.round(r.height)}`;
  if (!force && (!S.autoFit || key === S.fitKey)) return;
  S.fitKey = key;
  fit(glide);
}
new ResizeObserver(() => autoFit()).observe($("#ws"));

// ---------- highlight, drag, pan, zoom ----------
let multi = false;
for (const control of document.querySelectorAll("#multi, .multi")) control.onclick = () => {
  multi = !multi;
  for (const b of document.querySelectorAll("#multi, .multi")) {
    b.setAttribute("aria-pressed", String(multi));
    b.querySelector(".lbl").textContent = multi ? "Selecting multiple" : "Select multiple";  // one size (quick job 169)
  }
  $("#ws").classList.toggle("multi-on", multi);
};
$(".cc-tabs").onclick = (event) => {
  const tab = event.target.closest("button");
  if (!tab) return;
  $(".cc").dataset.panel = tab.textContent;
  for (const b of $(".cc-tabs").children) b.setAttribute("aria-pressed", String(b === tab));
  if (tab.textContent === "Pages") shutPages(false);
  render(true);
};
function pick(key, add) {
  if (add || multi) S.sel.has(key) ? S.sel.delete(key) : S.sel.add(key);
  else if (S.sel.size === 1 && S.sel.has(key)) S.sel.clear();
  else S.sel = new Set([key]);
  S.msg = "";
  render(true);
}
function wsPoint(e) {
  const r = $("#ws").getBoundingClientRect();
  return { x: (e.clientX - r.left - S.view.x) / S.view.z, y: (e.clientY - r.top - S.view.y) / S.view.z };
}
function nodeUnder(e, not) {
  for (const el of document.elementsFromPoint(e.clientX, e.clientY)) {
    const n = el.closest?.(".node");
    if (n && n.dataset.key !== not && !n.classList.contains("lone")) return n;
  }
  return null;
}
// issue #456: a pan glides on after the release and slows down, so moving around feels light
let glide = 0;
function stopGlide() { cancelAnimationFrame(glide); glide = 0; $("#stage").classList.remove("glide"); }
function glideOn(vx, vy) {
  let last = performance.now();
  const step = (now) => {
    const dt = Math.min(48, now - last), slow = 0.94 ** (dt / 16);
    last = now;
    S.view.x += vx * dt; S.view.y += vy * dt;
    vx *= slow; vy *= slow;
    applyView();
    glide = Math.hypot(vx, vy) > 0.02 ? requestAnimationFrame(step) : 0;
  };
  glide = requestAnimationFrame(step);
}
$("#ws").addEventListener("pointerdown", (e) => {
  if (e.button !== 0 || e.target.closest("button")) return;
  stopGlide();
  const shot = e.target.closest(".shot"), node = e.target.closest(".node");
  const p = wsPoint(e);
  if (shot && !node?.classList.contains("lone")) {
    S.drag = { kind: "shot", key: shot.dataset.key, sx: e.clientX, sy: e.clientY, moved: false, el: shot, add: e.ctrlKey || e.metaKey || e.shiftKey };
  } else if (node) {
    const [x, y] = S.layout.places[node.dataset.key] || [0, 0];
    S.drag = { kind: "node", key: node.dataset.key, sx: e.clientX, sy: e.clientY, ox: x - p.x, oy: y - p.y, moved: false, el: node, add: e.ctrlKey || e.metaKey || e.shiftKey, lone: node.classList.contains("lone") };
  } else {
    S.drag = { kind: "pan", sx: e.clientX, sy: e.clientY, vx: S.view.x, vy: S.view.y, moved: false, trail: [[e.timeStamp, e.clientX, e.clientY]] };
    $("#ws").classList.add("panning");
  }
  $("#ws").setPointerCapture(e.pointerId);
});
$("#ws").addEventListener("pointermove", (e) => {
  const d = S.drag;
  if (!d) return;
  if (!d.moved && Math.hypot(e.clientX - d.sx, e.clientY - d.sy) < 5) return;
  d.moved = true;
  if (d.kind === "pan") {
    S.autoFit = false;
    S.view.x = d.vx + e.clientX - d.sx; S.view.y = d.vy + e.clientY - d.sy;
    d.trail.push([e.timeStamp, e.clientX, e.clientY]);
    if (d.trail.length > 6) d.trail.shift();
    applyView();
  } else if (d.kind === "node") {
    const p = wsPoint(e);
    S.layout.places[d.key] = [Math.round(p.x + d.ox), Math.round(p.y + d.oy)];
    d.el.style.left = `${S.layout.places[d.key][0]}px`; d.el.style.top = `${S.layout.places[d.key][1]}px`;
    if (d.lone) markDrop(nodeUnder(e, d.key));
  } else {
    if (!d.ghost) {
      d.ghost = d.el.cloneNode(true);
      d.ghost.classList.add("ghost");
      d.ghost.style.width = `${d.el.getBoundingClientRect().width}px`;
      document.body.append(d.ghost);
      d.el.style.opacity = "0.3";
    }
    d.ghost.style.left = `${e.clientX - 20}px`; d.ghost.style.top = `${e.clientY - 20}px`;
    markDrop(nodeUnder(e, null));
  }
});
function markDrop(n) {
  document.querySelectorAll(".node.drop").forEach((x) => x !== n && x.classList.remove("drop"));
  n?.classList.add("drop");
}
$("#ws").addEventListener("pointerup", (e) => {
  const d = S.drag;
  S.drag = null;
  $("#ws").classList.remove("panning");
  markDrop(null);
  if (!d) return;
  if (!d.moved) {
    if (d.kind === "pan") { if (S.sel.size) { S.sel.clear(); S.msg = ""; render(true); } return; }
    return pick(d.key, d.add);
  }
  if (d.kind === "pan") {  // the speed of the last moves (px per ms); none after a stop of 80 ms
    const [t0, x0, y0] = d.trail[0], [t1, x1, y1] = d.trail.at(-1), dt = t1 - t0;
    if (dt > 0 && e.timeStamp - t1 < 80) glideOn((x1 - x0) / dt, (y1 - y0) / dt);
    return;
  }
  if (d.kind === "node") {
    const target = d.lone ? nodeUnder(e, d.key) : null;
    if (target) groupUnder([d.key], target.dataset.key);
    saveLayout();
    return render(true);
  }
  if (d.kind === "shot") {
    d.ghost?.remove();
    const target = nodeUnder(e, null);
    if (target) groupUnder([d.key], target.dataset.key);
    else {  // on its own, where it was dropped
      const p = wsPoint(e);
      S.layout.groups[d.key] = d.key;
      S.layout.places[d.key] = [Math.round(p.x - 20), Math.round(p.y - 20)];
    }
    saveLayout();
    render(true);
  }
});
$("#ws").addEventListener("wheel", (e) => {
  e.preventDefault();
  stopGlide();
  const r = $("#ws").getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  S.autoFit = false;
  const z = Math.max(0.2, Math.min(2.6, S.view.z * Math.exp(-e.deltaY * 0.0015)));
  S.view.x = mx - ((mx - S.view.x) * z) / S.view.z;
  S.view.y = my - ((my - S.view.y) * z) / S.view.z;
  S.view.z = z;
  applyView();
}, { passive: false });
$("#ws").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  const key = e.target.closest("[data-key]")?.dataset.key;
  if (!b || !key) return;
  const node = e.target.closest(".node")?.dataset.key || key;
  if (b.classList.contains("foc")) focus(node);
  else if (b.classList.contains("more")) openMenu(node, b);
  else if (b.dataset.snd) toggleSound(node, b.dataset.snd, b);
});
$("#devices").addEventListener("click", (e) => {
  const row = e.target.closest(".row");
  if (!row) return;
  const key = row.dataset.key;
  if (e.target.closest(".eye")) return hide([key], !isHidden(key));
  const snd = e.target.closest(".snd");
  if (snd) return toggleSound(key, snd.dataset.snd, snd);
  pick(key, e.ctrlKey || e.metaKey || e.shiftKey);
});
$(".cc").addEventListener("keydown", (e) => {
  if (!e.target.matches("[data-key]") || !["Enter", " "].includes(e.key)) return;
  e.preventDefault();
  const selector = e.target.closest("#devices") ? "#devices" : "#stage";
  const key = e.target.dataset.key;
  pick(key, e.ctrlKey || e.metaKey || e.shiftKey);
  $(selector).querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus();
});
$("#search").addEventListener("input", (e) => { S.search = e.target.value; render(true); });
$("#fit").addEventListener("click", () => { stopGlide(); placeNew([...$("#stage").children]); S.autoFit = true; autoFit(true, true); });
$("#eye-all").addEventListener("click", eyeAll);
$("#mute-all").addEventListener("click", muteAll);

// ---------- workspace-only changes ----------
function hide(keys, yes) {
  const set = new Set(S.layout.hidden);
  for (const k of keys) yes ? set.add(k) : set.delete(k);
  S.layout.hidden = [...set];
  if (yes) keys.forEach((k) => S.sel.delete(k));
  saveLayout();
  render(true);
}
function groupUnder(keys, target) {
  for (const k of keys) {
    if (!k.startsWith("s:")) continue;
    const own = `d:${k.slice(2).split("#")[0]}`;
    if (target === own) delete S.layout.groups[k];
    else S.layout.groups[k] = target;
    delete S.layout.places[k];
  }
}

// ---------- real changes ----------
async function openOn(targets, view) {
  if (!view) return say("Choose a page first: press it in Pages, or drag it onto a screen.", true);
  if (view === "hub") return backToHub(targets);
  const said = [];
  let done = 0;
  for (const s of targets) {
    const r = await postJSON("/api/hub-devices/open", { module: view, device: s.device.name, window: s.w.id, from: "the Command Center" });
    if (r.ok) done++;
    else said.push(`${devTitle(s.device)}: ${r.message}`);
  }
  await refresh();
  if (done) said.unshift(`${viewTitle(view)} is open on ${plural(done, "screen")}.`);
  say(said.join(" "), done < targets.length);
}
async function backToHub(targets) {
  if (targets.every((t) => atHub(t.w))) return say(`${plural(targets.length, "screen")} already ${targets.length === 1 ? "shows" : "show"} the hub.`);
  const said = [];
  for (const s of targets.filter((t) => !atHub(t.w))) {
    const r = await postJSON("/api/hub-devices/close", { device: s.device.name, window: s.w.id });
    if (!r.ok) said.push(`${devTitle(s.device)}: ${r.message}`);
  }
  await refresh();
  say(said.length ? said.join(" ") : `Back to the hub on ${plural(targets.length, "screen")}.`, !!said.length);
}
// one start for every start screen (quick job 139): all of them, or the highlighted ones
async function startScreens(targets = null) {
  const r = await postJSON("/api/hub-devices/start", targets ? { windows: targets.map((s) => s.w.id) } : {});
  await refresh();
  say(r.message || "It did not start.", !r.ok);
}
$("#start-all").addEventListener("click", () => startScreens());
// back to the start screen, as ⏻ → Back to the start screen does there (quick job 168)
async function toStartScreen(targets) {
  const r = await postJSON("/api/hub-devices/idle", { windows: targets.map((s) => s.w.id) });
  await refresh();
  say(r.message || "They did not go back to the start screen.", !r.ok);
}
// every screen that is not in use back to the start screen (quick jobs 167, 168): the hub and the pages that only
// show information go; the pages that drive a robot and the Command Center itself stay
const toIdleAll = (scr) => scr.filter((s) => s.w.stage !== "start" && !s.w.remote && !KEEP_OPEN.has(s.w.showing?.id));
$("#all-idle").addEventListener("click", () => {
  const targets = toIdleAll(screens(devices()));
  if (targets.length) toStartScreen(targets);
});
// `robot`: a name, or "all" for All Robots
async function setDrive(hubs, robot, allowed) {
  const addresses = [...new Set(hubs.filter((d) => !d.here && d.address).map((d) => d.address))];
  const r = await postJSON("/api/command-center/drive", { addresses, robot, allowed });
  if (!r.ok) return say(r.message, true);
  S.drive = r.drive_from;
  const what = robot !== "all" ? robot : allowed ? "every robot, also one that is added later" : "a robot";
  say(`${plural(hubs.length, "device")} ${allowed ? "may" : "may not"} drive ${what} now. Its open pages follow at once.`);
  render(true);
}
// issue #531: may a tap or a card swipe on its start screen start lab-os (Start All always works)
async function setStart(hubs, allowed) {
  const addresses = [...new Set(hubs.filter((d) => !d.here && d.address).map((d) => d.address))];
  const r = await postJSON("/api/command-center/start", { addresses, allowed });
  if (!r.ok) return say(r.message, true);
  S.startOff = new Set(r.start_off);
  say(`${plural(hubs.length, "device")} ${allowed ? "may start lab-os from its start screen now." : "may not start lab-os from its start screen now. Start All still starts it."}`);
  render(true);
}

// issue #785: may this device's card reader open the Command Center (off at first)? The number comes only from the
// hub's secure address, so a device at the plain one gets the steps to open it.
const READER_LABEL = "Its Card Reader Opens the Command Center";
const mayRead = (d) => S.access.readers.includes(d.address);
async function setReader(hubs, allowed) {
  const addresses = [...new Set(hubs.map((d) => d.address))];
  const r = await postJSON("/api/command-center/access/reader", { addresses, allowed });
  if (!r.ok) return say(r.message, true);
  S.access = r;
  say(allowed ? `A card swiped on ${plural(hubs.length, "device")} can open the Command Center now.` : `A card swiped on ${plural(hubs.length, "device")} cannot open the Command Center now.`);
  render(true);
}
function readerHint(d) {
  if (!(d.address in S.access.plain)) return "";
  const url = S.access.plain[d.address];
  return url ? `The card reader needs the secure address. On this device, open ${url}. If the browser shows a warning, select Advanced, then Proceed.`
    : "The card reader needs a secure page. The brain has no secure address now. Start it with --host 0.0.0.0.";
}

// ---------- the actions for some items: only the ones that apply to every item ----------
function actionsFor(keys, devs, scr) {
  const acts = [];
  const targets = [], seen = new Set();
  let allScreens = true;
  for (const k of keys) {
    const mine = screensOf(k, scr);
    if (!mine.length) allScreens = false;
    // a Phone Remote shows no pages and has no start screen (issue #542): no page or start actions for it. A headset
    // shows pages, and has no start actions (issue #795)
    for (const s of mine) if (!seen.has(s.key) && showsPages(s.w)) { seen.add(s.key); targets.push(s); }
  }
  if (allScreens && targets.length) {
    const one = targets.length === 1, n = plural(targets.length, "screen");
    // the page list opens the page at once, with no Open button (quick job 167)
    acts.push({ kind: "page", part: "screen", real: true, targets, title: one ? "The page this screen shows: choose another to open it there" : `The page ${n} show: choose another to open it on them`, run: (view) => openOn(targets, view) });
    const busy = targets.filter((t) => !atHub(t.w)), m = plural(busy.length, "screen");
    if (busy.length) acts.push({ part: "screen", real: true, icon: "i-back", label: one ? "Back to the hub" : `Hub on ${m}`, title: `Close what ${m} show: back to the hub`, run: () => backToHub(busy) });
    const waiting = targets.filter((t) => t.w.stage === "start"), st = plural(waiting.length, "screen");
    if (waiting.length) acts.push({ part: "screen", real: true, icon: "i-power", label: one ? "Start" : `Start ${st}`, title: `Start the start screen on ${st}`, run: () => startScreens(waiting) });
    const started = targets.filter((t) => t.w.stage !== "start" && !t.w.remote), sd = plural(started.length, "screen");
    if (started.length) acts.push({ part: "screen", real: true, icon: "i-power", label: one ? "Start screen" : `Start screen on ${sd}`, title: `Put ${sd} back on the start screen`, run: () => toStartScreen(started) });
  }
  const hubs = [...new Map(keys.map((k) => hubOf(k, devs, scr)).map((d) => [d?.key, d])).values()];
  // May drive (issue #777): All Robots, or a switch for each robot. May start (issue #531): an icon with no words (a
  // key). With several devices, some on: a press turns all on. The brain's own computer always may: on and fixed.
  if (hubs.length && hubs.every((d) => d && !d.gone && (d.here || d.address))) {
    const fixed = hubs.every((d) => d.here);
    const stateOf = (may) => (hubs.every(may) ? "on" : hubs.some(may) ? "some" : "off");
    const switches = [["all", "All Robots", (d) => drivesOf(d) === "all"], ...S.robots.map((name) => [name, name, (d) => drivesRobot(d, name)])]
      .map(([robot, label, may]) => ({ label, state: stateOf(may), run: () => setDrive(hubs, robot, stateOf(may) !== "on") }));
    acts.push({ kind: "drive", perm: true, real: true, fixed, switches });
    acts.push({ kind: "start", perm: true, real: true, state: stateOf(mayStart), fixed, icon: "i-startkey", label: START_LABEL, run: () => setStart(hubs, stateOf(mayStart) !== "on") });
  }
  // the screen lock, beside them; the brain's own computer has none and is left out
  if (hubs.length && hubs.every((d) => d && !d.gone) && hubs.some((d) => !d.here)) {
    const modes = new Set(hubs.filter((d) => !d.here).map(lockMode));
    acts.push({ kind: "lock", perm: true, real: true, mode: modes.size === 1 ? [...modes][0] : "", run: (mode) => setScreenLock(hubs, mode) });
  }
  // its card reader (issue #785): another computer that shows the hub
  if (hubs.length && hubs.every((d) => d && !d.gone && !d.here && d.address && d.hub.windows.some((w) => !w.remote))) {
    const all = hubs.every(mayRead), some = hubs.some(mayRead);
    acts.push({ kind: "reader", perm: true, real: true, state: all ? "on" : some ? "some" : "off", hint: hubs.length === 1 ? readerHint(hubs[0]) : "", run: () => setReader(hubs, !all) });
  }
  if (keys.every((k) => k.startsWith("s:"))) {
    acts.push({ kind: "group", label: "Group under", run: (target) => { groupUnder(keys, target); saveLayout(); render(true); } });
    if (keys.some((k) => S.layout.groups[k])) acts.push({ label: "Ungroup", title: "Back under its own device", run: () => { keys.forEach((k) => { delete S.layout.groups[k]; delete S.layout.places[k]; }); saveLayout(); render(true); } });
  }
  acts.push({ label: keys.length > 1 ? `Hide ${keys.length}` : "Hide", title: "Hide from the workspace (the device does not change)", run: () => hide(keys, true) });
  return acts;
}
// the page list shows what the screens show now, and follows a change from another device (quick job 167)
function pageOptions(targets) {
  const now = shownPage(targets), all = pages(headsetPages(targets)).flatMap(([, vs]) => vs);
  const opts = all.map((v) => `<option value="${esc(v.id)}"${v.id === now ? " selected" : ""}>${esc(v.title)}</option>`);
  if (!now) opts.unshift(`<option value="" selected disabled>Different pages</option>`);
  else if (!all.some((v) => v.id === now)) {  // a page that cannot open elsewhere (the Command Center itself)
    const title = targets[0].w.showing?.title || viewTitle(now);
    opts.unshift(`<option value="${esc(now)}" selected disabled>${esc(title)}</option>`);
  }
  return opts.join("");
}
function pageSelect(targets) {
  return `<select aria-label="Page it shows" data-wins="${esc(targets.map((s) => s.w.id).join(" "))}">${pageOptions(targets)}</select>`;
}
function syncPageSelects() {
  const scr = screens(devices());
  for (const sel of document.querySelectorAll("select[data-wins]")) {
    if (sel === document.activeElement) continue;  // a person is choosing in it
    const ids = sel.dataset.wins.split(" "), targets = scr.filter((s) => ids.includes(s.w.id));
    if (targets.length) sel.innerHTML = pageOptions(targets);
  }
}
function groupSelect(devs) {
  const opts = devs.filter((d) => !isHidden(d.key)).map((d) => `<option value="${esc(d.key)}"${d.key === S.group ? " selected" : ""}>${esc(d.title)}</option>`);
  return `<select aria-label="Device to group under"><option value="">Choose a device…</option>${opts.join("")}</select>`;
}
function actButtons(box, acts, devs, after = () => {}) {
  for (const a of acts) {
    const wrap = document.createElement("span");
    wrap.style.display = "contents";
    if (a.kind === "page") {  // a list only: a choice opens the page at once (quick job 167)
      wrap.innerHTML = pageSelect(a.targets);
      const sel = wrap.querySelector("select");
      sel.classList.add("pagesel");
      sel.title = a.title;
      sel.addEventListener("change", () => { if (sel.value) { a.run(sel.value); after(); } });
      box.append(wrap);
      continue;
    }
    if (a.kind === "lock") {
      const field = document.createElement("label");
      field.className = "lockf";
      field.title = "Keep the device on what it shows now. Everything there works as before.";
      const mixed = a.mode ? "" : `<option value="" selected disabled>Different locks</option>`;
      field.innerHTML = `${ico("i-lock")}<span>Screen Lock</span><select aria-label="Screen Lock">${mixed}${LOCKS.map(([id, name]) => `<option value="${id}"${id === a.mode ? " selected" : ""}>${name}</option>`).join("")}</select>`;
      const sel = field.querySelector("select");
      sel.addEventListener("change", () => { const mode = sel.value; sel.blur(); a.run(mode); after(); });
      box.append(field);
      continue;
    }
    if (a.kind === "drive") {
      const field = document.createElement("div");
      field.className = "drives";
      field.setAttribute("role", "group");
      field.setAttribute("aria-label", "May Drive");
      field.innerHTML = `<p class="cap" title="All Robots includes a robot that is added later. Every screen can always press STOP.">${ico("i-pad")}<span>May Drive</span></p>`;
      for (const s of a.switches) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = `btn small perm ${s.state}`;
        b.setAttribute("aria-pressed", s.state === "on" ? "true" : s.state === "some" ? "mixed" : "false");
        b.disabled = a.fixed;
        b.innerHTML = `<span>${esc(s.label)}</span><span class="sw" aria-hidden="true"><span></span></span>`;
        b.addEventListener("click", () => { s.run(); after(); });
        field.append(b);
      }
      box.append(field);
      continue;
    }
    if (a.kind === "reader") {
      const field = document.createElement("div");
      field.className = "rdr";
      field.innerHTML = `<button type="button" class="btn small perm ${a.state}" aria-pressed="${a.state === "on" ? "true" : a.state === "some" ? "mixed" : "false"}"><span>${READER_LABEL}</span><span class="sw" aria-hidden="true"><span></span></span></button>${a.hint ? `<p class="hint">${esc(a.hint)}</p>` : ""}`;
      field.querySelector("button").addEventListener("click", () => { a.run(); after(); });
      box.append(field);
      continue;
    }
    if (a.perm) {  // an icon and an on/off switch, no words (issue #531): one size in every state
      const b = document.createElement("button");
      b.type = "button";
      b.className = `btn small perm ${a.kind} ${a.state}`;
      b.setAttribute("aria-pressed", a.state === "on" ? "true" : a.state === "some" ? "mixed" : "false");
      b.setAttribute("aria-label", a.label);
      b.disabled = a.fixed;
      b.title = a.label;
      b.innerHTML = `${ico(a.icon)}<span class="sw" aria-hidden="true"><span></span></span>`;
      b.addEventListener("click", () => { a.run(); after(); });
      box.append(b);
      continue;
    }
    if (a.kind === "group") {
      wrap.innerHTML = groupSelect(devs);
      const sel = wrap.querySelector("select");
      sel.addEventListener("change", () => { S.group = sel.value; });
    }
    const b = document.createElement("button");
    b.type = "button";
    b.className = `btn small${a.real ? "" : " virtual"}`;
    b.innerHTML = `${a.real ? ico("i-cast") : ""}${a.icon && !a.real ? ico(a.icon) : ""}${esc(a.label)}`;
    if (a.title) b.title = a.title;
    b.addEventListener("click", () => {
      const sel = wrap.querySelector("select");
      if (a.kind === "group" && !sel.value) return say("Choose a device first.", true);
      a.run(sel?.value);
      after();
    });
    wrap.append(b);
    box.append(wrap);
  }
}
// ---------- the inspector: the highlighted items' details, settings, actions and modules ----------
const factsHTML = (rows) => `<dl class="facts">${rows.filter(([, v]) => v).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>`;
function deviceFacts(d) {
  if (d.gone) return [["Kind", KIND_WORD[d.kind]], ["Connected", "Not now"], ["Last seen", d.lastSeen]];
  return [["Kind", KIND_WORD[d.kind]], ["What", d.what], ["Connected", d.live?.via || (d.kind === "hub" ? "The hub is open" : "")], ["Address", d.address || ""]];
}
// a device's robot plug-in (by its devices.yaml kind): its modules, and an arm's Monitor page (quick job 147)
function pluginModules(d) {
  const kind = String(d.live?.model || "");
  const p = PLUGINS.find((x) => x.kinds.includes(kind) || (x.monitor && x.monitor.models.includes(kind)));
  if (!p) return [];
  return [...(d.kind === "arm" && p.monitor ? [`monitor-${p.monitor.id}`] : []), ...(d.kind === "leader" ? [] : p.modules)];
}
// the modules that match a device: its plug-in's first, then its kind's
function modulesOf(d) {
  const own = pluginModules(d);
  return [...own, ...(KIND_MODULES[d.kind] || [])].map((id) => S.views.find((v) => v.id === id)).filter((v) => v?.page)
    .map((v) => (v.id === "diagnostics" ? { ...v, page: `${v.page}?show=${encodeURIComponent(d.id)}` }
      : d.kind === "robot" && own.includes(v.id) ? { ...v, page: withRobot(v.page, d.id) } : v)); // its page, with this robot (issue #781)
}
function moduleButtons(box, mods) {
  for (const v of mods) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "btn small virtual";
    b.innerHTML = `${ico(VIEW_ICON[v.id] || "i-test")}${esc(v.title)}`;
    b.title = "Open it here, in the Command Center";
    b.addEventListener("click", () => openModule(v));
    box.append(b);
  }
}
let inspected = "";
// the inspector (quick job 167, clearer): the name, then the page its screens show, the sound, the actions, the
// modules, the settings, and the details last
function renderInspector(force = false) {
  const box = $("#insp > .in"), devs = devices(), scr = screens(devs);
  const keys = [...S.sel].filter((k) => devs.some((d) => d.key === k) || scr.some((s) => s.key === k));
  // a person typing or choosing in the inspector keeps it, until the highlight changes
  const now = keys.join(" ");
  if (!force && now === inspected && box.contains(document.activeElement) && document.activeElement.matches("input, select")) return;
  inspected = now;
  box.innerHTML = `<h2>${ico("i-test")}Inspector</h2>`;
  const msg = S.msg ? `<p class="msg${S.msgBad ? "" : " ok"}">${esc(S.msg)}</p>` : "";
  if (!keys.length) {
    box.insertAdjacentHTML("beforeend", `<p class="hint">Press a device or a screen, in the list or the workspace, to see it here. Then press a page in Pages to open it there, or drag a page onto a screen. Select multiple, Ctrl or Shift adds more. ⤢ opens one device.</p>${msg}`);
    return;
  }
  const part = (title, html = "") => {
    const el = document.createElement("div");
    el.className = "part";
    el.innerHTML = `${title ? `<h3>${title}</h3>` : ""}${html}`;
    box.append(el);
    return el;
  };
  const acts = actionsFor(keys, devs, scr);
  const one = keys.length === 1 ? keys[0] : "";
  const d = one && devs.find((x) => x.key === one);
  const s = one && scr.find((x) => x.key === one);
  if (d) {
    box.insertAdjacentHTML("beforeend", `<div class="who">${ico(KIND_ICON[d.kind])}<b title="${esc(d.title)}">${esc(d.title)}</b>`
      + (d.gone ? "" : `<button class="iconbtn foc" type="button" title="Focus: its screens, actions and modules">${ico("i-open")}</button>`) + `</div>`
      + `<p class="hint">${esc([KIND_WORD[d.kind], d.sub].filter(Boolean).join(", "))}</p>`);
  } else if (s) {
    box.insertAdjacentHTML("beforeend", `<div class="who">${ico("i-screen")}<b>${esc(devTitle(s.device))}${s.count > 1 ? `, screen ${s.n}` : ""}</b>`
      + `<button class="iconbtn foc" type="button" title="Focus: its device's screens, actions and modules">${ico("i-open")}</button></div>`
      + `<p class="hint">Screen</p>`);
  } else {
    box.insertAdjacentHTML("beforeend", `<div class="who"><b class="count">${plural(keys.length, "item")}</b></div><p class="hint">Only the actions that apply to every item.</p>`);
  }
  if (msg) box.insertAdjacentHTML("beforeend", msg);
  // the permissions first (issues #445, #531, #777): the one place that says, and changes, which robots it may drive
  // and whether it may start lab-os
  const perms = acts.filter((a) => a.perm);
  if (perms.length) actButtons(part("", `<div class="acts perms"></div>`).querySelector(".acts"), perms, devs);
  const screenActs = acts.filter((a) => a.part === "screen");
  if (screenActs.length) {
    const n = screenActs[0].targets.length;
    const el = part(n > 1 ? `Page on ${plural(n, "screen")}` : "Page", `<div class="acts"></div>`);
    actButtons(el.querySelector(".acts"), screenActs, devs);
  }
  const sd = d || (s && devs.find((x) => x.key === `d:${s.device.name}`));
  const sw = sd && hasMic(sd) ? (hasSound(sd) ? "Microphone and Sound" : "Microphone") : "";  // quick job 174
  if (sw) part(s ? `${sw} (${esc(sd.title)})` : sw, soundBlock(sd));
  const ab = part("Actions", `<div class="acts"></div>`).querySelector(".acts");
  actButtons(ab, acts.filter((a) => a.part !== "screen" && !a.perm), devs);
  const clear = document.createElement("button");
  clear.type = "button"; clear.className = "btn small virtual"; clear.textContent = "Clear";
  clear.title = "Highlight nothing";
  clear.addEventListener("click", () => { S.sel.clear(); S.msg = ""; render(true); });
  ab.append(clear);
  const mods = d ? modulesOf(d) : [];
  if (mods.length) moduleButtons(part("Modules", `<div class="acts"></div>`).querySelector(".acts"), mods);
  if (d && d.kind === "hub" && d.named && !d.gone) fillSettings(part("Settings"), d);
  if (d) part("Details", factsHTML(deviceFacts(d)));
  else if (s) part("Details", factsHTML([["Shows", shows(s.w)], ["From", s.w.showing && s.w.from ? s.w.from : ""], ["Resolution", resolution(s.w)], ["Device", s.device.name]]));
  box.querySelector(".who .foc")?.addEventListener("click", () => focus(one));
}
// the microphone and the speaker in the inspector and the focus window
for (const where of ["#insp", "body"]) {
  $(where).addEventListener("click", (e) => {
    const b = e.target.closest(".sndrow .snd");
    if (!b || (where === "body" && !b.closest(".veil"))) return;
    toggleSound(b.closest("[data-dev]").dataset.dev, b.dataset.snd, b);
  });
}

// ---------- the ⋯ menu: one item's settings and actions, without highlighting it ----------
function closeMenu() { document.querySelector(".menu")?.remove(); }
function openMenu(key, btn) {
  closeMenu();
  const devs = devices(), scr = screens(devs);
  const m = document.createElement("div");
  m.className = "menu";
  const foc = document.createElement("button");
  foc.type = "button"; foc.className = "btn small virtual icon-only"; foc.innerHTML = ico("i-open");
  foc.title = "Focus: its screens, actions and modules"; foc.setAttribute("aria-label", "Focus"); // an icon, no word (issue #447)
  foc.addEventListener("click", () => { closeMenu(); focus(key); });
  m.append(foc);
  actButtons(m, actionsFor([key], devs, scr), devs, closeMenu);
  document.body.append(m);
  const r = btn.getBoundingClientRect();
  m.style.left = `${Math.min(innerWidth - m.offsetWidth - 8, r.left)}px`;
  m.style.top = `${Math.min(innerHeight - m.offsetHeight - 8, r.bottom + 4)}px`;
}
document.addEventListener("pointerdown", (e) => { if (!e.target.closest(".menu, .more, .snd.out")) closeMenu(); });

// ---------- focus: one device in a modal ----------
// Quick job 167: a grid. The screens on the top row, left to right, each with its controls on its right; under
// them three equal columns: Modules, Facts, and Actions (with the sound and the settings).
let focused = "", focusOrigin = null;
function closeFocus() {
  document.querySelector(".veil")?.remove();
  stopAdding();  // the Access window closed (issue #785)
  focused = "";
  if (focusOrigin?.isConnected) focusOrigin.focus();
  focusOrigin = null;
}
const controlsIn = (el) => [...el.querySelectorAll("button:enabled, select:enabled, input:enabled")];
// drawn again when the brain's lists change (another device opened a page), unless a person is choosing in it
function refreshFocus() {
  const veil = $(".veil"), a = document.activeElement;
  if (!focused || !veil || (veil.contains(a) && a.matches("input, select"))) return;
  focus(focused, true);
}
async function focus(key, keep = false) {
  closeMenu();
  const devs = devices(), scr = screens(devs);
  const d = devs.find((x) => x.key === key);
  if (!d) {
    const s = scr.find((x) => x.key === key);  // a screen on its own: its own device
    return s ? focus(`d:${s.device.name}`, keep) : undefined;
  }
  const old = $(".veil");
  const at = keep && old ? controlsIn(old).indexOf(document.activeElement) : -1;
  if (!focused) focusOrigin = document.activeElement;
  focused = key;
  old?.remove();
  const veil = document.createElement("div");
  veil.className = "veil";
  const mine = scr.filter((s) => s.device.name === d.id && d.kind === "hub");
  const mods = modulesOf(d);
  const settings = d.kind === "hub" && d.named && !d.gone;
  veil.innerHTML = `<div class="card modal" role="dialog" aria-label="${esc(d.title)}"><div class="in">
    <div class="top"><h2>${ico(KIND_ICON[d.kind])}${esc(d.title)}${d.sub ? ` <small class="hint">${esc(d.sub)}</small>` : ""}</h2>
      <button class="btn small" type="button" data-close aria-label="Close focus window">×</button></div>
    <p class="msg fsay${S.msgBad ? "" : " ok"}">${esc(S.msg)}</p>
    ${mine.length ? `<div class="fscreens" id="f-shots"></div>` : ""}
    <div class="fgrid">
      <div><h3>Modules</h3>${mods.length ? `<div class="mods" id="f-mods"></div>` : `<p class="hint">No module for this device.</p>`}</div>
      <div><h3>Facts</h3>${factsHTML(deviceFacts(d))}</div>
      <div id="f-actions"><h3>Actions</h3><div class="mods"></div>
        ${hasMic(d) ? `<h3>${hasSound(d) ? "Microphone and Sound" : "Microphone"}</h3>${soundBlock(d)}` : ""}
        ${settings ? `<div id="f-settings"></div>` : ""}</div>
    </div></div></div>`;
  veil.addEventListener("pointerdown", (e) => { if (e.target === veil) closeFocus(); });
  veil.querySelector("[data-close]").addEventListener("click", closeFocus);
  document.body.append(veil);
  veil.addEventListener("keydown", (e) => {
    if (e.key !== "Tab") return;
    const controls = controlsIn(veil);
    const first = controls[0], last = controls.at(-1);
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });
  const shots = veil.querySelector("#f-shots");
  for (const s of mine) {
    const el = document.createElement("div");
    el.className = "fscr";
    const from = s.w.showing && s.w.from ? `<p class="hint">Opened from ${esc(s.w.from)}.</p>` : "";
    el.innerHTML = `<div class="shot">${screenPreview(s.w, 288)}${under(s)}</div><div class="fctl"><h3>Shows</h3><div class="do"></div>${from}</div>`;
    actButtons(el.querySelector(".do"), actionsFor([s.key], devs, scr).filter((a) => a.part === "screen"), devs);
    shots.append(el);
  }
  const acts = actionsFor([key], devs, scr).filter((a) => !(mine.length && a.part === "screen"));
  actButtons(veil.querySelector("#f-actions .mods"), acts, devs);
  if (mods.length) moduleButtons(veil.querySelector("#f-mods"), mods);
  if (settings) fillSettings(veil.querySelector("#f-settings"), d);
  const controls = controlsIn(veil);
  (at >= 0 && controls[at] ? controls[at] : keep ? null : veil.querySelector("[data-close]"))?.focus();
}
// the settings come with the device list the page polls (issue #445): they show at once. Before, each one waited
// for its own request, and a redraw while it waited threw the answer away, so Settings waited for the next one too.
function fillSettings(box, d) {
  drawSettings(box, d, d.hub?.settings || {});
}
function drawSettings(box, d, values) {
  const h = `<h3>Settings</h3><div class="field"><span>Display name</span><input type="text" maxlength="40" data-k="display_name" value="${esc(values.display_name || "")}" placeholder="${esc(d.id)}"></div>`
    + SETTINGS.map((f) => {
      const now = String(values[f.key] ?? "");
      return `<div class="field"><span>${esc(f.label)}</span><select data-k="${f.key}">${f.choices.map(([v, t]) => `<option value="${esc(v)}"${v === now ? " selected" : ""}>${esc(t)}</option>`).join("")}</select></div>`;
    }).join("")
    + `<p class="msg" id="f-msg"></p>`;
  box.innerHTML = h;
  const send = async (k, v) => {
    const r = await postJSON(`/api/hub-devices/${encodeURIComponent(d.id)}/settings`, { [k]: v });
    $("#f-msg", box).textContent = r.ok ? "" : r.message;
    if (r.ok && d.hub) d.hub.settings = r.settings || { ...d.hub.settings, [k]: v };
    if (r.ok && k === "display_name") refresh();
  };
  box.querySelector('[data-k="display_name"]').addEventListener("change", (e) => send("display_name", e.target.value.trim()));
  for (const sel of box.querySelectorAll("select")) sel.addEventListener("change", () => send(sel.dataset.k, sel.value));
  box.querySelector("h3").insertAdjacentHTML("beforeend", ` <svg class="ico" aria-label="Changes the device"><use href="/web/design/icons.svg#i-cast"/></svg>`);
}

// ---------- access (issue #785): the PIN, Lock After and the cards ----------
const ACCESS = "/api/command-center/access";
const LOCK_AFTER = [[0, "Never"], [5, "5 minutes"], [10, "10 minutes"], [30, "30 minutes"], [60, "60 minutes"]];
let adding = null;  // Add a Card: {id, swiped, message}
const newId = () => Array.from(crypto.getRandomValues(new Uint32Array(3)), (n) => n.toString(36)).join("");
function showLock() { $("#lock-now").hidden = !S.access.pin; }
const accessBox = () => $(".veil .modal.access > .in");
function openAccess() {
  closeMenu();
  closeFocus();
  focusOrigin = document.activeElement;
  const veil = document.createElement("div");
  veil.className = "veil";
  veil.innerHTML = `<div class="card modal access" role="dialog" aria-label="Access"><div class="in"></div></div>`;
  veil.addEventListener("pointerdown", (e) => { if (e.target === veil) closeFocus(); });
  document.body.append(veil);
  adding = null;
  drawAccess();
  accessBox().querySelector("[data-close]").focus();
}
/** `form`: "pin" = the fields for a new PIN are open. */
function drawAccess({ form = "", message = "" } = {}) {
  const box = accessBox(), a = S.access;
  if (!box) return;
  const cards = a.cards.map((c) => `<div class="crd" data-card="${esc(c.id)}"><input type="text" maxlength="40" value="${esc(c.name)}" aria-label="Name of the card">
      <label class="opens"><input type="checkbox" role="switch"${c.opens ? " checked" : ""}>Opens the Command Center</label>
      <button class="btn small" type="button" data-remove>Remove</button></div>`).join("");
  const add = !adding ? `<div class="line"><button class="btn small" type="button" id="a-add"${a.pin ? "" : " disabled"}>Add a Card</button>${a.pin ? "" : `<span class="hint">Set a PIN first.</span>`}</div>`
    : adding.swiped ? `<form class="line" id="a-name"><input type="text" maxlength="40" placeholder="Name of the card" aria-label="Name of the new card"><label class="opens"><input type="checkbox" role="switch" checked>Opens the Command Center</label>
        <button class="btn small primary" type="submit">Save</button><button class="btn small" type="button" id="a-stop">Cancel</button></form>`
      : `<div class="line"><span>Swipe the card now.</span><button class="btn small" type="button" id="a-stop">Cancel</button></div>`;
  box.innerHTML = `<div class="top"><h2>${ico("i-key")}Access</h2><button class="btn small" type="button" data-close aria-label="Close the Access window">×</button></div>
    <p class="msg" id="a-msg" role="status">${esc(message || adding?.message || "")}</p>
    <div class="part"><h3>PIN</h3>${form === "pin" ? `<form class="line" id="a-pin"><input class="pin" type="text" inputmode="numeric" maxlength="8" autocomplete="off" placeholder="New PIN (4 to 8 digits)" aria-label="New PIN">
        <input class="pin" type="text" inputmode="numeric" maxlength="8" autocomplete="off" placeholder="The same PIN again" aria-label="The same PIN again">
        <button class="btn small primary" type="submit">Save</button><button class="btn small" type="button" id="a-nopin">Cancel</button></form>`
      : `<div class="line"><button class="btn small" type="button" id="a-set">${a.pin ? "Change PIN" : "Set PIN"}</button>${a.pin ? `<button class="btn small" type="button" id="a-rem">Remove PIN</button>` : ""}</div>`}
      <p class="hint">${a.pin ? "The Command Center opens with the PIN or a card." : "With no PIN, the Command Center opens for each person at this computer."}</p></div>
    <div class="part"><label class="lockf"><span>Lock After</span><select id="a-after"${a.pin ? "" : " disabled"}>${LOCK_AFTER.map(([v, t]) => `<option value="${v}"${v === a.lock_after ? " selected" : ""}>${t}</option>`).join("")}</select></label>
      <p class="hint">With no input in the Command Center for this time, it locks.</p></div>
    <div class="part"><h3>Cards</h3>${cards || `<p class="hint">No cards.</p>`}${add}</div>`;
  const on = (sel, ev, f) => box.querySelector(sel)?.addEventListener(ev, f);
  on("[data-close]", "click", closeFocus);
  on("#a-set", "click", () => { stopAdding(); drawAccess({ form: "pin" }); box.querySelector("#a-pin input").focus(); });
  on("#a-nopin", "click", () => drawAccess());
  on("#a-pin", "submit", (e) => {
    e.preventDefault();
    const [one, two] = [...e.target.querySelectorAll("input")].map((i) => i.value);
    if (!/^[0-9]{4,8}$/.test(one)) return tellAccess("A PIN has 4 to 8 digits.");
    if (one !== two) return tellAccess("The two PINs are not the same.");
    changeAccess("pin", { pin: one });
  });
  on("#a-rem", "click", () => changeAccess("pin", { pin: "" }));
  on("#a-after", "change", (e) => changeAccess("lock-after", { minutes: Number(e.target.value) }));
  on("#a-add", "click", () => { adding = { id: newId(), swiped: false, message: "" }; drawAccess(); askCard(adding); });
  on("#a-stop", "click", () => { stopAdding(); drawAccess(); });
  on("#a-name", "submit", async (e) => {
    e.preventDefault();
    const [name, opens] = e.target.querySelectorAll("input"), mine = adding;
    const r = await postJSON(`${ACCESS}/add`, { id: mine.id, name: name.value, opens: opens.checked });
    if (!r.ok) return tellAccess(r.message);
    if (adding === mine) adding = null;
    S.access = r;
    drawAccess();
  });
  for (const row of box.querySelectorAll(".crd")) {
    const cid = row.dataset.card, [name, opens] = row.querySelectorAll("input");
    name.addEventListener("change", () => changeAccess("card", { id: cid, name: name.value }));
    opens.addEventListener("change", () => changeAccess("card", { id: cid, opens: opens.checked }));
    row.querySelector("[data-remove]").addEventListener("click", () => changeAccess("card", { id: cid, remove: true }));
  }
}
function tellAccess(text) { const m = $("#a-msg"); if (m) m.textContent = text; }
async function changeAccess(what, body) {
  const r = await postJSON(`${ACCESS}/${what}`, body);
  if (!r.ok) return what === "card" ? drawAccess({ message: r.message }) : tellAccess(r.message);
  S.access = r;
  showLock();
  if (!r.pin) stopAdding();
  if (!adding?.swiped) drawAccess();  // a person who types a card's name keeps it
}
// Add a Card: the question every second says that this window waits (as the unlock view does)
async function askCard(mine, card = "") {
  if (adding !== mine) return;
  if (!accessBox()) return stopAdding();  // the window closed
  const seen = document.visibilityState === "visible";
  const r = seen || mine.swiped ? await postJSON(`${ACCESS}/add`, card ? { id: mine.id, card } : { id: mine.id }) : { ok: true, message: mine.message };
  if (adding !== mine) return;
  if (!r.ok) { adding = null; return drawAccess({ message: r.message }); }
  if ((r.swiped && !mine.swiped) || (r.message || "") !== mine.message) {
    mine.swiped = !!r.swiped;
    mine.message = r.message || "";
    drawAccess();
    $("#a-name input")?.focus();
  }
  if (!card && !mine.swiped) setTimeout(() => askCard(mine), 1000);
}
function stopAdding() {
  if (!adding) return;
  const { id } = adding;
  adding = null;
  postJSON(`${ACCESS}/add`, { id, on: false });
}
addEventListener("keydown", swipeKeys({ active: () => !!adding && !adding.swiped && !!accessBox(), onSwipe: (number) => askCard(adding, number) }), true);
$("#access").addEventListener("click", openAccess);
$("#lock-now").addEventListener("click", async () => {
  const r = await postJSON(`${ACCESS}/lock-now`, {});
  if (r.ok) toUnlock(); else say(r.message, true);
});
// Lock After counts from the last input here, also in a page that is open inside this one
const INPUT_MS = 10_000;
let inputTimer = 0, inputAgain = false;
function sawInput() {
  if (!S.access.pin || leaving) return;
  if (inputTimer) { inputAgain = true; return; }
  inputAgain = false;
  postJSON(`${ACCESS}/input`, {});
  inputTimer = setTimeout(() => { inputTimer = 0; if (inputAgain) sawInput(); }, INPUT_MS);
}
function hearInput(win) {
  for (const ev of ["pointerdown", "pointermove", "keydown", "wheel"]) win.addEventListener(ev, sawInput, { capture: true, passive: true });
}
hearInput(window);
$("#module-frame").addEventListener("load", () => { try { hearInput($("#module-frame").contentWindow); } catch { /* another origin */ } });

// ---------- a module: in a modal here, or in its own window ----------
function openModule(v) {
  $("#module-title").textContent = v.title;
  $("#module-frame").src = v.page;
  $("#module").hidden = false;
  $("#module-own").onclick = () => { window.open(v.page, `lab-os-page-${v.page}`); closeModule(); };
}
function closeModule() { $("#module").hidden = true; $("#module-frame").src = "about:blank"; $("#module-pback").hidden = true; }
$("#module-back").addEventListener("click", closeModule);
// the page's Back beside × (issue #446): a page marks its own Back with data-hub-back (Diagnostics: one
// device → all the devices); while that is hidden, Back closes the page as × does
const pageBack = () => { try { return $("#module-frame").contentDocument?.querySelector("[data-hub-back]"); } catch { return null; } };
$("#module-frame").addEventListener("load", () => {
  const b = pageBack();
  if (b) b.ownerDocument.body.classList.add("back-in-hub");
  $("#module-pback").hidden = !b;
});
$("#module-pback").addEventListener("click", () => { const b = pageBack(); if (b && !b.hidden) b.click(); else closeModule(); });
addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  // the hub around this page closes the whole module unless this page closed something (quick job 154)
  if (carry.view || !$("#module").hidden || document.querySelector(".menu, .veil") || S.sel.size) e.preventDefault();
  if (carry.view) { press = null; carry.cancel(); } else if (!$("#module").hidden) closeModule();
  else if (document.querySelector(".menu")) closeMenu();
  else if (document.querySelector(".veil")) closeFocus();
  else if (S.sel.size) { S.sel.clear(); render(true); }
});

// ---------- the panels' sizes (quick job 169): drag a line between two panels; a double click puts it back ----------
// --lw / --rw: the left and right columns' widths; --ah: Activity's height; --ph: the Pages list's height
const SIZES_KEY = "lab-os-command-center-sizes";
const SIZE_LIMITS = { lw: [180, 520], rw: [200, 560], ah: [70, 600], ph: [90, 760] };
function setSize(k, px) {
  const [lo, hi] = SIZE_LIMITS[k];
  $(".cc").style.setProperty(`--${k}`, `${Math.round(Math.max(lo, Math.min(hi, px)))}px`);
}
try { for (const [k, v] of Object.entries(JSON.parse(localStorage.getItem(SIZES_KEY)) || {})) if (SIZE_LIMITS[k]) setSize(k, v); } catch { /* not kept */ }
function keepSizes() {
  const out = {}, st = $(".cc").style;
  for (const k of Object.keys(SIZE_LIMITS)) { const v = parseFloat(st.getPropertyValue(`--${k}`)); if (v) out[k] = v; }
  try { localStorage.setItem(SIZES_KEY, JSON.stringify(out)); } catch { /* private mode: not kept */ }
}
for (const g of document.querySelectorAll(".gut")) {
  const k = g.dataset.size;
  g.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    g.setPointerCapture(e.pointerId);
    g.classList.add("on");
    const move = (ev) => {
      const cc = $(".cc").getBoundingClientRect(), left = $(".left").getBoundingClientRect(), right = $(".right").getBoundingClientRect();
      if (k === "lw") setSize(k, ev.clientX - cc.left);
      else if (k === "rw") setSize(k, cc.right - ev.clientX);
      else if (k === "ah") setSize(k, left.bottom - ev.clientY);
      else if (k === "ph") setSize(k, ev.clientY - right.top);
    };
    const up = () => { g.classList.remove("on"); g.removeEventListener("pointermove", move); g.removeEventListener("pointerup", up); keepSizes(); };
    g.addEventListener("pointermove", move);
    g.addEventListener("pointerup", up);
  });
  g.addEventListener("dblclick", () => { $(".cc").style.removeProperty(`--${k}`); keepSizes(); });
  g.addEventListener("keydown", (e) => {  // the arrow keys move it too
    const step = { ArrowLeft: -16, ArrowRight: 16, ArrowUp: -16, ArrowDown: 16 }[e.key];
    if (!step) return;
    e.preventDefault();
    const box = (k === "lw" ? $(".left") : k === "rw" ? $(".right") : k === "ah" ? $("#act-card") : $("#pages-card")).getBoundingClientRect();
    const now = k === "lw" || k === "rw" ? box.width : box.height;
    setSize(k, now + (k === "rw" || k === "ah" ? -step : step));
    keepSizes();
  });
}

// ---------- the loop ----------
function render(force = false) {
  const devs = devices(), scr = screens(devs);
  const now = JSON.stringify([S.hub, S.live.map((d) => [d.id, d.connected, d.name, d.what, d.problem]), S.drive, S.robots, [...S.startOff], S.access.readers, S.access.plain]);
  if (!force && now === S.last) return;
  S.last = now;
  for (const k of [...S.sel]) if (!devs.some((d) => d.key === k) && !scr.some((s) => s.key === k)) S.sel.delete(k);
  renderLists(devs, scr);
  $("#start-all").hidden = !scr.some((s) => s.w.stage === "start");
  if (!S.drag && $("#ws").clientWidth) renderWorkspace(devs, scr);
  if (!document.querySelector(".menu")) renderInspector(force);
  $("#all-idle").hidden = !toIdleAll(scr).length;
  refreshFocus();
  if (!press && S.pagesFor !== JSON.stringify(headsetPages(selectedScreens(scr)))) renderPages();  // a headset's own list
  syncPageSelects();  // the ⋯ menu's list, and any list a person was choosing in
  markTiles();
  if ($("#stage").children.length) requestAnimationFrame(() => autoFit());
  S.wasOff = new Set(devs.filter((d) => d.gone).map((d) => d.key));
}
// ---------- the activity list: what happened, newest first ----------
function renderActivity() {
  const box = $("#activity");
  if (!S.events.length) { box.innerHTML = `<div class="empty">Nothing yet. Devices that connect and pages that open show here.</div>`; return; }
  const icon = { device: "i-net", page: "i-screen", stop: "i-stop" };
  const newest = S.events[0].t;
  box.innerHTML = S.events.map((e) => {
    const t = new Date(e.t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
    return `<div class="ev ev-${esc(e.kind)}${e.t > S.seenEvent && S.seenEvent ? " new" : ""}"><time>${t}</time>${ico(icon[e.kind] || "i-test")}<span>${esc(e.text)}</span></div>`;
  }).join("");
  S.seenEvent = newest;
}
async function refresh() {
  try {
    const [hub, live, act, access] = await Promise.all([getJSON("/api/hub-devices"), getJSON("/api/live-devices"), getJSON("/api/command-center/activity"), getJSON(ACCESS)]);
    S.access = access;
    showLock();
    S.hub = hub.devices || []; S.live = live.devices || [];
    render();
    if (JSON.stringify(act.events?.[0] || null) !== JSON.stringify(S.events[0] || null) || !$("#activity").children.length) {
      S.events = act.events || [];
      renderActivity();
    }
  } catch (e) {
    say(`The brain didn't answer (${e.message}). Trying again.`, true);
  }
}
async function start() {
  try {
    const [hub, cc] = await Promise.all([getJSON("/api/hub"), getJSON("/api/command-center")]);
    S.views = hub.views || [];
    renderPages();
    S.layout = cc.layout || S.layout;
    S.drive = cc.drive_from || {};
    S.robots = cc.robots || [];
    S.startOff = new Set(cc.start_off || []);
  } catch (e) {
    say(`The brain didn't answer (${e.message}).`, true);
  }
  await refresh();
  setInterval(() => { if (!S.drag) refresh(); }, POLL_MS);
}
start();
