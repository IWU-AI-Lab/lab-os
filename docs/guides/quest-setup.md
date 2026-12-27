# Arm Control with the Quest

The Arm Control page shows a WebXR page and gets the controller data over a WebSocket. `lab-os serve` (the brain) drives the SO-101 that is plugged in, else the fake arm. With the brain, the page is **http://localhost:8080/arm-control** (`/teleop` opens the same page). `lab-os-teleop serve` runs Arm Control alone, on the fake arm unless you name a real arm (`--arm xarm1`, `--arm so101-white`); its page is `http://localhost:8080/`. In a coding session, ask the builder before a real arm moves (`AGENTS.md`).

```bash
uv run lab-os-teleop serve                         # the headset page and the fake arm
uv run lab-os-teleop serve --record recordings/try1.jsonl
uv run lab-os-teleop replay tests/fixtures/sample_clutch.jsonl --loop   # no browser needed
```
To watch the arm, open **http://localhost:8080/monitor/so101**. In VS Code, the Run and Debug panel has a button for each command (`.vscode/launch.json`).

## What the page shows
- **The 3D view** shows the joint angles that the arm's driver gets. Select the model in its list: SO-101 or xArm 1S, each as the real meshes or the light model (fewer triangles). Drag to turn the view. Scroll to zoom. It works offline.
- **The joint readout** has one row for each joint. A note on a row shows a joint that the driver clamped or holds outside the arm's limits. While the arm is frozen, it is dark red.
- **The status panel** in the headset shows the state as a coloured label (cyan Holding, green Following, amber No controller, dim Held still, grey Connecting), the gripper's opening, the speed and how to drive.
- In VR there is a dark room with a table. In AR (passthrough), the arm is a see-through ghost over the real room. For a lighter arm, add `?xrarm=stick` to the address.

## The controls
With the controllers:
- **Grip** (hold): the clutch. The arm follows, relative to where it is.
- **Trigger:** the gripper. Released = open. Fully pressed = closed.
- **A or X:** stop, also while an AI tool moves the arm.
- **Right thumbstick** up or down: the speed, in 5 % steps, up to the arm's limit. The Speed slider on the page does the same.
- **Left grip** (hold): move and turn the 3D arm onto the real arm. **Y** puts it in front of you, a little below your eyes, turned the way you look. The real arm does not move. The Quest's browser keeps the position. Then a hand move toward the front of the arm moves the gripper forward, from any side.

The arm freezes when you release the grip, when tracking stops, when the connection drops, or when the session ends. After a freeze, release the grip and press it again. When the Quest's cameras do not see the controller for less than 0.5 s, the arm holds still, then follows again.

**Bare hands:** in the hub's VR or AR Arm Control, select **Options** → **Hand → Arm** → **Hands**, then put the controllers down. Without Hands, controllers put down hold the arm still. **Switch to Hands by Itself** (Off by default) lets the hands drive while the controllers are down.
- The **right wrist** moves the arm. Hold a **left pinch** for the clutch. A **right pinch** is the gripper.
- Release the left pinch to stop. There is no stop gesture: release the pinch, or press STOP on a screen.
- The ball on each hand grows as you pinch, and turns green while it holds the clutch or the arm follows.
- A pinch with the palm up opens the Quest's own menu. Pinch with the palm down or to the side.

## 1. At home: replay (no setup)
Run `uv run lab-os-teleop replay tests/fixtures/sample_clutch.jsonl --loop`. It plays a 7-second recorded session. Open the monitor page to watch it. To make it slower, add `--speed 0.5`. Control is relative, so each loop adds the same motion until the joints reach their soft limits (3° inside the real limits).

## 2. At a computer: desktop control
1. Start Arm Control: `uv run lab-os-teleop serve` (the fake SO-101), `--arm fake-xarm1` (the fake xArm), or `--arm xarm1 --speed 0.2` (the real xArm).
2. Open **http://localhost:8080/**.
3. In the **Controls** box, select a **mode** under "Desktop control".
4. Click **Desktop control**. The page takes the pointer.

