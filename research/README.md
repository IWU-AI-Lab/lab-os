# Impromptu research (night of 2026-12-15)

**Start with `IDEAS.md`: the one deduplicated list of all ideas. The reports below are the evidence.**

Research reports only. Nothing here is a plan or a decision. This branch never merges into `main`.

| File | Track | Status |
|---|---|---|
| 01-existing-work.md | Existing work for each idea in `docs/plan/ideas.md` (local agent, 2026-12-15) | Done |
| 02-deeper-findings.md | Deeper research on the top findings of 01 | Done |
| 03-next-level.md | Additions that push lab-os to the next level | Done |
| 04-sci-fi.md | Sci-fi and pop-culture inspiration → features to build | Done |
| 05-demos.md | Cool demos: futuristic, practical, magical | Done |
| 06-adjacent-tech.md | Unrelated technologies as starting points | Done |
| 07-feasibility.md | Feasibility deep dives on the best ideas of 02–06 | Done |
| 00-morning-digest.md | The morning digest: the best ideas, ranked (12:30 UTC run) | Done |

Extra branches (`impromptu-research-NN`): none on 2026-12-15 at 12:30 UTC.

## Round 2 (2026-12-15, on the builder's laptop with web access)

Start with `round2/00-digest.md`. Six reports: `round2/11-conversation.md`, `12-sci-fi.md`, `13-robot-abilities.md`, `14-demos.md`, `15-adjacent.md`, `16-rethink.md`. `round2/BRIEF.md` has the instructions the agents followed.

## Round 3 (2026-12-15): Skydive-style real-time control
- `round3/21-skydive-assistant.md`: what Skydive is (launch diagram, safety), the open-source copies (Freefall, Opensky), the models that can stand in (Gemini 4 Live), and a live mode for the lab-os assistant.
- `round3/22-realtime-robots.md`: robots that you steer while they work (Hi Robot, Helix, real-time chunking, LeRobot 0.7 `/subtask`), the soft cancel that lab-os needs, and the "coffee" test.
- `round2/00-digest.md`: the best list now has the builder's review (8 items).

## Round 4 (2026-12-15): the live mode design
- `round4/40-design.md`: the design (start here). `41-note-for-planning.md`: the note for the planning session.
- `31-vision.md` (pointing models, 3D, object list, grasp check), `32-proof.md` (zero-shot evidence on real arms), `33-executor.md` (the motion executor, servo bus, Ruckig).

## Round 5 (2026-12-15): three big ideas on top of the live mode
- `round5/51-tab-complete.md`: you start a task with your hands; the arm finishes it after you say "yes".
- `round5/52-scrub-nurse.md`: the arm has the next part ready and drops it into your open palm.
- `round5/53-skills-on-demand.md`: a missing skill is written by Claude Code, checked, and kept.

## Round 6 (2026-12-17): the voice, and a fact check
- `round6/61-voice.md`: `tts-1-hd` ends 2027-01-06; accents; one voice for all answers; better British voices.
- `round6/62-fact-check.md`: the key claims of rounds 3–6, checked against their sources.
