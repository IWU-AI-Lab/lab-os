# 11. Near-human conversation with the lab's assistant

Research only, 2026-12-15. Nothing here is a plan or a decision. "Verified" means that I opened the page, the paper's abstract, the model card or the source code. "Unverified" means search text only.

## Top ideas
1. **The room's echo canceller:** the brain removes its own voice from every microphone, also when the answer plays on another device. Without this, full duplex cannot work in the lab.
2. **The reflex layer:** a local turn predictor plays the persona's recorded "mm-hm", "go on" and "okay" in under 300 ms. The words of substance follow.
3. **"Wait" holds the arm in under 300 ms:** "wait", "go on", "slower" and "a bit left" act on a moving arm through a local path, not through a model.
4. **The arm starts before the sentence ends:** when a request is clear, the arm does only moves that it can undo (it opens the gripper, it looks). It commits at the end of the turn.
5. **The robot's state as a live stream into the conversation:** the assistant talks while the arm works and says only what really happened, at the moment it happens.
6. **Who talks to whom:** the assistant knows when a person talks to it and when people talk to each other, with no wake word. It hands the object to the person who asked.
7. **A local full-duplex core for the room with no internet:** a 4B "duplex text" model on the lab desktop, between streaming speech-to-text and a CPU voice.
8. **The conversation bench:** recorded lab conversations played into the brain, and numbers for "human-like", also the arm's real stop time.

## What lab-os does today (the baseline)
I read `src/lab_os/hub/voice.py`, `src/lab_os/ai/speech.py`, `turn.py`, `wake.py`, `src/lab_os/web/voice.js`, `voice-worklet.js`, `docs/dev/voice-models.md` (on `origin/main`), issue #675 and `docs/dev/GOTCHAS.md`.

- **The pipeline is half duplex.** The page sends 16 kHz audio in 50 ms pieces (`voice-worklet.js`). The brain hears the wake word itself (openWakeWord). It transcribes, asks the chat model, and speaks sentence by sentence. Only the wake word or the mic button stops a spoken answer (FEATURES.md, quick jobs 57 and 83).
- **The end of a question:** Smart Turn v3.2 runs on the brain after 0.3 s of quiet (`turn.py`), so a question ends about 0.3 s after the last word. Otherwise the page's 2 s silence watch ends it.
- **The wait:** the brain's log of 2026-11-24 shows **about 4 s from the end of the question to the first word** (GOTCHAS line 641). `tts-1-hd` alone needs 2.0 to 3.1 s for a sentence (`voice-models.md`). Kokoro on the lab desktop's CPU makes a whole sentence in 0.33 to 0.53 s (`voice-models.md`).
- **The assistant hears itself.** The page plays answers with Web Audio (`decodeAudioData`, `createBufferSource` in `voice.js`), not through a WebRTC connection. Chrome's echo canceller has removed only WebRTC peer audio from the microphone (W3C log and WebRTC samples issue, unverified; Chrome proposes an `echoCancellation: "all"` mode for desktop Chrome 141, the [chromestatus API](https://chromestatus.com/api/v0/features?q=echoCancellation), verified as "Proposed"). The brain already ignores its own wake word in an answer by matching text (`said_phrase()` in `voice.py`). **A sound that plays on another device (the Command Center's Plays On, issue #457) cannot be removed by any browser.**
- **Each turn's timing is already logged** (`TurnTiming` in `voice.py`: detected, ended, words, first text, first audio, playing). This is a good start for the bench (idea 8).

