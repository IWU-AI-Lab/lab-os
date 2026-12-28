// AI Control: the arm from its side (real geometry, /api/arm 5×/s), where the last move aimed, and every
// robot-tool call as it happens (/api/ai-calls 1×/s). Stop AI: /web/stops.js.
import { getLink } from "/static/link.js";
import { showQuestions } from "/web/ai-question.js";
import { deviceName } from "/web/device.js";
import { AI, stopButton, stopState } from "/web/stops.js";
import { drawRes } from "/web/screen.js";
import { STOP_FAILED_PILL, cap, jointLabel } from "/web/words.js";
import { maxSpeedBoxes } from "/web/speed.js";
import { movesStatus } from "/hub/moves-status.js";
import { PLUGINS } from "/plugins.js";

const $ = (s) => document.querySelector(s);
const link = getLink("monitor");  // a watcher: it can only stop
stopButton($("#stop"), () => [AI]);
showQuestions("ai"); // also those of the AI tools (issue #777)

const TOOL = {
  arm_status: "Read the arm", list_poses: "Listed the poses", move_joints: "Move joints", gripper: "Gripper",
  move_to: "Move to", go_to_pose: "Go to pose", stop: "Stop", pick_at: "Pick", place_at: "Put down",
  find_object: "Found an object", search_for_object: "Searched for an object",
  camera_snapshot: "Took a picture", table_point: "Pixel → table", pose_view: "Drew the pose",
  run_program: "Program", preview_move: "Checked a move", set_max_speed: "Max Speed",
  ai_task: "Task", ai_says: "The AI said", ai_takeover: "Another AI", // the brain's own loop (issue #567)
  ai_check: "Checked the step", ai_memory: "Kept in memory", // its recovery and memory (issue #569)
  list_pictures: "Listed older pictures", get_pictures: "Looked at older pictures", // issue #674
  ...Object.assign({}, ...PLUGINS.map((p) => p.tool_titles)), // each robot plug-in's (the Raspbot's; issue #477)
};
const WHEN = { before: "Before", after: "After" };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function setPill(id, text, cls) {
  const el = $(id);
  el.textContent = text;
  el.className = `pill ${cls}`;
}

