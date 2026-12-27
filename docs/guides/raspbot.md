# The Raspbot Control page

The Raspbot Control page (`/raspbot`) drives a Raspbot (a Yahboom Raspbot v2, for example raspbot1) through the brain.
- With more than one Raspbot, the **Robot** list at the top selects the car. See [More than one Raspbot](#more-than-one-raspbot).
- Hold an arrow under **Drive** to move straight, sideways or diagonally. Hold a curved arrow to turn in place. Let go to stop.
- Hold an arrow under **Pan and Tilt** to turn the camera. The centre button between the arrows turns the camera straight ahead.
- **Speed** sets the speed from 0 % to 100 % of the top speed. The slider ends at the car's limit: its **Max Speed**, or the **Master Max Speed** (⚙ → Robots) if that is lower.
- **Max Speed** is the speed limit for the pages, the Quest and the AI. It is 100 % until you change it. The brain keeps it after a restart. In a venue, a change is only for that venue. ROS 2 Control shows the same number for this car. If you set it below **Speed**, the slider jumps to it.
- The status strip shows the connection, control, motion and the ultrasonic distance.
- On a phone, hold the screen sideways. Full screen locks the phone in landscape when the browser allows it.

## How it works
- A small program runs on the Raspbot: `robots/raspbot/lab_os_raspbot.py`. It uses Yahboom's own motor and servo library (`Raspbot_Lib`). The car moves only when the brain sends a command.
- The brain connects to the program on port 8765. The program sends the camera's picture on port 8766. The brain passes the picture on to the pages, the recordings and the labels, with one connection to the camera.
- **The key:** the program accepts only the brain. The brain makes a random key at its first start with a Raspbot and keeps it in `.env` (`LAB_OS_RASPBOT_KEY`). **Deploy** copies the key to `~/.config/lab-os/raspbot-keys` on the Raspbot. The program refuses a connection with no key or a wrong key, for the commands and for the camera, and writes it to its log.
- The Raspbot's address and the starting speed are in `config/devices.yaml` → `raspbot1` (`host`, `speed`). Each Raspbot has its own entry.
- Without a Raspbot in `devices.yaml`, the brain has no Raspbot pages (issue #477). To try the page without the car, run `uv run lab-os serve --fake raspbot`: the page drives a fake Raspbot in a small room. It has a camera picture and a front distance, and you can try the calibration with it.

## Safety
- **Stop raspbot1** (or Space on the keyboard) stops the car at once, whoever drives it, on every page that shows the Raspbot, also on a page that only watches. The car stays stopped until someone presses **Resume raspbot1**. Resume moves nothing. After it, let go of the button (or the stick in VR) and press it again to drive. This is true for every page that holds a button, not only for the page that drove.
- **The freeze:** when the page's input stops for 0.3 s (a page that hangs, lost Wi-Fi), the brain stops the car. On the car, the program stops the motors when no command comes for 0.5 s, when the brain's connection drops, and when the program ends.
- **One driver at a time:** a page or an AI tool keeps control until it releases it. Another page shows "Another page" under Control.
- **Front obstacle:** the program stops every move with a forward component when the ultrasonic sensor reads 20 cm or less. The sensor sees only the front. Check the clearance before you move sideways or back, or turn.
- **Speed:** the program never drives faster than 120 of the board's 255 (100 % on the slider). All pages and the AI share one speed, and **Max Speed** limits it. A page that only watches cannot change the speed or **Max Speed**.
- **Before an object, an AI move forward becomes slower:** from 1 m in front, down to the lowest speed that moves the car each time, at 40 cm. The **Speed** slider does not move. The stop at 20 cm is the same.
- **An AI move** lasts 5 seconds at most (an approach: 10 seconds). Then the car stops, and the AI says how far it came.
- **The calibration** has the same rules. It moves the car by itself, so stay near it and keep **STOP** in reach.
- **Who may drive:** a page on the brain's computer. A page on another device only watches and can press STOP, unless its address is in `drive_from` in `config/place.yaml` (or `--drive-from`), or the Command Center permits this robot for it (**May Drive**). The page says which address to add. When you take the robot away in the Command Center, the open page becomes view-only at once, and the car stops if that page drives it. STOP still works.
- **Robots May Move** (⚙ → Robots): while it is off, the page does not move the car or its camera. It says "Robots May Move is off (Settings → Robots)." STOP still works.

## Set up the Raspbot (once)
raspbot1 runs one of two programs: the Yahboom program (Yahboom's app program, started at login) or the lab-os program (the user service `lab-os-raspbot`). Both use the motors and the camera, so only one runs at a time.

Use the Programs panel on the Raspbot Control page, on the brain's computer:
1. Open **All Pages** → **Raspbot** → **Open**.
2. In the Programs panel, press **Deploy** beside **lab-os program**. It stops the Yahboom program, copies the brain's current lab-os program to the Raspbot and starts it. The car does not move.
3. Read **Runs now**. It shows "lab-os program".

- **Start** stops the other program first, then starts this one. The page says what it did.
- **Stop** stops this program.
- **Runs now** shows "Yahboom program", "lab-os program", "Both programs" or "None". It updates every 5 seconds.
- Each button stops the car first. The buttons work only on the brain's computer. On other screens they are off, and the tooltip says why.

The backup, when the page does not work:
1. Run `ssh raspbot1 sh /home/pi/project_demo/raspbot/killprocess.sh`. This stops the Yahboom program until the next start.
2. In `~/lab-os`, run `uv run lab-os raspbot deploy`. With more than one Raspbot, add the car's name: `uv run lab-os raspbot deploy raspbot2`. It copies the program to `~/lab-os/` on the Raspbot and starts it as the user service `lab-os-raspbot`.

At the next start of the Raspbot, both programs start, and **Runs now** shows "Both programs". Press **Start** beside the program you want. To stop the Yahboom program for good, remove `~/.config/autostart/start_raspbot.desktop` on the Raspbot. The builder decides this: the Yahboom phone app then does not work.

raspbot1 logs in by itself when it starts, so the lab-os program starts with it. On a Raspbot that does not log in by itself, run `sudo loginctl enable-linger pi` once.

## The Raspbot's Wi-Fi at start
With lab-os's Wi-Fi service, raspbot1 looks for the router's Wi-Fi (GL-B7-5G) for up to 60 seconds at start, and joins it. It starts its own "Raspbot" hotspot only when it does not find the router. Then connect to the hotspot to reach it.

Install it once (`uv run lab-os raspbot deploy` copies the files first; for another car, use its name in each command):
1. Run `ssh -t raspbot1 sudo sh lab-os/install-wifi.sh`. Type raspbot1's password.
2. Run `ssh raspbot1 sudo reboot`. Wait 1 minute.
3. Run `ssh raspbot1 systemctl status lab-os-wifi`. The last line says "joined GL-B7-5G" or "on GL-B7-5G".

The service works only at start. When the router's Wi-Fi goes away later, raspbot1 tries to join it again, and does not start the hotspot. To undo the service, run `ssh -t raspbot1 'sudo systemctl disable lab-os-wifi; sudo nmcli connection modify Raspbot connection.autoconnect yes'`.

## Use the page
1. Put the Raspbot on the floor with space around it, or on a box with the wheels off the floor.
2. Open **All Pages** → **Raspbot** → **Open** on the brain's computer.
3. Set **Speed**. Start low.
4. Hold a button, or an arrow key (or W, A, S, D). Let go to stop.

## More than one Raspbot
To add a car, follow `docs/dev/add-a-robot.md` → "Another robot of a type that lab-os knows".

With two or more cars in `devices.yaml`, Raspbot Control, Raspbot Monitor and the window in VR and AR have a **Robot** list. The page opens with the first car that is connected. Its address names the car (`/raspbot?robot=raspbot2`), so a bookmark and a reload keep it.
1. Select the car in **Robot**. The page lets go of the car that it showed, and that car stops.
2. Read the name on the **Stop** button. The page's STOP is for that car only.
3. Press a drive button again. A button that you still hold does not drive the new car.

- Two screens can drive two cars at the same time.
- Each car has its own Speed, Max Speed, AI mode, calibration, camera and notes of the AI.
- **Stop All** and **Stop AI** include every car.

## Calibrate the car
The car has no gyroscope and no wheel counters. In the calibration, it measures itself with its camera and its front distance sensor. The AI can then turn by degrees and drive by centimetres. You need no ruler. It takes 10 to 25 minutes.

**The car moves by itself.** The car has no distance sensor at its sides or its back.
1. Charge the battery. Unplug the wall power.
2. Put the car on the floor, about 1.5 m in front of a flat wall that has things on it. Point it straight at the wall.
3. Clear 1 m at each side of the car and 1 m behind it.
4. Switch on the light.
5. Set **Max Speed**. The calibration measures the speeds up to it. For raspbot1, set 35 %: at 50 %, it turns too fast for its camera.
6. On the Raspbot Control page, in the Calibration panel, press **Start**. Keep the page open and stay near the car.

- The panel shows the step, then the result and its date, for example "Turn 90° left: 88° to 93°". The brain keeps the result for this car.
- **STOP** ends the calibration. It also ends when you move **Speed** or **Max Speed**, close the page that started it, or take the robot away from that screen. Before the drives sideways, the car then keeps its earlier numbers.
- If the car does not move well enough up to **Max Speed**, the panel says which **Max Speed** it needs. The calibration never changes **Max Speed**.
- If you set **Max Speed** above the measured speeds later, the AI's numbers at those speeds are estimates. Calibrate again.
- If the camera cannot measure the drives sideways well enough, or the car turns too much during them, the panel says so, and the AI does not drive sideways.
- The drives sideways come last. The car saves the turns and the drives before them. If the calibration ends during the drives sideways, the car keeps the new numbers for turns and drives.
- The calibration also finds how much more power the left wheels need than the right ones, at 3 speeds. The pages, the Quest and the AI use it to drive straight.
- Calibrate again after a change of the floor, the wheels or the camera. Without a calibration, the car drives as before, and the AI says "estimate" with each number.
- "Lowest speed for the AI" is the lowest speed at which the car moves the same way each time. The AI does not drive slower.

### If the car does not drive straight
**Straight only** is a short calibration. It measures how the car drives straight at 3 speeds up to **Max Speed**, and keeps all other numbers. It takes 3 to 5 minutes. The car needs a full calibration first.

**The car moves by itself.**
1. Do steps 1 to 4 of [Calibrate the car](#calibrate-the-car).
2. Set **Max Speed** to the fastest speed that you want to drive at. 50 % is possible here.
3. In the Calibration panel, press **Straight only**. Keep the page open and stay near the car.

The panel then shows how much the car still turned at each speed. **STOP** ends it, and the car keeps its earlier numbers. All the rules of the full calibration are valid here too.

## Take a picture or record
Use these buttons on the Raspbot Control page or in the headset:
1. Press **Picture** to save one picture.
2. Press **Record** to start a recording. A red dot and the time show while it records.
3. Press **End rec** to stop the recording.

The status line gives the file names. The brain saves the files in `recordings/raspbot/`. A recording is an `.mp4` video. Close the page that started a recording to end it. The brain needs `ffmpeg` for the `.mp4` (`sudo apt install ffmpeg`). Without it, the recording stays an `.mjpeg`, which only VLC opens.

## Labels on the picture
On the Raspbot Control page or on **Raspbot Monitor**, press **Labels off** under the picture. Each object then gets a thin outline with corner brackets, its name and how sure the detector is. The object in front of the car also shows the ultrasonic distance, when the camera looks ahead. Press **Labels on** to remove them. Each page has its own button.

The detector runs on the brain's computer, once for all pages. It looks for the words in `config/labels.yaml`. Before the first use, and after you change the words, run `uv run lab-os labels build` (it needs the internet and takes some minutes). Then start the brain again.

## Drive it from the Quest
In the hub in VR or AR, **Raspbot Control** opens the Raspbot with its camera as your eyes. It uses the same STOP, freeze and Speed as the page. The Quest's address must be in `drive_from`.

The window opens in front of you: the camera's picture in the middle, the 3D Raspbot on the left (its camera head and wheels move as the real car's do), and the controls on the right, **STOP** first. Each control shows its state (**On** or **Off**).
- **Left stick:** drive forward, back, sideways or diagonally. **Right stick:** turn left or right. Release both sticks to stop.
- **Your head** turns the camera. **HEAD** turns this off or on.
- **LEGACY:** the earlier controls. The left stick drives forward and back and turns. The right stick turns the camera.
- **Centre** (or press the right stick) centres the camera. With head control on, the direction you look becomes the new centre.
- **LABELS:** the labels as on the page. They are off each time you open **Raspbot**.
- **Move the window:** point at the window and hold the grip, or hold the trigger (or pinch) on the thin bar under it. Move your hand, then release.
- **STOP** (or A or X) stops the car. **Resume** then shows above it. **A and X together** is Stop All. **B**, **×** or **EXIT** closes the module, and the car stops.

The camera's mount has two servos: servo 1 turns left and right (0° to 180°, centre 90°), servo 2 up and down (0° to 110°, centre 25°). The program keeps each servo inside these limits. If a servo turns the wrong way, change `PAN_SIGN` or `TILT_SIGN` in `robots/raspbot/lab_os_raspbot.py`, then deploy again.

## Drive with an AI tool
1. Deploy the current Raspbot program ("Set up the Raspbot").
2. Connect the AI tool on the brain's computer (`docs/guides/ai-control.md`).
3. Open **Raspbot**. Keep **STOP** in reach.
4. Put an object straight ahead, in the camera view and in the ultrasonic sensor's path.
5. Ask the AI to look through the Raspbot camera and approach the object. It stops at the 20 cm sensor threshold or after 10 seconds.

For single moves, tell the AI to turn by degrees, to drive forward or back by centimetres, or to look left, right, up or down with the camera. The brain follows the move with the camera and the distance sensor. The AI says how far the car really came, and if this number is measured or an estimate ([Calibrate the car](#calibrate-the-car)). Each move lasts 5 seconds at most. If a turn stops too early, the car turns the rest. If it still misses by more than 8°, the AI gets the missing degrees. Check the space behind and beside the Raspbot before it goes back or turns. The AI never drives forward without a distance reading. The hub's assistant can drive from the brain's computer when **Full Access** is on.

**The AI's speed:**
- The AI starts at 25 % (or at **Max Speed**, if that is lower). It can choose its speed up to **Max Speed**. The **Speed** slider on each open page moves with it.
- To slow the AI down, move the **Speed** slider. You can do this during a move, and you do not need control of the car. The AI then cannot go faster than your value, until you move the slider again or a new AI task starts.
- At 0 %, the AI's move ends and the car stands still. The AI's answer says why.
- The AI can lower **Max Speed**. To raise it, it asks you each time: press **Allow** or **Don't Allow** (issue #777).
- `raspbot1` has the AI mode **Auto**: the AI moves it without a question. To change it, select the robot in AI Control's Task panel, then select **Ask** or **Read-only** in **AI mode** ([AI mode](ai-control.md#ai-mode-auto-ask-or-read-only)). **Max Speed** is also in AI Control's Task panel.

## Give the Raspbot a goal
The car drives by itself to do a task. **Warning:** the car has no distance sensor at its sides or its back, and the front sensor does not see stairs, table edges, cables or thin legs. Use the floor only. Close the way to stairs.
1. [Calibrate the car](#calibrate-the-car).
2. Put the car on the floor. Pick up the cables. Stay near the car, with **STOP** in reach.
3. Open ⚙ → Assistant. Switch on **AI Tasks**.
4. Open AI Control. In the Task panel, set **Robot** to the Raspbot, and set **Max Speed**.
5. Type the goal. Click **Start**.

Examples:
- A goal with an end: "Drive to the red chair." "Find the backpack and stop in front of it."
- An open goal: "Wander around the room for 3 minutes." "Look for a cup." "Find out where you can go."

What the car does:
- It drives to an object that the object detector knows (the words in `config/labels.yaml`). The camera steers the car. If the object gets far from the middle of the picture, the car stops, turns to it and goes on. The car stops 20 cm in front of the object, or when the detector does not see the object for 0.5 s. This occurs very near to a chair. The AI then looks at a new picture itself. It is at the chair when the chair is large and straight ahead.
- It looks around with the camera. To see behind it, the car turns around.
- It remembers where it was in this task. This path is an estimate, and it gets less exact with each move.
- It turns away from an obstacle and goes on. If it cannot move, or cannot get away from its place, the task ends as Failed and says why.
- The limits and the results of a task: [AI Tasks](ai-control.md#the-brain-runs-the-task-itself-ai-tasks).

## When something is wrong
- **raspbot1 stops** (black screen, keyboard and mouse off): switch it off and on. Then run `ssh raspbot1 tail -n 20 lab-os/health.log`. The health log writes a line every 10 seconds (the power flags, the 5 V input, the temperature, the Wi-Fi link, the load, free memory and free disk). The lines before the "--- start" line show the last minute before the stop. `throttled=0x0` means no power or temperature problem.
- **"raspbot1 does not answer":** the Raspbot is off, not on the router's Wi-Fi, or the program does not run. Run `ssh raspbot1 systemctl --user status lab-os-raspbot`. The program's log: `ssh raspbot1 journalctl --user -u lab-os-raspbot -n 50`.
- **"Deploy the Raspbot program again":** the program is from before the key, or it has another key (for example, another computer's brain deployed last). In the Programs panel, press **Deploy** beside **lab-os program**.
- **"raspbot1 does not answer" on a brain from before the key** (before 2026-12-06): the program refuses that brain. Update lab-os on that computer, start the brain again, then deploy.
- **"The distance sensor lost the wall" (the calibration):** the sensor gave no distance in 3 drives, or for 5 seconds. Put the car straight in front of a flat wall, then start again.
- **"The camera cannot follow the car" (the calibration):** the picture is too dark, or the wall is empty. Switch on the light. Put things with patterns on the wall and around the car. If that does not help, the car turns too fast for the camera: set a lower **Max Speed** (35 % for raspbot1), then start again.
- **No camera picture:** the Yahboom program may hold the camera. In the Programs panel, press **Start** beside **lab-os program**.
- After a change to the program, deploy it again. Never edit the program on the Raspbot.
