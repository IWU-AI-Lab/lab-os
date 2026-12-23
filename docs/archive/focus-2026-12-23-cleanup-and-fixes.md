# Current Focus: cleanup and the next plan

*Archived 2026-12-23. The next focus is in `docs/plan/current-focus.md`.*

**Read this at the start of every Claude Code session.** A short focus until the builder and the planning session write the next one from the builder's ideas (2026-12-04). The demos are over: Thursday 2026-12-03 and Friday 2026-12-04 (`docs/plan/log.md`). Probably no more demos this semester, unless more people come to the AI club next Thursday (2026-12-10). The demo focus, with every step's history: `docs/archive/focus-2026-12-04-hub-voice-ai-demo.md`. What already works: `FEATURES.md`. The jobs: GitHub issues (`docs/plan/quick-jobs.md`). Ideas: `docs/plan/ideas.md`.

## Now, in order
1. **The cleanup** (done 2026-12-05): #589, #590, #592, #593, then #477 and #478.
2. **Fixes after the showing** (done 2026-12-06):
   - Lane 3: #603 (the wake word goes listening, idle, listening; first, because the log of 2026-12-04 is deleted after 4 days), #604 (the ROS 2 start summary line and tag), #605 (Ctrl+C prints no traceback), #606 (a Starforge concept with the real 3D models, separate from the system).
   - Lane 1: #607 (long Module Button names wrap).
   - Lane 2: #608 (more accurate light 3D arms), #609 (Y puts the 3D arms in front of you), #610 (only B closes a VR window), #611 (move the whole VR hub and the Arm Control window).
3. **Safety and permission fixes from a review** (done 2026-12-06; GPT 6.2 Astra, checked in the code by the planning session). They merge without the builder, also the ones that change STOP or the freeze (the exception in `AGENTS.md`); each of those adds a lab step.
   - Lane 3: #623 (an unconfirmed arm STOP), then #637 (two unreliable tests; #624, #625 and #626 wait for it), #624 (drive permission: a real arm plugged in later, May drive taken away, the venue's motion rule), #625 (STOP ends the whole "hand me the cube"), #626 (Full Access follows the asking screen; Deploy on the brain only; Forget needs May drive).
   - Lane 2: #627 (STOP ends LeRobot Control and the trained policy), #628 (A/X during an AI move; a new grip after lost tracking; waits for #623), #629 (the ROS 2 stop check; waits for #624), #630 (the Raspbot program accepts only the brain's key).
   - Lane 1: #631 (the Muted tooltip names the removed M).
