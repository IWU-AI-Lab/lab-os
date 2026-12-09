"""`lab-os arm-cameras ARM` (issue #691): measure the lens and the place of an arm's stand and wrist
cameras with the printed ChArUco sheet, guided: it says what to do and takes the pictures by itself.

READ-ONLY for the arm: the motors stay off, and the builder moves it by hand. Three parts:
1. The sheet lies flat in front of the arm. The wrist camera looks at it from about 20 places.
2. The sheet stays there. The stand camera takes one picture of it: so both cameras know one place.
3. The sheet on a book, held everywhere in the stand camera's picture: its lens.

The pictures stay in a folder, and `--pictures FOLDER` calculates from them again, with no arm:
`wrist/*.jpg` with `wrist/joints.jsonl` (one line for each picture: the joints before and after it,
as `/api/arm` gives them), `stand-sheet-on-table.jpg` and `stand/*.jpg`. In `joints.jsonl`, only the
pictures with `held` true count: else the brain's numbers are the angles the motors were told, not
the ones they have (docs/dev/GOTCHAS.md, 2026-12-08).
"""

import json
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import numpy as np

from lab_os import config
from lab_os.kinematics import on_table
from lab_os.tools import arm_camera, lens, table_map
from lab_os.tools.arm_camera import WRIST_JOINTS, ArmCamera, Sheet, Shot
from lab_os.tools.lens import MIN_VIEW_CORNERS, NoFit

WRIST_PICTURES, STAND_PICTURES = 20, 40
STILL_DEG = 0.3  # the joints before and after a picture: the arm stood still
SAME_POSE_DEG = 1.0  # the same place again: the later picture counts (the arm had settled)
NEW_POSE_DEG = 5.0  # the guided command waits until the arm is this far from each earlier place
NEW_PLACE_PX = 40.0  # and until the sheet is this far from each earlier place in the picture
TABLE_PICTURE = "stand-sheet-on-table.jpg"
FLAT_BEND_CM = np.array([0.03, 0.03, 0.03])  # the sheet on the table is flat
ROWS, COLUMNS = ("top", "middle", "bottom"), ("left", "middle", "right")


def _turned(a: dict, b: dict) -> float:
    return max(abs(a[j] - b[j]) for j in WRIST_JOINTS)


def _size(image: np.ndarray) -> tuple[int, int]:
    return int(image.shape[1]), int(image.shape[0])


def read_wrist(folder: Path, square_mm: float) -> tuple[list[Shot], list, tuple[int, int]]:
    """The wrist pictures: the ones for the camera's place (still, the joints measured, each place
    once), every one with the sheet in it for the lens, and their size."""
    import cv2

    shots: list[Shot] = []
    views, size = [], (0, 0)
    for line in (folder / "joints.jsonl").read_text().splitlines():
        row = json.loads(line)
        image = cv2.imread(str(folder / row["picture"]), cv2.IMREAD_GRAYSCALE)
        if image is None:
            continue
        size = _size(image)
        px, ids = table_map.find_corners(image, square_mm)
        views.append((px, ids))
        before, after = row["before"], row["after"]
        if len(ids) < table_map.MIN_CORNERS or not (before.get("held") and after.get("held")):
            continue
        a, b = before["joints"], after["joints"]
        if _turned(a, b) > STILL_DEG:
            continue
        shot = Shot({j: (a[j] + b[j]) / 2 for j in a}, px, ids)
        if shots and _turned(shots[-1].joints, shot.joints) < SAME_POSE_DEG:
            shots.pop()
        shots.append(shot)
    return shots, lens.pick_views(views), size


def read_stand(folder: Path, square_mm: float) -> tuple[list, tuple[int, int]]:
    import cv2

    views, size = [], (0, 0)
    for file in sorted(folder.glob("*.jpg")):
        image = cv2.imread(str(file), cv2.IMREAD_GRAYSCALE)
        if image is not None:
            size = _size(image)
            views.append(table_map.find_corners(image, square_mm))
    return lens.pick_views(views), size


