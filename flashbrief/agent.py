"""The FlashBrief agent: Claude + the Flashpoint MCP server.

Three newsroom tasks:

* ``investigate``   Claude queries Flashpoint over MCP and writes intel notes on the incident.
* ``questionnaire`` Claude drafts a resident questionnaire (structured output, no tools).
* ``brief``         Claude combines the intel and resident responses into a reporter's brief
                    (no tools, so it is fast and can be rerun as responses come in).

There are two ways to connect Flashpoint's MCP tools to Claude:

* ``connector`` (default): the Claude API's MCP connector. Anthropic's servers open the
  MCP connection and run the tool calls inside one Messages API request. The MCP URL
  must be reachable from the internet.
* ``local``: this process opens the MCP connection itself (streamable HTTP), converts the
  MCP tools to Claude tools, and drives the loop with the SDK's tool runner.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

import anthropic
import httpx2
from anthropic.lib.tools.mcp import async_mcp_tool
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel

from . import prompts
from .config import Settings, newsroom

MCP_SERVER_NAME = "flashpoint"
MCP_BETA = "mcp-client-2025-11-20"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_PAUSE_CONTINUATIONS = 8

# on_event(kind, payload): kind is one of "status", "tool", "thinking", "text".
EventHandler = Callable[[str, str], None]


def _noop(kind: str, payload: str) -> None:
    pass


# ----------------------------------------------------------------- data types

class Question(BaseModel):
    id: str
    text: str
    kind: Literal["text", "choice"]
    options: list[str]
    required: bool


class Questionnaire(BaseModel):
    title: str
    intro: str
    questions: list[Question]


@dataclass
class AgentResult:
    text: str
    tool_calls: list[str] = field(default_factory=list)
    stop_reason: str | None = None
    model: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)


# ----------------------------------------------------------------- agent

class FlashBriefAgent:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or Settings()
        self.client = anthropic.Anthropic()
        self.aclient = anthropic.AsyncAnthropic()

    # ---------------------------------------------------------------- tasks

    def investigate(self, story: dict[str, Any], on_event: EventHandler = _noop) -> AgentResult:
        """Query Flashpoint about the incident and return Markdown intel notes."""
        self.settings.validate()
        messages = [{"role": "user", "content": prompts.investigate_prompt(story)}]
        if self.settings.mcp_mode == "local":
            return asyncio.run(self._run_local(messages, on_event))
        return self._stream(messages, on_event, use_mcp=True)

    def questionnaire(self, story: dict[str, Any]) -> Questionnaire:
        """Draft a resident questionnaire for the story."""
        response = self.client.beta.messages.parse(
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            messages=[{"role": "user", "content": prompts.questionnaire_prompt(story)}],
            output_format=Questionnaire,
            **self._common_params(effort="medium"),
        )
        if response.parsed_output is None:
            raise RuntimeError(f"Questionnaire generation failed (stop_reason={response.stop_reason}).")
        q = response.parsed_output
        # Always ask for the resident's town, so the brief can break responses down by town.
        town = Question(id="town", text="Which town do you live in?", kind="choice",
                        options=list(newsroom().get("towns", [])) + ["Outside the coverage area"],
                        required=True)
        q.questions = [town] + [x for x in q.questions if x.id != "town"]
        return q

    def brief(self, story: dict[str, Any], intel: str | None, responses: list[dict[str, Any]],
              on_event: EventHandler = _noop, synthetic: dict[str, Any] | None = None,
              facts: str = "(none)", reality: dict[str, Any] | None = None) -> AgentResult:
        """Combine intel, Census/synthetic panel and resident responses into a reporter's brief."""
        messages = [{"role": "user", "content": prompts.brief_prompt(story, intel, responses, synthetic, facts, reality)}]
        return self._stream(messages, on_event, use_mcp=False, effort="medium")

    def ask(self, question: str, history: list[dict[str, Any]],
            on_event: EventHandler = _noop) -> AgentResult:
        """Follow-up question about the current brief (no live tools: Flashpoint AI calls are paid)."""
        messages = list(history) + [{"role": "user", "content": question}]
        return self._stream(messages, on_event, use_mcp=False, effort="medium")

    # ---------------------------------------------------------------- shared

    def _common_params(self, effort: str | None = None) -> dict[str, Any]:
        return {
            "model": self.settings.model,
            "system": prompts.system_prompt(),
            "thinking": {"type": "adaptive", "display": "summarized"},
            "output_config": {"effort": effort or self.settings.effort},
            # If a safety classifier declines (security topics can trip one), the request
            # is re-run on a fallback model instead of failing.
            "fallbacks": "default",
        }

    # ------------------------------------------- streaming (MCP connector or no tools)

    def _stream(self, messages: list[dict[str, Any]], on_event: EventHandler,
                use_mcp: bool, effort: str | None = None) -> AgentResult:
        extra: dict[str, Any] = {"betas": [FALLBACK_BETA]}
        if use_mcp:
            server: dict[str, Any] = {"type": "url", "url": self.settings.mcp_url, "name": MCP_SERVER_NAME}
            if self.settings.mcp_token:
                server["authorization_token"] = self.settings.mcp_token
            extra = {
                "betas": [MCP_BETA, FALLBACK_BETA],
                "mcp_servers": [server],
                "tools": [{"type": "mcp_toolset", "mcp_server_name": MCP_SERVER_NAME}],
            }
            on_event("status", "Connecting Claude to the Flashpoint MCP server…")

        messages = list(messages)
        text_parts: list[str] = []
        tool_calls: list[str] = []
        final = None

        for _ in range(MAX_PAUSE_CONTINUATIONS):
            with self.client.beta.messages.stream(
                max_tokens=64000, messages=messages, **extra, **self._common_params(effort)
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

    # ------------------------------------------------- local MCP client mode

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

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def _finish(final: Any, text: str, tool_calls: list[str], history: list[dict[str, Any]]) -> AgentResult:
        stop = getattr(final, "stop_reason", None)
        if stop == "refusal":
            details = getattr(final, "stop_details", None)
            reason = getattr(details, "explanation", None) or "no explanation given"
            text = (text + "\n\n" if text else "") + f"_Claude declined to complete this request ({reason})._"
        elif stop == "max_tokens":
            text += "\n\n_Output was cut off at the token limit._"
        return AgentResult(text=text.strip(), tool_calls=tool_calls, stop_reason=stop,
                           model=getattr(final, "model", None), history=history)
