// The Monitor list (quick job 147): a card for each kind of robot (KINDS), like All Pages' tiles
// (quick job 170), with how many of that kind are connected. A tap opens that kind's Monitor page: in
// the hub as its module (the hub's views: monitor-so101, monitor-xarm), else the page.
import { getLink } from "/static/link.js";
import { armView } from "/static/arm/arm-feed.js";
import { KINDS } from "/static/arm/kinds.js";
import { refuse } from "/web/lock.js";
import { STOP_FAILED } from "/web/words.js";
import { PLUGINS } from "/plugins.js";

const $ = (id) => document.getElementById(id);
const link = getLink("monitor");

let inHub = false;
try { inHub = parent !== window && parent.location.origin === location.origin && parent.location.pathname === "/"; } catch {}

function addCard(kind, title) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn tile";
  button.innerHTML = '<svg class="ico" aria-hidden="true"><use href="/web/design/icons.svg#i-screen"/></svg><b></b><small>Connecting…</small>';
  button.querySelector("b").textContent = title;
  button.onclick = (e) => {
    if (refuse(e)) return; // locked to Monitor (issue #782)
    if (inHub) return parent.postMessage({ type: "lab-os-open-view", id: `monitor-${kind}` }, location.origin);
    location.href = `/monitor/${kind}${location.search}`; // ?device= stays
  };
  $("kinds").append(button);
  return button.querySelector("small");
}

// the test mode (lab-os serve --simulate, issue #563): each card says its robots are simulated. Only the
// full brain has /api/status; lab-os-teleop on its own has no test mode.
let simulated = false;
const counts = new Map();
fetch("/api/status").then((r) => (r.ok ? r.json() : null)).then((st) => {
  simulated = !!st?.simulated;
  for (const [line, n] of counts) showCount(line, n);
}).catch(() => {});

// one form for every card (quick job 155); written only on a change (status comes many times a second)
function showCount(line, n, failed = false) {
  counts.set(line, n);
  line.style.color = failed ? "var(--danger)" : "";
  const text = failed ? STOP_FAILED : (n ? `${n} connected` : "None connected") + (n && simulated ? ". Simulated" : "");
  if (line.textContent !== text) line.textContent = text;
}

const cards = {};
for (const [kind, k] of Object.entries(KINDS)) cards[kind] = addCard(kind, k.title);

// A robot plug-in's own Monitor card (the Raspbot's; issue #477): its script counts its robots. Only the full
// hub has the plug-in's view and its status socket.
fetch("/api/hub").then((response) => response.ok ? response.json() : null).then((hub) => {
  for (const pg of PLUGINS.flatMap((p) => p.pages).filter((x) => x.monitor_card)) {
    const view = hub?.views.find((v) => v.id === pg.id);
    if (!view) continue;
    const line = addCard(pg.id.replace(/^monitor-/, ""), view.title);
    import(pg.monitor_card).then((m) => m.watchCount((n) => showCount(line, n))).catch(() => {});
  }
}).catch(() => {});

link.on("status", (s) => {
  for (const [kind, line] of Object.entries(cards)) {
    const mine = ["right", "left"].map((side) => armView(s, side, kind)).filter(Boolean);
    showCount(line, mine.length, mine.some((a) => a.arm?.connected !== false && a.stop_failed)); // issue #623
  }
});
const setConn = (text, cls) => { $("conn").textContent = text; $("conn").className = `pill ${cls}`; };
link.on("open", () => setConn("Connected", "on"));
link.on("close", () => setConn("Disconnected", "off"));
