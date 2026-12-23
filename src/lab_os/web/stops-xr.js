// STOP and Resume in the headset (issue #750; the page's part: /web/stops.js). Each robot window has the two planes
// beside its STOP: Arm Control's status box, the VR hub's windows and Raspbot Control in VR.
//   stopLine(w, h, targets)    one amber line in a dark box: what is stopped and by which button, and that the green
//                              arm goes limp; red when a STOP is not confirmed. Not there while there is nothing to say
//   resumePlane(w, h, targets) the Resume button, there only while something is stopped. `mesh.userData.press()`
//                              presses it, `mesh.userData.hover` lights it; the hub's pointer gets {kind: "resume"}
//   HeadsetStops               A or X, and A and X together
// `targets()`: the robots' names, or AI, or ALL.
import * as THREE from "three";
import { ALL, onStops, pressResume, pressStop, stopState } from "/web/stops.js";
import { theme } from "/web/theme.js";

const C = theme.colors || {};
const ACCENT = C.accent || "#ff9a2e", DANGER = C.danger || "#ff2436", OK = C.ok || "#3ee07f", DIM = C.offline || "#56636a";
const FONT = theme.font?.family || "'Chakra Petch', system-ui, sans-serif";

function plane(w, h) {
  const canvas = document.createElement("canvas");
  canvas.height = 96;
  canvas.width = Math.round((96 * w) / h);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ map: texture, transparent: true }));
  mesh.visible = false;
  let last = "";
  /** The words in the middle, smaller when they are long, so nothing is cut. */
  function draw(text, color, fill = 0, textColor = color) {
    const key = JSON.stringify([text, color, fill, textColor]);
    if (key === last) return;
    last = key;
    const g = canvas.getContext("2d"), W = canvas.width, H = canvas.height;
    g.clearRect(0, 0, W, H);
    g.globalAlpha = 0.92; g.fillStyle = C.background || "#05080b"; g.fillRect(0, 0, W, H);
    g.globalAlpha = fill; g.fillStyle = color; g.fillRect(0, 0, W, H); g.globalAlpha = 1;
    g.strokeStyle = color; g.lineWidth = 4; g.strokeRect(2, 2, W - 4, H - 4);
    g.textAlign = "center"; g.textBaseline = "middle"; g.fillStyle = textColor;
    const font = (size) => { g.font = `600 ${size}px ${FONT}`; };
    font(H * 0.52);
    font(H * 0.52 * Math.min(1, (W - H * 0.5) / g.measureText(text).width));
    g.fillText(text, W / 2, H / 2);
    texture.needsUpdate = true;
  }
  return { mesh, draw };
}

export function stopLine(w, h, targets) {
  const { mesh, draw } = plane(w, h);
  mesh.userData.show = () => {
    const s = stopState(targets());
    // one line: the most important words
    const text = s.failed ? s.failed : s.stopped ? s.said : s.warning;
    mesh.visible = !!text;
    if (text) draw(text, s.failed ? DANGER : ACCENT);
  };
  onStops(mesh.userData.show);
  return mesh;
}

export function resumePlane(w, h, targets) {
  const { mesh, draw } = plane(w, h);
  mesh.userData.hover = false;
  mesh.userData.show = () => {
    const s = stopState(targets());
    mesh.visible = s.stopped;
    if (s.stopped) draw(`Resume ${s.name}`, s.mayResume ? OK : DIM, mesh.userData.hover && s.mayResume ? 0.5 : 0.22, s.mayResume ? C.hot || "#eafcff" : DIM);
  };
  mesh.userData.press = () => { if (stopState(targets()).mayResume) pressResume(targets()); };
  mesh.userData.hit = { hit: () => ({ kind: "resume" }) };
  onStops(mesh.userData.show);
  return mesh;
}

/** A or X stops the open window's robot, at once. A and X together stop every robot. With no robot window, one
 *  button alone does nothing. Arm Control's own frames tell the brain (xr_input), so it does not use this. */
export class HeadsetStops {
  constructor() { this.down = new Set(); }
  /** `sources`: the session's inputSources; `targets`: the window's robots ([] for none). Returns what it stopped. */
  step(sources, targets) {
    const now = new Set();
    for (const s of sources) if (!s.hand && s.gamepad?.buttons[4]?.pressed) now.add(s.handedness);
    const pressed = [...now].some((hand) => !this.down.has(hand));
    this.down = now;
    if (!pressed) return [];
    const stop = now.size > 1 ? [ALL] : targets;
    if (stop.length) pressStop(stop);
    return stop;
  }
}
