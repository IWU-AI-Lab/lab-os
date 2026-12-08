"""OmniVLA-edge, a small driving model (issue #661): a goal in words and the camera's last pictures
in, a path out. The results and the recommendation: docs/dev/driving-model.md.

Run it through the scripts next to it, never in lab-os's own .venv: each one has its own
environment (`uv run --script ...`). The first run downloads the model (about 770 MB) to
~/.cache/lab-os/driving-model."""

import hashlib
import math
import os
import types
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import clip
import torch
from PIL import Image
from torchvision.transforms import functional as tf

CACHE = Path(os.environ.get("LAB_OS_DRIVING_MODEL") or Path.home() / ".cache/lab-os/driving-model")
FILES = {  # name: (address, SHA-256)
    "model_omnivla_edge.py": (
        "https://raw.githubusercontent.com/NHirose/OmniVLA/"
        "5182600cb4a9ee07684e17cdd2a6cbafc56b8a68/inference/model_omnivla_edge.py",
        "9f3da6355af4bd23f065eeeaad905546c500575cfde9d91a8fc984dd1a69741a",
    ),
    "omnivla-edge.pth": (
        "https://huggingface.co/NHirose/omnivla-edge/resolve/"
        "b1361b7e24f101edea795a98b00a826b61a97394/omnivla-edge.pth",
        "f93b056f124380899fce3e087a5c2b41ce4d8c07e211daad52b6ebf02e80d04d",
    ),
}
CONTEXT = 6  # the newest picture and the 5 before it, about 1/3 s apart
POINT_M = 0.1  # one unit of the path, the model's own spacing
WORDS_ONLY = 7  # the model's number for "the goal is in words"
MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]


@dataclass(frozen=True)
class DrivePath:
    """8 points in metres, (ahead, left), about 1/3 s apart at the model's own speed."""

    points: tuple[tuple[float, float], ...]

    @property
    def length_m(self) -> float:
        return math.hypot(*self.points[-1])

    @property
    def right_deg(self) -> float:
        """The direction of the path's end from the car's front; positive is right."""
        ahead, left = self.points[-1]
        return -math.degrees(math.atan2(left, ahead))


def fetch(name: str) -> Path:
    """The file in the cache, downloaded and checked the first time."""
    url, sha = FILES[name]
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        urllib.request.urlretrieve(url, part)
        if hashlib.sha256(part.read_bytes()).hexdigest() != sha:
            raise RuntimeError(f"{url}: not the file that was tested")
        part.rename(path)
    return path


def _network(device: torch.device) -> torch.nn.Module:
    source = fetch("model_omnivla_edge.py")
    # its code runs only on a GPU: get_device() is -1 on the CPU
    code = source.read_text().replace(".get_device()", ".device")
    module = types.ModuleType("model_omnivla_edge")
    exec(compile(code, str(source), "exec"), module.__dict__)
    net = module.OmniVLA_edge(
        context_size=CONTEXT - 1,
        len_traj_pred=8,
        learn_angle=True,
        obs_encoder="efficientnet-b0",
        obs_encoding_size=1024,
        late_fusion=False,
        mha_num_attention_heads=4,
        mha_num_attention_layers=4,
        mha_ff_dim_factor=4,
    )
    weights = torch.load(fetch("omnivla-edge.pth"), map_location="cpu", weights_only=True)
    net.load_state_dict(weights)
    return net.to(device).eval()


class DrivingModel:
    """`goal(words)` once for a goal, then `path(pictures)` for each step."""

    def __init__(self, device: str = "") -> None:
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.net = _network(self.device)
        self._text, _ = clip.load("ViT-B/32", device="cpu", download_root=str(CACHE))
        self._text.float().eval()
        self._goal: torch.Tensor | None = None

    @torch.inference_mode()
    def goal(self, words: str) -> None:
        tokens = clip.tokenize(words, truncate=True)
        self._goal = self._text.encode_text(tokens).to(self.device)

    def _tensor(self, picture: Image.Image, size: int) -> torch.Tensor:
        small = picture.convert("RGB").resize((size, size))
        return tf.normalize(tf.to_tensor(small), MEAN, STD).unsqueeze(0).to(self.device)

    @torch.inference_mode()
    def path(self, pictures: list[Image.Image]) -> DrivePath:
        """`pictures`: the oldest first. With fewer than CONTEXT, the oldest one counts again."""
        if self._goal is None:
            raise RuntimeError("give the goal first")
        last = pictures[-CONTEXT:]
        last = [last[0]] * (CONTEXT - len(last)) + last
        seen = [self._tensor(p, 96) for p in last]
        black = tf.normalize(torch.zeros(1, 3, 96, 96), MEAN, STD).to(self.device)
        out, _, _ = self.net(
            torch.cat(seen, dim=1),
            torch.zeros(1, 4, device=self.device),  # no goal position
            torch.cat((black, black, seen[-1]), dim=1),  # no map
            black,  # no goal picture
            torch.tensor([WORDS_ONLY], device=self.device),
            self._goal,
            self._tensor(last[-1], 224),
        )
        points = (out[0, :, :2] * POINT_M).cpu().tolist()
        return DrivePath(tuple((ahead, left) for ahead, left in points))
