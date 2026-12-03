"""Client plumbing for the Flashpoint AI MCP server (https://api.flashpoint.ai/mcp).

Flashpoint AI runs surveys, synthetic and real respondent panels, and demographics.
Autonomous agents authenticate with a wallet and pay per tool call in USDC on Base
using the x402 protocol:

1. Sign-in: POST /auth/wallet/challenge -> sign the message (EIP-191) ->
   POST /auth/wallet/token -> 1-hour JWT, sent as `Authorization: Bearer`.
2. Payment: a paid `tools/call` returns HTTP 402 with x402 payment requirements.
   ``PayingAsyncClient`` signs a USDC transfer authorization (EIP-3009) with the
   wallet, retries the request with the payment header, and the server settles
   on-chain only after the tool succeeds.

Spending is capped per call and per process (``max_call_usd`` / ``budget_usd``).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import httpx2
from eth_account import Account
from eth_account.messages import encode_defunct
from x402 import x402Client
from x402.client_base import max_amount
from x402.http import x402HTTPClient
from x402.mechanisms.evm.exact import ExactEvmClientScheme
from x402.mechanisms.evm.signers import EthAccountSigner

BASE_URL = "https://api.flashpoint.ai"
MCP_URL = f"{BASE_URL}/mcp"
BASE_MAINNET = "eip155:8453"
USDC_DECIMALS = 6


class SpendLimitError(RuntimeError):
    pass


@dataclass
class SpendLedger:
    budget_usd: float
    spent_usd: float = 0.0
    calls: list[dict[str, Any]] = field(default_factory=list)

    def check(self, amount_usd: float) -> None:
        if self.spent_usd + amount_usd > self.budget_usd + 1e-9:
            raise SpendLimitError(
                f"Flashpoint AI call needs ${amount_usd:.2f} but only "
                f"${self.budget_usd - self.spent_usd:.2f} of the ${self.budget_usd:.2f} budget is left."
            )

    def record(self, amount_usd: float, description: str) -> None:
        self.spent_usd += amount_usd
        self.calls.append({"usd": amount_usd, "what": description, "at": time.time()})


def wallet_login(private_key: str) -> tuple[str, str]:
    """Exchange a wallet signature for a Flashpoint AI JWT. Returns (address, token)."""
    account = Account.from_key(private_key)
    with httpx2.Client(timeout=60) as http:
        challenge = http.post(f"{BASE_URL}/auth/wallet/challenge", json={"address": account.address})
        challenge.raise_for_status()
        c = challenge.json()
        signature = account.sign_message(encode_defunct(text=c["message_to_sign"])).signature.hex()
        if not signature.startswith("0x"):
            signature = "0x" + signature
        token = http.post(f"{BASE_URL}/auth/wallet/token",
                          json={"address": account.address, "nonce": c["nonce"], "signature": signature})
        token.raise_for_status()
        return account.address, token.json()["token"]


class PayingAsyncClient(httpx2.AsyncClient):
    """An httpx2 client that answers x402 `402 Payment Required` responses by paying."""

    def __init__(self, private_key: str, ledger: SpendLedger, max_call_usd: float, **kwargs: Any):
        super().__init__(**kwargs)
        account = Account.from_key(private_key)
        payer = x402Client()
        payer.register(BASE_MAINNET, ExactEvmClientScheme(EthAccountSigner(account)))
        payer.register_policy(max_amount(int(max_call_usd * 10**USDC_DECIMALS)))
        self._x402 = x402HTTPClient(payer)
        self._ledger = ledger

    async def send(self, request: httpx2.Request, **kwargs: Any) -> httpx2.Response:
        response = await super().send(request, **kwargs)
        if response.status_code != 402 or "payment-signature" in request.headers:
            return response

        body = await response.aread()
        await response.aclose()
        payment_headers, payload = await self._x402.handle_402_response(
            dict(response.headers), body, str(request.url))
        amount_usd = _payload_amount_usd(payload)
        self._ledger.check(amount_usd)

        retry = self.build_request(request.method, request.url,
                                   headers={**request.headers, **payment_headers},
                                   content=request.content, extensions=request.extensions)
        paid = await super().send(retry, **kwargs)
        if paid.status_code < 400:
            self._ledger.record(amount_usd, _tool_name(request))
        return paid


def _payload_amount_usd(payload: Any) -> float:
    accepted = getattr(payload, "accepted", None)
    raw = getattr(accepted, "amount", None) or getattr(accepted, "max_amount_required", None) or 0
    return int(raw) / 10**USDC_DECIMALS


def _tool_name(request: httpx2.Request) -> str:
    try:
        import json
        body = json.loads(request.content or b"{}")
        params = body.get("params", {})
        args = params.get("arguments", {})
        return f"{params.get('name', body.get('method'))} {args.get('action', '')}".strip()
    except Exception:
        return "tool call"
