"""Offline tests: GDELT day records and weekly rows, Wikipedia attention, UNHCR displacement, the feed and check."""
from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from temper import feed, gdelt, unhcr, wiki  # noqa: E402
import importlib.util  # noqa: E402

spec = importlib.util.spec_from_file_location("temper_cli", ROOT / "tools" / "temper.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)

FIX = ROOT / "tests" / "fixtures"


def row(day: str, fips: str, root: str, base: str, url: str, gtype="4", place="Tbilisi, T'bilisi, Georgia",
        lat="41.725", lon="44.7908", is_root="1", event_day=None, eid="1") -> str:
    f = [""] * gdelt.FIELDS
    f[gdelt.ID] = eid
    f[gdelt.SQLDATE] = event_day or day
    f[gdelt.ROOT] = is_root
    f[gdelt.CODE] = base
    f[gdelt.BASE] = base
    f[gdelt.ROOTCODE] = root
    f[gdelt.GTYPE] = gtype
    f[gdelt.GNAME] = place
    f[gdelt.GCC] = fips
    f[gdelt.GLAT] = lat
    f[gdelt.GLON] = lon
    f[gdelt.ADDED] = day
    f[gdelt.URL] = url
    return "\t".join(f)


def zipped(lines: list[str], name="x.export.CSV") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(name, "\n".join(lines) + "\n")
    return buf.getvalue()


def synthetic_day(d: date, protest: int, other: int, fips="GG") -> bytes:
    s = d.strftime("%Y%m%d")
    lines = [row(s, fips, "14", "141", f"https://news.example/{s}/p{i}", eid=f"p{i}") for i in range(protest)]
    lines += [row(s, fips, "04", "042", f"https://news.example/{s}/o{i}", eid=f"o{i}") for i in range(other)]
    # filler so the lane's sanity floor (1,000 articles a week) holds
    lines += [row(s, "US", "04", "042", f"https://news.example/{s}/us{i}", gtype="1", place="United States",
                  eid=f"u{i}") for i in range(200)]
    return zipped(lines)


class GdeltTest(unittest.TestCase):
    def test_day_record(self):
        d = date(2026, 11, 24)
        lines = [
            row("20261124", "GG", "14", "141", "https://a/1"),
            row("20261124", "GG", "14", "145", "https://a/2", is_root="0"),
            row("20261124", "GG", "14", "141", "https://a/1", eid="2"),          # same article: counted once
            row("20261124", "GG", "04", "042", "https://a/3"),
            row("20261124", "RB", "14", "143", "https://a/4", place="Belgrade, Serbia (general)"),  # Belgrade
            row("20261124", "PG", "14", "141", "https://a/5"),                  # Spratly Islands: no ISO country
            row("20261124", "GG", "14", "141", "https://a/6", event_day="20251124"),  # a year ago: skipped
        ]
        rec = gdelt.day_record(gdelt.parse_zip(zipped(lines)), d)
        self.assertEqual(rec["countries"]["GE"], [3, 2, 1, 1])
        self.assertEqual(rec["countries"]["RS"], [1, 1, 1, 0])
        self.assertEqual(rec["unplaced"], 1)
        self.assertEqual(rec["skipped_old"], 1)
        self.assertEqual(rec["kinds"]["GE"], {"141": 1, "145": 1})
        self.assertEqual(rec["places"]["GE"][0][0], "Tbilisi, T'bilisi, Georgia")
        self.assertNotIn("https://a/1", json.dumps(rec))

    def _days(self, last: date, base_p: int, base_o: int, win_p: int, win_o: int, n_base=84):
        days = {}
        for i in range(7 + n_base):
            d = last - timedelta(days=i)
            p, o = (win_p, win_o) if i < 7 else (base_p, base_o)
            days[d.isoformat()] = gdelt.day_record(gdelt.parse_zip(synthetic_day(d, p, o)), d)
        return days

    def test_surge_meets_ind1(self):
        last = date(2026, 11, 24)
        recs, extra = gdelt.country_rows(self._days(last, 1, 19, 6, 14), last)
        ge = next(r for r in recs if r["country"] == "GE")
        self.assertEqual(ge["protest_articles_7d"], 42)
        self.assertAlmostEqual(ge["share_ratio"], 6.0, places=2)
        self.assertTrue(gdelt.ind1(ge))
        self.assertEqual(feed.rule("gdelt", ge)["indicator"], "TP-IND-1")

    def test_steady_or_short_baseline_is_routine(self):
        last = date(2026, 11, 24)
        recs, _ = gdelt.country_rows(self._days(last, 5, 15, 5, 15), last)
        self.assertFalse(gdelt.ind1(next(r for r in recs if r["country"] == "GE")))
        recs, _ = gdelt.country_rows(self._days(last, 1, 19, 6, 14, n_base=30), last)
        ge = next(r for r in recs if r["country"] == "GE")
        self.assertFalse(ge["baseline"]["enough"])
        self.assertIsNone(feed.rule("gdelt", ge))


class WikiTest(unittest.TestCase):
    def test_parse_recorded_reply(self):
        s = wiki.parse((FIX / "wiki_georgia_sample.json").read_bytes())
        self.assertEqual(s["2026-11-24"], 4810)
        self.assertEqual(len(s), 5)

    def test_record_and_rule(self):
        first, last = wiki.span(date(2026, 11, 26))
        self.assertEqual(last, date(2026, 11, 24))
        series = {}
        for i in range((last - first).days + 1):
            d = first + timedelta(days=i)
            series[d.isoformat()] = 5000 if (last - d).days >= 7 else 15000
        r = wiki.record("GE", series, first, last)
        self.assertEqual(r["views_7d"], 105000)
        self.assertAlmostEqual(r["ratio"], 3.0)
        self.assertTrue(wiki.ind2(r) and wiki.listed(r))
        self.assertEqual(r["url"], "https://en.wikipedia.org/wiki/Georgia_(country)")


class WikiRobustnessTest(unittest.TestCase):
    def test_missing_baseline_days_not_counted_as_zero(self):
        first, last = wiki.span(date(2026, 11, 26))
        series = {}
        for i in range((last - first).days + 1):
            d = first + timedelta(days=i)
            if i < 7:
                continue   # 7 baseline days missing
            series[d.isoformat()] = 1000 if (last - d).days >= 7 else 7000
        r = wiki.record("GE", series, first, last)
        self.assertTrue(r["enough"])
        self.assertAlmostEqual(r["mean_per_week"], 7000.0)
        self.assertAlmostEqual(r["ratio"], 7.0)

    def test_429_honours_retry_after_and_stops(self):
        calls, slept = [], []

        def getter(url, timeout):
            calls.append(url)
            raise urllib.error.HTTPError(url, 429, "Too Many", {"Retry-After": "7"}, None)
        old = cli._sleep
        cli._sleep = slept.append
        try:
            with self.assertRaises(urllib.error.HTTPError):
                cli._lane_wiki(Path(tempfile.mkdtemp()), None, "2026-11-26T00:00:00Z", getter)
        finally:
            cli._sleep = old
        self.assertEqual(len(calls), cli.WIKI_MAX_429)
        self.assertEqual(slept, [7.0] * (cli.WIKI_MAX_429 - 1))

    def test_stale_lanes(self):
        snap = {"lanes": {"wiki": {"status": "failed", "fetched_at": "2026-12-02T03:28:00Z", "error": "x"},
                          "gdelt": {"status": "failed", "fetched_at": "2026-12-09T20:00:00Z", "error": "y"},
                          "unhcr": {"status": "ok", "fetched_at": "2026-12-10T00:00:00Z"}}}
        late = cli.stale_lanes(snap, "2026-12-10T03:00:00Z")
        self.assertEqual(len(late), 1)
        self.assertTrue(late[0].startswith("wiki"))


class UnhcrTest(unittest.TestCase):
    def test_recorded_replies(self):
        a, _ = unhcr.parse((FIX / "unhcr_2025_sample.json").read_bytes())
        b, _ = unhcr.parse((FIX / "unhcr_2024_sample.json").read_bytes())
        recs, extra = unhcr.build(a, b, 2025)
        self.assertEqual([r["country"] for r in recs], ["AF"])   # Aruba is under the 10,000 floor
        af = recs[0]
        self.assertEqual(af["displaced_abroad"], 2671560 + 270007 + 1030958)
        self.assertEqual(af["displaced_abroad_prior_year"], 5766586 + 384732)
        self.assertLess(af["displaced_abroad_change"], 0)
        self.assertEqual(unhcr.ind3(af), [])

    def test_rise(self):
        r = {"displaced_abroad": 200000, "displaced_abroad_prior_year": 100000, "idps": 120000,
             "idps_prior_year": 100000, "year": 2025, "country": "SD"}
        self.assertEqual(unhcr.ind3(r), ["abroad"])
        self.assertEqual(feed.rule("unhcr", r)["indicator"], "TP-IND-3")


class EndToEnd(unittest.TestCase):
    NOW = "2026-11-26T06:00:00Z"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for d in ("doctrine", "site_src"):
            shutil.copytree(ROOT / d, self.tmp / d)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def getter(self, url, timeout):
        if "gdeltproject" in url:
            s = url.rsplit("/", 1)[1][:8]
            d = date(int(s[:4]), int(s[4:6]), int(s[6:8]))
            if d >= date(2026, 11, 25):
                raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
            surge = (date(2026, 11, 24) - d).days < 7
            return synthetic_day(d, 6 if surge else 1, 14 if surge else 19)
        if "wikimedia" in url:
            if "Georgia_%28country%29" not in url:
                raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
            first, last = wiki.span(date(2026, 11, 26))
            items = []
            for i in range((last - first).days + 1):
                d = first + timedelta(days=i)
                items.append({"timestamp": d.strftime("%Y%m%d00"), "views": 5000 if (last - d).days >= 7 else 15000})
            return json.dumps({"items": items}).encode()
        if "api.unhcr.org" in url:
            if "year=2025" in url:
                return (FIX / "unhcr_2025_sample.json").read_bytes()
            if "year=2024" in url:
                return (FIX / "unhcr_2024_sample.json").read_bytes()
            return b'{"items": [], "maxPages": 1}'
        raise AssertionError(url)

    def test_collect_build_check(self):
        snap = cli.collect(self.tmp, getter=self.getter, now=self.NOW)
        self.assertEqual(snap["lanes"]["gdelt"]["status"], "ok", snap["lanes"]["gdelt"])
        # One article read, under the 150 floor: the lane fails and says so, the others carry on.
        self.assertEqual(snap["lanes"]["wiki"]["status"], "failed")
        # UNHCR's sample holds 2 origins, under the 100 floor.
        self.assertEqual(snap["lanes"]["unhcr"]["status"], "failed")
        self.assertEqual(len(cli.load_days(self.tmp)), 91)
        ge = next(r for r in snap["records"]["gdelt"] if r["country"] == "GE")
        self.assertTrue(gdelt.ind1(ge))
        cli.build_site(self.tmp)
        errs = cli.check_all(self.tmp)
        self.assertEqual(errs, [])
        doc = json.loads((self.tmp / "site" / "data" / "feed.geojson").read_text())
        tiers = {f["properties"]["countries"][0]: f["properties"]["tier"] for f in doc["features"]}
        self.assertEqual(tiers["GE"], "anomaly")
        # A second run reads no GDELT file again.
        snap2 = cli.collect(self.tmp, getter=self.getter, now=self.NOW)
        self.assertEqual(snap2["extra"]["gdelt"]["files_read_this_run"], 0)

    def test_feed_items_from_every_lane_pass_the_contract(self):
        first, last = wiki.span(date(2026, 11, 26))
        series = {(first + timedelta(days=i)).isoformat(): (5000 if i < 56 else 15000) for i in range(63)}
        a, _ = unhcr.parse((FIX / "unhcr_2025_sample.json").read_bytes())
        b, _ = unhcr.parse((FIX / "unhcr_2024_sample.json").read_bytes())
        snap = {"generated_at": self.NOW, "method_version": feed.METHOD,
                "lanes": {k: {"status": "ok", "fetched_at": self.NOW, "items": 1} for k in feed.LANES},
                "records": {"gdelt": [], "wiki": [wiki.record("GE", series, first, last)],
                            "unhcr": unhcr.build(a, b, 2025)[0]}, "extra": {}}
        cli.build_site(self.tmp, snap)
        self.assertEqual(cli.check_all(self.tmp), [])

    def test_terms_scan_catches_an_article_link(self):
        p = self.tmp / "x.json"
        p.write_text('{"url": "https://news.example/story"}')
        self.assertTrue(cli.terms_scan([p]))


if __name__ == "__main__":
    unittest.main()
