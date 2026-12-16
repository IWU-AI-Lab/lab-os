# Note for the planning session: the live mode

The builder wants a Skydive-style "live mode" in lab-os: talk to it and it acts at once, and you can steer it while it works. It is for the hub assistant first, then the robots (SO-101, then the Raspbot, later TonyBot). The design and its evidence are on the `impromptu-research` branch: `research/round4/40-design.md` (start there), with `round3/21–22` and `round4/31–33`.

Decided with the builder (2026-12-15):
- One streaming session (frames and audio in all the time, non-blocking actions, speech cancels or changes an action), not the picture → think → act loop.
- The model that sees also acts; the object detector is a hint only. The model is swappable (Gemini 4 Live first, on the free key; compare `gpt-realtime-2.1` and a smaller GPT model). Not Opus by default.
- The current AI task loop stays as the slow mode.
- The goal for robots: fast and 80–90 % zero-shot on a few demo tasks.

Open choices for the builder are in the design's last part. Every motion-executor pull request changes a safety rule, so each one stays open for the builder. Suggested first job: the live session with the hub's tools only (no robot), with a probe that logs the delays and the token use.
