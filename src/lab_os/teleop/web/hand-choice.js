// Controllers or bare hands in VR and AR Arm Control (quick job 114, the builder 2026-11-24: "HUGE issue").
// Before, putting the controllers down switched to the hands by itself. Now only the choice drives:
//   hands: false  the controllers drive; put down, the arm holds still (the Quest's hands do nothing)
//   hands: true   the bare hands drive (Hands in the Arm Control options); controllers do nothing
//   auto:  true   the old way: the controllers win, the hands drive while the controllers are down
// Kept in this browser, set in the hub's Arm Control options. No imports, so the tests run it with node.

export const HANDS_KEY = "lab-os.xr-hands"; // "1": Hands chosen
export const AUTO_HANDS_KEY = "lab-os.xr-auto-hands"; // "1": switch to Hands by itself

/** This browser's choice: {hands, auto}; both false when nothing was chosen. */
export function loadHandChoice(store = globalThis.localStorage) {
  try {
    return { hands: store?.getItem(HANDS_KEY) === "1", auto: store?.getItem(AUTO_HANDS_KEY) === "1" };
  } catch {
    return { hands: false, auto: false }; // private window
  }
}

export function saveHandChoice(c, store = globalThis.localStorage) {
  try {
    store?.setItem(HANDS_KEY, c.hands ? "1" : "0");
    store?.setItem(AUTO_HANDS_KEY, c.auto ? "1" : "0");
  } catch { /* private window: this session only */ }
}

/** A WebXR pose as the message has it. `estimated`: the headset's cameras do not see the controller (or the
 * hand), and the position is a guess: the brain holds the arm (issue #648). Only there when it is true. */
export function readPose(pose) {
  const p = pose?.transform.position, o = pose?.transform.orientation;
  return {
    pos: p ? [p.x, p.y, p.z] : null,
    quat: o ? [o.x, o.y, o.z, o.w] : null,
    ...(pose?.emulatedPosition ? { estimated: true } : {}),
  };
}

/** Bare hands: the hands to send. While the left hand (its pinch is the clutch) is out of view, the right
 * one has no position: the brain can't tell a lost pinch from one let go, so it waits for a new pinch
 * (issue #628). While the left hand's position is an estimate, so is its pinch: the right one is sent as
 * an estimate too (issue #648). `left`: the left hand as it was read, or undefined. */
export function pinchInView(hands, left) {
  if (!hands.right) return hands;
  if (!left?.pos) return { ...hands, right: { ...hands.right, pos: null, quat: null } };
  return left.estimated ? { ...hands, right: { ...hands.right, estimated: true } } : hands;
}

/** Which input drives this frame: "controllers", "hands" or null (auto, and nothing in view). */
export function pickSource(controllersSeen, handsSeen, { hands, auto }) {
  if (auto) return controllersSeen ? "controllers" : handsSeen ? "hands" : null;
  return hands ? "hands" : "controllers";
}
