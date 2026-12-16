# 21. Skydive, its open-source copies, and a live mode for the lab-os assistant

Topic: the builder's want 1 (an assistant mode that hears, sees and acts at the same time). Date of the research: 2026-12-15.
Marks: `verified` = I opened the source. `unverified` = a second-hand report, or I could not open the source.

## Summary
- Skydive is GPT-6.1 Terra in a new harness. The model gets a live video stream of the whole desktop and a stream of audio tokens. It emits actions while the streams continue. It does not ask for screenshots. OpenAI gives no frame rate and no latency in seconds.
- Nobody published a measured command-to-action time for Skydive. The "1–3 s" from testers is not in any source that I found. Hands-on reports say "a split second" and "it already pressed Compose while I was still talking".
- The copy that the builder saw is **Freefall** (`walidboulanouar/freefall`, 6,970 stars, MIT, created 2026-12-15). Its live mode is the nearest open design to Skydive. The copy with the best measurements is **Opensky** (889 stars, MIT).
- No API gives Skydive's model. The nearest public model is **Gemini 4 Live**: audio and video frames in (1 frame per second at most), tool calls out while it listens, and the server cancels pending tool calls when the person interrupts. Measured by Opensky: 0.91–1.58 s from the end of speech to the first action request (median 1.31 s).
- **Recommendation:** build the live mode in the brain. Let a Gemini 4 Live session call the brain's existing robot tools (option b). Do not drive the lab-os pages with a desktop agent (option a). Put "stop", "wait" and "never mind" on a local word match, not on the model.
- Expected time from the end of a command to the start of a move: about 1.0–1.7 s with Gemini 4 Live, about 0.3–0.5 s for a spoken "stop" on the local match. Today it is about 4 s for a voice answer, plus one full model request for each task step.

## 1. What Skydive is and how it works

