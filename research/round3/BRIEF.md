# Round 3 brief: Skydive-style real-time control for lab-os

## Who reads this
The builder of lab-os (a student). Write in ASD-STE100 (Simplified Technical English): short sentences, active voice, one word per meaning, no idioms. Put findings in your report file, not in chat.

## The project
lab-os (repo: /Users/joshuacyin/Code/lab-os, read `origin/main` with `git show origin/main:<path>`; do NOT edit, commit, branch or run anything in the repo; do NOT run robots, servers or tests). A Python brain (aiohttp) that connects the lab's robots: SO-101 arms (6 joints, Feetech servos, LeRobot), xArms, a Raspbot car, Quest 3 headsets (WebXR), screens. It has an assistant with voice (wake word, push-to-talk, conversation mode; `src/lab_os/hub/voice.py`, `src/lab_os/ai/turn.py`, `src/lab_os/ai/speech.py`) and an AI task loop (`src/lab_os/ai/task_loop.py`) that drives robots through MCP tools (`src/lab_os/tools/robot.py`, `robot_pick.py`, `program.py`, `find_object.py`). Every move goes through a safety layer (STOP, soft limits, the floor, speed caps, one controller at a time). Models: OpenAI-style services, Gemini, Claude Code as an outside program (`config/models.yaml`). Read `docs/plan/builder-vision.md` and `grep -n` `docs/plan/ideas.md` for words of your topic (do not read ideas.md in full; it is 90 KB). Check the lab's hardware (GPU) with grep in `docs/` and `config/`.

## The current loop (confirmed in the code)
The task loop is sequential: the model looks (asks for a camera picture), thinks, calls one tool (or writes a program), waits for the result, then looks again. Each step is one full model request. A person cannot steer a running task: STOP ends it; "Continue" sends a reply only after the task ends. The voice path takes about 4 s to answer.

## What the builder wants (their words, shortened)
OpenAI's Skydive (released 2026-12-14, ChatGPT macOS app, Pro tier) takes in the screen, listens and acts at the same time, in parallel, not in a picture → think → act loop. The launch page has a diagram that compares the traditional loop with Skydive's parallel one. Testers say the delay from command to action is about 1–3 s. It infers implicit tasks. In a demo it labels people by name as fast as the user says "I'm Josh, this is Ben". The builder wants two things:
1. **An assistant mode in lab-os** that works this way: turn it on, then just tell it things, and it does them at once.
2. **Robots that work this way:** say "pick up the pen", and while it moves say "wait, never mind, make the coffee", and it switches at once. You can wait for it or not. You can steer it in real time while it works. Even better: no interface in between; the model controls the robot directly and gets all the feedback it needs.
Skydive itself costs $100/month and has no API, so lab-os needs something "very, very close": smart enough and fast enough, maybe run from the builder's laptop.

## Rules
- Use WebSearch (mode standard; extended for niche or very recent facts) and WebFetch/curl for pages. arxiv, huggingface, github, youtube, x.com load from this laptop. For GitHub use `gh api` (stars, README, last commit). For videos, find transcripts, descriptions, blog write-ups or Reddit/HN/X threads; say when you could not watch a video.
- Mark each fact `verified` (you opened the source) or `unverified`. Give the link.
- Privacy: never put the builder's name, email, university or the repo name in a search or a request.
- Never re-suggest an idea that is already in `docs/plan/ideas.md` unless you have a clearly better approach; then say which entry.
- Fewer, better findings. No "buy product X" without how it fits.
- End with a "Method" section: searches, pages opened, sites that failed.