## "OpenAI's recent skydive": found
**Skydive is real.** OpenAI released it on 2026-12-14 in the ChatGPT macOS app for Pro and Business Premium users (verified: [TechCrunch](https://techcrunch.com/2026/12/14/openais-skydive-offers-high-speed-voice-controlled-computer-use/), [Silicon Republic](https://www.siliconrepublic.com/machines/openai-skydive-gpt-6-live-ai-chatgpt-google-gemini-2026-launch); [MacRumors](https://www.macrumors.com/2026/12/14/openai-skydive-real-time-mac-control/) and [Bloomberg](https://www.bloomberg.com/news/articles/2026-12-14/openai-s-skydive-will-let-users-control-computers-by-voice-at-human-speed) unverified). The facts that matter for lab-os:
- The model gets a **live video feed of the whole desktop**, not screenshots, and the voice goes in as audio tokens (Silicon Republic, verified).
- OpenAI says 17× faster than earlier computer use, and up to 300 clicks a minute (26×) in the fastest mode (TechCrunch, verified).
- **OpenAI rebuilt safety for real time:** a fast probe reads the model's internal activations and flags a risk; a second, slower reasoning system reviews only the flagged cases (TechCrunch, verified). The check is two-stage because a check before each step was too slow.
- An engineer: "The model, the network, and the client all have to perform at incredible speeds. If any one of them is slow, the entire system slows down." (TechCrunch, verified.)

**The lesson for lab-os:** stream everything on one clock (sound, cameras, robot state), and put a fast check in front of a slow check. Ideas 3 and 5 use this. Skydive has no API, so lab-os cannot use Skydive itself.

## What the field reached by December 2026 (measured numbers)
| What | Number | Source |
|---|---|---|
| People: the gap between turns | Mean +208 ms; mode 0 ms; each language's mode between 0 and 200 ms | [Stivers et al. 2009, PNAS](https://pmc.ncbi.nlm.nih.gov/articles/PMC2705608/) (verified) |
| GPT-Live (cloud) | The model starts 800 ms after the end of the line. **Measured at the listener: 2,445 ms median** to the content answer, because the audio's round trip through OpenAI's service took about 1,367 ms. A tool call added 0.9 to 1.1 s in every architecture | [arXiv 2611.19118](https://arxiv.org/abs/2611.19118) (verified abstract) |
| Pipecat and LiveKit cascades, same test | 2,616 ms and 3,090 ms median. With default settings they stopped at almost every "ok" from the caller, and took an "ok" as an agreement in 3 of 15 and 2 of 15 calls | same (verified abstract) |
| Thinking Machines interaction model (research preview, 2026-05) | 0.40 s turn-taking; GPT-realtime-2.0 1.18 s; Gemini 3.1 Flash Live 0.57 s; 200 ms micro-turns of audio and video | [VentureBeat](https://venturebeat.com/technology/thinking-machines-shows-off-preview-of-near-realtime-ai-voice-and-video-conversation-with-new-interaction-models) (verified) |
| Moshi (open) | 160 ms in theory, 200 ms in practice | [arXiv 2410.00037](https://arxiv.org/abs/2410.00037) (verified) |
| Haru-4B (open, Apache-2.0, 2026-11) | 133 ms frames; 65.2 ms p50 end to end on an M1 Max with int8 (the authors); framing adds up to 133 ms; "about 12 GB" of NVIDIA GPU memory. A base model: it does not follow instructions | [model card](https://huggingface.co/higurashi-ai/Haru-4B), [blog](https://blog.higurashi.ai/melte/haru4b/) (verified) |
| NemotronLabs VoiceChat 11B (open) | 448 ms turn-taking, 480 ms after an interruption; tool calls; tested on H100 | [model card](https://huggingface.co/nvidia/NVIDIA-NemotronLabs-VoiceChat-11B) (verified) |
| An all-local cascade on one RTX 5090 | 508 ms p50 voice to voice at the server (speech-to-text 19 ms, LLM 171 ms, TTS 108 ms); about 250 ms more at a WebRTC client | [Daily](https://www.daily.co/blog/building-voice-agents-with-nvidia-open-models/) (verified) |
| Voice agents with tools under real disfluency | Best Pass@1 0.600 (GPT-Realtime); the fastest system needed 4.25 s on tool tasks | [FDB-v3, arXiv 2604.04847](https://arxiv.org/abs/2604.04847) (verified) |
| A full-duplex robot (MIRA, Astribot S1) | 2.20 s to the first sound; 466 ms from "speech started" to the abort command | [arXiv 2609.24547](https://arxiv.org/html/2609.24547) (verified) |
| Too-fast turn ends | The fastest end-of-turn setting cut 45.0 % of pauses in the middle of a turn; the balanced setting 17.8 % | [Ermis Voice, arXiv 2612.12906](https://arxiv.org/abs/2612.12906) (verified abstract) |

**The conclusion:** a cloud model alone cannot give sub-300 ms at the listener's ear. The network round trip is larger than the target. The first sound must come from the lab's own computer. The cloud (or a local model) gives the words of substance a moment later. Also, the hard problem for "talk and act" is not speed: it is to act correctly when the person corrects themselves (FDB-v3, [Duopra, arXiv 2611.25773](https://arxiv.org/abs/2611.25773): most failures happen before the tool runs, verified abstract).

## The target architecture: one conversation clock for the room
"A fast model in front, a slow model behind" is one part of this. The full design has **four loops on one clock in the brain**. Every stream is on the same timeline: each microphone, each speaker's output, each robot's state, each camera's events and each model's output. The brain makes a decision every 20 ms.

| Loop | Runs where | Time scale | Decides |
|---|---|---|---|
| **0. Room audio** | Brain CPU, each microphone | 10–20 ms | Removes the assistant's own voice (idea 1). Is a person talking? Which one? From where? |
| **1. Reflex** | Brain CPU, no network | 50–250 ms | Who has the turn next (prediction, not silence). A backchannel now? The person talks over the assistant: lower its volume, then stop or continue? Motion reflexes: "wait", "slower" (ideas 2, 3). |
| **2. Conversation** | Cloud live model (GPT-Live) or local duplex core (idea 7) | 0.3–2.5 s | The words of substance. It starts on partial words (speculative). It gets robot state as silent context (idea 5). |
| **3. Deliberation and action** | The brain's tools, the safety layer, AI tasks, a backend model | 1 s – minutes | Robot moves, camera looks, plans. Early, undo-able moves (idea 4). Two-stage check (Skydive): the fixed limits first, then a slower reviewer. |

**The rule between the loops:** a lower loop never waits for a higher loop. Loop 1 can always stop speech and motion. Loop 2 can never claim a robot fact that loop 3 did not report.

### Latency budget per stage
Today = measured in lab-os. Target = what the evidence says is possible on the lab's hardware (RTX 5070 12 GB, CPU on the brain).

**Path A: the first sound (a backchannel or "Okay,")**
| Stage | Today | Target | Evidence |
|---|---|---|---|
| Microphone to brain | 50 ms pieces + Wi-Fi | 20 ms pieces + Wi-Fi: 25–40 ms | `voice-worklet.js` (`PIECE = 800`) |
| Echo removal + voice detection | None | 10–20 ms | WebRTC AEC3 works in 10 ms frames ([livekit-rtc `apm.py`](https://github.com/livekit/python-sdks/blob/main/livekit-rtc/livekit/rtc/apm.py), verified) |
| End of turn | 300 ms of quiet + Smart Turn (~10–65 ms) | Predicted before the quiet: 0–200 ms after the last word | Stivers (208 ms mean); MaAI VAP predicts the next speaker continuously ([MaAI](https://github.com/MaAI-Kyoto/MaAI), verified); Smart Turn "as little as 10 ms on some CPUs" ([README](https://github.com/pipecat-ai/smart-turn), verified) |
| Make the sound | 2–3 s (`tts-1-hd`) | 0 ms: recorded clips in the persona's voice | Cached TTS audio in [SayWhen, arXiv 2611.31101](https://arxiv.org/abs/2611.31101) (verified abstract) |
| Brain to speaker, play | Unknown | 20–40 ms | Estimate |
| **Total** | **about 4 s** | **150–300 ms** | |

**Path B: the first words of substance**
| Stage | Today | Target (local / cloud) | Evidence |
|---|---|---|---|
| Speculative start | None | Start at the predicted end: 505 ms saved on average, 28.4 % more computation | [Endpoint Anticipation, arXiv 2606.13450](https://arxiv.org/abs/2606.13450) (verified abstract) |
| Final words | 0.39–0.51 s after the end (OpenAI transcribe) | Streaming: under 100 ms | Daily: 19 ms p50 (5090) |
| First token | Cloud chat model | Local 4B: about 100–350 ms (estimate for the 5070); cloud: 0.8 s + network | Daily 171 ms p50 (30B Q4, 5090); Duplex-Text-2 15.9 ms per 80 ms tick on H200 ([card](https://huggingface.co/Trelis/Duplex-text-2), verified) |
| First audio | 2.0–3.1 s (`tts-1-hd`) | 100–290 ms | Magpie streaming 101 ms p50 (Daily, 5090); Pocket TTS "~200 ms" on CPU ([README](https://github.com/kyutai-labs/pocket-tts), verified), 286 ms on one EPYC thread ([small TTS bench](https://erogol.com/small_tts_bench/), verified) |
| **Total** | **about 4 s** | **0.5–0.8 s local; about 1–2.5 s cloud, hidden behind path A** | |

**Path C: speech acts on a robot**
| Stage | Today | Target | Evidence |
|---|---|---|---|
| "Wait" spoken → the arm holds | Only the STOP button | ≤ 300 ms after the end of the word | lab-os's openWakeWord fires "~0.1 s before the last sound" (`TurnTiming` docstring); MIRA: 466 ms to dispatch only |
| A voice starts during a move → the arm slows | None | ≤ 100 ms | Voice detection frames (10–20 ms) |
| A robot event → the assistant can say it | Only as a tool's result | ≤ 200 ms into the model's context | GPT-Live `session.thinking.append` ([delegation guide](https://developers.openai.com/api/docs/guides/live-delegation.md), verified) |
| A tool call | Waits for the end of the turn | Starts 1.1–2.0 s before the end of the turn | [Heard Enough to Act, arXiv 2610.34653](https://arxiv.org/abs/2610.34653) (verified abstract) |

### Local versus cloud
- **Local (always):** loops 0 and 1, the recorded clips, the motion reflexes, the robot-state stream. They need no network, so they work in "another room, with no internet" (`docs/plan/builder-vision.md`).
- **Cloud (when online):** loop 2 with GPT-Live 1.1 ($0.05 a minute active, $0.02 standby; [model page](https://developers.openai.com/api/docs/models/gpt-live-1.1), verified). GPT-Live has backchannel and interruption policies in its prompt ([prompting guide](https://developers.openai.com/api/docs/guides/live-prompting.md), verified). **GPT-Live takes no pictures:** "The Live audio frontend does not accept images directly" (delegation guide, verified). Gemini Live takes video at most 1 frame a second (Google docs, unverified). So the "eyes" must be local events (idea 5).
- **Local loop 2 (offline):** idea 7.

### What to build first
1. **The bench (idea 8), 2 sessions.** Without numbers, each change is a guess. It also measures today's 4 s.
2. **The echo canceller (idea 1), 3–4 sessions.** Full duplex needs it. Nothing in loops 1–2 works in the room without it.
3. **The reflex layer (idea 2), 2–3 sessions.** It gives the biggest change that a visitor feels (4 s → under 0.3 s to the first sound) with the present pipeline.
4. **"Wait" (idea 3), 2 sessions plus the builder's review.** A safety rule: its pull request stays open.
5. Then GPT-Live (or #675's choice) as loop 2, with the robot-state stream (idea 5).
6. Then ideas 4, 6 and 7.

---

## 1. The room's echo canceller
- **Inspiration:** WebRTC's AEC3 needs the "far end" signal (what the speaker plays). Normally only the device that plays has it. In lab-os, **the brain makes every sound that every device plays.** So the brain is the one place that has both every microphone and every speaker's signal.
- **What a person can do that they could not before:** talk over the assistant anywhere in the room to stop or correct it ("no, the other arm"), with no wake word, also when the answer plays on the Newline or the ceiling speakers across the room. Today the assistant hears its own voice, so it cannot listen while it speaks.
- **How it uses lab-os:** `hub/voice.py` already knows which device plays each answer (`plays_on`, `outputs()`) and has each microphone's stream (`VoiceLink.on_audio`). The design:
  1. **Same device:** play the answer through a WebRTC audio track from the brain, or use `echoCancellation: "all"` if the lab's Chrome has it. Then Chrome's own canceller removes it.
  2. **Another device:** the brain runs AEC3 for each microphone, with the sound sent to the speaker that this microphone hears as the reference. `livekit-rtc`'s `AudioProcessingModule` (Apache-2.0, Python, 10 ms frames) gives AEC3 without the rest of LiveKit.
  3. **The delay:** the startup sound already plays on every device. Play it on each speaker in turn, and the brain measures each speaker-to-microphone delay and loudness.
  4. **A learned check:** MaAI's two-channel voice detector "can tell who is actually talking even when one speaker's voice leaks into the other's microphone" (channel 1: the microphone; channel 2: the assistant's own audio).
- **The crazy version:** the startup sound gives a delay table between every speaker and every microphone. From it, the brain knows where the devices stand. Then the arrival time of a voice at several microphones gives where a person stands. "The arm nearest to me" and "hand it to me" use that place.
- **Evidence:** Chrome's AEC removes only WebRTC peer audio (W3C log, WebRTC samples issue; unverified). The `echoCancellationMode` proposal, desktop Chrome 141, status "Proposed" (chromestatus API, verified). [livekit-rtc `apm.py`](https://github.com/livekit/python-sdks/blob/main/livekit-rtc/livekit/rtc/apm.py) (verified; repo 394 stars, push 2026-12-15, Apache-2.0). [MaAI](https://github.com/MaAI-Kyoto/MaAI) (verified; 173 stars, MIT code, push 2026-11-28; English VAP and backchannel models `vap_en_kyoto` and `vap_bc_en` are MIT on Hugging Face, verified).
- **Cost and effort:** 3–4 sessions. $0.
- **The main risk:** each device has its own sample clock. Over a long answer the clocks drift, and a linear echo canceller loses track. The ceiling speakers through the Extron panel add an unknown delay. Mitigation: short answers re-align at each sentence; the learned two-channel check covers what AEC leaves.
- **First experiment (one day):** record the desk microphone while the Newline plays 10 answers. Run AEC3 on the recording offline, with the sent WAV as the reference. Measure the echo left (dB) and how often Smart Turn and the voice detector fire on the assistant's own voice, with and without AEC.
- **New.**

## 2. The reflex layer: the persona's own sounds in under 300 ms
- **Inspiration:** people answer within 200 ms because they predict the end of a turn and start with a short sound. MaAI predicts the next speaker and the time of a backchannel continuously, on a CPU. SayWhen uses cached TTS audio for speech before the end of the turn. A route-guidance robot in a mall used VAP to time a short "preface" ([arXiv 2607.23204](https://arxiv.org/abs/2607.23204), verified abstract): fixed and contextual prefaces both cut the first delay; a fixed filler becomes unnatural over time.
- **What a person can do that they could not before:** talk to J.A.R.V.I.S. with a natural rhythm. It says "mm-hm" while you explain, it answers "Right," as you finish, and it lets you pause in the middle of a thought without cutting you off. Today you wait about 4 s in silence after each question.
- **How it uses lab-os:** the greeting already works this way: a WAV recorded once for each voice and kept in `recordings/greetings/` (`voice.py`). Record 30–50 short clips for each persona in the same way (acknowledgements, backchannels, "One moment.", "Stopped."), in the persona's own voice (Kokoro `bm_fable` or #675's choice). MaAI's VAP and backchannel models run beside Smart Turn on the brain's CPU. The hub's core already shows listening and speaking: it can show the backchannel too.
- **The rule (from the Spanish study):** a backchannel or an "ok" from the person, said over the assistant, is never an answer. "Shall I move the arm?" followed by an "okay" in the overlap is not a yes. Only a full turn counts.
- **The crazy version:** collaborative completion. When the person searches for a word ("put it next to the… the…"), the assistant offers it quietly ("the gripper?"), as a colleague does. VAP sees the held turn; the language model offers the most likely word.
- **Evidence:** MaAI (verified, above). Smart Turn v3.2 (verified). [Stivers 2009](https://pmc.ncbi.nlm.nih.gov/articles/PMC2705608/) (verified). SayWhen (verified abstract). [arXiv 2611.19118](https://arxiv.org/abs/2611.19118) on backchannels taken as answers (verified abstract).
- **Cost and effort:** 2–3 sessions. $0.
- **The main risk:** a wrong backchannel sounds worse than silence. A backchannel over the person's words can sound like an interruption. Start with "Use moderate backchannels", the same setting GPT-Live recommends.
- **First experiment (one day):** run MaAI's English VAP on 10 recorded lab questions (the wake-word recordings already exist, `hub/wake_clips.py`). Compare the time it predicts the end with Smart Turn's time and with the true end.
- **New.**

## 3. "Wait": spoken words that act on a moving arm in under 300 ms
- **Inspiration:** MIRA bounds "physical commitment to a short, interruptible prefix": each step predicts 50 frames and commits only the first 15 (0.5 s). On an interruption, delayed commands are refused. Its abort still took 466 ms to dispatch. [Hi Robot](https://arxiv.org/abs/2502.19417) takes situated feedback during a task ("that's not trash", verified abstract).
- **What a person can do that they could not before:** talk to the arm as to a co-worker while it moves. "Wait" holds it. "Go on" continues the same move. "Slower" lowers the speed cap during the move. "A bit left" or "higher" moves the target a small, fixed step. Today only the STOP button stops a move, and nothing changes a move while it runs.
- **How it uses lab-os:** the brain already runs openWakeWord for each microphone in 80 ms chunks (`ai/wake.py`), and it fires about 0.1 s before the last sound of the phrase (`TurnTiming` docstring). Add a few local word models (or sherpa-onnx open-vocabulary keywords) to the same path. STOP's freeze-and-hold, the speed cap, the soft limits and one controller at a time already exist (`SAFETY.md`). The move tools run waypoints (`_run` in `tools/robot.py`): commit short pieces, as MIRA does, so a hold never fights a long committed path.
- **Better approach to:** the spoken stop phrase ("freeze all motor functions", round 1, `04-sci-fi.md`). That idea sent one phrase through the transcriber and called it slow. This one is a local path with a measured budget (≤ 300 ms), with hold and resume (not only STOP), and with corrections during the move. STOP stays the button.
- **The crazy version:** the arm reacts like a person. When a voice starts near the arm during a move, the arm slows to 30 % within 100 ms, before any word is known. Then it holds ("wait"), continues ("okay, go on") or takes the correction ("more to the left… there").
- **Evidence:** [MIRA](https://arxiv.org/html/2609.24547) (verified). Hi Robot (verified abstract). openWakeWord timing from lab-os's own code (verified).
- **Cost and effort:** 2 sessions, plus the builder's review. $0. **This changes a safety rule: its pull request stays open for the builder (`AGENTS.md`).**
- **The main risk:** a false "go on" from another person continues a move. Rule: "go on" only resumes within 10 s, only from the person who said "wait" (idea 6), and only to the same target. A false "wait" is safe (the arm holds).
- **First experiment (one day):** on the fake arm (`--fake`), log the time from the end of a spoken "wait" (marked in the recording) to the fake arm's hold event, for 50 tries by two people, with the hub playing an answer at the same time.

## 4. The arm starts before the sentence ends
- **Inspiration:** "Heard Enough to Act" marks the earliest point where a request is actionable. For correct calls, its model leads a turn-end cascade by 1.8–2.0 s in its own domains and 1.1 s on τ²-bench (verified abstract). SayWhen: "Speaking early turns a prediction into an irreversible public commitment"; it only speaks early what later words cannot make wrong (verified abstract). The same rule fits motion.
- **What a person can do that they could not before:** say "pick up the red cube and put it in the bowl", and see the arm open the gripper and turn its camera to the red cube while you still say "…in the bowl". The answer and the real grasp start the moment you stop. The robot feels like a helper who anticipates, not a machine that waits.
- **How it uses lab-os:** `speech.py` already gets the words so far from Gemini's Live hearing (`on_words`). A small model reads the partial words every 200 ms and proposes a tool call. **Only moves that can be undone start early:** open the gripper, rise to `ready`, turn the arm camera (`arm_camera.py`) or the Raspbot's camera, run `find_object`. The grasp, the move to the bowl and every drive start only at the end of the turn, under today's rules. A speculative backend answer starts at the predicted end (Endpoint Anticipation: 505 ms saved on average).
- **The crazy version:** every robot in the room looks as you name things. You say "the cup by the door": the Raspbot's camera turns to the door, and the Command Center highlights the camera that sees it, before you finish the sentence.
- **Evidence:** [arXiv 2610.34653](https://arxiv.org/abs/2610.34653), [arXiv 2611.31101](https://arxiv.org/abs/2611.31101), [arXiv 2606.13450](https://arxiv.org/abs/2606.13450) (verified abstracts).
- **Cost and effort:** 3–4 sessions. $0. Extra model cost: small (partial-word calls to a cheap model).
- **The main risk:** it conflicts with "the assistant says the robot and the goal before the robot moves" (`SAFETY.md`, AI Tasks; the "Say before moving" idea). A camera turn is a move. The builder decides which early moves are allowed. Keep early moves slow, small and inside the soft limits.
- **First experiment (one day, no robot moves):** record 30 lab requests. Stream the partial words into a cheap model. Log when it first proposes the correct tool and arguments, against the end of the turn. Report the lead time and the false starts.
- **New.**

## 5. The robot's state as a live stream into the conversation
- **Inspiration:** Skydive watches a live video, not screenshots. GPT-Live has silent context events (`session.thinking.append`, `session.commentary.append`) and says: "Report an action as complete after the tool or service confirms success" (delegation guide, verified). [Context Spanning, arXiv 2609.33443](https://arxiv.org/abs/2609.33443) injects backend text into a duplex model "in a single forward pass inside the real-time frame budget" (verified abstract).
- **What a person can do that they could not before:** talk with the assistant during a 30 s robot task. Ask "is it holding it?" and get the answer at once, from the arm's real state. Hear "Got it." at the moment the gripper closes on the cube, and "I lost it. Trying again." at the moment the load drops. Today the assistant is silent during a tool call, and it can only report a tool's result after the call.
- **How it uses lab-os:** the brain already has every fact: joint positions and load (Diagnostics), the gripper's "held" state (`robot.py`), the Raspbot's distance and motion, the activity list, the AI task's steps (#659), the camera detectors (`find_object`, `colour_search`). Publish them as short, time-stamped event lines (5–10 a second at most) into loop 2's silent context. Speech about a robot may only quote these lines.
- **Better approach to:** "Fast front, slow back voice" (round 1 03 A1 and ideas.md). That design gave the front voice one `ask_lab` tool, so the front had to ask and wait, and it could say things the robot did not do. Here the brain pushes the truth to the front all the time: no round trip for "what is it doing?", and every robot claim has an event behind it.
- **The crazy version:** live commentary for visitors on every screen and in the Quest, in time with the motion, and the assistant sees a bad grasp (an off-centre load, the object slipping in the camera) and says so before the visitor does.
- **Evidence:** GPT-Live docs (verified). Context Spanning (verified abstract). Skydive (verified, above).
- **Cost and effort:** 2–3 sessions on top of loop 2. Running cost: GPT-Live's minutes; event text is small.
- **The main risk:** too many events make the assistant talk too much. Send changes only, and tell the model to speak an event only when asked or when it ends a step.
- **First experiment (one day):** with the fake arm, run one "pick the cube" program. Write its event lines to a file with times. Feed the file to GPT-Live as `thinking.append` while a person asks "what are you doing?" at random times. Count wrong claims.

## 6. Who talks to whom: many people, no wake word
- **Inspiration:** in multi-party talk, gaze and head direction are the main cues for who is addressed ([BEARING, arXiv 2611.31735](https://arxiv.org/abs/2611.31735), verified abstract: a sound's direction raised speaker accuracy from 54 % to 74 %). A robot counted a person as talking to it when the person spoke while looking at it; with lip movement this gave 95 % precision (Bielefeld study, unverified). Trelis Duplex-Text-2 takes speaker tags and stays quiet during sidebars: 100 % addressed and 87.5 % sidebar-silent on 8 probes (a small test; [card](https://huggingface.co/Trelis/Duplex-text-2), verified).
- **What a person can do that they could not before:** two students talk with each other in front of the hub, and the assistant stays out. One of them turns to the screen and says "open the cameras", with no wake word, and it does. It keeps each person's request apart ("You asked for the arm; she asked for the Raspbot."). Today every request needs "hey Jarvis", and the assistant does not know that two people talk.
- **How it uses lab-os:** many screens already have a microphone, and the brain picks the nearest one (quick job 70). Add: (1) a speaker label for the session only, from streaming diarization ([Nemotron-3-Diarization](https://huggingface.co/nvidia/Nemotron-3-Diarization): up to 8 speakers, 0.32 s buffer at the lowest recommended setting, verified); (2) "this person faces this screen" from the screen's webcam (head direction, no identity); (3) the words. Loop 1 decides "addressed or not"; loop 2 gets the speaker tags. Store no voice or face data after the session.
- **The crazy version:** **the handover to the person who asked.** "Hand it to me": the brain knows which voice said it, where that voice came from (idea 1's room map) and which face it was, and the arm offers the object toward that person. This is the builder's handover hint (round-1 feedback), with the conversation part solved.
- **Evidence:** BEARING (verified abstract); [address as continuous levels, arXiv 2607.15648](https://arxiv.org/abs/2607.15648) (verified abstract: gaze and backchannels relate to address); Nemotron-3-Diarization (verified); Duplex-Text-2 (verified). The face-recognition sign-in in `ideas.md` is about identity; this needs no identity.
- **Cost and effort:** 4–6 sessions. A $30 USB webcam for a screen that has none.
- **The main risk:** false starts in a loud demo room. Keep the wake word on public venues. Begin with "facing the screen" + "speaking" + "no other person speaking" only.
- **First experiment (one day):** one screen with a webcam. Log a head-direction flag (MediaPipe face landmarks) and the voice detector during 20 minutes of normal lab talk. Count how often the simple rule would have fired wrongly and rightly.
- **New.**

## 7. A local full-duplex core for the room with no internet
- **Inspiration:** Duplex-Text-2 (Apache-2.0, 2026-12) is a 4B "duplex text" model on a fixed 80 ms clock: it ends turns itself, thinks silently in short pieces, calls tools while it listens, and takes speaker tags. BF16 needs 7.84 GB of GPU memory and 15.9 ms per tick on an H200. Voice tool decisions: 94.42 % on 789 live tries (card, verified). It needs streaming speech-to-text in front and streaming TTS behind. Haru-4B is a true speech-to-speech duplex model that fits "about 12 GB", but it is a base model that does not follow instructions (verified).
- **What a person can do that they could not before:** have a full-duplex conversation (interruptions, backchannels, turn prediction, tool calls) with the assistant in a room with no internet: the builder's "another room, no internet" check. Today the offline plan is a turn-by-turn cascade (1–2 s or more).
- **How it uses lab-os:** the lab desktop (RTX 5070, 12 GB). Streaming speech-to-text on the GPU; the duplex core on the GPU; Pocket TTS on two CPU cores (MIT code, ~200 ms first audio, verified); MaAI and Smart Turn on the CPU. The core's tools are the brain's tools through the same safety layer. The persona's prompt and voice stay.
- **Better approach to:** the offline lite mode (ideas.md "Voice beyond push-to-talk": faster-whisper + Piper; round 1 03 A3 "watch, do not build yet"). Round 1 found no local duplex model with tools that fits 12 GB. Duplex-Text-2 is the first one I found that fits.
- **The crazy version:** the lab's own duplex model. Trelis trained 200M and 1.2B duplex models from random weights on 10,747 hours of speech (Apache-2.0; [duplex-1-200m](https://huggingface.co/Trelis/duplex-1-200m), verified: "not a usable assistant"). Fine-tune a small one on the lab's own recorded conversations (with consent), so that J.A.R.V.I.S. has the lab's rhythm on a laptop.
- **Evidence:** cards above (verified). The GPU speed on a 5070 is not measured (unverified).
- **Cost and effort:** 3–5 sessions. $0. Install it in a separate venv, never in the `lerobot` env.
- **The main risk:** the GPU is shared. SmolVLA training uses about 8 GB of 12 GB (`docs/plan/log.md`). The core cannot run during training or a policy run. The model is new (released 2026-12-06) and small tests only.
- **First experiment (one day):** in a scratch venv, run Duplex-Text-2 in BF16 and INT4 on the 5070 with recorded lab transcripts paced at 80 ms. Measure the milliseconds per tick (it must stay under 80) and the GPU memory.

## 8. The conversation bench: numbers for "human-like"
- **Inspiration:** Full-Duplex-Bench measures pause handling, backchannels, smooth turn-taking and interruptions (v1.0), overlap with side conversations and room speech (v1.5), live multi-turn tests with an AI examiner (v2) and tool use under disfluency (v3) ([repo](https://github.com/DanielLin94144/Full-Duplex-Bench), 381 stars, push 2026-11-21, verified). The Spanish study measured at the listener's side and found that the frameworks' own timing was 9 % (Pipecat) and 22 % (LiveKit) too short (verified abstract). OpenAI's guide: "Measure acknowledgments such as 'I'm checking' separately from the answer the caller needs" ([voice agents guide](https://developers.openai.com/api/docs/guides/voice-agents.md), verified).
- **What a person can do that they could not before:** see one number go down after each change ("the median gap is now 240 ms"), instead of a feeling in the lab. The builder can show the numbers to an expert.
- **How it uses lab-os:** the bench plays recorded conversations into the brain as a fake page through `/ws/voice` (the test mode, `--simulate`, already makes fake screens), with the fake arm. A second track records the room at a microphone for the listener-side time. `TurnTiming` already logs each step. Store the clips under `config/local/` (not in git).
- **The numbers (with targets):**
  | Metric | Target | Human or field reference |
  |---|---|---|
  | Gap from the end of the person's turn to the first sound | median ≤ 300 ms | people: mean 208 ms (Stivers) |
  | Gap to the first word of substance | median ≤ 800 ms | GPT-Live at the listener: 2,445 ms |
  | Cuts in the middle of a turn (pauses taken as the end) | ≤ 10 % | 17.8–45.0 % (Ermis) |
  | Backchannels taken as an answer or as an interruption | 0 | Cascades: 3 of 15 calls (Spanish study) |
  | Talk over the assistant → it stops | ≤ 300 ms; 100 % | VoiceChat: 480 ms, 100 % |
  | Side conversation → the assistant stays quiet | ≥ 95 % | FDB v1.5 scenario |
  | "Wait" → the arm's speed is zero (from the arm's own positions) | ≤ 300 ms | MIRA: 466 ms to dispatch only |
  | Robot claims with no event behind them | 0 | GPT-Live guide's rule |
- **The crazy version:** a timing test at a visitor event. Visitors hear short exchanges in the same voice, where a person or the assistant gives the answer, and say which one is the machine. If they cannot tell from the timing, that is a result an expert notices (the builder's goal "surprise an expert").
- **Evidence:** above (verified).
- **Cost and effort:** 2–3 sessions. $0 (the stop test needs the real arm and the builder present).
- **The main risk:** recordings of people need their consent. Use the builder's own voice and synthetic voices first.
- **First experiment (one day):** play 20 recorded questions into today's pipeline in the test mode. Print today's numbers for the first four metrics. This is the baseline for every other idea.
- **New.**

---

## Cut list
- **Replace everything with GPT-Live:** cut. Measured at the listener, it answered in 2,445 ms median (the network round trip, about 1.4 s), and it takes no pictures. It is loop 2, not the whole system.
- **A local speech-to-speech duplex model as the main voice now (Haru-4B, PersonaPlex-7B, NemotronLabs VoiceChat 11B):** cut for now. Haru does not follow instructions; PersonaPlex needs a gated licence and has no tools; VoiceChat was tested on H100, and its card says that argument accuracy and end-to-end tool execution "remain areas for improvement" (verified). Idea 7 uses a text core instead.
- **RightNow Duplex v0:** cut. 1.0 s median to first audio, and "one caller per GPU" ([card](https://huggingface.co/RightNowAI/duplex-v0), verified).
- **Pipecat or LiveKit as the new pipeline:** cut (ideas.md already compared them). New evidence: with default settings they stopped at almost every backchannel.
- **LiveKit's turn detector:** cut. It reads only text, so it cannot hear tone, and its licence is the LiveKit Model License ([card](https://huggingface.co/livekit/turn-detector), verified). Smart Turn (built) and MaAI (audio) fit better.
- **A USB speakerphone with hardware echo cancelling:** cut as "buy product X". It only cancels its own speaker, not the Newline's.
- **The arm nods as a backchannel:** cut. A moving arm as a social signal adds risk and no use. The hub's core can show it.
- **Sub-100 ms TTS from tiny models (the small TTS bench's 3–92 ms models):** cut as the main voice. The bench measures speed, not quality; the persona's voice matters more. Recorded clips (idea 2) give 0 ms where it counts.
- **Emotion in the voice from the robot's state:** cut. A gadget with no use.
- **Thinking Machines' interaction model:** watch only. Best numbers (0.40 s, audio and video together), but a research preview with no public access (verified, VentureBeat).
- **Sesame:** nothing new found in 2026 (CSM-1B, 2025). **Meta:** only an experimental full-duplex demo in its app (help page, unverified). **Hume EVI:** not researched in depth.
- **Skydive for the lab's computers:** no API, macOS only (round 1 04, still true).

## Method
- **Repo read:** `src/lab_os/hub/voice.py`, `ai/speech.py`, `ai/turn.py`, `ai/wake.py`, `ai/voices.py`, `web/voice.js`, `web/voice-worklet.js`, `tools/robot.py` (move functions), `SAFETY.md`, `FEATURES.md` (voice rows), `docs/plan/builder-vision.md`, `docs/plan/ideas.md` (headings; voice sections in full; grep for nudge, backchannel, duplex, diarization, addressee, gaze, speculative), `docs/dev/voice-models.md` and GOTCHAS on `origin/main`, issue #675 and its comment, round 1 (`00-morning-digest.md` in full; grep of 01–07 for voice topics; 03 A1–A4 and 07 §6 read).
- **Searches (WebSearch):** OpenAI Skydive December 2026; Skydive safety probe; open full-duplex speech model 2026; VAP and MaAI backchannel 2026; speculative response before the user finishes; robot verbal interruption during execution; Chrome `echoCancellation` "all" / "remote-only"; streaming TTS first audio 2026; Daily local voice agent RTX 5090; Gemini Live video frames; Sesame 2026; Meta full duplex 2026; addressee detection multi-party robot; GPT-Live latency measured.
- **Pages opened (WebFetch or curl):** TechCrunch and Silicon Republic on Skydive; OpenAI's GPT-Live engineering post and API post; OpenAI developer docs as Markdown (`live`, `live-delegation`, `live-conversations`, `live-prompting`, `voice-agents`, `voice-latency-cost`, `custom-voices`, `gpt-live-1.1`, Live forks reference); Hugging Face cards (Haru-4B, NemotronLabs VoiceChat 11B, RightNow Duplex v0, Duplex-Text-2, Trelis duplex-1-200m and 1.2b, Nemotron-3-Diarization, LiveKit turn detector) and the HF API (model lists, MaAI licences); the Haru blog; Daily's NVIDIA post; MIRA's HTML paper; the small CPU TTS bench; VentureBeat on Thinking Machines; Stivers 2009 on PMC; Chrome's native echo cancellation post; chromestatus API; arXiv API abstracts (2410.00037, 2503.04721, 2503.01174, 2502.19417, 2602.06053, 2604.04847, 2606.13450, 2607.03093, 2607.15648, 2607.23204, 2609.19334, 2609.21967, 2609.24547, 2609.33443, 2609.34973, 2610.34653, 2611.06982, 2611.19118, 2611.25773, 2611.31101, 2611.31735, 2611.37659, 2611.40424, 2612.12906). GitHub with `gh api`: MaAI, smart-turn, livekit/agents, livekit/python-sdks (`apm.py` source), kyutai-labs (moshi, unmute, delayed-streams-modeling, pocket-tts READMEs), higurashi-ai/Haru, NVIDIA/personaplex README, pipecat, Full-Duplex-Bench README.
- **Failed:** pnas.org (403; used PMC). `nvidia/personaplex-7b-v1` card (gated). OpenAI's GPT-Live API post shows its 0.798 s figure only in a chart; I took the 0.8 s from the external paper, which matches it. The Bielefeld gaze study, Bloomberg and MacRumors were not opened.
- **Not run:** no model, no lab-os code, no robot. Every speed on the lab's hardware is an estimate until the first experiments run.
