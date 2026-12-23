// STOP from a page to the brain (issue #751). Every STOP goes out here, so a STOP that cannot go out never goes away
// in silence. tests/test_stop_not_sent.py finds a page that sends STOP in another way. The buttons: /web/stops.js.
//   const stops = createStop(post)   post(msg): send it on this page's connection now; true if it went out
//   stops.send({targets, device})    a STOP button. No connection: "STOP not sent …" shows, and the STOP is kept
//                                    (a second one with another target: both go out)
//   stops.opened()                   the connection is back: a STOP of the last 5 s goes out now (true), an older
//                                    one never does: it must not surprise a person later
//   stops.closed()                   the connection is gone
//   stops.went()                     a STOP went out in another message (A/X in the headset's xr_input)
//   stops.notSent, stops.closable    is a STOP not sent? may the person close the message (only with a connection)?
//   stops.dismiss()                  the person closes the message
// The message is near STOP on the page. In the headset, the open window's status shows it too. /static/link.js makes one for each link: link.stops.
import { STOP_NOT_SENT } from "./words.js";

export const RESEND_MS = 5000;

export function createStop(post, { now = Date.now } = {}) {
  let missed = null; // the STOP that did not go out: {msg, at}
  let up = false;
  const stops = {
    get notSent() { return !!missed; },
    get closable() { return !!missed && up; },
    send(extra = {}) {
      const msg = { type: "stop", ...extra };
      if (missed?.msg.targets && extra.targets) msg.targets = [...new Set([...missed.msg.targets, ...extra.targets])];
      up = !!post(msg);
      missed = up ? null : { msg, at: now() };
      tell();
      return up;
    },
    opened() {
      up = true;
      const age = missed ? now() - missed.at : -1; // the wall clock: it also runs while a phone sleeps
      const sent = age >= 0 && age <= RESEND_MS && !!post(missed.msg);
      if (sent) missed = null;
      tell();
      return sent;
    },
    closed() { up = false; tell(); },
    went() { if (missed) { missed = null; tell(); } },
    dismiss() { if (up) stops.went(); },
  };
  const tell = () => { if (globalThis.document) showNote(stops); };
  return stops;
}

/* ---------- the message on the page ---------- */
const CSS = `
#stop-note { position: fixed; z-index: 26; display: flex; align-items: center; gap: 0.6rem; box-sizing: border-box;
  max-width: min(28rem, calc(100vw - 1rem)); padding: 0.5rem 0.8rem; pointer-events: none;
  font: 600 max(13px, 0.95rem)/1.3 var(--f-ui, system-ui, sans-serif); color: var(--danger, #ff2436);
  background: var(--surface, #0b161c); border: 1px solid var(--danger, #ff2436); }
#stop-note[hidden], #stop-note button[hidden] { display: none; }
#stop-note button { flex: none; min-width: 44px; min-height: 44px; padding: 0; pointer-events: auto; cursor: pointer;
  font: 600 1.3rem/1 var(--f-ui, system-ui, sans-serif); color: var(--text, #d4eef5); background: none; border: 1px solid var(--line, #1f3d48); }
`;
const waiting = new Set(); // each connection of this page with a STOP that was not sent
let note = null;

function showNote(stops) {
  if (stops.notSent) waiting.add(stops);
  else waiting.delete(stops);
  if (!note) {
    if (!waiting.size) return;
    note = makeNote();
  }
  note.hidden = !waiting.size;
  note.querySelector("button").hidden = ![...waiting].every((s) => s.closable);
  place();
}

function makeNote() {
  const style = document.createElement("style");
  style.textContent = CSS;
  const box = document.createElement("div");
  box.id = "stop-note";
  box.setAttribute("role", "alert");
  const words = document.createElement("span");
  words.textContent = STOP_NOT_SENT;
  const close = document.createElement("button");
  close.type = "button";
  close.textContent = "×";
  close.title = "Close";
  close.setAttribute("aria-label", "Close");
  close.addEventListener("click", () => { for (const s of [...waiting]) s.dismiss(); });
  box.append(words, close);
  document.head.append(style);
  document.body.append(box);
  addEventListener("resize", place);
  // the words under STOP (/web/stops.js) come and go at the same place: this message goes under them
  const warn = document.querySelector(".bar .stop-warn");
  if (warn) new MutationObserver(place).observe(warn, { attributes: true, childList: true });
  return box;
}

/** Under the STOP of the page's bar (Stop All, on a page with no other STOP). In the hub's window that STOP is in the strip above the page: at the top. */
function place() {
  if (note.hidden) return;
  const seen = (sel) => {
    const r = document.querySelector(sel)?.getBoundingClientRect();
    return r?.width ? r : null;
  };
  const stop = seen(".bar .stop") || seen(".stop-all"), warn = seen(".bar .stop-warn");
  const left = !stop || stop.left + stop.right < innerWidth;
  note.style.top = `${Math.max(stop?.bottom ?? 0, warn?.bottom ?? 0) + 6}px`;
  note.style.left = left ? `${Math.max(8, stop?.left ?? 8)}px` : "auto";
  note.style.right = left ? "auto" : `${Math.max(8, innerWidth - stop.right)}px`;
}