def measure(
    folder: Path, arm: str, kin, square_mm: float = table_map.SQUARE_MM, say: Callable = print
) -> tuple[ArmCamera, ArmCamera, Sheet]:
    """The two cameras (wrist, stand) and the sheet's place, from a folder of pictures."""
    import cv2

    corners = table_map.corners_cm(square_mm)
    wrist_name, stand_name = f"{arm}-cam-wrist", f"{arm}-cam-stand"
    say("Calculating. This takes up to a minute.")
    shots, views, size = read_wrist(folder / "wrist", square_mm)
    wrist_lens = lens.fit(views, corners, size, FLAT_BEND_CM)
    say(_about_lens(wrist_name, wrist_lens, len(views)))
    wrist, sheet = arm_camera.fit_wrist(
        wrist_name, arm, wrist_lens.lens, kin, shots, corners, wrist_lens.error_px
    )
    say(
        f"{wrist_name}: {wrist.pictures} places of the arm. A point on the sheet comes out "
        f"{wrist.error_mm:g} mm from its place on average."
    )
    say(
        f"The sheet's 'Board origin' corner is at x {sheet.x_cm:.1f}, y {sheet.y_cm:.1f} cm from "
        f"the middle of the arm's base, and the sheet is turned by {sheet.turn_deg:.1f} degrees."
    )
    views, size = read_stand(folder / "stand", square_mm)
    stand_lens = lens.fit(views, corners, size)
    say(_about_lens(stand_name, stand_lens, len(views)))
    image = cv2.imread(str(folder / TABLE_PICTURE), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise NoFit(f"can't read {folder / TABLE_PICTURE}")
    px, ids = table_map.find_corners(image, square_mm)
    table_map.check_corners(len(ids))
    stand = arm_camera.fit_fixed(
        stand_name,
        arm,
        stand_lens.lens,
        px,
        ids,
        sheet,
        corners,
        stand_lens.poses,
        stand_lens.error_px,
    )
    say(
        f"{stand_name}: {len(ids)} of the sheet's 24 corners on the table. They come out "
        f"{stand.error_mm:g} mm from their places on average."
    )
    return wrist, stand, sheet


def _about_lens(camera: str, f: lens.LensFit, pictures: int) -> str:
    each = ", ".join(f"{m} {e:.2f}" for m, e in f.errors_px.items())
    return (
        f"{camera}: the lens from {pictures} pictures. Its {f.lens.model} model fits best, with an "
        f"error of {f.error_px:.2f} pixels ({each})."
    )


def locate_again(
    cam: ArmCamera, frame: np.ndarray, origin_cm: tuple[float, float], square_mm: float
) -> ArmCamera:
    """`lab-os table-map` for a camera with a measured lens: its place from one new picture of the
    sheet, which points straight away from the arm with its corner at `origin_cm`."""
    if not cam.lens.fits(*_size(frame)):
        raise table_map.BoardNotFound("the picture has another shape than the measured lens's")
    px, ids = table_map.find_corners(frame, square_mm)
    table_map.check_corners(len(ids))
    px = px * cam.lens.width_px / frame.shape[1]
    sheet, corners = Sheet(*origin_cm, 0.0), table_map.corners_cm(square_mm)
    return arm_camera.fit_fixed(
        cam.camera, cam.arm, cam.lens, px, ids, sheet, corners, lens_error_px=cam.lens_error_px
    )


# ---------- the guided part ----------


def _parts_seen(views: list, size: tuple[int, int]) -> list[str]:
    """The parts of the picture (of 9) with corners from fewer than two pictures."""
    count = np.zeros((3, 3), dtype=int)
    for px, _ in views:
        at = np.clip((px / size * 3).astype(int), 0, 2)
        for column, row in {tuple(p) for p in at}:
            count[row, column] += 1
    return [
        "the middle" if r == c == 1 else f"{ROWS[r]} {COLUMNS[c]}"
        for r in range(3)
        for c in range(3)
        if count[r, c] < 2
    ]


def take_pictures(
    folder: Path,
    arm: str,
    joints: Callable[[], dict[str, float]],
    picture: Callable[[str], bytes],
    square_mm: float,
    ask: Callable[[str], str] = input,
    say: Callable = print,
    wait: Callable[[float], None] = time.sleep,
) -> None:
    """Ask for each step and take the pictures (Ctrl+C ends it). `joints`: the measured angles;
    `picture(camera)`: its newest JPEG."""
    import cv2

    def look(camera: str) -> tuple[bytes, np.ndarray, np.ndarray, tuple[int, int]]:
        jpeg = picture(camera)
        image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_GRAYSCALE)
        return jpeg, *table_map.find_corners(image, square_mm), _size(image)

    for part in ("wrist", "stand"):
        (folder / part).mkdir(parents=True, exist_ok=True)

    say(
        "\nPart 1 of 3: the wrist camera. The arm's motors are off. Nothing moves by itself.\n"
        "- Put the sheet flat on the table in front of the arm, with its long edge pointing away "
        "from the arm. Tape it. Do not move it until part 2 is done.\n"
        "- Move the arm by hand, so that the wrist camera looks down at the sheet from 15 to 25 "
        "cm. Hold it still for 2 seconds. Then move it to another place, and turn the wrist too.\n"
        "- Also move the sheet's pattern to the edges of the wrist camera's picture."
    )
    ask("Hold the arm. Press Enter to start: ")
    kept: list[dict] = []
    while len(kept) < WRIST_PICTURES:
        before = joints()
        jpeg, _, ids, _ = look(f"{arm}-cam-wrist")
        after = joints()
        if _turned(before, after) > STILL_DEG:
            say("  The arm moves. Hold it still.")
        elif kept and min(_turned(k, after) for k in kept) < NEW_POSE_DEG:
            say("  Good. Move the arm to another place.")
        elif len(ids) < MIN_VIEW_CORNERS:
            say(f"  The camera sees {len(ids)} corners. It needs {MIN_VIEW_CORNERS}.")
        else:
            kept.append(after)
            name = f"{len(kept):02d}-{len(ids):02d}.jpg"
            (folder / "wrist" / name).write_bytes(jpeg)
            row = {"picture": name}
            row |= {"before": {"joints": before, "held": True}}
            row |= {"after": {"joints": after, "held": True}}
            with (folder / "wrist" / "joints.jsonl").open("a") as f:
                f.write(json.dumps(row) + "\n")
            say(f"Picture {len(kept)} of {WRIST_PICTURES} is good ({len(ids)} corners).")
        wait(1.0)

    say(
        "\nPart 2 of 3: the stand camera sees the same sheet.\n"
        "- Do not move the sheet. Move the arm by hand off the sheet, to the side."
    )
    while True:
        ask("Press Enter when the stand camera can see the whole sheet: ")
        jpeg, _, ids, _ = look(f"{arm}-cam-stand")
        say(f"The stand camera sees {len(ids)} of the sheet's 24 corners.")
        if len(ids) >= MIN_VIEW_CORNERS:
            (folder / TABLE_PICTURE).write_bytes(jpeg)
            break

    say(
        "\nPart 3 of 3: the stand camera's lens.\n"
        "- Take the sheet, and tape it flat on a stiff book.\n"
        "- Hold it at many places in the stand camera's picture, also at its edges and corners. "
        "Lay it flat on the table at some places, and tilt it at the others. Hold it still each "
        "time."
    )
    ask("Press Enter to start: ")
    views: list[tuple[np.ndarray, np.ndarray]] = []
    while len(views) < STAND_PICTURES:
        _, px, ids, _ = look(f"{arm}-cam-stand")
        wait(0.3)
        jpeg, px2, ids2, size = look(f"{arm}-cam-stand")
        if len(ids2) < MIN_VIEW_CORNERS:
            say(f"  The camera sees {len(ids2)} corners. It needs {MIN_VIEW_CORNERS}.")
        elif len(ids) != len(ids2) or np.abs(px - px2).max() > 1.0:
            say("  The sheet moves. Hold it still.")
        elif any(np.linalg.norm(p.mean(0) - px2.mean(0)) < NEW_PLACE_PX for p, _ in views):
            say("  Good. Move the sheet to another place.")
        else:
            views.append((px2, ids2))
            (folder / "stand" / f"{len(views):02d}-{len(ids2):02d}.jpg").write_bytes(jpeg)
            missing = _parts_seen(views, size)
            say(
                f"Picture {len(views)} of {STAND_PICTURES} is good ({len(ids2)} corners)."
                + (f" Still missing: {', '.join(missing)}." if missing else "")
            )
        wait(0.7)


