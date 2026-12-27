# Why Helios feels slow (issue #778)

Measured on 2026-12-26. This is a report: nothing in the hub's Helios changed. The builder said that Helios is "slightly slow compared to classic".

## The answer
**On this computer it is a slow movement by design.** It is not a low frame rate, and it is not a late reaction.

- **Frame rate:** Classic and Helios both run at the browser's limit (60 frames a second), with no late frame. Helios on Reduced draws 30 by design.
- **Reaction:** Helios is not later than Classic. When it starts to listen, Helios reaches 90 % of its new look after 0.44 s. Classic needs 1.08 s.
- **Movement:** at rest, 9 % of Helios's light moves to a different place in 0.1 s. For Classic it is 14 %, about 1.6 times as much. Helios's plates turn about 6 degrees a second. Classic's rings turn 2 to 30 degrees a second in their own plane, and they tumble at 9 to 27 degrees a second as well.

**Not measured: a slow screen.** The Newline, a Pi and the headset are not tested. There, a low frame rate can add to the slow movement (see "The slow-screen rule"). Lab steps SD.65 and VR.44 ask for it.

## How it was measured
- MacBook Pro, Apple M3 Pro (18 graphics cores), macOS 27.2. Headless Chrome 159 on the real graphics (ANGLE, Metal), window 1920 × 1080, one pixel for each CSS pixel. The brain ran in the test mode on the same computer.
- Headless Chrome stops at 60 frames a second. So "60" means "60 or more".
- Other agents worked on the computer. A script waited for their browsers to stop before each measurement of 8 s (the hub) or 5 s (the map).
- The time of the graphics comes from the browser's own timer (`EXT_disjoint_timer_query_webgl2`). The Mac slows its graphics down when there is little to do, so these times can change by a factor of two between rows. Compare them inside one row or one table, not between tables.
- Classic on the hub is SVG. It has no timer of its own, so the table shows the load of the browser's processes.
- "Speaking" used made-up syllables, not a real voice.

## The hub
Processor: 100 % is one processor core. The page's process and the browser's graphics process are apart. The load includes the hub around the Core (the network, the traces). Graphics: how busy the Mac's graphics were in total, other programs included.

