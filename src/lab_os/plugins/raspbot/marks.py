"""The scale under a picture that the AI gets from the Raspbot's camera (issue #658): the degrees to
the left and right of the car's front, and the front distance. It is below the picture, so it hides
nothing, and a place in the picture keeps its pixels."""

import io
import math

from PIL import Image, ImageDraw, ImageFont

from lab_os.plugins.raspbot.trip import side

STEP_DEG = 10
MIN_WIDTH = 200  # a smaller picture has no room for the words
DARK, LIGHT = (20, 20, 20), (255, 255, 255)


def scale_px(deg: float, width: int, focal: float, pan: float, tilt: float) -> float | None:
    """Where a direction from the car's front is on the picture's middle row (pixels from the left),
    or None when the picture does not have it. The opposite of `sight.direction_deg`."""
    from_middle = math.radians(deg + pan)
    if abs(from_middle) > math.radians(80):
        return None
    x = width * (0.5 + focal * math.tan(from_middle) * math.cos(math.radians(tilt)))
    return x if 0 <= x < width else None


def looks_words(looks: tuple[float, float]) -> str:
    """Where the camera looks from the car's front: "30° left and 10° up", or "ahead"."""
    pan, tilt = looks
    words = side(-pan) if round(pan) else "ahead"
    if round(tilt):
        words += f" and {abs(tilt):.0f}° {'up' if tilt > 0 else 'down'}"
    return words


def mark(jpeg: bytes, focal: float, looks: tuple[float, float], distance_mm: int | None) -> bytes:
    """The picture with the scale under it. `looks`: where the camera looks (left and up positive).
    A picture that can't be read stays as it is."""
    try:
        img = Image.open(io.BytesIO(jpeg)).convert("RGB")
    except (OSError, ValueError):
        return jpeg
    w, h = img.size
    if w < MIN_WIDTH:
        return jpeg
    size = max(10, round(14 * w / 640))
    out = Image.new("RGB", (w, h + 3 * size + size // 2), DARK)
    out.paste(img)
    d = ImageDraw.Draw(out)
    font = ImageFont.load_default(size=size)
    for deg in range(-180, 181, STEP_DEG):
        x = scale_px(deg, w, focal, *looks)
        if x is None:
            continue
        d.line([(x, h - size // 2), (x, h + size // 3)], fill=LIGHT, width=max(1, w // 320))
        text = side(deg)
        half = d.textlength(text, font=font) / 2
        if half <= x <= w - half:
            d.text((x - half, h + size // 3), text, fill=LIGHT, font=font)
    front = "no reading" if distance_mm is None else f"{distance_mm / 10:.0f} cm"
    words = f"Front sensor (it misses thin legs): {front}. The camera looks {looks_words(looks)}."
    d.text((size // 2, h + 2 * size), words, fill=LIGHT, font=font)
    buffer = io.BytesIO()
    out.save(buffer, "JPEG", quality=85)
    return buffer.getvalue()
