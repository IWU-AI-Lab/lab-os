// One auto-reconnecting WebSocket to the brain per role, shared by every module on the page.
//   const link = getLink("input");  link.on("status", fn);  link.send({type: "xr_input", ...})  → true if it went out
//   link.stops   STOP on this link: with no connection the page says so (/web/stop.js). The buttons: /web/stops.js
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

/** The `watch` message for these listeners (docs/dev/protocol.md). */
export function watchMessage(listeners) {
  const has = (t) => (listeners[t] || []).length > 0;
  return { type: "watch", status: has("status"), arm: ARM_TYPES.some(has) };
}

/** The link that this page has opened (the input page's first), or undefined. */
export const anyLink = () => links.input || Object.values(links)[0];

export function getLink(role = "input") {
  if (links[role]) return links[role];
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const url = `${scheme}://${location.host}/ws${role === "input" ? "" : `?role=${role}`}`;
  const listeners = {};
  const emit = (type, msg) => (listeners[type] || []).forEach((fn) => fn(msg));
  let ws = null, told = "";
  let lastStops = null; // the brain sends `stops` only when it changed: a later listener gets the last one
  function send(obj) {
    if (!ws || ws.readyState !== WebSocket.OPEN) return false;
    ws.send(JSON.stringify(obj));
    return true;
  }
  const stops = createStop(send);

  // tell the brain what this page uses, again when it changes (a module that shows the arm opens later)
  function tellWatch() {
    const text = JSON.stringify(watchMessage(listeners));
    if (text === told || !ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(text);
    told = text;
  }

  function open() {
    ws = new WebSocket(url);
    ws.onopen = () => {
      told = "";
      tellWatch();
      backOn();
      // a STOP of the last seconds goes out after the page's `hello`, so the brain's list names the device
      try { emit("open"); } finally { stops.opened(); }
    };
    ws.onclose = () => {
      stops.closed();
      emit("close");
      setTimeout(open, 1000);
    };
    ws.onmessage = (e) => {
      const msg = JSON.parse(e.data);
      if (msg.type === "brain_off") showOff(msg);
      if (msg.type === "stops") lastStops = msg;
      emit(msg.type, msg);
    };
  }
  open();

  links[role] = {
    send,
    stops,
    on(type, fn) {
      (listeners[type] ||= []).push(fn);
      if (type === "stops" && lastStops) fn(lastStops);
      tellWatch();
    },
  };
  return links[role];
}
