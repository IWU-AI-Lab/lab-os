// The question of an AI (issue #777): "Claude Code wants to move so101-white: pick up the red cube.", with Allow and
// Don't Allow. The brain asks it before an AI moves a robot in Ask mode, and before an AI raises Max Speed. It decides
// which pages show a question (lab_os/permissions.py): the screen that asked; for an AI tool (Claude Code), AI
// Control and the hub of the brain's computer. Nothing moves while it waits, and after 60 s it counts as no.
//   showQuestions("ai" | "hub" | "page")   show them in the middle of this page, over everything but "lab-os is off"
//   onQuestions(kind, fn)                  fn([{id, text}]) at each change, for the headset (/web/ai-question-xr.js)
//   answerQuestion(id, allow)              the press on a button; gives "" or why it does not count
// They come over the page's shared link (/static/link.js, docs/dev/protocol.md: `ai_questions`).
import { anyLink, getLink } from "/static/link.js";
import { deviceName } from "/web/device.js";

export const ALLOW = "Allow", DONT_ALLOW = "Don't Allow";

export function onQuestions(kind, fn) {
  const start = () => {
    const link = anyLink() || getLink("monitor");
    link.showsQuestions(kind, deviceName());
    link.on("ai_questions", (msg) => fn(msg.questions));
    link.on("close", () => fn([])); // the brain sends them again on the new connection
  };
  // the page's own scripts open its link first, so that it has only one
  if (anyLink() || document.readyState === "complete") start();
  else addEventListener("load", start, { once: true });
}

export async function answerQuestion(id, allow) {
  try {
    const r = await fetch(`/api/ai-questions/${id}`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ allow }),
    });
    return r.ok ? "" : (await r.json()).message || "The answer did not reach the brain.";
  } catch {
    return "The brain is not reachable.";
  }
}

/* ---------- on a page ---------- */
const CSS = `
#ai-question { position: fixed; z-index: 1000; inset: 0; display: grid; place-items: center; align-content: center; gap: 0.8rem; padding: 1rem;
  overflow: auto; box-sizing: border-box; pointer-events: none; }
#ai-question[hidden] { display: none; }
#ai-question section { pointer-events: auto; box-sizing: border-box; width: min(30rem, 100%); padding: 1.1rem 1.2rem; display: grid; gap: 1rem;
  color: var(--text, #d4eef5); background: var(--surface, #0b161c); border: 1px solid var(--accent, #ff9a2e); box-shadow: 0 0 0 100vmax rgb(0 0 0 / 0.25); }
#ai-question section + section { box-shadow: none; }
#ai-question p { margin: 0; font: 500 max(15px, 1.05rem)/1.4 var(--f-ui, system-ui, sans-serif); overflow-wrap: anywhere; }
#ai-question p.why:empty { display: none; }
#ai-question p.why { color: var(--accent, #ff9a2e); font-size: max(13px, 0.9rem); }
#ai-question .answers { display: flex; gap: 0.7rem; }
#ai-question button { flex: 1; min-height: 48px; padding: 0.5rem 0.8rem; cursor: pointer; font: 600 max(14px, 1rem)/1.2 var(--f-ui, system-ui, sans-serif);
  color: var(--text, #d4eef5); background: none; border: 1px solid var(--line, #1f3d48); }
#ai-question button.allow { color: var(--hot, #eafcff); border-color: var(--ok, #3ee07f); background: color-mix(in srgb, var(--ok, #3ee07f) 18%, transparent); }
#ai-question button:focus-visible { outline: 2px solid var(--hot, #eafcff); outline-offset: 2px; }
#ai-question button:disabled { opacity: 0.5; cursor: default; }
`;
let box = null;
const from = new Map(); // which page has them: this one, or AI Control open inside this hub → its questions

function makeBox() {
  const style = document.createElement("style");
  style.textContent = CSS;
  box = document.createElement("div");
  box.id = "ai-question";
  box.setAttribute("role", "alertdialog");
  box.setAttribute("aria-label", "An AI asks");
  document.head.append(style);
  document.body.append(box);
}

function card({ id, text }) {
  const el = document.createElement("section");
  el.dataset.id = id;
  el.innerHTML = `<p></p><p class="why"></p><div class="answers"><button type="button" class="allow">${ALLOW}</button><button type="button">${DONT_ALLOW}</button></div>`;
  el.firstChild.textContent = text;
  const buttons = [...el.querySelectorAll("button")];
  buttons.forEach((b, i) => b.addEventListener("click", async (ev) => {
    ev.stopPropagation(); // the hub counts a press beside an open part as "close it"
    for (const x of buttons) x.disabled = true;
    const why = await answerQuestion(id, i === 0);
    el.querySelector(".why").textContent = why;
    for (const x of buttons) x.disabled = !why;
  }));
  return el;
}

function draw() {
  const all = new Map([...from.values()].flat().map((q) => [q.id, q]));
  if (!box) {
    if (!all.size) return;
    makeBox();
  }
  for (const el of [...box.children]) if (!all.has(Number(el.dataset.id))) el.remove();
  const there = new Set([...box.children].map((el) => Number(el.dataset.id)));
  for (const q of all.values()) if (!there.has(q.id)) box.append(card(q));
  box.hidden = !all.size;
}

export function showQuestions(kind) {
  let show = (questions) => { from.set("here", questions); draw(); };
  // AI Control inside the hub: the hub around it shows them, so that each question shows once
  try {
    const hub = window.self !== window.top && window.top.labosQuestions;
    if (hub) show = (questions) => hub(kind, questions);
  } catch { /* another origin above */ }
  if (window.self === window.top) window.labosQuestions = (who, questions) => { from.set(who, questions); draw(); };
  onQuestions(kind, show);
  addEventListener("pagehide", () => show([]));
}
