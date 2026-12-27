// The Speed slider and the Max Speed box: one shared part each, for every robot's page (issue #776). The brain
// keeps the numbers and checks each rule; its state of a robot (lab_os/speed_desk.py: a status's "speeds", or
// GET /api/speed/<robot>): {robot, speed, lowest, max_speed, limit, master, top}, each speed 0 … 1.
import { numberBox } from "/web/number-box.js";

const SETTLE_MS = 400; // after a move of the slider, an older value from the brain can still be on its way
const pct = (speed) => Math.round(speed * 100);

/** The Speed slider: from the robot's lowest value to its limit. `out` shows the value ("50%"); send(0 … 1) gets a
 * new one. Returns { show(states, mayChange) }: the state of the page's robot, or of each arm (the slider then
 * shows the faster arm and ends at the higher limit; each arm stops at its own). No states: greyed. */
export function speedSlider(input, out, send, now = () => performance.now()) {
  let sliding = false, slidAt = -Infinity;
  input.addEventListener("input", () => {
    slidAt = now();
    out.textContent = `${input.value}%`;
    send(Number(input.value) / 100);
  });
  input.addEventListener("pointerdown", () => { sliding = true; });
  for (const ev of ["pointerup", "pointercancel", "change"]) input.addEventListener(ev, () => { sliding = false; });
  input.addEventListener("pointerup", () => input.blur()); // the arrow keys drive the robot again
  return {
    show(states, mayChange = true) {
      input.disabled = !states?.length || !mayChange;
      if (!states?.length) return;
      const most = pct(Math.max(...states.map((s) => s.limit)));
      input.max = most;
      input.min = Math.min(most, pct(Math.min(...states.map((s) => s.lowest))));
      input.title = Object.entries(states[0].top || {}).map(([way, top]) => `${way}: 100% is ${top}.`).join("\n");
      if (sliding || now() - slidAt < SETTLE_MS) return; // another page or an AI moved it
      input.value = pct(Math.max(...states.map((s) => s.speed)));
      out.textContent = `${input.value}%`;
    },
  };
}

/** The line beside the box when the Master Max Speed is the lower one, else "". */
export function limitedBy(s) {
  return s.master < s.max_speed ? `Limited to ${pct(s.master)} % by Master Max Speed` : "";
}

/** A Max Speed box for each robot, in `el`: the robot's own Max Speed. With two arms, each has its name. say(text)
 * gets why a change failed. Returns { show(states, mayChange, only) }, as the slider's;
 * `only`: the robots that this screen may change, when it is not all of them (one of two arms). */
export function maxSpeedBoxes(el, say = () => {}) {
  let boxes = [], shown = "";
  async function change(robot, value) {
    say("");
    try {
      const r = await fetch(`/api/speed/${encodeURIComponent(robot)}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ max_speed: value / 100 }),
      });
      if (!r.ok) say((await r.json()).message || "Max Speed did not change.");
    } catch {
      say("The brain is not reachable.");
    }
  }
  function build(states) {
    el.replaceChildren();
    boxes = states.map(({ robot }) => {
      const label = document.createElement("label"), name = document.createElement("span");
      const input = document.createElement("input"), unit = document.createElement("span"), line = document.createElement("small");
      label.className = "max-speed";
      label.title = "The highest that Speed can be, for a person and for an AI. An AI can lower it. To raise it, the AI asks you each time.";
      name.textContent = states.length > 1 ? `Max Speed ${robot}` : "Max Speed";
      Object.assign(input, { type: "number", min: 1, max: 100, step: 1, inputMode: "numeric" });
      unit.textContent = "%";
      line.className = "limited";
      label.append(name, input, unit);
      el.append(label, line);
      return { input, line, box: numberBox(input, (value) => change(robot, value)) };
    });
  }
  return {
    show(states, mayChange = true, only = null) {
      if (!states?.length) {
        for (const b of boxes) b.input.disabled = true;
        return;
      }
      const names = JSON.stringify(states.map((s) => s.robot));
      if (names !== shown) { shown = names; build(states); }
      states.forEach((s, i) => {
        boxes[i].input.disabled = !mayChange || (!!only && !only.includes(s.robot));
        boxes[i].box.show(pct(s.max_speed));
        boxes[i].line.textContent = limitedBy(s);
      });
    },
  };
}
