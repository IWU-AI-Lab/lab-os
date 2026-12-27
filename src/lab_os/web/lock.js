// The screen lock on a page (issue #782): the Command Center keeps this device on one activity. The brain checks
// each change of a screen (hub/hub_devices.py -> may_change); here the ways out of the page are off, a press on one
// says why, and a small lock with the activity's name shows. A lock takes nothing else away.
//
//   lockNow()       the lock now: {mode, id, title}, or null
//   setLock(lock)   the brain's word (device.js -> onLock, or watchLock)
//   refuse(e)       locked: stop this press, say "This screen is locked to ...", return true
//   watchLock()     a page with no link to the brain's device list asks by itself
//
// In a page inside the hub, the hub's own copy (the top window's) has the lock and shows the words.

const STYLE = `
#screen-lock { position: fixed; z-index: 30; right: env(safe-area-inset-right, 0px); bottom: env(safe-area-inset-bottom, 0px);
  display: grid; place-items: center; width: 1.7rem; height: 1.7rem; padding: 0; border: 0; background: none; color: var(--accent, #ff9a2e); cursor: help; }
#screen-lock svg { width: 1.1rem; height: 1.1rem; fill: none; stroke: currentColor; stroke-width: 1.6; }
#screen-lock-say { position: fixed; z-index: 60; left: 50%; bottom: 3.2rem; translate: -50% 0; max-width: 90vw; padding: 0.7rem 1.1rem; pointer-events: none;
  font: 600 max(14px, 1rem)/1.3 var(--f-ui, system-ui, sans-serif); color: var(--accent, #ff9a2e); background: var(--surface, #0b161c); border: 1px solid var(--accent, #ff9a2e); }
#screen-lock[hidden], #screen-lock-say[hidden] { display: none; }`;
const LOCK = `<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="10.5" width="14" height="10"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/></svg>`;
const SAY_MS = 4000;

let lock = null, badge = null, words = null, timer = 0;
const listeners = new Set();
const sentence = () => `This screen is locked to ${lock.title}.`;

function draw() {
  if (!badge) {
    if (!lock) return;
    document.head.append(Object.assign(document.createElement("style"), { textContent: STYLE }));
    badge = Object.assign(document.createElement("button"), { id: "screen-lock", type: "button", innerHTML: LOCK });
    badge.addEventListener("click", (e) => { e.stopPropagation(); say(); });
    words = Object.assign(document.createElement("div"), { id: "screen-lock-say", hidden: true });
    words.setAttribute("role", "status");
    document.body.append(badge, words);
  }
  badge.hidden = !lock;
  if (lock) {
    badge.title = sentence();
    badge.setAttribute("aria-label", sentence());
  } else words.hidden = true;
}
function say() {
  if (!lock) return;
  words.textContent = sentence();
  words.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (words.hidden = true), SAY_MS);
}
const mine = {
  now: () => lock,
  say,
  set(next) {
    lock = next || null;
    draw();
    for (const f of listeners) f(lock);
  },
};
if (window.self === window.top) window.labOsLock = mine;
function top() {
  try { return window.top.labOsLock || mine; } catch { return mine; }  // another origin above this page
}

export const lockNow = () => top().now();
export const setLock = (next) => top().set(next);
/** Call `f(lock)` at each change on this page (not in a page inside the hub). */
export const onLock = (f) => { listeners.add(f); f(lock); };
export const sayLocked = () => top().say();
export function refuse(e) {
  if (!lockNow()) return false;
  e?.preventDefault?.();
  e?.stopImmediatePropagation?.();
  sayLocked();
  return true;
}

// a link to another page: not active while locked. A file, a picture and this same page (the Phone Remote's secure
// address) are in the activity.
addEventListener("click", (e) => {
  const a = e.target.closest?.("a[href]");
  if (!a || !lockNow() || a.hasAttribute("download") || !/^https?:$/.test(a.protocol)) return;
  if (a.pathname === location.pathname || a.pathname.startsWith("/api/") || /\.[a-z0-9]+$/i.test(a.pathname)) return;
  refuse(e);
}, true);

const EVERY_MS = 5000;
/** A page opened by itself. At its start the brain sends it back when it is not the activity (the browser can show
 *  its own copy of a page without asking). `keep`: ask again, for a page that does not hear it from the brain. */
export async function watchLock(keep) {
  const ask = async (first) => {
    try {
      const r = await fetch(`/api/screen-lock?path=${encodeURIComponent(location.pathname)}`, { cache: "no-store" });
      if (!r.ok) return;
      const m = await r.json();
      if (first && m.back) { location.replace(m.back); return; }
      if (first || keep) setLock(m.lock);
    } catch { /* the brain does not answer: the lock stays as it is */ }
  };
  await ask(true);
  if (keep) setInterval(() => ask(false), EVERY_MS);
}
