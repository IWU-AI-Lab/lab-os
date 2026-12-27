"""Issue #630: the program on the Raspbot accepts only a device with a key (the brain)."""

import asyncio
import contextlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading

import pytest
from test_raspbot import ONBOARD, _free_port, _keys, onboard

from lab_os import config
from lab_os.devices import Device, Registry
from lab_os.plugins.raspbot import driver as raspbot
from lab_os.plugins.raspbot import programs as rp
from lab_os.plugins.raspbot.driver import DEPLOY_AGAIN, KEY_NAME, RaspbotDesk, TcpRaspbot


async def _until(check, seconds: float = 5.0) -> None:
    async with asyncio.timeout(seconds):
        while not check():
            await asyncio.sleep(0.02)


@contextlib.contextmanager
def _program(keys):
    """The program on the Raspbot with the fake board: (module, board, port)."""
    mod, port = onboard(), _free_port()
    board = mod.FakeBoard()
    server = mod.CommandServer(("127.0.0.1", port), mod.Car(board, watchdog_s=60), 0, keys)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield mod, board, port
    finally:
        server.shutdown()
        server.server_close()


@contextlib.asynccontextmanager
async def _brain(port: int, key: str):
    bot = TcpRaspbot("raspbot1", "127.0.0.1", port, key)
    task = asyncio.create_task(bot.run())
    try:
        yield bot
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def _first_answer(port: int, first: bytes) -> bytes:
    """Everything the program answers to a connection that sends `first` and a drive command."""
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall(first)
        s.shutdown(socket.SHUT_WR)
        out = b""
        with contextlib.suppress(ConnectionError):
            while part := s.recv(1024):
                out += part
        return out


async def test_no_key_or_a_wrong_key_never_reaches_the_car(tmp_path, caplog):
    drive = b'{"drive": [1, 1]}\n'
    with _program(_keys(tmp_path)) as (_, board, port), caplog.at_level("INFO"):
        async with _brain(port, "right-key") as bot:
            await _until(lambda: bot.connected)
            await bot.drive((0.5, 0.5, 0.5, 0.5))
            await _until(lambda: board.speeds[3])
            for first in (
                drive,  # a program that knows the commands, but no key
                b'{"key": "wrong-key"}\n',
                b'{"key": null}\n',
                b'{"key": ["right-key"]}\n',
                b"[]\n",
                b"GET / HTTP/1.1\r\n",
                b"x" * 1024,  # longer than any first line
                b"",
            ):
                answer = await asyncio.to_thread(_first_answer, port, first)
                assert b"hello" not in answer, first
            # the brain kept its connection, and the car kept the brain's speed
            assert bot.connected and set(board.speeds.values()) == {60}
    said = [r.getMessage() for r in caplog.records if r.name == "lab_os_raspbot"]
    assert "refused a connection from 127.0.0.1: no key" in said
    assert "refused a connection from 127.0.0.1: the wrong key" in said
    assert "right-key" not in "".join(said) and "wrong-key" not in "".join(said)


async def test_a_connection_that_stays_silent_is_refused(tmp_path, monkeypatch):
    """A brain from before the key sends nothing first: it waits for the hello."""
    with _program(_keys(tmp_path)) as (mod, _, port):
        monkeypatch.setattr(mod, "KEY_WAIT_S", 0.1)
        reader, writer = await asyncio.open_connection("127.0.0.1", port)
        async with asyncio.timeout(5):
            assert json.loads(await reader.readline()) == {"refused": "key"}
            assert await reader.read() == b""  # and closed
        writer.close()


async def test_the_page_says_deploy_again_until_the_key_is_there(tmp_path, monkeypatch):
    monkeypatch.setattr(raspbot, "RECONNECT_S", 0.5)
    keys = tmp_path / "raspbot-keys"  # not there: a program that never got a key
    with _program(keys) as (_, _, port):
        async with _brain(port, "right-key") as bot:
            desk = RaspbotDesk(bot)
            await _until(lambda: bot.said)
            assert desk.status()["message"] == DEPLOY_AGAIN and not bot.connected
            assert await desk.press(object(), "forward") == DEPLOY_AGAIN
            keys.write_text("brain other-key\n")  # another brain deployed last
            await asyncio.sleep(0.6)
            assert desk.status()["message"] == DEPLOY_AGAIN and not bot.connected
            keys.write_text("# the keys\ntablet t-key\nbrain right-key\n")  # no restart needed
            await _until(lambda: bot.connected)
            assert "message" not in desk.status()


async def test_a_program_from_before_the_key_says_deploy_again(monkeypatch, caplog):
    monkeypatch.setattr(raspbot, "RECONNECT_S", 0.5)
    got, tries = [], []

    async def old_program(reader, writer):  # it says hello to anyone
        tries.append(1)
        writer.write(b'{"hello": "yahboom", "camera_port": 8766, "diagnostics": true}\n')
        async for line in reader:
            got.append(json.loads(line))
        writer.close()

    server = await asyncio.start_server(old_program, "127.0.0.1", 0)
    async with server, _brain(server.sockets[0].getsockname()[1], "right-key") as bot:
        await _until(lambda: len(tries) >= 3)
        assert not bot.connected and RaspbotDesk(bot).status()["message"] == DEPLOY_AGAIN
        await RaspbotDesk(bot).press(object(), "forward")
    assert all(set(msg) == {"key"} for msg in got)  # it drives nothing
    warned = [r for r in caplog.records if DEPLOY_AGAIN in r.getMessage()]
    assert len(warned) == 1  # one line in the log, not one for each try


