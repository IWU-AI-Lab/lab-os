"""The brain app's shared state: the Brain and the app keys that the hub's parts read."""

import asyncio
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
from lab_os.personas import Persona
from lab_os.quest_view import QuestView
from lab_os.teleop.server import ROBOT_PLUGINS  # noqa: F401 (the shared keys in one place)
from lab_os.tools.arm_tools import ArmTools
from lab_os.tools.mcp_server import McpHttp
from lab_os.tools.program import ProgramSessions
from lab_os.tools.project import ProjectTools
from lab_os.venues import Venue


@dataclass
class Brain:
    place: config.Place
    venue: Venue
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
    # what the brain runs with, per venue: each setting's value when first seen (key → value)
    running: dict = field(default_factory=dict)

    @property
    def hides_settings(self) -> bool:
        """⚙ shows only the way out now, and every change is refused."""
        return self.visitor_mode and config.visitor_mode()["hide_settings"]

    @property
    def hides_ai_spend(self) -> bool:
        """The hub does not say what the AI costs now."""
        return self.visitor_mode and config.visitor_mode()["hide_ai_spend"]

    def running_values(self, venue: str) -> dict:
        """The settings as the brain runs with them (read once per venue: at the first look)."""
        if venue not in self.running:
            try:
                sections = settings.read(venue)
            except Exception:  # a broken file: problems() says which; nothing to compare with
                sections = []
            self.running[venue] = {f["key"]: f["value"] for s in sections for f in s["fields"]}
        return self.running[venue]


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
FIND_ARM = web.AppKey("find_arm", object)  # quick job 73: lab_os.teleop.cli.ArmFinder(), or None
OPENING = web.AppKey("opening", asyncio.Lock)  # one arm opens at a time (lab_os.hub.new_arms)
LIVE = web.AppKey("live_devices", LiveDevices)  # quick job 109: the live device list
# () -> (USB devices, cameras, adb serials): what the computer sees (tests give their own)
LIVE_SCAN = web.AppKey("live_scan", object)
RESTART = web.AppKey("restart", dict)  # {"asked": bool}: start again after stopping (lab_os.cli)