/* ---------- the calls ---------- */
let after = 0, count = 0, target = null;
function args(a) {
  return Object.entries(a || {})
    .filter(([k, v]) => v !== null && v !== undefined && !["arm", "code", "moves", "continues"].includes(k))
    .map(([k, v]) => (typeof v === "object" ? Object.entries(v).map(([j, d]) => `${jointLabel(j)} ${d}`).join(", ") : `${k.replace(/_cm$|_pct$/, "")} ${v}`))
    .join(", ");
}
function summary(c) {
  const r = c.result;
  if (typeof r === "string") return r;
  if (!r || typeof r !== "object") return "";
  const out = [];
  if (r.result && typeof r.result === "string") out.push(r.result);
  if (r.problem) out.push(r.problem);
  if (r.message) out.push(r.message);
  if (Array.isArray(r.clipped) && r.clipped.length) out.push(`Clipped: ${r.clipped.join("; ")}`);
  const p = r.gripper_point_cm;
  if (p) out.push(`Gripper at ${p.x}, ${p.y}, ${p.z} cm`);
  if (r.poses) out.push(`Poses: ${Object.keys(r.poses).join(", ")}`);
  if (r.error) out.push(r.line ? `${r.error} (line ${r.line})` : r.error);
  if (Array.isArray(r.kept) && r.kept.length) out.push(`Kept for the next program: ${r.kept.join(", ")}`);
  if (typeof r.cost_usd === "number") out.push(`Cost $${r.cost_usd.toFixed(4)} in ${Math.round(r.seconds || 0)} s`);
  return out.map((t) => cap(t)).join(". ");
}
// a move's before and after pictures, from the AI tool log (issue #566)
function shots(p) {
  const figs = [];
  for (const when of ["before", "after"]) {
    for (const [cam, name] of Object.entries(p?.[when] || {})) {
      figs.push(`<figure><a href="/api/ai-pictures/${encodeURIComponent(name)}" target="_blank" rel="noopener"><img src="/api/ai-pictures/${encodeURIComponent(name)}" alt="${esc(`${WHEN[when]}, ${cam}`)}" loading="lazy"></a><figcaption>${esc(WHEN[when])}, ${esc(cam)}</figcaption></figure>`);
    }
  }
  return figs.length ? `<div class="shots">${figs.join("")}</div>` : "";
}
function addCall(c) {
  count += 1;
  if (c.tool === "move_to") target = { x: c.args.x_cm, y: c.args.y_cm, z: c.args.z_cm };
  const li = document.createElement("li");
  const inside = c.program != null && c.tool !== "run_program";
  li.className = `call ${c.outcome}${inside ? " in-program" : ""}`;
  const time = new Date(c.t * 1000).toLocaleTimeString([], { hour12: false });
  const a = args(c.args), s = summary(c);
  // a task that continues the last one on its robot (Continue, issue #694)
  const goesOn = c.tool === "ai_task" && c.args?.continues;
  const tool = c.tool === "run_program" && c.program != null ? `Program ${c.program}` : goesOn ? "Task, continued" : TOOL[c.tool] || c.tool;
  const outcome = c.outcome === "next" && ["run_program", "ai_task"].includes(c.tool) ? "Running" : cap(c.outcome);
  const before = goesOn && c.outcome === "next" ? `<p>${esc(`Continues the last task: ${c.args.continues}`)}</p>` : "";
  li.innerHTML = `<span class="t">${time}</span><span class="tool">${esc(tool)}</span><span class="o">${esc(outcome)}</span>` +
    (inside ? `<span class="prog">In program ${esc(c.program)}</span>` : "") +
    (c.args?.code ? `<pre>${esc(c.args.code)}</pre>` : "") +
    (a ? `<code>${esc(a)}</code>` : "") + before + (s ? `<p>${esc(s)}</p>` : "") + shots(c.pictures);
  $("#calls").prepend(li);
  while ($("#calls").children.length > 60) $("#calls").lastElementChild.remove();
}
async function pollCalls() {
  try {
    const res = await fetch(`/api/ai-calls?after=${after}`, { cache: "no-store" });
    const d = await res.json();
    for (const c of d.calls) { addCall(c); after = Math.max(after, c.t); }
    $("#empty").hidden = count > 0;
    $("#n-calls").textContent = count ? `${count} this run` : "";
    showMemory(d.programs || []);
    const forget = $("#forget");
    forget.disabled = !d.may_forget;
    forget.dataset.tip ??= forget.title;
    forget.title = d.may_forget ? forget.dataset.tip : "Only a screen that may drive can forget the program memory.";
    if (d.mcp) {
      setPill("#c-tools", ...(stopState([AI]).stopped ? ["Stopped", "bad"] : [`On, port ${new URL(d.mcp).port}`, "on"]));
      $("#add-cmd").textContent = `claude mcp add --transport http lab-os ${d.mcp}`;
    } else setPill("#c-tools", "Off", "off");
    const moves = movesStatus(d.motion_allowed, d.may_drive);  // issue #695: two facts, two chips
    setPill("#c-motion", ...moves.robots);
    setPill("#c-screen", ...moves.screen);
    const ctl = { ai: ["The AI, moving", "on"], teleop: ["Arm Control", "warn"], free: ["Free", "off"] }[d.control] || [cap(d.control), "off"];
    setPill("#c-control", ...ctl);
    document.body.classList.toggle("moving", d.control === "ai");
  } catch {
    setPill("#c-tools", "Brain not reachable", "bad");
  }
}

