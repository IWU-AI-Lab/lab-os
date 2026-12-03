"""The headless browser for every test that opens a page in a real browser (issue #507).

On GitHub: the Google Chrome that the Ubuntu runner already has (Playwright's `channel="chrome"`),
so CI downloads no browser. A browser that does not start there fails the test. Elsewhere:
Playwright's own Chromium (`uv run playwright install chromium`) if it is there, else Chrome; with
neither, the test is skipped."""

import os

import pytest
from playwright.async_api import Browser, Error, Playwright, async_playwright

ON_GITHUB = os.environ.get("GITHUB_ACTIONS") == "true"


async def launch(*args: str) -> tuple[Playwright, Browser]:
    """Start Playwright and a headless browser with these command-line `args`. The caller closes
    the browser and stops Playwright."""
    p = await async_playwright().start()
    tried = []
    for channel in ("chrome",) if ON_GITHUB else (None, "chrome"):
        try:
            return p, await p.chromium.launch(channel=channel, args=list(args))
        except Error as e:
            tried.append(f"{channel or 'Playwright Chromium'}: {e.message.splitlines()[0]}")
    await p.stop()
    if ON_GITHUB:
        pytest.fail(f"no headless browser on GitHub: {'; '.join(tried)}")
    pytest.skip(f"no headless browser: {'; '.join(tried)}")
