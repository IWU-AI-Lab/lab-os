# Adjacent technologies as starting points for lab-os (research of 2026-12-15)

Technologies outside robotics and AI assistants, and the lab-os features they can start. Four helper agents searched four groups in parallel; I checked overlaps with reports 01–05 and with lab-os's code.

## Top findings

1. **Free and new for lab-os: Quest controller vibration.** WebXR `hapticActuators[0].pulse()` works in Quest Browser (search only); lab-os does not use it yet. Buzz on gripper contact, soft limits and STOP (B1).
2. **A $50 WLED light strip shows the robots' state to the whole room** (red = STOP, amber = moving). WLED v16.0.1, 19.2k stars, local JSON API (verified) (A1).
3. **Sound costs nothing:** an AI-made sound set (Stable Audio Open Small, local) and Web Audio spatial sound let each robot speak from its own place (B2, B3).
4. **Soft TPU Fin Ray fingers (ParaFlex, under $20) + `build123d-mcp` give a real "design it with the assistant" demo** — on so101-white only, because a new gripper needs a new calibration (D2).
5. **A $5–8 LD2450 radar can slow an arm when a person comes near** — an extra layer only, never a safety function (C1).
6. **Home Assistant 2026.12 has a built-in MCP server at `/api/mcp`** (verified in its source): lights, plugs and buttons with no lab-os drivers. Keep it optional and off the safety path (A3).
7. **Stable Fast 3D (about 6 GB) fits the 12 GB GPU; SAM 3D Objects (32 GB) does not**, and TRELLIS.2 fits only with tricks (D1).
8. **Skip:** event cameras, eye tracking (no Meta headset has it now), Meta's Neural Band (gated), mid-air ultrasonic haptics, DMX, drones.

## How to read this file

Each item has six parts: **What** (the technology) → **Feature** (the lab-os feature it starts) → **Cost** → **Maturity** → **Effort** → **First step**. "Verified" means that a page was opened or PyPI was checked on 2026-12-15. "Search only" means that the fact comes from search results (the links are the search results). "Speculation" is my own opinion. Reports 04 (sci-fi) and 05 (demos), and report 02 (printers, CAD), already cover the projector table, NFC stickers, Pepper's ghost, Looking Glass, a Muse EEG demo, Crazyflie swarms and the printer MCP servers. This file does not repeat them; it adds only new facts.

## A. Room signals: the room shows the robots' state

### A1. WLED light strips (red = STOP, amber = moving)

