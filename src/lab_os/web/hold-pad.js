// Hold-to-drive buttons (the Raspbot and ROS 2 Control pages; quick job 72, issues #448 and #708).
//
// press(dir) runs at once and again every 100 ms while a button is held; release() runs once when it is let
// go. A button stays held as long as the finger, the mouse button or the key is down (issue #708).
//
// Issue #448: on the Pi touchscreen a button stayed pressed after the finger lifted, and the car kept moving
// (the page sends a command every 100 ms, so the brain's freeze never starts). Each of these notices a lifted
// finger and lets go: pointerup, pointercancel and lostpointercapture on the button; a pointerup,
// pointercancel, touchend or touchcancel anywhere on the page, with any pointer id; the held mouse or pen
// moving with no button down (its pointerup got lost). A held key lets go on its own keyup. The page also
// lets go on STOP, blur, pagehide, visibilitychange and a lost connection (releasePads in raspbot.html).
//
// Issue #708: a long press (contextmenu) let go too. But an Android phone sends contextmenu after about one
// second while the finger is still down, so the car stopped. Now a long press only opens no menu. With no
// menu, the browser does not end the touch, and the finger's own pointerup still comes.

const REPEAT_MS = 100;
const PAGE_RELEASES = ["pointerup", "pointercancel", "touchend", "touchcancel"];
// a long press selects no text and shows no callout (Save image, Copy link)
const NO_SELECT = { "-webkit-touch-callout": "none", "user-select": "none", "-webkit-user-select": "none", "touch-action": "none" };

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
  const pointerHolds = () => typeof held === "number";
  const pointerLetGo = () => { if (pointerHolds()) letGo(); };
  for (const button of pad.querySelectorAll("button[data-dir]")) {
    for (const [name, value] of Object.entries(NO_SELECT)) button.style?.setProperty?.(name, value);
    button.addEventListener("pointerdown", (e) => {
      if (e.button !== 0) return;
      try { button.setPointerCapture(e.pointerId); } catch { /* the pointer is already gone */ }
      hold(e.pointerId, button);
    });
    for (const event of ["pointerup", "pointercancel", "lostpointercapture"]) {
      button.addEventListener(event, (e) => letGo(e.pointerId));
    }
    button.addEventListener("contextmenu", (e) => e.preventDefault());
    button.addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      e.preventDefault();
      if (!e.repeat) hold(button, button);
    });
  }
  // anywhere on the page: a touchscreen that loses the button's own pointerup still stops the car
  for (const event of PAGE_RELEASES) win.addEventListener(event, pointerLetGo, true);
  // the held mouse or pen moves with no button down: its pointerup got lost
  win.addEventListener("pointermove", (e) => { if (e.buttons === 0) letGo(e.pointerId); }, true);
  // a long press while a button is held: no menu (a menu ends the touch), and the button stays held
  win.addEventListener("contextmenu", (e) => { if (pointerHolds()) e.preventDefault(); }, true);
  win.addEventListener("keyup", (e) => {
    if (e.key === "Enter" && held === active) letGo(active);
  });
  return { hold, letGo };
}
