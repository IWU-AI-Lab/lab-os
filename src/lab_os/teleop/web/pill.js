// A status pill (the Connected / Control chips of Arm Control, Webcam Control and the Monitor pages).
// No imports, so tests run it with node.

/** Set a pill's words, its look ("on", "off", "warn") and its tooltip. */
export function setPill(el, text, cls, why = "") {
  el.textContent = text;
  el.className = `pill ${cls}`;
  el.title = why;
}