To leave, press **`** (the key above Tab) or **Esc**. The arm freezes, and another page can take control. In full screen in Chrome or Edge, Esc does only that; hold Esc to leave full screen. **X** is the page's Stop in every mode.

| Mode | How | What it sends |
|---|---|---|
| **Keys** (default) | Hold a key to turn one motor: D/A base, W/S shoulder, R/F elbow, T/G wrist tilt, Q/E wrist roll, V/C gripper. Shift = slow. | joint movement, never IK |
| **Mouse** | Hold 1 to 5 (base, shoulder, elbow, wrist tilt, wrist roll) and move the mouse. The left and right buttons open and close the gripper. Shift = slow. | joint movement |
| **Virtual hand** (prototype) | A simulated Quest controller: Space = clutch, WASD/RF move it, the arrows tilt and roll, C = gripper. | a pose: IK on the xArm, joint space on the SO-101 |

**The real xarm1:** clamp the arm, clear the area, and keep the power plug near you. If the servos are limp, press the board's **Run** button. Stand **behind the arm, opposite the controller board**: then "forward" and "right" agree. The motors move only while you hold a key or a button.

## 3. At home: the WebXR emulator
1. In Chrome or Brave, install Meta's **Immersive Web Emulator** extension.
2. Run `uv run lab-os-teleop serve --record recordings/emulator.jsonl`.
3. Open **http://localhost:8080/**. Open DevTools (F12), then the **WebXR** tab. Select a Quest 3 device.
4. Click **Enter AR** or **Enter VR**. **Desktop control** stays available.
5. In the WebXR tab, drag the right controller's gizmo, and use the grip and trigger sliders.
6. Press Ctrl+C to stop. You can replay the recording (section 1).

`localhost` is a secure address, so WebXR works over `http://` without certificates.

## 4. The real Quest over USB
The Quest's browser opens `http://localhost:8080`. **`adb reverse`** sends the headset's port 8080 through the USB cable to the desktop, so the browser sees a secure address.

Do this one time:
1. Switch on **Developer mode** on the Quest (the Meta Horizon phone app → Devices → the headset). The headset must belong to a Meta account in a developer organization. *The person who controls the lab's Meta account must do this.*
2. Install adb on the desktop: `sudo apt install adb`.
3. Connect the Quest with a USB-C data cable. In the headset, accept **"Allow USB debugging"** and select "always allow from this computer".
4. Run `adb devices`. It must show the headset as `device` (not `unauthorized`).

Each time:
1. Run `uv run lab-os serve` (with a real SO-101: `uv run --extra so101 lab-os serve --speed 0.2`). The brain runs `adb reverse tcp:8080 tcp:8080` by itself each time the Quest connects. With `lab-os-teleop serve`, run that command yourself after each new connection of the cable.
2. In the headset, open **Quest Browser** → `http://localhost:8080/arm-control` → **Enter AR**.
3. Hold the grip and move the controller. On the desktop, `/monitor/so101` must follow.

Without `--speed`, **Speed** starts at 50 %. It never goes above the arm's limit: the lower of its **Max Speed** (Arm Control) and the **Master Max Speed** (⚙ → Robots). Close all desktop-control tabs first: one page has control at a time. Ctrl+C switches the torque off and the arm goes limp: hold it, or put it down low first.

### The relative mode (the default)
10 cm of hand moves the gripper 10 cm. The arm follows at up to 180°/s × **Speed**: 90°/s at 50 %. With `--speed 0.2`, it is 36°/s: push the right thumbstick up for more. Hot servos (60 °C) slow it down.

### The 1:1 mode
The gripper stays with your hand. On the Arm Control page, select **Hand → arm → 1:1** (the brain keeps it until it restarts). Then, in the headset:
1. Put the 3D arm on the real arm: hold the left **Grip**, move it onto the real arm, then release.
2. Put your right hand in the **green ball** at the 3D gripper and hold **Grip**. The panel says "Reach the gripper: 14 cm" until you are within 8 cm.
3. Move. The gripper goes where your hand goes. Out of reach or below the table, the arm waits as close as it can. Release to pause.

