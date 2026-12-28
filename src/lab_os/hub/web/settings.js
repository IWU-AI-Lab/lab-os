// The settings page (quick job 38): groups by what a setting affects, most-used first: This Device, Assistant,
// The Lab, Robots, then the risky ones apart at the bottom (switching a safety limit off, shutting down). A
// sidebar jumps to a group; each group folds. Every row: its label (and a help line only where it isn't
// obvious), its current value on the right (all ending at one edge), the unit, and "Saved" for a moment.
// Settings that apply on a restart collect in a bar with "Restart Now". The brain's settings come from
// /api/settings (src/lab_os/settings.py) and save at once (POST /api/settings, this computer only). "This
// Device" is kept by the brain under the device's name (the ?device= in the hub's address; /web/device.js).
// After a save, the hub around this page (if any) re-reads the theme.
// While a venue is in use (issue #806), a change is only for it: such a row says "Only in <venue>", and its Reset
// gives the normal value. Venues (venuesGroup) lists them: GET /api/venues, POST /api/venues/use, save-as, rename, delete.
import { deviceName, displayName, prefs, renameDevice, setPref } from "/web/device.js";
import { theme } from "/web/theme.js";
import { CORES, whyNot } from "/hub/cores/cores.js";
import { why3d } from "/hub/cores/cores-3d.js";
import { screenPreview } from "./screen-preview.js";
import { currentLook, personaTable } from "./persona-table.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const tellHub = () => window.parent !== window && window.parent.postMessage({ type: "lab-os:settings" }, location.origin);
const ICONS = "/web/design/icons.svg";
const ico = (id) => `<svg class="ico" aria-hidden="true"><use href="${ICONS}#${id}"/></svg>`;

/* ---------- words: Title Case for what the page shows (the values saved stay as they are) ---------- */
function showQuality(q) { return q[0].toUpperCase() + q.slice(1); }
const NAMES = { ...Object.fromEntries(CORES.map((c) => [c.id, c.title])), theme: `Theme (${showQuality(theme.quality?.default || "full")})`, ai: "AI Control", design: "Designed Hub", plain: "Plain Hub", jarvis: "J.A.R.V.I.S.", "24h": "24-Hour", "12h": "12-Hour", "push-to-talk": "Push-to-Talk",
  hey_jarvis: "Hey Jarvis", ok_computer: "OK Computer", tars: "TARS", hey_friday: "Hey Friday", none: "None",  // the wake words (quick job 90)
  en: "English", any: "Any" };  // the languages (lab_os/ai/languages.py)
const SMALL = new Set(["a", "an", "and", "of", "the", "to", "on", "in", "for"]);
function show(v) {
  const s = String(v);
  if (NAMES[s]) return NAMES[s];
  return s.split(/[\s-]+/).map((w, i) => (i > 0 && SMALL.has(w) ? w : w.charAt(0).toUpperCase() + w.slice(1))).join(" ");
}

/* ---------- this device (kept by the brain under its name) ---------- */
const NAME = deviceName();
const screenGet = () => prefs();
async function screenSet(k, v) {
  const r = await setPref(k, v);
  tellHub();
  return r;
}
const coreGet = () => CORES.find((c) => c.id === screenGet().core)?.id || CORES[0].id;
/** Under the setting: why this device shows the first Core and not the chosen one. The hub around this page knows,
 * else this browser. The 3D System Map and the headset can have a reason of their own. */
async function coreProblem() {
  const hub = window.parent !== window ? window.parent.document.body.dataset : {};
  const why = (hub.coreWhy ?? (await whyNot(coreGet()))) || why3d(coreGet());
  const line = document.querySelector('#list .row[data-key="core"] .err');
  if (line) line.textContent = why;
}
addEventListener("message", (e) => e.origin === location.origin && e.data?.type === "lab-os:core" && coreProblem());
addEventListener("storage", (e) => e.key === "lab-os.core-3d" && coreProblem());  // the 3D System Map found a reason
const LOCAL = [
  { key: "quality", label: "Level of Detail", help: "Maximal adds rings and verses; Minimal suits slow screens. Theme: the lab's default.",
    kind: "choice", choices: ["theme", "maximal", "full", "reduced", "minimal"], def: "theme", value: () => screenGet().quality || "theme",
    save: (v) => screenSet("quality", v === "theme" ? "" : v) },
  // the assistant's picture (issue #755): the Cores in /hub/cores/cores.json, the first one is the default
  { key: "core", label: "Core", help: "The assistant's picture on the hub, in the 3D System Map and in the headset.",
    kind: "choice", choices: CORES.map((c) => c.id), def: CORES[0].id, value: coreGet,
    save: async (v) => { const r = await screenSet("core", v === CORES[0].id ? "" : v); setTimeout(coreProblem); return r; } },
  { key: "sound", label: "Sound", help: "", kind: "bool", def: true, value: () => screenGet().sound !== false, save: (v) => screenSet("sound", v) },
];
const FULL = { key: "full", label: "Full Screen on the Start Press", help: "Off for a laptop you work on.", kind: "bool", def: true, value: () => screenGet().full !== false, save: (v) => screenSet("full", v) };
const SLOW = [
  { key: "res", label: "Drawing Resolution", help: "Lower is lighter and a little softer. Auto: the screen's own. ?res= in the address wins.",
    kind: "choice", choices: ["auto", "1", "0.75", "0.5"], def: "auto", value: () => screenGet().res || "auto",
    save: (v) => screenSet("res", v === "auto" ? "" : v) },
  { key: "startup_video", label: "Startup as a Video", help: "A test for screens where the startup stutters: plays a recording of the jump.", kind: "bool", def: false, value: () => screenGet().startup_video === true, save: (v) => screenSet("startup_video", v ? true : "") },
];

