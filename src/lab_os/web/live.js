// The live mode on the hub (issue #756, docs/dev/live-mode.md): one open call with a model that hears,
// sees and speaks. The page gives the microphone (and, when the person turns it on, the camera) and plays the
// voice; the brain holds the session, the keys, the tools and the cost, over /ws/live (docs/dev/protocol.md).
//
//   const live = createLive({ onEvent, onLoud, pages, lang, device });
//                       pages(): what this screen can open ({id: title}); lang(): {answer}; device(): its name
//   live.start(service)   in a press; service = {id, transport} from /api/status → live.services
//   live.stop()           end it
//   live.on               it is on, or it starts
//   live.speaking         the voice sounds now
//   live.camera(on)       send this device's camera, 1 picture a second; false when the browser gives none
//   live.addPicture(file) send one picture
//   live.setMuted(muted)  this device makes no sound: the words still show
//
// `transport` is how the sound travels, not which service it is: "relay" = through the brain,
// "webrtc" = between this page and the service (the brain makes the connection).
// onEvent: {type: "on"}, {type: "off", why}, heard and said ({turn, text}: the whole text of that turn so
// far), tool ({id, name, state: on|off}), open ({page, title, device, done(why)}), cost ({usd}),
// camera ({on, why}). onLoud(0..1): the voice's loudness while it plays.

const HEARS_TAG = 0, CAMERA_TAG = 1, ADDED_TAG = 2; // the first byte of a binary message to the brain
const SPEAKS_HZ = 24_000;
const PICTURE_EVERY_MS = 1000;
const PICTURE_MAX = 1024; // px, the long side
const SHOW_ADDED_MS = 5000; // webrtc: an added picture is in the video this long
// The person speaks while the voice sounds: silence the voice at once, before the service says so. A piece
// of sound is 50 ms. Higher than silence.js's limits: some of the voice comes back into the microphone.
const TALK_PIECES = 3, TALK_LOUD = 0.03, TALK_OVER_ROOM = 4, TALK_QUIET_MS = 350;

// When does a person talk over the voice? level(l) for each 50 ms piece → true while they do.
export function talkOver(now = () => performance.now()) {
  let floor = 0.005, loud = 0, lastLoud = -1e9, on = false;
  return (l) => {
    if (l > Math.max(TALK_LOUD, floor * TALK_OVER_ROOM)) {
      loud++;
      lastLoud = now();
      if (loud >= TALK_PIECES) on = true;
    } else {
      loud = 0;
      floor = l < floor ? floor * 0.8 + l * 0.2 : floor * 0.98 + l * 0.02;
      if (on && now() - lastLoud > TALK_QUIET_MS) on = false;
    }
    return on;
  };
}

const micWhy = (e) => e?.name === "NotAllowedError" ? "The browser blocks the microphone for this page (site settings)."
  : e?.name === "NotFoundError" ? "No microphone is plugged in." : "The microphone did not open.";
const camWhy = (e) => e?.name === "NotAllowedError" ? "The browser blocks the camera for this page (site settings)."
  : e?.name === "NotFoundError" ? "This device has no camera." : "The camera did not open: another program may use it.";

