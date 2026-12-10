# Test fixtures

- `unhcr_2025_sample.json`, `unhcr_2024_sample.json`: replies of api.unhcr.org/population/v1/population/
  (`year=2025`, `limit=2`; `yearFrom=2024&yearTo=2025`, `limit=3`; `coo_all=true&cf_type=ISO`), read in a browser on
  25 Nov 2026, unchanged. CC BY 4.0, UNHCR Refugee Population Statistics Database.
- `wiki_georgia_sample.json`: the Wikimedia per-article reply for Georgia_(country), 20 to 24 Nov 2026, agent user,
  read in a browser on 25 Nov 2026, unchanged. CC0 1.0.
- `rsf-2026-sample.csv`: six rows (header unchanged) of RSF's 2026 World Press Freedom Index CSV,
  rsf.org/sites/default/files/import_classement/2026.csv, read 6 Dec 2026, rows unchanged (cp1252, as RSF serves
  it). Includes two rows RSF keys to no ISO country (OECS, Northern Cyprus). Credit: Reporters Without Borders /
  RSForg; shared unchanged under RSF's terms, non-commercial.
- GDELT daily files are not stored: `tests/test_temper.py` writes small zips in the 1.0 export's 58-field layout
  (GDELT codebook) so each test states its own counts. No made-up data reaches a build outside the tests.
