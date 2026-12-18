# Fact check of the key claims (2026-12-17)

I opened each source myself (curl, the GitHub API, the Hugging Face API, arXiv) and compared it with the claim in the reports.

| Claim | Report | Result |
|---|---|---|
| `tts-1-hd` shuts down on 2027-01-06; replacement `gpt-realtime-2.1-mini` | round6/61 | Confirmed (OpenAI deprecations page) |
| OpenAI voice from a description: free to make, GPT-Live only; no named person or fictional character; voices from recordings only for eligible customers through Sales | round6/61 | Confirmed (OpenAI custom voices guide) |
| Phonon: Apache 2.0; 7 British male voices (Alfie, Hugh, Edwin, Spencer, Toby, Teddy, Reuben) | round6/61 | Confirmed (Hugging Face). Its leaderboard score is not checked |
| Ming-3.0-tts 0.5B: MIT; built-in voice `UK_George` | round6/61 | Confirmed (model card) |
| Gemini 4 Live: 1 frame a second at most; NON_BLOCKING tool calls; audio-and-video sessions limited to 2 minutes without session management | round3/21 | Confirmed (AI Studio docs) |
| Opensky: Gemini 4 Live median 1.31 s to an action; a local "scroll down" 266 ms | round3/21 | Confirmed (README). Stars are now 4,843 (the report said 889: it grows fast) |
| Freefall: MIT, about 7,000 stars | round3/21 | Confirmed (GitHub API) |
| Molmo3-4B: 86.4 on PixMo-Points2; Gemini 4 Argon 89.0; Apache 2.0 | round4/31 | Confirmed (model card). The other models' scores (GPT-6 Astra, Opus 5.5) come from the PDF; not checked |
| AMP1: 104 of 108 real trials (96.3 %); 280 s per successful task, 211 s of it reasoning; Opus 5.5 82.8 %, Haiku 5.5 51.6 %, Opus 4.5 35.2 % | round4/32 | Confirmed (arXiv 2611.09892, abstract and tables) |
| SO-101 with calibrated geometry 10/10; uncalibrated 3–4/10 | round4/32 | Confirmed, with a limit: one task, 10 trials, a VLM (`gpt-6.3-astra`) on top of a trained SmolVLA |
| LeRobot PR #4672: sync read of the SO-101 at p50 1.00 ms, p99 1.09–1.22 ms; teleop at 60 Hz | round4/33 | Confirmed (the PR's text) |
| Ruckig: MIT; the free version calculates intermediate waypoints with a cloud API | round4/33 | Confirmed (README) |

**Extra facts found in AMP1 (they support the builder's lab finding that pictures straight to the VLM work best):** replacing the pictures with text descriptions cut Opus 5.5 from 82.8 % to 36.8 %. Without depth and camera calibration, Haiku 5.5 fell from 51.6 % to 10.7 %, but Opus 5.5 only to 75.8 %. Gemini 4 Argon got the best score, 85.6 %.

**Not checked:** the TTS leaderboard scores, the Gemini free tier's 65,000 tokens a minute (a search summary only), the RTX 5070 speed estimates (nothing ran).
