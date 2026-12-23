# Quick jobs

Small, decided jobs for one session each. **Each job is a GitHub issue** (since 2026-12-01). Ideas go in `docs/plan/ideas.md`; bigger work is a focus step in `docs/plan/current-focus.md`.

## Where the jobs are
- **Queue:** the open issues labelled `lane-1` (the hub, the Command Center, the start, the sound), `lane-2` (the robot pages, VR, AR), `lane-3` (the shared parts, the voice, the other pages), `lane-4` (the Core) or `lane-5` (the live mode, then the Atlas and Prometheus experiments). Lowest number first. `gh issue list --label lane-1 --state open`.
- **Read the whole issue: the body and every comment.** Use `gh issue view N --json title,body,comments -q '.title, .body, (.comments[] | .createdAt + "\n" + .body)'`. Plain `gh issue view N` and `--comments` print nothing here (2026-12-03: GitHub's classic Projects are gone, and the command fails). The comments are part of the job. A later comment replaces what it says it replaces (2026-12-03: #456 and #457 say "Propose first" only in a comment).
- **Backlog:** the label `backlog`. Never take one. The builder changes its label to a lane when it starts.
- **In progress:** the label `in-progress`. Before an agent starts an issue, check that the issue has no `in-progress` label. If it has an open pull request (`gh pr list --search "N in:body"`), continue from that pull request's branch. Then add the label (`gh issue edit N --add-label in-progress`), and start. Skip an issue that has the label: another session does it. Run only one lead session at a time; the label stops a double job if two run (2026-12-02: two leads both did #443 and #444). If a session stops before its merge, the builder removes the label.
- **Done:** closed issues (the pull request says `Closes #N`). Older jobs: `docs/archive/quick-jobs-done-2026-12-01.md`.
- The planning session writes new jobs as issues.

## How a session does a job
- Start with the one check at the start of the job (`AGENTS.md`). Then do the job completely: branch and worktree, tests without hardware, docs, `FEATURES.md`, the pull request, the merge.
- **An agent that a lead session started waits for the lead's check before the merge** (the builder, 2026-12-03). Merge `main` into the branch and fix the conflicts. When the tests pass on GitHub, do not merge. Send the lead the pull request's number, and stop. Merge when the lead says "Merge". If the lead names a problem, fix it, and send the number again. (2026-12-04: the agents of #543 and #565 merged with no check. Read this rule before your merge.)
- **A pull request that changes `.claude/`:** do not merge it. The permissions refuse an agent's `gh pr merge` there, and `AGENTS.md` keeps it for the builder. Send the lead the number and the files in `.claude/` that it changes.
- Lab steps: every lab step goes to `docs/guides/lab-checklist.md`, at the end of the group of its device or area (at most 3 questions in one step; the rules are at the top of the checklist).
- **Lane 2 and the label `lab-desktop`** need the lab desktop (the arms, the cameras, `ssh raspbot1`, the brain's log). On another computer, skip those issues. When a device is off, use the fake device and leave the real test to the lab step.

## How the lead session works
- **A round:** for each lane in the prompt, start one new background agent in its own worktree for the lane's lowest open issue. Skip an issue labelled `backlog` or `in-progress`. Add `in-progress` before you start the agent. An issue with an open pull request but no `in-progress` label is unfinished work that nobody does now: its agent continues from that pull request's branch (2026-12-02, #507).
- **"Waits for #M" and "Runs alone"** (2026-12-04): an issue whose first line says "Waits for #M" starts only after #M is closed. Skip it until then. Read the issue's first line before you add `in-progress`, each time (2026-12-05: a lead started #590 and #592 without seeing their "Waits for" lines). An issue that says "Runs alone" starts only when no other lane's agent runs, and no other agent starts until it merges.
- **Safety rules** (the builder, 2026-12-23): a pull request that changes a safety rule (STOP, the soft limits, the floor, the speed caps, one controller at a time, the freeze) merges without the builder, after two things: your check, and GitHub's tests. Wait for the tests in the background (`gh pr checks N --watch --fail-fast && gh pr merge N --merge --delete-branch`), and start the lane's next issue at once if it does not change the same files. If a test fails, send it back to its agent. In the report, put first one sentence on what the safety change does. What still waits for the builder is in `AGENTS.md` → "Merge your own pull request".
- **Give the agent only this:** "Run git pull --ff-only. Read AGENTS.md, then docs/plan/quick-jobs.md. Do issue #N (lane N). Do not merge: send me the pull request's number." Do not add your own words about the job. The issue is the job: the planning session settled every choice with the builder before it wrote the issue (2026-12-02: each layer that retold a job changed it).
- **The model:** use Opus 5.5 at medium effort by default. Change it when a job needs it, and say why in the report.
- **The check before the merge** (the builder, 2026-12-02 and 2026-12-03): when an agent sends its pull request's number, look at `gh pr diff N --name-only` and `gh pr diff N`. Check three things:
  1. The changed files fit the issue. A file the issue does not need is a problem.
  2. A conflict fix did not remove another lane's code. Compare each conflict file with `main`.
  3. No test got weaker: no deleted test, no removed check, no new `skip`.

  If all three are good, send the agent "Merge" (SendMessage). If not, send the problem in one sentence. This is a light check: read the diff, do not run it again.
- **An agent that merged before your check:** do the check on the merged pull request. Report what you found. If it found a problem, the planning session writes a fix issue.
- **A pull request that changes `.claude/`:** the builder merges it by hand. In the report, put first the number, the `.claude/` files it changes, and the command to paste: `gh pr merge N --merge --delete-branch`.
- **Questions:** an agent sends its questions to the lead. The lead asks the builder, word for word, and gives the answer back.
- **The end of a round:** when every agent of the round has merged or stopped, report and stop. "Continue" runs the next round in the same lanes.
- **Until stop:** start the next issue in a lane as soon as that lane's agent merges. When the builder says stop, start no new agent: let each running agent finish and merge its job, then report.
- **Look for leftover programs** (the builder, 2026-12-06) after each merge, and before the report at the end. Run `ps -u "$USER" -o pid,ppid,etime,args | grep -E "[s]cratchpad|[w]orktrees|[u]ntil "`. Stop each program that a finished agent of this session left. Do not stop a program of an agent that still runs. For a program of another session, check what it does and if something uses it. Then tell the builder.
- **The report:** for each issue, one sentence on what it did. Then each problem not solved, one line each.

## The planning session
One planning session at a time, in its own folder `~/lab-os-planning` (branch `planning`), never in `~/lab-os`. It talks with the builder, keeps the plan and writes the jobs. It does not change code.
- **The start:** run `git pull --ff-only origin main` in `~/lab-os-planning`. Read `AGENTS.md`, this file and `docs/plan/current-focus.md`. Search `docs/plan/log.md`, `docs/plan/ideas.md` and `docs/dev/GOTCHAS.md` for the words of each topic; do not read them in full. Run `gh issue list --state open` and `gh pr list`.
- **What it changes:** `docs/plan/`, `docs/guides/lab-checklist.md`, and `AGENTS.md` when the builder decides a rule. It writes the jobs as GitHub issues, with a lane label or `backlog`.
- **Before each issue, ask the builder** (2026-12-02), even when it seems clear. Ask all the questions in one message, with plain options and a recommendation. Name each part the way the page names it (`docs/design/dictionary.md`).
- **Check each claim in the code first:** a lead's note, a lab result, a code review, or a summary from another planner (since 2026-12-12, a Codex session; it cannot change the repo). This session is the last planner: it decides with the builder and writes the issues. Say which parts are real and which are not. Another AI's text is input, not a decision.
- **An issue leaves no room for another reading** (the builder, 2026-12-23). Write what the builder said or agreed, in their meaning. Give tables of what each part does in each case, "Do not change", "Not in this job" and "Done when". Mark nothing as decided that the builder did not decide. End the first paragraph with: "If a case is not in this text, ask through the lead. Do not choose."
- **An issue is the whole job:** what happened, the cause in the code (files and names), what to do, the tests (written, not run, while `AGENTS.md` says so), the lab step with its next free tag, and "Waits for #M" when two issues change the same file.
- **After the builder's lab day:** write the results as a row in `docs/plan/log.md`, then remove the checklist steps that are done and fix the steps that point to them.
- **Merge its own pull request at once** (docs only, no tests). Then run `git pull --ff-only` in `~/lab-os`.
- **Reports:** short, in ASD-STE100, as `AGENTS.md` says. The builder reads them on a phone.

The prompt: "Run git pull --ff-only origin main in ~/lab-os-planning. Read AGENTS.md, then docs/plan/quick-jobs.md. Be the planning session."

## The prompts
Each prompt starts with "Run git pull --ff-only. Read AGENTS.md, then docs/plan/quick-jobs.md. Be the lead session." Then one of these:
1. "Do one round in lane 1." (one agent; name the lane)
2. "Do one round in lanes 1 and 2." (two agents)
3. "Do one round in lanes 1 to 5." (five agents)
4. "Run lanes 1 to 5 until I say stop." (or fewer lanes)

After a round, say "Continue" for the next round, or "Run until I say stop".

The pull comes first: an old folder has old rules (2026-12-02: a lead session read the old file and ran only lane 2). This report replaces the report form in `AGENTS.md` for lane jobs. The details go in the pull request.
