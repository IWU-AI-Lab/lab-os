# Plug in every USB device

This guide tells you what to plug in where on the lab desktop (the brain). Then one command starts lab-os with every arm that is plugged in. Quick job 115.

## The plan
- **The white set** (`so101-white` and its two cameras) is on its own USB hub: the arm in the hub's USB 3.0 port, the wrist camera in port 1, the stand camera in port 3. The hub goes in any back socket. lab-os finds the cameras by their port on the arm's hub, so the names stay correct in every socket.
- **The green set** (the follower, the leader and their two cameras) stays as the training uses it: the wrist camera in back socket 7, the stand camera in back socket 8, the two arms in other back sockets.
- **The USB microphone** is in the front port.
- **The Quest** uses the front USB-C port, for adb. Usually it uses the Wi-Fi.
- **The xArm** goes in a free back socket only when you use it.
- **The card reader** goes in the lab desktop ("The card reader on the brain") or in another computer of the room. On another computer, the card reader types into that computer's hub, and the hub page must have the focus.
- **The webcam** goes on the computer that opens `/webcam`: Webcam Control uses the webcam of that computer.

Each camera and the USB microphone send their data on a fixed timetable. One USB 2.0 controller has room for only a few of them. Keep the cameras and the microphone on different controllers when you can.

## The order
1. Connect the power supply of each SO-101 (12 V). Do this before you start the brain: an arm with USB but no motor power gives the fake arm.
2. Plug in the USB devices as in "The plan".
3. Run `uv run lab-os usb`. Read its output:
   - Each device is listed under its USB controller, with its lab-os name.
   - A camera on an arm's hub shows `[beside: …, hub_port: "…"]`. If a white camera shows "not in devices.yaml", or the wrong name, change its `hub_port` in `config/devices.yaml` to the number that the command shows.
   - A line that starts with `!` tells you that too many cameras and microphones share one controller. Move a camera or the microphone to a socket on another controller.
4. Start the brain with no arm options: `uv run --extra so101 lab-os serve --host 0.0.0.0`.
   - With the white set and the green follower plugged in, the Arms line of the summary in the terminal says "so101-white (real), so101-green (left, real)". The right controller drives the white arm, and the left controller drives the green arm. An AI tool gives the name of the arm that it moves.
   - With only the white set plugged in, the brain drives the white arm alone. The green arm is never the only arm unless you name it.
5. Open the Cameras page. Make sure that each picture is under the correct name.

**Caution:** Do not start lab-os on the green arms while LeLab runs (`AGENTS.md` → "Hard rules").

## The card reader on the brain
With the card reader in a socket of the lab desktop, a swipe starts the hub on the desktop, also when another window has the focus. Do these steps one time. Quick job 113.
1. Open a terminal. Run `sudo usermod -aG input $USER`.
2. Log out and log in again.
3. Start the brain. When you plug in the card reader, the brain's log says "card reader … the brain reads its swipes".

If the log says "no permission to read it", do step 1 and step 2 again. If the brain does not find the card reader, run `uv run lab-os usb`, and add the reader's USB ids to `config/devices.yaml` as `kind: card-reader` (see the comment at the top of the file).

## Open the Command Center with a card
Do this on the brain's computer. Issue #785.
1. Open the **Command Center**. Click **Access**.
2. Click **Set PIN**. Type a PIN of 4 to 8 digits two times. Click **Save**.
3. If the card reader is on another computer, do "The card reader is on another computer" first.
4. Click **Add a Card**. Swipe the card. Type a name. Click **Save**.
5. Click **Lock Now**. Swipe the card. The Command Center opens.

**The card reader is on another computer** (for example `win-76359`):
1. On that computer, open `https://192.168.8.130:8443/?device=<its name>`. If the browser shows a warning, select **Advanced**, then **Proceed**.
2. In the Command Center, select that computer. Turn on **Its Card Reader Opens the Command Center**.
3. Before each swipe, click the hub on that computer. The hub page must have the focus.

On a Mac or Windows brain with its own card reader, the unlock view must have the focus.

If you forget the PIN, run `uv run lab-os command-center reset-pin` in a terminal on the brain's computer. The Command Center then opens without a lock until you set a new PIN.

## Open the hub on another computer
Open `http://192.168.8.130:8080/?device=<its name>`. Type `http://` at the start: Chrome can change an address without it to `https://`. The computer must be on the router: its Wi-Fi, or a cable to the big switch.

If Chrome shows "This site can't be reached" and Firefox opens the hub, do these steps in this order. Try the address again after each step. Quick job 130.
1. Read the error code under Chrome's message (for example `ERR_ADDRESS_UNREACHABLE`).
2. On a Mac, open System Settings → Privacy & Security → Local Network. Turn on Google Chrome (both lines, if two show). If it is on, turn it off and on again. Without this permission, Chrome gives `ERR_ADDRESS_UNREACHABLE` since macOS 15.
3. In Chrome, open `chrome://settings/security`. Turn off **Always use secure connections**.
4. Open `chrome://net-internals/#proxy`. If a proxy shows, turn off the VPN or the proxy, or add `192.168.8.130` to its exceptions.
5. Open `chrome://extensions`. Turn off each VPN, proxy or ad-blocker extension.
6. Open `chrome://policy`. If many policies show, the laptop is managed (for example by the university). Use Firefox on this laptop.
