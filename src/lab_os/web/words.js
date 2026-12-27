// The words every page shows for the same things (quick job 153), so that one thing has one name.
// No imports, so tests run it with node.
//   jointLabel("shoulder_pan")  → "Shoulder Pan" (the code name goes in the tooltip)
//   held(needsRelease, how)     → {text: "Held still", why: what to do} for an arm that holds still
//   heldState(arm, how)         → {text, cls, why} for its pill: held still, stopped by a STOP that is on, or a STOP
//                                 that is not confirmed
//   cap("connected")            → "Connected": status words start with a capital letter (docs/design/DESIGN.md)

/** "shoulder_pan" → "Shoulder Pan". */
export function jointLabel(name) {
  return String(name ?? "").split(/[_\s]+/).filter(Boolean).map((w) => w[0].toUpperCase() + w.slice(1)).join(" ");
}

/** The first letter as a capital ("" stays ""). */
export const cap = (s) => (s ? String(s)[0].toUpperCase() + String(s).slice(1) : "");

/** An arm that holds still (the brain froze it: start, STOP, a lost input). The words stay calm: it is
 * the safety system working, not a fault (docs/design/DESIGN.md → "Held"). `how`: what lets it go. */
export function held(needsRelease, how = "the grip") {
  return {
    text: "Held still",
    why: needsRelease ? `Held still for safety. Let go of ${how}, then take it again to move.` : "Held still for safety.",
  };
}

/** The arm didn't take the stop command (status.stop_failed, issue #623): it may still move. */
export const STOP_FAILED = "STOP not confirmed: press STOP again";

/** The same for a pill in a page's bar: longer words moved the STOP button to a second row. */
export const STOP_FAILED_PILL = "STOP not confirmed";

/** A STOP that the brain did not answer: no connection (issue #751), or no answer in 0.5 s (issue #772; /web/stop.js). */
export const STOP_NOT_SENT_ROWS = ["STOP not sent: no answer from the brain.", "Press STOP on another screen."];
export const STOP_NOT_SENT = STOP_NOT_SENT_ROWS.join(" ");

/** A frozen arm's pill: `arm` has `stop_failed`, `stopped` (which STOP is on, issue #750) and `needs_release` (the
 * status, or one of its `arms`). */
export function heldState(arm, how = "the grip") {
  return arm.stop_failed
    ? { text: STOP_FAILED_PILL, cls: "bad", why: "The stop command failed. The arm can still move. Press STOP again. If STOP does not work, switch off the arm's power." }
    : arm.stopped ? { text: "Stopped", cls: "bad", why: arm.stopped }
    : { ...held(arm.needs_release, how), cls: "held" };
}
