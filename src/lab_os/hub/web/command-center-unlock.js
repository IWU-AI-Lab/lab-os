// The Command Center's unlock view (issue #785): the PIN, typed or with the number buttons, or a card. The brain
// checks both (/api/command-center/unlock). While this page is on the screen it asks the brain every second: that
// is what "waits for a card" means. A card swiped on the brain's own reader or on another computer opens this page
// at its next question. The PIN and a card's number are never stored or logged here.
import { getLink } from "/static/link.js";
import { swipeKeys } from "./card-keys.js";

if (window.self === window.top) getLink("monitor");  // "lab-os is off", as on the Command Center

const $ = (s) => document.querySelector(s);
const ASK_MS = 1000, MAX = 8, MIN = 4;
const id = Array.from(crypto.getRandomValues(new Uint32Array(3)), (n) => n.toString(36)).join("");
let pin = "", busy = false, waitUntil = 0, said = "", open = false;

const left = () => Math.max(0, Math.ceil((waitUntil - performance.now()) / 1000));
function draw() {
  $("#pin").innerHTML = "<i></i>".repeat(pin.length);
  $("#pin").setAttribute("aria-valuetext", `${pin.length} digits`);
  const s = left();
  $("#ok").disabled = busy || s > 0 || pin.length < MIN;
  const time = s >= 60 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")} min` : `${s} s`;
  const text = s ? `${said || "Too many wrong tries."} Try again in ${time}.` : said;
  if ($("#say").textContent !== text) $("#say").textContent = text;
}
/** The brain's answer to a try: a message, and the seconds to wait. */
function answer(message, seconds) {
  if (message) said = message;
  if (seconds > 0) waitUntil = performance.now() + seconds * 1000;
  else if (waitUntil) { waitUntil = 0; if (!message) said = ""; }
  draw();
}
function opened() { open = true; location.reload(); }
async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}
async function attempt(body) {
  if (busy || open || left()) return;
  busy = true;
  said = "";
  draw();
  try {
    const r = await post("/api/command-center/unlock", body);
    if (r.ok) return opened();
    answer(r.message, r.left || 0);
  } catch {
    answer("The brain does not answer. Try again.", 0);
  } finally {
    busy = false;
    pin = "";
    draw();
  }
}
const enter = () => { if (pin.length >= MIN) attempt({ pin }); };
function digits(text) {
  if (busy) return;
  const add = text.replace(/[^0-9]/g, "");
  if (add && !left()) said = "";
  pin = (pin + add).slice(0, MAX);
  draw();
}
const del = () => { pin = pin.slice(0, -1); draw(); };

// a card reader that types into this page (a Mac or Windows brain): the page needs the focus
addEventListener("keydown", swipeKeys({
  active: () => !open,
  onSwipe: (card) => attempt({ card }),
  insert: digits,
  undo: (first) => { if (/\d/.test(first)) del(); },
}), true);
addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (/^[0-9]$/.test(e.key)) digits(e.key);
  else if (e.key === "Backspace") del();
  else if (e.key === "Enter" && !e.target.closest?.("button, a")) enter();
  else return;
  e.preventDefault();
});
document.querySelector(".keys").addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.id === "del") del();
  else if (b.id === "ok") enter();
  else digits(b.textContent);
  $("#pin").focus({ preventScroll: true });  // Enter on the keyboard is then OK, not this button again
});

const onScreen = () => document.visibilityState === "visible";
async function ask() {
  if (open) return;
  try {
    const m = await post("/api/command-center/unlock/wait", { id, on: onScreen() });
    if (m.open) return opened();
    if (!busy) answer(m.said || "", m.left || 0);
    const ready = m.card?.ready || (m.card?.keys && document.hasFocus());
    $("#swipe").textContent = ready ? "Or swipe your card" : "";
  } catch { /* the brain is off or starts again: kit.js says it */ }
  setTimeout(ask, ASK_MS);
}
addEventListener("pagehide", () => {
  if (!open) navigator.sendBeacon("/api/command-center/unlock/wait", JSON.stringify({ id, on: false }));
});
setInterval(draw, 250);
draw();
$("#pin").focus({ preventScroll: true });
ask();
