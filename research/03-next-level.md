# The next level for lab-os in 2027 (research of 2026-12-15)

Research only. Nothing here is a plan or a decision. A cloud agent wrote it overnight with no questions to the builder. It does not repeat `01-existing-work.md`; it points to it where a topic overlaps.

**How to read the marks.**
- **Verified:** I saw the fact on the live page (GitHub pages, raw files, the GitHub API or PyPI) on 2026-12-15. The link follows.
- **Search only:** only search-result summaries gave the fact. This session could not open most news sites, openai.com, arxiv.org or huggingface.co, so many facts have this mark. The link is the source that the summary named.
- **Speculation:** my own opinion or estimate.

Star counts and last-push dates come from the GitHub search API on 2026-12-15. The lab GPU is the RTX 5070 with 12 GB (from `docs/plan/ideas.md`).

**Form of each item:** source → the lab-os feature → what the lab gets → cost and effort (coding sessions of about 2 hours) → maturity → the first step.

## Top findings

1. **"OpenAI's recent skydive" is real: Skydive, released 2026-12-14** in the ChatGPT macOS app. It streams the live screen and audio to the model (GPT-6.1 Terra) instead of screenshots. OpenAI says it is 17× faster than the earlier computer use, 26× at the fastest setting. It stops for review before messages and deletions. It has no developer API, and it runs on macOS only.
2. **The lesson from Skydive and GPT-Live for lab-os: stream, do not take turns.** A fast front model listens, watches and talks without pauses; a slower back model thinks and calls the tools on a separate path. lab-os can copy this split with its existing tools and safety layer (item A1).
3. **MuJoCo Playground 1.0 trains an SO-101 cube-pick policy in simulation and runs the same policy on the real arm** (Apache-2.0, 2,402 stars, push 2026-12-14). It is the cheapest sim-to-real path for so101-white. It keeps its own calibration files: never use it on the green arms.
4. **lab-os already has world-model policies in reach:** LeRobot 0.6.0 added VLA-JEPA (a V-JEPA 2 world model during training, a 2B Qwen3-VL backbone) and FastWAM. VLA-JEPA is the realistic world-model test on the RTX 5070. Big world models (Cosmos 3 Nano 16B, Genie 4) do not fit the lab.
5. **No new open VLA beats the current plan on 12 GB.** SmolVLA stays the local choice (no SmolVLA 2 exists). π0.5 LoRA needs more than 22.5 GB and GR00T N1.7 LoRA needs a 16 GB card and a trick: rent a GPU for training.
6. **Open full-duplex voice with tools exists, but it is not ready for the lab:** NVIDIA NemotronLabs VoiceChat 11B (2026-08) allows 5 tools at most and no interruption during a tool call. For offline speech, Kyutai Pocket TTS runs faster than real time on two CPU cores (MIT code, 10,599 stars).
7. **MCP 2026-07-28 removed the session handshake and made Tasks and MCP Apps official extensions.** MCP Apps can show a robot's planned move as a small page inside the AI client.
8. **Cheap bodies are mature:** XLeRobot ($660, or about $250 more for an SO-101 + LeKiwi owner), LeKiwi base kit (about $180), Reachy Mini ($399/$499), AmazingHand (under €200), tactile pads from $44.

## A. Faster and stronger assistant interaction

