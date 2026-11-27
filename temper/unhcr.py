"""Displacement lane: UNHCR's Refugee Population Statistics Database (api.unhcr.org/population/v1/).

`population/?year=Y&coo_all=true&cf_type=ISO` gives, per country of origin, the people UNHCR counts at the end of
year Y: refugees, asylum-seekers, other people in need of international protection (oip, since 2022), internally
displaced people of concern to UNHCR (idps), and others. CC BY 4.0 (unhcr.org/terms-use-datasets, read 25 Nov
2026): credit "UNHCR Refugee Population Statistics Database" and link the terms. Keyless; no rate limit stated.

Temper reads the latest year UNHCR publishes and the year before, for each country of origin:
- displaced abroad = refugees + asylum-seekers + oip (UNHCR moved many Afghans and Venezuelans from refugees to oip
  between categories, so the sum is compared, not the parts),
- idps as UNHCR reports them (UNHCR's own figures for the IDPs it protects or assists, not IDMC's totals).
The figures are yearly (end-year, published each June), so this lane changes once a year.
"""
from __future__ import annotations

import json

from . import iso

API = "https://api.unhcr.org/population/v1/population/?limit=1000&page={page}&year={year}&coo_all=true&cf_type=ISO"
PAGE_URL = "https://www.unhcr.org/refugee-statistics/"
TERMS_URL = "https://www.unhcr.org/terms-use-datasets"
FIELDS = ("refugees", "asylum_seekers", "oip", "idps", "returned_refugees", "returned_idps", "stateless", "ooc")

# Proposed 25 Nov 2026, not yet adopted (doctrine/indicators.json TP-IND-3).
LIST_MIN = 10000        # an item: at least this many displaced abroad or IDPs in the latest year
IND3_RISE = 0.25        # TP-IND-3: at least 25% above the year before ...
IND3_ADD = 50000        # ... and at least this many more people


def _n(v) -> int | None:
    if v in (None, "-", ""):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse(body: bytes) -> tuple[list[dict], int]:
    d = json.loads(body)
    return d.get("items") or [], int(d.get("maxPages") or 1)


def rows_by_origin(items: list[dict]) -> dict[str, dict]:
    out = {}
    for it in items:
        cc = iso.a2(it.get("coo_iso") or it.get("coo"))
        if not cc:
            continue
        r = out.setdefault(cc, {f: None for f in FIELDS})
        for f in FIELDS:
            v = _n(it.get(f))
            if v is not None:
                r[f] = (r[f] or 0) + v
    return out


def abroad(r: dict | None) -> int | None:
    if not r:
        return None
    parts = [r.get("refugees"), r.get("asylum_seekers"), r.get("oip")]
    return sum(p or 0 for p in parts) if any(p is not None for p in parts) else None


def change(now: int | None, prev: int | None) -> float | None:
    return round((now - prev) / prev, 4) if (now is not None and prev) else None


def build(latest: list[dict], prior: list[dict], year: int) -> tuple[list[dict], dict]:
    a, b = rows_by_origin(latest), rows_by_origin(prior)
    recs = []
    for cc in sorted(a):
        r, p = a[cc], b.get(cc)
        ab, abp = abroad(r), abroad(p)
        idp, idpp = r.get("idps"), (p or {}).get("idps")
        if max(ab or 0, idp or 0) < LIST_MIN:
            continue
        recs.append({"lane": "unhcr", "key": f"unhcr:{cc}:{year}", "country": cc, "year": year,
                     "displaced_abroad": ab, "displaced_abroad_prior_year": abp,
                     "displaced_abroad_change": change(ab, abp),
                     "idps": idp, "idps_prior_year": idpp, "idps_change": change(idp, idpp),
                     "figures": r, "figures_prior_year": p, "url": PAGE_URL})
    extra = {"year": year, "origins_read": len(a), "origins_listed": len(recs),
             "displaced_abroad_total": sum(abroad(x) or 0 for x in a.values()),
             "idps_total": sum(x.get("idps") or 0 for x in a.values())}
    return recs, extra


def _rise(now, prev) -> bool:
    return bool(now is not None and prev and now >= prev * (1 + IND3_RISE) and now - prev >= IND3_ADD)


def ind3(r: dict) -> list[str]:
    """Which measures meet TP-IND-3: 'abroad', 'idps', both or neither."""
    out = []
    if _rise(r.get("displaced_abroad"), r.get("displaced_abroad_prior_year")):
        out.append("abroad")
    if _rise(r.get("idps"), r.get("idps_prior_year")):
        out.append("idps")
    return out
