// The Phone Remote (quick job 124, a new page in quick job 173, a new look like the ChatGPT app in issue #543;
// remote.html says what it is). The same voice as the hub (/web/voice.js: hold the mic to dictate, the wake word,
// conversation mode) and the same conversation (/api/chat). It sends no pages: the phone shows none, so the
// assistant opens a page on the screen the person names, else on the brain's own computer (show_on_screens,
// lab_os/hub/screens.py). Also: the core (remote-core.js), the brain's recent actions (/api/activity), STOP for the
// arms (/ws?role=monitor), and the page kept above the phone's keyboard.
// The phone is a device in the Command Center (issue #542): it connects like a hub page (/ws/hub-device, as a
// remote), so its sound and microphone buttons work there, and its answers play where they say (voice.py → outputs).

import { connectDevice, deviceName } from "/web/device.js";
import { fsElement, goFullscreen, isFull } from "/web/fullscreen.js";
import { WAKE_QUIET_MS, assistantLanguage, createVoice, silenceWatch } from "/web/voice.js";
import { createCore } from "/hub/remote-core.js";
import { showOff } from "/web/off.js";
import { createStop } from "/web/stop.js";
import { stopWarning } from "/web/stop-warning.js";

const $ = (s) => document.querySelector(s);
const body = document.body;
const WAKE_KEY = "lab-os.remote.wake"; // the wake word switch, kept in this browser
const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* not kept */ } },
};

// asking: a typed question of this phone is being answered (ctrl: its request, to stop it); turn: a spoken one
// (the wake word, conversation mode); dict: the mic is held for dictation; playing: an answer plays here; live:
// this phone's turn in the conversation ({q, a}) until the brain's copy has it (stopped: kept until the next one)
const S = { asking: false, ctrl: null, status: null, misses: 0, turn: false, dict: null, playing: false, watch: null,
  chat: [], chatSig: "", live: null, seen: 0 };
const core = createCore($("#core"));
// the conversation window's scroll
const box = $("#log-box");
const atBottom = () => box.scrollHeight - box.scrollTop - box.clientHeight < 48;
let stick = true; // the person has not scrolled up: new lines keep the newest in view
box.addEventListener("scroll", () => (stick = atBottom()), { passive: true });
function keepBottom() {
  if (stick) box.scrollTop = box.scrollHeight;
  const last = $("#last");
  last.scrollTop = last.scrollHeight; // under the core: the newest words in view
}
new ResizeObserver(keepBottom).observe(box);

/* ---------- the keyboard: the page fits what the phone shows ---------- */
// Android resizes the page itself (interactive-widget=resizes-content); an iPhone does not, so the page
// follows the visual viewport: its height, and where it is when Safari scrolls to the text box.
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

/* ---------- what the assistant does: the core's look (no word: issue #543) ---------- */
let mine = ""; // this phone's own state ("": none, so the brain's assistant state shows)
function show(state) {
  if (state !== undefined) mine = state;
  // no turn here: what the assistant does on any screen (it is the same assistant), or offline
  const brain = S.status?.assistant?.state;
  const now = mine || (S.polled && !S.status ? "offline" : ["listening", "thinking", "speaking"].includes(brain) ? brain : "idle");
  core.setState(now);
  body.dataset.state = now;
  renderSend();
}
function showError(m, detail = "") {
  $("#msg").textContent = m || "";
  $("#msg").title = detail || ""; // the keys and the file of "Add an AI key…" (quick job 153)
}

