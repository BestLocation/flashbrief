"""Runtime configuration, loaded from environment variables / a .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

load_dotenv()

NEWSROOM_FILE = Path(os.getenv("FLASHBRIEF_NEWSROOM", Path(__file__).resolve().parent.parent / "newsroom.yaml"))


@lru_cache(maxsize=1)
def newsroom() -> dict[str, Any]:
    """The newsroom profile (newsroom.yaml) that tailors prompts and the resident form."""
    return yaml.safe_load(NEWSROOM_FILE.read_text())


@dataclass
class Settings:
    # Claude
    model: str = field(default_factory=lambda: os.getenv("FLASHBRIEF_MODEL", "claude-sonnet-5-5"))
    effort: str = field(default_factory=lambda: os.getenv("FLASHBRIEF_EFFORT", "high"))

    # Flashpoint MCP server
    mcp_url: str = field(default_factory=lambda: os.getenv("FLASHPOINT_MCP_URL", ""))
    mcp_token: str = field(default_factory=lambda: os.getenv("FLASHPOINT_API_TOKEN", ""))
    # "connector": Anthropic's servers connect to the MCP URL (must be publicly reachable).
    # "local":     this process connects to the MCP URL and relays tool calls to Claude.
    mcp_mode: str = field(default_factory=lambda: os.getenv("FLASHPOINT_MCP_MODE", "connector"))

    def validate(self) -> None:
        if not self.mcp_url:
            raise SystemExit(
                "FLASHPOINT_MCP_URL is not set. Copy .env.example to .env and fill in the "
                "Flashpoint MCP endpoint from the Flashpoint User Hub."
            )
        if self.mcp_mode not in {"connector", "local"}:
            raise SystemExit("FLASHPOINT_MCP_MODE must be 'connector' or 'local'.")
