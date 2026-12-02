"""Issue #444: a hub opened over plain http with the wake word gets no microphone. It tells the
person to open the https address, and gives it, as the Phone Remote does (web/secure-address.js,
run with node; skipped without it)."""

import json
import shutil
import subprocess

import pytest

from lab_os import REPO_ROOT

MODULE = REPO_ROOT / "src/lab_os/web/secure-address.js"
DESIGN = REPO_ROOT / "src/lab_os/hub/web/design.html"
NODE = shutil.which("node")


def run(call: str):
    if NODE is None:
        pytest.skip("node isn't installed")
    script = f"import({json.dumps(MODULE.as_uri())}).then(m => console.log(JSON.stringify({call})))"
    out = subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


LOC = {"hostname": "192.168.8.130", "pathname": "/", "search": "?device=desk"}


def test_the_https_address_is_the_same_page_on_the_https_port():
    assert run(f"m.secureAddress({json.dumps(LOC)}, 8443)") == (
        "https://192.168.8.130:8443/?device=desk"
    )
    assert run(f"m.secureAddress({json.dumps(LOC)}, 0)") == ""


def test_the_wake_word_over_http_says_to_open_the_https_address():
    said = run("m.wakeNeedsHttps('https://192.168.8.130:8443/?device=desk')")
    assert said["href"] == "https://192.168.8.130:8443/?device=desk"
    assert said["note"] == (
        "The wake word needs the secure address. Open https://192.168.8.130:8443/?device=desk"
    )
    assert "hold the mic" not in json.dumps(said).lower()
    none = run("m.wakeNeedsHttps('')")
    assert none["href"] == "" and "no secure address" in none["note"]


def test_the_hub_shows_it_on_a_wake_word_screen_over_http():
    page = DESIGN.read_text()
    assert 'id="f-secure"' in page and 'import("/web/secure-address.js")' in page
    assert 'WAY() === "wake_word" && !window.isSecureContext' in page
    assert 'getJSON("/api/remote")' in page
