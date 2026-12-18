# Round 2 digest (2026-12-15)

The deduplicated list of all ideas is `research/IDEAS.md`.

Research only. Nothing here is a plan or a decision. The builder decides what goes into `docs/plan/ideas.md`.

**How round 2 differs from round 1.** Six agents ran on the builder's laptop, where web pages open. Each agent read the round-1 files, `docs/plan/ideas.md`, `FEATURES.md` and the code that its topic touches. Each agent had to cut ideas that were obvious, gadgets, or already in the backlog. Each report ends with a cut list. "Better approach to" marks an idea that improves an existing one; everything else is new.

## The best ideas, ranked (8 after the builder's review)

*The builder's review (2026-12-15): item 1 changed (the arm drops the object onto the open palm); item 4 got the builder's own approach; items 5 (Gemini Robotics-ER 2: seems out of date) and 10 (already in `ideas.md`: the digital twin's collision boxes and scene graph) are removed. Item 8 is useful only when the robot plans ahead. The rest stay. The backlog (`ideas.md`) stays as it is for now.*

1. **Palm delivery.** Hold out an open hand, palm up. The arm brings the object over the palm, lowers it until it is just above, and opens the gripper: the object drops onto the palm. (The first version here had the person pull the object out; the builder prefers the drop.) Better approach to: the fixed `handover` pose and "let go". `12` §1.
2. **The reflex layer for talk.** A local turn predictor plays the persona's "mm-hm" and "go on" in under 300 ms, and "wait" holds a moving arm in under 300 ms with no model in the path. Today the wait is about 4 s. `11` ideas 2–3.
3. **The lab's own world model.** LeWorldModel (15M parameters, MIT licence, a few hours on one GPU) trained on the lab's own arm and Raspbot video. First use: a live "surprise" signal (a slip, a hand, a bumped camera) and "the Raspbot is stuck". `13` §1.
4. **The lab teaches itself.** Each successful AI task becomes a demonstration, a small local policy (ACT) learns the skill at night, and the Quest's clutch gives "coach mode" corrections. The skill then runs with no internet and no cost for each call. **The builder's approach:** feed the recorded videos of the tasks back into a vision-language model (ChatGPT, Claude, Gemini), so that it learns from what happened. `13` §4–5.
5. **Feel without sensors.** A learned model of what the servos read in free air. The difference is touch: touch-down on an object's top, its weight, a bump, a slip. A blind test on another SO-101 got 10/10. Better approach to: the servo-load entries. `13` §2. *The builder: worth exploring.*
6. **The robot Turing test (demo).** One task, three runs: a hidden person, a trained policy, an AI with tools. Visitors vote; the reveal teaches the difference. A NeurIPS 2026 "Puppet Test" fooled judges 8 of 30 times. `14` §1.
7. **See it now, not 0.4 s ago.** Game netcode and space telerobotics: the page draws where the arm or the Raspbot is going to be, over the late video. Driving over a phone hotspot becomes usable. Only when the robot has a plan ahead (a program or a planned path); live driving has nothing to draw ahead. Better approach to: the remote driving entries. `15` §2.
8. **Show me once.** Do the task once with your own hands in front of the stand camera. The AI writes a program from the existing pick and place tools, says it back and repeats it on new positions. `12` §2.

Removed by the builder: ~~"Look, then reach" with Gemini Robotics-ER 2~~ (`16` §2); ~~The Quest measures the room~~ (already in `ideas.md`).

## By theme

**Talk like a person** (`11`). A cloud model alone cannot reach 300 ms: a study measured GPT-Live at 2,445 ms median to the content answer, with about 1.4 s in the audio round trip. So the design is four loops on one clock: reflexes (local), words of substance (cloud or local), robot events streamed into the talk, and safety. It also needs a room echo canceller, because the pages play answers through Web Audio, which Chrome's echo canceller does not remove. Build the **conversation bench** first: recorded lab talk played into the brain, with targets for "human-like" (people's mean gap between turns is 208 ms).

