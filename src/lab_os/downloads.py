"""The files that lab-os downloads by itself: one list for `lab-os serve` and `lab-os setup`
(issue #771). Python packages are not here: `uv run` installs them.

To add a file: make a `Download` in the feature's own module, and return it from a function in
`needed()`. Give each `File` its size and its SHA-256. No other download code is necessary.

The brain downloads the missing ones in a thread of its own (`start`), one after the other. Only a
file with the correct SHA-256 is kept, and a download has a temporary name until it is complete, so
nothing uses a part of a file. An entry of more than `LIMIT` bytes, or with a file that has no
SHA-256, is not downloaded by itself: the start gives its command."""

import hashlib
import http.client
import logging
import os
import shutil
import tarfile
import threading
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

log = logging.getLogger(__name__)

LIMIT = 500_000_000  # bytes: a larger entry needs a person's command
TIMEOUT_S = 60  # no data for this long: the download failed
CHUNK = 1 << 20
OLD_PART_S = 3600  # a temporary file that nobody wrote to for this long is a leftover


class DownloadError(RuntimeError):
    """Why a download failed: a few words, for the middle of a sentence."""


class Stopped(DownloadError):
    """The brain ends."""


@dataclass(frozen=True)
class File:
    name: str  # its name in the folder
    url: str
    size: int = 0  # bytes (0: not known)
    sha256: str = ""  # "": not known, so only a person's command downloads it
    unpack: bool = False  # a .zip or .tar.*: unpacked in the folder, and not kept


@dataclass(frozen=True)
class Download:
    """One entry of the list: a thing with one or more files."""

    name: str  # for people, in the middle of a sentence: "the Kokoro voice"
    folder: Path
    files: tuple[File, ...]
    command: str  # downloads it by hand
    where: Callable[[], Path | None] | None = None  # the thing when it is there (else: the files)

    @property
    def title(self) -> str:
        return self.name[:1].upper() + self.name[1:]

    @property
    def by_itself(self) -> bool:
        """lab-os may download it without a person's command."""
        return sum(f.size for f in self.files) <= LIMIT and all(
            f.sha256 and f.size for f in self.files
        )

    def missing(self) -> list[File]:
        return [f for f in self.files if f.unpack or not (self.folder / f.name).is_file()]

    def found(self) -> Path | None:
        """Where it is on this computer, or None."""
        if self.where:
            return self.where()
        return None if self.missing() else self.folder

    def size(self) -> str:
        """What there is to download, for people: "350 MB"."""
        mb = sum(f.size for f in self.missing()) / 1e6
        return f"{float(f'{mb:.2g}'):g} MB" if mb else "size not known"

    def get(self, stop: threading.Event | None = None) -> list[str]:
        """Download the missing files; returns their names. Raises DownloadError."""
        got = []
        for file in self.missing():
            fetch(file, self.folder, stop)
            got.append(file.name)
        if self.found() is None:
            raise DownloadError("the files came, but they do not hold what lab-os needs")
        return got


def needed() -> list[Download]:
    """The list: what this computer needs with its configuration, there already or not."""
    from lab_os import quest_view
    from lab_os.ai import local_voice

    out = []
    for entries in (local_voice.needed_downloads, quest_view.needed_downloads):
        try:
            out += entries()
        except Exception as e:  # noqa: BLE001 (a broken models.yaml: the other entries go on)
            log.warning("the list of downloads: %s failed: %s", entries.__module__, e)
    return out


def fetch(file: File, folder: Path, stop: threading.Event | None = None) -> None:
    """Download `file` into `folder`, check it, then give it its name (or unpack it)."""
    host = urlparse(file.url).hostname or file.url
    # one name for each process: `lab-os setup` can run while the brain downloads the same file
    part = folder / f"{file.name}.{os.getpid()}.part"
    unpacked = folder / f"{file.name}.{os.getpid()}.unpacked.part"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        digest, size = hashlib.sha256(), 0
        with urllib.request.urlopen(file.url, timeout=TIMEOUT_S) as r, part.open("wb") as out:
            length = r.headers.get("Content-Length")
            while chunk := r.read(CHUNK):
                if stop is not None and stop.is_set():
                    raise Stopped("lab-os stopped")
                digest.update(chunk)
                out.write(chunk)
                size += len(chunk)
        if length and size != int(length):
            raise DownloadError(f"only a part of {file.name} came")
        if file.sha256 and digest.hexdigest() != file.sha256:
            raise DownloadError(f"{file.name} doesn't match its checksum, so it is not kept")
        if file.unpack:
            _unpack(part, unpacked, folder, file.name.endswith(".zip"))
        else:
            part.replace(folder / file.name)
    except urllib.error.HTTPError as e:
        raise DownloadError(f"{host} answered HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
        raise DownloadError(f"no connection to {host}") from e
    except (OSError, tarfile.TarError, zipfile.BadZipFile) as e:
        raise DownloadError(f"{file.name}: {e}") from e
    finally:
        _delete(part)
        _delete(unpacked)


def _unpack(archive: Path, temporary: Path, folder: Path, is_zip: bool) -> None:
    """Unpack in a temporary folder, then move what is in it: `folder` never has a half."""
    _delete(temporary)
    if is_zip:
        with zipfile.ZipFile(archive) as z:
            z.extractall(temporary)
    else:
        with tarfile.open(archive) as t:
            t.extractall(temporary, filter="data")
    for item in list(temporary.iterdir()):
        _delete(folder / item.name)
        item.replace(folder / item.name)


def _delete(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        try:
            path.unlink(missing_ok=True)
        except OSError as e:
            log.info("%s stays: %s", path, e)


def _delete_old_parts(folder: Path) -> None:
    """The temporary files of a brain that ended in the middle of a download."""
    for part in folder.glob("*.part"):
        try:
            old = time.time() - part.stat().st_mtime > OLD_PART_S
        except OSError:
            continue  # another program finished it now
        if old:
            _delete(part)


def get_missing(
    say: Callable[[str], None],
    entries: Callable[[], list[Download]] = needed,
    stop: threading.Event | None = None,
) -> None:
    """Download what is missing, one after the other; `say` gets each sentence for people. A
    download that fails is one sentence, and the next start tries again."""

    def tell(text: str, level: int = logging.INFO) -> None:
        log.log(level, "%s", text)
        say(text)

    for d in entries():
        if stop is not None and stop.is_set():
            return
        try:
            _delete_old_parts(d.folder)
            if d.found():
                continue
            if not d.by_itself:
                tell(f"{d.title} is missing ({d.size()}). Run: {d.command}", logging.WARNING)
                continue
            tell(f"Downloading {d.name} ({d.size()})")
            d.get(stop)
            tell(f"{d.title} is ready")
        except Stopped:
            return
        except Exception as e:  # noqa: BLE001 (nothing here may stop the next entry)
            if not isinstance(e, DownloadError):
                log.exception("the download of %s failed", d.name)
            tell(
                f"{d.title} did not download ({e}); lab-os tries again at the next start",
                logging.WARNING,
            )


def start(
    say: Callable[[str], None], entries: Callable[[], list[Download]] = needed
) -> threading.Event:
    """`get_missing` in a thread of its own. Set the event that it returns to stop it: the end of
    the brain does not wait for the thread (a daemon)."""
    stop = threading.Event()
    threading.Thread(
        target=get_missing, args=(say, entries, stop), name="downloads", daemon=True
    ).start()
    return stop
