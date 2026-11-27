"""Protest lane: GDELT Event Database 1.0 daily export files, CAMEO root code 14 ("protest").

One file a day at data.gdeltproject.org/events/YYYYMMDD.export.CSV.zip (tab-separated, 58 fields per row, no
header), holding the events GDELT first saw that day. Each row is one coded event with where it happened
(ActionGeo, FIPS 10-4 country code) and the first article that reported it (SOURCEURL).

One file becomes one compact day record, kept append-only in history/gdelt-days.jsonl so the 12-week baseline
outlives any cache:
- `countries`: per ISO country, [distinct articles with any event placed there, distinct articles with a protest
  event (root 14) placed there, of those with the protest as a lead-paragraph event (IsRootEvent), and with a
  violent protest or riot (CAMEO 145)].
- `kinds`: per country, protest articles by CAMEO base code (141 demonstrate, 142 hunger strike, 143 strike or
  boycott, 144 obstruct or blockade, 145 violent protest or riot).
- `places`: per country, the five places below country level with the most protest articles, with GDELT's own
  coordinates.
Events dated more than two days before the file are references to the past and are skipped (as in More Context).
No article URL or text is kept in the record: counts only.

Why 1.0 daily files and not the 2.0 15-minute files: one 1.0 file a day is a fraction of 96 2.0 files, and
Watchfloor already collects the 2.0 raw files (the registry's rule: each dataset collected once by its owner).
Whether Temper should read Watchfloor's 2.0 copy instead is an open question (doctrine/assumptions.json TP-ASM-1).
"""
from __future__ import annotations

import io
import zipfile
from datetime import date, timedelta

from . import places

DAILY_URL = "https://data.gdeltproject.org/events/{day}.export.CSV.zip"
CREDIT_URL = "https://www.gdeltproject.org/"
FIELDS = 58
PROTEST_ROOT = "14"
RIOT = "145"
MAX_AGE_DAYS = 2
COUNTRY_LEVEL = frozenset({"", "0", "1"})  # no location, or the country's centroid
TOP_PLACES = 5

# Field positions in the 1.0 export (GDELT Event Database codebook, 1.0 daily files since April 2013).
ID, SQLDATE, ROOT, CODE, BASE, ROOTCODE = 0, 1, 25, 26, 27, 28
GTYPE, GNAME, GCC, GLAT, GLON = 49, 50, 51, 53, 54
ADDED, URL = 56, 57


def file_url(day: date) -> str:
    return DAILY_URL.format(day=day.strftime("%Y%m%d"))


def _decode(field: bytes) -> str:
    try:
        return field.decode("utf-8")
    except UnicodeDecodeError:
        return field.decode("cp1252", errors="replace")