**Touch and handover** (`12` §1, `13` §2, `15` §3). Palm delivery, feel without sensors, and force feedback through the white leader arm's own servos fit together: one "sense of touch" from the servo current serves all three.

**A lab that learns** (`13` §1, §4–6). The world model's surprise signal, AI tasks that write training data, coach mode, and a "night school" that studies the day's failures with no motion and proposes fixes in the morning. Evidence: on the SO-101, data aimed at failures counts more than model size (an ACT went from 40 % to 96.7 %).

**See and show** (`12` §3–5, `15` §6). Aim a phone, the Quest or glasses at a device, and "this one" means that device (Ray-Ban Display web apps get the camera and microphone). One shared hologram for the three Quests, anchored on the real arm, with no internet. Ghost plans before an AI move. A broadcast view on the Newline with the gripper's shadow and the target.

**Demos** (`14`). The robot Turing test; "it knows what you touched" (a hidden thermal camera sees finger heat); "bring your own object" (one look, then the arm finds it); words or a sketch become a brick build (BrickWright, MIT licence, a Claude skill); "it hears what is inside" (a $15 contact microphone). The 10-minute show "What does the robot really know?" chains four of them. Every demo keeps "the AI chooses, a taught menu moves".

**Methods from other fields** (`15`). Surgeon's motion scaling for visitors, railway interlocking for shared table zones, a theatre cue console for shows, game levels for tasks, and shadow mode for a new model before it drives. Wild cards: Ctrl+Z for the table, a head-tracked "window" on the Newline, the arm playable from the internet.

## Things to rethink

- **Skydive is real.** OpenAI released it on 2026-12-14 in the ChatGPT macOS app (verified on TechCrunch). It streams live desktop video and audio tokens, and its safety is two-stage: a fast probe flags risks, and a slower reasoner checks only the flags. It has no API. Round 1's digest said "not confirmed"; that is wrong. The two-stage check is a useful pattern for fast robot safety. `11`.
- **`docs/plan/ideas.md` has about 20 entries that are done, half done or out of date**, and 12 groups that say the same thing twice. Merging them makes the backlog about 25 % shorter. `16` §3–4.
- **The coding agent can run on GitHub, not on the brain.** The Claude Code or Codex GitHub Action builds the pull request from a labeled issue, so the lab desktop stays free for the robots. `16` §2.
- **Pretrained world models predict failures barely better than a copy of the first frame** (a 2026-11 paper). Use a world model to detect surprise first, not to plan. `13` §1.

## Safety notes

These ideas change a safety rule, so their pull requests stay open for the builder: palm delivery (the arm moves toward a person), "wait" holds the arm by voice, the arm starts before the sentence ends (this conflicts with "say before moving"), the interlocking, touch-down below today's floor, coach mode (a new handover of control), and the robot gym.

## Round 1, after the builder's review

The builder removed from round 1's best list: the hand gate (replaced by palm delivery), the WLED strip, and MuJoCo sim-to-real. The builder found the simple "fast front, slow back" voice too simple (replaced by `11`), and found the NFC sticker tap useless. Round 1's other ideas stay.

## The files

| File | Topic |
|---|---|
| `11-conversation.md` | Near-human conversation: the baseline, a design with a latency budget, the build order |
| `12-sci-fi.md` | Science fiction turned into real builds |
| `13-robot-abilities.md` | World models, touch, self-checks, a lab that learns, the Raspbot as a moving eye |
| `14-demos.md` | Demos and a 10-minute show |
| `15-adjacent.md` | Methods from other fields, and wild cards |
| `16-rethink.md` | The backlog checked entry by entry |
| `BRIEF.md` | The instructions that every agent followed |

**Limits.** No code ran and no model ran, so every speed on the lab's hardware is an estimate. A few sites failed (Springer, PubMed, Bloomberg, MacRumors, a gated model card); facts from them are marked "unverified".
