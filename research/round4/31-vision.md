# 31: The vision part of the live mode

Topic: what the live model sees, how its points become 3D targets, how lab-os keeps objects with IDs, and what checks a grasp. Date of the research: 2026-12-15.

Marks: **verified** = I opened the source. **unverified** = a search summary or a secondary page only. **Estimate** = my own calculation; the text says how I got it.

## Summary (read this first)

1. **Since December 2026, the large models point well.** On Ai2's new pointing test (PixMo-Points2, F1), Gemini 4 Argon has 89.0, GPT-6 Astra 83.4, Claude Fable 5.2 83.2, Gemini 3.8 Flash 82.7 and Claude Opus 5.5 82.6. In early 2026, GPT-5.2 had only 31.6 on the older test. The old rule "GPT and Claude cannot point" is out of date (verified, Molmo3 report).
2. **A 4B open model points as well as them.** Molmo3-4B (Ai2, 2026-12-03, Apache-2.0) has 86.4 on the same test. It also gives masks, depth at a point and points in two pictures at the same time. The best Qwen and Gemma models have 58–70 (verified).
3. **No one publishes numbers for the live models.** I found no pointing score for Gemini 4 Live, gpt-realtime-2.1, GPT-6 Luna or Claude Haiku. Gemini Live sends each video frame as 70 tokens at low and medium resolution. My estimate: a 25 px cube is too small for a sure point in such a frame. **The live model chooses what to do. A separate pointer call on a full-size still picture gives the pixels.**
4. **For 3D, use the geometry that lab-os already has, not a depth model.** The measured stand and wrist cameras give table places to about 0.5 cm (GOTCHAS, 2026-12-08). The best one-camera depth models are 12 % wrong in metric depth, which is about 5 cm at 40 cm. Two cameras that see the same point give the height. A depth camera (RealSense D405, 7–50 cm) is the only purchase that helps. The Kinect 1414 is specified for 0.8 m and more.
5. **Object memory: start with a list, not a tracker.** The brain keeps a list of objects (ID, name, 3D place, last seen). A pointer call before each grasp and after each place updates it. Add a light tracker (EdgeTAM, a few ms a frame on an RTX 4090) only for identical objects (Duplos), for objects that a person moves during a task, and while the arm hides the object.
6. **A grasp check needs no model first.** Check the gripper's closed position (lab-os already does this), then the stand camera's mask at the old place, then a wrist picture to the model. Each step is slower and less sure than the one before it.
7. **Expected time from a spoken command to the first move:** about 2–3.5 s with a cloud pointer, about 1.8–2.5 s with Molmo3 on the lab desktop (estimate, section 4). The model's turn (about 1.3 s, round 3) is the largest part.

## 1. How small a model can see well enough

### 1.1 Measured pointing results

Point-Bench (PointArena) counts a hit only when the point is inside the object's mask. For counting, the number of points must also be correct. PixMo-Points2 gives F1 over points in masks. Neither test measures pixel error, and none of them has many objects as small as 25 px (verified: PointRL paper, Table II text).

| Model | Size | PixMo-Points2 F1 | Point-Bench avg | Source |
|---|---|---|---|---|
| Gemini 4 Argon | API | 89.0 | – | Molmo3 report, Table 4 (verified) |
| Molmo3-8B / Molmo3-4B | 8B / 4B, open | 86.8 / 86.4 | – | same (verified) |
| GPT-6 Astra | API | 83.4 | – | same |
| Claude Fable 5.2 | API | 83.2 | – | same |
| Gemini 3.8 Flash | API | 82.7 | – | same |
| Claude Opus 5.5 | API | 82.6 | – | same |
| Qwen3.8-27B | 27B, open | 69.8 | – | same |
| Qwen3-VL-4B | 4B, open | 63.8 | 63.8 (MolmoAct2 table) | same; MolmoAct2 Table 3 (verified) |
| Qwen3.5-4B | 4B, open | 58.6 | 56.1 | Molmo3 report; PointRL Table II (verified) |
| Qwen3.5-2B | 2B, open | – | 25.3 | PointRL Table II (verified) |
| MolmoPoint-8B (2026-03) | 8B, open | – | 70.7 | MolmoPoint paper, Table 1 (verified) |
| Gemini Robotics-ER 1.5 | API | – | 67.1–73.3 | MolmoPoint; MolmoAct2 (verified) |
| GPT-5 / GPT-5-mini (2025) | API | – | 43.6 / 39.5 | MolmoAct2 Table 3 (verified) |

