"""The FlashBrief agent: Claude + the Flashpoint MCP server.

There are two ways to wire Flashpoint's MCP tools into Claude:

* ``connector`` (default): Claude API's MCP connector. Anthropic's servers open the
  MCP connection and run the tool calls inside a single Messages API request, so the
  whole agent loop is server-side. The MCP URL must be reachable from the internet.
* ``local``: this process opens the MCP connection itself (streamable HTTP), converts
  the MCP tools to Claude tools, and drives the loop with the SDK's tool runner. Use it
  when the MCP endpoint is only reachable from your network or needs custom headers.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Callable

import anthropic
import httpx2
from anthropic.lib.tools.mcp import async_mcp_tool
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .config import Settings
from .prompts import SYSTEM_PROMPT, build_brief_prompt

MCP_SERVER_NAME = "flashpoint"
MCP_BETA = "mcp-client-2025-11-20"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_PAUSE_CONTINUATIONS = 8

# on_event(kind, payload): kind is one of "status", "tool", "thinking", "text".
EventHandler = Callable[[str, str], None]


def _noop(kind: str, payload: str) -> None:  # pragma: no cover - default handler
    pass


@dataclass
class AgentResult:
    text: str
    tool_calls: list[str] = field(default_factory=list)
    stop_reason: str | None = None
    model: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)


class FlashBriefAgent:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.settings.validate()
        self.client = anthropic.Anthropic()
        self.aclient = anthropic.AsyncAnthropic()

    # ------------------------------------------------------------------ public API

    def brief(self, profile: dict[str, Any], lookback_days: int = 30,
              on_event: EventHandler = _noop) -> AgentResult:
        """Investigate an organization and return a Markdown threat brief."""
        messages = [{"role": "user", "content": build_brief_prompt(profile, lookback_days)}]
        return self.run(messages, on_event)

    def ask(self, question: str, history: list[dict[str, Any]] | None = None,
            on_event: EventHandler = _noop) -> AgentResult:
        """Ask a free-form question, optionally continuing an earlier conversation."""
        messages = list(history or []) + [{"role": "user", "content": question}]
        return self.run(messages, on_event)

    def run(self, messages: list[dict[str, Any]], on_event: EventHandler = _noop) -> AgentResult:
        if self.settings.mcp_mode == "local":
            return asyncio.run(self._run_local(messages, on_event))
        return self._run_connector(messages, on_event)

    # ------------------------------------------------------------- shared settings

    def _common_params(self) -> dict[str, Any]:
        return {
            "model": self.settings.model,
            "system": SYSTEM_PROMPT,
            "thinking": {"type": "adaptive", "display": "summarized"},
            "output_config": {"effort": self.settings.effort},
            # If a safety classifier declines, re-run on a fallback model automatically.
            "fallbacks": "default",
        }

    # ------------------------------------------------------- mode 1: MCP connector

    def _run_connector(self, messages: list[dict[str, Any]], on_event: EventHandler) -> AgentResult:
        server: dict[str, Any] = {"type": "url", "url": self.settings.mcp_url, "name": MCP_SERVER_NAME}
        if self.settings.mcp_token:
            server["authorization_token"] = self.settings.mcp_token

        messages = list(messages)
        text_parts: list[str] = []
        tool_calls: list[str] = []
        final = None

        on_event("status", "Connecting Claude to the Flashpoint MCP server…")
        for _ in range(MAX_PAUSE_CONTINUATIONS):
            with self.client.beta.messages.stream(
                max_tokens=64000,
                betas=[MCP_BETA, FALLBACK_BETA],
                mcp_servers=[server],
                tools=[{"type": "mcp_toolset", "mcp_server_name": MCP_SERVER_NAME}],
                messages=messages,
                **self._common_params(),
            ) as stream:
                for event in stream:
                    self._handle_stream_event(event, on_event, tool_calls)
                final = stream.get_final_message()

            text_parts.extend(b.text for b in final.content if b.type == "text")
            messages.append({"role": "assistant", "content": final.content})

            # Long server-side tool loops can pause; send the turn back to continue it.
            if final.stop_reason != "pause_turn":
                break
            on_event("status", "Continuing investigation…")

        return self._finish(final, "".join(text_parts), tool_calls, messages)

    @staticmethod
    def _handle_stream_event(event: Any, on_event: EventHandler, tool_calls: list[str]) -> None:
        if event.type == "content_block_start":
            block = event.content_block
            if block.type == "mcp_tool_use":
                tool_calls.append(block.name)
                on_event("tool", block.name)
            elif block.type == "mcp_tool_result" and getattr(block, "is_error", False):
                on_event("status", "A Flashpoint tool call returned an error; Claude will work around it.")
            elif block.type == "fallback":
                on_event("status", "Request was re-routed to a fallback model.")
        elif event.type == "content_block_delta":
            delta = event.delta
            if delta.type == "text_delta":
                on_event("text", delta.text)
            elif delta.type == "thinking_delta":
                on_event("thinking", delta.thinking)

    # ------------------------------------------------- mode 2: local MCP client

    async def _run_local(self, messages: list[dict[str, Any]], on_event: EventHandler) -> AgentResult:
        headers = {}
        if self.settings.mcp_token:
            headers["Authorization"] = f"Bearer {self.settings.mcp_token}"

        tool_calls: list[str] = []
        final = None
        on_event("status", "Connecting to the Flashpoint MCP server locally…")

        async with httpx2.AsyncClient(headers=headers, timeout=120) as http:
            async with streamable_http_client(self.settings.mcp_url, http_client=http) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    mcp_tools = (await session.list_tools()).tools
                    on_event("status", f"Loaded {len(mcp_tools)} Flashpoint tools.")

                    runner = self.aclient.beta.messages.tool_runner(
                        max_tokens=16000,
                        betas=[FALLBACK_BETA],
                        tools=[async_mcp_tool(t, session) for t in mcp_tools],
                        messages=messages,
                        **self._common_params(),
                    )
                    async for message in runner:
                        for block in message.content:
                            if block.type == "tool_use":
                                tool_calls.append(block.name)
                                on_event("tool", block.name)
                            elif block.type == "thinking" and block.thinking:
                                on_event("thinking", block.thinking)
                            elif block.type == "text":
                                on_event("text", block.text)
                        final = message

        text = "".join(b.text for b in final.content if b.type == "text") if final else ""
        # Keep only the final answer text in history; tool turns stay inside the runner.
        history = list(messages) + [{"role": "assistant", "content": text}]
        return self._finish(final, text, tool_calls, history)

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _finish(final: Any, text: str, tool_calls: list[str], history: list[dict[str, Any]]) -> AgentResult:
        stop = getattr(final, "stop_reason", None)
        if stop == "refusal":
            details = getattr(final, "stop_details", None)
            reason = getattr(details, "explanation", None) or "no explanation given"
            text = (text + "\n\n" if text else "") + f"_Claude declined to complete this request ({reason})._"
        elif stop == "max_tokens":
            text += "\n\n_Output was cut off at the token limit._"
        return AgentResult(
            text=text.strip(),
            tool_calls=tool_calls,
            stop_reason=stop,
            model=getattr(final, "model", None),
            history=history,
        )
