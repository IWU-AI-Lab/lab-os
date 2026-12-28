# Places: running lab-os somewhere other than the lab

lab-os keeps nothing about a particular place in its code (docs/plan/current-focus.md, rule 9). A **place** is wherever a brain runs: the AI lab, the builder's home, someone else's lab. Everything about it lives in one **config folder**.

The repo's own `config/` is the **lab's** place. Another place gets its own folder, **outside the repo**, with its own `.env`.

## The place's own changes: `local/`
The files in a config folder are the **defaults**. What a place changes itself goes into its **`local/`** folder: `config/local/` in the lab, `~/my-lab-os/local/` at another place. Git ignores `config/local/`.
- **The settings page writes there, and only the value that changed.** For example, the persona changed to Jarvis gives `local/place.yaml` with `persona: jarvis`, and the lab's floor switched off adds `limits: {floor: false}` there. While a venue is in use, the change goes only into that venue's file ("Venues" below).
- **The brain merges the files, value by value:** first the repo's `config/` (for a shared file), then the place's own file, then `local/`. The later file wins. A section (`hub:`, `limits:`) merges key by key. A single value or a list (`hub.modules`) is replaced as a whole.
- **So a new field in the repo reaches every place.** A place that changed other values in the same file keeps its changes.
- **To go back to the default,** delete the line in the `local/` file (or delete the file). A `local/` file keeps its comments when the page changes a value.
- **Also in `local/`:** `hub-devices.yaml` (each device's settings, "Devices" below), `screen-locks.yaml` (the Command Center's screen locks, issue #782), `command-center-lock.yaml` (hashes of the Command Center's PIN and cards, issue #785; the test mode has its own) and `table-maps/` and `arm-cameras/` (`docs/guides/ai-control.md` → "Table map").

## The test mode: `simulation/`
`uv run lab-os serve --simulate` (issue #563) is the test mode: test every page with a laptop and a phone, as if the lab's devices were connected.
- **Every robot and camera in `devices.yaml` is simulated.** The brain drives the two SO-101 followers (`so101-white`, and `so101-green` as the left arm; `--arm xarm1` drives a simulated xArm instead). Each Raspbot is simulated in a small room of its own, with a camera picture and a front distance (issue #657). Each camera gives a moving test picture. They go through the same safety layer as the real ones.
- **No real device opens,** also when one is plugged in: no serial port, no USB device, no camera, no Raspbot, no card reader, no adb. The green arms' rules stay: no green port opens and no training calibration file is read. The Training page starts nothing.
- **Every change goes to `simulation/`, beside `local/`** (`config/simulation/` in the lab; not in git): the settings from ⚙, the device names, the room's layout, the logs, the AI spend and the chats. `local/` is read as the start point and never written. A setting in `simulation/` wins over `local/`; "Reset to default" goes back to the real value. On its first start, the test mode copies the device names, the Command Center's layout, the secure address's certificate and the wake word clips from `local/`. Delete `simulation/` to start again from the real version.
- **The pages say it:** "Simulated" in the hub's Status Strip, and on each device's card (the hub's Devices panel, the Command Center, Monitor).
- **One mode at a time with `--open`** (issue #753): if a brain with the real robots already runs on this computer, `lab-os serve --open <device> --simulate` opens nothing and starts nothing, and says so. The same without `--simulate`, when the test mode runs. Stop the running brain first.
- **The Simulation page** (`/simulation`, issue #564; in All Pages only in the test mode) chooses the fake devices:
  - **Fake devices with screens.** Each has a name (its `?device=` name) and 1 to 4 screens, each with its own size: Newline 1600 × 900, Pi touchscreen 800 × 480, Desktop screen 1920 × 1080, Phone 412 × 915, Quest browser 1280 × 720, or any other size. The start set is the devices of `room.yaml`. The brain keeps the hub open on each screen by itself, so the Command Center, the hub's Devices panel, Open on… and Set Up the Room see each one, marked "Simulated". A screen with no tab goes back to its start screen after the hub's reset time, as an untouched hub does.
  - **Open** shows the hub as that device on that screen in a new tab, at the screen's size in CSS pixels. A screen bigger than the tab shrinks to fit, with the same layout. The tab takes the screen over: it shows what the screen showed, and the Command Center shows what the tab shows.
  - **Microphone and Speaker** (per device): a switch unplugs each one. With no microphone, the device's tab lists no microphone (the hub then has no microphone button), and the Command Center shows "No microphone". With no speaker, the tab plays every sound at volume 0; the brain does not know, as with a real device without speakers.
  - **Robots and cameras:** a switch unplugs each simulated one. An unplugged arm drops as a real arm whose USB is out, an unplugged camera gives no picture, and an unplugged Raspbot is not connected. They leave the live device list.
  - **Reset** (one confirmation) deletes everything in `simulation/` except its `logs/` (the brain's log is open there), and copies the start point from `local/` again.
  - The fake devices are kept in `simulation/simulation.yaml`.
- **To change a default for every place,** edit the file in `config/` and commit it.

Since 2026-11-20. Before, the settings page wrote into the files in `config/` (the lab's changes showed in `git diff config/`), and a place got a full copy of `theme.yaml` on its first change. That copy did not get new fields. A full copy still works: it is merged like any other layer.

## Start a new place
```bash
uv run lab-os new-place ~/my-lab-os                 # writes a starter (never overwrites)
uv run lab-os serve --config ~/my-lab-os            # the hub, with this place's name and devices
uv run lab-os-teleop --config ~/my-lab-os serve     # same option for Arm Control on its own
```
Or set `LAB_OS_CONFIG=~/my-lab-os` in your shell and leave out `--config`.

The starter has:
| File | What |
|---|---|
| `place.yaml` | `name` (the hub's title and the startup title), `persona` (who the assistant is, `docs/dev/personas.md`), `ai_budget_usd_month`, `claude_code_usd_month` (Claude Code's monthly limit as an API equivalent: `docs/guides/ai-control.md`), `chat_keep_minutes` (`docs/dev/chat.md`), how cautious to be with the robots: `active_devices` (the arms that the brain may open), `motion_allowed` (Robots May Move), `one_to_one`, `ai_tools`, `limits` and `limits_locked`; `wake_word` (on or off), `ai_modes` (what an AI may do with each robot: `default` and `robots`, issue #777), `drive_from` (other devices that may drive, by name or address: a name alone for every robot, `name: [robots]` for some;  `docs/archive/guides-2026-11-25/hub.md`), `domain` (not used yet: the secure address is deferred, `docs/archive/focus-2026-12-04-hub-voice-ai-demo.md` → step 7) |
| `devices.yaml` | the devices here; starts with the software arm only |
| `.env.example` | copy to `.env` in the same folder (your place's folder, not lab-os's `src/lab_os/place_template/`) and put your own API keys in it |

`place.yaml` may also say what the place is, in a few words (`about: "a lab where students build robots"`): the visitors' welcome uses it ("Welcome to the AI Comp Lab, a lab where …"; `docs/archive/guides-2026-11-25/hub.md` → "Visitor mode"). A fixed move like the wave is in `gestures.yaml` (shared, like `poses.yaml`).

**Visitor mode** (issue #805) is a switch on top of any venue ("hey Jarvis, it's demo time", or ⚙ → Visitor Mode). It changes what the hub shows, and nothing about a robot: the venue, the limits, the speeds, the AI modes and the persona stay as they are. It stays on when the venue changes. A restart ends it. `place.yaml` → `visitor_mode` says what it does here, and ⚙ → Visitor Mode has a switch for each line:

```yaml
visitor_mode:
  hide_settings: true   # ⚙ shows only the way out, and every change is refused
  hide_ai_spend: true   # the hub does not say what the AI costs
  cards:                # an id for each card (no dots)
    wave: {show: true, say: "Ask me to wave", ask: "Please wave hello to us"}
    vr-hub: {show: true, say: "Open the VR hub", line: "Put on the headset, then say it"}
```

`say`: the words on the card, and the label of its switch. `ask`: what a tap asks (without it, the card is only read). `line`: a short line under it. The two `hide_` lines are on when they are left out. With no cards, visitor mode still works: the hub shows none, and the welcome names none.

## Venues
A **venue** is a real place with a name, for example "Doe Hall Atrium", and a list of the settings that are different there (issue #806). **Each setting has one normal value:** the lab's, in the files above. A setting that is not in the venue's list has the normal value, also when the normal value changes later. There are only these two levels. The lab itself has no venue file: "in the lab" means "the normal values".

**What can be different in a venue:** every row of ⚙, except **Monthly AI Budget** and **Monthly Claude Code Limit** (there is one bill). Also each robot's Max Speed and AI mode, the arms that are used there (`active_devices`) and the room's layout (`room.yaml`). The last two have no row in ⚙: write them in the venue's file. These are the same in every venue: which screens may drive (`drive_from`), `start_off`, the screen locks, the PIN and the cards, each device's own settings, the calibrations, the table maps, the secrets and the logs.

**Where a change goes:**
| You are in | You change a setting, or an AI changes it | Saved |
|---|---|---|
| The normal values | | In `local/place.yaml`, `local/theme.yaml` or `local/speed.yaml`. It is valid in each venue that has no value of its own |
| A venue | To another value than the normal one | Only in that venue. The row says "Only in Doe Hall Atrium" |
| A venue | To the normal value, or **Reset** | The venue's own value goes |
| A venue | **Reset All to Default…** | The ⚙ values of that venue go. The normal values stay |

**The file** is `venues/<id>.yaml` in the place's folder. ⚙ writes to `local/venues/<id>.yaml` (in the test mode: `simulation/venues/`), and that file wins over the first one, value by value. It holds the name and only what is different, in a section for each file:
```yaml
name: "Doe Hall Atrium"
place: {persona: jarvis, master_max_speed: 50, ai_modes: {robots: {so101-white: read-only}}}
theme: {hub: {panels: {left: [project]}}}
room: {layout: {newline: core}}
max_speed: {raspbot1: 40}
```
A value `null` in `local/` says "not different here", over the place's own venue file. A key that is not known is refused, because a misspelled limit must not go away without a word. In the code, only `config.load_yaml` adds the venue: a reader of a setting needs no code for it.

**⚙ → Venues** (only on the brain's own computer, and only a person: no AI tool does it):
- **Use** switches to that venue. **Save as…** makes a venue from the one in use and goes to it: from the normal values it has no differences, from a venue it gets a copy.
- **Rename** changes only the name that people see. The file keeps its name.
- **Delete** asks first. It is not active for the venue in use, for the one that the next start uses, and for one with a file that ⚙ does not write.

**The switch** needs no restart, and no robot moves because of it. The robots' rules, the limits, each Max Speed and the AI modes are valid at once, together. A Speed above its new limit goes down to it, and never up. A STOP and visitor mode stay on. A question of an AI that waits, and each yes, end: the AI must ask again. A setting that needs a restart shows in ⚙'s bar. The brain refuses the switch, with the reason, while a robot moves, a person drives, or an AI task, a program or a wave runs. It also refuses it when an open arm is not one of the venue's arms: the brain never lets go of an arm for a switch, because an SO-101 goes limp.

**The pages after a switch:** the hub on every screen shows the venue's name, buttons, panels and colors in a few seconds, with no reload. The VR hub shows the name and the buttons in the same way (issue #815). Its colors, fonts, clock, Level of Detail, startup and the assistant's picture load with the page. When these are different in the venue, a message at the top of the Core says so, with **Reload**. The VR hub never reloads by itself for this, because a reload ends VR or AR.

**The start:** the brain uses the venue that was in use last (`venue:` in `local/place.yaml`; no such line: the normal values). `lab-os serve --venue "Doe Hall Atrium"` and `$LAB_OS_VENUE` win for that run. They take the name or the file name. If the venue's file is missing or wrong, the brain does not start, and says which file and what is wrong. It never uses the normal values in its place without a word: they can permit more.

**Files from before 2026-12-27** (a full profile for each venue) move once, at the first start: the values of the place's venue become its normal values. The log names each value that is dropped. A place's own old file gets the ending `.old`.

## Which file comes from where
- **Place files** are only ever read from the place's own folder (and its `local/`): `place.yaml`, `devices.yaml`, `venues/`, `room.yaml` (which device shows which page, quick job 71; a place without one gets "the room's layout is empty"). A home brain never borrows the lab's name, devices or venues. If one is missing, lab-os stops and says so.
- **`local/speed.yaml`** (issue #776) is written by the brain: each robot's Max Speed, in percent (`max_speed: {raspbot1: 60}`). A robot that is not in it has 100 %. The Master Max Speed is `master_max_speed` in `place.yaml`, 100 when it is not there. If a value is not a number, the brain does not start, and says which value.
- **`local/raspbot-calibration.yaml`** (issue #657) is written by the brain: the calibration of each Raspbot, by the car's name. A car without one uses estimates.
- **`local/ai-pictures/`** (issue #674) is written by the brain: the pictures that an AI task's model got. The brain deletes each one after 1 hour.
- **`local/hub-devices.yaml`** (since step 8) is written by the hub itself: each device's own settings by name (⚙ → This device; `docs/archive/guides-2026-11-25/hub.md` → "Devices"). It appears on the first change; a place without one starts with every device at the defaults.
- **Shared files** come from the repo's `config/`. `theme.yaml` merges the place's own `theme.yaml` and `local/theme.yaml` over the repo's (above). `poses.yaml` (per arm model), `models.yaml` and `personas/`: the place's own file replaces the repo's. `robots/` (the robot profiles, `docs/dev/robot-profiles.md`): a file in the place's own `robots/` folder adds a robot, or replaces the repo's file of the same name.
- **`.env`**: the place's own `<folder>/.env`. For the repo's `config/` it's the repo's `.env` (the top folder, next to `pyproject.toml`). Variables already set in the shell win over the file. If the file isn't there, `lab-os serve` logs `no …/.env: no API keys` with the exact path it looked for. `new-place` never copies a `.env`, so keys never spread to a new place.
- **The lab's protected devices come along to every place:** anything `off_limits: true` in the repo's `config/devices.yaml` is refused at every place, and anything `borrowed: true` (the green arms and their cameras, since step 11) keeps its rules at every place (no motor setup or calibration, driven with a copy of the training calibration, which is only read), even if another folder's `devices.yaml` lists it differently. They're only drivable where `active_devices` lists them. Switching folders can never weaken them.
- **Two kinds of protection in `devices.yaml`:** `off_limits: true` = never opened (refused by name, port and USB serial; an entry without a serial blocks that whole USB model). `borrowed: true` = another project's device: lab-os may drive or use it, but `so101_setup` refuses it (also by board serial), it's never a command-line default, and `training_calibration: robots/so_follower/sheep.json` names its training calibration in LeRobot's cache (read only, the source of truth): lab-os drives with its copy in `calibration/<name>/` and refuses if the two differ.
- **One program per port, everywhere:** before an SO-101 port or a camera is opened, lab-os checks that no other program has it open (`/proc` on Linux, `lsof` elsewhere) and refuses with a sentence naming it.
- **An arm's table height:** `table_z_cm` (default 0) is where the table is in the arm's own heights, whose 0 is the bottom of its base: negative for an arm standing on a plate (`so101-white`: −1.6). The AI tools, `pick_at`, the floor and Arm Control then measure every height from the table (quick job 28).
- **Cameras by socket:** identical cameras share a serial, so a camera is `kind: camera` with `socket: usb-0:7` (the USB part of its `/dev/v4l/by-path/` name; `ls -l /dev/v4l/by-path/` lists them without opening anything). A camera on the same USB hub as its arm can be `beside: <arm>` with `hub_port: "2"` (its port on that hub, quick job 115): the name then follows the arm to any socket. `uv run lab-os usb` prints both for each camera plugged in. Never `/dev/videoN`.

## Your own arm
Add it to your `devices.yaml` (by `/dev/serial/by-id/…` path and USB serial, like the lab's), add its name to `active_devices` in your `place.yaml`, then `lab-os serve --config ~/my-lab-os`: the brain finds it when it is plugged in, and `--arm <its name>` puts it in the right hand. `--arm` accepts `fake`, `fake-xarm1` or any SO-101 (`kind: so101`) or xArm (`kind: xarm1s`) in the place's device list. Calibration files go to the repo's `calibration/<arm name>/` (one folder per arm, so a home arm with its own name never touches the lab's).