### A1. "Fast front, slow back": the GPT-Live and Skydive pattern
- **Source.**
  - **Skydive** (OpenAI, 2026-12-14). It sends a continuous video of the desktop and live voice audio to GPT-6.1 Terra, which clicks and types while you watch. One report says that it is a new inference mode of that model, not a new model. You can guide or stop it at any time. It pauses before it sends a message or deletes a file. It is for Pro and Business Premium users on macOS; Windows is "soon". OpenAI has not published latency in milliseconds or success rates; the 17× and 26× numbers are about reaction speed. A hands-on tester saw "silly mistakes". (Search only: [CNBC](https://www.cnbc.com/2026/12/14/openai-rolls-out-skydive-lets-users-control-computer-by-talking-to-it.html), [MacRumors](https://www.macrumors.com/2026/12/14/openai-skydive-real-time-mac-control/), [OpenAI on X](https://x.com/OpenAI/status/2132557295125139942), [MacStories](https://www.macstories.net/stories/openais-skydive-redefines-computer-use-again/), [Latent Space](https://latent.space/p/ainews-template-substack-style-6ccd999f58f86e89/), [OpenAI page](https://openai.com/index/meet-skydive/).) It comes from OpenAI's purchase of Sky, the Mac app (announced 2025-10-23).
  - **GPT-Live** (OpenAI's third voice system, engineering post of 2026-08-03). It removes the turn detector from the audio path: the voice model listens and speaks at the same time. Hard questions and tool use go to a frontier model on a separate asynchronous path, so the talk does not stop. OpenAI rewrote the media front end in Go (from Python asyncio); the new p95 frame timing equals the old p50. (Search only: [OpenAI engineering post](https://openai.com/index/continuous-voice-interaction-with-gpt-live/), [API post](https://openai.com/index/introducing-gpt-live-1-in-the-api/).) `01-existing-work.md` gives the price of `gpt-live-1.1`.
  - **Research on the same split:** a duplex front model emits a "delegate" token and a short filler phrase; a text back model runs the tool; the result returns to the front model. The authors report 92–97 % tool-call recall. (Search only: [arXiv 2609.19334](https://arxiv.org/pdf/2609.19334); related: [Context Spanning, arXiv 2609.33443](https://arxiv.org/pdf/2609.33443), [Duopra, arXiv 2611.25773](https://arxiv.org/pdf/2611.25773).)
- **The lab-os feature.** A "front voice" in the brain: a realtime voice model (GPT-Live 1.1, `gpt-realtime-2.1-mini` or Gemini Live) holds the conversation. It has one tool, "ask the brain", that sends the request to today's chat path (the persona, the project tools, the robot tools, the safety layer). While the brain works, the front voice says what it does ("Moving the white arm to home."), and the person can interrupt with "stop" at any time. A "stop" from the person goes to STOP directly, not through the back model.
- **What the lab gets.** The assistant answers in well under a second and never goes silent during a long tool call. This is the "100 % faster" feeling that the builder saw in Skydive, with lab-os's own tools and limits.
- **Cost and effort.** 4–6 sessions for a first version behind a setting, because the voice pipeline, the room arbitration and the four input modes already exist (`docs/plan/ideas.md` → "Voice: an existing framework instead of our own pipeline?"). Running cost: GPT-Live 1.1 is about $0.05 a minute of talk plus the back model.
- **Maturity.** The cloud models are production APIs. The pattern is new in papers (2026-09 to 2026-11). Speculation: the hard part is the hand-off rules (what the front voice may say before the brain confirms a move).
- **First step.** Write a one-page design: which words go straight to STOP, what the front voice may say about a move before the safety layer answers, and how one conversation stays one conversation. Then test with `gpt-realtime-2.1-mini` on the fake arm.

### A2. "Live eyes": the assistant watches the arm, not snapshots
- **Source.** Skydive's main change is a continuous video stream instead of screenshots (search only, sources above). The Gemini Live API takes streaming audio, video and text in and returns speech; its function calls are non-blocking by default (search only: [Cekura overview](https://www.cekura.ai/blogs/gemini-live-api), [developersdigest](https://www.developersdigest.tech/voice-agents/gemini-live-api); the model names `gemini-3.8-live` and `gemini-4-live` differ between sources and I could not check Google's own page).
- **The lab-os feature.** During a supervised task, the brain sends one camera (the stand camera) at a low frame rate to a live model. The person asks "Did it grip the cube?" and the model answers from the live picture. Today's `camera_snapshot` stays for the tools.
- **What the lab gets.** A strong demo for visitors: the assistant comments on what the arm does while it moves. It also catches a missed grasp sooner.
- **Cost and effort.** 2–3 sessions after A1. Video tokens cost more than audio: measure before demos. Privacy: show a clear "Watching" sign on the page while the stream runs.
- **Maturity.** Gemini Live video input is a production feature (search only). OpenAI's video input for GPT-Live: not confirmed.
- **First step.** Send 1 frame a second from the fake simulated camera to Gemini Live for 10 minutes; record the cost and the answer delay.

### A3. A local full-duplex voice (watch, do not build yet)
- **Source.**
  - **NVIDIA NemotronLabs VoiceChat 11B** (2026-08): the first open full-duplex speech model with tool calls; about 450 ms turn-taking; weights on Hugging Face; a container with a WebSocket interface. Limits: at most 5 tools per session; the user cannot interrupt during a tool call; Full-Duplex-Bench v3 argument accuracy only 44.2 %. No VRAM figure found. (Search only: [arXiv 2609.21967](https://arxiv.org/html/2609.21967v1), [model card](https://huggingface.co/nvidia/NVIDIA-NemotronLabs-VoiceChat-11B), [code branch](https://github.com/NVIDIA-NeMo/Speech/tree/nemotron-labs-voicechat); NVIDIA-NeMo/Speech: 18,842 stars, Apache-2.0, verified.)
  - **Kyutai:** no successor to Moshi found in 2026. **Pocket TTS** (2026-01, about 100M parameters, faster than real time on two laptop CPU cores, weights CC-BY-4.0) is the useful part (kyutai-labs/pocket-tts: 10,599 stars, MIT code, push 2026-12-14, verified). Moshi's last push is 2026-09-09; Unmute's is 2026-09-09.
  - **Sesame CSM-1B** (Apache-2.0, 14,768 stars): last push 2025-05-27. Nothing new from Sesame found in 2026.
  - **Measured local stack:** Daily measured an all-open stack on one RTX 5090 at about 508 ms P50 voice-to-voice (STT 19 ms, LLM first byte 171 ms, TTS 108 ms). Search only, through a vendor blog: [Dograh](https://www.dograh.com/hub/blogs/build-voice-agent-local-open-source-models). Most guides with Whisper + Ollama + Piper report 1–2 s.
  - **Open "speech in, tool call out" models** are too big for 12 GB: Salesforce SOV-Omni-1-Mini (2026-12-03, Apache-2.0, 31.4B, one 80 GB H100), Fish Audio Realtime1-Mini-Thinker (35B-A3B). Search only.
- **The lab-os feature.** The offline lite mode (already an idea) with Pocket TTS on the CPU, so the GPU stays free for robot policies.
- **What the lab gets.** A voice that works with no internet, which the builder's "another room, no internet" check asks for (`docs/plan/builder-vision.md`).
- **Cost and effort.** 2 sessions to try Pocket TTS beside Kokoro. A local full-duplex model: wait until a model fits 12 GB.
- **Maturity.** Pocket TTS: active and popular. Full-duplex open models: research quality.
- **First step.** Run Pocket TTS on the lab desktop's CPU with a persona sentence; compare the first-audio delay with today's TTS.

### A4. Skydive itself for the lab's computers
- **Source.** Skydive (above): macOS only, ChatGPT Pro, no API.
- **The lab-os feature.** None now. The brain runs on Linux and Windows machines. OpenAI's computer-use tool in the Responses API exists for GPT-6 models, with "fast" and "ultrafast" processing tiers (search only: [computer use guide](https://developers.openai.com/api/docs/guides/tools-computer-use), [ultrafast mode](https://developers.openai.com/api/docs/guides/ultrafast-mode)).
- **What the lab gets.** Speculation: when a Windows version or an API comes, it fits vision part 3 ("computers and software"). Until then, nothing.
- **Cost and effort.** 0 now.
- **First step.** Check in 2027-Q1 whether Skydive reached Windows or the API.

## B. Long-term memory

### B1. A lab memory that the assistant writes and reads
- **Source.** mem0 (70,510 stars, Apache-2.0, push 2026-12-11), Graphiti (33,557 stars, Apache-2.0, push 2026-12-14), Letta (25,742 stars, Apache-2.0, push 2026-10-18), all verified. Benchmark numbers disagree by tens of points between vendors; one independent paper ran all of them under one protocol (LongMemEval: Mem0 64.4, Zep 43.2, Letta 31.6). Search only: [Leto, arXiv 2611.33005](https://arxiv.org/pdf/2611.33005), [why scores do not compare](https://agentsystems.blog/agent-memory-benchmark). In a small independent run, Mem0 saved a session in 3.3 s and Graphiti in 53 s. `01-existing-work.md` also names AMP1+'s plain "workspace folder".
- **The lab-os feature.** "Remember this": the assistant keeps facts about projects, people's preferences (with consent), device quirks and decisions, and uses them in later conversations. Start with plain files in the place's config folder (one Markdown file per topic, the AMP1+ way); add mem0 only when search gets slow.
- **What the lab gets.** The "J.A.R.V.I.S. knows the lab" feeling (vision part 1) and fewer repeated explanations.
- **Cost and effort.** 2–3 sessions for the file version with "remember", "forget" and "what do you remember about X" tools; 2 more for mem0.
- **Maturity.** Libraries mature; benchmarks unreliable.
- **First step.** Add a read-only "memory" folder to one place's config and a tool that lists and reads it.

### B2. Spatial memory for the Raspbot ("Where did you see my keys?")
- **Source.** NVIDIA ReMEmbR: each memory is a caption embedding plus the robot's position and time, in a vector database; then an LLM answers "where" and "when" questions. Real test: 25 minutes of driving in an office. (NVIDIA-AI-IOT/remembr: 367 stars, push 2026-08-24, licence not stated in the API, verified. Paper: search only, [USC blog](https://rasc.usc.edu/blog/remembr/).) An "Industrial ReMEmbR" follow-up (2026-10) makes captions only on demand.
- **The lab-os feature.** The Raspbot drives a loop, captions frames with a small VLM on the brain, and stores caption + AprilTag position + time. "Where did you last see the red cube?" answers with a place and a photo.
- **What the lab gets.** A visitor demo that shows memory, not only control.
- **Cost and effort.** 4–5 sessions, after the Raspbot has positions (AprilTags; `01-existing-work.md` → "The Raspbot works alone").
- **Maturity.** Research code from NVIDIA; check the licence file first.
- **First step.** Read the ReMEmbR licence and data format; log captions + time only (no position) during one Raspbot drive.

## C. World models

### C1. VLA-JEPA and FastWAM inside LeRobot (the practical world-model test)
- **Source.** LeRobot added three world-model policies in 0.6.0: VLA-JEPA, LingBot-VA and FastWAM (search only, [npaka overview](https://note.com/npaka/n/n7776f13be5ef?hl=en)). Verified in LeRobot's docs on `main`:
  - **VLA-JEPA** ([docs](https://github.com/huggingface/lerobot/blob/main/docs/source/vla_jepa.mdx)): Qwen3-VL-2B backbone + DiT action head; a V-JEPA 2 video world model adds a "predict the future" loss during training only, so inference costs no more. `policy.freeze_qwen=true` trains only the action head. The paper trained on 8 GPUs. Original code: ginwind/VLA-JEPA (641 stars, Apache-2.0, ECCV 2026, verified).
  - **FastWAM** ([docs](https://github.com/huggingface/lerobot/blob/main/docs/source/fastwam.mdx)): starts from Wan2.2-TI2V-5B; imagines video in training, predicts actions directly at run time; its text encoder alone takes about 11 GB (it can run on the CPU). The docs show `lerobot-rollout --robot.type=so101_follower`. yuantianyuan01/FastWAM: 1,701 stars.
  - LeRobot 0.7.0 also gave π0.5 optional real-time chunking and "MEM" memory ([releases](https://github.com/huggingface/lerobot/releases), verified).
  - Community SO-101 checkpoints exist for VLA-JEPA (several on Hugging Face, search only); none shows a measured success rate.
- **The lab-os feature.** A world-model entry in the policy comparison that the training project already runs (SmolVLA ~30 % on 50 episodes, `FEATURES.md`). Same data, same task, VLA-JEPA with a frozen backbone.
- **What the lab gets.** A real answer to "do world models help our arm?" on the lab's own GPU, with no new framework. The builder's "surprise an expert" goal gets one measured result.
- **Cost and effort.** 2–3 sessions to set up training and rollout (training time not known: speculation, one or more nights on the 5070). It runs through the training set's LeRobot, so the green-arm rules apply; a policy run on so101-white through lab-os is easier.
- **Maturity.** Integrated in the official library; few public results.
- **First step.** Train VLA-JEPA with `freeze_qwen=true` on the existing 50-episode dataset for a short run; record GPU memory and step time.

### C2. V-JEPA 2-AC planning ("imagine, then move")
- **Source.** Meta V-JEPA 2-AC: a 300M action-conditioned predictor on a frozen V-JEPA 2 encoder, trained on 62 hours of DROID video, planned pick-and-place on Franka arms in two new labs with no data from those labs (search only: [paper](https://arxiv.org/abs/2506.09985)). V-JEPA 2.1 (2026-03) has better dense features and faster planning. facebookresearch/vjepa2: 4,996 stars, MIT, push 2026-10-29, verified; the repo lists 2.1 checkpoints from 80M to 2B. Follow-ups: facebookresearch/jepa-wms (534 stars), Slot-JEPA, RoboJEPA (search only). The repo gives no GPU memory or planning time. Speculation from the paper (not re-checked today): planning takes seconds per step, so it is not for smooth motion.
- **The lab-os feature.** A research page: give the arm a goal photo, the world model searches action sequences in its latent space, and the page shows the predicted outcome before the safety layer allows a slow move.
- **What the lab gets.** An "expert-surprising" demo and a thesis-size research question. Not a daily tool.
- **Cost and effort.** 8–12 sessions, plus SO-101 video data (the SO-101 is not a Franka; fine-tuning the predictor is needed). High risk.
- **Maturity.** Research code, active.
- **First step.** Run the repo's energy-landscape notebook on recorded so101-white video and see if the predictor tells "gripper moved left" from "right".

### C3. Big world models: Cosmos 3, Genie 4
- **Source.** NVIDIA Cosmos 3 (2026-05-31): Nano 16B and Super 64B; about 96 GB VRAM for Nano in BF16; weights under OpenMDW-1.1; DROID robot policies. Cosmos 3 Edge (4B, 2026-07) targets Jetson AGX Orin, Thor and RTX PRO 6000; a community INT4 build runs as a VLM on an Orin Nano 8 GB at about 2.7 GB. (Search only: [technical report](https://research.nvidia.com/labs/cosmos-lab/cosmos3/technical-report.pdf), [model matrix](https://docs.nvidia.com/cosmos/latest/cosmos3/model_matrix.html), [INT4 build](https://huggingface.co/ubr-physical-ai/Cosmos3-Edge-INT4-AWQ). NVIDIA/cosmos: 12,615 stars, verified.) Genie 4 (DeepMind, 2026-10-27): trusted testers only, no weights (search only: [Techstrong](https://techstrong.ai/articles/google-deepmind-opens-genie-4-world-model-research-preview/)).
- **The lab-os feature.** Speculation: Cosmos 3 Edge as a "describe and predict" VLM on a Jetson; Cosmos on a rented GPU to make extra training video. Genie 4: nothing until access opens.
- **What the lab gets.** Little now. These need data-center GPUs.
- **Cost and effort.** Edge test: 2 sessions on a Jetson, if the lab has one. Otherwise skip.
- **Maturity.** Production-grade from NVIDIA, but wrong size for the lab.
- **First step.** None now; check the Edge model when a Jetson Orin Nano is on the desk.

## D. VLAs and robot models

### D1. The VLA choice for one 12 GB GPU (update of the current plan)
- **Source, verified unless marked.**
  - **SmolVLA**: still the local choice. No SmolVLA 2 found; community checkpoints use LeRobot 0.7.1 (search only).
  - **π0.5 (openpi)**: inference > 8 GB, LoRA fine-tuning > 22.5 GB, full > 70 GB ([openpi README](https://github.com/Physical-Intelligence/openpi)). π0.6 and π0.7 have no open weights; the Pi API beta (2026-10-13) is the route (search only). Inference fits the 5070; training does not.
  - **GR00T N1.7**: one project fine-tuned it with LoRA on a 16 GB RTX 5080 only by training the small state/action encoder and decoder (about 0.33B parameters); default fine-tuning ran out of memory ([robocurve/gr00t-n1.7-so-101](https://github.com/robocurve/gr00t-n1.7-so-101), search only). NVIDIA says 40 GB+ for full fine-tuning.
  - **FLUX 3 Action** (7B world-action model, SO-101 LoRA guide): the guide gives no VRAM figure; it uses BF16 and activation checkpointing ([so101-lora.md](https://github.com/black-forest-labs/flux-action/blob/main/docs/so101-lora.md), verified).
  - **Gemini Robotics-ER 2** (2026-07-30): pointing, trajectories and task progress through the Gemini API; the Gemini Robotics 2 VLA is partner-only (search only: [Gemini API robotics docs](https://ai.google.dev/gemini-api/docs/robotics-overview)). `01-existing-work.md` says "Gemini 4 Hydrogen" replaced it in 2026-11; I could not confirm that name.
  - **LeRobot 0.7.1** added the Praxis-1 and NAT VLA policies (verified, releases page).
- **The lab-os feature.** One "policy bench" record per model: the same 50 episodes, the same task, success rate, GPU memory, step time. Train big models on a rented GPU (one H100 for a night), run them on the 5070.
- **What the lab gets.** A clear, repeatable answer to "which model for our arm" that a future student can extend.
- **Cost and effort.** 1 session per model to set up; rented GPU about one night per model (price not checked).
- **Maturity.** All official or well used, except FLUX 3 Action (256 stars, new).
- **First step.** Write the bench record format (one YAML per run) in the training project's notes.

### D2. An open-model robot agent harness
- **Source.** uni-robot-agent (Open-RUA, 709 stars, MIT, push 2026-12-13, verified; paper search only: [arXiv 2611.01560](https://arxiv.org/pdf/2611.01560)). One harness gives open-weight models the same robot tools in simulation and on real arms; Codex and Claude Code runtimes; hybrid mode with π0.5 or GR00T. It has no SO-101 support and no MCP (verified on its README). Hebbian RUA (in `01-existing-work.md`) is the SO-101 one.
- **The lab-os feature.** Borrow the evaluation idea: run lab-os's MCP robot tools against the MuJoCo SO-101 scene with several models (closed and open) and score them.
- **What the lab gets.** A number for "which AI drives our arm best", and a way to try a local model with no cost per call.
- **Cost and effort.** 3–4 sessions, after E1.
- **Maturity.** New (2026-11) but active.
- **First step.** Read its task and score format; write three SO-101 tasks in the same form.

## E. Simulation and sim-to-real

### E1. MuJoCo Playground 1.0: train in simulation, run on so101-white
- **Source.** google-deepmind/mujoco_playground (2,402 stars, Apache-2.0, push 2026-12-14, verified). Playground 1.0 ships full sim-to-real examples; SO-101 and YAM are supported in sim and real ([launch post](https://x.com/the_real_btaba/status/2119836780971348194), search only). Verified on the [deploy folder](https://github.com/google-deepmind/mujoco_playground/tree/main/mujoco_playground/tasks/manipulation/pick_cube/so101/deploy): `SO101PickCubeVision` trains with RSL-RL PPO from the wrist camera, with calibration-error randomization; the same command deploys in `--mode=sim` or `--mode=real`; logs replay in Rerun. The [real-robot folder](https://github.com/google-deepmind/mujoco_playground/tree/main/mujoco_playground/robots/so101/real) uses `rustypot`, writes its own `so101_calibration.json` under `.local/`, and recommends the `so101-bringup` skill.
- **The lab-os feature.** A "Learned in simulation" skill for so101-white: train the cube pick overnight on the 5070, then run it through lab-os with the soft limits, STOP and one controller at a time.
- **What the lab gets.** A robot skill with **zero** human demonstrations. It is a strong visitor story ("it learned this in a simulated world last night").
- **Cost and effort.** 3–5 sessions: 1 to train and replay in sim, 1–2 to wrap the policy as a lab-os controller, 1 for the real test. Hardware: none new.
- **Maturity.** Official DeepMind project, active.
- **Warnings (hard rules).** Its calibration and bring-up write files and can run `calibrate.py` (see `01-existing-work.md`, item 7). Never point it at the green arms. Run it in its own uv project, not inside lab-os's environment. Its own control loop drives the arm directly: in lab-os, run the policy through the brain's safety layer instead, or treat a direct run as "a session that makes a real robot move" (ask the builder first).
- **First step.** In a separate folder, train `SO101PickCube` (state-only, faster) and replay it with `--mode=sim`. Record the training time on the 5070.

### E2. The other simulators (for comparison)
- **Source, verified.** Isaac Lab (8,868 stars, push 2026-12-15; licence shown as "other"); Genesis (genesis-world, 30,430 stars, Apache-2.0, push 2026-12-14); ManiSkill (mani-skill/ManiSkill, 3,590 stars, Apache-2.0, last push 2026-08-04, slower); LeRobot's own sim mode (`--robot.type=sim`, in `01-existing-work.md`).
- **The lab-os feature.** None beyond E1 for now. Isaac Lab fits only if Isaac Capture (teleop) is adopted, because both need the NVIDIA stack.
- **What the lab gets.** Speculation: MuJoCo is the best match (light, CPU-friendly, SO-101 model in Menagerie, used by LeRobot and Google's plugin).
- **First step.** None; revisit if E1 fails.

## F. On-device and edge

### F1. Edge hardware prices for 2027
- **Source.** Jetson Orin Nano Super developer kit about $399; Jetson AGX Thor developer kit now $5,499 (launch price $3,499); T4000 module $2,999 in bulk, no developer kit (search only: [NVIDIA Jetson FAQ](https://developer.nvidia.com/embedded/faq), [Hackster](https://www.hackster.io/news/nvidia-tells-resellers-to-open-jetson-agx-thor-developer-kit-orders-at-3-499-06e8cbf52441)). ExecuTorch-TensorRT on the Orin Nano (ACT 26 ms, SmolVLA 120 ms) is in `01-existing-work.md`.
- **The lab-os feature.** The "Jetson next to the arm" idea stays on the Orin Nano. Thor is out of a student budget.
- **What the lab gets.** No new choice; the price check confirms the current idea.
- **First step.** Check whether the lab's Jetsons exist and are Orin Nano 8 GB.

## G. Agent protocols

### G1. MCP 2026-07-28
- **Source.** The 2026-07-28 specification: no `initialize` handshake and no `Mcp-Session-Id` (stateless); Tasks moved to an official extension (`tasks/get`, `tasks/update`); MCP Apps (interactive pages in sandboxed iframes) became an official extension; server-to-client elicitation and sampling are replaced by multi-round-trip requests; roots, sampling and logging are deprecated for at least 12 months. (Search only: [MCP blog](https://blog.modelcontextprotocol.io/posts/2026-07-28/), [AAIF](https://aaif.io/blog/mcp-2026-changes-the-rules); modelcontextprotocol/modelcontextprotocol: 9,922 stars, push 2026-12-15, verified.) lab-os uses the `mcp>=2.3,<3` Python SDK, and `src/lab_os/ai/outside.py` defaults to protocol `2025-06-18` (verified in the repo).
- **The lab-os feature.**
  1. Keep the MCP server current with the SDK (stateless requests suit several AI clients at once).
  2. An MCP App "move preview": when an AI asks to move an arm, the client shows a small lab-os page with the planned pose and an "Allow" button. This is the "Say before moving" idea with a standard user interface.
  3. Long moves and policy runs as MCP Tasks (start, poll, cancel).
- **What the lab gets.** Any MCP client (Claude, ChatGPT, Codex) shows lab-os's preview and approval the same way.
- **Cost and effort.** 1 session to check the SDK and the clients; 3–4 for the MCP App preview.
- **Maturity.** Ratified specification; client support for MCP Apps varies (not checked per client).
- **First step.** List which of the lab's AI clients support MCP Apps and the Tasks extension.

### G2. A2A for "several assistants"
- **Source.** A2A v1.0 (2026-04), accepted by the Agentic AI Foundation (the same foundation as MCP) on 2026-08-17; 150+ supporting organizations (search only: [AIwire](https://www.hpcwire.com/aiwire/2026/04/09/linux-foundation-a2a-protocol-marks-one-year-with-broad-enterprise-and-cloud-adoption/)). a2aproject/A2A: 26,968 stars, Apache-2.0, verified.
- **The lab-os feature.** Speculation: the builder wants several assistants (one on a robot task, one designing, one coordinating; `docs/plan/builder-vision.md`). A2A is the standard way for agents to hand work to each other; MCP stays the way to reach the robots.
- **What the lab gets.** Little before May 2027. The brain's own device state and "one controller per robot" rule already do the important part.
- **Cost and effort.** 0 now; 3–4 sessions if the "several assistants" idea becomes a plan.
- **First step.** None now. Keep the name in mind for the "several assistants" discussion.

## H. Bodies: hands, touch, mobile bases, humanoids

### H1. Touch for the SO-101 gripper
- **Source.** Search only: [overview with prices](https://www.ay-robots.com/blog/en/tactile-sensing-for-low-cost-arms). AnySkin/WowSkin fingertip for SO-100/101 jaws about $128 (raunaqbhirangi/anyskin: 92 stars, last push 2024-11, MIT, verified); TNA001-AI `lerobot_tactile` gripper add-on about $44 (listed in [lerobotdepot](https://github.com/maximilienroberti/lerobotdepot)); FlexiTac array about $30 a unit ([project](https://flexitac.github.io/)); DIGIT about $355.
- **The lab-os feature.** A touch reading on the Diagnostics card and a "gripped / slipped" signal for the AI tools and the policy data.
- **What the lab gets.** Fewer failed grasps (`01-existing-work.md` names grasp instability as the main VLA failure on SO-101). A new sensor kind for the plug-in system.
- **Cost and effort.** $44–$128 per gripper; 2–3 sessions for a reader and a card.
- **Maturity.** Hobby and research grade.
- **First step.** Buy one low-cost pad for so101-white (never the greens) and log its values during 20 grasps.

### H2. AmazingHand
- **Source.** pollen-robotics/AmazingHand (2,624 stars, Apache-2.0 code, CC BY 4.0 design, push 2026-04-23, verified): 8 DoF, 4 fingers, Feetech SCS0009 servos, under €200, serial bus driver or Arduino; kits from Seeed and WowRobo ([README](https://github.com/pollen-robotics/AmazingHand), verified). No LeRobot support named.
- **The lab-os feature.** A new plug-in "hand" with the shared-joint idea extended to fingers; Quest hand tracking drives the fingers.
- **What the lab gets.** A strong visitor demo (your hand moves the robot hand) at low cost.
- **Cost and effort.** Under €200 + printing; 4–6 sessions (driver, page, Quest hand mapping).
- **First step.** Read the BOM sheet; check that the Feetech serial bus works with the existing driver code.

### H3. Cheap mobile manipulators: LeKiwi and XLeRobot
- **Source.** LeKiwi is in LeRobot (host on a Pi, client on a laptop; 0.7.1 changed its key teleop to `--teleop.type=composite`, verified on the releases page). Seeed 12 V LeKiwi base kit about $179–$203 (search only: [Seeed](https://www.seeedstudio.com/Lekiwi-Kit-p-6501.html)). XLeRobot (Vector-Wangel/XLeRobot: 5,945 stars, Apache-2.0, push 2026-12-08, verified): two arms on a mobile base, about $660 (€680); about $250 for owners of SO-101 + LeKiwi parts; assembled versions $999+ (search only: [repo](https://github.com/Vector-Wangel/XLeRobot)).
- **The lab-os feature.** A "mobile arm" plug-in: so101-white on a LeKiwi base, driven like the Raspbot plus the arm.
- **What the lab gets.** A robot that brings things to visitors. It also travels home after May 2027 ("buying one or two robots may be possible", builder vision).
- **Cost and effort.** $200–$250 + a Pi; 5–8 sessions (LeKiwi's host/client already exists in LeRobot).
- **Maturity.** Official LeRobot robot (LeKiwi); very active community (XLeRobot).
- **First step.** Read LeRobot's LeKiwi page and list which parts of lab-os's Raspbot plug-in it can reuse.

### H4. Reachy Mini as a body for the persona
- **Source.** Reachy Mini (Pollen / Hugging Face): $399 Lite, $499 wireless on the product page (earlier $299/$449), about 90 days delivery; 7,500+ shipped; conversation is the most-used app; app store on Hugging Face Spaces (search only: [Hugging Face blog](https://huggingface.co/blog/reachy-mini), [Jeff Geerling test](https://www.jeffgeerling.com/blog/2026/testing-reachy-mini-hugging-face-robot/)). pollen-robotics/reachy_mini: 1,720 stars, Apache-2.0, push 2026-12-14; reachy_mini_conversation_app: 375 stars, push 2026-12-12 (verified).
- **The lab-os feature.** J.A.R.V.I.S. or the Lab Assistant gets a small head on the desk: it turns to the speaker (room arbitration already knows the nearest screen), nods while it listens, and looks at the arm it moves.
- **What the lab gets.** A physical face for the assistant. It is cheap, works at home, and makes A1's fast voice feel alive.
- **Cost and effort.** $399–$499; 3–4 sessions for a plug-in that only moves the head (no arms, low risk).
- **Maturity.** Shipping product with an active SDK.
- **First step.** Read the SDK's head-pose API; write the plug-in against a fake head first.

### H5. Humanoid kits
- **Source.** Berkeley Humanoid Lite (under $5,000; HybridRobotics/berkeley-humanoid-lite: 2,380 stars, MIT, push 2026-03-10, verified); ToddlerBot (under $6,000 BOM; hshi74/toddlerbot: 816 stars, MIT, push 2026-11-16, verified); Hugging Face open humanoid (about $2,500 base kit; one source only); Asimov DIY kit about $15,000 (search only: [buyer guide](https://petronellatech.com/blog/open-source-humanoid-robot-buyers-guide/)).
- **The lab-os feature.** None before May 2027. Speculation: a humanoid costs more than all the lab's arms and needs months of build time.
- **What the lab gets.** Nothing now; XLeRobot (H3) gives most of the visitor effect for a tenth of the price.
- **First step.** None.

## Searched, found nothing (or nothing usable)

- **A developer API or Windows/Linux version of Skydive:** none as of 2026-12-15.
- **A Kyutai or Sesame successor model in 2026:** none found (only Pocket TTS and Hibiki-Zero from Kyutai).
- **A local speech-to-speech model with tools that fits 12 GB:** none found.
- **SmolVLA 2:** does not exist.
- **Open π0.6 / π0.7 weights:** not released.
- **Genie 4 weights or open access:** none.
- **A VLA benchmark on a 12 GB consumer card:** none found.
- **"Gemini 4 Argon / Hydrogen" on Google's own pages:** search found no Google page; only secondary sources name them.

## Ranked top 10

| # | Item | Why it ranks here | Sessions |
|---|---|---|---|
| 1 | **A1 Fast front, slow back voice** (the Skydive/GPT-Live lesson) | The builder asked for it; it uses all of today's tools; every visitor feels it. | 4–6 |
| 2 | **E1 MuJoCo Playground on so101-white** | A real skill with zero demonstrations, official code, no new hardware. | 3–5 |
| 3 | **C1 VLA-JEPA in the policy comparison** | The cheapest real world-model result on the lab's own GPU and data. | 2–3 + training nights |
| 4 | **B1 Lab memory (files first)** | The core of "J.A.R.V.I.S. knows the lab"; small and safe. | 2–3 |
| 5 | **H4 Reachy Mini as the persona's head** | Cheap, travels home, low risk, big effect with A1. | 3–4 + $399–$499 |
| 6 | **G1 MCP 2026-07-28 + "move preview" MCP App** | Keeps the AI door current; a standard approval step before moves. | 1 + 3–4 |
| 7 | **A2 Live eyes on the arm** | Skydive's streaming idea applied to robots; a strong demo after A1. | 2–3 |
| 8 | **H1 Touch on the white gripper** | Attacks the main grasp failure for under $130. | 2–3 |
| 9 | **H3 LeKiwi base for so101-white** | A mobile arm that goes home after graduation; official LeRobot robot. | 5–8 + ~$250 |
| 10 | **D1 Policy bench (rented training, local run)** | Turns every new VLA into one comparable number for the next student. | 1 per model |

Not in the top 10, on purpose: big world models (C3), V-JEPA planning (C2, research-size), humanoids (H5), A2A (G2), a local full-duplex model (A3, wait), Skydive itself (A4, no API).

## Method note

- About 40 web searches (most "extended"), 12 page reads (GitHub pages and raw files only: openpi, vjepa2, mujoco_playground, uni-robot-agent, AmazingHand, flux-action, LeRobot releases and docs), about 40 GitHub API calls for stars, pushes and licences.
- This session could not open openai.com, arxiv.org, huggingface.co or most news sites (blocked by the session's network settings). All facts from those sites are marked "search only". Before a decision, open the OpenAI Skydive and GPT-Live pages and the Hugging Face model cards directly.
- Not checked: VRAM for NemotronLabs VoiceChat, VLA-JEPA training on 12 GB, MuJoCo Playground training time on the RTX 5070, MCP Apps support per client, GPU rental prices.
