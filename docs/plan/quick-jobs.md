# Quick jobs

Small jobs that are **already decided** and can be built in one Claude Code session without the lab, or nearly. **Since 2026-12-01 each job is a GitHub issue** (`docs/plan/log.md`, 2026-12-01). This page has only the rules and the prompts.

Not decided yet? It goes in `docs/plan/ideas.md`, not here. Bigger work is a focus step (`docs/plan/current-focus.md`).

## Where the jobs are
- **The queue:** the open issues with a lane label: `lane-1` (the hub, the Command Center, the start and the sound), `lane-2` (the robot pages, VR and AR), `lane-3` (the shared parts, the voice and the other pages). The order is the issue number: the lowest number first. The milestone "Demo 2026-12-03" holds the fixes from the practice run.
- **The backlog:** the issues with the label `backlog`. A session never takes one by itself. The builder chooses when one starts, and then changes its label to a lane.
- **Done:** the closed issues. The pull request says `Closes #N`, so GitHub closes the issue at the merge. Older jobs: `docs/archive/quick-jobs-done-2026-12-01.md` and the archives it links.
- Commands: `gh issue list --label lane-1 --state open` lists a lane. `gh issue view N` reads a job. `gh issue list --label backlog` lists the backlog.
- The planning session writes new jobs as issues (`gh issue create --label lane-N`), not in this file.

## How a session does a job
Each job completely: its own branch and worktree, tests without hardware, the docs, `FEATURES.md`, and a pull request that says `Closes #N`. Merge it after the tests pass (`AGENTS.md`), then take the next one. Each job adds its lab steps: a step for a moment of the demo goes to `docs/guides/lab-checklist.md`; every other step to `docs/guides/lab-checklist-after-demo.md` (at most 3 questions in one step). **Lane 2 runs on the lab desktop:** its jobs need the arms, the cameras, `ssh raspbot1` or the brain's log. An issue with the label `lab-desktop` in lane 1 or 3 needs the lab desktop too: a session on another computer skips it and does the next one. When raspbot1 or an arm is off, build and test on the fake device, and leave the deploy and the real test to the job's lab step. The demo's fallback is the tag `demo-fallback-2026-12-01` (`docs/plan/log.md`).

## The prompts
- **The lead session (all lanes at once; on the lab desktop):** "Read AGENTS.md, then docs/plan/quick-jobs.md. Run lanes 1, 2 and 3. For each lane, start one background agent in its own worktree. Each agent does its lane's open issues in order, lowest number first, and merges each one before it starts the next. Do not stop to ask. When an agent ends, start nothing new in its lane. At the end, report for each issue one sentence on what it did, then each problem not solved, one line each." To run fewer lanes, name them ("Run lanes 1 and 3").
- **One lane by hand:** "Read AGENTS.md, then docs/plan/quick-jobs.md. Do every open issue in Lane 1, lowest number first. Merge each one before you start the next. Do not stop to ask. At the end, report for each issue one sentence on what it did, then each problem not solved, one line each." For lanes 2 and 3, the same with "Lane 2" or "Lane 3".
- **One job:** the same, with "Do the lowest open issue in Lane 1, then stop."

This report replaces the report form in `AGENTS.md` for lane jobs; the details go in the pull request.
