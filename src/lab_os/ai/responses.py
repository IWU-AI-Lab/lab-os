"""A model that thinks and uses tools in an AI task (issue #707): OpenAI's Responses API (POST
{base_url}/responses, streamed). The older chat interface refuses tools for a model that thinks.

The task loop keeps its messages in the chat's form; `to_items` changes them into this API's form.
The model's thoughts come back encrypted (`Reply.items`), and go with the next request. The API
drops them when an earlier message changed, and the cache ends there too. So the loop only adds to
the messages (`Setup.keeps`): the service then reads the repeated part from its cache. OpenAI stores
no conversation (`store: false`).
"""

import contextlib

import aiohttp

from lab_os.ai.client import (
    AiError,
    Reply,
    ToolCall,
    Usage,
    estimate,
    first_sentence,
    stream_events,
)
from lab_os.ai.models import Setup

PATH = "responses"
# a setup's `options` have the chat's names, because the chat can use the same setup
OUTPUT_LIMIT = ("max_completion_tokens", "max_tokens")


def _parts(content) -> list[dict]:
    if isinstance(content, str):
        return [{"type": "input_text", "text": content}]
    return [
        {"type": "input_image", "image_url": p["image_url"]["url"], "detail": "auto"}
        if p["type"] == "image_url"
        else {"type": "input_text", "text": p["text"]}
        for p in content
    ]


def to_items(messages: list[dict]) -> list[dict]:
    """The loop's messages as input items. An assistant message has the model's own `items`."""
    out: list[dict] = []
    for m in messages:
        if m["role"] == "assistant":
            out += m.get("items") or []
        elif m["role"] == "tool":
            answer = {"type": "function_call_output", "call_id": m["tool_call_id"]}
            out.append(answer | {"output": _parts(m["content"])})
        else:
            role = "developer" if m["role"] == "system" else "user"
            out.append({"type": "message", "role": role, "content": _parts(m["content"])})
    return out


def request(setup: Setup, messages: list[dict], tools: list[dict], only: str = "") -> dict:
    """The request's body. `only`: the one tool that the model must call now. The list of tools
    stays the same then, because another list ends the cache."""
    options = dict(setup.options)
    body = {
        "model": setup.model,
        "input": to_items(messages),
        "tools": [{"type": "function", "strict": False} | t["function"] for t in tools],
        "stream": True,
        "store": False,
        "include": ["reasoning.encrypted_content"],
    }
    if effort := options.pop("reasoning_effort", None):
        body["reasoning"] = {"effort": effort}
    for name in OUTPUT_LIMIT:
        if limit := options.pop(name, None):
            body["max_output_tokens"] = limit
    if only:
        allowed = [{"type": "function", "name": only}]
        body["tool_choice"] = {"type": "allowed_tools", "mode": "required", "tools": allowed}
    return body | options


def _usage(u: dict) -> Usage:
    details = u.get("input_tokens_details") or {}
    return Usage(
        u.get("input_tokens") or 0,
        u.get("output_tokens") or 0,
        details.get("cached_tokens") or 0,
        written_5m=details.get("cache_write_tokens") or 0,
    )


async def ask(
    session: aiohttp.ClientSession,
    setup: Setup,
    messages: list[dict],
    reply: Reply,
    tools: list[dict],
    quiet_s: float,
    only: str = "",
) -> None:
    """Send `messages` and fill `reply` (text, tool calls, usage, items). Raises AiError with a
    sentence for the screen when the service doesn't answer."""
    who = setup.title
    end: dict | None = None
    events = stream_events(session, setup, PATH, request(setup, messages, tools, only), quiet_s)
    async with contextlib.aclosing(events):
        async for event in events:
            kind = event.get("type")
            if kind == "response.output_text.delta":
                reply.text += event.get("delta") or ""
            elif kind == "response.output_item.done":
                reply.items.append(event["item"])
            elif kind in ("response.completed", "response.incomplete", "response.failed"):
                end = event.get("response") or {}
                reply.usage = _usage(end.get("usage") or {})
                reply.finish_reason = kind.removeprefix("response.")
                break
            elif kind == "error":
                end = {"error": event.get("error") or event}
                reply.finish_reason = "failed"
                break
    if end is None:
        raise AiError(f"{who} ended its answer too early. Try again in a moment.")
    if reply.finish_reason == "failed":
        why = first_sentence((end.get("error") or {}).get("message")) or "it gave no reason"
        raise AiError(f"{who} stopped with an error: {why}.")
    if reply.finish_reason == "incomplete":
        why = (end.get("incomplete_details") or {}).get("reason") or "it gave no reason"
        if why == "max_output_tokens":
            why = "it reached the limit for one answer (max_completion_tokens in models.yaml)"
        raise AiError(f"{who} did not complete its answer: {why}.")
    reply.tool_calls = [
        ToolCall(i["call_id"], i["name"], i.get("arguments") or "")
        for i in reply.items
        if i.get("type") == "function_call"
    ]
    if not reply.usage.tokens_in and not reply.usage.tokens_out:
        reply.usage = estimate(messages, reply.text)
