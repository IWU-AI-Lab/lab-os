# Sci-fi and pop-culture inspiration → real features for lab-os (research of 2026-12-15)

Research only. Nothing here is a plan or a decision. A cloud agent wrote it overnight with no questions to the builder.

**How to read the marks.** "Verified" means that I (or a helper agent in this session) saw the fact on the live page or in the GitHub API on 2026-12-15, and the link follows. "Search only" means that only search-result summaries gave the fact. "Speculation" is my own opinion. Some hosts were blocked in this session (for example `developer.chrome.com`).

**Form of each item:** the inspiration (what the scene shows) → the real feature for lab-os → what exists today → cost and effort (sessions of about 2 hours) → magic (1–5) and practical (1–5) → the first step.

## Top findings

(First save. The sections are being written.)

---

## 1. E.D.I.T.H. (Spider-Man: Far From Home) → the lab's own AI glasses

**The inspiration.** Tony Stark leaves Peter Parker a pair of sunglasses. A voice AI lives in them, shows text in the lens, sees what Peter sees, and answers "who is that?".

**The real feature.** A glasses client for lab-os: a small heads-up display (HUD) with the robot state (the arm's name, Following / Frozen, the gripper %, "STOP not confirmed" in red), the glasses' camera as a first-person view for "what am I looking at?", and the microphone to the persona. It is the "JARVIS glasses" moment of the old Google Glass idea in `docs/plan/ideas.md`, with hardware from 2026.

**What exists today.** Prices and SDK facts are "search only" unless a link says "verified". Most vendor sites were blocked in this session; GitHub pages opened.

| Glasses | Price (US, 2026) | Display | Camera | Developer access | Fit |
|---|---|---|---|---|---|
| **Meta Ray-Ban Display** + Neural Band | $799 (search only) | Yes (one eye) | Yes | Wearables Device Access Toolkit (DAT), Swift and Kotlin, on a phone app. Verified: the Android repo has a `mwdat-display` module for the Ray-Ban Display, camera streaming, photo capture and "experimental" audio streaming; "in developer preview"; 417 stars. https://github.com/facebook/meta-wearables-dat-android | Closest to E.D.I.T.H. Needs a phone app. |
| **Even Realities G2** | $599; R1 ring about $249 (search only) | Yes (green text, 576×288 canvas, search only) | **No** | Even Hub (2026-04): web apps in TypeScript with a CLI and a simulator, self-serve, free (search only). Verified: an MIT agent-skill set for Claude Code and Codex, 87 stars. https://github.com/even-realities/everything-evenhub | The best HUD per dollar. No first-person view. |
| **Mentra Live** / Mentra Display | Live $449 (search only) | Live: no. Display: yes | Live: yes | MentraOS, TypeScript SDK; the cloud calls your app server, so a local server needs a tunnel or a self-hosted cloud. Verified: Apache-2.0, 2.5k stars, supports Mentra Live and Even G2 (G1, Vuzix Z100 and Mach1 support ended). https://github.com/Mentra-Community/MentraOS | Open. The cloud path is a poor fit for "works offline". |
| **Brilliant Labs Halo** (Frame is gone from the store) | $349–$399, shipping slipped through 2026 (search only) | Yes | Yes | Lua on the glasses, pushed over Bluetooth from **any computer** (Python `brilliant-ble`, or Web Bluetooth). Verified: `halo-firmware` updated 2026-12-12 (73 stars), `brilliant_sdk` monorepo updated 2026-12-10 (140 stars). https://github.com/brilliantlabsAR | The only one that talks to a PC with no phone and no cloud. Buy only when it ships. |
| **Rokid Glasses** | $522 sale, $739 list (search only) | Yes | Yes | Phone SDK public; on-glasses SDK limited; $40 dev cable (search only) | Medium. |
| **Snap Specs** (consumer) | $2,195, ships early 2027 (search only) | Yes (full AR) | Yes | Lens Studio. A Lens with internet access loses camera frames and audio (search only). | Too expensive; the privacy rule blocks "camera to the brain". |
| **XREAL Project Aura** (Android XR) | No price; dev kits by invitation (search only) | Yes | Yes | Android XR SDK with a free glasses emulator (search only) | Not for sale yet. |
| **OpenGlass → omiGlass** (DIY) | under $25 of parts (verified) | **No** | Yes (XIAO ESP32S3 Sense) | Verified: MIT, 4.3k stars, "moved to Omi; not supported anymore". https://github.com/BasedHardware/OpenGlass | The cheapest first-person camera, local only. |
| Vuzix Z100 | Reported discontinued for consumers end of 2025 (search only) | Yes | No | Ultralite SDK | Skip. |

**Cost and effort.** Two routes (speculation):
- **Cheap route, about $30 + $599:** an omiGlass-style ESP32S3 camera on a 3D-printed frame (first-person view and microphone, all on the lab Wi-Fi) plus Even G2 for the HUD text. 4–6 sessions.
- **One-device route, $799:** Meta Ray-Ban Display with a small Android app (DAT). The app relays to the brain over the LAN. 6–10 sessions (Kotlin is new to the project).

**Magic 5 / Practical 3.** Builder's own example; the HUD is useful while the hands hold a leader arm.

**First step.** Follow "fake robot first": build a **fake glasses page** (`/glasses`) that draws a 576×288 green HUD from the brain's existing state messages, and sends a webcam frame on "what am I looking at?" to the existing `camera_snapshot` / vision path. Add the message type to `docs/dev/protocol.md`. Port it to real glasses only after the page is useful. Never let the glasses send motion: STOP and status only (`SAFETY.md`).