### The facts from OpenAI (verified)
Sources: the launch page [Meet Skydive](https://openai.com/index/meet-skydive/), the [Help Center article](https://help.openai.com/articles/20001745), and the [Skydive appendix of the GPT-6.1 Terra system card](https://deploymentsafety.openai.com/gpt-6-1-terra/skydive) (appendix added 2026-12-14). All three opened with `curl -L` and a browser user agent.

- **Product.** A new interface in the ChatGPT desktop app for macOS (macOS 26 or later). Pro 100/200/500 outside the EEA, the UK and Switzerland; Business Premium everywhere. No API.
- **Model.** "Skydive uses GPT-6.1 Terra" (system card). The launch page credits "the GPT-6 model family". The livestream calls it "a fast continuous-streaming model based on 6.1 Terra" (Latent Space quote of the livestream, unverified).
- **How it sees and hears.** "Skydive instead sends a live video feed of the entire desktop so the model can see the screen continuously, including while actions are running. When talking out loud to Skydive, your voice goes straight into the model as a stream of audio tokens." OpenAI says this gives the model "understanding of the passage of time".
- **Early start.** "Skydive ... will often start working on the first step of a task while you're still describing the full request." The Help Center: "Skydive can start working before you finish speaking."
- **Steering.** "You can give Skydive new instructions while it works", for example "Keep the bar chart, but put the legend on the right." User input has priority: moving the mouse pauses it.
- **Stop.** An on-screen Stop button, Esc twice within 1 second, or the shortcut.
- **Output besides clicks.** On-screen text, drawings, circles and arrows on an overlay.
- **Two speeds.** "Model speed" (Default, Fastest) and a separate "Action speed" for the cursor (Deliberate, Balanced, Fast).
- **Speed claims (OpenAI's own test).** "We tested how quickly the model can see new information and click based on what it sees": 17× faster on Default and 26× faster on Fastest than the same model in the old computer use. OSWorld 2.1: about 2 minutes per task instead of 11, at "similar" accuracy. No absolute number in seconds or milliseconds anywhere.
- **Confirmation.** It pauses "for a few seconds" before sending a message or deleting files permanently.
- **Limits.** It waits for slow apps like a person does. Usage: Pro 100 = 5 h a week, Pro 500 Default = 25 h, Pro 500 Fastest = 2.7 h. Listening counts, also in silence.
- **Engineering.** "We optimized our inference stack to stream real-time audio and images to the model as fast as possible, and we rebuilt the software that connects the model to your computer." The transport is WebRTC (@juberti in the Latent Space roundup, unverified). Fastest mode reaches about 300 clicks a minute (Hanson Wang in the livestream, [TechCrunch](https://techcrunch.com/2026/12/14/openais-skydive-offers-high-speed-voice-controlled-computer-use/), verified that TechCrunch says it).

### The launch diagram (verified: I downloaded and looked at the image)
[Image file](https://images.ctfassets.net/kftzwdyauwt9/35OzUnA9owtrPsmfmbPxpu/d9ef0a7d9b3cd5f7edef946549aba5ec/meet-skydive-filmstrip-desktop-light.png). Alt text: "Previous models request a screenshot, receive it, act, then get a new screenshot. Skydive streams live video and audio continuously across three model actions."
- **Top panel, "Previous computer use: Screenshots and actions happen one step at a time".** One row of four boxes with arrows: Input "Request screenshot" → Input "Send screenshot" → Action → Input "New screenshot". Nothing happens in parallel.
- **Bottom panel, "Skydive: Live video and voice stream continuously as the model acts".** Three rows on one shared time axis:
  - "Live Video": 8 frames at equal spacing across the full width. The stream never stops.
  - "Live Audio": a continuous waveform across the full width.
  - "Model": three "Action" blocks with gaps between them, joined by a thin line.
- **What it means.** The input streams run on their own clock, all the time. The model's actions are events on top of the streams. The model does not stop the stream to act, and it does not ask for a picture before it acts. The diagram shows no frame rate (8 frames is a drawing, not a number).

### The two-stage safety system (verified, system card section 10.4.2)
- Tier 1: new, faster "first-tier probes" for biological, cyber, misalignment and auto-review risks. TechCrunch quotes the safety engineer: the probe examines the model's internal activations, and "we were able to make the probe larger than probes usually are".
- Tier 2: flagged content goes to "a new second tier reasoning system" that "operates at significantly lower latency" than the old reasoning monitor.
- Both run "synchronously for all users at the speed of Skydive, so monitors can intervene before a potentially harmful response or action proceeds".
- Recall (table 15): tier 1 bio 90.3%, cyber 90.2%, misalignment 82.1%, auto-review 95.2%; tier 2 bio 95.3%, cyber 90.3%, misalignment 99.6%, auto-review 98.8%.
- Human red teaming: 18 people, about 400 hours, 31 findings. After the fixes, 6 of 24 retested findings still reproduced.
- **Lesson for lab-os:** a fast actor needs a fast check that runs before each action, not after. lab-os already has this for motion: every tool call passes STOP, the soft limits, the floor, the speed caps and one controller at a time in code, in milliseconds.

### What testers saw
- No independent latency measurement exists (search of reviews, HN, X roundups; [Heyday](https://heyday.news/articles/openai-skydive-mac-computer-control-speed-claims-privacy-10c1f91e) and [The Neuron](https://www.theneuron.ai/news/openai-skydive-real-time-computer-control/) say the same; The Neuron verified).
- [MacStories](https://www.macstories.net/stories/openais-skydive-redefines-computer-use-again/) (verified): Chrome opened "a split second later"; "Skydive was already on Gmail and had pressed the compose button" while the person still spoke; "by the time I was saying 'uhm…to get the latest items…', Skydive was already in the Shortcuts app's editor". Failures: it stopped at an Apple permission prompt; no pinch or zoom; it does not work on a locked Mac.
- [VentureBeat](https://venturebeat.com/orchestration/openai-unveils-skydive-a-persistent-audio-visual-agent-that-controls-your-entire-computer-by-voice-in-near-realtime) (verified): Ari Weinstein says that "the vast majority of the time, it can automatically tell when you're talking to it". There is no push-to-talk. OpenAI confirmed that benign sessions "can occasionally trigger false positives" in the safety checks.
- A reaction-time test by @juberti beat the human median of 273 ms (Latent Space roundup, unverified; no Skydive number given).
- HN thread (verified, first 100,000 characters): users say it gets intent well; one describes a rename loop with repeated errors.

### The demos (I could not watch the video)
The livestream is [YouTube suIHOhNhgao](https://www.youtube.com/watch?v=suIHOhNhgao), 23 min (Sam Altman, Ari Weinstein, Ryan Hileman, Luke Miles, Hanson Wang, Tomer). The caption download failed (HTTP 429, then empty files). From the write-ups:
- 2048 at high speed; an email drafted in Gmail by voice; a diagram sketched (TechCrunch, MacStories, VentureBeat; verified).
- **Rock, paper, scissors in Photo Booth.** Skydive kept the score of two players over the webcam image and "scored each turn instantly" with annotations (MacStories, verified). A search summary says it showed names and scores and took a photo at each win (unverified).
- **The name-labeling demo ("I'm Josh, this is Ben").** I found no source for it. The nearest verified demo is the scorekeeping above. Treat the name demo as unverified.
- A one-hour local video scrubbed to find the frame where a person puts on sunglasses; an Apple Shortcut built live from an RSS feed (MacStories, verified).
- Implicit tasks: asked to "win at GeoGuessr", it opened Google (ThursdAI, unverified). The Shortcut demo needed a search, a choice of actions and their settings, with no step-by-step words (verified).

## 2. Open-source copies
GitHub search (`gh api search/repositories`, created after 2026-12-01, sorted by stars) for "skydive", "freefall", "open skydive", "skydive clone", "realtime computer use", "voice computer use". All numbers read on 2026-12-15 (evening, US time). All five repos are 1–2 days old: stars change by the hour, and no project has a stable release history.

| Repo | Stars | Last commit (UTC) | License | Language | Parallel input and action? | Measured latency |
|---|---|---|---|---|---|---|
| [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall) | 6,970 | 2026-12-16 01:07 | MIT | Python brain + Swift app | Yes, two ways (below) | One run: 5 decisions 736 ms; live mode "still being measured" |
| [saadkamal/opensky](https://github.com/saadkamal/opensky) | 889 | 2026-12-16 01:11 | MIT | JavaScript (Electron) | Yes, with Gemini Live | Yes, published with raw data (below) |
| [icodehq/icode-dive](https://github.com/icodehq/icode-dive) | 332 | 2026-12-16 01:22 | Apache-2.0 | Go + Electron | No: observe → plan → act loop | None |
| [EschatiaLabs/localdive](https://github.com/EschatiaLabs/localdive) | 187 | 2026-12-16 00:04 | Apache-2.0 | Python | No: a local 4B model scores labeled actions in one pass | None in the README |
| [lymvista/DeskDive](https://github.com/lymvista/DeskDive) | 80 | 2026-12-15 19:25 | Apache-2.0 | Rust | Yes, with Gemini 4 Live | Local parts only: capture 5.74 ms, stop 10.74 ms |

### Freefall (the one the builder saw; verified from the README and source)
- **Two paths to parallel work.**
  1. The planner path: the screen streams in as change-gated, timestamped frames. Partial transcripts go to a fast "decision model" (is this for me, is the step done, is it risky). The planner writes one command per line, and "each line runs the moment it is complete". The risk check runs on each line as it arrives.
  2. **Live mode (preview):** "one realtime multimodal model hears you continuously, sees the screen as it changes (about one frame per second while you talk, fewer when idle) and acts through tool calls while you are still speaking."
- **Live mode source** (`src/freefall/live/agent.py`, 659 lines): three asyncio tasks (events, frames, audio). Each tool call runs as its own asyncio task. A `tool_cancel` event from the server cancels that task. An `interrupted` event drops the partial reply. Frame pacing: the backend's maximum fps while the user talks or the agent acts, one frame every 3 s when idle. Tools: `act`, `find`, `check`, `say`, `task`, `draw`.
- **Models.** Live: `gemini-live:gemini-4-live` (default, 1 fps cap, `MEDIA_RESOLUTION_LOW`, context compression past the 2-minute audio-and-video cap) or `openai-realtime:gpt-realtime-2.1` (max 0.5 fps, because "Realtime has no video input, so every frame is a separate image item"; it keeps only 2 images). A Qwen Omni backend exists but is "EXPERIMENTAL and UNTESTED". Planner: any model (OpenAI, Anthropic, Gemini, OpenRouter, Ollama, the ChatGPT plan through the Codex CLI).
- **Platforms.** macOS 14+; Windows and Linux "in preview".
- **Custom tools or one web page?** Not without code changes. It drives the whole desktop or one app (Background mode, Private mode). It has an MCP server so that other agents can drive it, not the reverse.
- **Fit for lab-os:** a good reference design (MIT) for a live loop with cancellable tool tasks. Not a part to install.

### Opensky (the best measurements; verified from the README, `docs/latency.md` and `app/gemini-wire.js`)
- Live route: Gemini Live over WebSocket, 16 kHz PCM in 20 ms blocks, JPEG frames about once a second (skips identical frames), `NON_BLOCKING` functions, `silenceDurationMs: 260`, `contextWindowCompression: slidingWindow`, session resumption. A `toolCallCancellation` from the server stops the running turn ("barge").
- **Measured (real API calls, generated speech, M3 Max, 2026-12-15):**
  - End of speech to the first action request: Gemini 4 Live (Google AI Studio) median **1.31 s**, range 0.91–1.58 s (4 runs); Gemini 3.8 Live (OpenRouter) median 1.16 s, range 1.13–1.35 s. Connect time: 0.83 s and 3.47 s.
  - The screen changed from blue to red halfway through the spoken request: 8 of 8 answers said "red". One early two-step run said "yellow"; the fix was to attach the newest image to each tool result.
  - Ten commands on a recipe page: about 1.26 s median for both Gemini Live models, 10 of 10 done.
  - A local word match for "scroll down" with local Whisper: 266 ms from the last voiced audio block to the page moving (20 of 20 right, 262–271 ms). No model call.
  - Six requests on Linux through the ChatGPT plan (GPT-6.3 Astra Fast): median 3.47 s to the first action.
  - Local vision models, pointing at a control from a screenshot: Qwen3-VL 2B 1.14 s (7/7 hits); Qwen3-VL 8B 4.94 s. MiniCPM-o "Live": 1.31 s median to name a changed colour, but the author says to use another model for desktop actions.
- macOS, Windows and Linux (X11 with `xdotool`, Wayland with a portal).

### The others (verified from the READMEs)
- **icode-dive:** a sequential loop with a policy gate, approval pill and run history. A good safety UI, but no parallel streams.
- **localdive:** fully local. A small decision model scores a short list of labeled actions (from the accessibility tree) in one forward pass and reads the first-token probabilities. Profiles from CPU-only (2B) to a 24 GB GPU (27B).
- **DeskDive:** a single 16 MB Rust binary; voice and screen through Gemini 4 Live; optional local CUDA pointer model at 24.83 ms a step on an RTX 4090. Tested mainly on Linux X11.

### What the copies show for lab-os
1. Every serious copy that streams uses **Gemini Live**. OpenAI's public API has no video stream.
2. The fast feel comes from three tricks: a local match for simple words (no model), actions that start as soon as each one is complete, and checks that run on each action as it arrives.
3. No copy measured "redirect while acting". Opensky tests that cancelled tasks cannot send results later (offline test).

## 3. Models that can stand in

| Model (access) | Video in | Tool calls during the stream | Interrupt cancels tools | Measured speed | Price |
|---|---|---|---|---|---|
| **Gemini 4 Live** (`gemini-4-live`, Google AI Studio) | Yes, frames, max 1 fps (verified) | Yes: `NON_BLOCKING` by default, with `INTERRUPT`, `WHEN_IDLE`, `SILENT` scheduling of results (verified) | Yes: "Pending function calls are discarded, and the server reports their IDs as canceled" (verified) | 0.91–1.58 s end of speech → action request (Opensky) | Paid: audio in $0.005/min, video in $0.002/min, audio out $0.018/min, text out $4.50/M. Free tier: free of charge, rate-limited (verified) |
| Gemini 3.8 Live (Google, OpenRouter) | Yes, 1 fps | Yes, sync and async | Yes | 1.13–1.35 s (Opensky, OpenRouter) | $3/$12 per M audio tokens (ideas.md, 2026-11-22) |
| OpenAI `gpt-realtime-2.1` / `-mini` | Still images only, as conversation items (Freefall paces at 0.5 fps) | Yes, function calling (verified); async not documented | Server VAD barge-in cancels the reply (Freefall source) | No tool-call latency found. First sound of the mini: 0.33–0.56 s (`docs/dev/voice-models.md`) | 2.1: audio $32/$64 per M, image $5 per M in (verified). About $4.20–5.10 an hour of talk; mini about $1.20–1.40 (ideas.md) |
| OpenAI `gpt-live-1.1` | No: audio and text only (verified) | It delegates tools to a backend model or to our code | Backend work "can continue when the caller interrupts"; our code decides (verified) | Not published | $0.05/min active, $0.02/min standby, plus the backend model (verified) |
| Qwen3.8-Omni-Flash-Realtime (Alibaba Model Studio) | Yes, "continuous image frames"; video history up to 240 s (verified) | "Supports custom tool calling" and MCP (verified); not tested by any copy | Not documented | None found | $0.93/$1.87 per M audio, $0.23 per M image/video in (Singapore, verified) |
| MiniCPM-o 4.5 (open weights, 9B, Apache-2.0, local) | Yes, full-duplex, decides each second to speak or not | Not shown | Not shown | 1.31 s to name a changed colour on an M3 Max (Opensky) | $0; under 12 GB memory (paper). The lab desktop has an RTX 5070 (`docs/dev/driving-model.md`), which the training project shares |
| Skydive's own model | Live video | Yes | Yes | "17×/26× faster" only | No API |

- **What lab-os already has (origin/main):** `GEMINI_API_KEY` (free key, the `backup` setup) and a Gemini Live WebSocket client for hearing (`src/lab_os/ai/speech.py`, path `BidiGenerateContent`). `OPENAI_API_KEY`. No realtime or live-model code for answers or tools.
- **Gemini Live limits to design for (verified):** audio-and-video sessions stop after 2 minutes without context compression (use `contextWindowCompression` and session resumption, as Opensky does). On `gemini-4-live` with `thinking_level` LOW or higher, only `NON_BLOCKING` is allowed and the scheduling options are not. Keep the default MINIMAL. The free tier may use the data to improve Google's products.
- **Cost estimate for one hour of live mode on paid Gemini 4 Live:** about $0.42 for an hour of listening and watching, plus spoken answers ($1.08 an hour of speech) and the context that each turn reads again. Expect about $0.50–2 an hour (unverified; the experiment measures it). Skydive costs $100 a month for 5 hours a week.

## 4. The design for lab-os: a live mode

### Relation to existing ideas
- "Voice: an existing framework instead of our own pipeline?" (ideas.md, 2026-11-21/22) compared GPT-Live 1.1, `gpt-realtime-2.1` and `gemini-3.8-live` for **voice only**. It recommended a later try of GPT-Live 1.1 in conversation mode. **For a Skydive-style mode, Gemini 4 Live is the better choice:** GPT-Live 1.1 has no video input, and it hands each tool request to a second model, which adds a full model request. Keep the old pipeline for wake word, dictation and offline use, as that entry says.
- "Interrupting and queueing in voice conversations" (ideas.md): the live mode gives the interrupt part, because the server cancels the reply and its pending tool calls when the person talks.

### What streams in
- **The microphone:** from the browser of the screen that turned live mode on (the builder's laptop or a lab screen). It uses the existing `/ws/voice` connection: 16 kHz PCM in 20 ms blocks, relayed by the brain to Gemini.
- **The cameras:** the brain already reads them. It sends 1 frame a second from one chosen camera while someone talks or a move runs, and 1 frame every 3 s when idle. It skips frames that did not change (Freefall's pacing). Low media resolution.
- **The robot state:** not as a stream. Each tool result carries the arm's position and the newest picture. Events that the model must know (a move ended, STOP on a page, a refusal from the safety layer, May drive taken) go back as tool results with `WHEN_IDLE` or `INTERRUPT` scheduling.
- **The page:** not needed for option (b). Only the robot and its cameras.

### What comes out
- **Tool calls** to the brain's existing robot tools: `arm_status`, `camera_snapshot`, `go_to_pose`, `move_to`, `move_joints`, `gripper`, `wave`, `stop`, the pick and find tools, and `run_program` later. Called in the brain (`RobotTools.call`), so each call passes the same checks as an MCP call and shows on the AI Control page.
- **Speech or text:** short spoken answers from the live model, or text on the page and speech from the existing voice (Kokoro or `tts-1-hd`), so that the persona's voice stays the same.

### Actions in parallel with listening
- **Each move tool runs as its own asyncio task** (the Freefall pattern). The model keeps listening while it runs. The tool returns at once with "started", and the end of the move comes back later as a result with `WHEN_IDLE` scheduling.
- **A new command replaces the running one.** The safety layer refuses a second AI move while one runs ("another move is still running", `_check_now` in `tools/robot.py`). Keep that rule. The live harness, not the safety layer, does the switch: when a new move tool arrives while a move runs, it calls `stop` first, waits for the freeze, then starts the new move in a new request scope (so the STOP count of the old request does not block it).
- **The server cancels too.** When the person talks over a pending call, Gemini sends its IDs as cancelled. The harness maps each cancelled move to `stop`.
- **Stop words without the model.** The harness matches "stop", "wait", "hold on" and "never mind" in the streaming input transcript and calls `stop` at once. Then the model hears the rest ("make the coffee") and calls the new tool. Opensky's local match took about 0.27 s; Gemini's input transcription arrives while the person talks.
- **Early start, but only to look.** Skydive starts the first step before the request ends. For a robot, start only reads before the end of the command (a camera picture, `find_object`). Start no move before the end of the command.
- **"Wait for it or not."** Each move tool returns at once, so the person can talk during a move, ask "where is it now?", or add the next step. The harness queues one next move at most; a new command clears the queue.

### Staying inside the safety layer
- The live model gets only the existing tools. No new move path. STOP, the soft limits, the floor, the speed caps and one controller at a time stay in code and run before each move, as Skydive's synchronous checks do.
- Live mode is a session that the builder starts with a button on a page, so the move tools follow the AGENTS.md rule for a session that the builder started to drive an arm. It holds May drive for that screen. If May drive goes away, live mode ends.
- A clear "Live" indicator, and one tap to end it. STOP on any page ends live mode and freezes the arm.
- Background talk: Skydive guesses "when you're talking to it". In the lab, tell the model to act only on requests to the persona by name, and give the move tools only while live mode is on. Measure false starts in the experiment.
- The camera picture can hold text (a note on the table). The model must treat it as data. The safety layer limits the harm in any case.
- Cost: the AI spend logs the tokens of each session. Add a time limit for one session (the AI task limits in `place.yaml` are the model).

### Laptop or lab desktop
- **Everything is cloud for the model**, so no GPU is needed. The brain holds the Gemini Live WebSocket (the key stays in `.env` on the brain). The laptop's browser only sends the microphone and plays the sound.
- **For the fake arm:** run the whole thing on the laptop (`lab-os serve --fake`).
- **For the real arms:** the brain runs on the lab desktop, next to the arms and cameras. The laptop is one screen. The extra LAN hop costs a few milliseconds.
- **A local model** (MiniCPM-o 4.5) is not ready: no tool calls are shown, and the RTX 5070 is shared with the training project.

### (a) Drive the lab-os pages vs (b) call the brain's tools

| | (a) A desktop agent drives the pages (Freefall or Opensky on the laptop) | (b) The live model calls the brain's tools |
|---|---|---|
| Code in lab-os | None for a first look | A live harness in the brain (about 400–700 lines, like Freefall's `live/agent.py`) |
| Speed | The model must find buttons in the picture; each page reacts after the click; sliders and the 3D view are slow by mouse | One tool call, then the brain's own loop at its own rate |
| Accuracy | Errors from pointing at the wrong pixel; the pages are made for people | Named arguments (pose name, x/y/z in cm) |
| What the model sees | The page (it shows the camera only if a page shows it) | The cameras directly and the arm state in each result |
| Safety | Still goes through the pages, so the checks stay. But the agent also controls the rest of the desktop | Only the robot tools; nothing else on the computer |
| Interrupt and switch | The agent must find and click STOP | The harness calls `stop` in milliseconds |
| Other robots | Works for any page with no code | Works for any plug-in's `ai_tools()` |

**Recommendation: (b).** It is faster, more accurate and safer, and it uses the tools that every plug-in already has. Use (a) once, as a zero-code baseline: run Opensky (or Freefall) live mode with Gemini 4 Live on the laptop, pointed at the hub with `--fake`, and time it. That shows how much (b) gains.

On "no interface in between" (want 2): a live model at 1 frame a second and about 1.3 s of delay cannot steer servos directly. It can choose, start, stop and switch skills that run closed loops in the brain. That is the practical form of "direct" with today's APIs.

### The first experiment (one day, fake arm)
Goal: measure the time from the end of a command to the first tool call and to the start of the move, and test "wait, never mind" while a move runs.
1. Start the brain with the fake arm: `uv run lab-os serve --fake so101` (robot tools at `http://127.0.0.1:8081/mcp`).
2. Write a probe script outside `src/` (about 200 lines). It opens a Gemini 4 Live session with the free key, sends the laptop microphone and the fake arm's camera picture at 1 fps, and declares five tools: `go_to_pose`, `move_to`, `gripper`, `wave`, `stop`. All `NON_BLOCKING`. Each call goes to the brain's MCP address, so the brain needs no change. A cancelled call and a new move while one runs both call `stop` first. A local match on the input transcript calls `stop` for "stop", "wait" and "never mind".
3. Log six times for each command: end of speech (Gemini's activity end), tool call received, MCP call sent, MCP result, first changed joint position, and the reply.
4. Say 20 commands: single moves ("wave", "open the gripper", "go home"), a two-step request, 5 redirects during a slow move ("go to the left side … wait, never mind, wave"), 3 plain "stop", and 3 sentences not addressed to the persona.
5. Pass: median end of speech → tool call ≤ 1.5 s; "stop" → freeze ≤ 0.5 s through the local match; no move starts after a STOP; no move from the sentences not addressed to the persona. Record the token use for the cost.
6. If it passes: move the probe into the brain as a "Live" mode of the assistant (a new issue), then try it on `so101-white`.

### Expected command-to-action time (end of speech → the move starts)

| Path | Expected | Basis |
|---|---|---|
| Spoken "stop" / "wait", local match | about 0.3–0.5 s | Opensky 0.27 s with local Whisper; lab-os's Gemini hearing about 0.4 s after the end (models.yaml) |
| Gemini 4 Live | about 1.0–1.7 s | 0.91–1.58 s measured to the action request, plus milliseconds in the brain and the servo start |
| Gemini 3.8 Live | about 1.2–1.5 s | 1.13–1.35 s measured (OpenRouter) |
| `gpt-realtime-2.1` / `-mini` with still images | about 1–2 s (unverified) | No tool-call measurement found; images at 0.5 fps |
| GPT-Live 1.1 + a backend model | about 2–4 s (unverified) | A second model request for each tool; no video |
| Qwen3.8-Omni-Flash-Realtime | unknown | Tool calls documented, never measured by a copy |
| Today: voice + AI task loop | about 4 s to the first answer, plus a full model request for each step | The brief; `src/lab_os/ai/task_loop.py` |

## Method
- **Searches (WebSearch):** "OpenAI Skydive ChatGPT macOS launch" (extended); "Skydive hands-on test latency seconds" (extended); "Skydive livestream demo labels people names video call TechCrunch Hileman" (extended); "Skydive livestream recap rock paper scissors names scores"; "Skydive tester seconds delay"; "Skydive demo video call labels names" (extended); "OpenAI API video input streaming model December 2026"; "Qwen omni realtime function calling video input 2026"; "MiniCPM-o full-duplex streaming 2026".
- **GitHub (`gh api`):** `search/repositories` with `created:>2026-12-01`, sorted by stars, for "skydive", "skydive clone", "freefall", "open skydive", "realtime computer use", "voice computer use", "real-time computer use". Repo facts, last commits and READMEs for the top 5. Source read: Freefall `live/agent.py`, `live/gemini.py`, `live/openai.py`, `live/qwen.py`; Opensky `docs/latency.md`, `app/gemini.js`, `app/gemini-wire.js`.
- **Pages opened:** openai.com/index/meet-skydive (curl, 200); the launch diagram PNG (viewed); deploymentsafety.openai.com/gpt-6-1-terra/skydive (curl, 200); help.openai.com/articles/20001745 (curl, 200); TechCrunch; MacStories; VentureBeat; mlq.ai; The Neuron; agentspulse.github.io; latent.space roundup; HN item 50895017 (first 100,000 characters only); developers.openai.com models `gpt-live-1.1`, `gpt-realtime-2.1` and the GPT-Live guide; aistudio.google.com Live API `tools`, `capabilities` and the `gemini-4-live` model page; alibabacloud.com Qwen3.8-Omni-Flash-Realtime.
- **lab-os (origin/main, read only):** `config/models.yaml`, `docs/dev/voice-models.md`, `src/lab_os/tools/robot.py` (control and STOP), `src/lab_os/ai/task_loop.py` (header), `src/lab_os/ai/speech.py` (grep), `docs/plan/ideas.md` and `docs/plan/builder-vision.md` (grep), GPU by grep (RTX 5070).
- **Failed:** the YouTube captions of the livestream (yt-dlp HTTP 429; the timedtext links gave empty files), so I did not watch or read the demos first-hand. No source found for the "1–3 s" tester claim or for the name-labeling demo. The OpenAI Developer Community thread and X posts were not opened directly (only through roundups).
