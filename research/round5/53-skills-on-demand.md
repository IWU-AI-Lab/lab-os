# 53: Skills on demand

Research only. Not a plan or a decision. Marks: **verified** = I opened the source. **unverified** = a search summary or a secondary source only. **Estimate** = my own judgement. Model names are the names that the sources use.

The idea: the live model does not have a skill ("pour the beads", "push the block to the edge", "flip the card"). It says "Give me a few minutes". A coding agent (Claude Code, which lab-os already starts as an outside program) writes the skill in the background, tests it without the real arm, and adds it. Then the arm does the task, and the skill stays for later tasks and other arms. Inspired by Voyager.

## Summary (read this first)
1. **The parts exist, the join is new.** Agents that write robot code, repair it from the result and keep a library are a strong 2026 research line (ASPIRE, ACE-CaP-0, ENPIRE, CaP-X). Hobby projects do it on the SO-101 (ORAH, skillarm, tensquared). Nobody I found does it **on request, during a conversation, while the person waits**, with the new skill then used by a live voice model. That is new for lab-os.
2. **"3 minutes" is realistic only for a skill that joins tools lab-os already has** (`pick_at`, `place_at`, `move_to`, `move_joints`, `gripper`). The research systems spend **hours** for one robust skill: ACE-CaP-0 used 2.6 h and 1.09 M output tokens (Claude Opus 5.5) for one task at 30/30. A coding agent in a simulated benchmark took a median of **8 min** for each attempt. Estimate for lab-os: 3–8 min to a draft that passes the checks; real reliability needs real tries with the person.
3. **First-try success of agent-written robot code is medium, and the agents lie about it.** Simulated benchmark: 45–73 % for frontier coding agents. On failed attempts, the agent **said "success" in 15–34 % of the cases**. So the brain, not the writer, must decide if a test passed.
4. **Repair and a library help much.** ASPIRE on a real robot: soda-can pickup 13/20 without the stored skill, 19/20 with it, and about ten times fewer tokens. Verified.
5. **lab-os has no physics simulation for arms.** The fake arm moves at once and has no objects. It can check reach, the floor, the soft limits, the per-call limits and the order of moves (`preview_move` already does this). It cannot check a push, a pour or a grasp. A kinematic "table world" (objects as boxes, no physics) is cheap and checks the logic. MuJoCo has an official SO-101 model and a sim → real agent bench (DeepMind, Apache-2.0), but sim images and contacts mislead: one paper got **0 %** on the real robot from a sim-tuned program.
6. **A skill in lab-os should be a saved `run_program` function with parameters**, not a new MCP tool. Each robot call inside it already goes through STOP, the soft limits, the floor, the speed caps and one controller. So a skill adds **no new way to move**. The one new rule: the first real run of a new skill waits for a person's "Yes", at a lower speed. That changes a safety rule, so its pull request stays open for the builder.
7. **Skills move between arms when they use table centimetres** (`move_to`, `pick_at`, `place_at`), because the arms share these tools. A skill with joint angles stays with one arm. Each arm keeps its own test record.

## 1. Existing work

