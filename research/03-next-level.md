# The next level for lab-os in 2027 (research of 2026-12-15)

Research only. Nothing here is a plan or a decision. A cloud agent wrote it overnight with no questions to the builder.

**How to read the marks.** "Verified" means that I saw the fact on the live page or in the GitHub API on 2026-12-15, and the link follows. "Search only" means that only search-result summaries gave the fact (many news sites were blocked in this session, so I could not open them). "Speculation" is my own opinion. Star counts and last-push dates come from the GitHub search API on 2026-12-15.

**Form of each item:** source → the lab-os feature → what the lab gets → cost and effort (sessions of about 2 hours) → maturity → the first step.

## Top findings

1. **"OpenAI's recent skydive" is real: Skydive, released 2026-12-14** in the ChatGPT macOS app. It streams the live screen and audio to the model and acts in real time, 17× faster than ChatGPT's earlier computer use (26× at the fastest setting). It stops for review before messages and deletions. There is no developer API for it.
2. **The lesson from Skydive and GPT-Live for lab-os: stream, do not take turns.** One fast front model keeps talking and watching; a slower back model thinks and calls tools. lab-os can copy this split with its existing tools.
3. **MuJoCo Playground 1.0 trains an SO-101 cube-pick policy in simulation and runs it on the real arm** (Apache-2.0, 2,402 stars). This is the cheapest sim-to-real path for so101-white. It has its own calibration files: never use it on the green arms.
4. **A world model that fits the lab exists only at small scale.** V-JEPA 2-AC (300M predictor, MIT code) and small "world action models" fit a 12 GB card. Cosmos 3 Nano (16B) needs about 96 GB. Genie 4 is a closed preview.
5. **GR00T N1.7 LoRA fine-tuning fits a 16 GB card only with a trick** (train only the small encoders); the RTX 5070 has 12 GB, so plan a rented GPU for training. SmolVLA stays the local choice; no SmolVLA 2 exists.
6. **NVIDIA's NemotronLabs VoiceChat 11B is the first open full-duplex voice model with tool calls** (2026-08). It is good research but not yet a fit (5 tools at most, no interruption during tool calls, too big for 12 GB without quantization).
7. **MCP 2026-07-28 removed the session handshake and moved Tasks and MCP Apps to official extensions.** lab-os's MCP server must follow it; MCP Apps can show a robot's preview inside the AI client.
8. **Cheap bodies are mature:** XLeRobot (5,945 stars), LeKiwi, Reachy Mini (1,720 stars) and AmazingHand (2,624 stars) all have active open code.

(The sections below are being written. This is the first save.)
