// Live view of the arms: one bar per joint, driven by the server's `status` messages. Every open arm of the page's
// kind has its own card and its own state chip, also an arm that no hand drives (issue #784). With several arms the
// arm's name says which one it is, with the hand that drives it.
// An arm whose USB is unplugged (quick job 109): its joints card goes, and its chip says "unplugged",
// within a second (the brain checks the USB every half second); it comes back when it is plugged in.
// One page for each kind of robot (quick job 147): /monitor/so101 and /monitor/xarm show only the arms
// of that kind (armView), and say so while none is connected. /monitor is the list (monitor-list.js).
import { armView, armsOf } from "/static/arm/arm-feed.js";
import { KINDS, pageKind } from "/static/arm/kinds.js";
import { heldState, jointLabel } from "/web/words.js";
import { setPill } from "/static/pill.js";
import { showOff } from "/web/off.js";
import { stopButton } from "/web/stops.js";

const $ = (id) => document.getElementById(id);
const KIND = pageKind(location.pathname);
if (KIND) {
  document.title = KINDS[KIND].title;
  $("page-title").textContent = KINDS[KIND].title;
}
const WS_URL = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws?role=monitor`;
const rows = {};

function row(name, lo, hi, box = "joints") {
  const key = `${box}/${name}`;
  if (rows[key]) return rows[key];
  const el = document.createElement("div");
  el.className = "joint";
  el.innerHTML = `<span class="label" title="${name}">${jointLabel(name)}</span>
    <div class="track"><div class="zero"></div><div class="knob"></div></div>
    <span class="value"></span>`;
  $(box).appendChild(el);
  rows[key] = { el, lo, hi, knob: el.querySelector(".knob"), value: el.querySelector(".value") };
  return rows[key];
}

function armState(el, a) {
  if (a.connected === false) setPill(el, `${a.name || "Arm"}: unplugged (USB)`, "warn");
  else if (a.frozen) { const h = heldState(a); setPill(el, h.text, h.cls, h.why); }
  else if (a.clutch) setPill(el, "Following (clutch)", "on");
  else setPill(el, "Holding", "off");
}

function bars(joints, limits, box) {
  for (const [name, v] of Object.entries(joints)) {
    const [lo, hi] = limits[name] || [-180, 180];
    const r = row(name, lo, hi, box);
    r.knob.style.left = `${((v - lo) / (hi - lo)) * 100}%`;
    r.value.textContent = `${v >= 0 ? "+" : ""}${v.toFixed(1)}°`;
  }
}

/** An arm's status with its name and USB state at the top, as armState reads them. */
const plain = (s) => ({ ...s, connected: s.arm?.connected, name: s.arm?.name });

let status = null;
const names = () => armsOf(status, KIND).map((a) => a.name);
const stop = stopButton($("stop"), names); // the arms that this page shows

// each place's parts: the first arm's are in the page, the next ones are made like them
const places = [{ chip: $("state").parentElement, word: $("arm-label"), state: $("state"), box: $("joints"), title: $("joints-title"), hand: $("joints-hand") }];
function place(i) {
  while (places.length <= i) {
    const chip = document.createElement("span"), card = document.createElement("section");
    chip.className = "chip";
    chip.innerHTML = '<b></b><span class="pill off">—</span>';
    card.className = "card grow-card";
    card.innerHTML = `<div class="in gauges" id="joints-${places.length}"><h2><svg class="ico"><use href="/web/design/icons.svg#i-arm"/></svg><span></span> <small></small></h2></div>`;
    places.at(-1).chip.after(chip);
    places.at(-1).box.closest(".card").after(card);
    const box = card.firstElementChild;
    places.push({ chip, word: chip.firstElementChild, state: chip.lastElementChild, box, title: box.querySelector("h2 span"), hand: box.querySelector("small") });
  }
  return places[i];
}
const HAND = { right: "Right Hand", left: "Left Hand" };

function show(raw) {
  status = raw;
  stop.show();
  setPill($("input"), raw.connected ? "Live" : "None", raw.connected ? "on" : "off");
  const who = { free: "Free", ai: "The AI tools" }[raw.control] || "An input page";
  setPill($("control"), who, raw.control === "free" ? "off" : "on");
  const count = names().length, several = count > 1;
  document.body.classList.toggle("no-arm", !count);
  document.body.classList.toggle("two-arms", several);
  for (const [i, p] of places.entries()) p.chip.hidden = p.box.closest(".card").hidden = i >= Math.max(count, 1);
  if (!count) { // no arm of this page's kind is connected
    setPill($("state"), "Not connected", "off");
    $("arm-label").textContent = "Arm";
    $("joints-title").textContent = "Joints"; // the card is hidden: the 3D view says it once
    $("joints-hand").textContent = "";
    return;
  }
  for (let i = 0; i < count; i++) {
    const s = armView(raw, i, KIND), a = plain(s), p = place(i), gone = a.connected === false;
    p.chip.hidden = p.box.closest(".card").hidden = false;
    armState(p.state, a);
    if (p.shown !== a.name) { // another arm at this place: its own joints and limits
      p.shown = a.name;
      for (const el of p.box.querySelectorAll(".joint")) el.remove();
      for (const key of Object.keys(rows)) if (key.startsWith(`${p.box.id}/`)) delete rows[key];
    }
    bars(s.joints, s.limits, p.box.id);
    p.box.closest(".card").classList.toggle("unplugged", gone);
    p.word.textContent = several ? a.name : "Arm";
    p.title.textContent = gone ? `${a.name || "The arm"} is unplugged` : several ? a.name : "Joints";
    const hand = raw.arms?.find((x) => x.name === a.name)?.hand;
    p.hand.textContent = gone ? "" : several ? HAND[hand] || "No hand drives it" : "What the arm reports";
  }
}


function connect() {
  const ws = new WebSocket(WS_URL);
  ws.onopen = () => {
    setPill($("conn"), "Connected", "on");
  };
  ws.onclose = () => {
    setPill($("conn"), "Disconnected", "off");
    setTimeout(connect, 1000);
  };
  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.type === "status") show(msg);
    else if (msg.type === "brain_off") showOff(msg); // "lab-os is off" (issue #589)
  };
}

connect();
