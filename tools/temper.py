"""Temper CLI: collect, build and check.

    python tools/temper.py collect               # read every lane, write data/snapshot.json
    python tools/temper.py collect --only wiki   # one or more lanes; the rest keep their last copy
    python tools/temper.py build                 # build site/ from data/snapshot.json
    python tools/temper.py check                 # registers, feed linter, rule recomputation, terms scan

collect never falls back to made-up data. A lane that fails keeps its last good copy (from_previous) or stays
empty, and the snapshot's "lanes" block says which. All four sources are keyless.

The protest lane's day records are kept append-only in history/gdelt-days.jsonl (counts only), so the 12-week
baseline survives a lost cache. On a first run it reads up to GDELT_MAX_FILES daily files (default 100) within
GDELT_BUDGET_S seconds (default 480); a lane short of 56 baseline days publishes counts but never an anomaly.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "doctrine" / "kit" / "python"))

from temper import feed, fetch, gdelt, places, rsf, unhcr, wiki  # noqa: E402
from tic_doctrine import contract, registers  # noqa: E402
from tic_doctrine.lint import check_header  # noqa: E402

LANES = list(feed.LANES)
DAYS_FILE = "history/gdelt-days.jsonl"


def _today(now: str) -> date:
    return datetime.fromisoformat(now.replace("Z", "+00:00")).date()


def _is_404(exc: Exception) -> bool:
    return isinstance(exc, urllib.error.HTTPError) and exc.code == 404


def load_days(root: Path) -> dict[str, dict]:
    p = root / DAYS_FILE
    out = {}
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line)
                out[d["day"]] = d
    return out


def _append_day(root: Path, rec: dict) -> None:
    p = root / DAYS_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")


def _lane_gdelt(root, raw_dir, now, getter):
    today = _today(now)
    days = load_days(root)
    need = gdelt.WINDOW_DAYS + gdelt.BASELINE_DAYS
    budget = float(os.environ.get("GDELT_BUDGET_S", "480"))
    max_files = int(os.environ.get("GDELT_MAX_FILES", "100"))
    t0, read, recs = time.monotonic(), 0, []
    last = today - timedelta(days=1)
    # Yesterday's file appears early each morning (UTC); until then the window ends the day before.
    if last.isoformat() not in days:
        try:
            body, rec = fetch.fetch("gdelt-events-1-daily", gdelt.file_url(last), None, "zip", timeout=180,
                                    getter=getter)
            recs.append(rec)
            d = gdelt.day_record(gdelt.parse_zip(body), last)
            d.update({"file": rec["url"], "sha256": rec["sha256"], "bytes": rec["bytes"]})
            _append_day(root, d)
            days[d["day"]] = d
            read += 1
        except Exception as exc:  # noqa: BLE001
            if not _is_404(exc):
                raise
            last = last - timedelta(days=1)
    wanted = [last - timedelta(days=i) for i in range(need)]
    missing = [d for d in wanted if d.isoformat() not in days]
    gaps = []
    for d in missing:
        if read >= max_files or time.monotonic() - t0 > budget:
            break
        try:
            body, rec = fetch.fetch("gdelt-events-1-daily", gdelt.file_url(d), None, "zip", timeout=180,
                                    getter=getter)
        except Exception as exc:  # noqa: BLE001
            if _is_404(exc):
                gaps.append(d.isoformat())
                continue
            raise
        recs.append(rec)
        rec_d = gdelt.day_record(gdelt.parse_zip(body), d)
        rec_d.update({"file": rec["url"], "sha256": rec["sha256"], "bytes": rec["bytes"]})
        _append_day(root, rec_d)
        days[rec_d["day"]] = rec_d
        read += 1
    if last.isoformat() not in days:
        raise ValueError(f"no GDELT daily file for {last.isoformat()} or the day after")
    records, extra = gdelt.country_rows(days, last)
    extra.update({"files_read_this_run": read, "missing_files": gaps,
                  "days_still_missing": sum(1 for d in wanted if d.isoformat() not in days)})
    if extra["articles_7d_all"] < 1000:
        raise ValueError("fewer than 1,000 articles in 7 days: GDELT's files look wrong")
    return {"records": records, "extra": extra, "data_as_of": f"{last.isoformat()}T23:59:59Z"}, recs


_sleep = time.sleep
WIKI_PAUSE_S = 1.0       # one request a second (232 articles take about 4 minutes)
WIKI_MAX_429 = 3         # Wikimedia's "too many requests": stop after this many instead of hammering on
WIKI_RETRY_CAP_S = 120   # longest Retry-After honoured


def _retry_after(exc: Exception) -> float:
    h = getattr(exc, "headers", None)
    try:
        v = float(h.get("Retry-After")) if h is not None else 30.0
    except (TypeError, ValueError):
        v = 30.0
    return max(1.0, min(v, WIKI_RETRY_CAP_S))


def _lane_wiki(root, raw_dir, now, getter):
    first, last = wiki.span(_today(now))
    records, recs, missing, errors, strikes = [], [], [], 0, 0
    for cc in places.attention_countries():
        while True:
            try:
                body, rec = fetch.fetch("wikimedia-pageviews", wiki.url(cc, first, last), raw_dir, "json",
                                        timeout=30, getter=getter, gz=True)
                break
            except Exception as exc:  # noqa: BLE001
                if _is_404(exc):
                    missing.append(cc)
                    body = None
                    break
                if getattr(exc, "code", None) == 429:
                    strikes += 1
                    if strikes >= WIKI_MAX_429:
                        raise
                    _sleep(_retry_after(exc))   # honour Retry-After, then try this article again
                    continue
                errors += 1
                if errors > 20:
                    raise
                body = None
                break
        if body is None:
            continue
        recs.append(rec)
        records.append(wiki.record(cc, wiki.parse(body), first, last))
        if getter is None:
            _sleep(WIKI_PAUSE_S)   # one request at a time, as Wikimedia asks
    if len(records) < 150:
        raise ValueError(f"only {len(records)} articles read ({len(missing)} not found, {errors} errors)")
    extra = {"window_to": last.isoformat(), "articles_read": len(records), "not_found": missing,
             "errors": errors, "listed": sum(1 for r in records if wiki.listed(r))}
    return {"records": records, "extra": extra, "data_as_of": f"{last.isoformat()}T23:59:59Z"}, recs


def _unhcr_year(year, raw_dir, getter):
    items, recs, page, pages = [], [], 1, 1
    while page <= pages and page <= 20:
        body, rec = fetch.fetch("unhcr-population", unhcr.API.format(page=page, year=year), raw_dir, "json",
                                timeout=90, getter=getter, gz=True)
        recs.append(rec)
        got, pages = unhcr.parse(body)
        items += got
        page += 1
    return items, recs


def _lane_unhcr(root, raw_dir, now, getter):
    today = _today(now)
    year, latest, recs = None, [], []
    # UNHCR answers for a year with mid-year figures before its end-year figures are out, so a year is asked for
    # from July of the next one.
    newest = today.year - (1 if today.month >= 7 else 2)
    for y in (newest, newest - 1):
        latest, r = _unhcr_year(y, raw_dir, getter)
        recs += r
        if len(latest) >= 100:
            year = y
            break
    if year is None:
        raise ValueError("UNHCR returned fewer than 100 origins for either of the last two years")
    prior, r = _unhcr_year(year - 1, raw_dir, getter)
    recs += r
    records, extra = unhcr.build(latest, prior, year)
    return {"records": records, "extra": extra, "data_as_of": f"{year}-12-31T00:00:00Z"}, recs


def _lane_rsf(root, raw_dir, now, getter):
    """This year's edition, or last year's while this year's is not posted (404). The CSV is kept raw like every
    other reply; the records carry RSF's own strings."""
    today = _today(now)
    for year in (today.year, today.year - 1):
        try:
            body, rec = fetch.fetch("rsf-index", rsf.URL.format(year=year), raw_dir, "csv", timeout=60, getter=getter)
        except Exception as exc:  # noqa: BLE001
            if _is_404(exc):
                continue
            raise
        ed = rsf.parse(body, year)
        if ed["ranked"] < rsf.MIN_RANKED:
            raise ValueError(f"RSF's {year} file has {ed['ranked']} rows, fewer than {rsf.MIN_RANKED}")
        records, extra = rsf.build(ed)
        for r in records:
            r["retrieved_at"] = rec["fetched_at"]
        extra.update({"file": rec["url"], "sha256": rec["sha256"], "bytes": rec["bytes"]})
        return {"records": records, "extra": extra, "data_as_of": rec["fetched_at"]}, [rec]
    raise ValueError(f"no RSF index file for {today.year} or {today.year - 1}")


