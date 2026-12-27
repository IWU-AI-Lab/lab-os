// The STOP and Resume buttons of every page (issue #750): Stop All, Stop <robot> and Stop AI. The brain keeps what
// is stopped (`lab_os.stops`) and tells each page (the `stops` message, docs/dev/protocol.md). STOP goes over the
// page's shared link (/static/link.js), never over a robot's own socket and never over HTTP: a page's camera
// streams can use up the browser's connections.
//   pressStop(["raspbot1"])        a STOP: robots' names, AI or ALL. No answer: "STOP not sent" (/web/stop.js)
//   sentStop(link, targets, number)   a STOP that went out in another message of this link, with its number
//   pressResume(["raspbot1"])      its Resume; the brain takes it only from a screen that may drive that robot
//   onStops(fn)                    fn(state) now, and at each change; state is null before the brain's first word
//   stopState(targets)             {stopped, said, failed, warning, name}: these targets together
//   stopButton(btn, targets, how)  a STOP button of the page: its words, its Resume beside it, and the line under it
//   unsentStops()                  {notSent, closable, dismiss()}: "STOP not sent", for the headset's windows
//   armNames(status)               the arms of the two hands in a `status`: one button stops both
//   stopAll({quiet})               Stop All with its Resume, for the page's top left corner (kit.js and the hub). Its
//                                  words say each STOP that is on (also Stop raspbot1, Stop AI), but not on a page
//                                  with a STOP button of its own (`quiet()`: the hub's open page has one)
import { anyLink, getLink } from "/static/link.js";
import { deviceName } from "/web/device.js";
import { unsent } from "/web/stop.js";
import { STOP_FAILED } from "/web/words.js";

export const ALL = "all", AI = "ai";
export const NO_RESUME = "Only a screen that may drive this robot can press its Resume. Resume All and Resume AI need every connected robot.";

let link = null, state = null;
const listeners = new Set();
let ownStop = false; // the page has a STOP button of its own: what is stopped is under that one

/** The page's link, or a watcher's link when the page has none. */
function use() {
  if (link) return link;
  link = anyLink() || getLink("monitor");
  link.on("stops", (msg) => {
    state = msg;
    for (const fn of listeners) {
      try { fn(state); } catch (e) { reportError(e); } // one part's error never hides the words of another STOP
    }
  });
  return link;
}

/** The page's STOPs that the brain did not answer (/web/stop.js), for the headset's own message. */
export const unsentStops = () => unsent;

/** `number`: the press has one already (A or X in the headset). */
export function pressStop(targets, number = "") {
  return use().stops.send({ targets, device: deviceName(), number });
}

export function sentStop(on, targets, number) {
  on.stops.sent({ targets, device: deviceName(), number });
}

export function pressResume(targets) {
  return use().send({ type: "resume", targets, device: deviceName() });
}

export function onStops(fn) {
  listeners.add(fn);
  // the page's own scripts open its link first, so that it has only one
  if (link || document.readyState === "complete") use();
  else for (const ev of ["DOMContentLoaded", "load"]) (ev === "load" ? window : document).addEventListener(ev, use, { once: true });
  fn(state);
}

/** The arms of the two hands: what Arm Control's STOP is for. */
export const armNames = (s) => [s?.arm?.name, s?.arms?.find((a) => a.hand === "left")?.name].filter(Boolean);

/** The robots whose STOP is not confirmed, of this target: Stop All and Stop AI are for many. */
const unconfirmed = (t) => Object.entries(state?.robots || {}).filter(([name, s]) => s.failed && (t === ALL || t === AI || t === name)).map(([, s]) => s.name);
const one = (t) => (t === ALL ? state?.all : t === AI ? state?.ai : state?.robots?.[t]) || {};
const word = (t) => (t === ALL ? "All" : t === AI ? "AI" : one(t).name || t);