/* ---------- the conversation: the last question and answer under the core; all of it in its window ---------- */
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
// the last question and the answer after it (this phone's turn first, while it runs)
function lastPair() {
  if (S.live) return { q: S.live.q || "", a: S.live.a, typing: !S.live.a && !S.live.stopped };
  for (let i = S.chat.length - 1; i >= 0; i--) {
    if (S.chat[i].role !== "user") continue;
    const a = S.chat.slice(i + 1).find((m) => m.role === "assistant");
    return { q: S.chat[i].content, a: a?.content || "", typing: false };
  }
  const a = [...S.chat].reverse().find((m) => m.role === "assistant"); // only the greeting so far
  return { q: "", a: a?.content || "", typing: false };
}
const noneYet = () => (body.classList.contains("no-talk") ? "Type a question below." : "Hold the mic and talk, or type below.");
function renderLast(heardText) {
  const p = lastPair();
  $("#last .q").textContent = heardText ?? p.q;
  const a = $("#last .a");
  a.innerHTML = heardText !== undefined ? "" : richText(p.a);
  a.classList.toggle("typing", heardText === undefined && p.typing);
  $("#last-none").textContent = heardText === undefined && !p.q && !p.a && !p.typing ? noneYet() : "";
  keepBottom();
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
    liveEl.classList.toggle("typing", !S.live.a && !S.live.stopped);
  }
  const n = S.chat.filter((m) => m.role === "user").length + (S.live?.q ? 1 : 0);
  $("#conv-n").textContent = n ? String(n) : "";
  $("#log-none").textContent = $("#log").children.length ? "" : noneYet();
  stick = was;
  renderLast();
}
function liveText(t) {
  if (!S.live) return;
  S.live.a += t;
  if (!liveEl) return renderLog();
  liveEl.classList.remove("typing");
  liveEl.querySelector(".body").innerHTML = richText(S.live.a);
  renderLast();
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
    // the stopped question: the brain drops it when its turn ends (at the next piece of the answer)
    if (S.live?.stopped && last?.role === "user" && last.content === S.live.q) return;
    S.chat = msgs;
    S.chatSig = sig;
    if (S.liveDone || S.live?.stopped) { S.live = null; S.liveDone = false; } // a stopped turn: until the chat changes
    renderLog();
  } catch { /* the next poll */ }
}
// a turn of this phone ended: the brain has it now (a stopped one stays as it was, until the next question)
function endLive() {
  if (!S.live || S.live.stopped) return;
  S.liveDone = true;
  loadChat();
}
function startLive(q) {
  S.live = { q, a: "" };
  S.liveDone = false;
  stick = true;
  renderLog();
}

// one event of an answer (typed or spoken): the words, what it does, an error
function onAnswer(ev) {
  if (ev.type === "state") show(ev.state === "thinking" ? "thinking" : ev.state === "speaking" ? "speaking" : "");
  else if (ev.type === "tool") show("thinking");
  else if (ev.type === "text") {
    if (mine !== "speaking") show("speaking");
    liveText(ev.text);
  } else if (ev.type === "error") {
    showError(ev.message, ev.detail);
    show("");
    endLive();
  } else if (ev.type === "done") {
    if (!S.turn) show("");
    endLive();
  }
}

/* ---------- the send button: send when the box has text, stop while an answer runs ---------- */
const answering = () => S.asking || (S.turn && !S.listening) || S.playing;
function renderSend() {
  const btn = $("#send"), stop = answering(), text = !!$("#ask").value.trim();
  btn.hidden = !stop && !text;
  btn.classList.toggle("stopping", stop);
  btn.type = stop ? "button" : "submit";
  btn.setAttribute("aria-label", stop ? "Stop the answer" : "Send");
  btn.title = stop ? "Stop the answer" : "Send";
  btn.querySelector("use").setAttribute("href", `/web/design/icons.svg#${stop ? "i-square" : "i-send"}`);
}
$("#ask").addEventListener("input", renderSend);
$("#send").addEventListener("click", (e) => {
  if (!answering()) return; // a send: the form's submit
  e.preventDefault();
  stopAnswer();
});
function stopAnswer() {
  if (S.live && !S.liveDone) S.live.stopped = true;
  S.ctrl?.abort(); // a typed answer: the brain ends the turn when the request closes
  if (S.turn || S.playing) voice.stopAnswer(); // a spoken one: at the brain too
  S.playing = false;
  S.watch?.cancel();
  S.watch = null;
  if (voice.wakeTurn) voice.cancel();
  endTurn();
  renderLog();
}

/* ---------- typing ---------- */
async function ask(text) {
  text = text.trim();
  if (!text || S.asking) return;
  S.asking = true;
  const ctrl = (S.ctrl = new AbortController());
  voice.stopSpeaking();
  showError(null);
  startLive(text);
  show("thinking");
  let complete = false, failed = false;
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, pages: null, lang: assistantLanguage(), device: deviceName() }),
      signal: ctrl.signal,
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
    if (!ctrl.signal.aborted) {
      onAnswer({ type: "error", message: "The brain didn't answer. Please try again." });
      console.warn(`remote: chat failed (${e.message})`);
    }
  }
  if (S.ctrl === ctrl) S.ctrl = null;
  S.asking = false;
  show("");
  return ctrl.signal.aborted || (complete && !failed);
}
$("#ask-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (answering() || S.dict) return;
  const line = $("#ask");
  const sent = line.value;
  if (!sent.trim()) return;
  line.blur(); // the phone's keyboard goes away, so the answer is in view
  line.value = "";
  renderSend();
  if (!(await ask(sent)) && !line.value) line.value = sent; // not answered: the words stay for another try
  renderSend();
});
$("#ask-form").inert = false;