/* ---------- the controls ---------- */
function control(f, value, onSave, disabled) {
  const wrap = document.createElement("div");
  wrap.className = "ctl";
  const off = disabled ? "disabled" : "";
  if (f.kind === "choice" && f.choices.length <= 5) {
    wrap.innerHTML = `<div class="seg" role="group">${f.choices.map((c) => `<button type="button" ${off} aria-pressed="${c === value}" data-v="${esc(c)}">${esc(f.titles?.[c] || show(c))}</button>`).join("")}</div>`;
    wrap.querySelectorAll("button").forEach((b) => b.addEventListener("click", async () => {
      if (await onSave(b.dataset.v)) wrap.querySelectorAll("button").forEach((o) => o.setAttribute("aria-pressed", o === b));
    }));
  } else if (f.kind === "choice") {
    wrap.innerHTML = `<select ${off}>${f.choices.map((c) => `<option value="${esc(c)}" ${c === value ? "selected" : ""}>${esc(f.titles?.[c] || show(c))}</option>`).join("")}</select>`;
    wrap.querySelector("select").addEventListener("change", (e) => onSave(e.target.value));
  } else if (f.kind === "bool") {
    wrap.innerHTML = `<input type="checkbox" class="switch" ${off} ${value ? "checked" : ""} aria-label="${esc(f.label)}">`;
    const box = wrap.querySelector("input");
    box.addEventListener("change", async () => { if (!(await onSave(box.checked))) box.checked = !box.checked; });
  } else if (f.kind === "number") {
    wrap.innerHTML = `<input type="number" ${off} value="${value ?? ""}" min="${f.min ?? ""}" max="${f.max ?? ""}" step="${f.step ?? "any"}"><span class="unit">${esc(f.unit)}</span>`;
    wrap.querySelector("input").addEventListener("change", (e) => onSave(e.target.value === "" ? null : Number(e.target.value)));
  } else if (f.kind === "range") {
    // a slider: saved when let go; the words under it say what the number means
    wrap.innerHTML = `<span class="unit"></span><input type="range" ${off} value="${value}" min="${f.min}" max="${f.max}" step="1" aria-label="${esc(f.label)}">`;  // the words left: the slider ends at the values' edge
    const slider = wrap.querySelector("input"), unit = wrap.querySelector(".unit");
    slider.style.setProperty("--steps", String(Math.max(1, f.max - f.min)));
    const show = () => {
      unit.textContent = f.words ? f.words(Number(slider.value)) : slider.value;
      slider.style.setProperty("--fill", `${((slider.value - f.min) / (f.max - f.min)) * 100}%`);  // the cyan part of the line
    };
    let saved = value;
    show();
    slider.addEventListener("input", show);
    slider.addEventListener("change", async () => {
      if (await onSave(Number(slider.value))) saved = Number(slider.value);
      else { slider.value = saved; show(); }
    });
  } else if (f.kind === "text") {
    wrap.innerHTML = `<input type="text" ${off} value="${esc(value)}" maxlength="60">`;
    wrap.querySelector("input").addEventListener("change", (e) => onSave(e.target.value));
  } else if (f.kind === "color") {
    wrap.innerHTML = `<input type="color" ${off} value="${esc(value || "#29d4ff")}"><span class="unit">${esc(value)}</span>`;
    const pick = wrap.querySelector("input");
    pick.addEventListener("change", async () => { if (await onSave(pick.value)) wrap.querySelector(".unit").textContent = pick.value; });
  } else if (f.kind === "list") {
    // an ordered pick: ticked ones first, in their order; arrows move them
    let chosen = [...(value || [])];
    const draw = () => {
      const rest = f.choices.filter((c) => !chosen.includes(c));
      wrap.innerHTML = `<div class="order">${[...chosen, ...rest].map((c) => {
        const i = chosen.indexOf(c);
        return `<div><input type="checkbox" ${off} ${i >= 0 ? "checked" : ""} data-v="${esc(c)}"><span>${esc(f.titles?.[c] || show(c))}</span>` +
          `<button type="button" ${off || i <= 0 ? "disabled" : ""} data-up="${esc(c)}" aria-label="Earlier" title="Earlier"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 19V5M6 11l6-6 6 6"/></svg></button>` +
          `<button type="button" ${off || i < 0 || i === chosen.length - 1 ? "disabled" : ""} data-down="${esc(c)}" aria-label="Later" title="Later"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M6 13l6 6 6-6"/></svg></button></div>`;
      }).join("")}</div>`;
      wrap.querySelectorAll("input").forEach((box) => box.addEventListener("change", () => save(box.checked ? [...chosen, box.dataset.v] : chosen.filter((c) => c !== box.dataset.v))));
      wrap.querySelectorAll("[data-up],[data-down]").forEach((b) => b.addEventListener("click", () => {
        const c = b.dataset.up || b.dataset.down, i = chosen.indexOf(c), j = b.dataset.up ? i - 1 : i + 1, next = [...chosen];
        [next[i], next[j]] = [next[j], next[i]];
        save(next);
      }));
    };
    const save = async (next) => { if (await onSave(next)) chosen = next; draw(); };
    draw();
  }
  return wrap;
}

/* ---------- rows: label and help | value | unit | saved ---------- */
function row(label, help, ctl, unit = "") {
  const r = document.createElement("div");
  r.className = "row";
  // "✓ Saved" beside the name (quick job 163; before, a column of its own at the right)
  // the reset at the left, as wide as the unit at the right (quick job 164)
  r.innerHTML = `<div class="rst"></div><div class="lbl"><label>${esc(label)}</label><span class="only"></span><span class="st" aria-live="polite"></span>${help ? `<div class="help">${esc(help)}</div>` : ""}<div class="rs">Applies when the brain restarts</div></div><div class="ctl"></div><div class="unit">${esc(unit)}</div><div class="err" aria-live="polite"></div>`;
  if (ctl) r.querySelector(".ctl").append(ctl);
  return r;
}
let flashTimer = new WeakMap();
/** "✓ Saved" for a moment in the row's status column; a problem as a sentence under the row. */
function said(r, ok, message) {
  const st = r.querySelector(".st"), err = r.querySelector(".err");
  err.textContent = ok ? "" : message;
  if (!ok) return;
  st.textContent = "✓ Saved";
  st.classList.add("on");
  clearTimeout(flashTimer.get(st));
  flashTimer.set(st, setTimeout(() => st.classList.remove("on"), 2200));
}
/** A setting's row: its control, the unit moved to its own column, saving shown. `reset`: how it goes
 *  back to its default (quick job 161): { label: the default in words, keys: the brain's settings, prefs:
 *  this device's, changed: this place or device changed it }. */
function fieldRow(f, value, save, disabled, reset = null) {
  let r = null;
  const ctl = control(f, value, async (v) => {
    r.saving = save(v);  // the persona table waits for it (quick job 151)
    const res = await r.saving;
    said(r, res.ok, res.message);
    // the brain says if the place, or the venue in use, has a value of its own now (issue #806)
    if (res.ok && r.reset) { r.reset.changed = r.reset.prefs ? r.reset.prefs.some(isSet) : res.changed ?? true; r.reset.onlyIn = res.only_in || ""; syncResets(); }
    return res.ok;
  }, disabled);
  const unit = f.kind === "number" ? ctl.querySelector(".unit") : null;
  unit?.remove();
  r = row(f.label, f.help, ctl, f.unit || "");
  r.dataset.key = f.key;
  if (reset && !disabled) r.reset = reset;
  return r;
}

/* ---------- reset to default (quick job 161): a row's ↺ at once; a section's and all ask first ---------- */
const isSet = (k) => { const v = screenGet()[k]; return v !== undefined && v !== null && v !== ""; };
/** A value as the page says it, for "Reset to the default (…)". */
function valueWords(f, v) {
  if (f.kind === "bool") return v ? "On" : "Off";
  if (f.kind === "range") return f.words ? f.words(v) : String(v);
  if (f.kind === "list") return (v || []).map((c) => f.titles?.[c] || show(c)).join(", ") || "None";
  if (v === "" || v == null) return "None";
  if (f.kind === "number") return `${v}${f.unit ? ` ${f.unit}` : ""}`;
  return f.kind === "choice" ? f.titles?.[v] || show(v) : String(v);
}
/** This device's setting: changed while the brain keeps a value for it under this device. */
const devReset = (f, keys = [f.key]) => ({ label: valueWords(f, f.def), prefs: keys, changed: keys.some(isSet) });
// in a venue (issue #806), a reset of a section or of all takes only that venue's own values
const venueRows = (rows) => rows.filter((r) => !VENUE || r.reset.onlyIn);
const sectionRows = (g) => (g.id === "g-device" ? changedRows(g) : venueRows(changedRows(g)));
const changedRows = (root = document) => [...root.querySelectorAll("#list .rows > .row")].filter((r) => r.reset?.changed);
/** The ↺ of each changed row, and the section's and the page's reset buttons only where they have work. */
function syncResets() {
  for (const r of document.querySelectorAll("#list .rows > .row")) {
    const cell = r.querySelector(".rst"), on = !!r.reset?.changed;
    if (r.reset) r.querySelector(".only").textContent = on && r.reset.onlyIn ? `Only in ${r.reset.onlyIn}` : "";
    if (!on) { cell.replaceChildren(); continue; }
    if (cell.firstChild) continue;
    const b = document.createElement("button");
    b.type = "button"; b.className = "rst-b";
    b.title = "Reset";
    b.setAttribute("aria-label", `Reset ${r.querySelector(".lbl label").textContent} to the ${r.reset.onlyIn ? "normal value" : "default"} (${r.reset.label})`);
    b.innerHTML = ico("i-undo");
    b.addEventListener("click", async () => {
      b.disabled = true;
      const res = await runResets([r.reset]);
      if (!res.ok) { said(r, false, res.message); b.disabled = false; }
    });
    cell.append(b);
  }
  for (const g of document.querySelectorAll("#list .group")) {
    const b = g.querySelector(".reset-action");
    b?.classList.toggle("unavailable", !sectionRows(g).length);
  }
  const all = $("#reset-all .reset-action");
  all?.classList.toggle("unavailable", !allRows().length);
}
/** Settings back to their defaults: this device's (the brain keeps them under its name), then the brain's. */
async function runResets(list) {
  const keys = list.flatMap((x) => x.keys || []), devKeys = list.flatMap((x) => x.prefs || []);
  try {
    for (const k of devKeys) {
      const res = await screenSet(k, "");
      if (!res.ok) return res;
    }
    if (keys.length) {
      const res = await fetch("/api/settings/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ keys }) });
      const out = res.headers.get("Content-Type")?.includes("json") ? await res.json() : { ok: false, message: "Not reset: the brain had a problem. Its terminal has the details." };
      if (!out.ok) return out;
      tellHub();
    }
  } catch (e) {
    return { ok: false, message: `Not reset: ${e.message}` };
  }
  await start();
  return { ok: true };
}
/** A button that asks first, in its own place: the question, Cancel and the button that does it. */
function askFirst(holder, button, question, goLabel, run) {
  button.addEventListener("click", () => {
    const q = Object.assign(document.createElement("span"), { className: "ask", textContent: question() });
    const cancel = btn("Cancel"), go = btn(goLabel, "go");
    holder.replaceChildren(q, cancel, go);
    cancel.addEventListener("click", () => holder.replaceChildren(button));
    go.addEventListener("click", async () => {
      cancel.disabled = go.disabled = true;
      const res = await run();
      if (!res.ok) { q.textContent = res.message; cancel.disabled = false; }
    });
  });
}
const plural = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
/* ---------- groups: a heading that folds the group, and a button in the sidebar ---------- */
const FOLDED = "lab-os.settings.folded";
let folded = {};
try { folded = JSON.parse(localStorage.getItem(FOLDED) || "{}") || {}; } catch { folded = {}; }
function keepFolded() { try { localStorage.setItem(FOLDED, JSON.stringify(folded)); } catch { /* private window: forgets */ } }
function group(id, title, note = "", { icon = "i-gear", risky = false } = {}) {
  const g = document.createElement("section");
  g.className = `group${risky ? " risky" : ""}`;
  g.id = `g-${id}`;
  g.innerHTML = `<div class="ghrow"><button class="ghead" type="button" aria-expanded="true"><svg class="chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M8 10l4 4 4-4"/></svg><span class="gtitle">${esc(title)}</span>${note ? `<small>${esc(note)}</small>` : ""}</button><span class="greset"></span></div><div class="rows"></div>`;
  const head = g.querySelector(".ghead");
  // the section's reset (quick job 161): only while one of its settings is changed; asks first
  const holder = g.querySelector(".greset"), reset = btn("Reset Section…", "reset-action unavailable");
  holder.append(reset);
  askFirst(holder, reset, () => `Reset ${plural(sectionRows(g).length, "setting")} in ${title} to ${VENUE && id !== "device" ? "the normal value" : "the default"}?`, "Reset",
    () => runResets(sectionRows(g).map((r) => r.reset)));
  const fold = (on) => { g.classList.toggle("folded", on); head.setAttribute("aria-expanded", String(!on)); folded[id] = on; keepFolded(); };
  if (folded[id]) fold(true);
  head.addEventListener("click", () => fold(!g.classList.contains("folded")));
  const nav = document.createElement("button");
  nav.type = "button";
  nav.className = `navb${risky ? " risky" : ""}`;
  nav.dataset.g = id;
  nav.innerHTML = `${ico(icon)}<span>${esc(title)}</span>`;
  nav.addEventListener("click", () => { if (g.classList.contains("folded")) fold(false); g.scrollIntoView({ behavior: "smooth", block: "start" }); });
  $("#nav-main").append(nav);  // the risky group last in the same list (quick job 163; before, apart at the bottom)
  $("#list").append(g);
  spy.observe(g);
  return g.querySelector(".rows");
}
/* ---------- the search bar (quick job 104): only the settings whose name or hint has every word ---------- */
const words = () => $("#search").value.toLowerCase().split(/\s+/).filter(Boolean);
function rowText(r) {  // the setting's name and its hint (not the restart note or the value)
  return `${r.querySelector(".lbl label")?.textContent || ""} ${r.querySelector(".lbl .help")?.textContent || ""}`.toLowerCase();
}
function applySearch() {
  const want = words(), on = want.length > 0;
  let hits = 0;
  for (const g of document.querySelectorAll("#list .group")) {
    let n = 0;
    for (const r of g.querySelectorAll(".rows > .row")) {
      const hit = !on || want.every((w) => rowText(r).includes(w));
      r.classList.toggle("no-match", !hit);
      n += hit;
    }
    g.querySelectorAll(".rows > .sub, .rows > .note").forEach((e) => e.classList.toggle("no-match", on));
    g.classList.toggle("searching", on);
    g.classList.toggle("no-match", on && !n);
    document.querySelector(`.navb[data-g="${g.id.slice(2)}"]`)?.classList.toggle("no-hits", on && !n);
    hits += n;
  }
  $("#no-hits").hidden = !on || hits > 0;
  const say = on && !hits ? `No setting has "${$("#search").value.trim()}" in its name or hint.` : "";
  if ($("#no-hits").textContent !== say) $("#no-hits").textContent = say;  // (the observer below sees text changes)
}
$("#search").addEventListener("input", () => { applySearch(); $("#list").scrollTop = 0; });

