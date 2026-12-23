// The Cores: the assistant's picture on the hub (issue #755). Each Core is one file in this folder, <id>.js, and one
// line in cores.json. The first line is the default, and the Core that shows when another one cannot start.
// ⚙ → This Device → Core chooses it. The hub (design.html) knows only the interface below.
//
// A Core's file exports a class as its default:
//   constructor(box, { quality, state, persona, fail })   builds its picture in `box` (the hub's #orb: a square;
//                       the hub moves and scales it). It throws an Error with a reason if it cannot start.
//                       It calls fail(reason) if it stops working later.
//   start(k)            how much of it has arrived: 0 = nothing, 1 = all. The startup raises it in steps
//   state(name)         idle, listening, thinking, speaking, offline or error
//   loudness(l, live)   0 to 1, before each frame; live: a voice is heard or plays now
//   size(px, ratio)     the box's side in CSS pixels; ratio = the device's drawing resolution
//   level(quality)      the Level of Detail: maximal, full, reduced or minimal
//   frame(dt, now)      each drawn frame of the page (seconds, milliseconds). On minimal it draws only a change
//   stop()              removes its picture and frees all it used
// and these, only if it uses them:
//   light(at)           its center lights up at this time (ms; 0 = dark)
//   persona(id)         another persona is active
//   nudge()             a small sign of life (an idle moment, the hub wakes up)
// The file may also export whyNot(): "" or the reason why this browser cannot show it.

export const CORES = await fetch("/hub/cores/cores.json").then((r) => r.json());
const find = (id) => CORES.find((c) => c.id === id) || CORES[0];
/** The reason as the setting shows it. */
export const sentence = (id, reason) => `${find(id).title} cannot start: ${reason}. This device shows ${CORES[0].title}.`;

/** Start the Core `id` in `box`, or the first one if it cannot start. Returns { core, id, why }. */
export async function startCore(box, id, options) {
  const want = find(id);
  try {
    const { default: Core } = await import(`./${want.id}.js`);
    return { core: new Core(box, options()), id: want.id, why: "" };
  } catch (e) {
    if (want === CORES[0]) throw e;
    console.warn(`hub: the Core ${want.id} cannot start (${e.message})`);
    return { ...(await startCore(box, CORES[0].id, options)), why: sentence(id, e.message) };
  }
}

/** Why this browser cannot show the Core `id` ("" = it can), as a sentence for the setting. */
export async function whyNot(id) {
  const want = find(id);
  try {
    const reason = (await import(`./${want.id}.js`)).whyNot?.() || "";
    return reason && sentence(id, reason);
  } catch (e) {
    return sentence(id, e.message);
  }
}
