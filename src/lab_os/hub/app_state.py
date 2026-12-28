"""The brain app's shared state: the Brain and the app keys that the hub's parts read."""

import asyncio
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from aiohttp import web

from lab_os import camera_feed, config, settings
from lab_os.ai.assistant import Assistant
from lab_os.ai.chat import Conversation
from lab_os.ai.task_loop import TaskLoop
from lab_os.hub.internet import InternetCheck
from lab_os.hub.live_devices import LiveDevices
from lab_os.hub.visitors import VisitorDesk
from lab_os.hub.voice import VoiceDesk
from lab_os.motion_rules import MotionRules
from lab_os.personas import Persona
from lab_os.quest_view import QuestView
from lab_os.teleop.server import ROBOT_PLUGINS  # noqa: F401 (the shared keys in one place)
from lab_os.tools.arm_tools import ArmTools
from lab_os.tools.mcp_server import LabServer, McpHttp
from lab_os.tools.program import ProgramSessions
from lab_os.tools.project import ProjectTools


@dataclass
class Brain:
    place: config.Place
    rules: MotionRules  # for the robots, as they are valid now: a switch of the venue changes them
    internet: InternetCheck | None  # None = don't check (tests)
    assistant: Assistant
    focus_file: Path
    repo: Path
    chat: Conversation
    persona: Callable[[], Persona]  # the chosen persona, re-read each time (edit + reload)
    project: ProjectTools  # the read tools' device list, docs, git (shared with the MCP server)
    voice: VoiceDesk
    check_ai: bool = False  # check the AI service in the background (off in tests)
    visitors: VisitorDesk | None = None  # "say hello to our visitors" (quick job 35)
    visitor_mode: bool = False  # on or off, in any venue; off at each start (issue #805)
    # settings changed since the start that apply on a restart (key → label), for "Restart Now";
    # a value set back to what the brain runs with leaves it (quick job 45)
    restart_needed: dict = field(default_factory=dict)
    # what the brain runs with: each setting's value when first seen (key → value)
    running: dict | None = None
    # new at each start: a page sees that another brain answers than when it loaded (issue #815)
    start_id: str = field(default_factory=lambda: secrets.token_hex(8))

    @property
    def hides_settings(self) -> bool:
        """⚙ shows only the way out now, and every change is refused."""
        return self.visitor_mode and config.visitor_mode()["hide_settings"]

    @property
    def hides_ai_spend(self) -> bool:
        """The hub does not say what the AI costs now."""
        return self.visitor_mode and config.visitor_mode()["hide_ai_spend"]

    def running_values(self) -> dict:
        """The settings as the brain runs with them (read once: at the first look)."""
        if self.running is None:
            self.running = self._settings()
        return self.running

    @staticmethod
    def _settings() -> dict:
        try:
            return {f["key"]: f["value"] for s in settings.read() for f in s["fields"]}
        except Exception:  # a broken file: problems() says which; nothing to compare with
            return {}

    def note_restart(self, f: settings.Field, value) -> None:
        """Keep the list of changes that wait for a restart (Settings' bar) after a change."""
        if f.applies != "restart":
            return
        running = self.running_values()
        if f.key in running and running[f.key] == value:
            self.restart_needed.pop(f.key, None)  # what the brain runs with: no restart
        else:
            self.restart_needed[f.key] = f.label

    def venue_changed(self) -> None:
        """A switch of the venue (issue #806). The robots' rules are valid without a restart; any
        other setting that needs one, and is different here, shows in Settings' bar."""
        running, now = self.running_values(), self._settings()
        for f in (f for s in settings.sections() for f in s.fields):
            if f.applies == "restart" and f.key in now:
                if f.key.startswith(settings.ROBOT_RULES):
                    running[f.key] = now[f.key]
                self.note_restart(f, now[f.key])


BRAIN = web.AppKey("brain", Brain)
TOOLS = web.AppKey("tools", ArmTools)  # every open arm's robot tools, by its name (issue #784)
TOOLS_PROJECT = web.AppKey("tools_project", ProjectTools)
MCP = web.AppKey("mcp", McpHttp | None)
PROGRAMS = web.AppKey("programs", ProgramSessions)  # run_program's sessions (issue #566)
# the robot plug-ins' robot tools (the Raspbot's): programs and AI tasks drive them (issue #477)
ROBOT_TOOLS = web.AppKey("robot_tools", list)
AI_TASK = web.AppKey("ai_task", TaskLoop)  # AI Control's Task panel: the brain's own loop (#567)
WAVES = web.AppKey("waves", set)  # waves playing (kept so they aren't dropped half way)
QUEST_VIEW = web.AppKey("quest_view", QuestView)
QUEST_WIFI = web.AppKey("quest_wifi", object)  # () → [(sentence, ready)] (tests replace it)
HTTPS_PORT = web.AppKey("https_port", int)  # the hub over https too (phones; set by lab-os serve)
FEEDS = web.AppKey("feeds", camera_feed.CameraFeeds)  # quick job 63: the cameras open for pages
ADB_REVERSE = web.AppKey("adb_reverse", object)  # quick job 73: an AdbReverse, or None
LAB_SERVER = web.AppKey("lab_server", LabServer)  # every AI's tool calls come in here
FIND_ARM = web.AppKey("find_arm", object)  # quick job 73: lab_os.teleop.cli.ArmFinder(), or None
OPENING = web.AppKey("opening", asyncio.Lock)  # one arm opens at a time (lab_os.hub.new_arms)
LIVE = web.AppKey("live_devices", LiveDevices)  # quick job 109: the live device list
# () -> (USB devices, cameras, adb serials): what the computer sees (tests give their own)
LIVE_SCAN = web.AppKey("live_scan", object)
RESTART = web.AppKey("restart", dict)  # {"asked": bool}: start again after stopping (lab_os.cli)
