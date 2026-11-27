"""Country codes and names for Temper's three lanes.

- GDELT places events with FIPS 10-4 country codes; `fips_iso.json` maps them to ISO 3166-1 alpha-2 (Natural Earth,
  public domain, as built for More Context). Codes with no ISO country (Spratly Islands, Netherlands Antilles) are
  counted as unplaced.
- UNHCR uses alpha-3 (`iso.a2`).
- The attention lane reads each country's English Wikipedia article. `wiki_title` is the kit's country name with
  spaces as underscores, except where the article has another title (below). A title that is wrong reads as a
  missing article (404) and is counted in the lane's health, never guessed.
"""
from __future__ import annotations

import json
import sys
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))
from tic_doctrine import geo  # noqa: E402

FIPS_FILE = Path(__file__).with_name("fips_iso.json")

# English Wikipedia article titles that differ from the kit's country names (Natural Earth).
WIKI_TITLES = {
    "GE": "Georgia_(country)", "IE": "Republic_of_Ireland", "US": "United_States",
    "FM": "Federated_States_of_Micronesia", "VA": "Vatican_City", "MO": "Macau", "CI": "Ivory_Coast",
    "CV": "Cape_Verde", "ST": "São_Tomé_and_Príncipe", "TL": "East_Timor", "PS": "State_of_Palestine",
    "GM": "The_Gambia", "BS": "The_Bahamas", "CZ": "Czech_Republic", "VI": "United_States_Virgin_Islands",
    "MF": "Collectivity_of_Saint_Martin", "PN": "Pitcairn_Islands",
}
# Places with no standing population, left out of the attention lane.
NO_ATTENTION = {"AQ", "BV", "GS", "HM", "IO", "TF", "UM"}


@cache
def _fips() -> dict:
    return json.loads(FIPS_FILE.read_text(encoding="utf-8"))["codes"]


def from_fips(code: str | None) -> str | None:
    """GDELT's FIPS country code -> ISO alpha-2, or None."""
    return _fips().get(str(code or "").strip().upper())


def name(cc: str) -> str:
    return geo.name(cc) or cc


def point(cc: str):
    return geo.point(cc)


def attention_countries() -> list[str]:
    return sorted(cc for cc in geo._names() if cc not in NO_ATTENTION)  # noqa: SLF001


def wiki_title(cc: str) -> str:
    return WIKI_TITLES.get(cc) or name(cc).replace(" ", "_")
