# Dev Setup — Claude Code + robots

How development works for the lab-os project. Companions: `docs/plan/log.md`, `docs/plan/current-focus.md`, `docs/archive/guides-2026-11-25/network-setup-checklist.md`.

---

## The one rule: robots stay thin
**Never install editors, Claude Code, or other heavy dev tools *on* the robots.**

Why VS Code's SSH was unstable on the Raspbot: VS Code's "Remote-SSH" installs and runs a whole VS Code server program *on the robot*. That eats RAM and storage a small robot computer doesn't have. Plain terminal SSH only runs a tiny shell, so it was fine. The Claude desktop app's SSH mode does something similar (installs Claude Code on the remote machine, needs ~1 GB free) — fine for a full computer, not for a robot.

So: **all the heavy stuff lives on the Linux lab desktop** (or your laptop). Robots only receive files and run their small programs.

---

## The setup
```
 You ──► VS Code + Claude Code extension   (or Claude desktop app, "Local" session)
            │        running on the LINUX LAB DESKTOP ("brain"/dev machine) — or your laptop
            │
            ├── code lives here, in one git repository (also pushed to a public GitHub repo)
            │
            └── plain ssh / rsync ──► raspbot1, raspbot2, pi5-1, jetson1, …
                                      (robots only run small programs)
```

