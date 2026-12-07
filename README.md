# Temper

Where protest reporting, public attention and displacement are unusual for the place. A program of The Intelligence
Company, family Society, feeding COP. **First version, 25 Nov 2026: not live.** Planned at
https://temper.theintelligence.company.

| Lane | Source | Measure | Indicator (proposed) |
|---|---|---|---|
| `gdelt` | GDELT Event Database 1.0 daily export | Share of a country's articles with a CAMEO 14 protest event, 7 days against the 12 weeks before | TP-IND-1: ≥25 protest articles and ≥2× the usual share |
| `wiki` | Wikimedia Analytics API, English Wikipedia, readers only | Views of the country's article, 7 days against the mean week of the 8 before | TP-IND-2: ≥2.5× and ≥20,000 views |
| `unhcr` | UNHCR Refugee Population Statistics API | Displaced abroad (refugees + asylum-seekers + other in need of international protection) and IDPs, by origin, latest year against the year before | TP-IND-3: ≥25% and ≥50,000 more |
| `rsf` | RSF World Press Freedom Index, yearly CSV | RSF's score, rank and change from the edition before, shown unchanged and credited "Reporters Without Borders / RSForg" (non-commercial, no modification) | none: always routine |

Press freedom (TP-PIR-4) is RSF's own index, unchanged. Civil-society pressure is **not collected**: every source
checked needs permission or a key (doctrine/sources.json lists each with its terms). The thresholds above are proposals, not yet adopted.

## Run it

```
python -m unittest discover -s tests
python doctrine/kit/tic.py registers doctrine && python doctrine/kit/tic.py kitcheck
python tools/temper.py collect      # live; GDELT_MAX_FILES / GDELT_BUDGET_S cap the first GDELT read
python tools/temper.py build        # site/ from data/snapshot.json
python tools/temper.py check        # registers, feed linter, rule recomputed, terms scan
```

No source needs a key. The User-Agent is generic (set `TEMPER_UA` to change it). Raw replies stay in `data/raw/`,
which is never committed or published.

## Layout

- `temper/`: the lanes (`gdelt.py`, `wiki.py`, `unhcr.py`), places and codes, the feed (`feed.py`, tic-feed/2).
- `tools/temper.py`: collect, build, check.
- `doctrine/`: requirements, indicators, sources, assumptions, method; `doctrine/kit/` is the vendored kit 0.6.12.
- `site_src/`: the static page (Cloudflare Pages), strict CSP in `_headers`.
- `history/`: append-only GDELT day counts and feed history.
- `.github/workflows/update.yml`: every 6 hours; deploys only once the Pages secrets exist.

## Before launch

1. Create `metacog-osint/temper`, push this history, add the Cloudflare Pages project `temper`, the DNS name and the
   secrets `CLOUDFLARE_PAGES_TOKEN` / variable `CLOUDFLARE_ACCOUNT_ID`.
2. Set or change TP-IND-1 to TP-IND-3 (`doctrine/indicators.json`).
3. Decide TP-ASM-1: Watchfloor owns GDELT's 15-minute files; Temper reads the 1.0 daily files only.
4. Merge the registry, hub and COP pull requests, COP last.

Licences: NOTICE.