// the sidebar lights the group at the top of the list
const spy = new IntersectionObserver((seen) => {
  for (const e of seen) if (e.isIntersecting) document.querySelectorAll(".navb").forEach((b) => b.classList.toggle("on", b.dataset.g === e.target.id.slice(2)));
}, { root: $("#list"), rootMargin: "0px 0px -70% 0px" });
function sub(rows, title) {
  const s = document.createElement("div");
  s.className = "sub";
  s.textContent = title;
  rows.append(s);
}
function note(rows, text) {
  const n = document.createElement("div");
  n.className = "note";
  n.textContent = text;
  rows.append(n);
}
function btn(label, cls = "") {
  const b = document.createElement("button");
  b.type = "button";
  b.className = `btn small ${cls}`;
  b.textContent = label;
  return b;
}

/* ---------- this device's names (quick job 132): the one people read, and the device name (its ID) ---------- */
function displayNameRow() {
  const f = { key: "display_name", label: "Display Name", kind: "text",
    help: NAME ? "The name that Open on…, the Devices panel and the assistant show, for example \"Windows desktop 3\"." : "Give this device a device name first." };
  return fieldRow(f, screenGet().display_name || "", (v) => screenSet("display_name", v.trim()), !NAME);
}
function deviceNameRow() {
  const pair = document.createElement("div");
  pair.className = "pair";
  const box = document.createElement("input");
  box.type = "text"; box.maxLength = 32; box.value = NAME; box.placeholder = "desk-3";
  box.setAttribute("aria-label", "Device Name");
  const b = btn(NAME ? "Change" : "Add");
  pair.append(box, b);
  const r = row("Device Name", "The ID in the address (?device=). Lowercase letters, digits and dashes. The settings move to the new name. The hub opens again.", pair);
  const go = async () => {
    b.disabled = true;
    const res = await renameDevice(box.value);
    said(r, res.ok, res.message);
    if (!res.ok) b.disabled = false;
  };
  b.addEventListener("click", go);
  box.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); });
  return r;
}

