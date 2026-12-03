"""Public-data fact pack used to check the synthetic panel and to back claims in the brief.

Sources, in order of preference:

* U.S. Census Bureau ACS 5-year (free API; needs a free key in ``CENSUS_API_KEY``): home
  heating fuel, median household income, median age and renter share for every town in the
  county, in one request.
* The Census-sourced demographics Flashpoint AI already returned for the story (saved in
  synthetic.json), used when there is no Census key.

Nothing here costs money.
"""

from __future__ import annotations

import json
import os
from typing import Any

import httpx2

ACS_YEAR = 2023
ACS_URL = f"https://api.census.gov/data/{ACS_YEAR}/acs/acs5"
SOURCE_ACS = f"U.S. Census Bureau, American Community Survey {ACS_YEAR} 5-year estimates"

_FUEL = {"B25040_002E": "Utility gas", "B25040_003E": "Bottled, tank or LP gas",
         "B25040_004E": "Electricity", "B25040_005E": "Fuel oil or kerosene",
         "B25040_006E": "Coal", "B25040_007E": "Wood", "B25040_008E": "Solar",
         "B25040_009E": "Other fuel", "B25040_010E": "No fuel used"}
_VARS = ["NAME", "B25040_001E", *_FUEL, "B19013_001E", "B01002_001E", "B25003_001E", "B25003_003E"]


def census_key() -> str:
    return os.getenv("CENSUS_API_KEY", "").strip()


def acs_by_town(towns: list[str], county_fips: str = "003", state_fips: str = "25") -> dict[str, Any]:
    """ACS facts for the named towns, or {} if there is no Census key or the call fails."""
    key = census_key()
    if not key:
        return {}
    try:
        r = httpx2.get(ACS_URL, timeout=30, follow_redirects=False, params={
            "get": ",".join(_VARS), "for": "county subdivision:*",
            "in": f"state:{state_fips} county:{county_fips}", "key": key})
        r.raise_for_status()
        rows = r.json()
    except Exception:
        return {}
    head, data = rows[0], rows[1:]
    out: dict[str, Any] = {}
    for row in data:
        rec = dict(zip(head, row))
        name = rec["NAME"].split(",")[0].replace(" town", "").replace(" city", "").strip()
        if name not in towns:
            continue
        homes = _num(rec["B25040_001E"])
        out[name] = {
            "heating_fuel_share_pct": {label: round(100 * _num(rec[c]) / homes, 1)
                                       for c, label in _FUEL.items() if homes},
            "median_household_income": _num(rec["B19013_001E"]),
            "median_age": _num(rec["B01002_001E"]),
            "renter_share_pct": round(100 * _num(rec["B25003_003E"]) / _num(rec["B25003_001E"]), 1)
            if _num(rec["B25003_001E"]) else None,
        }
    return out


def _num(v: Any) -> float:
    try:
        x = float(v)
        return x if x >= 0 else 0.0   # the Census uses large negatives for "not available"
    except (TypeError, ValueError):
        return 0.0


def fact_pack(towns: list[str], synthetic: dict[str, Any] | None) -> dict[str, Any]:
    """Everything public we can cite, with sources, as plain data."""
    pack: dict[str, Any] = {"sources": [], "acs": {}, "flashpoint_demographics": {}}
    acs = acs_by_town(towns)
    if acs:
        pack["acs"] = acs
        pack["sources"].append(SOURCE_ACS)
    if synthetic and synthetic.get("demographics"):
        pack["flashpoint_demographics"] = {k: v[:2500] for k, v in synthetic["demographics"].items()}
        pack["sources"].append("U.S. Census Bureau data via Flashpoint AI `demographics` tool")
    return pack


def fact_text(pack: dict[str, Any]) -> str:
    if not pack["sources"]:
        return "(no public data available: add CENSUS_API_KEY or run the early read)"
    return json.dumps(pack, indent=1, ensure_ascii=False)
