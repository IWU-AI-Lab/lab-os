# The review of every page (before the UI and UX overhaul)

For the builder. **You can start (2026-12-27):** every job before the review is done, and each page opens without an error in the test mode. This list is a help: review the pages in your own way if you prefer.

## Before you start
You need no robot and no lab. On the Mac, run this, then open `http://localhost:8080`:

```bash
cd ~/Code/lab-os && git pull --ff-only && uv run lab-os serve --simulate
```

For another screen size, open `http://localhost:8080/simulation`. It has the Newline, a Pi touchscreen, a desktop, a phone and the Quest's browser.

## How to do it
- Do one group at a time. You can stop after each group.
- First use the page for its task. Then answer. Do not read the page first.
- Answer in a few words, for example: `B2: join it with AI Control. Too much text.`
- Do not look for a solution. Say what is wrong, and what you wanted to do.

**The same four questions for every page:**
1. What do you use this page for? If you do not know: **Remove** or **Join with** which page?
2. Did you find the main button in 2 seconds?
3. What is on the page that you never use?
4. What did you look for and not find?

## A. The first minute
| | Do this | Also answer |
|---|---|---|
| A1 | The hub, `/`: start it from the start screen | Is the start too long, too short or right? |
| A2 | The hub: open three pages from the buttons around the core, and close them | Are these the right buttons? |
| A3 | The hub: look at the panels beside the core, and press each one | Which panels stay? |
| A4 | The hub: ask a question, by voice and typed | Do you see when it listens, thinks and answers? |
| A5 | The hub: the live mode | Is the difference from a normal question clear? |
| A6 | All Pages, `/pages` | Can you find a page without reading every line? |

## B. Drive a robot
| | Do this | Also answer |
|---|---|---|
| B1 | Arm Control, `/arm-control`: move the arm with the keys, then change the speed | Is it clear which arm you drive, and how? |
| B2 | Webcam Control, `/webcam` | Its own page, or a part of Arm Control? |
| B3 | Raspbot Control, `/raspbot`: drive, look around, change Max Speed | Are the picture and the buttons in the right place? |
| B4 | ROS 2 Control, `/ros2` | Must it look the same as Raspbot Control? |
| B5 | On B1 and B3: press Stop, then Resume. Then press Stop All | Is it clear what stopped? |

## C. Let an AI do it
| | Do this | Also answer |
|---|---|---|
| C1 | AI Control, `/ai`: choose a robot, a model and a mode, then look at the Task panel | What do you want to see while an AI works? (The picture that the AI took is an old request, #461.) |
| C2 | Ask mode: answer a question with Allow | Did you understand what you permitted? |
| C3 | Training, `/training` | Is it clear what is LeRobot, what is LeLab and what is lab-os? |

## D. Look at the lab
| | Do this | Also answer |
|---|---|---|
| D1 | Monitor, `/monitor`, and each robot's Monitor page | Its own pages, or a part of each robot's Control page? |
| D2 | Cameras, `/cameras` | |
| D3 | Diagnostics, `/diagnostics` | What is the difference from Monitor, in your words? |
| D4 | System Map, `/system-map`, in 3D and flat | For work, for a demo, or for both? |

## E. Manage the lab
| | Do this | Also answer |
|---|---|---|
| E1 | Command Center, `/command-center`: put a page on another screen | How many presses? How many do you want? |
| E2 | Command Center: the menu of a device (robots, screen lock, start) | Too many settings in one place? |
| E3 | Settings, `/settings` | Which settings did you never change? |
| E4 | Wake Word, `/wake-word` | Its own page, or a part of ⚙? |
| E5 | Settings → **Venues**: make a venue, change a setting there, and go back to the lab | Is it clear which venue a change is for? |
| E6 | Settings → The Lab → **Visitor Mode**: start it, look at the hub, and exit | Does the hub show what a visitor needs? |
| E7 | Command Center: set a PIN and lock it (optional) | Do you find the lock? |

## F. Other screens
| | Do this | Also answer |
|---|---|---|
| F1 | Phone Remote, `/remote`, on your phone or at the phone's size | What do you want to do from the phone? |
| F2 | The hub, Arm Control and Raspbot Control at the Pi touchscreen's size | Can you press everything with a finger? |
| F3 | The hub at the Newline's size | Can you read it from the other side of the room? |
| F4 | The hub in the Quest, VR and AR (when you have a headset) | What is worse than on a screen? |

## G. The whole
1. Which three pages do you like most, and which three least?
2. What does a visitor see first, and what must they understand in 10 seconds?
3. Which words on the pages do you have to think about?
4. Name an app or a film screen that feels right.
5. **Guests:** what does a person see after they scan the guest QR code, and what may they do?

## Known already
- The card that opens when you tap a device in the hub's Devices panel: too much text in one paragraph, and no animation (the builder, 2026-11-20).
- The Quest's pages from the hub: the VR and AR page looks bare (the builder, 2026-11-20).
- The wording on every page (the builder, 2026-11-20).
- Helios feels a little slow compared to Classic (the builder, 2026-12-25; #778 measures it).
- The review of 2026-11-26 and what came of it: `docs/archive/ux-review-2026-11-26/`.

## Notes until the review
Write here, or tell the planning session.

## After the review
1. The planning session sorts the answers and asks about the open ones. First what each page is for, and which pages go or join. Then the look.
2. A concept with a few pages that you can click. You approve it before an agent builds.
3. The shared parts, alone. Then the pages, in parallel lanes. New features come after the overhaul (`docs/plan/current-focus.md` → "After the overhaul"): the concept leaves a place for them.