/* ---------- this screen's other monitors (Window Management API, Chrome on this computer) ---------- */
function screensRow() {
  const b = btn("Find Them");
  const r = row("Monitors on This Computer", "For \"Open on…\" → \"Another monitor of this computer\". Asks the browser once.", b);
  const list = document.createElement("ul");
  list.className = "screens";
  r.append(list);
  b.addEventListener("click", async () => {
    if (!("getScreenDetails" in window)) {
      list.innerHTML = "<li>This browser can't place windows on other monitors: open the page there by hand (docs/archive/guides-2026-11-25/hub.md → Other monitors).</li>";
      return;
    }
    try {
      const d = await window.getScreenDetails();
      list.innerHTML = d.screens.map((s) => `<li>${esc(s.label || "Screen")}: ${s.width}×${s.height}${s === d.currentScreen ? ", this one" : ""}${s.isPrimary ? ", the main one" : ""}</li>`).join("");
    } catch (e) {
      list.innerHTML = `<li>Not allowed (${esc(e.message)}). Allow "window management" for this site in the browser's site settings.</li>`;
    }
  });
  return r;
}

/* ---------- the way in for voice (docs/archive/guides-2026-11-25/voice.md): what this screen can do ---------- */
const VOICE = { key: "voice", label: "Talking to It", kind: "choice", choices: ["push-to-talk", "dictation"], def: "push-to-talk",
  help: "Push-to-Talk: hold the mic (or Space) and talk. Dictation: the words go into the ask line.",
  value: () => screenGet().voice || "push-to-talk", save: (v) => screenSet("voice", v) };
async function voiceRows(status) {
  const { screenCanHear } = await import("/web/voice.js");
  const can = await screenCanHear();
  const wake = status?.voice?.wake;
  let f = can.ok ? VOICE : { ...VOICE, help: `Push-to-Talk only, and not here: ${String(can.why).replace(/\.+$/, "")}.` };
  if (can.ok && wake?.available) {
    f = { ...VOICE, choices: [...VOICE.choices, "wake word"], help: `${VOICE.help} Wake Word: say "${wake.phrase}" from anywhere in the room.` };
  } else if (can.ok && wake) f = { ...VOICE, help: `${VOICE.help} No wake word here: ${String(wake.why).replace(/\.+$/, "")}.` };
  const rows = [fieldRow(f, can.ok ? f.value() : "push-to-talk", (v) => f.save(v), !can.ok, devReset(f))];
  if (can.ok && wake?.available) rows.push(fieldRow(SENSITIVITY, SENSITIVITY.value(), (v) => SENSITIVITY.save(v), false, devReset(SENSITIVITY)));
  return rows;
}

/* ---------- how readily this device hears the wake word (docs/archive/guides-2026-11-25/voice.md → "Sensitivity") ---------- */
const SENS_WORDS = { 1: "Fewest false wakes", 3: "Quiet room", 5: "The default", 7: "Noisy room", 9: "Hears the most" };
const SENSITIVITY = { key: "wake_sensitivity", label: "Wake Word Sensitivity", kind: "range", min: 1, max: 9, def: 5,
  help: "Higher for a noisy room or a weak microphone; lower if it wakes by itself.",
  words: (v) => `${v}${SENS_WORDS[v] ? `: ${SENS_WORDS[v]}` : ""}`,
  value: () => Number(screenGet().wake_sensitivity) || 5,
  save: (v) => screenSet("wake_sensitivity", v === 5 ? "" : v) };

/* ---------- the assistant's languages for this device (quick job 33): what it hears, what it answers in ---------- */
// the brain's codes (lab_os/ai/languages.py) → words. Expects: "" = the lab's setting (⚙ → Assistant, quick job 453)
const LANG_NAMES = { hear_in: { "": "Lab Setting", en: "English", any: "Any" }, answer_in: { "": "Any", en: "English" } };
function languageRow() {
  const pair = document.createElement("div");
  pair.className = "pair stack";  // Expects above Answers (quick job 82: side by side they touched the text)
  const r = row("Assistant Language", `This device only${NAME ? ` (${displayName()})` : ""}. Expects: a hint to speech-to-text (OpenAI's voice only). It still hears other languages. Lab Setting: the one in Assistant. Answers: the language of every answer, typed or spoken.`, pair);
  // "Expects" was "Listens", which sounded like a filter (quick job 46)
  for (const [key, label] of [["hear_in", "Expects"], ["answer_in", "Answers"]]) {
    const names = LANG_NAMES[key];
    const f = { key, label, kind: "choice", choices: Object.values(names) };
    const line = pair.appendChild(Object.assign(document.createElement("div"), { className: "pair" }));
    line.append(Object.assign(document.createElement("span"), { className: "unit", textContent: label }));
    line.append(control(f, names[screenGet()[key] || ""] || names[""], async (v) => {
      const res = await screenSet(key, Object.keys(names).find((k) => names[k] === v) ?? "");
      said(r, res.ok, res.message);
      if (res.ok) { r.reset.changed = r.reset.prefs.some(isSet); syncResets(); }
      return res.ok;
    }, false));
  }
  r.reset = { label: "Expects Lab Setting, Answers Any", prefs: ["hear_in", "answer_in"], changed: ["hear_in", "answer_in"].some(isSet) };
  return r;
}

