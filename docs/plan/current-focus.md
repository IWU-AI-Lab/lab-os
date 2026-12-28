# Current Focus: one simple safety system, the voice, the new Core and the live mode

**Read this at the start of every session.** Written 2026-12-23 from the vision handoff and the builder's answers. The decisions are in `docs/plan/log.md` (2026-12-23). The full discussion is `docs/archive/vision-2026-12/handoff-2026-12-21.md`: a record that informs the plan, not a specification. The last focus: `docs/archive/focus-2026-12-23-cleanup-and-fixes.md`. What works: `FEATURES.md`. The jobs: GitHub issues (`docs/plan/quick-jobs.md`). Ideas: `docs/plan/ideas.md`.

**The goal (the builder):** elegant, streamlined and modular. Simple, but not so simple that it misses the need. The order below is flexible, and independent parts run in parallel.

## Now
**Done on 2026-12-23 and 2026-12-24, not tried with the real robots:** the small safety fixes, the STOP overhaul (#750, #751, #772), the voice (#675), the Helios Core (#755), the live mode's first job (#756) and the downloads at the start (#771). Lab steps: SD.65 to SD.71 and VO.33 to VO.37.

**Next** (issues since 2026-12-26; the decisions are in `docs/plan/log.md`):
1. **One speed system** (#776), then **permissions for each robot** (#777), then **any number of robots of each type** (#781), then **of arms** (#784), all in lane 2. Each one replaces old settings; it does not add a second system beside them.
2. At the same time: the screen locks (#782) and then the PIN or card for the Command Center (#785) and pages on a headset (#795), all in lane 1, the chosen Core in the 3D System Map and the headset (#778, lane 4), and an arm move that can change its target, on the simulated arm only (#779, lane 5).
3. **Before the review** (the builder, 2026-12-27): visitor mode (#805), then the venues (#806), both in lane 1. At the same time, the STOP note's test (#807, lane 3). Only simple controls: the overhaul gives them their final look.
4. **Then no new features until the UI and UX overhaul** (the builder, 2026-12-26). First the builder reviews every page in their own way (`docs/plan/ui-review.md` helps). Lane 5's work without pages can continue.
5. **After the overhaul,** new features again: the list "After the overhaul" below.

One cleanup round every 20 to 30 merged issues.

## Rules for this focus
Grow out of the existing code. Fake first and offline first. Claim only what is real. The design for every page. Secrets only in `.env`. Portable: nothing place-specific in code. The green arms' rules. A pull request that changes a safety rule waits for GitHub's tests and the lead's check (`AGENTS.md`).

## Steps
The Current Project panel reads this list: each step's **bold title** is what the hub shows. A finished step gets `(done YYYY-MM-DD)` right after its title.

1. **Small safety fixes.** (done 2026-12-23) #728, #729, #751 to #753.
2. **The STOP overhaul.** (done 2026-12-23) #750.
3. **The new voice.** (done 2026-12-23) #675.
4. **The Helios Core.** (done 2026-12-23) #755. Classic stays.
5. **The live mode, first job.** (done 2026-12-23) #756. The hub's tools, no robot.
6. **One speed system.** (done 2026-12-26) #776. Lab steps AR.26 to AR.29.
7. **Permissions for each robot.** (done 2026-12-27) #777. Lab steps AI.45 to AI.47, and SD.74 before a real robot relies on it.
8. **The hearing.** (done 2026-12-26) #675. Lab step VO.38.
9. **The chosen Core everywhere.** (done 2026-12-26) #778. The 3D System Map and the headset. Lab step VR.44.
10. **Smoother AI arm moves.** (done 2026-12-26) #779. The simulated arm only: `docs/dev/motion-executor.md` says what `so101-white` needs.
11. **Any number of robots of each type.** (done 2026-12-27) #781. Lab steps RB.54 and RB.55.
12. **Screen locks.** (done 2026-12-26) #782. Lab step SD.72.
13. **A PIN or a card for the Command Center.** (done 2026-12-26) #785. Lab step SD.73.
14. **Any number of arms.** (done 2026-12-27) #784. Lab steps AR.30 to AR.32.
15. **Pages on a headset from the Command Center.** (done 2026-12-27) #795. Lab step VR.45.
16. **Visitor mode on top of any venue.** (done 2026-12-27) #805. "visit-day" and `public` go away. Lab step SD.75.
17. **Venues save only their differences.** (done 2026-12-27) #806, after #805. A rebuild: nothing of the old model stays. Lab step SD.76 before a real robot relies on it.
18. **The review of every page, then the overhaul.** `docs/plan/ui-review.md`.

## After the overhaul
The overhaul is one step (step 18). These features come after it (the builder, 2026-12-27). None is an issue yet. The overhaul's concept leaves a place for each one, so that nobody designs a page twice.
- **Guests with their QR code.** The builder's answers come first: what a guest sees and may do.
- **Add a Robot,** a window in the Command Center: `docs/plan/ideas.md` → "Add a robot in a window".
- **Local hearing,** for the assistant with no internet: `docs/plan/ideas.md` → "Offline lite mode".

## Waiting on others
- **The 7-port powered USB hub** (shopping list in the log): the white arm and its cameras without unplugging the green ones.

## Waiting on the builder
- **A look at the Helios Core and a try of the live mode,** then the choices for the next jobs.
- **Lab step SD.71 before a real robot relies on the new STOP.**
- **The lab** is off over the winter break. Next semester, start with `docs/guides/lab-checklist.md` → "First: full runs by the AI". The Raspbot's calibration steps are RB.35 to RB.38.
- **An `ANTHROPIC_API_KEY` in `.env`** (optional): the `claude` model setup for AI tasks is not tested without it.
- **Yahboom's autostart on raspbot1** stays for now: after each start, both programs run and the Programs panel shows "Both programs". The builder stops one from the Raspbot Control page, and may turn the autostart off for good later.

## Hacks to clean up
- `src/lab_os/lerobot_teleop.py` (`child_env`, quick job 91): `CI=1` for LeRobot's teleop and its Rerun turns off Rerun's anonymous usage data. Rerun 0.33 has no other switch except `rerun analytics disable`, which changes the user's own Rerun setting. Replace it when Rerun has an environment variable for it, or when the builder chooses to switch it off on the lab desktop. Stays (issue #590): Rerun 0.33.1 still has no such variable.
- `tools/mcp_server.py` (`_Uvicorn._end_sessions`, quick job 44, issue #605): when the brain stops, it ends every AI tool's session after the MCP server's port closes. It reads the MCP library's private session list (`_server_instances`) for this. Without it, the stop still ends in about 1 s, but uvicorn prints an error trace. Replace it when the library offers a public call. Stays (issue #590): the MCP library 2.3.0 still has no public call for it.
- `tools/mcp_server.py` (`LabServer._handle_list_tools`, issue #777): it adds the `goal` argument to the move tools of an MCP client. The MCP library has no public hook for the tool list of one client, so this extends its private method. If the method moves, the questions show the tool and its numbers in place of the goal.
- `plugins/xarm/driver.py`: 240°/1000 units is the datasheet scale, not measured (zero = the "Run" pose, signs observed 2026-10-27). Motion tuning (`lead_s` 0.3 s, `max_deg_per_s` 120, `idle_read_after_s` 0.6, `min_read_interval_s` 0.25) is from first tests, not optimized. Default limits (until hand calibration) come from the builder's grab script. Stays (issue #590): the scale and the tuning need measurements on the real xArm.
- The lab desktop's Node.js (2026-11-26): Node v22.12.0 is in the builder's home folder (`~/.local/opt/node-v22.12.0-linux-x64/`, linked as `~/.local/bin/node`), from the nodejs.org download, not from apt. The builder could not type the `sudo` password from the laptop. Without Node, about 70 page-script tests skip on the lab desktop. Replace it with `sudo apt install -y nodejs`, then delete the folder and the link. Stays (issue #590): the install needs the builder's `sudo` password on the lab desktop.
- The demo room (2026-12-03): a USB microphone on `win-76359` (the Windows desktop with the card reader), only so that its hub can use the wake word. The greeting then ends with "say hey Jarvis"; with no microphone, the greeting has no hint. Its microphone is not for questions: the phone asks (`docs/dev/GOTCHAS.md`, 2026-12-03, the demo's sound). Replace it with a greeting hint that follows the lab's way in, not the starting screen's microphone. Stays (issue #590): the new hint is a new feature, and this job adds none.
- `config/robots/xarm.yaml` (`empty_close_pct`, issue #734): 5 % is a guess for the xArm's empty close. `pick_at` says `holding` above it. Replace it with the reading of an empty close on the real xArm (lab step AI.14).
- `src/lab_os/old_venues.py` (issue #806): it moves the saved files of the old venue model at the first start of the brain (the full profiles, a Max Speed for each venue, `local/raspbot.yaml`). Remove it, its call in `teleop/cli.py` (`start_place`) and in `hub/simulation_page.py`, and `tests/test_old_venues.py` after 2027-02-28.

## Later
Everything else is in `docs/plan/ideas.md`: "From the vision handoff" first (Atlas, Prometheus, portability, the AI models, Projects), then "On hold" (Milestone 1 "Connected lab", Isaac Teleop). Also: AI-assisted development (`docs/plan/log.md`), and maybe a minimal Python type checker (pyright), new code only at first.
