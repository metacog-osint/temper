"""Build Temper's contract-v2 feed (tic-feed/2, GeoJSON) from the collected records.

Three lanes, one item per country per lane, kind "observation":
- gdelt: Temper's count of articles with a protest event (CAMEO root 14) placed in the country by GDELT, in the last
  7 days, against the country's own 12 weeks before. status_class "assessed" (Temper's count of a machine-coded
  dataset), source grade C3.
- wiki: views of the country's English Wikipedia article in the last 7 days against the 8 weeks before.
  "assessed" (Temper's sum of Wikimedia's own counts), source grade A1.
- unhcr: UNHCR's count of people displaced abroad from the country, and of IDPs of concern to UNHCR, at the end of
  the latest year, against the year before. "reported" (UNHCR's own figures), grade A2.
- rsf: Reporters Without Borders' World Press Freedom Index score, rank and RSF's own change from the edition
  before, shown unchanged and credited, "reported", grade B2. Always tier routine: RSF's terms bar adapting the
  index, so Temper computes no threshold, ranking or composite from it.

No probability is stated. Tier is "routine" unless an indicator's threshold is met, then "anomaly": unusual for
that place against its own past, never a warning. The thresholds are proposals (25 Nov 2026), not yet adopted:
- TP-IND-1: at least 25 protest articles in 7 days and a protest share of the country's GDELT articles at least
  twice its share over the 12 weeks before (at least 56 of those days read).
- TP-IND-2: at least 20,000 article views in 7 days and at least 2.5 times the mean week of the 8 weeks before.
- TP-IND-3: displaced abroad, or IDPs, at least 25% and at least 50,000 people above the year before.
`rule()` is the one statement of all three (the rsf lane has none); the build and `check` both call it.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))
from tic_doctrine import CONTRACT, __version__ as KIT_VERSION  # noqa: E402

from . import gdelt, places, rsf, unhcr, wiki  # noqa: E402

PROGRAM = "temper"
NAME = "Temper"
SITE = "https://temper.theintelligence.company"  # planned address; no DNS or Pages project yet
METHOD = "temper-0.2"
LANGUAGE_KEY = "https://github.com/metacog-osint/tic-doctrine/blob/main/docs/language-key.md"
CONTRACT_REV = "2.1"

SOURCES = {
    "gdelt": {"id": "gdelt-events-1-daily", "publisher": "The GDELT Project, Event Database 1.0 daily export",
              "licence": "GDELT terms: unlimited and unrestricted use and redistribution, citing the GDELT Project "
                         "with a link to gdeltproject.org",
              "independence_group": "gdelt", "source_type": "dataset",
              "descriptor": "Machine-coded CAMEO events from world news with a geocoded place; Temper counts the "
                            "distinct articles with a protest event (root code 14) placed in each country. Single "
                            "events can be misplaced or miscoded, so only counts are used."},
    "wiki": {"id": "wikimedia-pageviews", "publisher": "Wikimedia Foundation, Analytics API (page views)",
             "licence": "CC0 1.0 (Wikimedia Analytics API access policy)",
             "independence_group": "wikimedia", "source_type": "dataset",
             "descriptor": "Daily views of the country's English Wikipedia article by readers (agent 'user', known "
                           "crawlers left out), as Wikimedia counts them; Temper sums them by week."},
    "unhcr": {"id": "unhcr-population", "publisher": "UNHCR Refugee Population Statistics Database",
              "licence": "CC BY 4.0 (UNHCR terms of use for datasets, https://www.unhcr.org/terms-use-datasets): "
                         "credit UNHCR Refugee Population Statistics Database",
              "licence_url": "https://www.unhcr.org/terms-use-datasets",
              "independence_group": "unhcr", "source_type": "official statistics (UN agency)",
              "descriptor": "UNHCR's end-year count of refugees, asylum-seekers and other people in need of "
                            "international protection from each country of origin, and of internally displaced "
                            "people of concern to UNHCR."},
    "rsf": {"id": "rsf-index", "publisher": "Reporters Without Borders (RSF), World Press Freedom Index",
            "licence": "RSF's terms of use for the index: share in any format with the credit 'Reporters Without "
                       "Borders / RSForg'; no commercial use; no modification, transformation or adaptation without "
                       "RSF's consent. Shown unchanged.",
            "licence_url": rsf.TERMS_URL,
            "independence_group": "rsf", "source_type": "index (NGO expert survey and abuse tally)",
            "descriptor": "RSF's yearly score (0 to 100, higher is freer) and rank of each country's press freedom, "
                          "from its survey of journalists, academics and media specialists and its count of abuses "
                          "against journalists. Temper shows RSF's own figures and changes nothing."},
}
GRADE = {"gdelt": "C3", "wiki": "A1", "unhcr": "A2", "rsf": "B2"}
REQUIREMENT = {"gdelt": ["TP-PIR-1", "TP-EEI-1"], "wiki": ["TP-PIR-2", "TP-EEI-2"], "unhcr": ["TP-PIR-3", "TP-EEI-3"],
               "rsf": ["TP-PIR-4", "TP-EEI-4"]}
LANES = ("gdelt", "wiki", "unhcr", "rsf")


def rule(lane: str, r: dict) -> dict | None:
    """The anomaly a record meets, or None. `r` is a collected record (or an item's equivalent fields)."""
    cc = r.get("country")
    if lane == "rsf":
        return None
    if lane == "gdelt":
        if not gdelt.ind1(r):
            return None
        bw = r.get("baseline_window") or {}
        return {"indicator": "TP-IND-1",
                "baseline_ref": {"id": f"temper-gdelt-protest-share-{cc}", "type": "rolling", "version": METHOD,
                                 "window": f"{bw.get('from')} to {bw.get('to')}: the 12 weeks before the last 7 days"}}
    if lane == "wiki":
        if not wiki.ind2(r):
            return None
        bw = r.get("baseline_window") or {}
        return {"indicator": "TP-IND-2",
                "baseline_ref": {"id": f"temper-wiki-views-{cc}", "type": "rolling", "version": METHOD,
                                 "window": f"{bw.get('from')} to {bw.get('to')}: the 8 weeks before the last 7 days"}}
    hit = unhcr.ind3(r)
    if not hit:
        return None
    return {"indicator": "TP-IND-3", "measures": hit,
            "baseline_ref": {"id": f"temper-unhcr-{cc}", "type": "fixed", "version": METHOD,
                             "window": f"end of {int(r['year']) - 1}"}}


def item_id(key: str) -> str:
    lane = key.split(":", 1)[0]
    return f"TP-{lane.upper()}-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:10]}"


def _geometry(cc: str):
    p = places.point(cc)
    return {"type": "Point", "coordinates": [p[1], p[0]]} if p else None


def _num(n) -> str:
    return f"{int(n):,}" if n is not None else "unknown"


def _x(v) -> str:
    return f"{v:.1f} times" if v is not None else "an unknown multiple of"


def _pct(x) -> str:
    return "unknown" if x is None else f"{'+' if x >= 0 else ''}{x * 100:.0f}%"


def _d(day: str) -> str:
    from datetime import date
    x = date.fromisoformat(day)
    return f"{x.day} {x.strftime('%b %Y')}"


def title(r: dict) -> str:
    n = places.name(r["country"])
    if r["lane"] == "gdelt":
        return f"Protest reporting, {n}: {_num(r['protest_articles_7d'])} articles in 7 days"
    if r["lane"] == "wiki":
        return f"Attention, {n}: {_num(r['views_7d'])} Wikipedia views in 7 days"
    if r["lane"] == "rsf":
        v = r["press_freedom"]
        return (f"Press freedom, {n}: RSF {v['edition']} score {rsf.en(v['score'])}, rank {v['rank']} of "
                f"{v['ranked']}")
    return f"Displacement from {n}, end of {r['year']}"


def rsf_summary(n: str, v: dict) -> str:
    y = v["edition"]
    s = (f"Reporters Without Borders (RSF) gives {n} a score of {rsf.en(v['score'])} out of 100 and rank {v['rank']} "
         f"of {v['ranked']} in its {y} World Press Freedom Index.")
    if v.get("score_prev") and v.get("rank_prev"):
        s += (f" In the {y - 1} edition the score was {rsf.en(v['score_prev'])} and the rank {v['rank_prev']}; RSF "
              f"lists the change as {rsf.en(v['score_evolution'])} in score and {v['rank_evolution']} in rank.")
    else:
        s += f" RSF lists no figures for {n} in the {y - 1} edition."
    s += (" A higher score means more press freedom. The figures are RSF's own, shown unchanged "
          f"(credit: {rsf.CREDIT}; non-commercial use).")
    return s


def summary(r: dict) -> str:
    n = places.name(r["country"])
    lane = r["lane"]
    if lane == "gdelt":
        w, b = r["window"], r["baseline"]
        bits = [f"From {_d(w['from'])} to {_d(w['to'])}, GDELT coded a protest event placed in {n} in "
                f"{_num(r['protest_articles_7d'])} distinct articles, {r['protest_share_7d'] * 100:.1f}% of its "
                f"{_num(r['articles_7d'])} articles with any event placed there."]
        if b.get("enough") and b.get("protest_share") is not None:
            bits.append(f"Over the 12 weeks before, the share was {b['protest_share'] * 100:.1f}% "
                        f"(about {b['protest_articles_per_week']:,.0f} protest articles a week), so this week is "
                        f"{_x(r['share_ratio'])} that share.")
        else:
            bits.append("Fewer than 56 of the 12 weeks' days were read, so there is no baseline yet.")
        if r.get("riot_articles_7d"):
            bits.append(f"{_num(r['riot_articles_7d'])} of the articles carry a violent protest or riot (CAMEO 145).")
        if gdelt.ind1(r):
            bits.append("Unusual for the place (TP-IND-1): at least 25 articles and at least twice the usual share.")
        bits.append("GDELT's machine coding is noisy: a count of articles measures reporting of protest, not its "
                    "size.")
        return " ".join(bits)
    if lane == "wiki":
        bits = [f"Readers viewed the English Wikipedia article on {n} {_num(r['views_7d'])} times from "
                f"{_d(r['window']['from'])} to {_d(r['window']['to'])}, {_x(r['ratio'])} its mean week "
                f"({_num(round(r['mean_per_week']))}) over the 8 weeks before."]
        if wiki.ind2(r):
            bits.append("Unusual for the place (TP-IND-2): at least 20,000 views and at least 2.5 times the usual week.")
        bits.append("Views measure attention, of any cause, from English-language readers; not unrest.")
        return " ".join(bits)
    if lane == "rsf":
        return rsf_summary(n, r["press_freedom"])
    bits = [f"UNHCR counts {_num(r['displaced_abroad'])} people from {n} as refugees, asylum-seekers or others in "
            f"need of international protection at the end of {r['year']} ({_pct(r['displaced_abroad_change'])} on "
            f"the year before)"]
    if r.get("idps") is not None:
        bits[0] += f", and {_num(r['idps'])} internally displaced people of concern to UNHCR " \
                   f"({_pct(r['idps_change'])})."
    else:
        bits[0] += "."
    hit = unhcr.ind3(r)
    if hit:
        what = " and ".join({"abroad": "displaced abroad", "idps": "IDPs"}[h] for h in hit)
        bits.append(f"Unusual for the place (TP-IND-3): {what} at least 25% and 50,000 people above the year before.")
    bits.append("Yearly figures: UNHCR revises them, and moves people between categories.")
    return " ".join(bits)


def signal(r: dict, hit: dict) -> dict:
    if hit["indicator"] == "TP-IND-1":
        return {"name": "gdelt_protest_share_7d", "value": r["protest_share_7d"], "unit": "share of articles",
                "expected": r["baseline"]["protest_share"], "tail": "high", "baseline_n": r["baseline_window"]["days_read"]}
    if hit["indicator"] == "TP-IND-2":
        return {"name": "wikipedia_views_7d", "value": r["views_7d"], "unit": "views", "expected": r["mean_per_week"],
                "tail": "high", "baseline_n": wiki.BASELINE_WEEKS}
    k = "displaced_abroad" if "abroad" in hit["measures"] else "idps"
    return {"name": f"unhcr_{k}", "value": r[k], "unit": "people", "expected": r[f"{k}_prior_year"], "tail": "high",
            "baseline_n": 1}


def _midnight(day: str) -> str:
    return f"{day[:10]}T00:00:00Z"


def _end(day: str) -> str:
    return f"{day[:10]}T23:59:59Z"


def feature(r: dict, generated: str) -> dict:
    lane = r["lane"]
    src = dict(SOURCES[lane])
    src.update({"url": r["url"], "grade": GRADE[lane], "accessed_at": generated, "title": title(r)})
    iid = item_id(r["key"])
    hit = rule(lane, r)
    if lane == "unhcr":
        times = {"event_start": f"{r['year']}-01-01T00:00:00Z", "event_end": f"{r['year']}-12-31T23:59:59Z"}
        as_of = f"{r['year']}-12-31T00:00:00Z"
    elif lane == "rsf":
        # The index is RSF's reading of the year before publication (published each spring); the edition's own
        # year is what RSF names it by.
        times = {"event_start": f"{int(r['year']) - 1}-01-01T00:00:00Z", "event_end": f"{r['year']}-12-31T23:59:59Z"}
        as_of = r.get("retrieved_at") or generated
    else:
        times = {"event_start": _midnight(r["window"]["from"]), "event_end": _end(r["window"]["to"])}
        as_of = _end(r["window"]["to"])
    props = {
        "contract": CONTRACT, "id": iid, "subject_id": iid, "program": PROGRAM, "kind": "observation",
        "tier": "anomaly" if hit else "routine",
        "status": "actual", "msg_type": "new", "human_review": "none", "us_person_data": "none",
        "status_class": "reported" if lane in ("unhcr", "rsf") else "assessed",
        "product_category": "baseline" if lane == "rsf" else "current",
        "published_at": generated, "title": title(r), "summary": summary(r),
        "data_as_of": as_of, "countries": [r["country"]], "precision_class": "country", "coverage_fraction": 1.0,
        "pmesii_pt": {"wiki": ["social", "information"], "rsf": ["information", "political"]}.get(lane, ["social"]),
        "ie_aspect": {"wiki": ["informational", "human"], "rsf": ["informational"]}.get(lane, ["human"]),
        "ascope": ["organizations", "people"] if lane == "rsf" else ["people", "events"],
        "requirement_ids": REQUIREMENT[lane], "method_version": METHOD,
        "sources": [src], "visual": {"type": "page", "url": f"{SITE}/#{iid}"}, **times,
    }
    if lane == "unhcr":
        props["data_as_of_precision"] = "day"
        props["displacement"] = {k: r.get(k) for k in (
            "year", "displaced_abroad", "displaced_abroad_prior_year", "displaced_abroad_change", "idps",
            "idps_prior_year", "idps_change")}
    elif lane == "rsf":
        props["press_freedom"] = dict(r["press_freedom"])
    elif lane == "gdelt":
        props["protest"] = {k: r.get(k) for k in (
            "window", "baseline_window", "articles_7d", "protest_articles_7d", "lead_protest_articles_7d",
            "riot_articles_7d", "protest_share_7d", "baseline", "share_ratio", "kinds_7d", "places")}
    else:
        props["attention"] = {k: r.get(k) for k in (
            "article", "window", "baseline_window", "views_7d", "mean_per_week", "ratio", "enough")}
    if hit:
        props["baseline_ref"] = hit["baseline_ref"]
        props["signal"] = signal(r, hit)
    if props["data_as_of"] > generated:
        props["data_as_of"] = generated
        props.pop("data_as_of_precision", None)
    return {"type": "Feature", "geometry": _geometry(r["country"]), "properties": props}


def health(lanes: dict) -> dict:
    out = {}
    for lane, src in SOURCES.items():
        st = lanes.get(lane) or {}
        ok, failed = st.get("status") == "ok", st.get("status") == "failed"
        n = st.get("items") or 0
        if ok:
            detail = f"{n} items" + (" (last good copy, not read on this run)" if st.get("from_previous") else "")
        elif failed:
            detail = (f"not read; {n} items from the last good copy" if st.get("from_previous")
                      else "not read; no earlier copy, so no items")
        else:
            detail = "not run yet"
        out[src["id"]] = {
            "state": "up" if ok else "failing", "last_ok": st.get("fetched_at"),
            "last_error": st.get("error") if failed else None,
            "failures": int(st.get("failures") or 0) if (ok or failed) else 0,
            "checked_at": st.get("failed_at") if failed else st.get("fetched_at"),
            "detail": detail, "lane": lane, "data_as_of": st.get("data_as_of"),
        }
    return out


def in_feed(r: dict) -> bool:
    """Which records become items: protest counts of at least 10 articles, attention rises, and displacement of at
    least 10,000 people (each lane already applies its floor; attention also needs its listing rule)."""
    return r["lane"] != "wiki" or wiki.listed(r)


def build_feed(records: list[dict], generated: str, health_record: dict | None = None) -> dict:
    feats = [feature(r, generated) for r in records if in_feed(r)]
    press = any(r["lane"] == "rsf" for r in records)
    feats.sort(key=lambda f: (f["properties"]["tier"] == "anomaly", f["properties"]["data_as_of"],
                              f["properties"]["id"]), reverse=True)
    doc = {
        "type": "FeatureCollection", "contract": CONTRACT, "contract_rev": CONTRACT_REV, "kit": KIT_VERSION,
        "program": PROGRAM, "generated_at": generated, "method_version": METHOD,
        "licence": ("Temper's own text: CC BY 4.0 (The Intelligence Company). Each item keeps its source's terms: "
                    "GDELT Project, free use and redistribution with a citation and link to gdeltproject.org; "
                    "Wikimedia page views, CC0 1.0; UNHCR Refugee Population Statistics Database, CC BY 4.0 "
                    "(https://www.unhcr.org/terms-use-datasets), figures as published with Temper's changes added."
                    + (" RSF World Press Freedom Index: shared unchanged under RSF's terms (credit 'Reporters Without "
                       "Borders / RSForg', no commercial use, no modification without RSF's consent)." if press else "")),
        "attribution": ("Temper, The Intelligence Company. Sources: The GDELT Project (https://www.gdeltproject.org/); "
                        "Wikimedia Foundation page views; UNHCR Refugee Population Statistics Database"
                        + (f"; {rsf.CREDIT}." if press else ".")),
        "language_key": LANGUAGE_KEY,
        "note": ("Measurements only: no probability, no warning. Tier anomaly marks a count unusual for that place "
                 "against its own past (TP-IND-1 to TP-IND-3), not a warning. Protest counts are of articles GDELT "
                 "machine-coded, not of protests or protesters; page views measure attention of any cause; "
                 "displacement figures are UNHCR's yearly counts; press-freedom items are RSF's own yearly index "
                 "figures, unchanged and always tier routine."),
    }
    if health_record is not None:
        doc["health"] = health_record
    doc["features"] = feats
    return doc