export function createLive({ onEvent = () => {}, onLoud = () => {}, pages = () => ({}), lang = () => ({}), device = () => "" } = {}) {
  let call = null; // the call that is on, or that starts
  let muted = false;

  function start(service) {
    if (call) return;
    const c = (call = { transport: service.transport, ready: false, sources: new Set(), nextAt: 0, hushed: false, speaking: false, voicedAt: 0, over: talkOver() });
    onEvent({ type: "on" });
    // in the press: the browser permits sound only then
    c.ctx = new (window.AudioContext || window.webkitAudioContext)();
    c.ctx.resume();
    c.gain = c.ctx.createGain();
    c.gain.connect(c.ctx.destination);
    c.meter = c.ctx.createAnalyser();
    c.meter.fftSize = 1024;
    begin(c, service).catch((e) => {
      console.warn(`live: ${e?.message || e}`);
      finish(c, e?.say || "Live did not start. Try again.");
    });
  }
  const fail = (say) => Object.assign(new Error(say), { say });

  async function begin(c, service) {
    try {
      c.mic = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    } catch (e) {
      throw fail(micWhy(e));
    }
    if (c.gone) return free(c); // ended while the browser asked
    await c.ctx.audioWorklet.addModule("/web/voice-worklet.js");
    if (c.gone) return free(c);
    const node = new AudioWorkletNode(c.ctx, "lab-os-mic");
    node.port.onmessage = (e) => heardPiece(c, e.data);
    c.ctx.createMediaStreamSource(c.mic).connect(node);
    c.node = node;
    const offer = c.transport === "webrtc" ? await peer(c) : "";
    if (c.gone) return free(c);
    c.timer = setInterval(() => meter(c), 50);
    const q = device() ? `?device=${encodeURIComponent(device())}` : "";
    const ws = (c.ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/live${q}`));
    ws.binaryType = "arraybuffer";
    ws.onopen = () => ws.send(JSON.stringify({ type: "start", service: service.id, pages: pages(), lang: lang(), offer }));
    ws.onmessage = (e) => (typeof e.data === "string" ? onBrain(c, JSON.parse(e.data)) : play(c, e.data));
    ws.onclose = () => finish(c, "Lost the connection to the brain, so Live ended.");
  }

  function send(c, msg) {
    if (c.ws?.readyState === WebSocket.OPEN) c.ws.send(JSON.stringify(msg));
  }
  function sendBytes(c, tag, buffer) {
    if (c.ws?.readyState !== WebSocket.OPEN) return;
    const out = new Uint8Array(buffer.byteLength + 1);
    out[0] = tag;
    out.set(new Uint8Array(buffer), 1);
    c.ws.send(out);
  }

  function onBrain(c, m) {
    if (c !== call) return;
    if (m.type === "ready") {
      c.ready = true;
      if (c.pc) c.pc.setRemoteDescription({ type: "answer", sdp: m.answer }).catch((e) => {
        console.warn(`live: ${e.message}`);
        send(c, { type: "stop" });
        finish(c, "Live did not start. Try again.");
      });
      onEvent({ type: "ready" });
    } else if (m.type === "refused" || m.type === "ended") finish(c, m.why || "");
    else if (m.type === "interrupted") flush(c);
    else if (m.type === "open") onEvent({ ...m, done: (why) => send(c, { type: "opened", id: m.id, ok: !why, why: why || "" }) });
    else onEvent(m);
  }

  // ---------- the microphone, and a person who talks over the voice
  function heardPiece(c, { pcm, level }) {
    if (c.gone) return;
    if (c.ready && c.transport === "relay") sendBytes(c, HEARS_TAG, pcm);
    const talks = c.over(level);
    if (talks && c.speaking) c.hushed = true;
    if (!talks) c.hushed = false;
    volume(c);
  }
  function volume(c) {
    const v = c.hushed || muted ? 0 : 1;
    if (c.volume === v) return;
    c.volume = v;
    c.gain.gain.setTargetAtTime(v, c.ctx.currentTime, 0.01);
    if (c.player) c.player.volume = v;
  }

  // ---------- the voice
  function play(c, buffer) { // relay: 24 kHz, 16-bit, mono
    if (c !== call || !buffer.byteLength) return;
    const pcm = new Int16Array(buffer), piece = c.ctx.createBuffer(1, pcm.length, SPEAKS_HZ), out = piece.getChannelData(0);
    for (let i = 0; i < pcm.length; i++) out[i] = pcm[i] / 32768;
    const src = c.ctx.createBufferSource();
    src.buffer = piece;
    src.connect(c.meter);
    src.connect(c.gain);
    c.nextAt = Math.max(c.ctx.currentTime + 0.04, c.nextAt);
    src.start(c.nextAt);
    c.nextAt += piece.duration;
    c.sources.add(src);
    src.onended = () => c.sources.delete(src);
  }
  function flush(c) { // the service stopped its answer: what is left of it is not said
    for (const s of c.sources) s.stop();
    c.sources.clear();
    c.nextAt = 0;
  }
  const wave = new Float32Array(1024);
  function meter(c) {
    c.meter.getFloatTimeDomainData(wave);
    let sq = 0;
    for (const v of wave) sq += v * v;
    const level = Math.sqrt(sq / wave.length), now = performance.now();
    if (level > 0.004) c.voicedAt = now;
    c.speaking = now - c.voicedAt < 400; // the short pauses between words are speaking too
    onLoud(c.speaking && !c.hushed ? Math.min(1, level * 5) : 0);
  }

  // ---------- webrtc: the page's side of the connection
  async function peer(c) {
    const pc = (c.pc = new RTCPeerConnection());
    pc.addTrack(c.mic.getAudioTracks()[0], c.mic);
    // the camera's place in the connection, empty until the camera is on. These services take H.264
    const h264 = (RTCRtpSender.getCapabilities?.("video")?.codecs || []).filter((x) => /h264/i.test(x.mimeType));
    if (h264.length) {
      const video = pc.addTransceiver("video", { direction: "sendonly" });
      video.setCodecPreferences?.(h264);
      c.video = video.sender;
    }
    c.player = new Audio();
    c.player.autoplay = true;
    pc.ontrack = (e) => {
      if (e.track.kind !== "audio") return;
      const stream = new MediaStream([e.track]);
      c.player.srcObject = stream;
      c.player.play().catch(() => {});
      c.ctx.createMediaStreamSource(stream).connect(c.meter);
    };
    pc.onconnectionstatechange = () => {
      if (pc.connectionState !== "failed" || c !== call) return;
      send(c, { type: "stop" });
      finish(c, "Lost the connection to the service, so Live ended.");
    };
    await pc.setLocalDescription(await pc.createOffer());
    return pc.localDescription.sdp;
  }

  // ---------- pictures: the camera (1 a second) and an added one
  function canvasOf(c) {
    if (!c.canvas) { c.canvas = document.createElement("canvas"); c.pen = c.canvas.getContext("2d"); }
    return c.canvas;
  }
  function draw(c, source, w, h) {
    const canvas = canvasOf(c), k = Math.min(1, PICTURE_MAX / Math.max(w, h));
    const cw = Math.round((w * k) / 2) * 2, ch = Math.round((h * k) / 2) * 2; // H.264 takes even sizes
    if (canvas.width !== cw || canvas.height !== ch) { canvas.width = cw; canvas.height = ch; }
    c.pen.drawImage(source, 0, 0, cw, ch);
  }
  const jpeg = (canvas) => new Promise((r) => canvas.toBlob((b) => (b ? b.arrayBuffer().then(r) : r(null)), "image/jpeg", 0.8));

  function shoot(c) { // once a second while there is something to show
    const v = c.cam?.video, added = c.added && performance.now() < c.added.until ? c.added.bitmap : null;
    if (c.added && !added) {
      c.added = null;
      if (!c.cam) { showVideo(c, false); send(c, { type: "picture", on: false }); return; }
    }
    if (added) draw(c, added, added.width, added.height);
    else if (v?.videoWidth) draw(c, v, v.videoWidth, v.videoHeight);
    else return;
    if (c.transport === "relay") jpeg(c.canvas).then((b) => b && c.cam && sendBytes(c, CAMERA_TAG, b));
  }
  function showVideo(c, on) { // webrtc: the canvas is the video that the service gets
    clearInterval(c.shots);
    c.shots = on ? setInterval(() => shoot(c), PICTURE_EVERY_MS) : 0;
    if (c.transport !== "webrtc") return;
    if (on && !c.track) c.track = canvasOf(c).captureStream(5).getVideoTracks()[0];
    c.video?.replaceTrack(on ? c.track : null);
  }
  const noVideo = (c) => (c.transport === "webrtc" && !c.video ? "This browser cannot send pictures to this service." : "");

  async function camera(on) {
    const c = call;
    if (!c?.ready || on === !!c.cam) return;
    if (!on) {
      closeCamera(c);
      if (!c.added) showVideo(c, false);
      send(c, { type: "camera", on: false });
      onEvent({ type: "camera", on: false });
      return;
    }
    let why = noVideo(c), stream = null;
    if (!why) try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 }, height: { ideal: 720 } } });
    } catch (e) {
      why = camWhy(e);
    }
    if (c !== call || c.cam) return stream?.getTracks().forEach((t) => t.stop()); // ended, or a second press
    if (why) return onEvent({ type: "camera", on: false, why });
    const video = document.createElement("video");
    Object.assign(video, { srcObject: stream, muted: true, playsInline: true });
    c.cam = { stream, video };
    stream.getVideoTracks()[0].onended = () => c === call && c.cam && camera(false); // unplugged
    await video.play().catch(() => {});
    if (c !== call || !c.cam) return;
    canvasOf(c);
    shoot(c);
    showVideo(c, true);
    send(c, { type: "camera", on: true });
    onEvent({ type: "camera", on: true });
  }
  function closeCamera(c) {
    c.cam?.stream.getTracks().forEach((t) => t.stop());
    c.cam = null;
  }

  // returns "" or why it was not sent
  async function addPicture(file) {
    const c = call;
    if (!c?.ready) return "Live is not on.";
    if (noVideo(c)) return noVideo(c);
    let bitmap;
    try {
      bitmap = await createImageBitmap(file);
    } catch {
      return "This file is not a picture that the browser can read.";
    }
    if (c !== call) return "";
    if (c.transport === "relay") {
      const one = { canvas: null };
      draw(one, bitmap, bitmap.width, bitmap.height);
      const b = await jpeg(one.canvas);
      if (b) sendBytes(c, ADDED_TAG, b);
      return "";
    }
    c.added = { bitmap, until: performance.now() + SHOW_ADDED_MS };
    shoot(c);
    showVideo(c, true);
    send(c, { type: "picture", on: true });
    return "";
  }

  // ---------- the end
  function free(c) {
    c.gone = true;
    clearInterval(c.timer);
    clearInterval(c.shots);
    flush(c);
    closeCamera(c);
    c.track?.stop();
    c.mic?.getTracks().forEach((t) => t.stop());
    c.pc?.close();
    if (c.player) c.player.srcObject = null;
    if (c.ws) { c.ws.onclose = null; c.ws.close(); }
    if (c.ctx.state !== "closed") c.ctx.close();
  }
  function finish(c, why) {
    if (c.gone) return;
    free(c);
    if (c === call) call = null;
    onLoud(0);
    onEvent({ type: "off", why });
  }
  function stop() {
    if (!call) return;
    send(call, { type: "stop" });
    finish(call, "");
  }

  return {
    start,
    stop,
    camera,
    addPicture,
    setMuted(m) { muted = m; if (call) volume(call); },
    get on() { return !!call; },
    get ready() { return !!call?.ready; },
    get speaking() { return !!call?.speaking && !call.hushed; },
  };
}
