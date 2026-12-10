"""Attention lane: daily page views of each country's English Wikipedia article (Wikimedia Analytics API).

https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/<title>/daily/<from>/<to>
Agent "user" leaves out known crawlers and automated traffic as Wikimedia marks it. CC0 1.0 (Wikimedia's access
policy, read 25 Nov 2026). The API asks for a User-Agent with contact information (the repository's address here)
and for one request at a time.

For each country: views in the last 7 days against the mean per week over the 8 weeks before. Views lag: a day's
count is published the day after, so the window ends two days before the run. A rise measures attention from
English Wikipedia's readers, of any cause (an election, a disaster, a football match), not unrest.
"""
from __future__ import annotations

import json
import urllib.parse
from datetime import date, timedelta

from . import places

API = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{title}/daily/"
       "{start}/{end}")
ARTICLE = "https://en.wikipedia.org/wiki/{title}"
WINDOW_DAYS = 7
BASELINE_WEEKS = 8
LAG_DAYS = 2

# Proposed 25 Nov 2026, not yet adopted (doctrine/indicators.json TP-IND-2).
LIST_RATIO = 1.5      # an item at all: at least 1.5 times the baseline week ...
LIST_MIN = 10000      # ... and at least this many views in the 7 days
IND2_RATIO = 2.5      # TP-IND-2: at least 2.5 times the mean week of the 8 weeks before
IND2_MIN = 20000      # TP-IND-2: and at least this many views in the 7 days


def span(today: date) -> tuple[date, date]:
    """(first, last) day read: the 7-day window and the 8 weeks before, ending LAG_DAYS before today."""
    last = today - timedelta(days=LAG_DAYS)
    return last - timedelta(days=WINDOW_DAYS * (BASELINE_WEEKS + 1) - 1), last


def url(cc: str, first: date, last: date) -> str:
    t = urllib.parse.quote(places.wiki_title(cc), safe="")
    return API.format(title=t, start=first.strftime("%Y%m%d"), end=last.strftime("%Y%m%d"))


def parse(body: bytes) -> dict[str, int]:
    """ISO day -> views."""
    out = {}
    for it in json.loads(body).get("items", []):
        ts = str(it.get("timestamp", ""))
        out[f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]}"] = int(it.get("views") or 0)
    return out


def record(cc: str, series: dict[str, int], first: date, last: date) -> dict:
    days = [(first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)]
    win, base = days[-WINDOW_DAYS:], days[:-WINDOW_DAYS]
    v7 = sum(series.get(d, 0) for d in win)
    read = sum(1 for d in base if d in series)
    vb = sum(series.get(d, 0) for d in base)
    mean = vb / read * WINDOW_DAYS if read else 0.0   # per week, over the days actually read (not missing days as 0)
    enough = read >= len(base) - 7 and all(d in series for d in win)
    ratio = v7 / mean if (enough and mean > 0) else None
    title = places.wiki_title(cc)
    return {"lane": "wiki", "key": f"wiki:{cc}", "country": cc, "article": title,
            "window": {"from": win[0], "to": win[-1]}, "baseline_window": {"from": base[0], "to": base[-1],
                                                                          "days_read": read},
            "views_7d": v7, "mean_per_week": round(mean, 1), "ratio": round(ratio, 3) if ratio is not None else None,
            "enough": enough, "daily": [[d, series.get(d)] for d in days[-28:]],
            "url": ARTICLE.format(title=urllib.parse.quote(title, safe="(),_"))}


def listed(r: dict) -> bool:
    return bool(r.get("ratio") is not None and r["ratio"] >= LIST_RATIO and r["views_7d"] >= LIST_MIN)


def ind2(r: dict) -> bool:
    return bool(r.get("enough") and r.get("ratio") is not None and r["ratio"] >= IND2_RATIO
                and r.get("views_7d", 0) >= IND2_MIN)
