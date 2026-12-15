# 14. Demos that make people stop and stare (round 2, 2026-12-15)

Research only. Nothing here is a plan or a decision. This file does not repeat round 1's `research/05-demos.md`, round 1's other files, or round 2's reports 11 (conversation) and 12 (science fiction). It names an older idea only where it found a much better approach.

**Marks.** `verified` = I opened the page, the arXiv abstract (arXiv API) or the GitHub API on 2026-12-15. `unverified` = a search summary or one third-party source only. "Speculation" = my own opinion.

## Top ideas

1. **The robot Turing test (magical):** the visitors watch the arm do one task three times: a hidden person drives it, a trained policy drives it, an AI with tools drives it. They vote. The reveal teaches teleoperation, imitation learning and AI planning.
2. **It knows what you touched (magical):** you touch one of five identical cups while the arm looks away. The arm picks your cup. A hidden thermal camera saw the heat of your fingers.
3. **Bring your own object (magical, practical):** show the camera your keychain once. Hide it among the lab's things. The arm finds it and gives it back. One look, no training, no name needed.
4. **Words or a sketch become a real build (futuristic):** say "a small bridge" or draw it on the Newline. An agent designs a valid brick build with BrickWright, the Newline shows it in 3D, and the arm builds it.
5. **It hears what is inside (magical):** the arm shakes four identical closed tins. A contact microphone in the gripper hears coins, rice, dice or nothing.
6. **It checks the world first (futuristic):** "Sort these into recycling, compost and trash for this city." The AI reads each item, looks up the city's rules on the web, shows the source and moves each cup to its bin.
7. **The bench camera operator (practical):** a camera follows your hands while you solder or build. Voice changes the view. The Newline or a remote student sees the close-up. Crazy version: it writes the how-to guide for the next student.
8. **The robot gym (practical):** the white arm resets the scene, the green arm runs its trained policy, and a scoreboard counts. A policy's success rate in 15 minutes, with no hand resets.

**The show (10 minutes):** "What does the robot really know?": 1 → 2 → 3 → 4 (section "The show").

---

## 0. What made robot demos hit in 2025–2026 (the evidence behind the choices)