- **What:** WLED is open firmware for an ESP32 that drives addressable LED strips. The stable release is v16.0.1 (2026-07-07); v16.1.0-rc1 came out on 2026-12-14. About 19.2k stars, EUPL-1.2 (verified, https://github.com/wled/WLED/releases). It takes JSON on `POST /json/state`, and realtime colour data over UDP (DDP, E1.31, Art-Net). No cloud is necessary (search only for the API page; the docs host was blocked). The Python client `wled` is 1.1.1 (2026-10-09; verified on PyPI).
- **Feature:** a "room light" plug-in. One strip around each robot table, or one strip above the door, shows the brain's state: red after STOP, amber while an arm moves, blue during Quest teleop, green when idle, a slow pulse while the AI thinks. Visitors see the state from across the room. This fits the visitor demo in `builder-vision.md`: the people who do not wear the Quest see what happens.
- **Cost:** a ready controller (Athom ESP32 about $24–34, GLEDOPTO about $25–35, QuinLED Dig-Uno v4 from $32.49) plus a 1–2 m strip (search only: https://quinled.shop/digital/, https://computingforgeeks.com/quinled-vs-gledopto-vs-athom/). Total about $40–60.
- **Maturity:** high. WLED is one of the biggest maker firmware projects.
- **Effort:** 1–2 days. One HTTP POST per state change. Test it with the fake arm.
- **First step:** Buy one Athom or GLEDOPTO controller with a 1 m strip. Flash it from the WLED web installer. Send `curl -X POST http://<ip>/json/state -d '{"on":true,"seg":[{"col":[[255,0,0]]}]}'`.
- **Safety:** the light is a sign, not a safety function. A light that shows "idle" never means "safe to touch".
- **DMX (stage lights):** skip it. OLA (LGPL-2.1, 774 stars, no recent release; verified) and PyArtNet (GPL-3.0, v2.0 2025-11; verified) work, and an Enttec Open DMX USB costs about $70 (search only). WLED already takes Art-Net and E1.31, so lab-os can send Art-Net later if the lab gets stage lights.

### A2. E-paper signs on each robot (OpenEPaperLink)

- **What:** OpenEPaperLink (OEPL) is open firmware that turns cheap electronic shelf labels (the price tags in supermarkets) into Wi-Fi-controlled e-paper signs through one ESP32 access point. 1.9k stars, CC BY-NC-SA 4.0 (non-commercial, acceptable for a university lab) (verified, https://github.com/OpenEPaperLink/OpenEPaperLink). Local API: `POST http://<AP>/imgupload` with `mac`, `dither` and `file` (verified, https://github.com/OpenEPaperLink/OpenEPaperLink/wiki/Image-upload).
- **Feature:** a small sign on each robot and each screen. It shows the device's name, its state ("Ready", "In use by the Quest", "Borrowed: training set"), the last error and a QR code to its page. E-paper keeps its picture with no power, so the sign also tells a visitor what the robot is when lab-os is off for weeks (the builder expects "off for long periods"). For `so101-green`, the sign can show "Borrowed — do not recalibrate", which supports the hard rules.
- **Cost:** an access point (ESP32-S3 + ESP32-C6) about $39–55 ready-made (https://www.tindie.com/products/ismet/openepaperlink-ap/, https://github.com/nlimper/Mini-AP-v3; search only). Pre-flashed 2.9" tags were about $22 each and are sold out; used shelf labels are cheaper, but I found no reliable price.
- **Other options (search only):** TRMNL 7.5" e-paper board ($139; Python self-hosted servers `byos_fastapi`, `byos_django`, https://github.com/usetrmnl, verified) for one big "lab status" board; Seeed reTerminal E1001/E1002 ($79 mono / $99 colour, ESP32-S3, ESPHome; https://www.cnx-software.com/2025/09/06/reterminal-e1001-e1002-esp32-s3-monochrome-color-epaper-displays/); Waveshare 7.5" HAT ($53–57) on a spare Pi.
- **Maturity:** OEPL is mature in the Home Assistant community. Tag supply is the weak point.
- **Effort:** 2–3 days: render a PNG per device on the brain (Pillow), upload it on change.
- **First step:** Buy one access point and two pre-flashed tags. Upload a PNG with `curl -F mac=... -F file=@sign.png http://<AP>/imgupload`.

### A3. Home Assistant as an optional gateway (not on the safety path)

- **What:** Home Assistant (HA) 2026.12 (released 2026-12-02; `homeassistant` 2026.12.2 on PyPI 2026-12-10, verified). It has a built-in **MCP Server** integration: Streamable HTTP at `/api/mcp` (verified in the source: https://raw.githubusercontent.com/home-assistant/core/dev/homeassistant/components/mcp_server/http.py). It exposes only the entities that are exposed to Assist. HA talks to Zigbee, Matter/Thread, Shelly and ESPHome devices. `hass-mcp` (a separate MCP server for HA) is 0.6.3 (2026-12-04; verified on PyPI).
- **Feature:** lab-os gets lights, plugs, buttons and room sensors with no own drivers: the brain reads and sets HA entities through HA's local REST/WebSocket API. The lab's AI tools can also connect to HA's MCP server next to lab-os's MCP server. Example: "Lab Assistant, turn on the lights by the arm table" works with no lab-os code.
- **Cheap devices (search only):** IKEA BILRESA Matter-over-Thread remote with a scroll wheel, €5.99 / $6.99–9.99 (needs a Thread border router) (https://www.ikea.com/de/en/p/bilresa-remote-control-white-smart-scroll-wheel-70604172/); Shelly Plug S Gen3 about €21–24 with a local HTTP API (https://www.shelly.com/products/shelly-plug-s-gen3). `aioshelly` 14.8.1 (2026-12-11) and `python-kasa` 0.13.0 (2026-11-28) are active (verified on PyPI).
- **Cost:** $0 for HA on the lab desktop or a Pi; $7–25 per device; a Zigbee or Thread USB radio if needed (price not checked).
- **Maturity:** very high (HA is one of the biggest open-source projects).
- **Effort:** 2–4 days for the gateway. The cost is one more service to run, and the portable demo kit gets more complex. Keep it optional.
- **First step:** Run HA in a container on the lab desktop. Add one Shelly plug. Read its state from a 20-line Python script over the REST API.
- **Safety warning:** a radio button or a smart plug **never replaces the hardware power cut or the STOP buttons**. Radio can be late or lost; batteries go flat. A wireless "Pause" button can send the same request as STOP, as an extra way, never as the only way.

### A4. E-ink badges (operator badge)

- **What:** Pimoroni Badger 2350: RP2350, Wi-Fi, Bluetooth 5.2, 2.7" greyscale e-ink, MicroPython, MIT (verified, https://github.com/pimoroni/badger2350; 42 stars). About $54–75 (search only, https://www.adafruit.com/product/6464). The Badger 2040 W is discontinued (search only).
- **Feature:** an operator badge with a name, a role and a QR code that opens the hub with the operator's rights; it can show "You control: so101-white".
- **Verdict:** niche. At $55 each, badges are too expensive for visitors; printed QR codes or the NFC stickers of report 04 do the same. Skip unless the builder wants one badge for the operator.

### A5. A watch that buzzes when a robot needs a person

- **What:** two open smartwatches. **Pebble Time 2** (Core Devices): 1.5" colour e-paper touch screen, four buttons, 3–4 weeks of battery, $225 list (search only: https://www.androidcentral.com/wearables/core-devices-core-2-duo-time-2-pebble-watches-launch, https://www.androguider.com/2026/08/pebble-time-2-review-225-e-paper.html). PebbleOS is open source (Apache-2.0), and Core Devices published the hardware designs on 2025-11-24 (search only, https://byteiota.com/pebble-watch-goes-100-open-source-hardware-designs-now-public/). Watch apps reach the network through PebbleKit JS on the phone (`XMLHttpRequest`; search only, https://developer.repebble.com/guides/communication/using-pebblekit-js). **Bangle.js 2** (Espruino): nRF52840, JavaScript, apps install over Web Bluetooth, about £99.60 (search only, https://thepihut.com/products/bangle-js-2).
- **Feature:** the operator's watch buzzes when an AI task asks "Say before moving", when an arm reaches a soft limit, or when the Raspbot stops at an obstacle. A watch button sends STOP (an extra way, as in A3). The operator keeps the eyes on the robot, not on a screen.
- **Maturity:** Pebble's new SDK is active (changelog entries to 2026-08, search only). Whether PebbleKit JS reaches a local (non-internet) server was not found: test it.
- **Effort:** 3–5 days for a Bangle.js app with Web Bluetooth from a phone page, or a Pebble app with PebbleKit JS.
- **Speculation:** the cheapest first test needs no watch: the phone's own `navigator.vibrate()` on the lab-os phone page (Chrome on Android) does the same for an operator who holds a phone.
- **First step:** Add a vibration to the phone page when an AI task waits for a person. Buy a watch only if the operator wants the hands free.

## B. Feedback to the operator: touch, sound, controls

### B1. Quest controller vibration in teleop (free, 1 day) — new for lab-os

- **What:** the WebXR Gamepad API `inputSource.gamepad.hapticActuators[0].pulse(intensity, ms)`. A Quest Browser engineer wrote on the W3C list that Quest "implemented pulse and it's widely used" (search only, https://lists.w3.org/Archives/Public/public-webapps-github/2022Oct/0540.html); a 2025-12 issue asks for better WebXR haptics (https://lists.w3.org/Archives/Public/public-webapps-github/2025Dec/0216.html). lab-os does not use it yet: `grep` finds no `hapticActuators` or `pulse(` in `src/` (checked on 2026-12-15).
- **Feature:** the controller buzzes short when the gripper closes on an object (the gripper current rises), a longer pattern when a joint comes near a soft limit or the floor, and three pulses after STOP. Report 02 (section B) already found the same idea in Isaac Capture (`HapticSink`); this is the free WebXR version.
- **Cost:** $0. **Maturity:** a web standard; Quest Browser supports it (search only). **Effort:** about 1 day.
- **First step:** Call `pulse(0.5, 50)` on a button press in the XR teleop page. Test it on one Quest 3.
- **Gloves (for later):** bHaptics TactGlove DK2 $269 needs Windows and the bHaptics Player for its Python SDK (search only, https://docs.bhaptics.com/sdk/python/): poor fit. SenseGlove Nova 2 about $7,299: out of budget. DOGlove (arXiv 2502.07730, 2025) is an open-source low-cost force-feedback glove for robot teleop: a good student project of several weeks, not a quick win (search only). Mid-air ultrasonic haptics (SonicSurface, MIT): skip; it is a big build with weak feedback, and it does not work under a headset.

### B2. Spatial sound: each robot speaks from where it stands

- **What:** Web Audio `PannerNode` with `panningModel: "HRTF"` puts a sound at a 3D position (standard in Chromium, search only, https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API/Web_audio_spatialization_basics). It needs no library and works offline. I found no Quest Browser page about its HRTF quality.
- **Feature:** in the Quest, the assistant's voice comes from the robot that acts, and each robot's sounds come from its real place in the room. A visitor in the headset turns the head to the arm that speaks. On the Newline and the laptops, stereo panning does the same in a simpler way.
- **Cost:** $0. **Effort:** 1–2 days. **First step:** Make a test page with one beep at the arm's position in the XR scene.

### B3. A robot sound set made with AI (stored offline)

- **What:** Stable Audio Open Small runs on a device; free commercial use under Stability's Community License below $1M revenue (search only, https://huggingface.co/stabilityai/stable-audio-open-small). `stable-audio-tools` 0.0.20 (2026-05-20; verified on PyPI). ElevenLabs Sound Effects API: $0.12 per minute of audio (search only, https://elevenlabs.io/pricing/api). Meta's `audiocraft` has had no PyPI release since 2024-06 (verified).
- **Feature:** one consistent set of short sounds: "moving", "gripping", "done", "error", "STOP", "AI is thinking", "a person must confirm". The pages play them; each persona can have its own variant (J.A.R.V.I.S. clean tones, the Lab Assistant softer ones). Generate them once and keep the files in the repo, so they work offline.
- **Guidance:** a 2025 study (N=41) compares consequential, functional and spatial robot sound in human–robot work (search only, https://arxiv.org/html/2511.15956v2); a 2022 paper gives design principles (https://link.springer.com/article/10.1007/s12369-022-00891-0).
- **Cost:** $0–1. **Effort:** 1 day. **First step:** Generate ten candidates for "done" and "error" with Stable Audio Open Small on the lab GPU. Let the builder choose.

### B4. Physical knobs, a foot pedal and a 3D mouse on the desk

- **What:** cheap desk controls that the brain reads in Python: a MIDI controller with knobs (`mido` 1.3.3, verified on PyPI), an Elgato Stream Deck (`streamdeck` 0.10.0, 2026-08-30, MIT; verified on PyPI), a USB foot pedal (a HID keyboard), a 3Dconnexion SpaceMouse (`pyspacemouse` 2.2.0, 2026-12-14; verified on PyPI; also WebHID in Chrome, search only).
- **Feature:** one knob per joint for fine jogging of the arm; Stream Deck keys for poses ("home", "rest", "hand me the tool") with live icons; a foot pedal that starts and stops a recording while both hands teleop; the SpaceMouse moves the arm's tip in six directions through the existing inverse kinematics and soft limits. These are a new way to drive an arm, so they go through the existing safety layer and the one-controller rule.
- **Cost:** about $20 (pedal) to $150 (Stream Deck, SpaceMouse; prices search only). **Effort:** 1–3 days each.
- **First step:** Plug a MIDI knob box into the lab desktop. Print its messages with `mido`. Map one knob to the fake arm's wrist.

### B5. EMG grip: squeeze your hand, the gripper closes

- **What:** surface EMG reads the forearm muscles. MyoWare 2.0 sensor $43.50–44.95 (search only, https://www.sparkfun.com/myoware-2-muscle-sensor.html). OpenBCI Ganglion $624.99 (search only). `brainflow` 5.24.0 (2026-11-08; verified on PyPI) reads many biosensor boards. Meta's Neural Band works only as gestures through the Meta Ray-Ban Display glasses (developer preview since 2026-05; search only) — no raw EMG, gated access: not usable.
- **Feature:** in Quest teleop, the operator squeezes the hand, and the gripper closes in proportion. It is also more honest than "mind control" (report 05, F4).
- **Effort:** 2–4 days, with a threshold, smoothing and a hold. **First step:** Buy one MyoWare, read it with an ESP32 over USB serial, and plot the signal on a test page.

### B6. Eye tracking: skip

- Quest 3 and 3S have no eye tracking, and Quest Pro sales ended in 2025-01 (search only, https://www.uploadvr.com/quest-pro-officially-discontinued/). Vision Pro gives gaze to WebXR only at the moment of a pinch (search only). Pupil Labs Neon costs from €5,515 (academic). WebGazer.js is no longer maintained (README note 2026-02-24). **Use instead:** a head ray or a controller ray plus a voice command ("pick that up"). Report 01 lists "Point and move there in the headset".

## C. Sensing: the brain knows more about the room

### C1. mmWave radar zones beside each arm (LD2450)

- **What:** the HLK-LD2450 is a 24 GHz radar module. It tracks up to 3 people with X/Y in mm and speed, over a UART at 256000 baud. It costs about $5–8 (a 10-pack is about $79; search only). ESPHome has an LD2450 component with zones (search only, https://esphome.io/components/sensor/ld2450/). Python support is small: the Arduino library RBEGamer/HLK-LD2450 (39 stars, MIT, verified) documents the frame; a pyserial parser is about 50 lines. Aqara FP2 (about $55–110) needs a cloud app for setup: poor fit for offline use (search only).
- **Feature:** one LD2450 on a USB-UART adapter beside each arm table. When a person is inside a polygon zone near the arm, the brain lowers that arm's speed cap and the Monitor shows the person as a dot. A second use: "a person entered the lab" wakes the assistant's greeting, or turns on the room light (A1).
- **Safety warning:** this is an extra layer, never a safety function. The radar can miss a person who stands still, and it is not a certified device. The existing STOP, speed caps and the rule "the builder present when it moves" stay. Report 05 (P1, "The arm stops for your hand") uses the camera; the radar sees people outside the camera's view.
- **Cost:** about $12 per arm with a USB-UART adapter. **Maturity:** the hardware is common in Home Assistant setups; the Python side is DIY. **Effort:** 3–5 days.
- **First step:** Read one LD2450 with pyserial. Plot the targets on a test page. Mark one zone.

### C2. Raspberry Pi AI Camera on the Raspbot (detection on the car)

- **What:** the Raspberry Pi AI Camera (Sony IMX500) runs a detection network on the sensor itself. Launch price $70; SparkFun lists $90.15 now (search only, https://www.sparkfun.com/catalog/product/view/id/7712). It works through picamera2/rpicam; production is promised until at least January 2028 (search only). The AI HAT+ 2 (Hailo-10H, 8 GB, can run small LLMs) launched at $130 in 2026-01; some sources say $200 now (search only).
- **Feature:** the Raspbot finds people and objects on board and sends only the boxes to the brain. Today `find_object` runs on the brain. With on-board detection, the "drive to the object" task keeps working when the Wi-Fi is weak or the desktop GPU is busy, which supports "The Raspbot works alone" (report 01) and the portable demo.
- **Effort:** low; the examples are mature (search only). **First step:** Buy one AI Camera. Run `rpicam-hello` with the IMX500 object-detection post-process file on raspbot1 (keep a copy of each changed file, as `AGENTS.md` says).

### C3. A phone scan of the lab as the device map

- **What:** phone apps make Gaussian splats or meshes of a room: Scaniverse (free, PLY/SPZ export), KIRI Engine (splat plus mesh, paid for splats), Polycam Pro (search only). Open viewers that lab-os can vendor for offline use: Spark (three.js, MIT, 4.1k stars, v2.4.0; verified, https://github.com/sparkjsdev/spark), SuperSplat (MIT, 10.8k stars; verified), Brush (Apache-2.0, 5.5k stars, no CUDA; verified). lab-os already vendors three.js.
- **New angle (report 05 F2 already has "walk into the scan"):** scan the lab once, then click where each robot, camera and screen stands. The brain saves the positions in the place configuration. The System Map and the Quest then show the devices in their real places, and spatial sound (B2) and the radar zones (C1) use the same coordinates. This matches "a room model must distinguish earlier observations from what a camera can see now" (`builder-vision.md`): the scan is the earlier observation.
- **Second angle:** photograph a part and get a 3D model: see D1. Meta's SAM 3D Objects (7.8k stars, SAM License) needs at least 32 GB of GPU memory (verified, https://github.com/facebookresearch/sam-3d-objects/blob/main/doc/setup.md): it does not fit the lab's 12 GB GPU.
- **Cost:** $0. **Effort:** 2–4 days for the map. **First step:** Scan the lab with Scaniverse. Open the PLY in a vendored Spark test page.

### C4. UWB positions for the Raspbot and people (later)

- **What:** ultra-wideband radios measure distance to about 10–30 cm. Qorvo DWM3001CDK about $29.50 each (search only, https://rfmw.com/products/detail/dwm3001cdk-qorvo/692466/; one distributor shows a 37-week lead time). DIY setups use 3 anchors and 1 tag with least-squares trilateration in Python; antenna-delay calibration takes time (search only). Android 16 has a `RangingManager` for UWB, Bluetooth Channel Sounding and Wi-Fi RTT; Android 17 adds UWB DL-TDoA, so a phone can find its own place from fixed anchors (verified, https://developer.android.com/develop/connectivity/ranging). The Quest 3 has no UWB.
- **Feature:** the System Map shows the Raspbot and a person's tag as live dots. The Raspbot gets a real position for "drive to the arm table" (report 05 F3), which its wheels cannot give (no encoders, `ideas.md`).
- **Cost:** about $120 for 4 boards. **Effort:** 2–3 weeks (firmware and calibration). **First step:** Buy 4 DWM3001CDK and run Qorvo's two-way ranging demo into Python over USB serial.

### C5. Thermal camera, event camera, depth: mostly skip

- **Thermal:** a Topdon TC001 (256×192, UVC on Linux, about $199; search only) with PyThermalCamera (Apache-2.0, 333 stars; verified) shows hot spots. But the Diagnostics page already shows the SO-101 servos' own temperatures (quick job 135, `ideas.md`). Use thermal only as a "thermal vision" demo in the Quest; low priority.
- **Event camera:** the Prophesee GenX320 kit for Pi 5 has no public price (a quote form); the OpenMV GenX320 module is $400 (search only). OpenEB (318 stars; verified) lists only EVK3/EVK4. lab-os has no actuator fast enough to need it. Skip.
- **Depth:** for a wrist or workspace depth camera, the Orbbec Gemini 335 ($264) now has better value than the OAK-D Lite ($169 → $269 from 2026-07-09, https://shop.luxonis.com/pages/pricing-change-oak-lite-oak-1) (search only). Intel spun RealSense out in 2025-07; librealsense moved to github.com/realsenseai (verified). A VL53L8CX 8×8 time-of-flight sensor ($24.95, Pololu; search only) can tell "something is in the gripper zone" on a Pi.

## D. Making and new bodies

### D1. Photo to 3D model on the lab GPU (Stable Fast 3D first)

- **What:** single-image-to-3D models that fit 12 GB (all verified on the GitHub pages unless marked):
  - **Stable Fast 3D** (Stability AI, 2.0k stars): about 6 GB, fast (https://github.com/Stability-AI/stable-fast-3d). Stability Community License (free below $1M revenue; license text not opened).
  - **SPAR3D**: 10.5 GB, about 7 GB with `SPAR3D_LOW_VRAM=1` (https://github.com/Stability-AI/stable-point-aware-3d).
  - **TRELLIS.2** (Microsoft, MIT): the README asks for 24 GB (https://github.com/microsoft/TRELLIS.2). One user ran it on an RTX 3060 12 GB through ComfyUI, 10.6 GB peak, about 5.5 minutes per object (search only).
  - **Hunyuan3D 2.1**: shape about 10 GB, texture about 21 GB (https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1). Its license excludes the EU, the UK and South Korea (search only). Versions 2.5–3.1 are hosted only (search only).
- **Feature:** "Lab Assistant, make a 3D model of this." The arm's camera or a phone takes a photo; the brain removes the background and runs Stable Fast 3D; the GLB file appears in the hub's 3D view and in the Quest; an STL goes to the printer tools of report 02. It is the "create something real" moment in `builder-vision.md`, with no CAD skills.
- **Cost:** $0. **Effort:** 2–4 days. **Risk:** GPU memory: run it as a separate process, never while a policy or a VLA runs on the GPU.
- **First step:** Run Stable Fast 3D in its own uv environment on one photo of the blue cube. Open the GLB in the hub's three.js view.
- **For precise parts:** OpenScan Mini (open hardware, Raspberry Pi, about 9 cm scan volume, kit €112–232; search only) scans small parts better than one photo.

### D2. Soft TPU fingers for so101-white, designed with the assistant

- **What:** Fin Ray fingers bend around an object, so the grip is gentler and more forgiving. **ParaFlex** (Apache-2.0, 54 stars, alpha, 2026): a parallel jaw with TPU 95A Fin Ray fingers on the stock STS3215 servo, 5.9–8.8 N, 50 mm stroke, parts under $20 (verified, https://github.com/FrederikHasecke/paraflex-gripper). Simpler: the SO-ARM101 repo's optional TPU 95A jaw, and B.L.U.S.H (TPU fingers on stubs of the stock jaw; it says the calibration stays valid; search only). I found no open-source pneumatic gripper for LeRobot arms.
- **New fact for text-to-CAD (report 02 E has build123d-mcp):** `build123d-mcp` 0.3.92 (2026-12-11, verified on PyPI) measures parts, checks printability and fit, and exports STEP/STL. The project says that on CADGenBench (2026-06) one model scored 0.360 without the server and 0.457 with it (its own claim; search only). Papers agree that Python CAD code (CadQuery, build123d) works best for LLMs (arXiv 2605.18430, 2505.06507; search only). Zoo's Design Studio is MIT, but its 3D view streams from Zoo's hosted engine (verified, https://github.com/KittyCAD/modeling-app): not offline.
- **Feature:** softer fingers for visitor demos (a soft grip drops less and pinches less). Then the full loop: "Design a finger for this cup." The assistant measures the cup (photo or D1 model), writes build123d code, checks it, and a person presses Print. The visitor sees the printed finger on the arm.
- **Rules:** a new gripper needs a new calibration, and policies trained with the stock gripper do not transfer. Use it **only on so101-white**, never on the green arms (their calibration is read-only).
- **Cost:** under $20 in TPU and screws. **Effort:** one print and one calibration; 1–2 days to connect build123d-mcp. **First step:** Print one TPU Fin Ray finger pair. Fit it on so101-white. Test the blue-cube pick.

### D3. ESP32 table robots tracked by a camera (a cheap swarm)

- **What:** small ESP32 robots with ArUco tags on top, tracked by one camera above the table. Examples: kavin-jain/swarm-intelligence (phone as the overhead camera), Swarm-Autobots (MIT, ESP-NOW) (search only; no bill of materials checked). Parts about $15–25 per robot (speculation).
- **Feature:** report 04 §14 proposes a table swarm. This item adds the cheap path: the brain gets a "table bots" plug-in, and the assistant moves them by name ("put the red bot next to the arm"). They are slow and light, so they are safe near visitors.
- **Do not buy:** Sphero BOLT+ ($199 each, alpha Python library `sphero-unsw` 0.1.13; verified on PyPI), Anki Vector/Cozmo (cloud or frozen), DJI Tello (discontinued; search only).
- **Effort:** 1–2 weeks (firmware, tracking). **First step:** Build one robot. Track its tag with the existing ArUco code (if any) or OpenCV.

### D4. Other making tools (short)

- **Pen plotter:** AxiDraw's Python API has direct XY control; GPL-2.0, 468 stars (verified, https://github.com/evil-mad/axidraw); MiniKit about $325–375 (old price, search only). A safe demo: "J.A.R.V.I.S., draw the plan." Report 05 F1 has "the arm draws it"; a plotter is the safe, precise version.
- **Laser cutter:** LightBurn_MCP (MIT, 0 stars; verified) reads projects and changes cut settings through LightBurn 2.2's local API and cannot start a job, by design. Use it only if the lab has a laser; a person always starts the cut.
- **Drone:** a Crazyflie 2.1+ ($240) with a Crazyradio and a Flow deck is about $350–400 (search only); `cflib` 0.1.34 (2026-09-30, GPL-3.0; verified on PyPI). `SAFETY.md` excludes drones from AI, voice and visitor control. Skip for now.

## Searched and skipped

- **DMX stage lights:** WLED covers it (A1).
- **Event cameras, mid-air ultrasonic haptics, eye tracking, Meta Neural Band, SenseGlove, Pupil Labs:** too expensive, gated or with no clear use (B1, B6, C5).
- **Hunyuan3D 3.x open weights, a low-memory SAM 3D Objects, a CadQuery or GRBL MCP server, an open pneumatic gripper for SO-101:** not found.
- **Prices with no source found:** Prophesee GenX320 Pi kit, Seeed MR60BHA2, used shelf-label tags, a 2026 AxiDraw price.
- **Quest Browser support for Web MIDI, WebHID and HRTF quality:** no document found. Read the desk controls on the brain (B4), not in the Quest.

## Ranked top 10

The order is my judgment (speculation): value for the visitor demo and for daily use first, then cost and effort. All ten work offline.

| # | Item | Cost | Effort | Why this place |
|---|---|---|---|---|
| 1 | Quest controller vibration in teleop (B1) | $0 | 1 day | The visitor in the headset feels contact and limits. No hardware. |
| 2 | WLED room light shows the robots' state (A1) | ~$50 | 1–2 days | Everyone in the room sees STOP, moving and idle. |
| 3 | AI-made robot sound set, stored offline (B3) | $0 | 1 day | One consistent sound per event, per persona. |
| 4 | Spatial voice: the robot that acts speaks from its place (B2) | $0 | 1–2 days | Makes several robots and personas easy to follow in the Quest. |
| 5 | Soft TPU fingers + "design a finger" loop on so101-white (D2) | <$20 | 2–3 days + one calibration | Safer grip for visitors, and a real "created with the assistant" result. |
| 6 | mmWave radar zones beside each arm (C1) | ~$12 per arm | 3–5 days | An extra slow-down when a person is near, and "someone came in". |
| 7 | Desk knobs, foot pedal, Stream Deck, SpaceMouse (B4) | $20–150 | 1–3 days each | Fine jogging and hands-free recording on the desk. |
| 8 | E-paper sign on each robot (A2) | ~$50 + tags | 2–3 days | Names, state and QR codes that stay when lab-os is off. |
| 9 | Phone scan of the lab as the device map (C3) | $0 | 2–4 days | Real device places for the System Map, the Quest, sound and radar zones. |
| 10 | Photo to 3D model with Stable Fast 3D (D1) | $0 | 2–4 days | "Make a model of this" in one step; shares the GPU, so run it alone. |

Next after the 10: the Raspberry Pi AI Camera on the Raspbot (C2), Home Assistant as a gateway (A3), the EMG grip (B5), the ESP32 table robots (D3), the watch (A5), UWB (C4).

## Method note

- Four helper agents searched four groups (room signals, sensing, operator interfaces, making) with many searches each. I merged their results, removed what reports 01–05 already have, and checked lab-os's code with `grep` (no haptics, no spatial sound; servo temperatures already on the Diagnostics page).
- This cloud session could not open most shop pages and `gh api` could not read other repositories (the network allowlist and the GitHub scope block them). PyPI and many github.com pages were reachable, so star counts come from the opened GitHub pages. Thus most facts here are "search only": they come from search results with links, not from an opened page. A fact marked "verified" was checked on PyPI or an opened page.
- All prices are search results from about 2026-11 to 2026-12. Check them on the shop page before a purchase.
- Hosts that must be allowed to verify the prices: the shops (thepihut.com, shop.pimoroni.com, bhaptics.com, shop.openbci.com, store.bitcraze.io), home-assistant.io, kno.wled.ge, huggingface.co.
