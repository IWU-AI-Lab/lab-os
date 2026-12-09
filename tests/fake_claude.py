"""A stand-in for Claude Code (issue #711): the same options and lines, no model, no login.

`install(folder, steps)` puts it there as `claude`. It does `steps` one after the other:
{"tool", "args"} calls a tool through the MCP server of its config, {"say"} says something, "hang"
waits for ever, "end" ends the turn, {"error": kind} ends with an error, {"exit": code} crashes, and
{"limit"} is the plan's limit. Each run writes a file `run-<n>.json`: its options, its environment,
its first message and each tool's answer. With a list of lists, run number n does `steps[n]`.
"""

import json
import os
import stat
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

USAGE = {
    "input_tokens": 100,
    "cache_read_input_tokens": 2000,
    "cache_creation_input_tokens": 1000,
    "cache_creation": {"ephemeral_1h_input_tokens": 1000, "ephemeral_5m_input_tokens": 0},
    "output_tokens": 1,
}


def install(folder: Path, steps: list, login: bool = True, tools: tuple[str, ...] = ()) -> Path:
    """`tools`: more tools than the robot's, in its first line."""
    folder.mkdir(parents=True, exist_ok=True)
    runs = steps if steps and isinstance(steps[0], list) else [steps]
    plan = {"runs": runs, "login": login, "tools": list(tools)}
    (folder / "plan.json").write_text(json.dumps(plan))
    exe = folder / "claude"
    exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" -I "{__file__}" "{folder}" "$@"\n')
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
    return exe


def runs(folder: Path) -> list[dict]:
    files = sorted(folder.glob("run-*.json"), key=lambda p: int(p.stem[4:]))
    return [json.loads(p.read_text()) for p in files]


def out(line: dict) -> None:
    print(json.dumps(line), flush=True)


def main() -> None:
    folder, argv = Path(sys.argv[1]), sys.argv[2:]
    plan = json.loads((folder / "plan.json").read_text())
    if argv[:2] == ["auth", "status"]:
        sys.exit(0 if plan["login"] else 1)
    config = json.loads(Path(argv[argv.index("--mcp-config") + 1]).read_text())
    server = config["mcpServers"]["robot"]
    n = len(list(folder.glob("run-*.json")))
    run = {
        "pid": os.getpid(),
        "argv": argv,
        "env": dict(os.environ),
        "cwd": os.listdir("."),
        "server": server,
        "system": Path(argv[argv.index("--system-prompt-file") + 1]).read_text(),
        "first": json.loads(sys.stdin.readline()),
        "answers": [],
    }

    def save() -> None:
        (folder / f"run-{n}.tmp").write_text(json.dumps(run))
        (folder / f"run-{n}.tmp").replace(folder / f"run-{n}.json")

    def ask(method: str, params: dict) -> dict:
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        headers = {"Content-Type": "application/json"} | server["headers"]
        request = urllib.request.Request(server["url"], json.dumps(body).encode(), headers)
        with urllib.request.urlopen(request) as r:
            return json.load(r)["result"]

    def request_to_the_model(block: dict | None) -> None:
        out(
            {
                "type": "stream_event",
                "event": {"type": "message_start", "message": {"usage": USAGE}},
            }
        )
        if block:
            out({"type": "assistant", "message": {"content": [block]}})
        done = {"type": "message_delta", "usage": {"output_tokens": 50}}
        out({"type": "stream_event", "event": done})
        out({"type": "stream_event", "event": {"type": "message_stop"}})

    save()
    ask("initialize", {"protocolVersion": "2025-06-18"})
    run["tools"] = [t["name"] for t in ask("tools/list", {})["tools"]]
    save()
    out(
        {
            "type": "system",
            "subtype": "init",
            "tools": [f"mcp__robot__{t}" for t in run["tools"]] + plan["tools"],
            "mcp_servers": [{"name": "robot", "status": "connected"}],
        }
    )
    result = {"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 0.01}
    for step in plan["runs"][min(n, len(plan["runs"]) - 1)]:
        if step == "hang":
            time.sleep(600)
        elif step == "end":
            request_to_the_model(None)
            out(result)
            sys.stdin.readline()
        elif "say" in step:
            request_to_the_model({"type": "text", "text": step["say"]})
        elif "tool" in step:
            request_to_the_model({"type": "tool_use", "name": step["tool"], "input": step["args"]})
            try:
                answer = ask("tools/call", {"name": step["tool"], "arguments": step["args"]})
            except (urllib.error.URLError, OSError) as e:
                answer = {"refused": str(e)}
            run["answers"].append(answer)
            save()
        elif "error" in step:
            out({"type": "assistant", "error": step["error"], "message": {"content": []}})
            out(result | {"is_error": True, "result": "It did not work"})
        elif "limit" in step:
            out({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected"}})
        elif "exit" in step:
            sys.exit(step["exit"])
    time.sleep(600)


if __name__ == "__main__":
    main()