/* ---------- voice: hold the mic to dictate, the wake word, conversation mode ---------- */
const voice = createVoice({
  pages: () => null,
  onEvent: onVoiceEvent,
  onChange: render,
  onLevel: (l) => { S.watch?.level(l); core.mic(l); },
  onLoud: (l) => core.voice(l),
});

function endTurn() {
  S.turn = false;
  S.listening = false;
  if (!S.ctrl) S.asking = false;
  show("");
}
function onVoiceEvent(ev) {
  if (S.dict && (ev.type === "heard" || ev.type === "error" || ev.type === "mic_error")) return dictEvent(ev);
  if (ev.type === "wake") return wakeTurn(ev);
  if (ev.type === "converse") return showConverse(ev);
  if (ev.type === "ended") {
    S.watch?.cancel();
    S.watch = null;
    S.listening = false;
    return show("thinking");
  }
  if (ev.type === "wake_on" || ev.type === "wake_off" || ev.type === "wake_elsewhere") {
    if (ev.type === "wake_off" && wantWake()) showError(ev.why);
    return render();
  }
  if (ev.type === "playing") { S.playing = true; if (!S.turn && !S.asking) show("speaking"); return renderSend(); }
  if (ev.type === "heard") {
    if (!S.turn) return;
    S.watch?.words();
    if (!ev.final) return renderLast(ev.text ? `${ev.text} …` : "");
    S.listening = false;
    if (!ev.text) {
      endTurn();
      renderLast();
      return showError("I didn't hear a question.");
    }
    if (ev.command) { endTurn(); return renderLast(); }
    startLive(ev.text);
    return show("thinking");
  }
  if (["state", "tool", "text", "done"].includes(ev.type)) return onAnswer(ev);
  if (ev.type === "error" || ev.type === "mic_error" || ev.type === "voice_error") {
    S.watch?.cancel();
    S.watch = null;
    endTurn();
    endLive();
    renderLast();
    return showError(ev.message, ev.detail);
  }
  if (ev.type === "played" || ev.type === "stopped") {
    S.playing = false;
    if (S.turn || ev.type === "stopped") { endTurn(); endLive(); }
    show("");
  }
}

// a question after the wake word, or the next one in conversation mode (the brain listens already)
function wakeTurn(ev = {}) {
  if (S.asking && !S.turn) return voice.cancel(); // a typed question is being answered
  const talk = !!ev.conversation;
  S.turn = S.listening = true;
  showError(null);
  renderLast(talk ? "Listening… (say \"that's all\" to end)" : "Listening…");
  show("listening");
  // a conversation's next question: no "didn't hear" while nobody talks; the brain listens again
  S.watch = silenceWatch(
    (spoke) => {
      S.watch = null;
      if (spoke || !talk) {
        voice.finish();
        S.listening = false;
        show("thinking");
      } else {
        voice.cancel();
        endTurn();
        renderLast();
      }
    },
    { quietMs: WAKE_QUIET_MS, idleMs: talk ? 15_000 : 6000, maxMs: talk ? 30_000 : 20_000, floor: voice.noiseFloor },
  );
}

/* dictation (issue #543): hold the mic and talk; the words go into the text box as they come; at release the
   last words come, and nothing is sent: change them, then send */
