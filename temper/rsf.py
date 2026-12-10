"""Press-freedom lane: Reporters Without Borders' World Press Freedom Index, shown unchanged.

RSF posts one CSV per edition (rsf.org/sites/default/files/import_classement/<year>.csv; semicolons, decimal
commas, one row per country or territory) with the score, the rank, and RSF's own change from the edition before.
Editions come out each spring, so this lane changes once a year.

Terms (block headed "Terms of Use" at the foot of RSF's index methodology page, read 6 and 7 Dec 2026): the content
may be shared "by any means and in any format"; no commercial use; any use must credit "Reporters Without Borders /
RSForg"; it "may not be modified, transformed, or adapted without explicit prior consent from RSF". So every value
here is RSF's own string from the CSV: nothing is re-ranked, rescaled, converted or blended into a composite, and no
threshold or anomaly is computed from it. RSF's general site conditions (rsf.org/en/gcu) forbid reproducing the
site without consent; the index's own terms above are the ones that cover the index.
"""
from __future__ import annotations

import csv
import io

from . import iso

URL = "https://rsf.org/sites/default/files/import_classement/{year}.csv"
TERMS_URL = "https://rsf.org/en/methodology-used-compiling-world-press-freedom-index-2026"
INDEX_URL = "https://rsf.org/en/index"
CREDIT = "Reporters Without Borders / RSForg"
MIN_RANKED = 150        # an edition with fewer rows is taken as a broken file, not published
# our key -> the CSV's column name ({year} is the edition)
COLS = {"score": "Score {year}", "rank": "Rank", "rank_prev": "Rank N-1", "rank_evolution": "Rank evolution",
        "score_prev": "Score N-1", "score_evolution": "Score evolution", "name": "Country_EN"}
VALUES = ("score", "rank", "score_prev", "rank_prev", "score_evolution", "rank_evolution")


def _text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def parse(raw: bytes, year: int) -> dict:
    """Published values per ISO alpha-2 country, as RSF's own strings. Rows RSF keys to no ISO country (OECS,
    Northern Cyprus) are listed under not_shown by RSF's code and name."""
    rows = list(csv.reader(io.StringIO(_text(raw)), delimiter=";"))
    head = [h.strip() for h in rows[0]]
    idx = {k: head.index(v.format(year=year)) for k, v in COLS.items()}
    iso_col = head.index("ISO")
    out, not_shown, n = {}, {}, 0
    for r in rows[1:]:
        if len(r) < len(head) or not r[iso_col].strip():
            continue
        n += 1
        vals = {k: r[i].strip() for k, i in idx.items()}
        cc = iso.a2(r[iso_col])
        if cc:
            out[cc] = {"iso3": r[iso_col].strip(), **vals}
        else:
            not_shown[r[iso_col].strip()] = vals["name"]
    return {"year": year, "ranked": n, "countries": dict(sorted(out.items())), "not_shown": not_shown}


def values(ed_year: int, ranked: int, row: dict) -> dict:
    """An item's press_freedom member: RSF's own strings, the edition and the credit. `check` compares it with the
    record it came from."""
    return {"edition": ed_year, "ranked": ranked, **{k: row.get(k) for k in VALUES}, "credit": CREDIT}


def build(ed: dict) -> tuple[list[dict], dict]:
    recs = []
    for cc, row in ed["countries"].items():
        recs.append({"lane": "rsf", "key": f"rsf:{cc}:{ed['year']}", "country": cc, "year": ed["year"],
                     "rsf_name": row.get("name"), "press_freedom": values(ed["year"], ed["ranked"], row),
                     "url": INDEX_URL})
    extra = {"edition": ed["year"], "ranked": ed["ranked"], "countries_listed": len(recs), "not_shown": ed["not_shown"]}
    return recs, extra


def en(v: str | None) -> str:
    """RSF writes decimal commas; prose shows the same number with a point. The item's press_freedom member keeps
    RSF's own string."""
    return (v or "").replace(",", ".")