- **Speed:** the Speed slider does not slow 1:1. Each joint turns as fast as the hand needs, up to 180°/s × the arm's limit. To make it slower, set a lower **Max Speed** on Arm Control: 50 % is 90°/s. To switch 1:1 off in a venue, use ⚙ → Robots → **Arm Control 1:1**, then restart the brain.
- **Scale:** nothing scales the hand. If 1:1 feels wrong on the real arm, the cause is the arm (sag, the height offset) or the delay.
- **The servos' health:** with a real SO-101, the brain logs each servo's temperature, load and voltage every 5 s to `logs/servo-health/<date>_<arm>.jsonl`. A servo at **60 °C** slows 1:1 to the relative speed ("1:1 slowed: servos warm"). The servos switch off at 70 °C.
- Tilt and roll stay relative. Desktop control and old recordings stay relative. To replay a recording in 1:1, add `--mode one_to_one`.

### Tuning
When the arm does not follow well, record a session, then replay it without the Quest and the real arm:
```bash
uv run lab-os serve --arm so101-white --speed 0.2 --record recordings/quest-$(date +%F).jsonl
uv run lab-os-teleop replay recordings/quest-2026-11-10.jsonl      # the fake arm; watch /monitor/so101
```
Give the recording to Claude to find the problem ("at 0:40 the elbow straightens"). The settings are in `MappingConfig` (`src/lab_os/teleop/mapping.py`): `tip_m_per_hand_m` (1.0: the relative scale), `capture_m` (0.08: how near the hand must be to grab in 1:1), and the relative speed in `TeleopLoop.relative_cap()`. The floor is the same as for the AI tools (`docs/guides/ai-control.md` → "Limits").

