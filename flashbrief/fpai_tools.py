"""List the tools the Flashpoint AI MCP server exposes (python -m flashbrief.fpai_tools).

Signs in with the wallet (free) and calls tools/list. Writes docs/flashpoint-ai-tools.md.
The paying client is used so a surprise 402 would still respect the spend caps.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .flashpoint_ai import MCP_URL, PayingAsyncClient, SpendLedger, wallet_login

load_dotenv()


def make_ledger() -> tuple[SpendLedger, float]:
    return (SpendLedger(budget_usd=float(os.getenv("FLASHBRIEF_BUDGET_USD", "0"))),
            float(os.getenv("FLASHBRIEF_MAX_CALL_USD", "0")))


async def list_tools() -> list:
    key = os.environ["FLASHPOINT_WALLET_PRIVATE_KEY"]
    address, token = wallet_login(key)
    print(f"Signed in as {address}")
    ledger, max_call = make_ledger()
    async with PayingAsyncClient(key, ledger, max_call, headers={"Authorization": f"Bearer {token}"},
                                 timeout=120) as http:
        async with streamable_http_client(MCP_URL, http_client=http) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
    print(f"Spent so far: ${ledger.spent_usd:.2f}")
    return tools


def main() -> None:
    tools = asyncio.run(list_tools())
    lines = ["# Flashpoint AI MCP tools", ""]
    for t in tools:
        lines += [f"## {t.name}", "", t.description or "", "", "```json",
                  json.dumps(t.input_schema, indent=2), "```", ""]
    out = Path(__file__).resolve().parent.parent / "docs" / "flashpoint-ai-tools.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(tools)} tools -> {out}")
    for t in tools:
        print(f"- {t.name}: {(t.description or '').splitlines()[0][:100] if t.description else ''}")


if __name__ == "__main__":
    main()