| Level | Core | State | Frames a second (the Core's own) | Frame: median / slowest 1 % | Processor: page + graphics process | Graphics busy | Helios's picture: median / slowest 1 % |
|---|---|---|---|---|---|---|---|
| Maximal | Classic | Idle | 60 | 16.7 / 16.8 ms | 36 + 40 % | 35 % | |
| | | Thinking | 60 | 16.7 / 16.8 ms | 38 + 44 % | 39 % | |
| | | Speaking | 60 | 16.7 / 16.8 ms | 33 + 38 % | 43 % | |
| | Helios | Idle | 60 | 16.7 / 16.8 ms | 26 + 27 % | 38 % | 2.3 / 3.2 ms |
| | | Thinking | 60 | 16.7 / 16.8 ms | 29 + 28 % | 41 % | 2.4 / 3.6 ms |
| | | Speaking | 60 | 16.7 / 16.8 ms | 31 + 31 % | 44 % | 2.7 / 3.5 ms |
| Full | Classic | Idle | 60 | 16.7 / 16.8 ms | 28 + 33 % | 44 % | |
| | | Thinking | 60 | 16.7 / 16.8 ms | 31 + 36 % | 38 % | |
| | | Speaking | 60 | 16.7 / 16.8 ms | 28 + 32 % | 40 % | |
| | Helios | Idle | 60 | 16.7 / 16.8 ms | 22 + 20 % | 36 % | 1.6 / 3.0 ms |
| | | Thinking | 60 | 16.7 / 16.8 ms | 22 + 20 % | 38 % | 1.4 / 2.6 ms |
| | | Speaking | 60 | 16.7 / 16.8 ms | 21 + 19 % | 40 % | 1.4 / 2.4 ms |
| Reduced | Classic | Idle | 60 | 16.7 / 16.8 ms | 25 + 24 % | 35 % | |
| | | Thinking | 60 | 16.7 / 16.8 ms | 26 + 24 % | 38 % | |
| | | Speaking | 60 | 16.7 / 16.8 ms | 25 + 23 % | 34 % | |
| | Helios | Idle | 60 (30) | 16.7 / 16.8 ms | 22 + 21 % | 36 % | 1.6 / 3.0 ms |
| | | Thinking | 60 (30) | 16.7 / 16.8 ms | 24 + 22 % | 31 % | 1.3 / 2.2 ms |
| | | Speaking | 60 (30) | 16.7 / 16.8 ms | 25 + 23 % | 34 % | 1.6 / 2.7 ms |
| Minimal | Both | All, 2.5 s after a change | 60 (0) | 16.7 / 16.8 ms | 7 to 9 + 2 to 3 % | 1 to 24 % | Nothing is drawn |

Helios needs less of the processor than Classic. The script part of one Helios frame is about 0.1 ms; Classic's is 0.4 to 0.7 ms.

**From the start to the full Core** (Maximal, Full and Reduced): the Core is ready 0.1 to 0.4 s after the page's start, for both. After the start press, the Core begins to arrive at 4.2 s. Helios is full at 5.9 s. Classic's last ring starts at 4.8 s and flies in for 1.1 s, so it is also full at about 5.9 s. On Minimal, both show at once.

## The reaction and the movement
Measured on Full, from pictures of the page at 60 a second. The time is from the change of state to 10 %, 50 % and 90 % of the change in the Core's mean color.

| Change | Classic | Helios |
|---|---|---|
| Idle → Listening | 0.13 / 0.48 / 1.08 s | 0.07 / 0.19 / 0.44 s |
| Idle → Thinking | No clear change of color: the rings turn faster | 0.06 / 0.18 s, then the light still changes for 2 s |
| Thinking: the star goes dark | Classic has none | 0.21 / 0.28 / 0.41 s |

The change to Speaking is a movement and not a color, so the pictures give no safe time. From the code: the speed of Classic's rings needs 0.67 s for two thirds of a change, and Helios's needs 0.13 s (thinking) or 0.07 s (the voice).

How much of the Core's light is in a different place 0.1 s later (0 % = a still picture):

| State | Classic | Helios |
|---|---|---|
| Idle | 10 to 17 %, mean 14 % | 8 to 9 % |
| Listening | 5 % | 8 % |
| Thinking | 27 % | 22 % |
| Speaking | 22 % | 14 % |

So Helios moves less at rest, when it thinks and when it speaks. At rest, half of its plates turn slower than 6 degrees a second, and the fastest turns 12.

## The parts of Helios
The time that one picture gets shorter without the part, in ms. Ten pictures in each frame, so that the graphics run at a steady speed.

| Level, canvas | All | Glow (bloom) | Star and gas | Grains | Dust | Lines | Plates | Ribbons |
|---|---|---|---|---|---|---|---|---|
| Maximal, 1434 px | 2.25 | 1.05 | 0.17 | 0.21 | 0.10 | 0.07 | 0.03 | 0 |
| Maximal, 1500 px | 2.47 | 1.19 | 0.31 | 0.20 | 0.14 | 0.08 | 0.07 | 0 |
| Full, 1025 px | 2.69 | 1.35 | 0.75 | 0.22 | 0 | 0 | 0 | 0 |
| Reduced, 800 px | 1.96 | 0.69 | 0.61 | 0.05 | 0.13 | 0.20 | 0.06 | 0 |
| Full, docked, 440 px | 1.64 | 0.59 | 0.09 | 0.62 | 0.08 | 0.03 | 0 | 0 |

- **The glow is about half** of a large picture. The number of light grains matters little, except in the small docked Core.
- A difference below about 0.2 ms is not safe.
- **The canvas size:** on Full, 1025 px takes 3.16 ms, 768 px 2.50 ms, 615 px 2.08 ms and 512 px 1.67 ms. A quarter of the pixels saves about half of the time.

### The slow-screen rule (`keepPace`)
It did not start in any measurement here. If most of 90 frames come later than 28 ms (below about 36 a second), it goes one step down. It never goes back up until the Level of Detail changes or the page reloads.

| Step | Pixels on each side | Pictures a second, at most |
|---|---|---|
| 0 | All | 60 |
| 1 | 75 % | 60 |
| 2 | 60 % | 30 |
| 3 | 50 % | 20 |

At 20 pictures a second, a person sees steps. One slow moment of a few seconds is enough for a lower step. To see the step on a screen, open the browser's console on the hub and type `CORE.pace`.

## The possible fixes
| Fix | What it gains | What a person sees |
|---|---|---|
| **1. Turn faster at rest and while speaking** (the idle speed from 0.74 to about 1.2) | The movement is about as lively as Classic's. No cost | The same Core, less calm |
| 2. A smaller glow (fewer blur steps, or a smaller first copy) | Up to half of the graphics time. No change on a fast screen | A softer glow close to the lines, less haze around the Core |
| 3. The slow-screen rule keeps 60 pictures and lowers only the pixels, and goes back up | A smoother Core on a slow screen, if its graphics can do it | Softer lines on a slow screen, no steps |
| 4. Reduced at 60 pictures a second | Smoother on Reduced, for twice the graphics time | Smoother turns |
| 5. The star goes dark faster when it thinks | 0.41 s becomes about 0.25 s (calculated, not tried) | A harder change |
| 6. A shorter arrival (1.7 s to 1.2 s) | The full Core shows 0.5 s sooner than Classic's | A faster start of the Core |

**Recommended: fix 1.** It changes the only thing that is slower than Classic here, and it costs nothing. First do lab step SD.65: if Helios is not smooth on the Newline, do fix 3 also.

## The 3D version
The 3D System Map with 20 simulated devices, the same computer and window. The map draws at 30 to 40 frames a second when nobody touches it (its own limit is 30) and at 60 while a person turns it. "Whole": the map as it opens. "Near": the brain fills the middle of the view.

| Level | View | Classic: at rest / turning | Helios: at rest / turning | One picture of the map, turning: Classic / Helios |
|---|---|---|---|---|
| Maximal | Whole | 39 / 60 | 37 / 60 | 3.7 / 8.4 ms |
| | Near | 44 / 60 | 38 / 60 | 2.3 / 3.8 ms |
| Full | Whole | 41 / 60 | 37 / 60 | 5.4 / 5.5 ms |
| | Near | 41 / 60 | 39 / 60 | 2.4 / 3.7 ms |
| Reduced | Whole | 31 / 60 | 31 / 60 | 4.0 / 6.1 ms |
| | Near | 32 / 60 | 32 / 60 | 2.0 / 2.6 ms |
| Minimal | Whole | 0 / 60 | 0 / 60 | 4.2 / 5.3 ms |
| | Near | 0 / 60 | 0 / 60 | 1.1 / 1.5 ms |

- While a person turns the map, the slowest 1 % of the frames is 16.8 ms for both. At rest it is 33.4 ms, the map's own limit.
- The slowest picture of the graphics was 14.7 ms (Helios, Maximal, whole map, at rest). That is close to the 16.7 ms of a frame. A computer with weaker graphics needs Full or less.
- Helios does not need more of the processor than Classic.
- The map always shows the state Idle, as before. So there are no numbers for Thinking and Speaking.
- **The headset is not measured.** It draws the Core two times, one for each eye, at 72 frames a second or more. Lab step VR.44.
