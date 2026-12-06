// The warning near STOP (issue #627): while LeRobot Control or the trained policy runs, STOP on any page ends it and
// the green arm goes limp. The brain gives the words (/api/stop-warning, "" for nothing); asked once a second.
//   onStopWarning(fn)   fn(text) now and on each change; the first caller starts the asking
//   stopWarning()       the words now
// kit.js shows it under the STOP of a page's bar, the hub beside the STOP in its Window Bar, /web/stop-warning-xr.js
// in the headset.
let text = "";
let asking = false;
const listeners = new Set();

async function ask() {
  try {
    const r = await fetch("/api/stop-warning", { cache: "no-store" });
    const now = r.ok ? String((await r.json()).warning || "") : "";
    if (now !== text) { text = now; for (const fn of listeners) fn(text); }
  } catch { /* the brain is not reachable: the last words stay */ }
  setTimeout(ask, 1000);
}

export const stopWarning = () => text;

export function onStopWarning(fn) {
  listeners.add(fn);
  fn(text);
  if (!asking) { asking = true; ask(); }
}