async function micStart(e) {
  e.preventDefault();
  if (voice.pressed || voice.wakeTurn || S.dict || S.turn) return;
  $("#mic").setPointerCapture?.(e.pointerId);
  voice.unlock();
  if (S.playing) voice.stopSpeaking();
  const line = $("#ask");
  S.dict = { base: line.value.trim(), ph: line.placeholder };
  line.placeholder = "Listening…";
  showError(null);
  $("#mic").classList.add("on");
  show("listening");
  if (!(await voice.press("dictate"))) dictDone();
}
function micEnd() {
  if (!S.dict) return;
  $("#mic").classList.remove("on");
  if (voice.pressed) {
    voice.release();
    show("thinking"); // the last words are on the way
  } else dictDone();
}
function dictEvent(ev) {
  if (ev.type !== "heard") {
    dictDone();
    return showError(ev.message, ev.detail);
  }
  $("#ask").value = [S.dict.base, ev.text].filter(Boolean).join(" ");
  renderSend();
  if (ev.final) {
    dictDone();
    if (!ev.text) showError("I didn't hear anything. Hold the mic while you talk.");
  }
}
function dictDone() {
  const d = S.dict;
  S.dict = null;
  $("#mic").classList.remove("on");
  if (d) $("#ask").placeholder = d.ph;
  show("");
}
$("#mic").addEventListener("pointerdown", micStart);
for (const t of ["pointerup", "pointercancel"]) $("#mic").addEventListener(t, micEnd);
$("#mic").addEventListener("contextmenu", (e) => e.preventDefault());

/* ---------- the ⋮ menu: Full screen, the wake word, Conversation mode, Recent Actions, All Pages ---------- */
const menu = $("#menu"), more = $("#more");
function openMenu(on) {
  menu.hidden = $("#menu-veil").hidden = !on;
  more.setAttribute("aria-expanded", String(on));
  if (on) render();
}
more.addEventListener("click", () => openMenu(menu.hidden));
$("#menu-veil").addEventListener("click", () => openMenu(false));
$("#m-full").addEventListener("click", async () => {
  openMenu(false);
  if (fsElement()) return document.exitFullscreen?.().catch(() => {}) ?? document.webkitExitFullscreen?.();
  const why = await goFullscreen();
  if (why) showError(why);
});
for (const ev of ["fullscreenchange", "webkitfullscreenchange"]) document.addEventListener(ev, render);
const wantWake = () => store.get(WAKE_KEY) === "on";
$("#m-wake").addEventListener("click", () => {
  voice.unlock();
  store.set(WAKE_KEY, wantWake() ? "off" : "on");
  render();
});
$("#m-conv").addEventListener("click", () => {
  voice.unlock();
  voice.converse(!voice.conversing);
});
// conversation mode (quick job 68): the brain says when it changes
function showConverse(ev) {
  render();
  if (ev.on) return;
  S.watch?.cancel();
  S.watch = null;
  if (voice.wakeTurn) voice.cancel();
  if (S.turn && S.listening) { endTurn(); renderLast(); }
  if (ev.why && !/button/.test(ev.why)) showError(`The conversation ended: ${ev.why}.`);
}
$("#m-acts").addEventListener("click", () => { openMenu(false); openWin("acts"); });
// the other pages (issue #695): a phone that opens the hub's address gets this page, so the menu has the way there
$("#m-pages").addEventListener("click", () => { openMenu(false); location.href = "/pages"; });

/* ---------- the windows: the conversation (tap the core) and Recent Actions ---------- */
let openId = "";
function openWin(id) {
  for (const w of ["conv", "acts"]) $(`#win-${w}`).hidden = w !== id;
  openId = id;
  if (id === "conv") { stick = true; renderLog(); keepBottom(); }
  if (id === "acts") loadActs();
  $(`#win-${id} .close`)?.focus();
}
function closeWin() {
  if (!openId) return;
  $(`#win-${openId}`).hidden = true;
  openId = "";
}
$("#core-btn").addEventListener("click", () => openWin("conv"));
for (const b of document.querySelectorAll(".win .close")) b.addEventListener("click", closeWin);
addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!menu.hidden) openMenu(false);
  else closeWin();
});

document.addEventListener("visibilitychange", () => { render(); if (!document.hidden) poll(); });