/* ---------- the "Lab hub" icon for this device: one tap opens the hub under its name ---------- */
// The browser opens full screen (its own full screen, as F11), so a start from another device and a brain
// restart keep it: a page may go full screen only from a press (issue 441). The icon starts a browser of its
// own (its own profile folder), as "Start lab-os" does: a browser that runs already ignores the start flags.
// The hub's address counts as secure in it, so the microphone works over plain http.
const BROWSERS_LINUX = ["google-chrome", "chromium", "chromium-browser", "brave-browser", "microsoft-edge"];
function iconFlags(url) {
  return `--app=${url} --start-fullscreen --autoplay-policy=no-user-gesture-required --no-first-run ` +
    `--no-default-browser-check --unsafely-treat-insecure-origin-as-secure=${location.origin}`;
}
// Linux: the first browser it finds (the lab desktops have Brave, the Pis Chromium). "\\$" is the
// desktop file's way to write "$" inside quotes.
function linuxIcon(url) {
  const flags = `--user-data-dir=\\\\$HOME/.cache/lab-os/hub-browser ${iconFlags(url)}`;
  const run = BROWSERS_LINUX.map((b) => `command -v ${b} >/dev/null && exec ${b} ${flags}`).join("; ");
  return `[Desktop Entry]\nType=Application\nName=Lab hub (${NAME})\nComment=The lab's hub on this device, full screen\nExec=sh -c "${run}"\nIcon=applications-science\nCategories=Science;\n`;
}
// Windows: Chrome, else Edge
function windowsIcon(url) {
  const chrome = (pf) => `if exist "${pf}\\Google\\Chrome\\Application\\chrome.exe" (start "" "${pf}\\Google\\Chrome\\Application\\chrome.exe" %FLAGS% & exit /b)\r\n`;
  return `@echo off\r\nrem The lab's hub on this device, full screen (lab-os: Settings, This Device)\r\n` +
    `set FLAGS=--user-data-dir="%LOCALAPPDATA%\\lab-os\\hub-browser" ${iconFlags(url)}\r\n` +
    chrome("%ProgramFiles%") + chrome("%ProgramFiles(x86)%") + `start "" msedge %FLAGS%\r\n`;
}
function iconRow() {
  const url = `${location.origin}/?device=${NAME || "<name>"}`;
  const two = document.createElement("div");
  two.className = "pair";
  const linux = btn("Linux"), windows = btn("Windows");
  linux.disabled = windows.disabled = !NAME;
  two.append(linux, windows);
  const r = row('"Lab Hub" Icon', "One tap opens the hub on this device, full screen. It stays full screen when another device starts it. Make it again if the brain's address changes.", two);
  const save = (name, text, type) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  linux.addEventListener("click", () => save(`lab-hub-${NAME}.desktop`, linuxIcon(url), "application/x-desktop"));
  windows.addEventListener("click", () => save(`lab-hub-${NAME}.bat`, windowsIcon(url), "application/octet-stream"));
  return r;
}

/* ---------- visitor mode (quick job 35): start or exit it here, without asking the assistant ---------- */
function visitorRow(m) {
  const b = btn(m.on ? "Exit Visitor Mode" : "Start Visitor Mode");
  b.disabled = !m.here;
  const help = !m.here ? "Only on the brain's own computer."
    : m.on ? "Exit here or ask the assistant."
      : `The hub welcomes visitors with the cards below. Nothing about a robot changes. Or ask the assistant ("${WAKE_PHRASE}, it's demo time").`;
  const r = row("Visitor Mode", help, b, "");
  r.querySelector(".unit").textContent = m.on ? "On" : "Off";
  b.addEventListener("click", async () => {
    try {
      const res = await fetch("/api/visitor-mode", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ on: !m.on }) });
      const out = res.headers.get("Content-Type")?.includes("json") ? await res.json() : { ok: false, message: await res.text() };
      if (out.ok) { tellHub(); location.reload(); return; }
      said(r, false, out.message);
    } catch (e) {
      said(r, false, `Not switched: ${e.message}`);
    }
  });
  return r;
}

