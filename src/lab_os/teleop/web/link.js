// One auto-reconnecting WebSocket to the brain per role, shared by every module on the page.
//   const link = getLink("input");  link.on("status", fn);  link.send({type: "xr_input", ...})  → true if it went out
//   link.stops   STOP on this link: with no answer from the brain the page says so, and this link opens a new
//                connection (/web/stop.js). The buttons: /web/stops.js
// Message format: docs/dev/protocol.md. Events "open" / "close" fire on (re)connect / disconnect.
// "brain_off" (the hub's "Shut down lab-os") covers the page with "lab-os is off" (/web/off.js); the page
// reloads once the brain answers again.
// The link tells the brain what the page uses (issue #454: the `watch` message): the 10 Hz `status` only when
// something listens for it, the arm_* messages only when something listens for one of them. A page that shows
// no arm (the Command Center, the VR hub without an arm) then gets neither.
import { backOn, showOff } from "/web/off.js";
import { createStop } from "/web/stop.js";

const links = {};
const ARM_TYPES = ["arm_command", "arm_stop", "arm_resume"];

/** The `watch` message for these listeners (docs/dev/protocol.md). `questions`: {questions, device}, for a page that
 *  shows the questions of an AI (issue #777). */
export function watchMessage(listeners, questions = null) {
  const has = (t) => (listeners[t] || []).length > 0;
  return { type: "watch", status: has("status"), arm: ARM_TYPES.some(has), ...questions };
}

/** The link that this page has opened (the input page's first), or undefined. */
export const anyLink = () => links.input || Object.values(links)[0];

export function getLink(role = "input") {
  if (links[role]) return links[role];
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const url = `${scheme}://${location.host}/ws${role === "input" ? "" : `?role=${role}`}`;
  const listeners = {};
  const emit = (type, msg) => (listeners[type] || []).forEach((fn) => fn(msg));
  let ws = null, told = "", retry = 0, asks = null;
  let lastStops = null; // the brain sends `stops` only when it changed: a later listener gets the last one
  function send(obj) {
    if (!ws || ws.readyState !== WebSocket.OPEN) return false;
    ws.send(JSON.stringify(obj));
    return true;
  }
  const stops = createStop(send, { renew });

  // tell the brain what this page uses, again when it changes (a module that shows the arm opens later)
  function tellWatch() {
    const text = JSON.stringify(watchMessage(listeners, asks));
    if (text === told || !ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(text);
    told = text;
  }

  /** A STOP got no answer (issue #772): the browser can keep a dead connection open for some seconds. */
  function renew() {
    const old = ws;
    if (old.readyState === WebSocket.CONNECTING) return; // the new one is on its way
    clearTimeout(retry);
    if (old.readyState === WebSocket.CLOSED) return open(); // the page knows: do not wait for the next try
    old.close(); // its `onclose` can come much later, and says nothing then
    stops.closed();
    try { emit("close"); } finally { open(); }
  }

  function open() {
    const mine = (ws = new WebSocket(url));
    ws.onopen = () => {
      if (mine !== ws) return;
      told = "";
      tellWatch();
      backOn();
      // a STOP of the last seconds goes out after the page's `hello`, so the brain's list names the device
      try { emit("open"); } finally { stops.opened(); }
    };
    ws.onclose = () => {
      if (mine !== ws) return;
      stops.closed();
      emit("close");
      retry = setTimeout(open, 1000);
    };
    ws.onmessage = (e) => {
      if (mine !== ws) return;
      const msg = JSON.parse(e.data);
      if (msg.type === "stop_received") stops.received(msg.number);
      if (msg.type === "brain_off") showOff(msg);
      if (msg.type === "stops") lastStops = msg;
      emit(msg.type, msg);
    };
  }
  open();

  links[role] = {
    send,
    stops,
    /** This page shows the questions of an AI, as "ai", "hub" or "page" (/web/ai-question.js). */
    showsQuestions(kind, device) {
      asks = { questions: kind, device };
      tellWatch();
    },
    on(type, fn) {
      (listeners[type] ||= []).push(fn);
      if (type === "stops" && lastStops) fn(lastStops);
      tellWatch();
    },
  };
  return links[role];
}
