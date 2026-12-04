// The Phone Remote (quick job 124, a new page in quick job 173; remote.html says what it is). The same voice as
// the hub (/web/voice.js: hold TALK, or the wake word) and the same conversation (/api/chat). It sends no
// pages: the phone shows none, so the assistant opens a page on the screen the person names, else on the brain's
// own computer (show_on_screens, lab_os/hub/screens.py). Also: the core (remote-core.js), the brain's recent
// actions (/api/activity), STOP for the arms (/ws?role=monitor), and the page kept above the phone's keyboard.
// The phone is a device in the Command Center (issue #542): it connects like a hub page (/ws/hub-device, as a
// remote), so its sound and microphone buttons work there, and its answers play where they say (voice.py → outputs).

import { connectDevice, deviceName } from "/web/device.js";
import { WAKE_QUIET_MS, assistantLanguage, createVoice, silenceWatch } from "/web/voice.js";
import { createCore } from "/hub/remote-core.js";

const $ = (s) => document.querySelector(s);
const body = document.body;
const WAKE_KEY = "lab-os.remote.wake"; // the wake word switch, kept in this browser
const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* not kept */ } },
};

// asking: a question of this phone is being answered; turn: a spoken one; live: this phone's turn in the
// conversation ({q, a}) until the brain's copy has it
const S = { asking: false, status: null, misses: 0, turn: false, watch: null, chat: [], chatSig: "", live: null, offset: 0, seen: 0 };
const core = createCore($("#core"));
// the conversation's scroll
const box = $("#log-box");
const atBottom = () => box.scrollHeight - box.scrollTop - box.clientHeight < 48;
let stick = true; // the person has not scrolled up: new lines keep the newest in view
box.addEventListener("scroll", () => (stick = atBottom()), { passive: true });
function keepBottom() { if (stick) box.scrollTop = box.scrollHeight; }
new ResizeObserver(keepBottom).observe(box); // the list got shorter (the keyboard, a note): the newest stays in view

/* ---------- the keyboard: the page fits what the phone shows ---------- */
// Android resizes the page itself (interactive-widget=resizes-content); an iPhone does not, so the page
// follows the visual viewport: its height, and where it is when Safari scrolls to the ask line.
const tallest = {}; // the tallest view seen, for each way the phone is held: shorter by a fifth = the keyboard
function fit() {
  const vv = window.visualViewport, h = vv ? vv.height : innerHeight;
  const root = document.documentElement.style;
  root.setProperty("--vh", `${Math.round(h)}px`);
  root.setProperty("--vt", `${Math.round(vv ? vv.offsetTop : 0)}px`);
  const way = screen.orientation?.type || (screen.width > screen.height ? "landscape" : "portrait");
  tallest[way] = Math.max(tallest[way] || 0, h);
  const typing = document.activeElement?.id === "ask";
  body.classList.toggle("kb", typing && h < tallest[way] * 0.8);
  keepBottom();
}
window.visualViewport?.addEventListener("resize", fit);
window.visualViewport?.addEventListener("scroll", fit);
addEventListener("resize", fit);
$("#ask").addEventListener("focus", () => setTimeout(fit, 50));
$("#ask").addEventListener("blur", () => setTimeout(fit, 50));
fit();

/* ---------- what the assistant does: the core and the words beside it ---------- */
const WORDS = { idle: "Ready", listening: "Listening", thinking: "Thinking", speaking: "Answering", offline: "Offline" };
const TOOL_WORDS = { show_on_screens: "Showing it on a screen", set_up_room: "Setting up the room" };
let mine = "", words = ""; // this phone's own state ("": none, so the brain's assistant state shows) and its words
function show(state, said) {
  if (state !== undefined) mine = state;
  if (said !== undefined) words = said;
  // no turn here: what the assistant does on any screen (it is the same assistant), or offline
  const brain = S.status?.assistant?.state;
  const now = mine || (S.polled && !S.status ? "offline" : ["listening", "thinking", "speaking"].includes(brain) ? brain : "idle");
  core.setState(now);
  body.dataset.state = now;
  $("#state").textContent = (mine && words) || WORDS[now];
}
function heard(text) { $("#heard").textContent = text || ""; }
function showError(m, detail = "") {
  $("#msg").textContent = m || "";
  $("#msg").title = detail || ""; // the keys and the file of "Add an AI key…" (quick job 153)
}