- **Interaction beats motion.** At CES 2026, crowds formed at the robots that played with people (ping-pong, selfies, blackjack dealing). Reviewers liked an "endearing stare" and a robot that hums instead of talking. `verified` (Engadget, https://www.engadget.com/ai/the-robots-we-saw-at-ces-2026-the-lovable-the-creepy-and-the-utterly-confusing-153537930.html)
- **Character sells.** Hugging Face's Reachy Mini sold about $1 million in its first 5 days (`unverified`, TechCrunch podcast page summary). Its robot duck Microduck got more than 10,000 preorders in its first week (`verified` that the blog says this: https://mikekalil.com/blog/hugging-face-pollen-robotics-microduck/). Apple's lamp robot (ELEGNT) went around the press because it turns to the window before it says the weather (`verified`, https://techcrunch.com/2025/02/08/apples-new-research-robot-takes-a-page-from-pixars-playbook).
- **The reveal matters.** Tesla's Optimus bartenders at "We, Robot" (2024) impressed people until reports said that humans drove them remotely. One robot said that a human assisted it. Commentators said that Tesla "misled" viewers. `verified` (https://techcrunch.com/2024/10/14/tesla-optimus-bots-were-controlled-by-humans-during-the-we-robot-event/). 1X's NEO got the same doubts in 2025 (`unverified`, https://www.therobotreport.com/teleop-not-autonomy-the-path-for-1x-neo-humanoid/). A demo that is honest about its secret, and teaches with it, turns this weak point into the lesson.
- **Magic with a robot works when it carries a message.** Marco Tempest's TED talk with the robot EDI ("And for my next trick, a robot", TED2014) shows 3,485,617 plays. It mixes a magic routine with the robot's sensing and safety. `verified` (https://www.ted.com/talks/marco_tempest_maybe_the_best_robot_demo_ever)
- **A physical result from words is research-grade news.** BrickGPT (text → a stable brick build) won the ICCV 2025 Best Paper. Its repository has 1,740 stars. `verified` (GitHub API, `AvaLovelace1/BrickGPT`).
- **Hackathon winners are concrete stories.** The 30 winners of the LeRobot Worldwide Hackathon 2025 include leChef, LeCyborg (an SO-100 as a third arm on a backpack, with muscle sensors), Screwdriver, LeGoBot, "Squid Game SeeNGrip" and LerobotRoulette. `verified` (the video file names in the winners' dataset: https://huggingface.co/api/datasets/maringetxway/all-winners/tree/main). LeCyborg details are `unverified` (https://osrtos.com/projects/lecyborg-ai-powered-third-arm-prosthesis). The pattern: a task, a character or a game, in one sentence.
- **View counts for SO-101 videos:** I found none. Search tools do not show YouTube view counts, and no article gave them. I do not quote any.

## 0.1 What the hardware can really do (from the repository)

- **so101-white's reach** (`config/robots/so101.yaml`): the gripper point reaches 4–38 cm from the base when it tilts up to 60°. Straight down, it reaches about 13–24 cm. Straight down, it reaches only about 9 cm high (`src/lab_os/tools/robot_pick.py`). `place_at` puts things on objects up to 15 cm tall.
- **Accuracy:** the stand camera finds a cube to about 1 cm (GOTCHAS, 3b.5). The loaded joints hang low by 0.1–1.4 cm, 2.1–2.8 cm with the cube; one correction step now takes most of it away (issue #693). Single picks of 3.2 cm Duplo bricks were about 10 % before the fixes (`ideas.md`, "SO-101 AI/VLA control robustness"). On 2026-12-10, every step of the short path worked, but the wrist camera's holder hit a cup's edge in "next to the cup" (`log.md`).
- **Speed:** the driver's cap is 120°/s at speed scale 1 (`src/lab_os/plugins/so101/driver.py`). The demos ran at `--speed 0.3`, so about 36°/s. At 25 cm out, full speed at the base is about 0.5 m/s at the tip (speculation, from the numbers). Nothing that needs fast reaction (catching, air hockey, ping-pong) fits.
- **AI time and cost:** the cube task from the Task panel took 66 s and $0.28. The Raspbot's drives to a chair, a door and a cup took 29–52 s and $0.11–0.19 (`log.md`, 2026-12-10).
- **The visitor rule** (`SAFETY.md` → "Visitors"): "Only approved demo commands; no free-form AI control of motion with visitors."

**The design rule that follows, used in every demo below: "the AI chooses, a taught menu moves".** Objects sit in identical cups in taped slots. The arm grabs the cup, never the odd object. Bins, slots and build cells are taught poses. The AI or the detector only says *which* slot or bin. This removes most pick failures, and it keeps the visitor rule. It is the lesson of round 1's barista project too (taught poses beat picture points).

---

## 1. The robot Turing test (magical)

**Inspiration.** Jim Fan's "Physical Turing Test" (Sequoia AI Ascent 2025; he says machines pass it in 2–3 years, AI Ascent 2026) (`unverified`, https://inferencebysequoia.substack.com/p/the-physical-turing-test-jim-fan). The Puppet Test (NeurIPS 2026): judges meet the same Reachy Mini twice, once autonomous and once with a hidden human puppeteer. The autonomous robot fooled the judges in 8 of 30 cases (27 %), below the pass mark (`verified`, https://neurips.cc/virtual/2026/162438). An embodied study with 34 people found that they could not tell AI-driven from human-driven robots better than chance in a handover task (`verified`, arXiv 2507.16398, https://arxiv.org/abs/2507.16398). The Tesla Optimus story above.

**The visitor sees.** The task is fixed: "move the cube from cup A to plate B, then wave". It runs three times. Each time a curtain or a wall hides the driver. The visitors vote on their phones or with hands: "a person", "a trained robot brain", "an AI that thinks in words". Then the reveal:
- Run 1: a lab member behind the wall drove with the Quest (or the leader arm).
- Run 2: the trained policy (SmolVLA on the green arm, with the builder) drove. It learned from 50 human demonstrations, so it moves like a person. That is why people vote "a person".
- Run 3: an AI with tools drove (`pick_at`, `place_at`, the wave). It moves in straight lines and stops to think. That is why people vote "AI".

**What a person can do that they could not before.** A visitor learns, in 3 minutes, the difference between teleoperation, imitation learning and an AI planner. The visitor also learns to ask "who drives?" at every company demo they see later. The lab gets a real number each time: how often people are fooled.

**How it uses what lab-os has.** Arm Control in VR (1:1 and Relative) or Desktop control for the hidden driver; "Run the trained policy" (Training page) and the brain letting go of the green arm (#541); the AI tools and the Task panel; "one controller at a time" (it guarantees that only one driver acts in each run); the phone pages for the vote. **Missing:** a "blind" mode for the visitors' screens (hide "who has control" and AI Control's calls until the reveal), a vote page, and the reveal page (the three runs side by side with the joint-speed curves: humans make smooth bell-shaped speed curves, the planner makes flat segments with pauses).

**The crazy version.** A running "Turing league": each visit adds votes, and the lab publishes its fooled rate each semester. A fourth run uses a newer policy each time (SmolVLA → π0.5 on a Jetson → whatever comes next), so the fooled rate tracks the lab's progress. A Raspbot round: a person drives the car to the chair, the AI drives it to the chair; visitors guess.

**Evidence.** Above. All three studies agree that the test is still hard for robots in 2026, so the demo is honest science, not a gimmick.

**Cost and effort.** $0. Blind mode for visitor screens: 1 session. Vote page and reveal page with speed curves: 2 sessions. The three scripted runs: 1 session plus one lab rehearsal.

**Main risk.** Run 2 needs the green arm, so the builder must be there. The policy succeeds about 3 times in 10. Mitigation: show a failed run honestly ("this one failed: would a person fail like this?"), or use a recorded run. Without the green arm, run two conditions only (person, AI).

**First experiment (one day or less).** Record the joint angles of one Quest-driven run and one AI run of the same cube move on `--simulate` or the fake arm. Plot the speed curves. Show them to three classmates and ask which is the person.

**Label.** `New` (no Turing or Wizard-of-Oz demo in `ideas.md`, round 1 or round 2; checked with grep).

---

## 2. It knows what you touched (magical)

**Inspiration.** ThermoSecure (University of Glasgow, 2022): a thermal camera and an AI guessed 86 % of passwords from the heat on a keyboard within 20 s of typing, 76 % at 30 s and 62 % at 60 s. The camera costs "less than £200". `verified` (https://www.gla.ac.uk/news/headline_885914_en.html). HeatWave (CHI 2011, University of Washington): a thermal camera finds where people touched a surface (`unverified`, search result https://rse-lab.cs.washington.edu/postscripts/HeatWave-CHI-11.pdf).

**The visitor sees.** Five identical paper cups stand in five taped slots. The arm turns away and "closes its eyes" (the wrist camera points at the ceiling). The persona says "Touch one cup. Hold it for three seconds. Then mix nothing." The visitor touches one. The arm turns back, "looks" over the cups, and lifts the touched cup. The Newline then shows the secret: a heat picture with a glowing fingerprint on one cup. A second round: the visitor touches two cups, one with a glove. The robot finds only the bare-hand touch.

**What a person can do that they could not before.** The visitor sees, with their own hand, that a robot can sense light that people cannot see. The visitor also leaves with a real security lesson: a heat camera can read the PIN that you typed (ThermoSecure). Materials matter: paper keeps the print for longer than metal (ThermoSecure saw the same with ABS against PBT keycaps).

**How it uses what lab-os has.** The cameras on the brain (a UVC thermal camera is one more camera), the stand position, the taught slots, `pick_at` on a slot, the persona's voice, pages on the Newline. **Missing:** the thermal camera as a lab-os camera with raw temperatures (`leswright1977/PyThermalCamera`, Apache-2.0, 334 stars, `verified` GitHub API: it reads the TC001's raw frame, a format first decoded for the InfiRay P2 Pro); a "warmest slot" check (each slot's temperature rise against a picture taken before the touch); the fixed trick program and the reveal page.

**The crazy version.** A dummy keypad on the table. A visitor types a 4-digit PIN. The arm presses the same PIN 20 seconds later. Then the Newline shows the four warm keys and the order (the warmest key was pressed last). This is the ThermoSecure attack as a live lesson in security.

**Evidence.** Above. Round 1 (`06-adjacent-tech.md` C5) put the thermal camera on "mostly skip", for a "thermal vision" view only.

**Cost and effort.** A TOPDON TC001 or InfiRay P2 Pro, 256 × 192, about $200–350 (`unverified`: AnandTech puts both at $200–300; a Newegg listing showed $349). Thermal camera as a lab-os camera: 1–2 sessions. Warm-slot check and the trick program: 1–2 sessions. Reveal page: 1 session.

**Main risk.** A warm room, a long wait or a cold hand weakens the print. Rehearse the timing (touch for 3 s, read within 10 s). The camera must not be visible as a heat camera before the reveal: mount it where the stand camera is.

**First experiment (one day or less).** Before buying, borrow any thermal camera (a phone add-on is enough). Film five paper cups, touch one for 3 s, and check how long the print stays visible at the stand camera's height.

**Label.** `Better approach to: the thermal camera (round 1, 06 C5)`. Round 1 found no use beyond a heat view. Here it becomes a trick that teaches perception and security, at the same price.

---

## 3. Bring your own object: it learns your thing in one look (magical and practical)

**Inspiration.** One-shot, image-guided detection: OWLv2 in Hugging Face Transformers has `image_guided_detection` ("perform one-shot object detection") (`verified`, https://huggingface.co/docs/transformers/model_doc/owlv2, Apache-2.0 for the code). YOLOE (the lab's own detector family) takes "visual prompts": example boxes on a reference image, for targets that are hard to name (`verified`, https://docs.ultralytics.com/models/yoloe/; `THU-MIG/yoloe`, 2,360 stars, AGPL-3.0, `verified` GitHub API).

**The visitor sees.** The visitor puts their own small thing (a keychain, an eraser, an earbud case) in the "look here" square for one second. The persona says "Got it." The visitor puts it into one of five identical cups, with four lab things in the other cups, and moves the cups around. The persona says "Your thing is in cup 4". The arm lifts cup 4 and holds it out at the handover pose. The Newline shows the "likeness" bars: 94 % for the visitor's object, 31 % for the next one.

**What a person can do that they could not before.** Today `find_object` finds only words in `config/labels.yaml`, and YOLOE gives each box the nearest word even when none fits ("headphones" became "VR headset"; GOTCHAS 2026-12-02). With one look, a lab member teaches the brain "my multimeter", "the white Duplo with the sticker" or "Sam's cup" in one second, with no word and no rebuild of the labels model. The AI tasks can then use it ("put my multimeter's probe cup next to the arm"). For visitors, the robot works with *their* thing, which makes it personal.

**How it uses what lab-os has.** The stand camera and the table map, `find_object` and its result format, the taught slots, the handover pose (`config/handover.yaml`), the Newline. **Missing:** a "remember this" step: crop the object, store an embedding; a matcher: either OWLv2's image-guided detection on the GPU, or YOLOE's boxes plus a crop embedding (DINOv2 or SigLIP in ONNX on the processor) compared to the stored one; the likeness bars on a page. The lab's YOLOE runs as an ONNX file with the words baked in (`src/lab_os/object_labels.py`), so the visual prompt needs one of these two paths, not the existing model.

**The crazy version.** Combine with round 2's palm delivery (report 12, item 1): the arm puts the visitor's own object back into their open hand. Or a lab-wide memory: "Where did the cameras last see my multimeter?" across the arm's and the Raspbot's cameras (spatial memory is round 1's idea; one-look identity is what it lacks).

**Evidence.** Above. I found no SO-101 project with one-shot personal objects (searched).

**Cost and effort.** $0 (paper cups). The one-look embedding and matcher: 2 sessions. Slots, handover and likeness page: 1–2 sessions.

**Main risk.** Two similar objects (two black earbud cases) confuse the matcher. The likeness bars make that visible and honest. Shiny or tiny objects (a key) give a weak embedding: ask for a thing larger than 2 cm.

**First experiment (one day or less).** Take 10 stand-camera pictures of the table with 5 objects. Use one crop of each object as the "look". Run OWLv2 image-guided detection offline on the other pictures, and count how often the right object wins.

**Label.** `New` (no visual prompt or one-shot object in `ideas.md`, round 1 or round 2; checked with grep).

---

## 4. Words or a sketch become a real build (futuristic)

**Inspiration.** BrickGPT (CMU, ICCV 2025 Best Paper): text → a physically stable brick build; "our designs can be assembled manually ... and automatically by robotic arms" (`verified`, arXiv 2505.05469; repository MIT, 1,740 stars, pushed 2026-12-08). Its successor **BrickWright** (CMU and Stanford, arXiv 2610.31651, 2026): coding agents (Claude Code, Codex) write builds with the BrickLayer toolkit, which checks for collisions, floating parts and connection. Agents alone made valid builds 9–69 % of the time; with BrickWright, 100 % on 512 prompts. It takes **text or image prompts**, and it ships as a Claude skill (`verified`, README and abstract; repository MIT, 70 stars, pushed 2026-12-03). Manual2Skill (arXiv 2502.10090): a VLM reads furniture manuals and a robot assembles (`verified` title, arXiv API).

**The visitor sees.** The visitor says "a small bridge" or draws a house on the Newline with a finger. After about a minute, the Newline shows the design in 3D and turns it. The persona says how many bricks and how long ("Six bricks, about three minutes"). The operator taps Build. The arm takes bricks one by one from a feeder slot and puts them on a Duplo base plate. The visitor takes a photo with the result.

**What a person can do that they could not before.** A visitor makes a physical thing from a sentence or a sketch, with an AI that designed it and a robot that built it. It is the builder's third goal (`builder-vision.md`: "help the builder design or create something real, and keep the result"), in a form that fits a visit. It also shows two AI ideas: generation (the agent designs) and verification (the toolkit refuses impossible builds).

**How it uses what lab-os has.** Claude Code tasks through the brain (issue #711) with BrickWright as a skill; `place_at` with `below_cm` (built for stacking on Duplo, issue #709) and `turn_deg`; `preview_move`; the 3D pages (three.js) on the Newline; the robot's memory for the build's notes. **Missing:**
- A **build grid**: the base plate's stud cells within the straight-down band (13–24 cm out), each a taught or measured place. The agent may only use cells of that grid and only Duplo 2×2 and 2×4 bricks, at most 3 levels (the straight-down height limit of about 9 cm). A check refuses a design outside the grid.
- A **feeder slot**: the operator or a simple ramp puts the next brick at one taught place in one direction, so the arm never picks from a pile.
- A **build program** that runs the plan with `place_at` and no AI in the loop (fast and repeatable), and a 3D preview from the `.ldr` file.

**Hardware check.** Duplo's stud pitch is 16 mm. Placement errors of about 1 cm can land a brick half a stud off (speculation). Put the bricks down without a press, so the studs guide them and nothing jams. Prefer compact builds with no overhangs (tell the agent). A 6-brick build at about 30 s per brick takes about 3 minutes (speculation from the 66 s AI cube task, minus the AI's thinking).

**The crazy version.** (a) **Design in AR:** in the Quest, the visitor places holographic bricks with their hands on the real base plate. BrickLayer checks the design live (red = floating). Then the arm builds the real bricks where the holograms are. (b) **Copy what you built:** a visitor builds something with 4 bricks; the stand camera reads it into a BrickLayer model; the arm builds a mirror copy beside it. (c) **Read the instructions:** a page from a real LEGO or Duplo booklet goes in as the image prompt (Manual2Skill's idea).

**Cost and effort.** Duplo bricks and a base plate: $0 (the builder's LEGO and Duplo from home) to about $40. BrickWright on the brain as a skill or tool: 1 session. The build grid, the check and the 3D preview: 2 sessions. The feeder and the build program: 2 sessions, plus one lab day for the grid.

**Main risk.** (1) A brick lands off-stud and the build tilts. The first experiment measures it. (2) The visitor rule: the AI chooses where bricks go. The grid, the check and the operator's Build press make the motion a taught menu, but it is closer to "AI-chosen motion" than the other demos. The builder decides if it is an "approved demo command". (3) Internet: an offline fallback is a menu of 5 designs made before (bridge, tower, house, duck, robot).

**First experiment (one day or less).** Run BrickWright with Claude Code on 5 prompts, limited to Duplo 2×2 and 2×4 and a 6 × 6 stud plate, 3 levels. Count the valid designs. Then on so101-white, `place_at` one 2×4 brick 10 times at one grid cell and measure the offset in studs.

**Label.** `New` (round 1 has "say it, and the arm draws it"; nothing builds 3D structures; `ideas.md` has no brick building; checked with grep).

---

## 5. It hears what is inside (magical)

**Inspiration.** SonicSense (Duke, CoRL 2024): contact microphones in the fingertips "hear" objects. Shaking a box tells how many dice are inside and their shape; shaking a bottle tells how much water it holds. It needs about 20 interactions for a new object and 4 for a known one; the hand cost "just over $200". `verified` (https://pratt.duke.edu/news/sonicsense-robotic-hand/; code `generalroboticslab/SonicSense`, Apache-2.0, 18 stars, `verified` GitHub API).

**The visitor sees.** Four identical closed tins stand in slots. First the robot "learns to hear" in front of the visitors: the operator puts a coin in an open tin, the arm shakes it three times, and the screen shows the sound's picture (a spectrogram). The same for rice, three dice and nothing. Then a visitor fills the four closed tins in secret and mixes them. The arm picks each tin, shakes it, puts it back, and the persona says "Coins. Nothing. Rice. Dice." The reveal: the visitor opens the tins.

**What a person can do that they could not before.** The visitor sees a robot learn a new sense in 30 seconds from a few examples, and sees why: each content makes its own sound picture. It teaches few-shot learning and multimodal sensing, with no screen of code. The microphone touches the tin, so the room's noise matters little (SonicSense names this). A practical use for the lab later: "is this battery holder empty?", "is there a loose screw in this printed part?" (speculation).

**How it uses what lab-os has.** The taught slots, `pick_at` on a slot, a fixed "shake" gesture in `config/gestures.yaml` (gestures already keep the floor, the soft limits, STOP and the speed cap), the persona and the Newline. **Missing:** a piezo contact microphone taped to the fixed jaw and a USB sound card on the brain; a few-shot classifier (log-mel spectrogram + nearest neighbour, on the processor, offline); a "teach" page that records 3 shakes per label.

**Hardware check.** At the demo speed (about 36°/s), a ±15° wrist shake is about one cycle per second (speculation). Coins and rice slide and rattle at that speed; counting dice probably needs faster, smaller shakes, which the venue's speed cap may not allow. Start with 3 classes that differ strongly.

**The crazy version.** Tap, not shake: the arm taps a 3D-printed part and hears a crack or a hollow infill (acoustic inspection). Or a "how full" scale: how much water is in the bottle, to 25 %.

**Cost and effort.** A piezo disc and a USB sound card: about $15 (speculation). Audio capture and the shake gesture: 1 session. The classifier and the teach page: 2 sessions. The trick program: 1 session.

**Main risk.** The servo noise of the shake itself goes into the contact microphone. Record "nothing" as its own class, so the classifier learns the servo sound. The tin's lid must not open: tape it.

**First experiment (one day or less).** Tape a piezo to a jaw. Hold the arm limp in torque-off mode (no motion; ask the builder before any motion) and shake the gripper by hand with each content 5 times. Record and check if the four classes separate in a simple nearest-neighbour test.

**Label.** `New` (no contact microphone or audio sensing of objects in `ideas.md`, round 1 or round 2; checked with grep).

---

## 6. It checks the world first (futuristic)

**Inspiration.** Gemini Robotics 1.5 (Google DeepMind, 2025-09): "Based on my location, can you sort these objects into the correct compost, recycling and trash bins?" The robot looks up local rules on the internet, sees the objects and puts them away. The planner (Gemini Robotics-ER 1.5) can call Google Search. `verified` (https://deepmind.google/blog/gemini-robotics-15-brings-ai-agents-into-the-physical-world/). Press also mentions packing a suitcase from a weather forecast (`unverified`, Decrypt).

**The visitor sees.** Six items stand in six identical cups: a yogurt cup, a pizza box corner, a coffee cup with a lid, a battery (dead, taped), a banana peel, a chip bag. The visitor says "Sort these for this city." The Newline shows the AI's steps: the wrist camera's close-up of each item, the search, the city's own recycling page with the sentence that decided it ("Coffee cups: trash, the lining is plastic"). The arm tips each cup into its bin. The battery goes to a fourth tray with "Do not put this in any bin: take it to a drop-off."

**What a person can do that they could not before.** The visitor sees a robot act on knowledge that it did not have a minute before, with the source on the screen. That is the 2025 frontier-lab demo, on a $200 arm. Variants with the same parts: "Which of these snacks can I eat? I'm allergic to peanuts" (it reads the labels); "Pack my bag for tomorrow" (the forecast, small props).

**How it uses what lab-os has.** The wrist camera and `camera_snapshot`, the AI tasks (the brain runs the loop), the assistant's spoken goal (issue #659), the taught slots and bins, a fixed "tip into bin" move, AI Control's "What the AI did" on the Newline. **Missing:** a web-search tool for the robot task's model (with a short allow-list of sites); a "source" card on AI Control; a cached copy of the city's page for offline days.

**The crazy version.** The lab-safety version: the arm reads an (empty) chemical or battery label, opens its safety data sheet online and puts the item in the right lab waste tray, with the line from the sheet on the screen. It is useful in a real lab, and it shows that the AI's reason is checkable.

**Cost and effort.** Items, cups and bins: about $10. The search tool and the source card: 2 sessions. The slots, the bins and the tip move: 1 session. The offline cache: 1 session.

**Main risk.** The AI's choice can be wrong, and the city's page can be vague. Show the source each time, so a wrong choice becomes a discussion, not a failure. It needs the internet (the design check): keep the cached page.

**First experiment (one day or less).** On `--simulate`, give an AI task 6 item pictures from a phone and a search tool. Count the right bins against the city's page.

**Label.** `New` (no web-search-for-action demo in `ideas.md`, round 1 or round 2; checked with grep).

---

## 7. The bench camera operator (practical)

**Inspiration.** Stargazer (University of Toronto, CHI 2023): a camera on a robot arm follows the instructor's hands by default; pointing moves it to an object; speech changes the angle and the zoom. It helps instructors film how-to videos alone. `verified` (https://www.dgp.toronto.edu/~jiannanli/stargazer/stargazer.html). Its authors note that it needs an expensive arm and many sensors (`unverified`, search summary).

**The visitor or lab member sees.** A person solders a board or builds with bricks. A camera follows their hands. The person says "closer", "show the board from the left", "hold here", "follow my right hand". The Newline shows the close-up live for the room, or a remote student sees it on a phone.

**What a person can do that they could not before.** Today the lab's cameras are fixed, or a person must hold a phone. With this, one person can teach a bench skill to a room or to a student at home, with both hands free. The crazy version answers a real deadline: the builder graduates in May 2027, and the lab's know-how leaves with the builder unless someone records it.

**How it uses what lab-os has.** **The safe first version uses the Raspbot's pan-tilt camera, parked on the bench:** only the camera servos move (the `look` tool, `src/lab_os/plugins/raspbot/moves.py`), the wheels stay off, and nothing moves toward the person. MediaPipe hands (already used on `/webcam`) find the hands; a small loop keeps them in the middle; "zoom" is a crop. The voice goes through the assistant; the picture goes to any page, also on the phone (port 8443). **Missing:** the hand-follow loop, the voice commands as camera tools, a "close-up" page.

**The crazy version.** (a) so101-white as a 5-joint camera crane: it moves the wrist camera around the work to get the best angle, with a minimum distance from the hands. (b) **The how-to recorder:** the person narrates while they work; the brain records the close-up, transcribes the speech and writes a guide with the key pictures (the moments when the hands stop, as in SeeDo; report 12, item 2). The lab keeps "how to re-flash the Raspbot", "how to change an SO-101 servo" as guides that the next student can follow.

**Evidence.** Above. Round 1's "camera arm that follows a face" (04 §12) follows visitors' faces for fun; this follows the work for teaching.

**Cost and effort.** $0 for the Raspbot version. Hand follow and voice commands: 2 sessions. The close-up page: 1 session. The how-to recorder: 2–3 sessions. The arm crane: 2–3 sessions more, and a builder's review.

**Main risk.** The arm crane moves near a person's hands. That changes how lab-os treats motion near people (`SAFETY.md`), so its pull request stays open for the builder. The Raspbot version has no such risk. The Raspbot camera's picture may be too soft for small solder joints: check it first.

**First experiment (one day or less).** On the fake Raspbot in `--simulate`, feed a recorded video of hands on a bench into MediaPipe and send `look` steps at 5 Hz. Then on raspbot1, follow a hand with the camera only, and watch the delay.

**Label.** `New` (no hand-following camera or how-to recorder in `ideas.md`, round 1 or round 2; checked with grep).

---

## 8. The robot gym: one arm practices, the other resets (practical, and a little futuristic)

**Inspiration.** AutoEval (UC Berkeley, CoRL 2025): robots evaluate policies "around the clock with minimal human intervention". A reset policy (about 50–100 demonstrations, or a script for simple scenes) puts the scene back between trials; a success detector scores each trial; humans get a message after about 3 failed resets in a row. The results matched evaluations by hand. `verified` (arXiv 2503.24278 abstract; details `unverified` from search summaries of the paper).

**The visitor or lab member sees.** The green arm runs its trained policy: "put the cube in the cup". When it ends, the white arm takes the cube and puts it at a new place from a list of taught places. The green arm tries again. A scoreboard on the Newline counts: "7 of 20, 35 %", with a heat map of which places worked.

**What a person can do that they could not before.** Today the builder measures the policy's "about 3 in 10" by hand, and resets the cube after each try. With the gym, the builder gets a real success rate (and where it fails) in 15 minutes, while the builder works at the desk next to it with STOP in reach. The same reset helps recording: the log says "vary positions", and the white arm can put the cube at a new place in LeLab's reset time between episodes. Visitors see robots training robots.

**How it uses what lab-os has.** "Run the trained policy" and the brain letting go of the green arm (#541); `pick_at` and `place_at` on so101-white; `find_object` on the stand camera as the success check; the robot's memory for the results; a page for the scoreboard. **Missing:** an interlock (the white arm moves only after the policy run has ended and the green arm is parked, never at the same time); the taught reset places; the success check; the scoreboard.

**The crazy version.** Every new policy (SmolVLA, then π0.5 or a newer one) gets the same 20-trial test with the same places, so the lab has a fair comparison table, as AutoEval's public queue does. The reset arm also records its own reset moves as demonstrations, so the reset becomes a learned policy later.

**Cost and effort.** $0. Reset places and program: 1–2 sessions. Interlock: 1–2 sessions. Success check and scoreboard: 2 sessions.

**Main risk.** Two arms share a table. Nothing checks that they stay apart (`ideas.md` → "The AI drives both arms at the same time", "Watch out"). The interlock must be strict, and its pull request stays open for the builder (it touches the green arms' use). Every run needs the builder, and a person stays at the table: no unattended physical action (`builder-vision.md`).

**First experiment (one day or less).** On the fake arm, script the loop with two fake arms: "policy run" (a fixed motion), "check" (a fake detector), "reset" (place at the next taught place). Then on so101-white alone, time 10 resets.

**Label.** `New` (no auto-reset or policy evaluation in `ideas.md`, round 1 or round 2; checked with grep).

---

## The show (10 minutes): "What does the robot really know?"

**The story.** Each part starts as a trick and ends as a true lesson about AI and robots. The question gets a sharper answer each time: "Is it smart? → It senses more than you → It learns from one look → It turns your words into a thing."

**People:** two. The presenter, and a second person who is first the hidden driver (part 1), then at the arm with STOP. The presenter holds STOP on the phone the whole time.

| Time | Part | What happens | The lesson at the reveal | If it fails |
|---|---|---|---|---|
| 0:00–0:30 | The start | Ask a visitor: "Name a small thing to build." Start the design (demo 4) on the Newline's side panel. | (Later.) | Pick from the menu of 5 ready designs. |
| 0:30–3:30 | **The robot Turing test** (demo 1) | Two runs (person, AI), or three with the green arm. Vote on phones. Reveal with the speed curves. | Many company robots are driven by people. A trained policy moves like the people it learned from. An AI planner moves in straight lines and stops to think. | Show the recorded runs. |
| 3:30–5:30 | **It knows what you touched** (demo 2) | One visitor touches a cup. The arm finds it. The Newline shows the heat picture. | Robots see light that we cannot see. A heat camera can read a PIN after you type it. | The persona names the cup; no arm move. |
| 5:30–7:30 | **Bring your own object** (demo 3) | A visitor's keychain, one look, five cups mixed. The arm lifts the right cup and holds it out. Show the likeness bars. | The AI turns a picture into numbers and compares them. One example is enough when the numbers are good. | Use a lab object that was "taught" before. |
| 7:30–10:00 | **Your words become a thing** (demo 4) | The design from 0:00 shows in 3D. Tap Build. The arm builds while the presenter explains: the agent designs, the toolkit checks, the taught grid moves. The visitor takes a photo. | Generation plus verification: the AI may only propose builds that pass the physics check. | Build a ready design with 4 bricks. |

**Spare parts** (swap in if one fails in rehearsal): "It hears what is inside" (demo 5) instead of part 2; "It checks the world first" (demo 6) instead of part 3, when there is internet.

**One style rule for every part** (from ELEGNT, see the cut list): before each functional move, give the arm one expressive beat. It looks at the cup before it reaches; it "looks away" while the visitor touches; it turns to the visitor when it holds out the cup. Use the existing gesture format.

**Setup:** about 40 minutes: the five cups and slots taught, the thermal camera checked, the feeder and the base plate taped, one full rehearsal with STOP and the power plug (`SAFETY.md`).

**The design check** (`builder-vision.md`: another room, no internet, no speakers, one device missing):
- **No internet:** parts 1–3 work offline (teleop, fixed programs, local embeddings, the thermal camera). Part 4 uses the menu of ready designs.
- **No speakers:** every reveal is a picture on the Newline (votes, speed curves, heat picture, likeness bars, the 3D design). The persona's lines also show as text.
- **The Quest missing:** the hidden driver uses Desktop control or the leader arm. **The green arm missing:** two runs instead of three. **The thermal camera missing:** use demo 5 or demo 6.

---

## Cut list

- **The expressive "Pixar lamp" arm (ELEGNT).** Round 1 has it twice (04 §12 face-following, §13 animations; 05 M5 body language). The new evidence (expression inside functional moves raised engagement in Apple's study, `verified` TechCrunch) is kept as the show's style rule, not as a demo.
- **Catching, air hockey, ping-pong.** The SO-101 is too slow (about 0.5 m/s at the tip at full speed, 36°/s at the demo speed).
- **Jenga against the arm.** It needs force sensing and sub-centimetre accuracy; `Present_Load` is coarse and the arm sags.
- **Rubik's cube, chess.** One 5-joint arm with two fingers cannot turn a cube; tic-tac-toe already takes about 8 minutes a game.
- **A domino run along a curve you draw.** Very viral as a genre, but one knocked domino ends it, and about 1 cm of error is too much for 2 cm gaps.
- **A dancer and robot duet (Huang Yi and a KUKA arm at Boston's Museum of Science, `unverified`).** A performance that needs a choreographer; Quest teleop already shows "the arm copies me".
- **A 3D scan of an object by the arm, with poses from the joints.** Round 1 (06 D1, photo to 3D) covers most of the value; the arm's 3° sag makes the poses too rough without a refinement step (POGS, ObjSplat do it with better arms; `unverified`).
- **"Which box has the coin?" by weight.** The load reading is in 0.1 % steps and noisy; demo 5 (hearing) does this better.
- **"It learns from its mistake while you watch."** It stages features that already work (recovery and robot memory, `FEATURES.md`) and needs free-form AI motion with visitors.
- **The Raspbot as a tour guide.** Museum robots have done this since the 1990s, and a moving car in a crowd is a floor risk.
- **Kitting parts for a class.** Near round 1's "sort the parts" (05 P3).
- **An instrument reader that logs a multimeter.** A fixed camera does it; the robot adds nothing.
- **Text to CAD to a 3D print.** Round 1 (04 §10) and `ideas.md` ("scan, model, print") have it, and no 3D printer is in `config/devices.yaml`.
- **Sand drawing (a kinetic sand table).** Round 1's "say it, and the arm draws it" covers drawing.
- **Reading LEGO instructions as its own demo.** Folded into demo 4's crazy version.

## Method

- **Read:** `BRIEF.md`; round 1's `05-demos.md` in full, `00-morning-digest.md`, the headings and the matching items of `04-sci-fi.md` (§7, §12, §13) and `06-adjacent-tech.md` (C5, D1), and grep of `01`, `02`, `03`, `07`; round 2's `11-conversation.md` (top ideas) and `12-sci-fi.md` (in full); `docs/plan/demo-plan.md`, `demo-features.md`, `builder-vision.md`, `vision.md`; `FEATURES.md` (AI tools, robots); `SAFETY.md` (visitors, speed); `log.md` rows from 2026-12-03 to 2026-12-10 (grep "demo"); the headings of `ideas.md` and grep for every candidate (Turing, thermal, contact microphone, visual prompt, one-shot, Duplo, building, recycling, weather, camera follow, how-to, reset, evaluation, scan, expressive). Code and config: `config/robots/so101.yaml`, `src/lab_os/plugins/so101/driver.py`, `src/lab_os/tools/robot_pick.py`, `robot_rules.py`, `src/lab_os/object_labels.py`, `config/gestures.yaml`, GOTCHAS on pick accuracy, servo load and YOLOE labels.
- **Searches (about 30):** LeRobot hackathon winners 2026; viral robot arm videos 2026; Marco Tempest robot magic; SO-101 videos with views; Reddit SO-101 projects; Reachy Mini sales; Microduck; science museum robot exhibits 2025–2026; CES 2026 robots; 2026 year in review; Hack Club Armtender; Sougwen Chung; Optimus teleoperation; 1X NEO teleoperation; Physical Turing Test; teleoperated vs autonomous perception studies; SonicSense; ThermoSecure; thermal camera prices and Linux; thermal magic tricks; BrickGPT and SO-101 block building; Gemini Robotics 1.5 web search; robot arm Gaussian splat scanning; Stargazer camera robot; AutoEval; ELEGNT.
- **Pages opened (WebFetch, curl, arXiv API, GitHub API, Hugging Face API):** arXiv 2505.05469, 2610.31651, 2503.24278, 2507.16398, 2501.12493, 2502.10090 (title); the BrickGPT and BrickWright project pages and READMEs; the NeurIPS 2026 Puppet Test page; TechCrunch (Optimus, ELEGNT); the TED page of Marco Tempest; Duke's SonicSense news; Glasgow's ThermoSecure news; the Stargazer project page; DeepMind's Gemini Robotics 1.5 blog; Ultralytics YOLOE docs; Hugging Face OWLv2 docs; Engadget CES 2026; the Microduck blog; the LeRobot Worldwide Hackathon winners' space and its dataset file list (HF API). GitHub API: `AvaLovelace1/BrickGPT`, `AvaLovelace1/brickwright`, `THU-MIG/yoloe`, `generalroboticslab/SonicSense`, `leswright1977/PyThermalCamera`.
- **Sites that failed:** OpenReview (a browser check page) for the Puppet Test's full paper. The winners' space shows its list only through videos (I read the file names, not the videos). YouTube view counts for SO-101 videos were not available through search.
- **OpenAI Skydive:** report 12 found it (TechCrunch, 2026-12-14). My topic does not use it.