/** What the page says about these targets. With two arms, one button is for both. */
export function stopState(targets) {
  const failed = [...new Set(targets.flatMap(unconfirmed))], many = targets.some((t) => t === ALL || t === AI) || targets.length > 1;
  const all = targets.map(one), lines = (key) => [...new Set(all.map((s) => s[key]).filter(Boolean))];
  return {
    name: targets.length > 2 ? `${targets.length} arms` : targets.length > 1 ? "both arms" : targets.length ? word(targets[0]) : "",
    stopped: all.some((s) => s.stopped),
    // "" or "STOP not confirmed: press STOP again", with the robots' names when the button is for more than one
    failed: failed.length ? (many ? STOP_FAILED.replace(":", ` on ${failed.join(" and ")}:`) : STOP_FAILED) : "",
    said: lines("said").join(". "),
    warning: lines("warning").join(" "),
    // this screen may drive that robot; for Resume All and Resume AI, every connected one (issue #777). With two
    // arms, one is enough: the brain resumes only the arms that this screen may drive
    mayResume: targets.some((t) => state?.may_resume?.[t]),
  };
}

/** Give a STOP button its words and its Resume. `targets()`: what it stops now ([]: no robot, and no button). `line`: the page's own element for the words, else a box that hangs under the bar. */
export function stopButton(btn, targets, { line = null, resume = null, said = null } = {}) {
  if (!said) ownStop = true;
  const words = document.createElement("span");
  const key = btn.querySelector(".key");
  btn.replaceChildren(words, ...(key ? [key] : []));
  if (!resume) {
    resume = document.createElement("button");
    resume.type = "button";
    resume.className = "btn resume";
    btn.before(resume);
  }
  resume.hidden = true;
  if (!line) {
    line = document.createElement("div");
    line.className = "stop-warn";
    btn.after(line);
  }
  line.setAttribute("role", "alert");
  line.hidden = true;
  btn.addEventListener("click", () => pressStop(targets()));
  resume.addEventListener("click", () => pressResume(targets()));
  const show = () => {
    const now = targets(), s = stopState(now);
    btn.hidden = !now.length;
    if (!now.length) { resume.hidden = line.hidden = true; return; } // no robot: no button and no words
    set(words, `Stop ${s.name}`);
    set(resume, `Resume ${s.name}`);
    resume.hidden = !s.stopped;
    resume.disabled = !s.mayResume;
    resume.title = s.mayResume ? `${s.name === "All" ? "Every robot" : s.name[0].toUpperCase() + s.name.slice(1)} can move again. Nothing moves now.` : NO_RESUME;
    // "STOP not confirmed" first: the robot can still move
    const text = [s.failed, said ? said() : s.said, s.warning].filter(Boolean).join(". ").replace(/([.:?!])\. /g, "$1 ");
    set(line, text);
    line.hidden = !text;
    line.classList.toggle("bad", !!s.failed);
  };
  onStops(show);
  return { show, resume, line };
}

const set = (el, text) => { if (el.textContent !== text) el.textContent = text; };

/** Every STOP that is on, once: "Stop All is on (pi7, 14:02). Stop raspbot1 is on (pi7, 14:02)". */
const everyStop = () => [...new Set([ALL, AI, ...Object.keys(state?.robots || {})].flatMap((t) => (one(t).said || "").split(". ")))].filter(Boolean).join(". ");

/** Stop All, with its Resume and its words, for the corner of a page. */
export function stopAll({ quiet = () => false } = {}) {
  const box = document.createElement("div");
  box.className = "stop-all-box";
  box.innerHTML = `<button class="stop-all" type="button" title="Stop every robot">Stop All</button>
    <button class="btn small resume" type="button" hidden></button><div class="stop-all-line" hidden></div>`;
  const [btn, resume, line] = box.children;
  const { show } = stopButton(btn, () => [ALL], { line, resume, said: () => (ownStop || quiet() ? "" : everyStop()) });
  box.show = show;
  return box;
}
