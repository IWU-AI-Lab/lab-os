# Current Focus: one simple safety system, the voice, the new Core and the live mode

**Read this at the start of every session.** Written 2026-12-23 from the vision handoff and the builder's answers. The decisions are in `docs/plan/log.md` (2026-12-23). The full discussion is `docs/archive/vision-2026-12/handoff-2026-12-21.md`: a record that informs the plan, not a specification. The last focus: `docs/archive/focus-2026-12-23-cleanup-and-fixes.md`. What works: `FEATURES.md`. The jobs: GitHub issues (`docs/plan/quick-jobs.md`). Ideas: `docs/plan/ideas.md`.

**The goal (the builder):** elegant, streamlined and modular. Simple, but not so simple that it misses the need. The order below is flexible, and independent parts run in parallel.

## Now
1. **The STOP and wrong-robot fixes.** They come before the redesign, because they are faults today.
   - Lane 1: #728 (a task on the fake arm and a real arm plugged in later), #753 (the test mode never opens a brain with real robots).
   - Lane 2: #729 (the AI stop tools end LeRobot too), #750 (STOP on any page stops a robot that an AI moves), #752 (a program moves only its task's robot).
   - Lane 3: #751 (STOP with no connection says so).
2. **The voice** (#675, lane 3, first): OpenAI stops `tts-1-hd` on **2027-01-06** and `gpt-4o-mini-transcribe` on 2027-02-26. First an audition with Gemini and OpenAI, then the builder chooses, then the build.
3. **The Helios Core:** today's Core stays as Classic, and each device chooses. The planning session writes the issue after the builder's answer.
4. **The live mode, first job:** one live session with the hub's tools only, and no robot. The issue follows the builder's answer.
5. **Stop, Stop All and Resume** (the log, 2026-12-23), then **one speed scale**, then **permissions for each device and robot**, with the guest QR code and the screen locks. Each part replaces old settings; it does not add a second system beside them.
   - To replace: `--speed`, the venue's `max_speed_scale`, the Raspbot's Max Speed and the ROS 2 maxima; May drive (so #696 is probably not needed), Full Access, The Assistant May Move the Arm, AI Tasks and `drive_from`; the separate Resume for the outside AI tools.
   - To keep: the freeze when the input stops, the soft limits, the floor, one controller for each robot, and the green arms' rules.
   - raspbot2 needs the Raspbot plug-in to work with more than one car.

One cleanup round every 20 to 30 merged issues.

## Rules for this focus
Grow out of the existing code. Fake first and offline first. Claim only what is real. The design for every page. Secrets only in `.env`. Portable: nothing place-specific in code. The green arms' rules. A pull request that changes a safety rule stays open for the builder (`AGENTS.md`).

## Steps
The Current Project panel reads this list: each step's **bold title** is what the hub shows. A finished step gets `(done YYYY-MM-DD)` right after its title.

1. **STOP fixes.** #728, #729, #750 to #753.
2. **The new voice.** #675, before 2027-01-06.
3. **The Helios Core.** Classic stays.
4. **The live mode, first job.** The hub's tools, no robot.
5. **Stop, Stop All and Resume.**
6. **One speed scale.**
7. **Permissions for each device and robot.** With guests and screen locks.

## Waiting on others
- **The 7-port powered USB hub** (shopping list in the log): the white arm and its cameras without unplugging the green ones.

## Waiting on the builder
- **The open questions of 2026-12-23** (in the chat with the planning session): A and X in the headset, the merge rule for safety changes, more lanes, the Core, the live mode, the license.
- **The voice,** after the audition of #675.
- **The Kokoro files on each computer that runs the brain** (lab step VO.33). Without them, the backup voice is silent.
- **The lab** is off over the winter break. Next semester, start with `docs/guides/lab-checklist.md` → "First: full runs by the AI". The Raspbot's calibration steps are RB.35 to RB.38.
- **An `ANTHROPIC_API_KEY` in `.env`** (optional): the `claude` model setup for AI tasks is not tested without it.
- **Yahboom's autostart on raspbot1** stays for now: after each start, both programs run and the Programs panel shows "Both programs". The builder stops one from the Raspbot Control page, and may turn the autostart off for good later.

## Hacks to clean up
- `src/lab_os/lerobot_teleop.py` (`child_env`, quick job 91): `CI=1` for LeRobot's teleop and its Rerun turns off Rerun's anonymous usage data. Rerun 0.33 has no other switch except `rerun analytics disable`, which changes the user's own Rerun setting. Replace it when Rerun has an environment variable for it, or when the builder chooses to switch it off on the lab desktop. Stays (issue #590): Rerun 0.33.1 still has no such variable.
- `tools/mcp_server.py` (`_Uvicorn._end_sessions`, quick job 44, issue #605): when the brain stops, it ends every AI tool's session after the MCP server's port closes. It reads the MCP library's private session list (`_server_instances`) for this. Without it, the stop still ends in about 1 s, but uvicorn prints an error trace. Replace it when the library offers a public call. Stays (issue #590): the MCP library 2.3.0 still has no public call for it.
- `plugins/xarm/driver.py`: 240°/1000 units is the datasheet scale, not measured (zero = the "Run" pose, signs observed 2026-10-27). Motion tuning (`lead_s` 0.3 s, `max_deg_per_s` 120, `idle_read_after_s` 0.6, `min_read_interval_s` 0.25) is from first tests, not optimized. Default limits (until hand calibration) come from the builder's grab script. Stays (issue #590): the scale and the tuning need measurements on the real xArm.
- The lab desktop's Node.js (2026-11-26): Node v22.12.0 is in the builder's home folder (`~/.local/opt/node-v22.12.0-linux-x64/`, linked as `~/.local/bin/node`), from the nodejs.org download, not from apt. The builder could not type the `sudo` password from the laptop. Without Node, about 70 page-script tests skip on the lab desktop. Replace it with `sudo apt install -y nodejs`, then delete the folder and the link. Stays (issue #590): the install needs the builder's `sudo` password on the lab desktop.
- The demo room (2026-12-03): a USB microphone on `win-76359` (the Windows desktop with the card reader), only so that its hub can use the wake word. The greeting then ends with "say hey Jarvis"; with no microphone, the greeting has no hint. Its microphone is not for questions: the phone asks (`docs/dev/GOTCHAS.md`, 2026-12-03, the demo's sound). Replace it with a greeting hint that follows the lab's way in, not the starting screen's microphone. Stays (issue #590): the new hint is a new feature, and this job adds none.
- `config/robots/xarm.yaml` (`empty_close_pct`, issue #734): 5 % is a guess for the xArm's empty close. `pick_at` says `holding` above it. Replace it with the reading of an empty close on the real xArm (lab step AI.14).

## Later
Everything else is in `docs/plan/ideas.md`: "From the vision handoff" first (Atlas, Prometheus, portability, the AI models, Projects), then "On hold" (Milestone 1 "Connected lab", Isaac Teleop). Also: AI-assisted development (`docs/plan/log.md`), and maybe a minimal Python type checker (pyright), new code only at first.
