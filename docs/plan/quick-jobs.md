# Quick jobs

Small, decided jobs for one session each. **Each job is a GitHub issue** (since 2026-12-01). Ideas go in `docs/plan/ideas.md`; bigger work is a focus step in `docs/plan/current-focus.md`.

## Where the jobs are
- **Queue:** the open issues labelled `lane-1` (the hub, the Command Center, the start, the sound), `lane-2` (the robot pages, VR, AR) or `lane-3` (the shared parts, the voice, the other pages). Lowest number first. `gh issue list --label lane-1 --state open`; `gh issue view N`.
- **Backlog:** the label `backlog`. Never take one. The builder changes its label to a lane when it starts.
- **Done:** closed issues (the pull request says `Closes #N`). Older jobs: `docs/archive/quick-jobs-done-2026-12-01.md`.
- The planning session writes new jobs as issues.

## How a session does a job
- Start with the one check at the start of the job (`AGENTS.md`). Then do the job completely: branch and worktree, tests without hardware, docs, `FEATURES.md`, the pull request, the merge.
- Lab steps: a demo moment goes to `docs/guides/lab-checklist.md`, everything else to `docs/guides/lab-checklist-after-demo.md` (at most 3 questions in one step).
- **Lane 2 and the label `lab-desktop`** need the lab desktop (the arms, the cameras, `ssh raspbot1`, the brain's log). On another computer, skip those issues. When a device is off, use the fake device and leave the real test to the lab step.

## The prompts
- **Lead session, on the lab desktop:** "Run git pull --ff-only. Read AGENTS.md, then docs/plan/quick-jobs.md. Run lanes 1, 2 and 3. For each lane, start one background agent in its own worktree. Each agent does its lane's open issues in order, lowest number first, and merges each one before it starts the next. Pass each agent's questions from its check at the start of a job to me. At the end, report for each issue one sentence on what it did, then each problem not solved, one line each." Name fewer lanes to run fewer.
- **One lane:** "Run git pull --ff-only. Read AGENTS.md, then docs/plan/quick-jobs.md. Do every open issue in Lane 1, lowest number first. Merge each one before you start the next. At the end, report for each issue one sentence on what it did, then each problem not solved, one line each." For one job only: "Do the lowest open issue in Lane 1, then stop."

The pull comes first: an old folder has old rules (2026-12-02: a lead session read the old file and ran only lane 2). This report replaces the report form in `AGENTS.md` for lane jobs. The details go in the pull request.