LANE_FN = {"gdelt": _lane_gdelt, "wiki": _lane_wiki, "unhcr": _lane_unhcr, "rsf": _lane_rsf}


def collect(root: Path = ROOT, getter=None, only: list[str] | None = None, now: str | None = None) -> dict:
    data_dir = root / "data"
    raw_dir = data_dir / "raw"
    snap_path = data_dir / "snapshot.json"
    prev = json.loads(snap_path.read_text(encoding="utf-8")) if snap_path.exists() else {}
    now = now or fetch.now_utc()
    snap = {"generated_at": now, "method_version": feed.METHOD, "lanes": {}, "records": {}, "extra": {}}
    for lane in LANES:
        prev_lane = (prev.get("lanes") or {}).get(lane) or {}
        keep = lambda: ((prev.get("records") or {}).get(lane, []), (prev.get("extra") or {}).get(lane, {}))  # noqa: E731
        if only and lane not in only:
            snap["records"][lane], snap["extra"][lane] = keep()
            snap["lanes"][lane] = {**prev_lane, "from_previous": True} if prev_lane else {"status": "not run"}
            continue
        try:
            result, recs = LANE_FN[lane](root, raw_dir, now, getter)
            snap["records"][lane] = result["records"]
            snap["extra"][lane] = result["extra"]
            snap["lanes"][lane] = {"status": "ok", "fetched_at": now, "from_previous": False,
                                   "items": len(result["records"]), "failures": 0,
                                   "data_as_of": result.get("data_as_of"), "fetches": len(recs)}
        except Exception as exc:  # noqa: BLE001
            had = bool(prev_lane.get("fetched_at"))
            snap["records"][lane], snap["extra"][lane] = keep() if had else ([], {})
            snap["lanes"][lane] = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"[:300],
                                   "failed_at": now, "from_previous": had, "fetched_at": prev_lane.get("fetched_at"),
                                   "data_as_of": prev_lane.get("data_as_of"), "items": len(snap["records"][lane]),
                                   "failures": int(prev_lane.get("failures") or 0) + 1}
    data_dir.mkdir(parents=True, exist_ok=True)
    snap_path.write_text(json.dumps(snap, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return snap


def all_records(snap: dict) -> list[dict]:
    return [r for lane in LANES for r in (snap.get("records") or {}).get(lane, [])]


def page_data(snap: dict, records: list[dict]) -> dict:
    rows = []
    for r in records:
        hit = feed.rule(r["lane"], r)
        rows.append({"id": feed.item_id(r["key"]), **{k: v for k, v in r.items() if k != "key"},
                     "summary": feed.summary(r), "in_feed": feed.in_feed(r),
                     "unusual": hit["indicator"] if hit else None})
    ccs = sorted({r["country"] for r in records})
    return {"generated_at": snap["generated_at"], "method_version": snap["method_version"], "name": feed.NAME,
            "lanes": snap["lanes"], "extra": snap.get("extra") or {}, "items": rows,
            "country_names": {c: places.name(c) for c in ccs}}


def build_site(root: Path = ROOT, snapshot: dict | None = None) -> dict[str, str]:
    snap_path = root / "data" / "snapshot.json"
    if snapshot is None:
        if not snap_path.exists():
            raise SystemExit("No data/snapshot.json. Run `python tools/temper.py collect` first; "
                             "Temper does not build from made-up data.")
        snapshot = json.loads(snap_path.read_text(encoding="utf-8"))
    snap = snapshot
    records = all_records(snap)
    feed_doc = feed.build_feed(records, snap["generated_at"], feed.health(snap.get("lanes") or {}))

    def dump(obj) -> str:
        return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"

    files = {"data/feed.geojson": dump(feed_doc), "data/snapshot.json": dump(page_data(snap, records))}
    src_dir = root / "site_src"
    if src_dir.exists():
        for p in sorted(src_dir.rglob("*")):
            if p.is_file():
                files[p.relative_to(src_dir).as_posix()] = p.read_text(encoding="utf-8")
    for p in sorted((root / "doctrine").glob("*.md")):
        files[f"doctrine/{p.name}"] = p.read_text(encoding="utf-8")
    out_dir = root / "site"
    out_dir.mkdir(parents=True, exist_ok=True)
    for rel, txt in files.items():
        dest = out_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(txt, encoding="utf-8", newline="\n")
    return files


ALLOWED_URL_PREFIXES = (
    "https://www.gdeltproject.org/", "https://data.gdeltproject.org/events/", "https://en.wikipedia.org/wiki/",
    "https://wikimedia.org/api/rest_v1/", "https://doc.wikimedia.org/", "https://www.unhcr.org/",
    "https://api.unhcr.org/", "https://temper.theintelligence.company", "https://theintelligence.company",
    "https://github.com/metacog-osint/", "https://creativecommons.org/", "https://rsf.org/",
)
URL_IN_TEXT = re.compile(r"https?://[^\s\"'<>)\]\\]+")


def terms_scan(paths: list[Path]) -> list[str]:
    """Only counts and the publishers' own pages are published: no GDELT article link (a third party's page), and
    no figure UNHCR takes from another provider (its idmc endpoint)."""
    errs = []
    for p in paths:
        txt = p.read_text(encoding="utf-8")
        for m in URL_IN_TEXT.finditer(txt):
            if not m.group(0).startswith(ALLOWED_URL_PREFIXES):
                errs.append(f"{p.name}: URL outside the allowed publisher pages: {m.group(0)[:80]}")
        if '"SOURCEURL"' in txt or "/idmc" in txt:
            errs.append(f"{p.name}: a GDELT article link field or UNHCR's IDMC figures are in the published output")
    return errs


def item_rule(p: dict) -> dict | None:
    """The rule recomputed from a published item's own fields."""
    cc = (p.get("countries") or [""])[0]
    if p.get("press_freedom") is not None:
        return None
    if p.get("protest") is not None:
        return feed.rule("gdelt", {"country": cc, **p["protest"]})
    if p.get("attention") is not None:
        return feed.rule("wiki", {"country": cc, **p["attention"]})
    return feed.rule("unhcr", {"country": cc, **(p.get("displacement") or {})})


def press_check(doc: dict, page_path: Path) -> list[str]:
    """RSF's terms: its figures are shown unchanged and credited. Each press-freedom item must equal the record it
    was built from (in the page's snapshot), and the feed must carry the credit and the terms."""
    errs = []
    press = [f["properties"] for f in doc.get("features", []) if (f.get("properties") or {}).get("press_freedom")]
    if not press:
        return errs
    page = json.loads(page_path.read_text(encoding="utf-8")) if page_path.exists() else {"items": []}
    rows = {i["id"]: i for i in page.get("items", []) if i.get("lane") == "rsf"}
    for p in press:
        r = rows.get(p["id"])
        if r is None:
            errs.append(f"{p['id']}: no RSF record behind this item")
        elif p["press_freedom"] != r.get("press_freedom"):
            errs.append(f"{p['id']}: RSF's figures differ from the record (they must be shown unchanged)")
        if p.get("tier") != "routine":
            errs.append(f"{p['id']}: a press-freedom item is always tier routine")
    if rsf.CREDIT not in doc.get("attribution", ""):
        errs.append(f"terms: the feed attribution must credit '{rsf.CREDIT}'")
    if "no modification" not in doc.get("licence", ""):
        errs.append("terms: the feed licence must state RSF's no-commercial, no-modification terms")
    return errs


def stale_lanes(snap: dict, now: str | None = None, max_age_h: float = 24.0) -> list[str]:
    """Lanes serving their last good copy for longer than max_age_h (or with no good copy at all)."""
    now_dt = datetime.fromisoformat((now or fetch.now_utc()).replace("Z", "+00:00"))
    out = []
    for lane, st in (snap.get("lanes") or {}).items():
        if st.get("status") != "failed":
            continue
        fa = st.get("fetched_at")
        if not fa:
            out.append(f"{lane}: failed and has no good copy ({st.get('error')})")
            continue
        age = (now_dt - datetime.fromisoformat(fa.replace("Z", "+00:00"))).total_seconds() / 3600
        if age > max_age_h:
            out.append(f"{lane}: serving a copy from {fa}, {age / 24:.1f} days old ({st.get('error')})")
    return out


def check_all(root: Path = ROOT) -> list[str]:
    errs = registers.check(root / "doctrine")
    regs = registers.ids(root / "doctrine")
    data = root / "site" / "data"
    feed_path = data / "feed.geojson"
    if not feed_path.exists():
        return errs + ["site/data/feed.geojson is missing: run collect and build first"]
    doc = json.loads(feed_path.read_text(encoding="utf-8"))
    errs += [f"feed header: {std}: {msg}" for std, sev, msg in check_header(doc) if sev == "error"]
    for feat in doc.get("features", []):
        p = feat.get("properties") or {}
        for std, sev, msg in contract.check(feat, regs, rev=doc.get("contract_rev")):
            if sev == "error":
                errs.append(f"{p.get('id', '?')}: {std}: {msg}")
        if p.get("kind") != "observation" or p.get("tier") not in ("routine", "anomaly"):
            errs.append(f"{p.get('id')}: Temper publishes observations only, tier routine or anomaly")
        if (p.get("tier") == "anomaly") != bool(item_rule(p)):
            errs.append(f"{p.get('id')}: tier {p.get('tier')} does not match the TP-IND-1 to TP-IND-3 thresholds")
    errs += press_check(doc, data / "snapshot.json")
    published = [data / "feed.geojson", data / "snapshot.json"]
    if (data / "ended.geojson").exists():
        published.append(data / "ended.geojson")
    errs += terms_scan(published)
    return errs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Temper: protest reporting (GDELT), attention (Wikipedia page views) "
                                             "and displacement (UNHCR), each against the place's own past, and "
                                             "RSF's press-freedom index, unchanged.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--only", nargs="*", choices=LANES)
    sub.add_parser("build")
    sub.add_parser("check")
    sub.add_parser("stale", help="exit 1 when a lane has served its last good copy for more than a day")
    args = ap.parse_args(argv)
    if args.cmd == "collect":
        snap = collect(only=args.only)
        for lane, st in snap["lanes"].items():
            extra = f" ({st.get('error')})" if st.get("status") == "failed" else ""
            print(f"  {lane:6s} {st.get('status')} {st.get('items', '')}"
                  f"{' [last good copy]' if st.get('from_previous') else ''}{extra}")
        return 0 if any(s.get("status") == "ok" for s in snap["lanes"].values()) else 1
    if args.cmd == "build":
        print(f"Built site/ ({len(build_site(ROOT))} files).")
        return 0
    if args.cmd == "stale":
        snap_path = ROOT / "data" / "snapshot.json"
        late = stale_lanes(json.loads(snap_path.read_text(encoding="utf-8"))) if snap_path.exists() else []
        for m in late:
            print(f"::error::Temper lane {m}")
        print(f"Temper stale lanes: {len(late)}")
        return 1 if late else 0
    if args.cmd == "check":
        errs = check_all(ROOT)
        for e in errs[:60]:
            print("  -", e)
        print(f"Temper check: {'PASS' if not errs else f'FAIL ({len(errs)} problems)'}")
        return 1 if errs else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