/* ---------- shut lab-os down (quick job 6) and restart it (quick job 38): the brain's computer only ---------- */
async function stopBrain(restart) {
  const res = await fetch(restart ? "/api/restart" : "/api/shutdown", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ from: NAME }) });
  if (!res.ok) throw new Error(await res.text());
  (await import("/web/off.js")).showOff({ from: NAME, time_ms: Date.now(), restart });
  // this page has no live link to the brain: look every 2 s, and come back once it answers again
  let gone = false;
  const t0 = Date.now();
  const look = async () => {
    const up = await fetch("/api/status", { cache: "no-store" }).then((r) => r.ok).catch(() => false);
    if (!up) gone = true;
    if (up && gone) return location.reload();
    // a restart that doesn't come back (quick job 45: "Restart Now did nothing"): say where to look
    const p = document.querySelector("#lab-os-off .back");
    if (restart && p && Date.now() - t0 > 45_000) p.textContent = "lab-os has not started again. Look at the brain's terminal: a settings file may have a mistake (it names the file and the line).";
    setTimeout(look, 2000);
  };
  setTimeout(look, 1000);
}
/** Asks first, with the arm's warning: Cancel puts the button back. */
function confirmIn(r, ctl, button, question, goLabel, run) {
  button.addEventListener("click", async () => {
    const now = await fetch("/api/shutdown", { cache: "no-store" }).then((x) => x.json()).catch(() => null);
    if (!now?.allowed) return said(r, false, now?.why_not || "The brain didn't answer.");
    said(r, false, `${now.warning ? `${now.warning} ` : ""}${question}`);
    const cancel = btn("Cancel"), go = btn(goLabel, "go");
    ctl.replaceChildren(cancel, go);
    cancel.addEventListener("click", () => { ctl.replaceChildren(button); said(r, true, ""); r.querySelector(".st").classList.remove("on"); });
    go.addEventListener("click", async () => {
      cancel.disabled = go.disabled = true;
      try { await run(); } catch (e) { said(r, false, `Didn't work: ${e.message}`); cancel.disabled = go.disabled = false; }
    });
  });
}
async function shutdownRow() {
  const allowed = await fetch("/api/shutdown", { cache: "no-store" }).then((x) => x.json()).catch(() => null);
  const b = btn("Shut Down…", "go");
  b.disabled = !allowed?.allowed;
  const wrap = document.createElement("div");
  wrap.append(b);
  const r = row("Shut Down lab-os", allowed?.allowed ? "Stops any move, lets go of the arm, stops the brain. Asks first." : allowed?.why_not || "The brain didn't answer.", wrap);
  if (allowed?.allowed) confirmIn(r, wrap, b, "Shut down lab-os now?", "Shut Down", () => stopBrain(false));
  return r;
}
/** The bar for settings that apply on a restart, with "Restart Now" (the brain's computer only). */
function restartBar(labels, writable) {
  const bar = $("#restart-bar");
  bar.hidden = !labels.length;
  if (!labels.length) return;
  bar.querySelector(".what").textContent = `${labels.join(", ")}: ${labels.length === 1 ? "applies" : "apply"} when the brain restarts.`;
  const ctl = bar.querySelector(".act");
  if (ctl.dataset.ready) return;
  ctl.dataset.ready = "1";
  const b = btn("Restart Now");
  b.disabled = !writable;
  ctl.replaceChildren(b);
  const r = { querySelector: (s) => (s === ".st" ? bar.querySelector(".st") : bar.querySelector(".err")) };
  confirmIn(r, ctl, b, "Restart lab-os now? Every screen comes back by itself.", "Restart", () => stopBrain(true));
}
// The brain keeps the list (quick job 45): a value set back to what it runs with leaves it, and every
// window of ⚙ shows the same. Changes save at once (GNOME and Apple settings: no OK or Cancel); the bar
// and the row's note say what waits for a restart.
let writableHere = false;
function setRestart(labels = [], keys = []) {
  restartBar(labels, writableHere);
  document.querySelectorAll(".row[data-key]").forEach((r) => r.querySelector(".rs").classList.toggle("on", keys.includes(r.dataset.key)));
}
// another window may have changed a setting: the bar and the notes again when this one shows
document.addEventListener("visibilitychange", async () => {
  if (document.visibilityState !== "visible") return;
  const d = await fetch("/api/settings", { cache: "no-store" }).then((r) => r.json()).catch(() => null);
  if (d?.sections) setRestart(d.restart_needed, d.restart_keys);
});
function showProblems(list = []) {
  const box = $("#problems");
  box.hidden = !list.length;
  box.querySelectorAll("p").forEach((p) => p.remove());
  for (const text of list) box.append(Object.assign(document.createElement("p"), { textContent: text }));
}

/* ---------- the room's layout (quick job 71): each page of room.yaml opens on its device ---------- */
function roomRow() {
  const b = btn("Set Up the Room");
  const wrap = document.createElement("div");
  wrap.append(b);
  const r = row("Set Up the Room", `Opens each page on its device, as room.yaml in the place's config says. Or say "${WAKE_PHRASE}, set up the room".`, wrap);
  b.addEventListener("click", async () => {
    b.disabled = true;
    const out = await fetch("/api/room/setup", { method: "POST" }).then((x) => x.json()).catch((e) => ({ ok: false, message: `The brain didn't answer (${e.message}).` }));
    b.disabled = false;
    const err = r.querySelector(".err");
    err.style.color = out.ok ? "var(--text)" : "";
    err.textContent = out.message;
  });
  return r;
}