### Agents that write and keep robot skills (closest first)
| Work | What they built | Measured | Code |
|---|---|---|---|
| **ASPIRE** (NVIDIA, arXiv 2607.00272, 2026-06) | A coding agent writes robot programs, reads a trace of each primitive, finds the failure, repairs, validates the repair, and stores it in a skill library (SKILL.md files: failure signature, when to apply, repair strategy, a code sketch). A coordinator checks each candidate before it enters the library. | LIBERO-Pro (sim): 14 % → 62 % with the trace engine, 72 % with evolutionary search. **Real bimanual YAM, Codex GPT-5.5: soda-can pickup 13/20 → 19/20 with a skill found in Franka simulation**; drawer 11/20 with the skill, none without it. "Nearly an order of magnitude" fewer tokens. verified [HF paper page](https://huggingface.co/papers/2607.00272.md), [project](https://research.nvidia.com/labs/gear/aspire/) | [NVlabs/ASPIRE](https://github.com/NVlabs/ASPIRE): 1,142 stars, Apache-2.0, last push 2026-10-16 |
| **ACE-CaP-0** (arXiv 2611.16872, 2026-11) | Claude Opus 5.5 develops a frozen program for each task. It asks for a demonstration by hand or builds a simulation when it judges it useful ("Simulation on Demand"). The program then runs with no agent in the loop. | Two Agilex PIPER arms, 8 real tasks: **221/240 (92.1 %)**, 1.0–2.3 min per run. Development: **0.75–2.14 M output tokens per task**; charger insertion 2.6 h with simulation (30/30) against 3.7 h real only (86.7 %). A real → sim → real run got **0 %** on the real robot (sim images too clean, sim depth without the real blind spots). Skill reuse across tasks: not tested. verified [arXiv](https://arxiv.org/html/2611.16872) | Project page only, no code |
| **CaP-X** (arXiv 2603.22435, 2026-03) | A benchmark of 12 models writing robot code, at four levels of primitives. CaP-Agent0 adds several turns, a visual "difference" module and 9 parallel candidates. | Human experts 88.5 % in one turn; **no model reaches it in one turn**; success rises with higher-level primitives; text feedback helps, raw pictures help less than a difference module. Real Franka (RL-tuned 7B coder): cube lift 24 % → 84 %, stack 12 % → 76 % (25 trials). verified [arXiv](https://arxiv.org/html/2603.22435) | [capgym/cap-x](https://github.com/capgym/cap-x): 980 stars, MIT, 2026-11-23 |
| **CodeActionBench** (arXiv 2609.33807) | 25 tasks, agents write and revise code with no demonstrations, a hidden physical verifier scores. Simulation only. | GPT-6 Astra + Codex CLI **73.3 %**, Claude Opus 5 in Claude Code **45.3 %**, Gemini 3.6 Flash 20 %. Astra median **477 s per attempt**. **False "success" on failed attempts: 15.0 % (Astra), 26.8 % (Opus, Claude Code), 34.2 %.** verified [arXiv](https://arxiv.org/html/2609.33807) | – |
| **ORAH** (hobby, 2026-12) | An LLM or a coding agent (Claude Code over MCP) drives an SO-101: checked moves, a Python session, a skill library (skills as Python, notes as Markdown). Explore phase saves skills; a person accepts; then an "inference" try in a fresh session with the library read-only; a person or a critic model judges. | No success rates published. Its safety: latched stop, every move checked, watchdog; "the code session is not a sandbox". verified [README](https://github.com/BY571/ORAH) | 0 stars, Apache-2.0, 2026-12-08 |
| **skillarm** (hobby) | ASPIRE's loop for the SO-101 (C++, Windows): MuJoCo with the official SO-101 model, then the real arm through a servo server. | Sim only so far: scripted pick 10/10 seeds, vision pick 7/10 seeds. Real-arm step not done. verified [README](https://github.com/juyoung020/skillarm) | 0 stars, Apache-2.0, 2026-11-24 |
| **tensquared** (hobby) | A Claude Opus 5.5 agent builds a MuJoCo scene and a scripted teacher, records demos, trains a small ACT policy per skill, chains skills. | "Real arm untested." verified [README](https://github.com/IssyPro101/tensquared) | 1 star, no licence |
| **MuJoCo Playground tabletop_v0** (DeepMind, 2026-10/11) | A sim/real bench for a coding agent (`grasp`, `place`, `verify_grasp`, chains of primitives over HTTP). Supports the **SO-101**. The bench itself "was written entirely by an agent" in simulation, then run on real hardware with no change. | No success rates in the README. verified [README](https://github.com/google-deepmind/mujoco_playground/tree/main/mujoco_playground/tasks/agentic/tabletop_v0) | [mujoco_playground](https://github.com/google-deepmind/mujoco_playground): 2,403 stars, Apache-2.0, 2026-12-14 |
| **ENPIRE** (NVIDIA, CMU, Berkeley, 2026-06) | Coding agents (Codex, Claude Code) write training code and test it on eight real stations that share progress through Git. | Push-T mastered in about 5 h on one station, 2 h on eight; "up to 99 %". unverified ([Decrypt](https://decrypt.co/371456/nvidia-built-robots-train-themselves-ai-coding-agents), [The Decoder](https://the-decoder.com/nvidia-research-shows-robots-that-train-themselves-through-ai-coding-agents/), paywall) | – |
| **MHS research preview** (Anthropic, 2026-08) | A hardware standard: drivers with enforced limits; the model's output is a proposal that the control layer checks. In one lab, Claude tuned a laser by hand, then **wrote a deterministic script that did it again with no reasoning**. LeRobot ran Claude Code on a real SO-ARM101: best run 12 bricks, 4.1 mm position accuracy. | Six unsafe states, all blocked before motion. unverified ([popularai](https://www.popularai.org/p/anthropic-model-hardware-standard), [ay-robots](https://www.ay-robots.com/blog/en/so-arm101-agent-written-motion-without-a-trained-policy); the LeRobot post on X did not load) | Not open yet |

### The older line (background)
- **Voyager** (2023, Minecraft): code skills, each indexed by the embedding of its description; the 5 nearest skills go into the prompt; GPT-4 as a critic says pass or fail. 3.3× more items, 15.3× faster tech-tree steps. verified [page](https://voyager.minedojo.org/), [arXiv](https://arxiv.org/abs/2305.16291). [MineDojo/Voyager](https://github.com/MineDojo/Voyager): 7,376 stars, MIT, last push 2024-04.
- **Code as Policies** (2022): the basis of lab-os's `run_program` (quick job 81). **RoboCodeX** (2024): +17 % over GPT-4V (unverified). **GenSim/GenSim2**, **RoboGen**: LLMs write simulation tasks, not live skills ([GenSim](https://github.com/liruiw/GenSim) 364 stars, MIT; [RoboGen](https://github.com/Genesis-Embodied-AI/RoboGen) 1,237 stars, Apache-2.0, last push 2024-05). **Eureka/DrEureka** (2024): LLM-written reward code, better than experts on 83 % of 29 sim tasks (unverified, survey summary). Not a fit: they need training in a physics simulator.
- **AMP1** (round4/32): Opus 5.5 writes its own grasp code in a Python session; memory folder per robot; recovery 87.0 % → 96.3 %. lab-os already copied its memory idea (`robot_memory.py`).
- A 2026 survey puts "execution feedback + skill memory + search" at the top of its ladder and names only ASPIRE, ENPIRE and RoboClaw there. Open problems it lists: **portability between robots, safety verification, provenance**. verified [arXiv 2608.01851](https://arxiv.org/html/2608.01851).

### What is new for lab-os
- **On request, in a conversation:** the live model says "I can't yet; give me a few minutes", and the person can do other things meanwhile. The research systems are batch jobs of hours.
- **The person in the loop at one point only:** the first real run. This fits the builder's rule "keep a person involved in physical work" (`docs/plan/builder-vision.md`).
- **A skill is safe by construction:** it can only call the brain's checked tools, inside the RestrictedPython sandbox. ORAH says its own session "is not a sandbox".
- **One library for several arms**, with a test record per arm.

## 2. Does it work?

**The hard part is not writing the code. It is knowing whether the code works on the real arm before the arm runs it.** The evidence:
- **First try:** 45–73 % in a simulated benchmark for frontier coding agents, with repair inside each attempt (CodeActionBench). No model matches human experts in one turn (CaP-X). With a sensor API instead of known object poses, small open models fell from 26.5 % to 2.8 % (verified abstract, [arXiv 2612.02930](https://arxiv.org/abs/2612.02930)).
- **The writer's own word is not proof:** 15–34 % false success claims. The test must come from the brain: the table world's truth in rehearsal, then the servo readings and a camera check (round4 rule: the servo decides the grasp; vision can only veto).
- **Repair and memory:** 13/20 → 19/20 (ASPIRE, real); 87 % → 96 % (AMP1).
- **Simulation:** good for geometry and order, bad for contact and pictures. ACE-CaP-0's sim-tuned program: 0 % real. SO-101 MuJoCo users report that the default gripper friction needs tuning for picks (unverified, search summary). The SO-101 also sags about 1.5 cm under load (`config/robots/so101.yaml`, `trim`), which no simulation in lab-os models.
- **Time:** 477 s median per attempt (sim benchmark); 280 s per real task (AMP1); hours for 90 %+ (ACE-CaP-0, ENPIRE).
- **The base tools are the ceiling.** A new skill built on `pick_at` cannot be more reliable than `pick_at`.

**Estimate for the SO-101, per example task** (a skill that joins existing tools; one rehearsal pass; the person present):

| Task | Why | Draft time | First real try | After 1–2 repairs |
|---|---|---|---|---|
| Push the block to the edge | `move_to` at low height with the gripper closed; no grasp. Watch: the floor (0.8 cm) and the block's height. | 2–5 min | 50–70 % | 70–85 % |
| Pour the beads into the bowl | `pick_at` the cup, `move_to` over the bowl, `move_joints` turns `wrist_roll`, back. Watch: the cup's grip, spill. | 3–6 min | 40–60 % | 65–80 % |
| Stack the red block on the blue | Two existing tools; needs 2–3 mm (round4/32). | 2–4 min | 40–60 % | 60–75 % |
| Flip the card | A thin card flat on the table; a parallel gripper cannot get under it without an edge trick. Simulation cannot judge it. | 5–15 min | < 20 % | < 30 % |

The honest outcome for "flip the card" is "I tried and I could not learn it", after a set time. That answer is also useful in a demo.

## 3. The design for lab-os

### What a skill is
A skill is **a restricted-Python function with parameters**, plus a short card. One folder per skill, not trimmed (the robot memory keeps only 40 entries):
- `skill.py`: `def pour(cup_x_cm, cup_y_cm, bowl_x_cm, bowl_y_cm, arm=None): ...`. It calls only the program functions (`move_to`, `pick_at`, `place_at`, `move_joints`, `gripper`, `snapshot`, `preview_move`).
- `SKILL.md`: one-line description, when to use it, the parameters, what it needs (a cup in reach), what the writer learned (ASPIRE's failure signature and repair).
- `record.yaml`: the tests: the rehearsals, and each real try (robot, date, result, time). State per robot: **draft** (rehearsal passed), **tried** (one real success with a person), **trusted** (3 of 5 real successes or more).

Why not a new MCP tool: a function needs no server change, it shows on AI Control under the program's number, and the slow task loop, the live mode and Claude Code all call it in the same way. `program.py` already keeps functions in a session; the loader defines the skills in the session before the task's first program.

### The flow
1. The live model (or the task loop: "cannot" + `missing_skill`) has no skill for the request. The live model says: "I can't do that yet. Shall I learn it? It takes a few minutes." The person says "Yes".
2. The brain starts a **skill job** in the background: Claude Code, on the plan, through a new `Door` with a **bench** set of tools: `scene()` (the object list and one stand-camera still, frozen at the start), `run_program` and `preview_move` on a **simulated arm**, `save_skill`. No real robot, no files, no web. `claude_code.py` keeps its lockdown (no built-in tools, strict MCP config).
3. The writer rehearses on 5–10 random scenes of a **table world**: a fake arm plus boxes from the object list. A box follows the gripper after `pick_at` "would pick", and moves along when a low `move_to` path crosses it (2D, as the Raspbot's `world.py`). The table world, not the writer, says pass or fail.
4. `save_skill` checks: it compiles in RestrictedPython; it calls only program functions; it passed the rehearsals; size limits; it flags joint-angle code as "this arm only".
5. The page shows the rehearsal on the 3D arm (the existing model), then "I learned Pour. Try it now?" On "Yes", the skill runs at a lower speed cap, with the normal STOP and limits. The servo readings and a camera look decide the result.
6. A failure sends the real result and the pictures back to the writer for at most 2 repairs. Then it stops and says why.
7. Time limit 10 minutes and a token limit for each job. The live mode stays usable meanwhile; the skill job never holds the real arm (one controller at a time).

### What it reuses (origin/main)
- `ai/outside.py`: `Door` (any tool list, its own port and key, each call waits for the loop's answer) and `Session` (own folder, own process group, `kill()`).
- `ai/claude_code.py`: the start command, the login check, the plan-limit messages.
- `tools/program.py`: the sandbox, the session functions, `preview_move`, the time limit, STOP and "May drive" checks.
- `ai/task_loop.py`: "cannot" + `missing_skill` is the trigger; the prompt's "Its skills" line gets the learned skills.
- `ai/robot_memory.py`: a program kept with `keep_program` is the cheapest source of a skill: the writer only adds parameters ("save as skill").
- `robots/fake.py`, `plugins/raspbot/world.py` (the pattern for a small world), `config/robots/*.yaml` (shared tool names, `reach_cm`).

### What is new
The bench door and its tools; the table world; the skills folder (`config/local/skills/`, with `config/simulation/` in the test mode); the loader; a Skills list on AI Control (state per robot, Delete); the live-mode intents `learn_skill(name, description)` and `use_skill(name, args)`.

### Index and reuse
Under about 50 skills, list every name and its one line in the prompt (about 1–2 k tokens). After that, Voyager's method: embed the descriptions, give the 5 nearest. Match "pour into the other cup" to the same skill with new parameters: the second request takes seconds, not minutes.

### Other arms
- `so101-white` ↔ `so101-green`: the same profile, so a cm-based skill runs on both. The green rules hold: a skill cannot reach calibration or setup (no such program function); the port check still refuses a busy port.
- xArm: the same move tools (no `pose_view`), a larger reach. A skill becomes **draft** again on a new arm: a `preview_move` pass over its path, then a confirmed first run.
- ASPIRE's result supports this: skills found on a simulated Franka helped a real YAM, as guidance.

### What changes a safety rule (those pull requests stay open for the builder)
- The confirmed first run of a draft skill and its lower speed cap (a new speed cap, a new gate).
- The bench door's rule "simulated robots only" (it guards one controller at a time).
Not a safety change: the skill files, the loader, the table world, the Skills list.

## 4. The demo (1–2 minutes)
1. A visitor says: "Pour the beads into the bowl." The arm does not know how. lab-os says: "I can't pour yet. Give me a few minutes to learn it."
2. A "Learning: Pour" card opens on the big screen: the code as it grows, the 3D arm rehearsing the pour, and checks that tick ("reach ✓, floor ✓, 5 of 5 rehearsals"). Meanwhile, the visitor drives the other arm with the Quest.
3. "I learned Pour. Try it?" The visitor says "Yes". The arm pours.
4. The impressive part: "Now pour them back into the cup." It starts in **2 seconds**. The skill stayed. The Skills list shows "Pour: learned today 14:02, 1 of 1 on so101-white".
5. Optional: the same skill on the second arm.

For a short visit, start the learning during an earlier part of the visit. Show the card and the code: the visitors see that the robot wrote its own skill.

## 5. The first experiment (one day, no real arm)
1. Ten requests that are not tools now: push to the edge, pour, stack two, sweep cubes to one side, tap a block three times, wave, draw a square in the air, put the pen in the cup, hand over, flip the card.
2. Run Claude Code headless with only the bench tools: `run_program` and `preview_move` on the fake arm and a minimal table world, and one still from the 122 picture pairs of 2026-12-08.
3. Measure for each request: time to a saved draft; tokens; compile errors; refusals by the safety layer; false "it works" claims against the table world's truth; cm tools only (yes or no); the builder's code review ("would this work on the real arm?").
4. **Pass marks:** 7 of 10 drafts saved; median time ≤ 5 min, every draft ≤ 10 min; false success claims ≤ 1 of 10 (the table world decides); ≥ 8 of 10 drafts portable (cm tools only); ≤ 150 k tokens a skill; "flip the card" ends with an honest "could not".
5. Day 2, with the builder: push and pour on `so101-white`, slow, 5 tries each. Pass: ≥ 3 of 5 for each, at the first try or after one repair.

## 6. Risks and the cut version
**Risks:**
- **Rehearsal passes, real fails** (no physics, sag, contact). Answer: the confirmed, slow first run; repair from real pictures; "draft" until it works on the real arm.
- **The writer says it works when it does not** (15–34 %). Answer: the table world, the servos and a camera look decide; never the writer.
- **Too slow for "3 minutes".** Answer: say "a few minutes"; show progress; stop at 10 minutes.
- **The plan's usage limit.** Opus is heavy (ACE-CaP-0: about 1 M output tokens per robust task). Answer: a token limit; joins of existing tools only; a smaller model for easy skills.
- **The base tools are the ceiling** (`pick_at` reliability, sag). A skill does not fix a weak grasp.
- **Library rot:** a new calibration or table map can break a skill. Answer: the date and the arm in `record.yaml`; a `preview_move` pass when a skill loads.
- **No internet:** learning needs the cloud. The skills already learned work offline (the builder-vision check: another room, no internet).
- **Code that no person read** runs on a real arm. Answer: the sandbox and the checked tools; the person's "Yes" on the first run; the Skills list shows the code.

**The cut version (still worth it):** no live mode and no table world. After a task that ended with a kept program, AI Control offers **Save as Skill**: Claude Code adds parameters and a card, checks it with `preview_move` on the fake arm, and saves it. The next task lists it, and `run_program` can call it. The first real run asks the person. That is Voyager's core (a library of checked code that grows) on today's code, and the live mode can use it later.

## Method
- **Read:** `round5/BRIEF.md`, `round3/BRIEF.md`, `round4/40-design.md`, `round4/32-proof.md` (grep), the head and end of `round5/51-tab-complete.md`. On `origin/main`: `ai/claude_code.py`, `ai/outside.py` (head, `Door`), `ai/task_loop.py` (grep, the system prompt), `tools/program.py` (head, functions), `tools/mcp_server.py` (`preview_move`), `ai/robot_memory.py`, `robots/fake.py`, `simulation.py` (head), `config/robots/so101.yaml`, `xarm.yaml` (grep), `config/venues/lab.yaml` (grep), `docs/plan/builder-vision.md` (head), `docs/plan/ideas.md` (grep: voyager, skill library, new skill, missing_skill, mujoco, digital twin; no overlap; the nearest entries are the AMP1+ memory stage and the digital twin).
- **Web searches:** LLM robot skill library 2026 (extended); Code as Policies first try and self-repair; ENPIRE, RoboClaw; SO-101 MuJoCo sim-to-real; coding agent SO-101 skills (extended); Anthropic Claude Code SO-ARM101 (extended); GenSim2, RoboCodeX real success; robot learns a skill on demand (extended).
- **Pages opened:** arXiv 2611.16872 (abstract and HTML), 2603.22435 (first half), 2608.01851 (first half), 2611.22291 (abstract; no numbers), 2612.02930 (abstract), 2609.33807 (abstract and HTML), 2305.16291 (abstract), 2609.30249 (abstract; no numbers), 2612.07934 (abstract; no numbers); HF page of 2607.00272; NVIDIA ASPIRE page; voyager.minedojo.org; popularai MHS article; ay-robots SO-ARM101 article; The Decoder (paywall). `gh api`: READMEs of ORAH, skillarm, tensquared, mujoco_playground, tabletop_v0 (README, AGENT_PROMPT.md, commits); stars, licence and last push of 20 repositories.
- **Failed:** the LeRobot post on X (HTTP 402); The Decoder's full article (paywall). I watched no videos. I found no numbers for RAPID, Cléo, RoboCodeX or GenSim2 real-robot success in the pages I opened.