- **Gemini Robotics-ER 2** (2026-07-30, based on Gemini 3.5 Flash) has no published pointing number in text. DeepMind's post shows pointing only in charts (verified: blog post and the model card search result). A secondary blog gives ER 2's other scores: success detection on a picture 87.7 %, Opus 5 83.6 %, GPT 5.6 Sol 83.1 % (unverified, [eesel.ai](https://www.eesel.ai/blog/gemini-robotics-2)).
- **ER 2's own advice for small objects:** "crop or zoom into small or unclear objects before sending". Thinking level `medium` is the balance of time and accuracy; `low` or `minimal` for single steps. Points come as `[y, x]` from 0 to 1000 (verified: [robotics overview](https://aistudio.google.com/docs/robotics-overview); `low`/`minimal` from a Google Cloud page, unverified).
- **Masks:** Molmo3-4B 68.9 mIoU on PixMo-Points2, Gemini 4 Argon 69.5, Gemini 3.8 Flash 61.4, SAM 3 53.5 (verified, Molmo3 Table 6). A mask gives a pen's direction, which a point does not.
- **Depth from a model is coarse.** On Distance-Eval (δ1.25: within 25 %), Molmo3-4B has 77.3 %, Gemini 4 Argon 58.3 %, Claude Opus 5.5 48.6 % (verified). 25 % at 40 cm is 10 cm. That is not sufficient for a grasp.
- **General vision is not pointing.** Roboflow's test gives Claude Sonnet 5 36.1 % on object detection and GPT-6.1 Sol 80.8 % (unverified, [Roboflow](https://roboflow.com/blog/claude-sonnet-5-for-vision)). The builder saw that Opus 5.5 understands scenes well. Understanding and an exact pixel are two different skills. Measure both (section 5).

### 1.2 Speed

| Pointer | Time for one point | Source |
|---|---|---|
| Molmo3-4B/8B, vLLM, one H100, 32 requests at once | about 1.5 s; 0.35–0.55 s to the first token; answers are 20–30 tokens | model card (verified) |
| Molmo3-4B on the RTX 5070, one request | about 0.4–0.9 s | estimate: one request instead of 32, and the 5070 is about half an H100's speed for this |
| Gemini Robotics-ER 2, `low` thinking | not published | – |
| Gemini 4 Live, speech end → first tool call | 0.91–1.58 s (median 1.31 s) | Opensky's test (round 3, verified there) |
| Qwen3-VL 2B / 8B, point at a screen control | 1.14 s / 4.94 s | round 3, report 21 |

**Memory:** Ai2 says "at least 16 GB" for Molmo3-4B (verified). The RTX 5070 has 12 GB, and a training run uses about 8 GB (round 3). So Molmo3-4B needs an 8-bit copy, and it cannot run while training runs. My estimate: 4B weights in 8 bits are about 4.5 GB, plus the image encoder and cache.

### 1.3 The builder's failed cases against these models

| Case (GOTCHAS on origin/main) | Why YOLOE failed | What a pointer changes |
|---|---|---|
| The chair right in front of the Raspbot (2026-12-08, #706): score 0.11–0.2 near, 0.5–0.8 far | A closed-set score falls when the view is unusual (from below, 0.58 of the picture) | A VLM pointer names the scene, not a class score. The distance stays a problem: see section 2.4 |
| The 25 px blue cube in the stand camera (2026-12-08, #692): 3 finds in 122 pictures | The object is small, and the scores stayed under 0.3 | Send the full 1280 × 960 corrected picture, or a crop of the table area. Keep `colour_search` as the check |
| The dark blue cube called "green cube" (0.79–0.93) | A label with the best score, also when no label fits | A VLM reads the colour in context. Keep the colour check from the patch |
| `find_object("mug")` fails when "mug" is not in the model file (2026-12-04, #568) | Words are put into the ONNX file once | A pointer takes any words at run time |
| Parts of the green arm look like cubes (#692) | Shape and colour only | Say "on the table, not part of a robot" in the prompt. Keep the `ignored` rules (edge, size, on the arm) |
| Headphones as "VR headset", a non-book as "book" (practice run 2026-12-01) | Best label always wins | A pointer can answer "none". Molmo3 is trained to say that nothing matches (verified, report appendix) |

**Conclusion for question 1:** A 4B model is sufficient for pointing, if it is a pointing model (Molmo3-4B). A small general model (Qwen3.5-2B, 25 %) is not. The live models are unmeasured. Their low frame size is the main risk for small objects, more than their size.

## 2. Depth and 3D position

### 2.1 What lab-os has now (origin/main, read only)

- `table_map.TableMap`: a homography from the corrected picture's pixels to table cm. `raised(x, y, z_cm)` moves the place for a point `z_cm` above the table, along the ray to the measured camera. `places()` does it for many pixels (`src/lab_os/tools/table_map.py`).
- `arm_camera.ArmCamera`: the stand camera has one map. The wrist camera gets a new map for each picture from the measured joint angles (`map_at`). Lens fit 0.38 px. Wrist error 5 mm with `roll_tilt_deg` (GOTCHAS 2026-12-08).
- Measured: the colour patch of the cube gives the same place in the stand and the wrist camera to about 0.5 cm. Told angles instead of measured angles gave 15 mm error; measured angles 5 mm (GOTCHAS, #691).
- The pictures are 1280 × 960 since issue #465 (GOTCHAS, 2026-12-03). At 640 wide, the cube is about 25 px, so 1 px is about 1 mm on the table there (estimate from GOTCHAS: 2.5 cm cube, 25 px).

### 2.2 The options

| Option | Accuracy at 30–60 cm | Time | Fit |
|---|---|---|---|
| **Pixel → table homography (exists)** | about 0.5 cm for a point on the table; needs the object's height for a point above it | under 1 ms | Best for objects on the table: pen, cup, single Duplo |
| **Two calibrated cameras (stand + wrist), one point in each** | estimate 0.5–1 cm in x, y and z: the wrist pose error (5 mm) is the largest part; 1–2 px at about 1 mm/px adds little | under 1 ms after the two points | Gives the height of a stack or a cup's rim. Molmo3 points in two pictures at once (CrossPoint 89.4, verified) |
| **Known height** (a Duplo brick is 19.2 mm high; the cup's height measured once) | as the homography | none | The simplest way to stack: count the bricks |
| One-camera metric depth (Depth Anything 3 Metric-L, Depth Pro) | 12.0–12.3 % AbsRel with the true focal length, so about 5 cm at 40 cm | DA3 Metric-L 33 ms on a Jetson AGX Orin at 350 × 504 | Not for grasps (verified: [orin-depth-benchmark](https://github.com/nodarhub/orin-depth-benchmark), Middlebury, 1.3–7.6 m scenes) |
| The same, with the scale from the known table plane | 3.8–6 % with a true scale (MoGe-2-L 3.8 %, DA3 6.0 %), so about 1.5–2.5 cm at 40 cm | MoGe-2-L 212 ms on the Orin | A check, not a target. Edges are bad: 17–46 % of edge points fall between front and back (verified, same) |
| Depth from the VLM (Molmo3 depth at a point) | δ1.25 = 83 %: within 25 % in most cases | inside the pointer call | Too coarse for a grasp; useful to tell "far" from "near" |
| **RealSense D405 on the wrist** | ±2 % at 50 cm (1 cm), better nearer; works from 7 cm | 30–90 fps, no GPU | The only purchase that helps the arm (unverified: Intel spec via search; price $259–318, not current) |
| Kinect 1414 | specified 0.8–4 m; the Xbox model has no near mode (unverified: Microsoft docs via search) | 30 fps | Wrong range for the arm. Needs `sudo apt install freenect` and udev rules. `lsusb` showed only the motor (GOTCHAS 2026-11-20) |
| Quest 3 depth | low resolution, made for occlusion; Meta says up to about 4 m; no cm accuracy published (unverified: UploadVR, Meta docs via search) | in the headset | Not for grasps. The headset moves and is not calibrated to the arm |

**Speed on the RTX 5070 (estimate):** the Orin benchmark ran on a Jetson AGX Orin. The RTX 5070 is several times faster for FP16 networks. DA3 Metric-L at its native size is then about 10 ms. Only DA3's code and BASE weights are Apache-2.0; the licence of the large weights was not confirmed (report `existing-work.md`, earlier round).

### 2.3 The arm: recommendation

1. **The pointer gives a pixel in the corrected stand picture.** The homography gives (x, y). For an object on the table, use `raised` with half its height, as `find_object` does now.
2. **For a point above the table** (the top of a stack, the cup's rim), point in the stand and the wrist picture, and take the nearest point of the two rays. If the wrist camera does not see it, use the known height.
3. **Stacking Duplos:** the place of brick N on top is the place of the stack plus N × 1.92 cm. No depth is needed.
4. **The final approach:** the wrist camera looks down from 7–10 cm, and a second point corrects the place. lab-os already does this kind of look (`search_for_object`, GOTCHAS 2026-12-08).
5. Buy a D405 only if step 4 is not exact enough. It adds weight on the wrist and needs a third USB port.

### 2.4 The Raspbot: a moving camera

- The car has no wheel encoders and no gyroscope (GOTCHAS, 2026-12-07). The camera's angle of view is measured (`src/lab_os/plugins/raspbot/calibrate.py`). There is no floor map.
- **Best first step: a floor homography, like the table map.** With the camera's height and tilt measured once, the pixel where an object touches the floor gives its distance. Ask the pointer for "the point where the chair's foot touches the floor". It is the same method as `table_map`. Estimate: a few cm at 1 m, worse far away.
- **When the base is not visible** (the chair from below, 0.58 of the picture wide): use one-camera metric depth (DA3 Metric-L, 12 %, about 12 cm at 1 m) with its scale fixed by the front sensor when the sensor sees a wide object. The chair entry shows that the sensor misses thin legs, so use the sensor only as a scale, not as the answer.
- A Raspbot needs about 10 % accuracy, not 1 cm. One-camera depth is sufficient for the car, but not for the arm.

## 3. Object memory with IDs

### 3.1 What is available

| Part | What it does | Speed | Source |
|---|---|---|---|
| SAM 3 / SAM 3.1 (Meta) | Masks for a name ("the red mug"), tracks them; SAM 3.1 (2026-03-27) tracks many objects in one pass | one frame about 65 ms on an RTX 4090 | tamserve README (verified); SAM 3.1 date in the sam3 README (verified); "16 → 32 fps on an H100" (unverified, labellerr) |
| EdgeTAM (Meta, 54 MB, Apache-2.0) | Follows an object from a point or a box; finds nothing by itself | a few ms a frame on an RTX 4090; about 2.9 ms more for each object | tamserve README (verified); arXiv 2612.01656 (unverified) |
| tamserve (309 stars, Apache-2.0, last push 2026-12-08) | Serves EdgeTAM or SAM 2.1 for live cameras; SAM 3 looks every third frame and EdgeTAM follows between | one RTX 4090: 25–30 frames/s in total with names; 2.2 GB for 8 cameras | README (verified) |
| Molmo3 video tracks | IDs over a video | about 8 s for 128 frames on an H100 | model card (verified); too slow for live use |

**On the RTX 5070 (estimate):** about half an RTX 4090's speed. EdgeTAM on one camera is then under 10 ms a frame. SAM 3 with names is about 100–150 ms a frame. Both fit next to a training run in memory (EdgeTAM is 54 MB). Their compute would slow training down.

### 3.2 Is it needed when the model sees each frame?

The live model does not really see each frame. It gets 1 frame a second at 70 tokens (verified: [Live API capabilities](https://aistudio.google.com/docs/live-api/capabilities), [media resolution](https://aistudio.google.com/docs/media-resolution)). gpt-realtime-2.1 keeps only 2 images (round 3). The model also cannot give exact pixels from such a frame. So the brain must keep the places. The question is only how.

**The simplest design that meets the goal (phase 1, no tracker):**
- The brain keeps a list: `id`, name, colour, 3D place, size, the camera that saw it, the time last seen, `held_by` (gripper or none).
- A pointer call fills the list ("point to every object on the table"). The brain gives IDs by place: a new point within 2.5 cm of a known object (as `SAME_CM` in `find_object`) is the same object.
- The gripper keeps identity during a carry: an object that the gripper holds has the gripper's place.
- After each place, and before each grasp, one pointer call checks the list (about 0.5–1.5 s).
- The live model gets the list as text with each frame. The brain also draws each ID as a small number on the frame. This is Set-of-Mark prompting (Yang et al. 2023, arXiv 2310.11441, unverified here). The model then says `pick(3)`, not pixels.

**When a tracker pays off (phase 2):**
- **Identical objects.** Three red Duplos: a place list loses identity when a person moves two of them. A tracker keeps it.
- **The arm hides the object.** The stand camera looks over the arm from behind, and the jaws hide the table in front of them (GOTCHAS, 2026-11-25, quick job 117). A tracker with memory keeps the last mask, and the wrist camera confirms.
- **The target moves during the approach.** A tracker gives a new place every frame (under 10 ms). The motion executor (layer 2) can change the target at the next control tick. That is the "targets that change" of the agreed design.
- **"Did something change?"** A mask that moves without a command is an event for the live model (a person took the pen). This replaces many full pictures.

**Re-identification by appearance** (for example image features of each mask) is needed only after a long, full hide. On one table with fewer than 10 objects, place, colour and size are sufficient. I recommend no re-ID model at first.

## 4. Recommendation: the vision stack for the live mode

### 4.1 The parts

1. **What the live model sees:** the stand camera at 1 fps (low resolution), with the object IDs drawn on it, and the object list as text. Pick the wrist camera instead during a grasp. It also gets each action's result (the gripper's position, the servo load).
2. **The pointer (a tool of the session):** `point(description, cameras)`. It takes the full corrected 1280 × 960 pictures, cropped to the table. It returns pixels, a mask when asked, and an ID. Two back ends behind one tool:
   - local: Molmo3-4B in 8 bits (vLLM with `molmo3-vllm`), when no training runs;
   - cloud: Gemini Robotics-ER 2 (free tier, `low` thinking) or Gemini 3.8 Flash, when training runs or the GPU is busy.
3. **Pixels → 3D:** the existing table maps; two-ray triangulation for points above the table; known heights for stacks.
4. **The mask → the grasp angle:** the long axis of the pen's mask gives `wrist_roll`. A point alone cannot do this.
5. **The detector and the colour search stay as hints and checks**, not as the source. They cost a few ms and catch a wrong pointer answer on coloured cubes.
6. **Phase 2:** EdgeTAM on the stand camera, started from the pointer's points, for IDs, hides and moving targets.

### 4.2 Grasp check, in order

1. **The gripper's closed position.** Compare it with `empty_close_pct` (8.5 % for the SO-101; an empty close reads 7.8 %; GOTCHAS 2026-12-10). Time: one servo read.
2. **The servo load of the gripper** during the lift (layer 0 already has it). A sudden drop is a slip, which layer 1's brake takes (≤ 300 ms).
3. **The stand camera:** the object's mask left its old place and moves with the gripper (phase 2), or a pointer call finds no object at the old place (phase 1, about 1 s).
4. **The model's look:** a wrist picture after the lift, with the question "is the pen between the jaws?". ER 2's success detection on a picture is 87.7 % (unverified). Use it last, because it is the slowest step.

### 4.3 Expected time per step (estimates)

| Step | Cloud pointer | Local pointer |
|---|---|---|
| The live model hears the end of "pick up the pen" → tool call | about 1.3 s (0.9–1.6 s measured, round 3) | same |
| Pointer call (crop, send, answer) | about 0.8–2 s (not published; my guess for `low` thinking) | about 0.4–0.9 s |
| Pixel → 3D, plan start | under 50 ms (layer 2) | same |
| **Speech end → first move** | **about 2.1–3.4 s** | **about 1.7–2.3 s** |
| Faster path: the object is in the list already | about 1.3 s + 50 ms: no pointer call | same |

The faster path matters: when the list is up to date, a command such as "pick up the pen" needs no new look before the move starts. A check look can run during the move.

### 4.4 Expected accuracy (estimates)

- Place on the table: about 0.5–1 cm when the pointer hits the object's mask. A hit inside the 2.5 cm cube's mask is at most 1.25 cm from its middle. The final wrist look cuts this to about 0.5 cm.
- Pointer hit rate: about 83–87 % on general tests for the best models (section 1.1). The lab's own scenes are simpler (a plain table, few objects), so it can be higher. Small objects can make it lower. **Measure it.**
- So the vision part alone will not give 90 % per task. The re-look before the grasp, the wrist correction and the grasp check with a retry are needed to reach 80–90 %.

## 5. First measurement (one session, no robot moves)

1. Use the 122 picture pairs of 2026-12-08 (`logs/ai-tools/2026-12-08_133803/` and `_180511/` on the lab desktop). The colour patch gives the cube's place to about 0.5 cm in 71 of them (GOTCHAS, #692). That is the truth.
2. Ask each pointer for "the blue cube" on the stand picture and the wrist picture: Molmo3-4B (local), ER 2 (`low` and `medium`), Gemini 3.8 Flash, GPT-6 Luna, Claude Opus 5.5 and Sonnet 5.5, and Gemini 4 Live with a frame at its live resolution.
3. Record: found or not, the error in cm after the table map, the time, and wrong finds on the 51 pictures without a sure cube.
4. Add 20 new pictures with a pen, a cup and three identical Duplos for the hard cases (identity, direction, a stack).
5. Run it outside `src/`. The brain and the robots stay off.

## 6. Relation to ideas.md and earlier rounds

- The decided "look, then reach" with Gemini Robotics-ER (ideas.md, line 9) and round 2's `point_at` proposal (16-rethink) are the same pointer. This report adds Molmo3 as the local back end, two-camera height, and the object list. It does not replace them.
- ideas.md line 133 ("`table_point` with a height stays an idea"): section 2.3 step 2 is that idea, with two rays instead of a guessed height.
- ideas.md line 158 (MASt3R-SLAM and monocular depth for the Raspbot): MASt3R-SLAM is CC BY-NC-SA. For distance only, the floor homography (section 2.4) is simpler. I do not re-suggest the 3D view.
- ideas.md line 351 (the Kinect for hand depth): the Kinect's range does not fit the table at 30–60 cm. It can still fit the hand idea at 0.8 m or more.
- Not for now: MolmoAct2-SO100_101 (an Ai2 VLA with an SO-101 checkpoint on Hugging Face, 2026-05-04). It is a trained policy, so it belongs to round 3's VLA route, not here.

## Method

- **Searches (WebSearch):** pointing benchmark 2026 with ER 2, Molmo, Qwen3-VL, RefSpatial, PointArena (extended); Molmo 2 pointing and counting; ER 2 pointing compared with GPT and Claude (extended); Gemini 4, GPT-6 and Claude pointing on small objects (extended; no model-specific result); ER 2 model card pointing table; Claude pointing on natural images; Molmo2 4B latency on RTX; Ai2 Molmo 3 release (extended); monocular metric depth 2026 and DA3 speed (extended); Kinect 1414 range and near mode; RealSense D405 range and price; Quest 3 depth API accuracy; SAM 3, SAM 3.1, EdgeTAM speed (extended); ER 2 latency at minimal thinking (extended); zoom and crop for small objects.
- **Pages opened (verified):** arxiv.org/html/2608.25299 (PointRL), arxiv.org/html/2605.02881 (MolmoAct2, first 100,000 characters), arxiv.org/html/2603.28069 (MolmoPoint, first 100,000 characters); the Molmo3 technical report PDF from allenai.org/papers/molmo3 (text extracted with pypdf, pages 9–12 and greps); Hugging Face model cards `allenai/Molmo3-8B` and `allenai/Molmo3-4B` (raw README) and the Hugging Face API for Molmo model dates, downloads and licences; blog.google ER 2 post; deepmind.google Gemini Robotics 2 post; aistudio.google.com `docs/robotics-overview`, `docs/models/gemini-4-live`, `docs/media-resolution`, `docs/live-api/capabilities`; developers.openai.com `gpt-realtime-2.1` (no image details there); eesel.ai Gemini Robotics 2 summary (secondary).
- **GitHub (`gh api`):** stars, last push and licence for Depth-Anything-3, MoGe, ml-depth-pro, UniDepth, map-anything, Video-Depth-Anything, sam3, sam2, EfficientTAM, EdgeTAM, efficientsam3, Grounded-SAM-2, ultralytics, rf-detr; READMEs of nodarhub/orin-depth-benchmark, aryamandarda/tamserve and facebookresearch/sam3.
- **lab-os (origin/main, read only):** `docs/dev/GOTCHAS.md` (greps: detector, YOLOE, find_object, chair, cube, depth, Kinect, lens, wrist camera; read lines 40–75), `src/lab_os/tools/table_map.py`, `arm_camera.py`, `lens.py`, `find_object.py`, `colour_search.py` (headers and functions), `src/lab_os/plugins/raspbot/calibrate.py` (header), `config/models.yaml` (model names), `config/robots/so101.yaml` (grep), `docs/plan/ideas.md` (greps), `docs/plan/builder-vision.md` and `current-focus.md` (greps), MCP tool names (grep). Earlier rounds: round3 BRIEF, 21 and 22 (greps), round2 16-rethink and research/existing-work.md (greps).
- **Failed or missing:** arxiv PDF pages for 2608.25299 and 2605.02881 were too large (opened the HTML instead). The allenai.org report page came as a PDF only. No pointing number in text for ER 2, Gemini 4 Live, gpt-realtime-2.1, GPT-6 Luna or Claude Haiku. No measured RTX 5070 time for any model here. No pixel-error benchmark for objects of about 25 px. Not opened: Microsoft's Kinect docs, Intel's D405 page and Meta's depth docs (search summaries only). I watched no videos.