function render() {
  const can = voice.can(), wake = S.status?.voice?.wake;
  $("#mic").hidden = !can.ok;
  body.classList.toggle("no-talk", !can.ok);
  voice.wake(can.ok && !!wake?.available && wantWake() && document.visibilityState === "visible");
  const mw = $("#m-wake");
  mw.hidden = !can.ok || !wake?.available;
  mw.setAttribute("aria-checked", String(wantWake()));
  $("#wake-word").textContent = wake?.phrase ? `"${wake.phrase}"` : "";
  mw.title = wantWake() ? "Press to stop listening for the wake word" : "Press to listen for the wake word";
  $("#m-conv").hidden = !can.ok;
  $("#m-conv").setAttribute("aria-checked", String(voice.conversing));
  $("#m-full").setAttribute("aria-checked", String(isFull()));
  const insecure = !window.isSecureContext;
  $("#secure").hidden = !insecure;
  body.classList.toggle("insecure", insecure);
  // why there is no mic button (no microphone, voice off at the brain), until it comes
  if (!insecure && !can.ok && S.status && !$("#msg").textContent) { showError(can.why); S.why = can.why; }
  if (can.ok && S.why && $("#msg").textContent === S.why) { showError(null); S.why = ""; }
  if (!$("#log").children.length) renderLog();
  renderSend();
}

/* ---------- Recent Actions: the brain's activity list ---------- */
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
// limpAt: when a STOP here ended LeRobot's program, so the green arm goes limp (issue #627)
let sock = null, stopAsked = 0, stopFailed = false, limpAt = 0;
const stops = createStop((msg) => {
  if (sock?.readyState !== WebSocket.OPEN) return false;
  sock.send(JSON.stringify(msg));
  return true;
});
function stopSent() {
  stopAsked = Date.now();
  if (stopWarning()) limpAt = stopAsked; // kit.js asks the brain for it
}
function connectStop() {
  const ws = new WebSocket(WS_URL);
  sock = ws;
  ws.onopen = () => {
    ws.send(JSON.stringify({ type: "hello", agent: "Phone Remote", device: deviceName() }));
    ws.send(JSON.stringify({ type: "watch", status: true, arm: false })); // the status only (issue #454)
    if (stops.opened()) stopSent();
  };
  ws.onclose = () => { if (sock === ws) sock = null; stops.closed(); setTimeout(connectStop, 1500); };
  ws.onmessage = (e) => {
    let m;
    try { m = JSON.parse(e.data); } catch { return; }
    // this link hears "lab-os is off" too (issue #589: the page may hear it here before its device link is open)
    if (m.type === "brain_off") return showOff(m);
    if (m.type !== "status") return;
    const names = [m.arm?.name, m.left_arm?.name].filter(Boolean);
    $("#stop").title = names.length ? `Stop ${names.join(" and ")} (works from every page)` : "Stop the arms (works from every page)";
    // a STOP that an arm didn't take (issue #623), from this phone or not; again when a new STOP fails too (a
    // status from before the press can still come, so not in the first moment)
    const failed = [m.stop_failed && m.arm?.name, m.left_arm?.stop_failed && m.left_arm.name].filter(Boolean);
    const was = stopFailed;
    const limp = Date.now() - limpAt < 5000 ? "The green arm goes limp: hold it." : ""; // said with either result
    stopFailed = failed.length > 0;
    if (stopFailed) {
      if (was && !(stopAsked && Date.now() - stopAsked > 400)) return;
      stopAsked = 0;
      showError(`STOP not confirmed on ${failed.join(" and ")}. Press STOP again, or switch off the arm's power. ${limp}`.trim());
    } else if ((stopAsked || was) && m.frozen) {
      stopAsked = 0;
      showError(limp ? `STOP pressed. ${limp}` : `STOP pressed. ${names.join(" and ") || "The arm"} ${names.length > 1 ? "are" : "is"} held still.`);
    }
  };
}
$("#stop").addEventListener("click", () => {
  if (!stops.send()) return; // the page says it under STOP
  stopSent();
  navigator.vibrate?.(60);
});
connectStop();

/* ---------- the brain: status, and the secure address ---------- */
const UNREACHABLE = "The brain is not reachable.";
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
  // the core goes grey (offline) and one sentence says why (the bar has no "Brain connected" now)
  if (!S.status && !$("#msg").textContent) showError(UNREACHABLE);
  if (S.status && $("#msg").textContent === UNREACHABLE) showError(null);
  if (S.status) core.persona(S.status.persona?.id);
  voice.setStatus(S.status?.voice || null);
  render();
  show();
  if (document.hidden || !S.status) return;
  if (openId === "acts") loadActs();
  if (!S.live || S.liveDone || S.live.stopped) loadChat();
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
show("");
poll();
setInterval(poll, 3000);
secureLinks();
loadChat();