4. **STOP fixes, second group** (2026-12-06; from the lead's report, checked in the code). Done 2026-12-08: #647 to #653. The lab steps are open.
   - Lane 2: #647 (STOP: every page that holds a drive button must let go; first), #648 (the arm holds while a Quest controller's position is an estimate), #649 (the cut-off STOP line in VR).
   - Lane 3: #650 (unreliable tests; first), #651 (STOP always ends LeRobot, with the true text), #652 (after STOP, Claude Code and Codex need Resume on AI Control).
   - Lane 1: #653 (May drive taken away ends the AI program that the screen started).
5. **The Raspbot drives by itself** (2026-12-07; the builder's request, for the lab on Tuesday 2026-12-08).
   - Lane 1, in this order: #665 (Max Speed; the AI chooses its speed), #657 (the car calibrates itself; the AI turns by degrees and drives by centimetres), #658 (AI tasks with a goal: drive to an object, look for something, wander), #661 (test a small driving model, OmniVLA-edge; after the others, not for Tuesday).
   - Lane 2: #659 (speak a goal to the assistant, for every robot).
   - With the builder in the lab: #660 (back up raspbot1's card, then delete what it does not need).
   - Done 2026-12-08: #657, #658, #659, #665, #674 (the model keeps its last 3 pictures, with the time, and can ask for older ones) and #661 (the result: do not use the small driving model, `docs/dev/driving-model.md`), and #660 (the result: `docs/plan/log.md`, 2026-12-08). The lab steps are open.
6. **Full runs by the AI on Thursday 2026-12-10, the last lab day of the semester** (from the lab results of 2026-12-08). All lanes follow the test rule in `AGENTS.md` (write tests, do not run them).
   - Lane 1 (the arm), in this order: #691 (correct the lens; the wrist camera gives places on the table), #692 (`find_object` with both cameras, and by colour), #693 (correct the hanging arm; the hand-over says the true result), #694 (AI tasks trust the picture; **Continue** replies to the last task), #709 (`place_at`).
   - Lane 2 (the Raspbot), in this order: #705 (drive straight at every speed; exact turns), #706 (the AI knows when it is at the chair).
   - Lane 3, in this order: #711 (Claude Code does AI tasks, from every input of lab-os), #707 (Sol 6.2 and Astra 6.2 for AI tasks, and a comparison), #708 (hold a drive button on the phone), #695 (All Pages in the Phone Remote's menu, AI Control's Moves status, the repeated JPEG lines).
   - **If the time is short, these count most:** #692, #693, #705, #706 and #711. #692 needs #691.
   - After Thursday: #728 and #729 (from the lead's report of 2026-12-09), #696 ("May drive" becomes "Drive Permission"; label `backlog` until then).
   - The stand camera stays where it is: its stand is attached to the base under the arm. Decide again after #692.
   - **The lab on 2026-12-10** (the short path, `docs/plan/log.md`): Claude Code did new tasks on the arm and on the Raspbot. The checklist steps that those runs showed are removed. The fixes from it: lane 1, in this order: #733 (`place_at`: turn the wrist only when asked, do not open when the arm stops high, turn the wrist back), #734 (a thin object counts as held). Lane 2: #735 (a spoken AI task keeps the person's words). "Drive to" keeps its distance as now (the builder).
   - **In the lab (next semester):** `docs/guides/lab-checklist.md` → "First: full runs by the AI".
7. **The voice's models** (#675): OpenAI stops `tts-1-hd` on 2027-01-06 and `gpt-4o-mini-transcribe` on 2027-02-26. Part 1 (the comparison) is in lane 3 since 2026-12-14; Part 2 waits for the builder's choice.
8. **The next focus:** the builder sends the ideas backlog; the planning session asks about each unclear point, writes the issues and this file. One cleanup round every 20 to 30 merged issues.

## Rules for this focus
The rules of the demo focus stay (`docs/archive/focus-2026-12-04-hub-voice-ai-demo.md` → "Rules for this focus"): grow out of the existing code, fake first and offline first, only claim what's real, the design for every page, secrets only in `.env`, portable, the green arms' rules, nothing place-specific in code. From Saturday 2026-12-05, a pull request that changes a safety rule stays open for the builder (`AGENTS.md`).

## Steps
The Current Project panel reads this list: each step's **bold title** is what the hub shows. A finished step gets `(done YYYY-MM-DD)` right after its title.

1. **The demos** (done 2026-12-04). Thursday 2026-12-03 and Friday 2026-12-04.
2. **Cleanup** (done 2026-12-05). #589, #590, #592, #593.
3. **Robot plug-ins** (done 2026-12-05). #477, #478.
4. **Fixes after the showing** (done 2026-12-06). #603 to #611.
5. **Safety and permission fixes** (done 2026-12-06). #623 to #631, #637.
6. **The Raspbot drives by itself** (done 2026-12-08). #665, #657 to #661, #674.
7. **STOP fixes, second group** (done 2026-12-08). #647 to #653.
8. **Full runs by the AI on the arm and the Raspbot.** #691 to #695, #697, #705 to #709, #711, #733 to #735.
9. **The next plan.** From the builder's ideas.

## Waiting on others
- **The 7-port powered USB hub** (shopping list in the log): the white arm and its cameras without unplugging the green ones.

## Waiting on the builder
- **The lab results** of the steps in `docs/guides/lab-checklist.md`: the next jobs for the arms, the Raspbot and the AI arm control depend on them. The builder is not in the lab for a few days (from 2026-12-04).
- **The ideas backlog**, for the next focus.
- **An `ANTHROPIC_API_KEY` in `.env`** (optional): the `claude` model setup for AI tasks is not tested without it. `gpt-6-luna` works on the OpenAI key.
- **Yahboom's autostart on raspbot1** stays for now: after each start, both programs run and the Programs panel shows "Both programs". The builder stops one from the Raspbot Control page, and may turn the autostart off for good later.
- **The Raspbot's movement calibration:** the 3D Raspbot's wheel speed (1.5 turns per second) is an estimate, and needs the lab. The calibration that makes the AI's moves exact is ready to run (issue #657, lab steps RB.35 to RB.38).

## Hacks to clean up
- `src/lab_os/lerobot_teleop.py` (`child_env`, quick job 91): `CI=1` for LeRobot's teleop and its Rerun turns off Rerun's anonymous usage data. Rerun 0.33 has no other switch except `rerun analytics disable`, which changes the user's own Rerun setting. Replace it when Rerun has an environment variable for it, or when the builder chooses to switch it off on the lab desktop. Stays (issue #590): Rerun 0.33.1 still has no such variable.
- `tools/mcp_server.py` (`_Uvicorn._end_sessions`, quick job 44, issue #605): when the brain stops, it ends every AI tool's session after the MCP server's port closes. It reads the MCP library's private session list (`_server_instances`) for this. Without it, the stop still ends in about 1 s, but uvicorn prints an error trace. Replace it when the library offers a public call. Stays (issue #590): the MCP library 2.3.0 still has no public call for it.
- `plugins/xarm/driver.py`: 240°/1000 units is the datasheet scale, not measured (zero = the "Run" pose, signs observed 2026-10-27). Motion tuning (`lead_s` 0.3 s, `max_deg_per_s` 120, `idle_read_after_s` 0.6, `min_read_interval_s` 0.25) is from first tests, not optimized. Default limits (until hand calibration) come from the builder's grab script. Stays (issue #590): the scale and the tuning need measurements on the real xArm.
- The lab desktop's Node.js (2026-11-26): Node v22.12.0 is in the builder's home folder (`~/.local/opt/node-v22.12.0-linux-x64/`, linked as `~/.local/bin/node`), from the nodejs.org download, not from apt. The builder could not type the `sudo` password from the laptop. Without Node, about 70 page-script tests skip on the lab desktop. Replace it with `sudo apt install -y nodejs`, then delete the folder and the link. Stays (issue #590): the install needs the builder's `sudo` password on the lab desktop.
- The demo room (2026-12-03): a USB microphone on `win-76359` (the Windows desktop with the card reader), only so that its hub can use the wake word. The greeting then ends with "say hey Jarvis"; with no microphone, the greeting has no hint. Its microphone is not for questions: the phone asks (`docs/dev/GOTCHAS.md`, 2026-12-03, the demo's sound). Replace it with a greeting hint that follows the lab's way in, not the starting screen's microphone. Stays (issue #590): the new hint is a new feature, and this job adds none.
- `config/robots/xarm.yaml` (`empty_close_pct`, issue #734): 5 % is a guess for the xArm's empty close. `pick_at` says `holding` above it. Replace it with the reading of an empty close on the real xArm (lab step AI.14).

## Later
Milestone 1, "Connected lab": roll call, robots reporting in (arms on other computers, since the brain desktop's USB is full), the Devices panel, `xarm1` as another robot through the core (`docs/plan/ideas.md` → "On hold" → "Core plumbing"). The winter break: one safety design for STOP, the speed limits and the permissions (`docs/plan/ideas.md`). Isaac Teleop as an input to the brain. AI-assisted development (`docs/plan/log.md` → "AI-assisted development"). Maybe a minimal Python type checker (pyright), new code only at first. Other paused work: `docs/plan/ideas.md` → "On hold".
