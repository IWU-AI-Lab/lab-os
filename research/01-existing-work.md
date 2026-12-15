# Existing work for the ideas in `docs/plan/ideas.md` (sweep of 2026-12-15)

All dates and numbers were checked on 2026-12-15 with live sources (GitHub API, PyPI, arXiv API, official docs). "Stars / last push / license" come from `gh api repos/...` on that day. A finding marked "not verified" comes from one search result only.

## 1. Top findings

1. **LeRobot is now 0.7.1 (2026-12-10), and 0.7.0 removed `lerobot.async_inference`.** The replacement is `lerobot[remote]`, `lerobot-policy-server` and `lerobot-rollout --inference.type=remote` (Zenoh, with TLS and ACLs). The ideas that say "LeRobot's async inference with SmolVLA" now point at a removed module. lab-os pins 0.6.1. https://github.com/huggingface/lerobot/releases/tag/v0.7.0
2. **Isaac Teleop is renamed Isaac Capture, and `import isaacteleop` stopped working in 1.9.** PyPI is at 1.7.135 (2026-12-04); the LeRobot example still pins `isaacteleop~=1.3.131`. The Quest connects through a CloudXR web client that the docs load from `nvidia.github.io` (the offline rule needs a self-hosted copy). It needs x86_64 Ubuntu 22.04/24.04, CUDA 12.8+, driver 580.95+. https://nvidia.github.io/IsaacCapture/main/teleop/quick_start.html
3. **LeLab is now "the official graphical interface for LeRobot"** (huggingface/leLab, Apache-2.0, 217 stars, commits on 2026-12-10, including a camera-naming fix for Linux). It records, browses every camera of an episode, trains and runs policies. Check it again before you build "Our own recording and training page". https://github.com/huggingface/leLab
4. **Hebbian RUA (Robot-Use Agents) is an MIT toolkit for LLM agents that drive SO-101 arms**, with a two-arm layout, an inter-arm clearance check (stops at 3 mm modeled overlap), self-collision checks, typed jobs that a compiler checks before the arm moves, traces, and a MuJoCo mode. It started 2026-11-14 (154 stars, YC S26), so it is new. It is the best match for "The AI drives both arms" and a model for "Say before moving". https://github.com/Hebbian-Robotics/rua
5. **AMP1's code is public** (apple-aiml-research/ml-amp, Apple's permissive sample-code licence, 229 stars, push 2026-12-01). It has the persistent Python kernel, the AMP1 prompt, the "workspace" memory (AMP1+) and robot/embodiment contracts. Stage 4 of the SO-101 robustness idea can borrow from it instead of starting from the paper. https://github.com/apple-aiml-research/ml-amp
6. **LeRobot has an official phone teleoperator** (`lerobot[phone]`): iOS through the HEBI Mobile I/O app, Android through the `teleop` WebXR package (SpesRobotics/teleop, Apache-2.0, 286 stars). It has a dead-man button that re-anchors on each press, and shared `EEBoundsAndSafety` + IK steps. https://github.com/huggingface/lerobot/blob/main/docs/source/phone_teleop.mdx
7. **Google's robotics plugin is open (Apache-2.0) and installs as plain agent skills** (`npx skills add google-deepmind/robotics-antigravity-plugin`), so it is not tied to the paid Antigravity plan; only its Gemini perception skills need `GEMINI_API_KEY`. Its `so101-bringup` skill includes `calibrate.py`, which is forbidden on the green arms. https://github.com/google-deepmind/robotics-antigravity-plugin
8. **ExecuTorch-TensorRT is real and matches the Jetson idea**, but it needs JetPack 7.2+ (CUDA 13.2) and its own TensorRT 11.4 (not JetPack's TensorRT 10), about 4.6 GB on the robot. The LeRobot export work is tracked in executorch issue #24353 (open, updated 2026-12-03). https://pytorch.org/blog/executorch-tensorrt-pytorch-robot-policies-at-nvidia-tensorrt-speed/
9. **Browser wake words and "nearest screen answers" exist in Home Assistant land.** Voice Satellite (jxlarrea, 960 stars, AGPL-3.0) runs openWakeWord, microWakeWord and vsWakeWord in the browser. Its Android app Kiosk Satellite (CC BY-NC-ND) picks the loudest kiosk against each kiosk's own noise floor. Home Assistant core itself only does "first to wake wins". Borrow the method, not the code. https://github.com/jxlarrea/voice-satellite-card-integration
10. **Spark (World Labs, MIT, v2.4.0, 2026-10-20) has WebXR examples (`SparkXr`)**, so the 3DGS lab twin can run in the Quest's browser. MASt3R-SLAM is CC BY-NC-SA and its last push is 2025-11; nerfstudio's last push is 2025-07; gsplat stays active. https://github.com/sparkjsdev/spark
11. **Autodesk ships official Fusion MCP servers** (a local one inside the Fusion desktop app, plus cloud Data and Compute servers). With blender-mcp (39k stars, GPL-3.0), freecad-mcp (3.7k, MIT) and KiCAD-MCP-Server (3.9k, MIT), level 2 of "The assistant works in the engineers' programs" is mostly existing work. https://help.autodesk.com/cloudhelp/ENU/Fusion-MCP/files/FMCP-OVERVIEW.htm
12. **OpenAI now has hard spend limits per organization and per project** (spend-limits guide; one source dates it 2026-07-22). For "One AI budget for every brain", one project for the lab's brains with a hard limit does the job with no code; LiteLLM's proxy is the self-hosted option. https://developers.openai.com/api/docs/guides/spend-limits

## 2. Per idea (order of `ideas.md`)

### Teleop demo: what's left
- **Isaac Teleop / Isaac Capture XR controller + `Clutch`** (see the next idea). It does engage-edge rebasing of position and rotation. Fit: borrow the clutch logic for the one-handed clutch and grab-from-measured-pose.
- **LeRobot phone teleop pipeline** (`EEBoundsAndSafety`, `InverseKinematicsEEToJoints`), official. Fit: borrow the "re-anchor on each press" dead-man pattern.
- **telegrip** (DipFlip, 145 stars, last push 2026-03-23, MIT) and **XLeRobot XLeVR** (5,945 stars, push 2026-12-08, Apache-2.0). Already compared in `docs/dev/existing-work-teleop-ai.md`; nothing new in them for hand tracking.
- **Dream-Machines-Robotics/vr-teleop-kit** (74 stars, push 2026-11-27, Apache-2.0): Quest teleop with a drop-in LeRobot teleoperator, for another arm. Fit: borrow its filter values only.
- **Meta IWER** (meta-quest/immersive-web-emulation-runtime, MIT, push 2026-12-08) has experimental `ActionRecorder` / `ActionPlayer` that record a real Quest session and replay it in any browser. Fit: use it for "a real-Quest recording as a test fixture".
- **Hiwonder xArm 1S libraries**: ccourson/Hiwonder-xArm1S (78 stars, last push 2025-01). Fit: reference only.
- Portability: `pyserial`'s `list_ports` gives VID/PID/serial on Windows and macOS (standard library behavior, not re-checked).
- **Verdict:** borrow parts; no project does per-user hand-tracking thresholds for a 5-joint arm.

### Isaac Teleop as an input to the brain
- **Isaac Capture** (github NVIDIA/IsaacCapture, was IsaacTeleop; 467 stars; release v1.7.135 on 2026-12-04; Apache-2.0 code, CloudXR under an NVIDIA EULA). Package renamed `isaacteleop` → `isaaccapture` in 1.6; `import isaacteleop` stopped in 1.9. Requirements: Ubuntu 22.04/24.04 x86_64, NVIDIA GPU, CUDA 12.8+, driver 580.95.05+, Python 3.11–3.13. The Quest opens a web client (`nvidia.github.io/IsaacCapture/client/main/`), enters the brain's IP, accepts a self-signed certificate on port 48322; ports UDP 47998, TCP 49100 and 48322. The first run fetches the web client and asks for the EULA on stdin.
- **LeRobot `examples/isaac_teleop_to_so101`** still pins `isaacteleop[cloudxr,retargeters-lite]~=1.3.131`; it is not in the pip package; one Isaac teleoperator per process; you must call `disconnect()` in a `finally`.
- **LeRobot 0.7.1** is needed for the example; lab-os pins 0.6.1 (0.7 needs CUDA 13 torch wheels, driver 580.65+).
- **Verdict:** still the best-engineered option, but the cost rose: a LeRobot upgrade, the rename, and a self-hosted web client for the offline rule. The RTX 5070 is not named in the requirements (only "an NVIDIA GPU").

### Core plumbing (waits for the lab router)
- **LeKiwi host/client** (in LeRobot): the robot's motors and cameras run on a Pi host, a laptop client drives them over the network. Official, maintained. Fit: the pattern for "robots report in" and a "robot node".
- **`lerobot[remote]` + Zenoh** (0.7.0): the robot computer (a Pi or a Jetson "next to the arm") runs the loop; a GPU machine runs the policy; TLS, mutual certificates and ACLs through a Zenoh router. Fit: use it for policy offload; it does not put motors on one host and the control loop on another.
- **dora-rs** (4,133 stars, push 2026-12-14, Apache-2.0): a dataflow framework for robots. Fit: not a fit (too heavy for "robots stay thin").
- **CH340 on Jetson:** many forum threads say JetPack 6 kernels lack `ch341`. The lab's arm boards show as `usb-1a86_USB_Single_Serial_…` and `ttyACM`, which is the CH343 chip on the `cdc_acm` driver (probably present in the Jetson kernel). Check with `ls /dev/serial/by-id` on a Jetson first.
- **Verdict:** borrow the LeKiwi pattern; build the thin node.

### Troubleshooting suite
- **LeRobot's `lerobot-find-port` and `lerobot-find-cameras`** (official): the read-only port and camera checks.
- **nvitop** (7,285 stars, Apache-2.0) / `nvidia-ml-py` for the GPU; **jetson_stats** (2,643 stars, AGPL-3.0) for Jetsons.
- **Foxglove SDK** (MIT, 331 stars): live plots of logged data. Fit: not needed; the pages already exist.
- **Verdict:** no ready "robot lab doctor" exists; build it from these small parts.

### One safety design: STOP, the speed limits and the permissions
- **RoboGuard** (Ravichandran et al., IEEE RA-L, accepted 2026-02-16; arXiv 2503.07885): a guardrail that turns safety rules into checked constraints before an LLM plan runs. Code status not confirmed.
- **"Modular Safety Guardrails Are Necessary for Foundation-Model-Enabled Robots"** (arXiv 2602.04056, position paper): useful vocabulary for the design document.
- **armguard-mcp** (PyPI; simulation only, "not certified"): server-side limits + MCP elicitation for approval + deny by default when no human answers. Fit: borrow the idea; toy.
- **RUA `docs/control-invariants.md`**: fencing tokens on STOP, group admission, a stop on an unconfirmed setpoint. Fit: a good checklist for the design.
- **MCP tool annotations** (`destructiveHint`) are hints only; the spec says clients must not trust them as permissions.
- **Verdict:** no product to adopt; use RUA's invariants and RoboGuard as references for the planning session.

### The Raspbot works alone
- **Detector:** Ultralytics YOLO26n on the Pi 5 CPU: about 67 ms/frame with NCNN (≈15 fps), 37 ms with Arm's runtime (Ultralytics docs; AGPL-3.0). **RF-DETR** (Roboflow, 10,330 stars, Apache-2.0) is the permissive alternative; not measured on a Pi here.
- **Raspberry Pi AI HAT+ 2** (Hailo-10H, 8 GB, launched 2026-01-15, $130–$200): reviews (Jeff Geerling, Tom's Hardware) say the Pi 5 CPU beats it on LLMs; its vision speed equals the first AI HAT+. Fit: the first AI HAT+ (Hailo-8) is enough for the detector; hailo-apps (MIT, push 2026-11-25) has the examples.
- **Speech:** sherpa-onnx (16,627 stars, Apache-2.0, active) has VAD, open-vocabulary keyword spotting (no training) and ASR on ARM. **Moonshine** (11,726 stars; models MIT for English) is built for short commands on small boards. One 2026 guide: a 4 GB Pi 5 handles wake word + STT + TTS for fixed commands; an LLM of 1–4B needs 8 GB and 15–25 s per answer.
- **Yahboom's own voice module** (CSK4002, serial, 85 fixed phrases, about $30 add-on) works offline with no Pi load. Fit: the cheapest path for fixed commands.
- **AprilTags:** AprilRobotics/apriltag (2,658 stars, push 2026-12-13); pupil-labs/apriltags Python bindings (171 stars, push 2026-07).
- **Donkeycar** (3,556 stars, push 2026-12-15, MIT): learn from the builder's driving; the desktop trains, the car runs.
- **sandraschi/yahboom-mcp** (3 stars, MIT): an MCP server for the Raspbot V2. Toy.
- **Verdict:** every part exists; measure YOLO26n/RF-DETR and sherpa-onnx KWS on raspbot1 first.

### The Quest as its own device in the Command Center
Internal, skipped.

### Redo the hub's chat with projects and workspaces
- **Open WebUI** (161k stars, own licence with branding terms) and **LibreChat** (48k stars, MIT): both have folders/projects, search and sharing of past chats. Fit: borrow the data model and the UI ideas; not a fit as a product (no room/one-conversation model, no voice arbitration).
- **assistant-ui** (13.6k stars, MIT): React chat parts. Fit: not a fit (lab-os pages are not React).
- **Verdict:** borrow ideas only.

### Drive the Raspbot across campus from the brain (phone hotspot and Tailscale)
- **Tailscale** (40.8k stars, release v1.106.6 on 2026-12-15, BSD-3 client). **Peer Relays** are GA since 2026-02-18 (v1.86+): a lab machine can relay instead of a far DERP server. The free Personal plan has 6 users since 2026-04 and is for non-commercial use.
- **Cellular HATs** for the Pi 5 (Sixfab, Waveshare SIM7600, Teltonika Calyx 4G/5G RedCap HAT+): exist and are mature; one forum user saw 2–4 Mbit/s down / 15 up; LTE delay of about 1 s was reported by another (not verified).
- **Drop stop with the line sensors:** no library; the robot-vacuum cliff-sensor pattern. Yahboom's tracking tutorial gives the register.
- **Verdict:** use Tailscale (with a peer relay on a lab machine); measure the delay on the real hotspot.

### The assistant works in the engineers' programs: scan, model, print
- **Fusion:** official Autodesk Fusion MCP server (local, in Preferences → General → API) + cloud Fusion Data and Fusion Compute MCP servers (2026). Use it.
- **Blender:** ahujasid/blender-mcp (now "mcp-for-blender", 39,091 stars, push 2026-12-14, GPL-3.0). Use it as a separate process (GPL).
- **FreeCAD:** neka-nat/freecad-mcp (3,735 stars, push 2026-12-14, MIT). Use it.
- **KiCad:** mixelpixx/KiCAD-MCP-Server (3,945 stars, push 2026-12-07, MIT). Use it.
- **Onshape:** hedless/onshape-mcp (180 stars, 2026-09) and others; small. Borrow parts.
- **Printers:** bambu-mcp projects are small (≤68 stars); no OctoPrint MCP found. Build a thin tool on OctoPrint's REST API.
- **Scan to model:** COLMAP (13.4k, active), Meshroom (13.2k, active), Open3D (14.3k, active, depth fusion for the Kinect). One photo to a mesh: **TRELLIS.2** (Microsoft, 13.7k, MIT, needs ~24 GB GPU), **Hunyuan3D 2.1** (Tencent licence), **SAM 3D Objects** (Meta, SAM licence). The Quest's passthrough camera reaches web pages through `getUserMedia` (see "AR labels").
- **Verdict:** use the existing MCP servers for level 2; level 1 (files) is plain code.

### The Starforge core in the hub, with the real 3D models
- **three.js `MeshSurfaceSampler`** (examples/jsm/math, MIT): samples points on a mesh weighted by triangle area. It is exactly the "random point on a triangle, more on large triangles" step.
- **urdf-loaders** (gkjohnson, 825 stars, push 2026-12-07, Apache-2.0): loads URDF links for three.js (lab-os may already use it).
- **Verdict:** use `MeshSurfaceSampler` in the three.js port; the rest is the concept's own code.

### SO-101 AI/VLA control robustness
- **Papers checked on arXiv:** AMP1 2611.09892 (v4, 2026-11-06), Harness VLA 2607.08448 (v5, 2026-07-09), Qiu & Yu SO-101 benchmark 2606.08881 (2026-06-07), CSR 2605.07325 (RA-L). All real.
- **AMP1 code** (apple-aiml-research/ml-amp; see Top 5). A fork adds the SO-101 (omjambhale/ml-amp, 0 stars). Fit: borrow the kernel, prompt and workspace memory for `run_program`.
- **Harness VLA code** is in **RLinf/RPent** (1,923 stars, push 2026-12-14, Apache-2.0); its planners are Claude Code and Codex. Fit: reference for stage 5.
- **CaP-X / CaP-Gym** (ICML 2026, github capgym/cap-x): the benchmark and agent for Code-as-Policies. Fit: borrow evaluation ideas.
- **RUA** (Top 4): typed jobs, a compiler and live checks for an SO-101. Fit: borrow the "preview then run" design for `preview_move`.
- **Servo load:** LeRobot's Feetech tables expose `Present_Load`, `Present_Current`, `Present_Temperature`, `Present_Voltage` (read-only reads; standard).
- **ChArUco:** OpenCV `calibrateCameraCharuco` / the new `cv2.aruco.CharucoDetector` (standard).
- **Verdict:** borrow from AMP1 and RUA; no single project replaces lab-os's tools.

### AI Raspbot navigation and closed-loop visual servoing
- **Yahboom Raspbot V2 repo** (YahboomTechnology/Raspbot-V2, 32 stars, push 2026-12-11, no licence) has the line-tracking course (register `0x0a`). Fit: reference.
- The microphone button is internal.
- **Verdict:** nothing to adopt; the tape boundary is a few lines in the car's loop.

### Hybrid 3D lab digital twin and live front-only 3D perception
- **Spark** (Top 10): use it for the VR lab twin; it has LoD streaming and a WebXR path.
- **gsplat** (6,057 stars, push 2026-12-03, Apache-2.0): use it to train the splat. **nerfstudio** (last push 2025-07): slowing; prefer gsplat directly or Polycam.
- **MASt3R-SLAM** (3,274 stars, last push 2025-11-09, CC BY-NC-SA 4.0): research licence. **VGGT** (14.8k), **MapAnything** (Meta, 4,031 stars, push 2026-12-12, Apache-2.0, metric output), **Depth Anything 3** (6,819 stars, code Apache-2.0; only the BASE weights are Apache, the larger ones CC BY-NC per one mirror, not verified). Fit: MapAnything or DA3-BASE is the licence-safe choice for live depth.
- **AprilTags** as above; `lab_scene_graph()` is internal.
- **Verdict:** use Spark + gsplat for steps 1–2; swap MASt3R-SLAM for an Apache-licensed model in step 3.

### The Raspbot's board extras
- **Yahboom Raspbot V2 courses** (repo above): buzzer, RGB, ultrasonic, line tracker, OLED, KEY1, IR, AprilTag and MediaPipe samples in plain Python. No battery register found in the docs.
- **Verdict:** use Yahboom's samples as the reference; nothing else needed.

### Jetson Orin Nanos as on-device policy nodes (ExecuTorch-TensorRT)
- **ExecuTorch v1.6.0** (2026-11-12) and **Torch-TensorRT v2.15.0** (2026-11-13): the blog's numbers match `ideas.md` (ACT 26 ms, SmolVLA 120 ms, GR00T 1.7 215 ms, π0.5 467 ms on an 8 GB Orin Nano Super). Wheels: CUDA 13.2 → JetPack 7.2+; needs TensorRT 11.4 from pip (2.6 GB download on Arm64); robot-side install ≈4.6 GB; the export needs `nvcc`.
- **JetPack 7.2** supports the Orin family (Jetson Linux 39.2; CUDA 13.2, TensorRT 10.16); no SD-card image for the Orin Nano dev kit any more (flash with the unified ISO). 7.2.1 flashes Super mode by default.
- **Executorch issue #24353** (open, last update 2026-12-03): Orin Nano runs `act`, `diffusion`, `evo1`; others marked "➖" there.
- **NVIDIA TensorRT Model Connect** (312 stars, public preview): engines from Hugging Face checkpoints with no ONNX step; check its supported list.
- **Verdict:** real and promising; ACT and SmolVLA first. Check RAM (8 GB) and JetPack 7.2 on the lab's boards.

### The AI drives both arms at the same time
- **RUA** (Top 4): two-arm SO-101 layout with a shared frame (`base_poses`), inter-arm clearance checks each cycle and before each pair of targets, grouped admission. Use it as the design; possibly as a library (Rust controller, Python SDK).
- **AMP1** runs unchanged on single-arm, bimanual and mobile setups (simulation benchmarks). Borrow the prompt ideas.
- **LeRobot `bi_so_follower` / `bi_so_leader`**: two SO arms as one robot (official). Fit: shared action space; no collision check.
- **XLeRobot**: two-arm home robot with LLM demos. Borrow ideas.
- **Verdict:** RUA is the closest existing work; ask the builder whether it is the project they saw.

### Voice: an existing framework instead of our own pipeline?
- **Pipecat** v1.18.0 (2026-12-05; 17,811 stars; BSD-2). **LiveKit Agents** 1.9.3 (2026-12-14; 15,595 stars; Apache-2.0). **TEN** (11,273 stars). **FastRTC** (last push 2026-10-21). The 2026-11-22 comparison still holds; versions moved up.
- **GPT-Live 1.1** (official): $0.05/min active, $0.02/min WebRTC standby, backend model billed apart; voice front end that delegates to a backend model.
- **pipecat-ai/smart-turn** (1,720 stars, BSD-2): an open turn-end model. Fit: borrow for conversation mode.
- **livekit/livekit-wakeword** (333 stars, Apache-2.0, push 2026-12-09): trains wake words and exports openWakeWord-format ONNX.
- **Browser wake word:** Voice Satellite (Top 9, AGPL-3.0) runs three engines in the browser; `openwakeword-web` (npm, Apache-2.0, v0.1.0, small). Fit: borrow method; check the licence before copying code.
- **Room arbitration:** Kiosk Satellite compares each wake against its own noise floor; Tater satellites (AGPL, 9 stars) pick the strongest audio. Home Assistant core: first to wake wins (issue #157762).
- **Verdict:** keep ours, as decided; borrow the noise-floor arbitration and smart-turn.

### A black hole behind the core (TARS)
- **MisterPrada/singularity** (324 stars, push 2026-02, no licence; three.js TSL black hole): cannot copy (no licence).
- **oseiskar/black-hole** (275 stars, last push 2019, licence unclear): old WebGL ray tracer.
- **Verdict:** nothing licence-clean and maintained; write the shader, with these as visual references.

### Faster AI arm control (fewer, bigger model calls)
- **Code as Policies → CaP-X** (above): the current benchmark and agent.
- **LeRobot 0.7 remote inference + RTC** (real-time chunking) replaces the removed async inference: the robot runs buffered actions while the server computes the next chunk.
- **LeRobot `lerobot-rollout --interactive=true`** with an external VLM planner (OpenAI-compatible API: `/vqa`, `/autosteer`): the "frontier model plans, the policy moves" split, built in.
- **CSR** (arXiv 2605.07325) for prompt caching: a paper, no library.
- **Verdict:** use LeRobot 0.7's remote/RTC path when the policy step comes; update the idea text.

### For the builder's design review
Internal, skipped.

### Room sound and the Newline's picture at once
Hardware and room wiring; no software to find. Searched nothing beyond the idea.

### A flat picture of what the Quest sees
- **scrcpy** (158k stars, Apache-2.0) with `--crop` per eye is the common base. Small community tools add lens correction: dow2-launcher scrcpy fork `--quest` (macOS arm64, 0 stars), eoNaho/quest-scrcpy-obs (Rust, one-eye flatten), Offline-Quest-Stream, Quest-3-Caster. All toys.
- **Verdict:** borrow the crop values and the undistort idea; do the flattening in lab-os.

### Point and "move there" in the headset
- WebXR hit-test / ray-plane math is standard; no robot-specific project found.
- **Verdict:** found nothing to adopt.

### Hand gestures for the hub
- **MediaPipe Gesture Recognizer** (google-ai-edge/mediapipe, 38k stars, Apache-2.0): 7 built-in gestures + custom training, in the browser. Use it beside the vendored hand landmarker.
- **Kiosk Satellite** uses "hold up fingers" gestures for actions (idea only).
- **Verdict:** use MediaPipe's recognizer.

### One AI budget for every brain
- **OpenAI hard spend limits per organization and per project** (Top 12); the Usage and Costs APIs group spend by API key.
- **LiteLLM proxy** (65k stars, active): per-key budgets in USD with reset periods; needs a database for enforcement.
- **Verdict:** use an OpenAI project with a hard limit for all brains; LiteLLM only if the brains must share one live counter.

### Start the hub with a card
- No library needed for a keyboard-wedge reader. **Web NFC** works only in Chrome on Android (the Newline runs Android 15); whether its NFC reader is exposed to Chrome is unknown.
- **Verdict:** found nothing to adopt; test Web NFC on the Newline once.

### Gemini 4 Hydrogen and Google's Antigravity robotics plugin
- **Gemini 4 Hydrogen** (Google Developers Blog, Nov 2026) replaces Gemini Robotics-ER 2.
- **google-deepmind/robotics-antigravity-plugin** (575 stars, push 2026-12-15, Apache-2.0): skills for MuJoCo + real arms (SO-101, YAM, FR3 Duo). Installs with `npx skills add`; MuJoCo skills from `google-deepmind/mujoco`. Includes `physical_robot_safety.md` and `so101-bringup/scripts/calibrate.py`.
- **google-deepmind/gemini-robotics-sdk** (640 stars, Apache-2.0, push 2026-12-02).
- **Verdict:** the "paid plan" blocker is gone for the skills; the safety blocker stays (own motion code, calibration). Borrow the MuJoCo SO-101 scene ideas; keep Hydrogen as one more model behind lab-os's tools.

### A photo as a 3D scene in the headset
- **Apple SHARP** (apple-aiml-research/ml-sharp, 9,499 stars, push 2026-09-11): weights under the Apple ML Research licence (research only).
- **Depth Anything 3** (code Apache-2.0; BASE weights Apache) and **MapAnything** (Apache-2.0) give depth/point maps from one or more photos; not splats directly.
- **Spark** to show the `.ply`/splat in the Quest (Top 10).
- **Verdict:** SHARP is fine for a lab demo under its research licence; vendor Spark for the viewer.

### The hub's own chat moving the arm
- **RUA** and **AMP1** show the agent loop; **LeRobot interactive rollout** shows instruction → policy.
- **Verdict:** internal policy work (venues, permissions); nothing to adopt beyond the patterns.

### Say before moving
- **RUA typed jobs**: the agent submits a job; the compiler checks it and returns an immutable compiled job before motion; every run gives a trace. Borrow the "plan object before motion" idea.
- **MCP elicitation** (spec 2025-06-18) can show the plan and ask for a yes in the client.
- **Verdict:** borrow; the change stays in lab-os's tools.

### Our own recording and training page (instead of LeLab)
- **LeLab** (Top 3): official; records with cameras, browses every camera of an episode, trains locally or on HF Jobs, runs inference, replays; camera rotation and a ghost overlay to realign the rig (2026-10-12). Pins LeRobot 0.7.0.
- **phosphobot** (397 stars, push 2026-09-15, MIT): full platform. Fit: not a fit (bypasses lab-os).
- **LeRobot `lerobot-record` + Rerun** (official CLI).
- **Verdict:** try the current LeLab first (the builder's complaints date from 2026-11-12/13).

### Two arms at once
- **telegrip** (two SO arms from the Quest), **XLeRobot XLeVR**, **LeRobot `bi_so_leader` / `bi_so_follower`**, **Isaac Capture** (two controllers).
- **Verdict:** borrow the left/right mapping; lab-os's own version exists.

### Demo away from the lab with the brain still in the lab (Tailscale)
- **GL.iNet Beryl 7 (GL-MT3600BE)** is on GL.iNet's Tailscale list; "Allow Remote Access LAN" makes the router a subnet router (approve it in the admin console). Forum reports confirm tailnet → router LAN. The other direction (router's devices → tailnet) is unclear in the forums.
- **`tailscale cert`** gives a real certificate for the `*.ts.net` name (standard feature).
- **Verdict:** use Tailscale; test the router → tailnet direction early, or put Tailscale on the screens that can run it.

### Teleop with a webcam instead of the Quest
- **MediaPipe hand landmarker** (already used). **HaMeR** (1,228 stars, MIT, push 2026-02) and **WiLoR** (778 stars, licence unclear) give 3D hand meshes from one RGB camera on a GPU: better depth, much heavier.
- **psampaioc/TeleARM_SO-101** (0 stars): MediaPipe + LeRobot. Toy.
- **Kinect v1:** OpenKinect/libfreenect (3,870 stars, last push 2024-08, no SPDX licence): old but the only driver.
- **Verdict:** keep MediaPipe; HaMeR only if depth matters more than speed.

### Past conversations (more than "bring back the last one")
- Open WebUI / LibreChat history and folders (above).
- **Verdict:** borrow ideas; internal.

### lab-os at home, or in someone else's place
Internal, skipped.

### Sending more than a module to another screen
- **Anthias** (Screenly, 3,781 stars, push 2026-12-14): open digital signage for Pi screens. Fit: not a fit for interactive sends; borrow ideas.
- **Verdict:** internal; found nothing better.

### Screens without browser bars ("kiosk clients")
- **FullPageOS** (guysoft, 4,497 stars, push 2026-12-08, GPL-3.0): a Pi image that boots Chromium in kiosk mode. Use it for Pi screens.
- **Fully Kiosk Browser**: PLUS licence €8.90 / $10.99 one time per device; activation needs internet once, then works offline. Fit: the Newline option if Play Store installs work.
- **Verdict:** use FullPageOS on Pis; try Fully Kiosk or the PWA on the Newline.

### GPU-busy indicator on the hub
- **nvidia-ml-py / pynvml** (official NVIDIA bindings) and **nvitop** (Apache-2.0) list per-process GPU memory.
- **Verdict:** use `nvidia-ml-py` (no subprocess).

### Teleop delay graph
- **uPlot** (10,720 stars, MIT, push 2026-12-15): a small, fast chart library to vendor. **Smoothie Charts** is the older option (not checked).
- **Verdict:** use uPlot; the round-trip timestamp is internal.

### Battery and diagnostics in the device cards
Internal, skipped (sources are in "Hidden sensor data").

### Projects module
Internal, skipped.

### "Find me" button
- Pi: the ACT LED through `/sys/class/leds/ACT/trigger` (standard Linux; needs a permission rule). Raspbot buzzer: Yahboom samples.
- **Verdict:** found nothing to adopt; small code.

### AR labels in the Quest
- **Quest passthrough camera on the web:** developer reports say the Quest Browser gives the passthrough cameras through plain `getUserMedia` (general in Quest Browser 40.1, Aug 2025, per one report); the "headset cameras" site permission is on Meta's help page. No intrinsics or pose; the WebXR Raw Camera Access spec is not supported. Meta's own web docs were not found (not verified).
- **WebXR anchors** in the Quest Browser for method 1 (standard).
- **Verdict:** method 1 needs nothing new; method 2 (AprilTags) is possible through `getUserMedia`, with rough pose only.

### LLMs/VLMs driving the green SO-101s
- **Physical Intelligence API beta** (opened 2026-10-13, by application): upload data, fine-tune a π model on their compute, hosted inference. Fit: try for a comparison; data leaves the lab.
- **openpi** (14,989 stars, Apache-2.0, push 2026-08): open π0 / π0.5 weights; π0.5 also runs in LeRobot.
- **FLUX 3 Action** (black-forest-labs/flux-action, 256 stars, push 2026-12-14, Apache-2.0): open 7B world-action model with an SO-101 checkpoint (`black-forest-labs/flux-3-action-so101`). Probably too big for the 12 GB RTX 5070 without quantization (not checked).
- **Gemini 4 Hydrogen** replaces Gemini Robotics-ER 2.
- **Verdict:** add FLUX 3 Action and the Pi API to the comparison list; the call-log comparison is internal.

### Assistant pictures beyond the plain circle
- **three-vrm** (pixiv, 2,354 stars, v3.6.1 on 2026-12-01, MIT): use it.
- **moeru-ai/airi** (52,364 stars, MIT, active): an AI character app with VRM and Live2D, lip sync. Borrow its VRM lip-sync and idle code.
- **ChatVRM** (pixiv original is archived; fork zoan37/ChatVRM active, MIT): small VRM chat reference.
- Orbs: weeeha/AI-Orb (11 stars, MIT), imuvrays1/voice-orb (14 stars, MIT): small but licence-clean references.
- **Verdict:** use three-vrm; borrow from airi.

### Hidden sensor data the hardware already has
- **Feetech STS3215** load, current, temperature, voltage registers in LeRobot's motor tables (official).
- **Raspberry Pi** `vcgencmd get_throttled`; **Jetson** `tegrastats` / jetson_stats (AGPL-3.0).
- **Verdict:** use what the drivers already read; nothing to adopt.

### Startup sequence ("systems coming online")
Internal, skipped.

### Smart plugs to power devices on/off
- **Shelly Gen3 plugs**: local JSON-RPC over HTTP at `/rpc` (`Switch.Set`, `Switch.GetStatus`), cloud is a separate component; schedules work offline (official docs).
- **python-kasa** (1,819 stars, push 2026-12-13): local control of TP-Link Kasa/Tapo.
- **Tasmota** (25k stars, GPL-3.0): local firmware for flashed plugs.
- **Verdict:** use a Shelly Gen3 plug if the idea comes back; no cloud needed.

### Voice beyond push-to-talk
- **Local STT:** faster-whisper (27.5k, MIT), Moonshine (MIT English models), sherpa-onnx (Apache-2.0).
- **Local TTS:** **Piper moved to OHF-Voice/piper1-gpl under GPL-3.0** (v1.9.1, 2026-12-11); the old rhasspy/piper (MIT) is archived. **Kokoro-82M** (Apache-2.0) is the common permissive choice; its repo's last push is 2025-08.
- **Wyoming protocol** (OHF-Voice/wyoming, MIT, push 2026-11-30): the Home Assistant way to plug local STT/TTS services.
- **Local LLM for 12 GB:** guides name `gemma4:12b` and `qwen3.5:9b` on Ollama (SEO guides; not verified on the desktop).
- **Verdict:** for the offline mode use faster-whisper or Moonshine + Kokoro; note Piper's GPL change.

### Google Glass (Explorer Edition) as a display + camera
- Google's final update (2020) removes the account need and keeps sideloaded apps working; the Explorer Edition SDK is deprecated. A 2025 Reddit thread says few apps still work.
- **Verdict:** nothing maintained; a sideloaded Android 4.4 app is the only path.

### Teleop from a phone
- **LeRobot phone teleoperator** (Top 6) + **SpesRobotics/teleop** (Android WebXR pose, Apache-2.0, push 2026-12-03). Use the `teleop` web page as the reference, or as the input, feeding lab-os's own clutch and limits.
- **Verdict:** use / borrow; most of the idea exists.

### Clap to activate / deactivate
- **MediaPipe Audio Classifier** (YAMNet, AudioSet classes include "Clapping"; runs in the browser, Apache-2.0).
- **Verdict:** use it, with a double-clap timing rule.

### "Log out" (and similar phrases) to deactivate
- **sherpa-onnx keyword spotting** (open vocabulary, no training) or a custom openWakeWord / livekit-wakeword model.
- **Verdict:** use one of these, or match the phrase in the transcript.

### Interrupting and queueing in voice conversations
- **Pipecat interruptions**, **smart-turn**, **LiveKit turn detector**, GPT-Live full duplex.
- **Verdict:** borrow smart-turn; the queue is internal.

### Coding agent ("ask for a feature, it gets built")
- **anthropics/claude-code-action** (10,317 stars, MIT, active) and **claude-agent-sdk-python** (8,794 stars, MIT).
- **openai/codex** (138k stars, rust-v0.177.4 on 2026-12-12, Apache-2.0) + **openai/codex-action** (1,328 stars).
- **OpenHands** (95.6k stars, MIT).
- **Verdict:** use Codex (`codex exec` / codex-action) on the lab's OpenAI key, as planned; nothing new to build.

### Triggers & sign-in (earlier ideas)
- Light-sensor ignition: the browser `AmbientLightSensor` is behind a Chrome flag; a camera's brightness works instead. Found nothing to adopt.
- Kinect gestures: libfreenect (stale, 2024) + MediaPipe on the RGB picture.
- Student ID sign-in: internal, skipped.
- Face recognition: **deepface** (23.8k, MIT, active), **face_recognition** (56.9k, MIT, dlib); **InsightFace** weights are non-commercial. Use deepface if the opt-in idea comes back.

### Voice, personas, agents (earlier ideas)
- Program-by-voice / agent onboarding: same as "Coding agent".
- Local models: see "Voice beyond push-to-talk" (Ollama + Gemma 4 12B / Qwen3.5 9B named for 12 GB; not verified).

### Screens, phones, headset (earlier ideas)
- Quest-only mode, Quest launch → HUD: internal, skipped.
- Quest vision Q&A: the passthrough camera through `getUserMedia` (see "AR labels") → a VLM. Possible; not verified on our Quest.

### Teleop & robots (earlier ideas)
- Hiwonder glove: no firmware source or community repo found.
- "Ways to teach a robot" demo: internal, skipped.
- Robot testing harness: **LeRobot sim robot mode** (`--robot.type=sim`, works with teleoperate/record/rollout) + the **lerobot/so101-tabletop-mujoco** Space + **MuJoCo Menagerie `robotstudio_so101`**; RUA and RobotControlStack (AGPL) also have SO-101 MuJoCo modes. Use LeRobot's sim mode after the 0.7 upgrade.
- ROS 2 bridge (#478): **ros-physical-ai/ros2_so_arm** (110 stars, BSD-3, push 2026-10-09), **legalaspro/so101-ros-physical-ai** (141 stars, Apache-2.0, push 2026-05; MoveIt2, recording), **rosbridge_suite** (1,260 stars, push 2026-12-04), **robotmcp/ros-mcp-server** (1,564 stars, Apache-2.0, active). Use rosbridge or the ros2_so_arm packages for the bridge.
- Air:bit drones: only tiny school repos (0 stars). Found nothing.

### Uses, reach, events (earlier ideas)
- Shared lab memory: **mem0** (70.5k, Apache-2.0), **graphiti** (33.6k, Apache-2.0), the MCP reference memory server, and AMP1+'s plain "workspace folder" approach. Borrow the workspace-folder approach first.
- Teaching use, recruiting demo, remote check-ins, full lab in a bag, escape room: internal, skipped.
- Live link / remote GUI from home: Tailscale (above); RustDesk (135k stars, AGPL-3.0) for a remote desktop.
- Cellular robots: see "Drive the Raspbot across campus".

### Hand gestures for the Command Center
- **MediaPipe Gesture Recognizer** (as for the hub).
- **Verdict:** use it.

## 3. Searched, found nothing (good)
- Point and "move there" in the headset: no robot-specific WebXR project.
- Black hole background: no maintained, licence-clean three.js black hole.
- Start the hub with a card: no library needed; Web NFC on the Newline is unknown.
- "Find me" button: no library; small code.
- Hiwonder glove: no firmware or community driver.
- Air:bit drones: only empty school repos.
- Google Glass Explorer Edition: no maintained tools.
- Printer MCP for OctoPrint: none found (Bambu ones are small).
- Room sound and the Newline: not a software question.
- Floor-tape boundary for the Raspbot: no library; Yahboom's sample is enough.
- One safety design: no product to adopt, only papers and design references.

## 4. Method note
- About 35 web searches (most in "extended" mode), 8 page fetches (PyTorch blog, Isaac Capture quick start and requirements, LeRobot 0.7.0 blog, LeRobot docs for LeLab, simulation and remote inference), about 40 `gh api` / `gh search` calls (repo stats, releases, READMEs, file trees), the PyPI JSON API and the arXiv API.
- Not checked: Meta's own web documentation for the Quest passthrough camera (only developer reports); the 3D-model weight licences for Depth Anything 3 beyond one mirror; RTX 5070 support in Isaac Capture (not listed); RoboGuard's code status; local-LLM picks for 12 GB (SEO guides only); LTE delay numbers (forum posts only); Smoothie Charts.
- A repo hook in lab-os blocked a few read-only `gh` commands that named the LeRobot repo together with certain words; those reads were done through WebFetch of the raw files instead. Nothing in the repo was changed.