/* ---------- the venues (issue #806): real places with only the values that are different there ---------- */
async function changeVenue(action, body) {
  try {
    const res = await fetch(`/api/venues/${action}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const out = res.headers.get("Content-Type")?.includes("json") ? await res.json() : { ok: false, message: await res.text() };
    if (out.ok) { tellHub(); await start(); }
    return out;
  } catch (e) {
    return { ok: false, message: `Not changed: ${e.message}` };
  }
}
/** A button that asks for a name in its own place: the box, Cancel and the button that saves. */
function askName(r, ctl, button, before, goLabel, action, body = {}) {
  const old = [...ctl.children];
  button.addEventListener("click", () => {
    const box = Object.assign(document.createElement("input"), { type: "text", maxLength: 60, value: before, placeholder: "Doe Hall Atrium" });
    box.setAttribute("aria-label", "The Venue's Name");
    const cancel = btn("Cancel"), go = btn(goLabel);
    const back = () => { ctl.replaceChildren(...old); said(r, false, ""); };
    const run = async () => {
      cancel.disabled = go.disabled = true;
      const out = await changeVenue(action, { ...body, name: box.value });
      if (!out.ok) { said(r, false, out.message); cancel.disabled = go.disabled = false; }
    };
    ctl.replaceChildren(box, cancel, go);
    box.focus(); box.select();
    cancel.addEventListener("click", back);
    go.addEventListener("click", run);
    box.addEventListener("keydown", (e) => { if (e.key === "Enter") run(); if (e.key === "Escape") { e.stopPropagation(); back(); } });
  });
}
function venueRow(v, writable) {
  const ctl = document.createElement("div");
  ctl.className = "pair";
  const normal = !v.id, r = row(v.name, normal ? "The normal values. A venue has them for each setting that is not different there." : "", ctl);
  r.classList.add("venue");
  const say = [v.in_use ? "In use" : "", v.problem].filter(Boolean);
  r.querySelector(".only").textContent = say[0] || "";
  if (v.problem) said(r, false, v.problem);
  const use = btn("Use"), rename = btn("Rename"), del = btn("Delete");
  if (!v.in_use) ctl.append(use);
  if (!normal) ctl.append(rename, del);
  for (const b of [use, rename, del]) b.disabled = !writable;
  if (v.problem) use.disabled = true;
  use.addEventListener("click", async () => {
    use.disabled = true;
    const out = await changeVenue("use", { id: v.id });
    if (!out.ok) { said(r, false, out.message); use.disabled = false; }
  });
  if (normal) return r;
  askName(r, ctl, rename, v.name, "Rename", "rename", { id: v.id });
  if (v.delete_why_not) {  // not active, with the reason as a sentence
    del.disabled = true;
    del.title = v.delete_why_not;
    if (writable) r.append(Object.assign(document.createElement("div"), { className: "why", textContent: `Delete is not active: ${v.delete_why_not}` }));
  } else {
    const old = [...ctl.children];
    del.addEventListener("click", () => {
      const q = Object.assign(document.createElement("span"), { className: "ask", textContent: `Delete ${v.name}? Its settings are also deleted.` });
      const cancel = btn("Cancel"), go = btn("Delete", "go");
      ctl.replaceChildren(q, go, cancel);
      cancel.addEventListener("click", () => ctl.replaceChildren(...old));
      go.addEventListener("click", async () => {
        cancel.disabled = go.disabled = true;
        const out = await changeVenue("delete", { id: v.id });
        if (!out.ok) { ctl.replaceChildren(...old); said(r, false, out.message); }
      });
    });
  }
  return r;
}
function venuesGroup(data) {
  const rows = group("venues", "Venues", data.writable ? "" : data.why_not || "", { icon: "i-pin" });
  rows.append(...data.venues.map((v) => venueRow(v, data.writable)));
  const ctl = document.createElement("div"), now = data.venues.find((v) => v.in_use);
  ctl.className = "pair";
  const b = btn("Save as…");
  b.disabled = !data.writable;
  ctl.append(b);
  const r = row("New Venue", now?.id ? `It starts with a copy of what is different in ${now.name}, and lab-os goes to it.` : "It starts with the normal values, and lab-os goes to it. Then a change is only for it.", ctl);
  askName(r, ctl, b, "", "Save", "save-as");
  rows.append(r);
}

/* ---------- the persona chooser as a round table (quick job 151): full and maximal looks only ---------- */
function roundTable(r, readOnly, data) {
  const look = currentLook();
  if (!data?.personas?.length) return;
  r.personas = data.personas;
  if (look !== "full" && look !== "maximal") {
    const panel = document.createElement("div");
    panel.className = "plain-preview";
    panel.innerHTML = '<p></p><button type="button" class="btn">Hear It Again</button><span role="status"></span>';
    r.append(panel);
    const audio = new Audio();
    let persona;
    const select = (id, hear) => {
      persona = data.personas.find((p) => p.id === id) || data.personas[0];
      panel.querySelector("p").textContent = persona.greeting;
      audio.pause();
      panel.querySelector("span").textContent = "";
      if (hear) play();
    };
    const play = async () => {
      const status = panel.querySelector("span");
      if (prefs().sound === false) { status.textContent = "Sound is off on this device."; return; }
      audio.src = `/api/personas/${encodeURIComponent(persona.id)}/preview`;
      try { await audio.play(); } catch (e) { if (e.name !== "AbortError") status.textContent = "Voice preview unavailable."; }
    };
    r.previewVoice = (id) => select(id, true);
    panel.querySelector("button").onclick = play;
    r.addEventListener("click", (e) => { if (e.target.dataset.v) select(e.target.dataset.v, true); });
    r.addEventListener("change", (e) => { if (e.target.matches("select")) select(e.target.value, true); });
    select(data.active, false);
    return;
  }
  // "Choose" presses the row's own button for that persona: one way to save, "✓ Saved" in the row
  const choose = async (id) => {
    const b = r.querySelector(`.seg button[data-v="${CSS.escape(id)}"]`), sel = r.querySelector("select");
    r.saving = null;
    if (b) b.click();
    else if (sel) { sel.value = id; sel.dispatchEvent(new Event("change")); }
    const res = await r.saving;
    return !!res?.ok;
  };
  const t = personaTable({ personas: data.personas, active: data.active, look, choose, readOnly });
  if (!t) return;
  r.classList.add("has-table");
  r.append(t);
}

/* ---------- start ---------- */
let VENUE = "";  // the name of the venue in use, "" for the normal values (issue #806)
let WAKE_PHRASE = "the wake word";  // the active persona's (quick job 90), for the hints
async function start() {
  const st = await fetch("/api/status", { cache: "no-store" }).then((r) => r.json()).catch(() => null);
  if (st?.voice?.wake?.phrase) WAKE_PHRASE = st.voice.wake.phrase;
  let data = null;
  try {
    const res = await fetch("/api/settings", { cache: "no-store" });
    data = res.ok ? await res.json() : null;
    if (!data) showProblems(["The brain couldn't read the settings. Its terminal has the details."]);
  } catch {
    $("#mode").textContent = "Brain not reachable";
    $("#mode").className = "pill bad";
  }
  if (data) {
    VENUE = data.venue || "";
    $("#mode").textContent = !data.writable ? data.why_not : VENUE ? `Saved only for ${VENUE}` : `Saved for ${data.place}`;
    $("#mode").className = `pill ${data.writable ? "on" : "warn"}`;
  }
  const m = data?.visitor_mode;
  // Keep both lists visible until every row is ready. Replace them in one paint.
  const [voice, shutdown, personas, venues] = m?.hides ? [] : await Promise.all([
    voiceRows(st).catch((e) => { console.warn(`settings: no voice rows (${e.message})`); return []; }),
    data?.sections.some((s) => s.risky) ? shutdownRow() : null,
    data?.sections.some((s) => s.fields.some((f) => f.key === "place:persona"))
      ? fetch("/api/personas", { cache: "no-store" }).then((x) => (x.ok ? x.json() : null)).catch(() => null) : null,
    data ? fetch("/api/venues", { cache: "no-store" }).then((x) => (x.ok ? x.json() : null)).catch(() => null) : null,
  ]);
  const list = $("#list"), y = list.scrollTop;
  spy.disconnect();
  list.querySelectorAll(":scope > .group").forEach((g) => g.remove());
  $("#nav-main").replaceChildren();
  $("#reset-all").replaceChildren();
  draw(data, voice, shutdown, personas, venues);
  applySearch();
  list.scrollTop = y;
}

function draw(data, voice, shutdown, personas, venues) {
  const m = data?.visitor_mode;
  if (m?.hides) {  // visitor mode hides the settings: nothing to change but the way out
    group("lab", "The Lab", "", { icon: "i-pin" }).append(visitorRow(m));
    return;
  }
  // This Device: most used first, then what's for slow screens and other monitors
  const dev = group("device", "This Device", NAME ? `${displayName()}: every window of this device uses these` : "This browser only: add a device name to keep them under a name", { icon: "i-screen" });
  dev.append(deviceNameRow(), displayNameRow());
  for (const f of LOCAL) dev.append(fieldRow(f, f.value(), (v) => f.save(v), false, devReset(f)));
  coreProblem();
  dev.append(...voice);
  dev.append(fieldRow(FULL, FULL.value(), (v) => FULL.save(v), false, devReset(FULL)));
  sub(dev, "For Slow Screens and Other Monitors");
  for (const f of SLOW) dev.append(fieldRow(f, f.value(), (v) => f.save(v), false, devReset(f)));
  dev.append(screensRow(), iconRow());
  if (!data) { dev.append(languageRow()); allReset(); return; }  // no Assistant group without the brain
  writableHere = !!data.writable;
  showProblems(data.problems);
  const ICON = { assistant: "i-chat", lab: "i-pin", robots: "i-hand", limits: "i-warn" };
  const offNow = new Map();  // safety limits that are off now: label → true
  const showOff = () => {
    $("#limits-off").hidden = offNow.size === 0;
    $("#limits-off .pill").textContent = [...offNow.keys()].join(", ");
  };
  for (const s of data.sections) {
    const rows = group(s.id, s.title, s.risky ? "" : s.help, { icon: ICON[s.id] || "i-gear", risky: s.risky });
    if (s.id === "lab" && m) rows.append(visitorRow(m));
    const room = s.id === "lab" ? roomRow() : null;
    for (const f of s.fields) {
      // visitor mode's switches stay together, under its own row (issue #805)
      if (room && !room.parentNode && !f.key.startsWith("place:visitor_mode.")) rows.append(room);
      // a safety limit: marked when off; locked (limits_locked: true) = can't be switched
      const field = f.locked ? { ...f, help: `${f.help} Locked: ${f.locked}.` } : f;
      let r = null;
      const markOff = (on) => {
        if (!f.safety) return;
        r?.classList.toggle("limit-off", !on);
        if (on) offNow.delete(f.label); else offNow.set(f.label, true);
        showOff();
      };
      r = fieldRow(field, f.value, async (value) => {
        try {
          const res = await fetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: f.key, value }) });
          const out = res.headers.get("Content-Type")?.includes("json") ? await res.json() : { ok: false, message: "Not saved: the brain had a problem. Its terminal has the details." };
          if (out.ok) { tellHub(); markOff(value); setRestart(out.restart_needed, out.restart_keys); }
          if (out.ok && m?.on && value && f.key === "place:visitor_mode.hide_settings") start();  // hidden at once
          return { ok: out.ok, message: out.message, changed: out.changed, only_in: out.only_in };
        } catch (e) {
          return { ok: false, message: `Not saved: ${e.message}` };
        }
      }, !data.writable || !!f.locked, { label: valueWords(f, f.default), keys: [f.key], changed: !!f.changed, onlyIn: f.only_in });
      markOff(f.value);
      r.dataset.key = f.key;
      // its note "Applies when the brain restarts" has its place kept: the control doesn't move (quick job 82)
      if (f.applies === "restart") r.classList.add("may-restart");
      rows.append(r);
      if (f.key === "place:persona") roundTable(r, !data.writable || !!f.locked, personas);
    }
    // the assistant's languages are this device's own, but belong with the assistant (quick job 82)
    if (s.id === "assistant") rows.append(languageRow());
    if (s.risky) {
      if (s.help) note(rows, s.help);
      rows.append(shutdown);
    }
    if (s.id === "lab" && venues) venuesGroup(venues);
  }
  setRestart(data.restart_needed, data.restart_keys);
  allReset();
}
/** "Reset All to Default…" in the sidebar (quick job 161): every changed setting this page can change. In a venue
 * (issue #806): only that venue's own values; not this device's, and not the values of every venue. */
const allRows = () => venueRows(changedRows());
function allReset() {
  const holder = $("#reset-all"), b = btn("Reset All to Default…", "reset-action");
  holder.replaceChildren(b);
  askFirst(holder, b, () => VENUE
    ? `Reset ${plural(allRows().length, "setting")} of ${VENUE}? The normal values are then valid there. The normal values stay as they are.`
    : `Reset all ${plural(allRows().length, "changed setting")} to the default? This device's settings and, on the brain's computer, the lab's. Each venue keeps its own values.`,
    "Reset All", () => runResets(allRows().map((r) => r.reset)));
  syncResets();
}
function preview(e) {
  const r = e.target.closest(".row");
  if (!r || !$("#preview").offsetWidth) return;
  const title = r.querySelector(".lbl label").textContent;
  $("#preview h2").textContent = title;
  $("#preview-help").textContent = r.querySelector(".help")?.textContent || "";
  const sample = $("#sample");
  sample.replaceChildren();
  sample.style.removeProperty("--c");
  const color = r.querySelector('input[type="color"]');
  if (color) {
    const swatch = document.createElement("span");
    swatch.className = "swatch";
    swatch.style.backgroundColor = color.value;
    sample.append(swatch, color.value);
  } else if (r.dataset.key === "quality") {
    const value = e.target.closest("[data-v]")?.dataset.v || screenGet().quality || "theme";
    const quality = value === "theme" ? theme.quality?.default || "full" : value;
    sample.innerHTML = `<div class="${esc(quality)}">${screenPreview({}, 220)}</div>`;
    sample.append(show(quality));
  } else if (r.personas) {
    const name = e.target.closest(".pname")?.textContent || r.querySelector(".pn")?.textContent;
    const persona = r.personas.find((p) => p.display_name === name || p.id === (e.target.dataset.v || r.querySelector('[aria-pressed="true"][data-v]')?.dataset.v));
    if (persona) {
      sample.innerHTML = screenPreview({}, 180);
      sample.style.setProperty("--c", `var(--${persona.picture?.color || "primary"})`);
      sample.append(persona.display_name, " — ", persona.greeting);
      const hear = btn("Hear It Again");
      hear.onclick = () => {
        const tag = [...r.querySelectorAll(".pname")].find((button) => button.textContent === persona.display_name);
        if (tag && tag.getAttribute("aria-pressed") !== "true") tag.click();
        else if (r.previewVoice) r.previewVoice(persona.id);
        else r.querySelector(".hear")?.click();
      };
      sample.append(hear);
    }
  }
}
for (const event of ["pointerover", "focusin", "input", "click"]) $("#list").addEventListener(event, preview);

/* ---------- issue #556: a warning beside Panels Beside the Core when a hub has no room for a panel ---------- */
// Each hub hides a panel that does not fit on its screen, and tells the brain (its device's hidden_panels).
// This row names the device and the panel. It looks again every few seconds: a hub lays out after a change.
const PANEL_ROWS = ["theme:hub.panels.left", "theme:hub.panels.right"];
async function panelWarnings() {
  const rows = PANEL_ROWS.map((k) => document.querySelector(`#list .row[data-key="${k}"]`)).filter(Boolean);
  if (!rows.length || document.hidden) return;
  const res = await fetch("/api/hub-devices", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  if (!res) return;
  for (const r of rows) {
    const title = (id) => r.querySelector(`input[data-v="${CSS.escape(id)}"]`)?.nextElementSibling?.textContent || id;
    const chosen = new Set([...r.querySelectorAll("input[data-v]:checked")].map((b) => b.dataset.v));
    const lines = [];
    for (const d of res.devices || []) for (const w of d.windows || []) {
      const ids = (w.hidden_panels || []).filter((id) => chosen.has(id));
      if (!ids.length) continue;
      const where = w.label ? `${d.title} (${w.label})` : d.title, names = ids.map(title);
      const what = names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)} do` : `${names[0]} does`;
      lines.push(`${where}: ${what} not fit on the screen, so the hub does not show ${names.length > 1 ? "them" : "it"}.`);
    }
    let box = r.querySelector(".warn");
    if (!box) { box = Object.assign(document.createElement("div"), { className: "warn" }); box.setAttribute("aria-live", "polite"); r.append(box); }
    const text = lines.join(" | ");
    if (box.dataset.text !== text) { box.dataset.text = text; box.replaceChildren(...lines.map((t) => Object.assign(document.createElement("p"), { textContent: t }))); }
  }
}
setInterval(panelWarnings, 4000);
start().then(panelWarnings);