/* ---------- the conversation: the hub's, newest at the bottom ---------- */
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]); }
function richText(s) {  // as the hub: `code`, **bold**, new lines
  const ticks = (s.match(/`/g) || []).length;
  return esc(ticks % 2 ? s + "`" : s)
    .replace(/`([^`]+)`/g, '<span class="code">$1</span>')
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/\n/g, "<br>");
}
function addMsg(role, text) {
  const m = document.createElement("div");
  m.className = `m ${role === "user" ? "me" : "ai"}`;
  if (role === "user") m.textContent = text;
  else {
    m.innerHTML = `<svg class="ico" aria-hidden="true"><use href="/web/design/icons.svg#i-hex"/></svg><div class="body"></div>`;
    m.querySelector(".body").innerHTML = richText(text);
  }
  $("#log").append(m);
  return m;
}
let liveEl = null;
function renderLog() {
  const was = stick;
  $("#log").innerHTML = "";
  for (const m of S.chat) if (m.role === "user" || m.role === "assistant") addMsg(m.role, m.content || "");
  liveEl = null;
  if (S.live) {
    if (S.live.q) addMsg("user", S.live.q);
    liveEl = addMsg("assistant", S.live.a);
    liveEl.classList.toggle("typing", !S.live.a);
  }
  const n = S.chat.filter((m) => m.role === "user").length + (S.live?.q ? 1 : 0);
  $("#conv-n").textContent = n ? String(n) : "";
  $("#log-none").textContent = $("#log").children.length ? "" : (body.classList.contains("no-talk") ? "Type a question below." : "Hold TALK and ask, or type below.");
  stick = was;
  keepBottom();
}
function liveText(t) {
  if (!S.live) return;
  S.live.a += t;
  if (!liveEl) return renderLog();
  liveEl.classList.remove("typing");
  liveEl.querySelector(".body").innerHTML = richText(S.live.a);
  keepBottom();
}
async function loadChat() {
  try {
    const r = await fetch("/api/chat", { cache: "no-store" });
    if (!r.ok) return;
    const c = await r.json();
    const msgs = (c.messages || []).map((m) => ({ role: m.role, content: String(m.content || "") }));
    const last = msgs[msgs.length - 1];
    const sig = `${msgs.length}:${last?.content.length || 0}`;
    if (sig === S.chatSig && !S.liveDone) return;
    S.chat = msgs;
    S.chatSig = sig;
    if (S.liveDone) { S.live = null; S.liveDone = false; }
    renderLog();
  } catch { /* the next poll */ }
}
// a turn of this phone ended: the brain has it now
function endLive() {
  if (!S.live) return;
  S.liveDone = true;
  loadChat();
}

// one event of an answer (typed or spoken): the words, what it does, an error
function onAnswer(ev) {
  if (ev.type === "state") show(ev.state === "thinking" ? "thinking" : ev.state === "speaking" ? "speaking" : "", "");
  else if (ev.type === "tool") show("thinking", TOOL_WORDS[ev.name] || "Looking it up");
  else if (ev.type === "text") {
    if (mine !== "speaking") show("speaking", "");
    liveText(ev.text);
  } else if (ev.type === "error") {
    showError(ev.message, ev.detail);
    show("", "");
    endLive();
  } else if (ev.type === "done") {
    if (!S.turn) show("", "");
    endLive();
  }
}

/* ---------- typing ---------- */
async function ask(text) {
  text = text.trim();
  if (!text || S.asking) return;
  S.asking = true;
  voice.stopSpeaking();
  showError(null);
  heard("");
  S.live = { q: text, a: "" };
  S.liveDone = false;
  stick = true;
  renderLog();
  show("thinking", "");
  let complete = false, failed = false;
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, pages: null, lang: assistantLanguage(), device: deviceName() }),
    });
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
    const reader = res.body.getReader(), decoder = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop();
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.type === "error") failed = true;
        if (event.type === "done") complete = true;
        onAnswer(event);
      }
    }
    if (!complete && !failed) throw new Error("Incomplete answer");
  } catch (e) {
    failed = true;
    onAnswer({ type: "error", message: "The brain didn't answer. Please try again." });
    console.warn(`remote: chat failed (${e.message})`);
  }
  show("", "");
  S.asking = false;
  return complete && !failed;
}
$("#ask-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const line = $("#ask");
  const sent = line.value;
  if (!await ask(sent) || line.value !== sent) return;
  line.value = "";
  line.blur(); // the phone's keyboard goes away, so the answer is in view
});
$("#ask-form").inert = false;

/* ---------- voice: hold TALK, or the wake word ---------- */
const voice = createVoice({
  pages: () => null,
  onEvent: onVoiceEvent,
  onChange: render,
  onLevel: (l) => { S.watch?.level(l); core.mic(l); },
  onLoud: (l) => core.voice(l),
});

function endTurn() {
  S.turn = false;
  S.asking = false;
  $("#talk").classList.remove("on");
  show("", "");
}
function onVoiceEvent(ev) {
  if (ev.type === "wake") return wakeTurn();
  if (ev.type === "ended") {
    S.watch?.cancel();
    S.watch = null;
    return show("thinking", "");
  }
  if (ev.type === "wake_on" || ev.type === "wake_off" || ev.type === "wake_elsewhere") {
    if (ev.type === "wake_off" && wantWake()) showError(ev.why);
    return render();
  }
  if (ev.type === "heard") {
    S.watch?.words();
    heard(ev.text ? ev.text + (ev.final ? "" : " …") : "");
    if (!ev.final) return;
    heard("");
    if (!ev.text) {
      endTurn();
      return heard("I didn't hear a question.");
    }
    if (ev.command) return endTurn();
    S.live = { q: ev.text, a: "" };
    S.liveDone = false;
    stick = true;
    renderLog();
    return;
  }
  if (["state", "tool", "text", "done"].includes(ev.type)) return onAnswer(ev);
  if (ev.type === "error" || ev.type === "mic_error" || ev.type === "voice_error") {
    S.watch?.cancel();
    S.watch = null;
    endTurn();
    endLive();
    return showError(ev.message, ev.detail);
  }
  if (ev.type === "played" || ev.type === "stopped") { endTurn(); endLive(); }
}

function wakeTurn() {
  if (S.asking && !S.turn) return voice.cancel(); // a typed question is being answered
  voice.chime();
  S.asking = S.turn = true;
  showError(null);
  heard("");
  show("listening", "");
  S.watch = silenceWatch(
    () => {
      S.watch = null;
      voice.finish();
      show("thinking", "");
    },
    { quietMs: WAKE_QUIET_MS, idleMs: 6000, maxMs: 20_000, floor: voice.noiseFloor },
  );
}

async function talkStart(e) {
  e.preventDefault();
  if (voice.pressed || voice.wakeTurn) return;
  $("#talk").setPointerCapture?.(e.pointerId);
  voice.unlock();
  voice.stopSpeaking(); // talking over the last answer stops it
  if (S.asking && !S.turn) return;
  S.asking = S.turn = true;
  showError(null);
  heard("");
  $("#talk").classList.add("on");
  show("listening", "");
  if (!(await voice.press("ask"))) endTurn();
}
function talkEnd() {
  if (!voice.pressed) return;
  $("#talk").classList.remove("on");
  voice.release();
  show("thinking", "");
}
$("#talk").addEventListener("pointerdown", talkStart);
for (const t of ["pointerup", "pointercancel"]) $("#talk").addEventListener(t, talkEnd);
$("#talk").addEventListener("contextmenu", (e) => e.preventDefault());

const wantWake = () => store.get(WAKE_KEY) === "on";
$("#wake").addEventListener("click", () => {
  voice.unlock();
  store.set(WAKE_KEY, wantWake() ? "off" : "on");
  render();
});
document.addEventListener("visibilitychange", () => { render(); if (!document.hidden) poll(); });

function render() {
  const can = voice.can(), wake = S.status?.voice?.wake;
  $("#talk").hidden = !can.ok;
  body.classList.toggle("no-talk", !can.ok);
  $("#wake").hidden = !can.ok || !wake?.available;
  voice.wake(can.ok && !!wake?.available && wantWake() && document.visibilityState === "visible");
  $("#wake").setAttribute("aria-pressed", String(wantWake()));
  $("#wake").classList.toggle("listening", voice.wakeOn);
  const phrase = wake?.phrase ? `"${wake.phrase}"` : "";
  $("#wake-word").textContent = `Wake word ${phrase}: ${wantWake() ? "On" : "Off"}`.replace("  ", " ");
  $("#wake").title = wantWake() ? "Press to stop listening for the wake word" : "Press to listen for the wake word";
  const insecure = !window.isSecureContext;
  $("#secure").hidden = !insecure;
  body.classList.toggle("insecure", insecure);
  // why there is no TALK (no microphone, voice off at the brain), until it comes
  if (!insecure && !can.ok && S.status && !$("#msg").textContent) { showError(can.why); S.why = can.why; }
  if (can.ok && S.why && $("#msg").textContent === S.why) { showError(null); S.why = ""; }
  if (!$("#log").children.length) renderLog();
}

/* ---------- recent actions: the brain's activity list ---------- */
const KIND_ICON = { device: "i-link", page: "i-screen", stop: "i-stop" };
function clock(t) {
  const d = new Date(t * 1000), p = (n) => String(n).padStart(2, "0");
  return `${p(d.getHours())}:${p(d.getMinutes())}`;
}
function renderActs(events) {
  const list = $("#acts-list"), top = S.seen;
  list.innerHTML = "";
  for (const ev of events) {
    const li = document.createElement("li");
    li.className = ev.kind === "stop" ? "was-stop" : "";
    if (top && ev.t > top) li.classList.add("new");
    li.innerHTML = `<time></time><svg class="ico" aria-hidden="true"><use href="/web/design/icons.svg#${KIND_ICON[ev.kind] || "i-hex"}"/></svg><span></span>`;
    li.querySelector("time").textContent = clock(ev.t);
    li.querySelector("span").textContent = ev.text;
    list.append(li);
  }
  S.seen = events[0]?.t || S.seen;
  $("#acts-none").hidden = events.length > 0;
}
async function loadActs() {
  try {
    const r = await fetch("/api/activity", { cache: "no-store" });
    if (r.ok) renderActs((await r.json()).events || []);
  } catch { /* the next poll */ }
}

/* ---------- STOP: every arm, as on Monitor (works from every page) ---------- */
const WS_URL = `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws?role=monitor`;
let sock = null, stopAsked = 0;
function connectStop() {
  const ws = new WebSocket(WS_URL);
  sock = ws;
  ws.onopen = () => {
    ws.send(JSON.stringify({ type: "hello", agent: "Phone Remote", device: deviceName() }));
    ws.send(JSON.stringify({ type: "watch", status: true, arm: false })); // the status only (issue #454)
  };
  ws.onclose = () => { if (sock === ws) sock = null; setTimeout(connectStop, 1500); };
  ws.onmessage = (e) => {
    let m;
    try { m = JSON.parse(e.data); } catch { return; }
    if (m.type !== "status") return;
    const names = [m.arm?.name, m.left_arm?.name].filter(Boolean);
    $("#stop-what").textContent = names.join(", ");
    $("#stop").title = names.length ? `Stop ${names.join(" and ")} (works from every page)` : "Stop the arms (works from every page)";
    if (stopAsked && m.frozen) {
      stopAsked = 0;
      showError(`STOP pressed. ${names.join(" and ") || "The arm"} ${names.length > 1 ? "are" : "is"} held still.`);
    }
  };
}
$("#stop").addEventListener("click", () => {
  if (sock?.readyState === WebSocket.OPEN) {
    sock.send(JSON.stringify({ type: "stop" }));
    stopAsked = Date.now();
    navigator.vibrate?.(60);
  } else {
    showError("STOP didn't reach the brain. Use the STOP on the arm's page, or switch off the arm's power.");
  }
});
connectStop();

/* ---------- the brain: status, and the secure address ---------- */
async function poll() {
  let st = null;
  try {
    const r = await fetch("/api/status", { cache: "no-store" });
    st = r.ok ? await r.json() : null;
  } catch {
    st = null;
  }
  S.misses = st ? 0 : S.misses + 1;
  if (st || S.misses >= 2) S.status = st; // one missed poll isn't "not reachable" yet (as the hub)
  S.polled = true;
  $("#brain").textContent = S.status ? "Brain connected" : "Brain not reachable"; // the brain, not the phone (UX review)
  $("#brain").className = `pill ${S.status ? "on" : "bad"}`;
  if (S.status) core.persona(S.status.persona?.id);
  voice.setStatus(S.status?.voice || null);
  render();
  show();
  if (document.hidden || !S.status) return;
  loadActs();
  if (!S.live || S.liveDone) loadChat();
}

// the steps for this phone only: an iPhone (or an iPad, which says Macintosh) or Android; else both
function phoneKind() {
  const ua = navigator.userAgent;
  if (/iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return "iphone";
  if (/Android/.test(ua)) return "android";
  return "";
}
async function secureLinks() {
  if (window.isSecureContext) return;
  const kind = phoneKind();
  $("#steps-iphone").hidden = kind === "android";
  $("#steps-android").hidden = kind === "iphone";
  for (const h of document.querySelectorAll("#secure h3")) h.hidden = !!kind;
  let port = 0;
  try {
    port = (await (await fetch("/api/remote", { cache: "no-store" })).json()).https_port || 0;
  } catch {
    port = 0;
  }
  const link = $("#https-link"), why = $("#https-why");
  if (port) {
    link.href = `https://${location.hostname}:${port}/remote${location.search}`;
    link.removeAttribute("aria-disabled");
    why.hidden = true;
  } else {
    link.removeAttribute("href");
    link.setAttribute("aria-disabled", "true");
    why.textContent = "The brain has no secure address now. Start it with --host 0.0.0.0.";
    why.hidden = false;
  }
}
// a device in the Command Center (issue #542): always the Phone Remote, never a page or a start screen
connectDevice({ kind: "remote", state: () => ({ stage: "hub", showing: "remote" }) });
render();
show("", "");
poll();
setInterval(poll, 3000);
secureLinks();
loadChat();
