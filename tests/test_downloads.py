"""Issue #771: the files that lab-os needs come by themselves, from one list. The files come from a
small server on this computer (`file_server`), never from the internet."""

import asyncio
import os
import time
from dataclasses import replace

import pytest
from test_hub_server import make_app

from lab_os import brain_setup, cli, config, downloads, quest_view
from lab_os.activity import ACTIVITY
from lab_os.ai import local_voice
from lab_os.downloads import LIMIT, Download, DownloadError


def entry(folder, *files, name="the test file") -> Download:
    return Download(name, folder, files, "uv run lab-os get-it")


def run(*entries) -> list[str]:
    said = []
    downloads.get_missing(said.append, lambda: list(entries))
    return said


def test_a_missing_file_comes_once(tmp_path, file_server):
    d = entry(tmp_path, file_server.file("a.bin", b"abc"), file_server.file("b.bin", b"de"))
    (tmp_path / "a.bin").write_bytes(b"abc")  # there already: only the other one comes
    said = run(d)
    assert said[0].startswith("Downloading the test file (") and said[1] == "The test file is ready"
    assert d.found() == tmp_path and (tmp_path / "b.bin").read_bytes() == b"de"
    assert run(d) == [] and file_server.asked == ["/b.bin"]


def test_a_wrong_checksum_keeps_nothing_and_the_next_entry_comes(tmp_path, file_server):
    bad = replace(file_server.file("a.bin", b"abc"), sha256="0" * 64)
    said = run(entry(tmp_path / "bad", bad), entry(tmp_path / "good", file_server.file("b", b"b")))
    assert "checksum" in said[1] and said[1].endswith("tries again at the next start")
    assert list((tmp_path / "bad").iterdir()) == []
    assert (tmp_path / "good" / "b").read_bytes() == b"b"


def test_a_part_of_a_file_is_never_used(tmp_path, file_server):
    file_server.short.add("/a.bin")
    file = replace(file_server.file("a.bin", b"abc"), sha256="")  # the length alone shows it
    with pytest.raises(DownloadError):
        entry(tmp_path, file).get()
    assert list(tmp_path.iterdir()) == []


def test_no_internet_is_one_sentence(tmp_path, file_server):
    file = replace(file_server.file("a.bin", b"abc"), url="http://127.0.0.1:9/a.bin")
    said = run(entry(tmp_path, file))
    assert len(said) == 2 and "did not download (no connection to 127.0.0.1)" in said[1]


def test_a_large_entry_or_one_with_no_checksum_waits_for_a_person(tmp_path, file_server):
    file = file_server.file("a.bin", b"abc")
    large = entry(tmp_path / "large", replace(file, size=LIMIT + 1))
    unchecked = entry(tmp_path / "unchecked", replace(file, sha256=""))
    said = run(large, unchecked)
    assert len(said) == 2 and all("Run: uv run lab-os get-it" in s for s in said)
    assert file_server.asked == []


def test_the_leftovers_of_an_old_download_go(tmp_path, file_server):
    old, new = tmp_path / "a.bin.1.part", tmp_path / "a.bin.2.part"
    old.write_bytes(b"a")
    new.write_bytes(b"a")  # another program downloads it now
    past = time.time() - downloads.OLD_PART_S - 60
    os.utime(old, (past, past))
    run(entry(tmp_path, file_server.file("a.bin", b"abc")))
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.bin", "a.bin.2.part"]


# ---------- the list ----------


def test_kokoro_is_on_the_list_when_models_yaml_speaks_with_it(tmp_path, monkeypatch):
    [kokoro] = local_voice.needed_downloads()
    assert kokoro.name == "the Kokoro voice" and kokoro.by_itself
    assert sum(f.size for f in kokoro.files) == 353_719_767
    path = tmp_path / "models.yaml"
    path.write_text(
        "voices:\n"
        "  main: {service: openai, base_url: http://x, hear: h, speak: s}\n"
        "  local: {service: local, speak: kokoro}\n"  # there, but no `speak_order:` names it
    )
    monkeypatch.setattr(config, "shared_path", lambda name: path)
    assert local_voice.needed_downloads() == []


def test_scrcpy_is_on_the_list_where_there_is_a_pinned_download(monkeypatch):
    monkeypatch.setattr(quest_view.platform, "system", lambda: "Linux")
    monkeypatch.setattr(quest_view.platform, "machine", lambda: "x86_64")
    [scrcpy] = quest_view.needed_downloads()
    assert scrcpy.by_itself
    monkeypatch.setattr(quest_view.platform, "machine", lambda: "riscv64")
    assert quest_view.needed_downloads() == []


def test_setup_and_serve_read_the_same_list(tmp_path, monkeypatch):
    here = Download("the test file", tmp_path, (), "")
    monkeypatch.setattr(downloads, "needed", lambda: [here])
    assert [line.part for line in brain_setup.check_downloads()] == ["The test file"]
    given = []
    real = cli.create_brain_app
    monkeypatch.setattr(
        cli, "create_brain_app", lambda *a, **kw: given.append(kw["downloads"]) or real(*a, **kw)
    )
    monkeypatch.setattr("asyncio.run", lambda coro: coro.close())
    cli.main(["serve", "--quiet", "--port", "8099"])
    assert given[0]() == [here]


# ---------- the brain ----------


async def activity(app, text: str) -> list[dict]:
    """The Activity list, when it has `text` (at most 5 s later)."""
    for _ in range(250):
        events = app[ACTIVITY].recent()
        if any(text in e["text"] for e in events):
            return events
        await asyncio.sleep(0.02)
    raise AssertionError(f"no {text!r} in {app[ACTIVITY].recent()}")


async def test_the_brain_answers_while_a_slow_download_runs(aiohttp_client, tmp_path, file_server):
    file_server.go.clear()
    d = entry(tmp_path, file_server.file("a.bin", b"abc"))
    app = make_app(downloads=lambda: [d])
    client = await aiohttp_client(app)
    await activity(app, "Downloading the test file")
    assert (await client.get("/api/status")).status == 200
    assert d.found() is None  # not there until all of it came
    file_server.go.set()
    events = await activity(app, "The test file is ready")
    assert events[0]["kind"] == "download" and d.found()


async def test_the_brain_starts_with_no_internet(aiohttp_client, tmp_path, file_server):
    file = replace(file_server.file("a.bin", b"abc"), url="http://127.0.0.1:9/a.bin")
    app = make_app(downloads=lambda: [entry(tmp_path, file)])
    client = await aiohttp_client(app)
    assert (await client.get("/api/status")).status == 200
    await activity(app, "did not download")


async def test_the_end_of_the_brain_does_not_wait(aiohttp_client, tmp_path, file_server):
    file_server.go.clear()
    app = make_app(downloads=lambda: [entry(tmp_path, file_server.file("a.bin", b"abc"))])
    client = await aiohttp_client(app)
    await activity(app, "Downloading the test file")
    await asyncio.wait_for(client.close(), 5)