def run(
    arm: str,
    pictures: str | None = None,
    square_mm: float = table_map.SQUARE_MM,
    ask: Callable[[str], str] = input,
) -> int:
    """The command. 0 = measured and saved."""
    import cv2

    from lab_os import devices
    from lab_os.camera_feed import FEEDS, CameraError
    from lab_os.robots.profiles import profile_for

    device = devices.load_registry().devices.get(arm)
    if device is None or device.kind != "so101":
        print(f"{arm} is not an SO-101 arm in devices.yaml.")
        return 1
    if device.borrowed:
        print(f"{arm} belongs to the training set: this command does not use its cameras.")
        return 1
    if pictures:
        folder = Path(pictures).expanduser()
        if not (folder / "wrist" / "joints.jsonl").exists():
            print(f"{folder} has no wrist/joints.jsonl.")
            return 1
    else:
        from lab_os.plugins.so101.driver import SO101Arm

        folder = config.logs_dir() / "arm-cameras" / datetime.now().strftime("%Y-%m-%d_%H%M%S")
        real = SO101Arm(name=arm)  # allow_motion False: nothing is written to the motors
        try:
            real.connect()
        except (devices.PortNotAllowed, LookupError, RuntimeError, ImportError) as e:
            print(f"Not opening {arm}: {e}\nIf the brain runs, stop it first.")
            return 1
        try:
            print(f"{arm} is open, read only. If the arm is stiff, press Ctrl+C.")
            take_pictures(folder, arm, real.read_measured, FEEDS.jpeg, square_mm, ask)
        except KeyboardInterrupt:
            print(f"\nStopped. Nothing is saved as a measurement. The pictures are in {folder}.")
            return 1
        except (CameraError, ConnectionError) as e:
            print(f"Stopped: {e}. The pictures are in {folder}.")
            return 1
        finally:
            real.close()
            FEEDS.close_all()
    kin = on_table(profile_for("so101").make_kinematics(), devices.table_z_cm(arm))
    try:
        wrist, stand, _ = measure(folder, arm, kin, square_mm)
    except (NoFit, table_map.BoardNotFound) as e:
        print(f"Not saved: {e}.")
        return 1
    if max(wrist.error_mm, stand.error_mm) > 15:
        print("Not saved: the errors are too large. Did the sheet move? Take the pictures again.")
        return 1
    for c in (wrist, stand):
        print(f"Saved {arm_camera.save(c)}.")
    m = stand.map()
    preview = config.logs_dir() / "table-maps" / f"{stand.camera}.jpg"
    preview.parent.mkdir(parents=True, exist_ok=True)
    _, jpeg = cv2.imencode(".jpg", cv2.imread(str(folder / TABLE_PICTURE)))
    preview.write_bytes(table_map.draw_grid(m.corrected(jpeg.tobytes()), m))
    print(f"Look at {preview}: the table's edges and the grid's lines must be straight.")
    print("The brain uses the new measurement from its next picture.")
    return 0