## 5. The hub in VR
In the Quest's browser, open the hub's address (`http://localhost:8080` over USB, or `http://<the brain's address>:8080` over Wi-Fi). The Quest gets three choices: **Enter VR**, **Enter AR**, and **Use the hub in the browser instead**.
- Save the address as a bookmark, or install the hub as an app (the browser's menu → Install).
- Over Wi-Fi, VR and AR need a secure address. In the Quest's browser, open `chrome://flags`, find "Insecure origins treated as secure", add `http://<the brain's address>:8080`, select Enabled, then Relaunch. The Quest's address must also be in `drive_from` to drive.
- In the hub in the browser, **Arm Control** opens the Arm Control page. Desktop control is not available in the headset.

After Enter VR (or Enter AR), the startup plays around you. Pull the trigger (or pinch) to start; do it again to skip the startup. Then:
- Point at a panel and pull the trigger (or pinch) to open its details.
- **⏻, EXIT and ×** are together, in this order, under the core on the hub, on the tab of an open module, and under the status box in Arm Control. **⏻** opens **Back to the start screen**, **Put the hub back** and **Exit**. **EXIT** leaves VR or AR. **×** closes the open page. **B** also goes back. **Y** does not close a page.
- **⚙** opens Settings, with the same groups as on the screens. **This Device** is the Quest. A change saves at once, with "✓ Saved". Change names and lists on a screen (VR has no keyboard). The brain's settings change only when the Quest is connected by USB.
- **Asking:** point at the ask line under the core and hold the trigger (or a pinch) while you talk.
- **Monitor** and **AI Control** show the arm as a hologram, with each joint's angle, who has control, and STOP. They do not drive. **Cameras** shows the arm cameras.
- **Arm Control** opens around you. The arm follows your controllers or hands, as on the Arm Control page. The status box says what the arm does, and who has control. **A or X** stops the arm. **A and X together** stops every robot (Stop All). After a STOP, press **Resume** over the status box with the trigger. Under the box are **STOP** and **OPTIONS** (the speed, **Hand → Arm**, the **3D Arm**'s look, **Put the 3D Arm in Front**: the same as **Y**). The arm holds still when you go back, leave VR, or input stops.
- **Raspbot Control** opens the Raspbot with its camera as your eyes (`docs/guides/raspbot.md` → "Drive it from the Quest").
- **Move a window:** point at the window and hold the grip, or hold the trigger (or pinch) on the thin bar under it. Move your hand, then release. In Arm Control, the small core stays at the lower right of your view; on a window, at the window's corner.
- **Move the whole hub:** hold the trigger (or pinch) on the thin bar under the ask line, or point at the hub and hold the grip. The core, the panels and the module buttons move together. The hub stays at the new place the next time you open it in this browser. To put the hub back at its first place, open **⏻** and select **Put the hub back**.
- **Move the Arm Control window** (the status box with its buttons): hold the trigger (or pinch) on the thin bar under it. The grip does not move it, because the grip is the clutch. The window does not move while you hold the clutch. Moving the window never moves the arm.
- When the brain stops, or stops answering, the hub shows "lab-os is off" or "lab-os is not reachable", with **EXIT**.

**Tests without a headset:** the Immersive Web Emulator (section 3) also works for `/xr`.
- For a scripted test, Meta's emulator engine (`npm i iwer`, with `playwright-core` and Chrome) runs the page headless. Install `IWER.XRDevice(IWER.metaQuest3)` with `installRuntime({ forceInstall: true })` before the page loads, click Enter VR, aim with `controllers.right.quaternion`, press with `updateButtonValue("trigger", 1)`, and take screenshots. On the Mac, launch Chrome with `--use-angle=swiftshader --enable-unsafe-swiftshader`.
- `/xr?slow=10` plays everything ten times slower and without sound.
- `/xr?preview&passthrough` draws the preview the AR way, over the page.
- Headless Chrome draws at about 7 frames a second, so the dead-man stop freezes the arm right after the clutch engages. The arm follows only with the headset.

## 6. Two arms at once
The right controller drives one arm, and the left controller drives a second arm at the same time. The two arms can be of different models (an SO-101 and an xArm).

**Choose the arms.** With two or more arms connected, **Arm Control** has two lists at the top: **Right Hand** and **Left Hand**. In the headset, the same lists are in **Options**.
1. Release the grips and the keys.
2. Select an arm in **Right Hand**. The keys, the mouse, the Virtual Hand and the webcam drive this arm too.
3. Select another arm in **Left Hand**, or select **None**.
4. Hold a grip or press a key to drive. Nothing moves before that.

An arm that you do not choose any more stays where it is, and holds. An arm that you plug in later comes into the lists in a few seconds. **so101-green** opens only when you select it. If LeLab uses it, the page says so, and you cannot select it.

At the start, the brain chooses the arms itself: with both SO-101s plugged in, the white arm is in the right hand and the green arm in the left hand. To choose at the start:
```bash
uv run lab-os serve --left-arm fake        # two software arms: fake-arm (right hand), fake-left (left hand)
uv run --extra so101 lab-os serve --arm so101-white --left-arm so101-green --speed 0.3   # the lab's arms
```
With `--arm fake` or `--fake <plug-in>`, no real arm opens, and the lists do not have the real arms.

**Warning:** nothing in lab-os keeps two arms apart. They can hit each other.

- **Each grip** is the clutch of its hand's arm. **Each trigger** is that arm's gripper.
- **A or X**, and the page's STOP, stop both arms. The thumbstick and the Speed slider set the speed of both.
- **Y** (hold) **and a grip** move and turn that hand's 3D arm; the real arms hold still. After you release Y, release the grip and hold it again to drive. A short tap on **Y** puts both 3D arms in front of you, side by side.
- **Hand → arm** sets the mode of both arms. In 1:1, each 3D arm has its own green ball. If one arm has no 1:1, it stays in relative mode, and the page says so.
- Bare hands and desktop control drive only the right hand's arm. While an AI tool moves an arm, no person can drive one.
- The status panel shows two labels, the left arm on the left. The pages show "Right arm" and "Left arm", the left one 40 cm to the left.
- If one arm's USB cable is disconnected, its hand says "Not connected", and the other arm continues. Ctrl+C makes every connected SO-101 go limp: hold them first.
- Put the arms next to each other, both facing away from you, with the right-hand arm on the right. Stand behind them.
- `--left-arm so101-green` has the same checks as `--arm so101-green` (`docs/guides/ai-control.md` → "The green arm").

## Troubleshooting
- The page does not load: `adb reverse --list` must show `tcp:8080 tcp:8080`. If it fails, the brain's terminal says why.
- `adb devices` shows `unauthorized`: put on the headset and accept the USB debugging question.
- "WebXR not available": over USB, use `http://localhost:8080`, not the desktop's IP address. Over Wi-Fi, set the flag in section 5.
- The panel says "Stopped" and "Let go of the grip, then grab again": release the grip fully, then press it again.
- To show what the headset sees on a screen, press the hub's Quest view button. When it cannot reach the headset, a menu opens under it. Do its four steps: the USB cable, Allow in the headset, **Connect on Wi-Fi**, then unplug the cable. Do the steps again after each restart of the Quest.
