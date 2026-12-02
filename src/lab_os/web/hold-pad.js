// Hold-to-drive buttons (the Raspbot page; quick job 72, issue #448).
//
// press(dir) runs at once and again every 100 ms while a button is held; release() runs once when it is let
// go. Issue #448: on the Pi touchscreen a button stayed pressed after the finger lifted, and the car kept
// moving (the page sends a command every 100 ms, so the brain's freeze never starts). Each of these lets go:
// pointerup, pointercancel and lostpointercapture on the button; a pointerup, pointercancel, touchend or
// touchcancel anywhere on the page; a long press (contextmenu). A held key lets go on its own keyup.
// The page also lets go on blur, pagehide and visibilitychange (releasePads in raspbot.html).

const REPEAT_MS = 100;
const PAGE_RELEASES = ["pointerup", "pointercancel", "touchend", "touchcancel", "contextmenu"];

/**
 * Make each `button[data-dir]` in `pad` a hold-to-drive button. `win` gets the page-wide listeners (the
 * window; a test passes its own). Returns { hold(input, button), letGo(input?) }: letGo() with no input
 * lets go of whatever is held.
 */
export function bindPad(pad, press, release, win = globalThis) {
  let held = null, timer = null, active = null;
  function hold(input, button) {
    if (held != null || !button || button.disabled) return;
    held = input;
    active = button;
    active.classList.add("lit");
    const repeat = () => press(button.dataset.dir);
    repeat();
    timer = setInterval(repeat, REPEAT_MS);
  }
  function letGo(input) {
    if (held == null || (input != null && held !== input)) return;
    held = null;
    clearInterval(timer);
    active.classList.remove("lit");
    active = null;
    release?.();
  }
  // a finger or a mouse holds the button (a number: the pointer's id; a key holds it with a string)
  const pointerLetGo = () => { if (typeof held === "number") letGo(); };
  for (const button of pad.querySelectorAll("button[data-dir]")) {
    button.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      try { button.setPointerCapture(e.pointerId); } catch { /* the pointer is already gone */ }
      hold(e.pointerId, button);
    });
    for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
      button.addEventListener(event, (e) => letGo(e.pointerId));
    }
    // a long press opens no menu, and the car stops
    button.addEventListener("contextmenu", (e) => { e.preventDefault(); pointerLetGo(); });
    button.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      if (!e.repeat) hold(button, button);
    });
  }
  // anywhere on the page: a touchscreen that loses the button's own pointerup still stops the car
  for (const event of PAGE_RELEASES) win.addEventListener(event, pointerLetGo, true);
  win.addEventListener("keyup", (e) => {
    if (e.key === "Enter" && held === active) letGo(active);
  });
  return { hold, letGo };
}