def parse_zip(data: bytes) -> list[list[str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        body = z.read(z.namelist()[0])
    rows = []
    for line in body.split(b"\n"):
        f = line.rstrip(b"\r").split(b"\t")
        if len(f) >= FIELDS:
            rows.append([_decode(x) for x in f[:FIELDS]])
    return rows


def _float(s: str):
    try:
        return round(float(s), 3)
    except ValueError:
        return None


def day_record(rows: list[list[str]], day: date) -> dict:
    """One file's compact record (see the module docstring)."""
    oldest = (day - timedelta(days=MAX_AGE_DAYS)).strftime("%Y%m%d")
    urls: dict[str, set] = {}
    prot: dict[str, set] = {}
    lead: dict[str, set] = {}
    riot: dict[str, set] = {}
    kinds: dict[str, dict[str, set]] = {}
    plc: dict[str, dict[str, dict]] = {}
    unplaced = 0
    skipped_old = 0
    for r in rows:
        if r[SQLDATE] < oldest:
            skipped_old += 1
            continue
        cc = places.from_fips(r[GCC])
        if not cc:
            unplaced += 1
            continue
        u = r[URL]
        urls.setdefault(cc, set()).add(u)
        if r[ROOTCODE] != PROTEST_ROOT:
            continue
        prot.setdefault(cc, set()).add(u)
        if r[ROOT] == "1":
            lead.setdefault(cc, set()).add(u)
        base = r[BASE][:3]
        if base == RIOT:
            riot.setdefault(cc, set()).add(u)
        kinds.setdefault(cc, {}).setdefault(base, set()).add(u)
        if r[GTYPE] not in COUNTRY_LEVEL and r[GNAME]:
            p = plc.setdefault(cc, {}).setdefault(r[GNAME], {"lat": _float(r[GLAT]), "lon": _float(r[GLON]),
                                                              "urls": set()})
            p["urls"].add(u)
    countries = {cc: [len(urls[cc]), len(prot.get(cc, ())), len(lead.get(cc, ())), len(riot.get(cc, ()))]
                 for cc in sorted(urls)}
    top = {}
    for cc, ps in plc.items():
        best = sorted(ps.items(), key=lambda kv: (-len(kv[1]["urls"]), kv[0]))[:TOP_PLACES]
        top[cc] = [[n, v["lat"], v["lon"], len(v["urls"])] for n, v in best]
    return {"day": day.isoformat(), "rows": len(rows), "skipped_old": skipped_old, "unplaced": unplaced,
            "countries": countries,
            "kinds": {cc: {k: len(v) for k, v in sorted(ks.items())} for cc, ks in sorted(kinds.items())},
            "places": dict(sorted(top.items()))}


# The lane's numbers (proposed 25 Nov 2026, not yet adopted; doctrine/indicators.json TP-IND-1).
WINDOW_DAYS = 7
BASELINE_DAYS = 84          # the 12 weeks before the window
MIN_BASELINE_DAYS = 56      # fewer days read than this: no baseline, never an anomaly
LIST_MIN = 10               # protest articles in 7 days for a country to be an item at all
IND1_MIN = 25               # TP-IND-1: at least this many protest articles in 7 days
IND1_RATIO = 2.0            # TP-IND-1: protest share of the country's articles at least twice its baseline share


def _sum(days: list[dict], cc: str, i: int) -> int:
    return sum((d["countries"].get(cc) or [0, 0, 0, 0])[i] for d in days)


def country_rows(days: dict[str, dict], last: date) -> tuple[list[dict], dict]:
    """Per-country records for the 7 days ending `last`, against the 84 days before. `days` maps ISO day -> record.

    Returns (records for countries with at least LIST_MIN protest articles, extra for the page)."""
    win = [days[d] for d in ((last - timedelta(days=i)).isoformat() for i in range(WINDOW_DAYS)) if d in days]
    base_keys = [(last - timedelta(days=WINDOW_DAYS + i)).isoformat() for i in range(BASELINE_DAYS)]
    base = [days[d] for d in base_keys if d in days]
    first = (last - timedelta(days=WINDOW_DAYS - 1)).isoformat()
    window = {"from": first, "to": last.isoformat(), "days_read": len(win)}
    bwin = {"from": base_keys[-1], "to": base_keys[0], "days_read": len(base)}
    ccs = sorted({cc for d in win for cc in d["countries"]})
    out, table = [], []
    for cc in ccs:
        a7, p7, l7, r7 = (_sum(win, cc, i) for i in range(4))
        ab, pb = _sum(base, cc, 0), _sum(base, cc, 1)
        share = p7 / a7 if a7 else 0.0
        bshare = pb / ab if ab else None
        enough = len(base) >= MIN_BASELINE_DAYS and len(win) == WINDOW_DAYS
        ratio = (share / bshare) if (enough and bshare) else None
        kinds: dict[str, int] = {}
        for d in win:
            for k, n in (d.get("kinds") or {}).get(cc, {}).items():
                kinds[k] = kinds.get(k, 0) + n
        pl: dict[str, list] = {}
        for d in win:
            for n, lat, lon, k in (d.get("places") or {}).get(cc, []):
                e = pl.setdefault(n, [n, lat, lon, 0])
                e[3] += k
        top = sorted(pl.values(), key=lambda e: (-e[3], e[0]))[:TOP_PLACES]
        rec = {
            "lane": "gdelt", "key": f"gdelt:{cc}", "country": cc, "window": window, "baseline_window": bwin,
            "articles_7d": a7, "protest_articles_7d": p7, "lead_protest_articles_7d": l7, "riot_articles_7d": r7,
            "protest_share_7d": round(share, 5),
            "baseline": {"articles": ab, "protest_articles": pb,
                         "protest_share": round(bshare, 5) if bshare is not None else None,
                         "protest_articles_per_week": round(pb / len(base) * 7, 2) if base else None,
                         "enough": enough},
            "share_ratio": round(ratio, 3) if ratio is not None else None,
            "kinds_7d": dict(sorted(kinds.items())),
            "places": [{"name": n, "lat": lat, "lon": lon, "protest_articles": k} for n, lat, lon, k in top],
            "daily": [[d["day"], (d["countries"].get(cc) or [0, 0])[1]] for d in sorted(win, key=lambda x: x["day"])],
            "url": CREDIT_URL,
        }
        table.append({"country": cc, "articles_7d": a7, "protest_articles_7d": p7, "share_ratio": rec["share_ratio"]})
        if p7 >= LIST_MIN:
            out.append(rec)
    extra = {"window": window, "baseline_window": bwin, "countries_with_events": len(ccs),
             "countries_listed": len(out),
             "articles_7d_all": sum(t["articles_7d"] for t in table),
             "protest_articles_7d_all": sum(t["protest_articles_7d"] for t in table)}
    return out, extra


def ind1(r: dict) -> bool:
    b = r.get("baseline") or {}
    return bool(b.get("enough") and r.get("protest_articles_7d", 0) >= IND1_MIN
                and r.get("share_ratio") is not None and r["share_ratio"] >= IND1_RATIO)