### 1. Home base: the Linux lab desktop
- Install **VS Code** + the **Claude Code extension** (graphical panel inside VS Code — no terminal needed for chatting with Claude).
- Optionally the **Claude desktop app**, using a **Local** session. The Linux version is in beta, so VS Code is the more dependable main option.
- **Don't use cloud sessions for robot work.** Cloud sessions (Claude Code on the web) run on Anthropic's servers, which can't reach devices on the lab's private network. (They're fine for pure-software work — see "Working away from the lab.")

### 2. Using the web UI or phone anyway: Remote Control
Claude Code's **Remote Control** lets you continue a session that's running on the lab desktop from claude.ai/code in a browser or from the Claude phone app. The work still runs on the lab desktop (so it can still reach the robots). Lab desktop must be on and online. (Confirmed working.)

### 3. How Claude reaches the robots
- **Run a command on a robot:** `ssh raspbot1 "command"` — Claude does this itself.
- **Send code to a robot:** a deploy script using `rsync`, then restart the robot's program.
- **Edit robot code:** always edit the copy in the git repo, then deploy. Never edit directly on the robot.

### 4. Making SSH robust
Add to `~/.ssh/config` on the desktop (Claude can do this):
```
Host *
    ServerAliveInterval 30        # keeps idle connections from silently dropping
    ServerAliveCountMax 4
    ControlMaster auto            # reuse one connection for many quick commands
    ControlPath ~/.ssh/cm-%r@%h:%p
    ControlPersist 10m
```
- **Long-running robot programs run as system services** (systemd), so they survive dropped connections and restart after crashes.
- For hands-on sessions on a robot, use `tmux`.

### 5. Guardrails for Claude
In the project's `.claude/settings.json` (permission rules):
- **Allow without asking:** `ssh` to known robots for read-only checks, `rsync` deploys, `git` commands, running tests.
- **Always ask first:** `sudo`, deleting files, rebooting devices, and (in a coding session) **running anything that makes a real robot move**. The brain's move tools themselves are allowed without asking since 2026-11-14 (`docs/guides/ai-control.md` → "Permissions").
- `AGENTS.md` in the repo tells every AI coding agent the rules (`CLAUDE.md` points to it, for Claude Code) and points to **docs/plan/current-focus.md** and **docs/plan/log.md**.
- **Git is the undo button:** commit often.

---

## A new brain computer (quick job 150, 2026-11-26)
Run `./scripts/install.sh` in the repository folder (`README.md` → "Install"). It installs uv, runs `uv sync --extra so101`, then `uv run lab-os setup` (`src/lab_os/brain_setup.py`). The setup checks each part below and prints one line for each: **OK**, **DONE** (it did it now), **TO DO** or **OPTIONAL**. It does the steps without `sudo` itself. It never runs `sudo`: it prints those commands at the end, in one block to paste. Run it again after them: a part that is ready stays as it is. `--no-so101`: a computer that drives no SO-101 arm.

| Part | Why the brain needs it | The setup |
|---|---|---|
| uv and `.venv` (Python 3.12) | everything | `install.sh` installs uv and runs `uv sync` |
| LeRobot (the `so101` extra, ~5 GB) | the SO-101 arms (OpenCV is in the base install since issue #657) | `install.sh`; a plain `uv sync` removes it again |
| The models in git (`models/openwakeword/`, `models/smart-turn/`, the robot models) | the wake word, the end of a spoken question, the 3D views | checks them |
| The labels model (`models/labels/yoloe-26m.onnx`, not in git) | the Raspbot's labels | builds it when it is missing or the words changed (`lab-os labels build`: the internet, a few GB, some minutes) |
| The files on the list in `src/lab_os/downloads.py`: the Kokoro voice (`downloads/voices/`), scrcpy (`downloads/scrcpy/`) | the assistants' first voice, Quest view | downloads them. `lab-os serve` does it too, in the background (issue #771) |
| `.env` and an AI key (`OPENAI_API_KEY` or `GEMINI_API_KEY`) | the chat and the voice | makes `.env` from `.env.example`; you put the real keys in it |
| `ffmpeg`, `adb`, `lsof`, `ssh`, `rsync` (apt) | the Raspbot's `.mp4` recordings, the Quest, the check that no other program uses a port, the Raspbot | `sudo apt install …` |
| A Chrome-like browser | the hub's own window (`lab-os serve --open`, the icon) | Google Chrome's `.deb` |
| The `dialout` group, and the `video` group when a camera is closed | the arms' serial ports, the cameras | `sudo usermod -aG …`, then log out and in |
| `libhidapi-hidraw0` and the xArm USB rule (when `devices.yaml` has an xArm) | the xArm arms | `sudo apt install …`, `sudo tee /etc/udev/rules.d/99-xarm.rules` |
| `ssh raspbot1` (each Raspbot in `devices.yaml`) | `lab-os raspbot deploy`, the Raspbot's labels | adds its name to `~/.ssh/config`; you run `ssh-keygen` and `ssh-copy-id` |
| LeLab (optional) | the Training page (green arms) | `uv tool install …` |
| The "Start lab-os" icon (optional) | start the brain with one press | `uv run lab-os icon --device desk` |

Not checked (only for working on lab-os): Node (the JS tests, `~/.local/bin`; `tests/test_page_scripts_syntax.py` runs `node --check` on every page script, issue #523), `gh`, VS Code and Claude Code. The browser tests (`tests/headless.py`, issue #507) use Playwright's own Chromium (`uv run playwright install chromium`, no sudo), else Google Chrome. On GitHub they use the Chrome that the runner has. uv installs Python packages only, so the system parts stay apt commands (the usual bootstrap and "doctor" pattern: GitHub's "Scripts to Rule Them All", `flutter doctor`).

---

## Branches and folders (2026-10-28)
- **`main` always runs.** Every change reaches it through a pull request (PR).
- **One branch per coding task** (e.g. `xarm-driver`), merged to `main` when tested, then deleted. GitHub can delete merged branches automatically: repo **Settings → General → "Automatically delete head branches"**.
- **One folder per Claude session**, so sessions can't switch branches under each other (git worktrees: separate folders, same repo):
  - `~/lab-os` — coding sessions (the task branch).
  - `~/lab-os-design` — design sessions, branch `design` (`docs/design/`, `config/theme.yaml`).
  - `~/lab-os-planning` — planning/brainstorm sessions, branch `planning` (docs only). Open this folder in VS Code for planning. Merge `planning` into `main` by PR after each planning topic.
- Long-lived branches (`planning`, `design`): GitHub's auto-delete removes them after each merge. Recreate from the planning folder: `git fetch && git merge --ff-only origin/main && git push -u origin planning`.
- Create another folder when needed: `git worktree add ../lab-os-<name> -b <branch>`; list them: `git worktree list`.
- **Parallel coding sessions (2026-11-09):** one folder + branch per step (run `uv sync` in each new folder). Only run steps in parallel that don't share files (e.g. typed chat vs. MCP read tools vs. cameras; not chat vs. screens, which both change the hub page). Each session only edits its own step's lines in `docs/plan/current-focus.md`, and merges `main` into its branch and runs the full tests before its PR. Remove a folder when its branch is merged: `git worktree remove ../lab-os-<name>`.

## The tests on GitHub (issue #697, 2026-12-08)
To run all tests on your computer, use `uv run pytest -q -n auto`. It uses every CPU and takes about 2 minutes on the lab desktop. Without `-n auto`, the tests take 13 minutes there.

`.github/workflows/ci.yml` runs these jobs at the same time:
- **lint**: ruff's lint and format checks.
- **tests 1, 2 and 3**: each part runs about a third of the tests' time. `pytest-split` chooses the part from the times in `.test_durations`. A test with no time there counts as an average test, so a new test needs no change. `tests/test_ci.py` checks that every test is in exactly one part.
- **check**: waits for all the others. It is green only when all of them passed.

**A pull request that changes only documents** runs lint and the tests with the mark `@pytest.mark.documents`, in part 1. Parts 2 and 3 end at once. Documents are the texts and pictures in `docs/` and the `.md` files at the top of the repository (`scripts/ci_scope.py`). For all other changes, and for each push to `main`, all tests run. When a new test reads a document of this repository, put the mark on it.

When one part takes much longer than the others, measure the times again: run `uv run pytest -q -n auto --store-durations --clean-durations`, then commit `.test_durations`.

## Working away from the lab
**Most of the system is plain software and can be built anywhere** — your own laptop at home. Give home its own config folder (its name, devices, settings, `.env`): `uv run lab-os new-place ~/my-lab-os`, then `uv run lab-os serve --config ~/my-lab-os` (`docs/dev/places.md`).

### What works at home
- The core: the brain, slots and plug-in structure, message protocol, model router, agent harness, GUI, boot animation, voice pipeline (with your laptop's mic), personas.
- **Fake ("mock") robots:** a plug-in that accepts the same commands as a real robot and just prints them or draws them on screen. Build every robot plug-in against a fake first — it's faster, safer, and forces a clean robot interface.
- **Simulation (optional):** physics simulators (e.g. MuJoCo) can run a virtual arm for testing inverse kinematics before touching the real one.
- **Quest without a Quest:** a browser WebXR emulator extension, or recorded hand-tracking data replayed into the system.
- **The webcam page without hands in front of it** (`/webcam`): your laptop's camera works. For a repeatable test, Chrome can use a video file as its camera: `--use-fake-device-for-media-stream --use-fake-ui-for-media-stream --use-file-for-fake-video-capture=hands.y4m` (make the `.y4m` with ffmpeg from any video or photo of hands; it loops).
- **The Raspbot's recordings** become `.mp4` with `ffmpeg` on the brain's computer (`sudo apt install ffmpeg`; the lab desktop has it). Without it, they stay `.mjpeg`.
- **Claude Code:** local sessions on your laptop; cloud sessions are also fine here because no lab devices are involved.

### What needs the lab
Real robots (calibration, real motion, delays), the Quest with the real arm, the network/router, the device census.

### How code moves between home and lab
- Keep the repository on **GitHub** (public: no secrets, no private data). Push from home, pull on the lab desktop (and the reverse).
- **Secrets never go in git** — each machine has its own local secrets file.
- Write code that runs on both your laptop and the lab desktop (Python works on Windows/macOS/Linux; on Windows, WSL gives you a Linux environment).
- **Optional:** if the professor allows, borrowing a small arm (the xArm) and a Quest lets you test real Arm Control at home.

### Rhythm
Build at home against fakes → test in the lab on real hardware → note surprises in the gotchas list → repeat.

---

## Standards
Device names, accounts, folders on robots, logs, secrets and principles: `docs/plan/log.md` → "Standards" (the one list). Hacks: `# HACK:` + a line in `docs/plan/current-focus.md` → "Hacks to clean up".

**Terminal output** (quick job 40, 2026-11-19): `src/lab_os/term.py` holds the one rule, after clig.dev and no-color.org. Colour goes only to a terminal. `NO_COLOR` (not empty) switches it off, and `FORCE_COLOR` switches it on. A new command calls `term.setup_logging()` for its log (the time, the part's tag, amber warnings, red errors; the `colorlog` library). It prints a warning with `print(term.warning(...))` and an error with `term.error(...)`. Its entry point in `pyproject.toml` is `run = term.exit_in_red(main)`, so a `SystemExit("...")` message shows in red. Keep each line's words: lab checks copy them. **The log file** (quick job 85): `lab-os serve` also writes its log to `config/local/logs/brain.log` (the place's `local/logs/` with `--config`), with the date and no colours (`src/lab_os/brainlog.py`). A new file starts at midnight, and 4 days are kept. `lab-os logs` prints the end, `lab-os logs --at 18:14` the minutes around that time. `print()` lines are not in it: the start's lines are log lines since issue #593.

**The terminal log** (issue #593, `src/lab_os/term.py`, `src/lab_os/logparts.py`): each line is the time, the tag of its part (`VOICE`, `ARM`, `RASPBOT`, `HUB`, …) in a column, and the message. The same line again within 30 s is counted, and one line says "×12 in 30 s". The terminal shows events, warnings and errors. Log a routine line (timing, each page connecting, each poll) with `log.info(..., extra=term.ROUTINE)`: it goes to the log file only, unless `lab-os serve --verbose`. `lab-os serve` holds the lines of its start until the startup summary is printed (`src/lab_os/startup_summary.py`).

**A new module in the terminal log** (a robot plug-in, a page with its own server part): add its part in its own file, when the module is imported. Change nothing in the shared code.

```python
from lab_os import logparts


def _summary(start: logparts.Start) -> logparts.Line:  # start.app: the brain's app; start.args
    return logparts.Line("ok", "Grippy", "grippy1 on USB")  # mark: ok, warn, missing or off


logparts.add_part("GRIPPY", "fg_141", __name__, basic="purple", summary=_summary)
```

The tag has 8 letters or fewer. The colour is a `colorlog` name (`fg_0` to `fg_255`); `basic` is one of the 8 basic colours, for the old Windows console. Do not use amber or red: they are for warnings and errors. The loggers named (and the loggers under them) get the tag. The summary line comes after the Arms line. The Raspbot does this in `src/lab_os/plugins/raspbot/driver.py`, the ROS 2 plug-in in `src/lab_os/plugins/ros2/driver.py`. A robot plug-in names its package (`lab_os.plugins.<name>`), so that each of its modules gets the tag (`docs/dev/add-a-robot.md` → Steps).

---

## Sources
- Claude Code in VS Code: https://code.claude.com/docs/en/vs-code.md
- Claude desktop app (Local / Cloud / SSH sessions; Linux beta): https://code.claude.com/docs/en/desktop.md
- Remote Control: https://code.claude.com/docs/en/remote-control.md
- Claude Code on the web (cloud sessions): https://code.claude.com/docs/en/claude-code-on-the-web.md
