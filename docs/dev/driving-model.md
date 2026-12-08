# A small driving model for the Raspbot: OmniVLA-edge (issue #661)

Tested on 2026-12-08 on the lab desktop. The car did not move.

## Recommendation: do not use it, on the brain or on the car
- **The paths are not useful.** The model drives almost straight ahead, whatever the goal is. It went to the correct side about as often as chance.
- **It is fast**, but this does not help while the paths are wrong.
- **Keep `raspbot_drive_to`** (issue #658). In the same pictures, its object detector found most of the objects that it has a word for.
- **An 8 GB Pi 5 would probably not help.** The model used 1.7 GB of memory at most on the lab desktop. The 8 GB Pi 5 has the same processor as the 4 GB one, so it is not faster. The measurement on the car's Pi is not done: raspbot1 was off (lab step RB.44).

There is no script that drives the car. The issue asks for one only if the paths are useful.

## The test
**The pictures.** The pictures and the recording in `recordings/raspbot/` show a desk, screens and people from near, with no floor to drive on. So the test used pictures of a robot that drives in a hall, with the camera near the floor. They are the sets `freiburg2_pioneer_360` and `freiburg2_pioneer_slam` of the [TUM RGB-D dataset](https://cvg.cit.tum.de/data/datasets/rgbd-dataset) (CC BY 4.0). That camera sees about 63° from left to right. lab-os takes 60° for the car's camera.

**The goals.** 13 pictures with 24 goals ("chair", "door", "fire extinguisher", …), each also mirrored: 48 paths. The object's direction comes from its place in the picture, by eye. A path is right when its end is at most 15° from the object's direction. If the object is more than 8° from the front, the path must also go to its side.

| What | Result |
|---|---|
| Right paths | 22 of 48 |
| To the correct side (objects more than 8° from the front) | 21 of 40 (chance: 20) |
| Median error of the direction | 13° (a path that is always straight: 16°) |
| Length of each path | about 1 m, also when the object is near |

Most right paths go to objects near the front, where an almost straight path is enough. For the 8 goals at 20° or more, no path was right (0 of 16).

**Is the test fair?**
- For the authors' own example (the blue trash bin), the model gives the same path as their picture: about 11° to the right. Mirrored, it goes 13° to the left. So the model is set up correctly, and it can work in a place like those it learned from.
- With the 5 pictures before each picture, as a driving robot gives them, 24 of 40 paths went to the correct side.
- 24 combinations of words ("go to the …", "move toward the …") and changed pictures (black borders, a square part, more contrast) gave 20 to 27 of 40. The median turn of the path was 2° to 4° in each one.
- The pictures are not from raspbot1, and the hall is not the lab. New training with the car's own pictures could help, but that is a project of its own.

**lab-os's object detector, the same 24 goals:** it has a word for 15 of them. It found 11 of these, each at most 5° from the direction by eye. It did not find the 3 desks and 1 door. It has no word for the other 9 (fire extinguisher, blue pole). `config/labels.yaml` can get more words.

## The time for one answer
| Where | One picture |
|---|---|
| The lab desktop's GPU (RTX 5070) | about 18 ms |
| The lab desktop's processor, 4 threads | about 50 ms |
| lab-os's object detector, on the desktop's processor | about 70 ms |
| The car's Raspberry Pi 5 | not measured (lab step RB.44) |

## Run it again
Each script makes its own environment with uv, outside lab-os's `.venv`. The model goes to `~/.cache/lab-os/driving-model` (about 0.8 GB). You can delete that folder. Do not use the GPU while a training runs (`nvidia-smi` shows it): add `--device cpu`.

```bash
# the 48 paths (the file says which two sets to download)
uv run --script scripts/driving_model/try_pictures.py ~/tum
# with the 5 pictures before each one
uv run --script scripts/driving_model/try_pictures.py ~/tum --moving
# this computer's processor: seconds for each picture, memory, temperature
uv run --script scripts/driving_model/measure.py
# the same on the car's Pi
./scripts/driving_model/measure_on_pi.sh
```

`measure_on_pi.sh` moves nothing. It stops if raspbot1 has less than 3 GB of free storage (issue #660 made enough space). It puts everything (uv, Python, PyTorch, the model) in one new folder on the Pi, and deletes that folder at the end. It was tested with a folder on the lab desktop in place of the Pi, not on a Pi.

## Not tested
**NoMaD** (https://github.com/robodhruv/visualnav-transformer) takes no goal in words. It explores, or drives to a goal picture. An AI task can already wander (issue #658).
