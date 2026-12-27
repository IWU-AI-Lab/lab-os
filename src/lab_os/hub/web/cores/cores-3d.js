// The device's Core as an object in three.js: in the 3D System Map (system-map-scene.js) and in the hub in VR and AR
// (xr-hub.js), issue #778. A Core's line in cores.json names its 3D version ("in_3d"). A Core with no 3D version, or
// one that cannot start, shows the first Core here.
//
// A 3D version's file exports a class as its default:
//   constructor(unit, quality, { fail })   builds it. unit: metres for each of the hub's 264 units; quality: the Level
//                       of Detail. It throws an Error with a reason if it cannot start; fail(reason): it stopped later
//   group               its three.js object. The page moves, turns and scales it
//   state               idle, listening, thinking, speaking, offline or error
//   voiceLoud, micLevel the voice that plays and the microphone (0 to 1; null = none). loud: the loudness it shows
//   step(dt, now)       each drawn frame (seconds, milliseconds)
//   setRingsOn(on)      all of it shows, or nothing (before the arrival)
//   lockRing(id, now), lockOn(now), ignite(now)   the arrival at the startup: 11 steps (RING_ORDER in xr/core.js), the
//                       corner brackets, the light in the middle
//   spinBoost           a faster turn that ends by itself (a Core may leave it out)
//   persona(id)         the active persona
//   face(camera)        the map calls it before each picture: turn what must always face the viewer
import { CORES } from "./cores.js";

const KEY = "lab-os.core-3d"; // why the 3D version did not start on this device, for ⚙
/** Why this device's 3D pages do not show the Core `id` ("" = they do), as a sentence for the setting. */
export function why3d(id) {
  try {
    const last = JSON.parse(localStorage.getItem(KEY));
    return last?.id === id ? last.why : "";
  } catch { return ""; }
}
function note(core, reason) {
  const why = `${core.title} cannot start in 3D: ${reason}. The 3D System Map and the headset show ${CORES[0].title}.`;
  try {
    if (reason) localStorage.setItem(KEY, JSON.stringify({ id: core.id, why }));
    else if (why3d(core.id)) localStorage.removeItem(KEY);
  } catch { /* storage blocked: ⚙ does not say it */ }
}

/** Free the graphics memory of a 3D Core. */
function release(core) {
  core.group.removeFromParent();
  core.group.traverse(({ geometry, material }) => {
    geometry?.dispose();
    material?.map?.dispose();
    material?.dispose();
  });
}

export class ChosenCore {
  /** @param {number} unit  @param {(core: object) => void} swap puts a new Core in the place of the one before */
  constructor(unit, swap) {
    this.unit = unit; this.swap = swap;
    this.core = null; this.asked = ""; this.turn = 0;
  }
  /** Show the Core `id` at this Level of Detail. Call it as often as you like: only a change does something. */
  async want(id, quality) {
    const core = CORES.find((c) => c.id === id) || CORES[0], asked = `${core.id} ${quality}`;
    if (asked === this.asked) return;
    this.asked = asked;
    await this.use(core.in_3d ? core : CORES[0], quality);
  }
  async use(want, quality) {
    const turn = ++this.turn;
    const instead = (reason) => {
      console.warn(`the Core ${want.id} cannot start in 3D (${reason})`);
      note(want, reason);
      return this.use(CORES[0], quality);
    };
    const fail = (reason) => { if (turn === this.turn && want !== CORES[0]) instead(reason); };
    let core;
    try {
      const { default: Core } = await import(want.in_3d);
      if (turn !== this.turn) return; // another choice meanwhile
      core = new Core(this.unit, quality, { fail });
    } catch (e) {
      if (want === CORES[0]) throw e;
      if (turn === this.turn) await instead(e.message);
      return;
    }
    const old = this.core;
    this.core = core;
    if (want !== CORES[0]) note(want, "");
    this.swap(core);
    if (old) release(old);
  }
  /** The page is done with it. */
  stop() { this.turn++; if (this.core) release(this.core); }
}