async def test_the_fake_program_checks_the_key_too(tmp_path):
    """`lab_os_raspbot.py --fake`, as a person starts it."""
    port = _free_port()
    cmd = [sys.executable, str(ONBOARD), "--fake", "--port", str(port)]
    proc = subprocess.Popen(
        [*cmd, "--keys", str(_keys(tmp_path))], stderr=subprocess.PIPE, text=True
    )
    try:
        await asyncio.to_thread(lambda: next(x for x in proc.stderr if "ready" in x))
        async with _brain(port, "wrong-key") as bot:
            await _until(lambda: bot.said)
            assert bot.said == DEPLOY_AGAIN
        async with _brain(port, "right-key") as bot:
            await _until(lambda: bot.connected)
    finally:
        proc.terminate()
        proc.communicate(timeout=10)


def test_the_brain_makes_the_key_once_and_keeps_it_in_env(monkeypatch):
    env = config.env_file()
    env.write_text(f"OPENAI_API_KEY=fake-openai-key\n{KEY_NAME}=")  # empty, and no last new line
    reg = Registry({"r": Device("raspbot1", "raspbot", host="10.0.0.5")})
    key = raspbot.from_registry(reg)[0].bot.key
    assert len(key) >= 40 and not set(key) & set(" \n\"'#")
    assert env.read_text() == f"OPENAI_API_KEY=fake-openai-key\n{KEY_NAME}={key}\n"
    monkeypatch.delenv(KEY_NAME)  # the next start, and `lab-os raspbot deploy`
    config.load_env(env)
    assert raspbot.from_registry(reg)[0].bot.key == key == raspbot.brain_key()


def test_a_new_env_file_is_only_for_its_user():
    raspbot.brain_key()
    assert config.env_file().stat().st_mode & 0o077 == 0


def test_env_example_gives_no_key_that_everybody_knows():
    """`lab-os setup` copies .env.example to .env: a value there would be every place's key."""
    for folder in (config.REPO_ROOT, config.TEMPLATE_DIR):
        lines = (folder / ".env.example").read_text().splitlines()
        named = [line for line in lines if KEY_NAME in line]
        assert named and all(line.startswith("#") for line in named)


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_deploy_puts_the_key_in_its_file_and_keeps_the_other_devices(tmp_path):
    cmd, line = raspbot.key_command("raspbot1")
    key = raspbot.brain_key()
    assert cmd[:2] == ["ssh", "raspbot1"] and key not in " ".join(cmd)  # only on stdin
    home = {**os.environ, "HOME": str(tmp_path)}
    file = tmp_path / ".config" / "lab-os" / "raspbot-keys"

    def run(stdin):
        return subprocess.run(
            ["bash", "-c", cmd[2]], input=stdin, env=home, text=True, capture_output=True
        )

    assert run(line).returncode == 0 and file.read_text() == f"brain {key}\n"
    assert file.stat().st_mode & 0o077 == 0
    file.write_text("brain old-key\ntablet t-key\n")
    assert run(line).returncode == 0
    mod = onboard()
    assert mod.read_keys(file) == {"tablet": "t-key", "brain": key}
    assert mod.who_has(key, file) == "brain" and mod.who_has("old-key", file) == ""
    failed = run("")  # no key came: the file stays
    assert failed.returncode != 0 and "fail key" in failed.stdout
    assert mod.who_has(key, file) == "brain"
    assert str(mod.KEYS_FILE).endswith("/.config/lab-os/raspbot-keys")  # the same file


async def test_the_deploy_button_copies_the_key_first(monkeypatch):
    p = rp.RaspbotPrograms("raspbot1")
    calls, key_answer = [], ""

    async def fake_run(cmd, timeout, stdin=None):
        calls.append((cmd, stdin))
        if stdin == rp.SCRIPT:
            return "state lab\n"
        return key_answer if stdin else ""

    monkeypatch.setattr(p, "_run", fake_run)
    assert "started it" in await p.act("deploy")
    assert calls[1][1] == f"brain {raspbot.brain_key()}\n" and "BatchMode=yes" in calls[1][0]
    assert any(cmd[0] == "rsync" for cmd, _ in calls[2:])
    calls, key_answer = [], "fail key\n"
    assert await p.act("deploy") == "The brain's key was not copied, so nothing was deployed."
    assert not any(cmd[0] == "rsync" for cmd, _ in calls)


def test_the_deploy_command_copies_the_key_first(monkeypatch):
    calls = []

    def run(cmd, input=None, text=False):  # noqa: A002 (subprocess.run's name)
        calls.append((cmd, input))
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(raspbot.subprocess, "run", run)
    assert raspbot.deploy("raspbot1") == 0
    assert calls[0][1] == f"brain {raspbot.brain_key()}\n"
    assert [c for c, _ in calls[1:]] == raspbot.deploy_commands("raspbot1")
