# Quick jobs

Small, decided jobs for one session each. **Each job is a GitHub issue** (since 2026-12-01). Ideas go in `docs/plan/ideas.md`; bigger work is a focus step in `docs/plan/current-focus.md`.

## Where the jobs are
- **Queue:** the open issues labelled `lane-1` (the hub, the Command Center, the start, the sound), `lane-2` (the robot pages, VR, AR) or `lane-3` (the shared parts, the voice, the other pages). Lowest number first. `gh issue list --label lane-1 --state open`; `gh issue view N`.
- **Backlog:** the label `backlog`. Never take one. The builder changes its label to a lane when it starts.
- **In progress:** the label `in-progress`. Before an agent starts an issue, check that the issue has no `in-progress` label and no open pull request (`gh pr list --search "N in:body"`). Then add the label (`gh issue edit N --add-label in-progress`), and start. Skip an issue that has the label: another session does it. Run only one lead session at a time; the label stops a double job if two run (2026-12-02: two leads both did #443 and #444). If a session stops before its merge, the builder removes the label.
- **Done:** closed issues (the pull request says `Closes #N`). Older jobs: `docs/archive/quick-jobs-done-2026-12-01.md`.
- The planning session writes new jobs as issues.

## How a session does a job
- Start with the one check at the start of the job (`AGENTS.md`). Then do the job completely: branch and worktree, tests without hardware, docs, `FEATURES.md`, the pull request, the merge.
- Lab steps: a demo moment goes to `docs/guides/lab-checklist.md`, everything else to `docs/guides/lab-checklist-after-demo.md` (at most 3 questions in one step).
- **Lane 2 and the label `lab-desktop`** need the lab desktop (the arms, the cameras, `ssh raspbot1`, the brain's log). On another computer, skip those issues. When a device is off, use the fake device and leave the real test to the lab step.

## The prompts
- **Lead session, on the lab desktop:** "Run git pull --ff-only. Read AGENTS.md, then docs/plan/quick-jobs.md. Run lanes 1, 2 and 3. For each issue, start a new background agent in its own worktree: one agent at a time in each lane, lowest number first, and skip an issue labelled `in-progress`. Add that label before you start the agent. When an agent has merged its issue, start a new agent for the next issue in that lane. Give each agent only the issue number and the lane. Pass each agent's questions from its check at the start of a job to me. At the end, report for each issue one sentence on what it did, then each problem not solved, one line each." Name fewer lanes to run fewer. A new agent for each issue starts with an empty context, so a long run does not fill the context or repeat the earlier jobs' tokens; the lead keeps only the short reports.
- **One lane:** "Run git pull --ff-only. Read AGENTS.md, then docs/plan/quick-jobs.md. Do every open issue in Lane 1, lowest number first. Skip an issue labelled `in-progress`, and add that label before you start one. Merge each one before you start the next. At the end, report for each issue one sentence on what it did, then each problem not solved, one line each." A long lane fills the context: prefer one job per session, then `/clear`: "Do the lowest open issue in Lane 1, then stop."

The pull comes first: an old folder has old rules (2026-12-02: a lead session read the old file and ran only lane 2). This report replaces the report form in `AGENTS.md` for lane jobs. The details go in the pull request.