/* ---------- what the programs keep (issue #566) ---------- */
let memory = null;
function showMemory(programs) {
  memory = programs.find((p) => p.variables.length || p.pictures) || null;
  $("#memory").hidden = !memory;
  if (!memory) return;
  const pics = memory.pictures ? ` (${memory.pictures} ${memory.pictures === 1 ? "picture" : "pictures"})` : "";
  const what = memory.variables.length ? memory.variables.join(", ") : "No variables";
  $("#memory-text").textContent = `Program memory${programs.length > 1 ? ` "${memory.session}"` : ""}: ${what}${pics}`;
}
$("#forget").addEventListener("click", async () => {
  if (!memory) return;
  try {
    const r = await fetch("/api/ai-programs/end", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session: memory.session }) });
    if (r.ok) showMemory((await r.json()).programs || []);
  } catch {
    setPill("#c-tools", "Brain not reachable", "bad");
  }
});

/* ---------- the Task panel: the brain runs the AI's loop (issue #567) ---------- */
const RESULT = {
  running: "Running", done: "Done", failed: "Failed", cannot: "Can't do it", stopped: "Stopped",
  "time limit": "Time limit", "cost limit": "Cost limit", "AI error": "AI error",
};
let taskNote = "";  // a refusal from Start, shown until the next Start
function fill(select, items, value) {
  const keep = select.value || value;
  const html = items.map((i) => `<option value="${esc(i.value)}">${esc(i.label)}</option>`).join("");
  if (select.dataset.html !== html) {
    select.innerHTML = html;
    select.dataset.html = html;
    if (items.some((i) => i.value === keep)) select.value = keep;
  }
}
const MODE = { auto: "Auto", ask: "Ask", "read-only": "Read-only" };
let modeSetAt = -Infinity; // after a change here, an older answer of the brain can still be on its way
/** The chosen robot's AI mode (issue #777). */
function showMode(robot, standard) {
  const select = $("#task-mode");
  $("#task-mode-label").hidden = !robot;
  if (!robot) return;
  const html = [["default", `Default (${MODE[standard]})`], ...Object.entries(MODE)].map(([v, name]) => `<option value="${v}">${name}</option>`).join("");
  if (select.dataset.html !== html) select.innerHTML = select.dataset.html = html;
  select.disabled = !robot.may_drive;
  if (document.activeElement !== select && performance.now() - modeSetAt > 800) select.value = robot.ai_mode;
}
$("#task-mode").addEventListener("change", async () => {
  const select = $("#task-mode"), robot = $("#task-robot").value;
  modeSetAt = performance.now();
  select.blur();
  try {
    const r = await fetch(`/api/ai-mode/${encodeURIComponent(robot)}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode: select.value }) });
    const d = await r.json();
    taskNote = d.ok ? "" : d.message || "The AI mode did not change.";
    if (!d.ok) modeSetAt = -Infinity;
  } catch {
    taskNote = "The brain is not reachable.";
  }
  pollTask();
});
$("#task-robot").addEventListener("change", () => { modeSetAt = -Infinity; pollTask(); });
async function pollTask() {
  let d;
  try {
    d = await (await fetch("/api/ai-task", { cache: "no-store" })).json();
  } catch {
    return;
  }
  fill($("#task-model"), d.setups.map((s) => ({ value: s.name, label: s.usable ? `${s.name} (${s.model})` : `${s.name}: ${s.why}` })), d.model);
  fill($("#task-robot"), d.robots.map((r) => ({ value: r.name, label: r.name })), d.robots[0]?.name);
  const robot = d.robots.find((r) => r.name === $("#task-robot").value);
  const mayStart = !!robot?.may_drive; // this screen, for the chosen robot (issue #777)
  showMode(robot, d.ai_mode_default);
  const t = d.task || {};
  // Claude Code's API equivalent is not money, so the two are never added (issue #711)
  const real = (t.cost_usd || 0).toFixed(4), like = (t.api_equivalent_usd || 0).toFixed(2);
  const cost = (so) => (t.api_equivalent_usd ? [...(t.cost_usd ? [`Cost${so}: $${real}`] : []), `API equivalent${so}: $${like}`].join(". ") : `Cost${so}: $${real}`);
  const other = t.took_over ? ` ${t.took_over}` : "";
  const chosen = d.setups.find((s) => s.name === $("#task-model").value);
  // the full goal, also after the end: a spoken goal keeps every condition (issue #735)
  const goal = t.text ? cap(/[.!?]$/.test(t.text) ? t.text : `${t.text}.`) : "";
  let line;
  if (d.running) {
    const tries = t.retries ? ` Tried again ${t.retries} ${t.retries === 1 ? "time" : "times"}.` : "";
    line = `${goal} Step ${t.rounds}, ${Math.round(t.seconds || 0)} s.${tries}${other} ${cost(" so far")}.`;
  } else if (t.result) {
    line = `${goal} ${t.message || ""}${other} ${cost("")} in ${Math.round(t.seconds || 0)} s (${t.robot}, ${t.setup}).`.trim();
  } else if (!d.on) {
    line = "AI tasks are off. Switch on Settings → Assistant → AI Tasks.";
  } else if (!mayStart) {
    line = robot ? `This screen may not drive ${robot.name}. The Command Center can permit it.` : "No robot is here.";
  } else {
    line = `Each task stops after ${d.time_limit_min} min or $${d.cost_limit_usd.toFixed(2)}.`;
  }
  if (!d.running && chosen?.why) line = `${chosen.why} Another AI takes over, if one is ready. ${line}`;
  // a change to Read-only ends the AI's program, and then the arm goes limp
  if (robot?.read_only_warning) line = `${line} A change to Read-only is a STOP for the AI's program. ${robot.read_only_warning}`;
  $("#task-line").textContent = taskNote || line;
  const state = d.running ? "running" : t.result;
  $("#task-state").textContent = state ? RESULT[state] || cap(state) : "";
  $("#task-start").disabled = d.running || !d.on || !mayStart;
  // Continue (issue #694): for 1 hour after the last task on the chosen robot ended
  $("#task-continue").hidden = d.running || !(d.can_continue || []).includes($("#task-robot").value);
  $("#task-continue").disabled = !d.on || !mayStart;
  // a task ended here or on another page, or the page just opened
  const key = d.running ? finishedKey : `${t.started || 0} ${t.result || ""}`;
  if (key !== finishedKey) pollFinished(key);
  pollMaxSpeed();
  pollNotes();
}

/* ---------- the Finished Tasks list: compare the models (issue #707) ---------- */
let finishedKey = null; // the last task that the list has; null = never read
function finishedTask(e) {
  const cost = [...(e.cost_usd || !e.api_equivalent_usd ? [`$${(e.cost_usd || 0).toFixed(4)}`] : []),
    ...(e.api_equivalent_usd ? [`API equivalent $${e.api_equivalent_usd.toFixed(2)}`] : [])].join(" and ");
  const steps = `${e.steps} ${e.steps === 1 ? "step" : "steps"}`;
  const when = new Date(e.time).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
  return `<li title="${esc(e.message || "")}"><span><b>${esc(RESULT[e.result] || cap(e.result))}</b>${esc(e.goal)}<br>`
    + `${esc(e.setup)} (${esc(e.model)}), ${esc(e.robot)}: ${steps}, ${Math.round(e.seconds)} s, ${cost}. ${esc(when)}.`
    + (e.took_over ? `<br>${esc(e.took_over)}` : "") + "</span></li>";
}
async function pollFinished(key) {
  try {
    const { tasks } = await (await fetch("/api/ai-task/finished", { cache: "no-store" })).json();
    finishedKey = key;
    $("#finished").hidden = !tasks.length;
    $("#finished-line").textContent = `Finished Tasks: ${tasks.length}`;
    $("#finished-list").innerHTML = tasks.map(finishedTask).join("");
  } catch {}
}

/* ---------- the chosen robot's Max Speed (issue #776): the same box as on its own page ---------- */
const maxSpeed = maxSpeedBoxes($("#task-max"), (text) => { taskNote = text; });
async function pollMaxSpeed() {
  const robot = $("#task-robot").value;
  $("#task-max").hidden = !robot;
  if (!robot) return;
  try {
    const r = await fetch(`/api/speed/${encodeURIComponent(robot)}`, { cache: "no-store" });
    $("#task-max").hidden = !r.ok; // a robot that has no speed
    if (!r.ok) return;
    const s = await r.json();
    if ($("#task-robot").value === robot) maxSpeed.show([s], s.may_change); // not one chosen before
  } catch {
    maxSpeed.show(null);
  }
}
$("#task-robot").addEventListener("change", pollMaxSpeed);

/* ---------- the Memory list: the chosen robot's notes (issue #569) ---------- */
let notesHtml = "";
function showNotes(robot, d) {
  const n = d.entries.length;
  $("#notes-line").textContent = robot ? (n ? `Memory of ${robot}: ${n} ${n === 1 ? "note" : "notes"}.` : `Memory of ${robot}: No notes yet.`) : "";
  const html = d.entries.map((e) => `<li><span>${e.kind === "program" ? "<b>Program</b>" : ""}${esc(e.text)}</span>`
    + (d.may_delete ? `<button class="btn small" type="button" data-id="${esc(e.id)}" title="Delete this note: later tasks don't see it">Delete</button>` : "") + "</li>").join("");
  if (html !== notesHtml) $("#notes-list").innerHTML = notesHtml = html;
}
async function pollNotes() {
  const robot = $("#task-robot").value;
  if (!robot) return showNotes("", { entries: [] });
  try {
    showNotes(robot, await (await fetch(`/api/ai-memory?robot=${encodeURIComponent(robot)}`, { cache: "no-store" })).json());
  } catch {}
}
$("#task-robot").addEventListener("change", pollNotes);
$("#notes-list").addEventListener("click", async (ev) => {
  const id = ev.target.closest("button[data-id]")?.dataset.id;
  if (!id) return;
  const robot = $("#task-robot").value;
  try {
    const r = await fetch("/api/ai-memory/delete", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ robot, id }) });
    if (!r.ok) taskNote = (await r.json()).message || "The note was not deleted.";
  } catch {
    taskNote = "The brain is not reachable.";
  }
  pollNotes();
});
$("#task-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  startTask(false);
});
$("#task-continue").addEventListener("click", () => startTask(true));
// Start: a new task. Continue: the text is a reply to the last task on the robot (issue #694).
async function startTask(reply) {
  taskNote = "";
  const body = { task: $("#task-text").value, model: $("#task-model").value, robot: $("#task-robot").value, continue: reply, device: deviceName() };
  try {
    const r = await fetch("/api/ai-task/start", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const d = await r.json();
    if (!d.ok) taskNote = d.message || "The task didn't start.";
  } catch {
    taskNote = "The brain is not reachable.";
  }
  pollTask();
}

/* ---------- the arm ---------- */
let arm = null, shown = null;
async function pollArm() {
  try {
    arm = await (await fetch("/api/arm", { cache: "no-store" })).json();
  } catch {
    arm = null;
  }
  if (!arm) return setPill("#c-arm", "Brain not reachable", "bad");
  $("#arm-name").textContent = arm.name;
  const failed = arm.connected && arm.stop_failed; // issue #623
  const stop = stopState([arm.name]);
  setPill("#c-arm", failed ? STOP_FAILED_PILL : !arm.connected ? "Disconnected" : stop.stopped ? "Stopped" : "Answering", arm.connected && !failed && !stop.stopped ? "on" : "bad");
  $("#c-arm").title = stop.said; // which button stopped it
  const p = arm.gripper_point_cm;
  $("#gx").textContent = p ? p.x.toFixed(1) : "—";
  $("#gy").textContent = p ? p.y.toFixed(1) : "—";
  $("#gz").textContent = p ? p.z.toFixed(1) : "—";
  $("#gopen").textContent = arm.gripper_open_pct != null ? `${Math.round(arm.gripper_open_pct)}%` : "—"; // a unit (quick job 155)
  $("#side-note").textContent = arm.side_cm ? "Seen from its side, cm" : "No side view for this arm model";
}

/* ---------- the side view ---------- */
const cv = $("#side"), cx = cv.getContext("2d");
const css = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const res = drawRes(); // this screen's drawing resolution (Settings → This device, ?res=)
function draw() {
  requestAnimationFrame(draw);
  const box = cv.getBoundingClientRect(), dpr = res;
  if (!box.width) return;
  if (cv.width !== Math.round(box.width * dpr) || cv.height !== Math.round(box.height * dpr)) {
    cv.width = Math.round(box.width * dpr);
    cv.height = Math.round(box.height * dpr);
  }
  const w = box.width, h = box.height;
  cx.setTransform(dpr, 0, 0, dpr, 0, 0);
  cx.clearRect(0, 0, w, h);
  const C = css("--primary") || "#29d4ff", LINE = css("--line") || "#1f3d48", DIM = css("--text-dim") || "#6d8c96";
  const HOT = css("--hot") || "#eafcff", AMBER = css("--accent") || "#ff9a2e", BG = css("--bg") || "#05080b";
  const fLines = css("--f-lines") || "sans-serif", fDigits = css("--f-digits") || "monospace";
  // k: the text and marks grow with the drawing (quick job 155: on the 4K they stayed small)
  const k = Math.max(1, Math.min(w / 760, h / 440, 4));
  const labelW = Math.min(220 * k, w * 0.3);
  // the world: 12 cm behind the base to 45 cm in front, the table to 42 cm up
  const R0 = -12, R1 = 45, Z0 = -3, Z1 = 42;
  const s = Math.min((w - labelW - 30) / (R1 - R0), (h - 30 * k) / (Z1 - Z0));
  const ox = 20 - R0 * s, oy = h - 20 * k + Z0 * s;
  const P = (r, z) => [ox + r * s, oy - z * s];
  // floor, with a mark every 5 cm and a number every 10
  cx.strokeStyle = LINE; cx.fillStyle = DIM; cx.lineWidth = 1; cx.font = `300 ${11 * k}px ${fLines}`;
  cx.beginPath(); cx.moveTo(...P(R0, 0)); cx.lineTo(...P(R1, 0)); cx.stroke();
  for (let r = -10; r <= R1; r += 5) {
    const [x, y] = P(r, 0);
    cx.beginPath(); cx.moveTo(x, y); cx.lineTo(x, y + (r % 10 ? 4 : 7) * k); cx.stroke();
    if (r > 0 && r % 10 === 0) cx.fillText(`${r}${r === 40 ? " cm" : ""}`, x - 6 * k, y + 18 * k);
  }
  for (let z = 10; z <= 40; z += 10) { const [x, y] = P(R0, z); cx.fillText(String(z), x, y + 4 * k); }
  const pts = arm?.side_cm;
  if (!pts) return;
  // ease toward the newest reading
  if (!shown || shown.length !== pts.length) shown = pts.map((p) => ({ ...p }));
  for (let i = 0; i < pts.length; i++) { shown[i].r += (pts[i].r - shown[i].r) * 0.25; shown[i].z += (pts[i].z - shown[i].z) * 0.25; }
  // reach: a dashed arc around the shoulder
  const sh = shown[2] || shown[1], reach = shown.slice(2).reduce((a, p, i, all) => (i ? a + Math.hypot(p.r - all[i - 1].r, p.z - all[i - 1].z) : 0), 0);
  cx.setLineDash([2, 6]); cx.strokeStyle = LINE;
  cx.beginPath(); cx.arc(...P(sh.r, sh.z), reach * s, Math.PI, 2 * Math.PI); cx.stroke(); cx.setLineDash([]);
  // where the last move aimed (its forward distance and height)
  if (target && target.x != null) {
    const far = Math.hypot(target.x, target.y || 0), out = far > R1 - 2;
    const [tx, ty] = P(Math.min(far, R1 - 2), target.z);
    cx.strokeStyle = AMBER; cx.lineWidth = 1;
    const m = 12 * k;
    cx.beginPath(); cx.arc(tx, ty, 7 * k, 0, 2 * Math.PI); cx.moveTo(tx - m, ty); cx.lineTo(tx + m, ty); cx.moveTo(tx, ty - m); cx.lineTo(tx, ty + m); cx.stroke();
    cx.fillStyle = AMBER; cx.font = `300 ${11 * k}px ${fLines}`; cx.textAlign = "right"; cx.fillText(out ? `Last target: ${far.toFixed(0)} cm out, off this view` : "Last target", tx - 4 * k, ty + 24 * k); cx.textAlign = "left";
  }
  // the arm: a glowing line through the joints, a hexagon on each, the jaws at the tip
  cx.strokeStyle = C; cx.lineWidth = 3 * k; cx.shadowColor = C; cx.shadowBlur = 10 * k;
  cx.beginPath(); shown.forEach((p, i) => cx[i ? "lineTo" : "moveTo"](...P(p.r, p.z))); cx.stroke();
  const [bx, by] = P(0, shown[0].z); // the base's bottom: above the table on a plate
  cx.beginPath(); cx.moveTo(bx - 4 * s, by); cx.lineTo(bx + 4 * s, by); cx.stroke();
  cx.shadowBlur = 0;
  const tip = shown.at(-1), wr = shown.at(-2), ang = Math.atan2(-(tip.z - wr.z), tip.r - wr.r), open = ((arm.gripper_open_pct ?? 30) / 100) * 0.6 + 0.12;
  cx.lineWidth = 2 * k;
  for (const sgn of [-1, 1]) { const [tx, ty] = P(tip.r, tip.z), a = ang + sgn * open; cx.beginPath(); cx.moveTo(tx, ty); cx.lineTo(tx + Math.cos(a) * 3 * s, ty + Math.sin(a) * 3 * s); cx.stroke(); }
  // labels: a column on the right, a leader line to each joint
  const named = shown.filter((p) => ["shoulder_lift", "elbow_flex", "wrist_flex", "tip"].includes(p.name));
  const lx = w - labelW + 30 * k;
  named.forEach((p, n) => {
    const [x, y] = P(p.r, p.z), ly = h * 0.16 + n * Math.min(70 * k, h * 0.17);
    cx.fillStyle = BG; cx.strokeStyle = C; cx.lineWidth = 1.5 * k;
    const hr = 6 * k;
    cx.beginPath(); for (let i = 0; i < 6; i++) { const a = (i / 6) * 2 * Math.PI + Math.PI / 6; cx[i ? "lineTo" : "moveTo"](x + Math.cos(a) * hr, y + Math.sin(a) * hr); } cx.closePath(); cx.fill(); cx.stroke();
    cx.strokeStyle = `${C}80`; cx.lineWidth = k;
    cx.beginPath(); cx.moveTo(x + hr + k, y); cx.lineTo(lx - 30 * k, ly); cx.lineTo(lx - 8 * k, ly); cx.stroke();
    const isTip = p.name === "tip", deg = arm.joints?.[p.name];
    cx.fillStyle = DIM; cx.font = `300 ${12 * k}px ${fLines}`;
    cx.fillText(isTip ? "Gripper tip, cm" : jointLabel(p.name), lx, ly - 7 * k);
    cx.fillStyle = HOT; cx.font = isTip ? `500 ${16 * k}px ${css("--f-ui")}` : `${18 * k}px ${fDigits}`;
    cx.fillText(isTip ? `${p.r.toFixed(1)} out, ${p.z.toFixed(1)} up` : `${deg >= 0 ? " " : "-"}${Math.abs(deg ?? 0).toFixed(1)}°`, lx, ly + 15 * k);
  });
}

pollArm();
pollCalls();
pollTask();
setInterval(pollArm, 200);
setInterval(pollCalls, 1000);
setInterval(pollTask, 1000);
requestAnimationFrame(draw);
