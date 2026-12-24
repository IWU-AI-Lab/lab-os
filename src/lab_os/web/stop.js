// STOP from a page to the brain (issues #751, #772). Every STOP goes out here, so a STOP that does not reach the
// brain never goes away in silence. tests/test_stop_not_sent.py finds a page that sends STOP in another way.
// The buttons: /web/stops.js.
// Each STOP has a number, and the brain answers it with "received" (`stop_received`, docs/dev/protocol.md). This says
// nothing about the robot. No answer in 0.5 s: "STOP not sent …" shows, and the page opens a new connection and sends
// the same STOP again, with the same number: the brain counts it once.
//   const stops = createStop(post, {renew})   post(msg): send it on this link's connection now; true if it went out
//                                    renew(): close this connection and open a new one now
//   stops.send({targets, device})    a STOP button. With no connection the message shows at once
//   stops.sent({targets, device, number})   a STOP that went out in another message (A/X in the headset's xr_input)
//   stops.received(number)           the brain's answer
//   stops.opened()                   the connection is new: each STOP of the last 5 s with no answer goes out (true);
//                                    an older one never does: it must not surprise a person later
//   stops.closed()                   the connection is gone
//   stops.notSent, stops.closable    does the message show? may the person close it (only with a connection)?
//   stops.dismiss()                  the person closes the message
//   unsent                           {notSent, closable, dismiss()} of all the page's links together
// The message is near STOP on the page. In the headset, the open window's status shows it too. /static/link.js makes one for each link: link.stops.
import { STOP_NOT_SENT } from "./words.js";

export const RESEND_MS = 5000;
export const ANSWER_MS = 500;

/** A number that no other STOP has, also not from another page. (`crypto.randomUUID` needs https.) */
export const stopNumber = () => Array.from(crypto.getRandomValues(new Uint32Array(4)), (n) => n.toString(36)).join("-");

// this page's STOPs with no answer yet, on every link, the oldest first: {msg, at, stops, went, warned, renewed}
let waiting = [];

export function createStop(post, { renew = () => {}, now = Date.now, later = (fn, ms) => setTimeout(fn, ms) } = {}) {
  let up = false;
  const mine = () => waiting.filter((e) => e.stops === stops);
  // the wall clock: it also runs while a phone sleeps
  const live = (e) => now() - e.at >= 0 && now() - e.at <= RESEND_MS;
  function add(msg, went) {
    // pressed again with no connection: one STOP for the same robots is enough
    if (!went) waiting = waiting.filter((e) => e.stops !== stops || e.went || `${e.msg.targets}` !== `${msg.targets}`);
    const e = { msg, at: now(), stops, went, warned: !went, renewed: false };
    waiting.push(e);
    later(() => noAnswer(e), ANSWER_MS);
    tell();
  }
  function noAnswer(e) {
    if (!waiting.includes(e)) return;
    e.warned = true;
    tell();
    if (e.renewed) return; // one new connection for each press: on a slow network the answer needs its time
    for (const x of mine()) x.renewed = true;
    renew();
  }
  const stops = {
    get notSent() { return mine().some((e) => e.warned); },
    get closable() { return up && stops.notSent; },
    send(extra = {}) {
      const msg = { type: "stop", ...extra, number: extra.number || stopNumber() };
      const went = !!post(msg);
      add(msg, went);
      return went;
    },
    sent(extra) { add({ type: "stop", ...extra }, true); },
    received(number) {
      const at = waiting.findIndex((e) => e.msg.number === number);
      if (at < 0) return;
      // it also ends the message of an older STOP that is never sent again
      waiting = waiting.filter((e, i) => i > at || (i < at && live(e)));
      tell();
    },
    opened() {
      up = true;
      let any = false;
      for (const e of mine()) if (live(e) && post(e.msg)) any = e.went = true;
      tell();
      return any;
    },
    closed() { up = false; tell(); },
    dismiss() {
      if (!up) return;
      waiting = waiting.filter((e) => e.stops !== stops || !e.warned);
      tell();
    },
  };
  return stops;
}

const holders = () => [...new Set(waiting.filter((e) => e.warned).map((e) => e.stops))];
export const unsent = {
  get notSent() { return holders().length > 0; },
  get closable() { const all = holders(); return all.length > 0 && all.every((s) => s.closable); },
  dismiss() { for (const s of holders()) s.dismiss(); },
};

const tell = () => { if (globalThis.document) showNote(); };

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
let note = null;

function showNote() {
  const { notSent, closable } = unsent;
  if (!note) {
    if (!notSent) return;
    note = makeNote();
  }
  note.hidden = !notSent;
  note.querySelector("button").hidden = !closable;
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
  close.addEventListener("click", () => unsent.dismiss());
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
