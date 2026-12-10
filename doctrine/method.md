# Method: Temper, temper-0.1

## What it measures
Three lanes, each read from a public, keyless source, each country against its own past:

- **Protest reporting** (GDELT Event Database 1.0, daily export). For each country, the distinct news articles in
  which GDELT coded a protest event (CAMEO root code 14: demonstrations, hunger strikes, strikes and boycotts,
  blockades, violent protests and riots) placed in that country, in the last 7 days, and their share of all the
  articles with any event placed there. The 12 weeks before are the country's baseline. Up to five places below
  country level are shown with GDELT's coordinates. Events dated more than two days before the file are references
  to the past and are skipped. A country is an item when it has at least 10 protest articles in the week.
- **Attention** (Wikimedia page views). Daily views of each country's English Wikipedia article by readers (agent
  "user"), in the last 7 days against the mean week of the 8 weeks before. Wikimedia publishes a day's views the day
  after, so the window ends two days before the run. A country is an item when its week is at least 1.5 times the
  baseline and at least 10,000 views.
- **Displacement** (UNHCR Refugee Population Statistics Database). For each country of origin, at the end of the
  latest year UNHCR publishes: people displaced abroad (refugees, asylum-seekers and other people in need of
  international protection, summed because UNHCR moved people between them) and internally displaced people of
  concern to UNHCR, against the year before. A country is an item when either figure is at least 10,000.

Protest and attention items are Temper's own counts of a publisher's data (status assessed); displacement items are
UNHCR's figures (status reported). Nothing here is a judgment, a probability or a warning.

## How unusual for this place
The thresholds below were **proposed on 25 Nov 2026 and are not yet adopted**; until they are, they are provisional.

- **TP-IND-1, protest.** At least 25 protest articles in 7 days, and a protest share at least twice the country's
  share over the 84 days before. A share, not a count, so a week when a country is simply in the news more does not
  count as protest. Needs at least 56 baseline days read.
- **TP-IND-2, attention.** At least 20,000 views in 7 days and at least 2.5 times the mean week of the 8 weeks
  before.
- **TP-IND-3, displacement.** Displaced abroad, or IDPs, at least 25% and at least 50,000 people above the year
  before.

## What it cannot show
- GDELT counts articles, not protests or protesters: one large protest reported once counts less than a small one
  reported widely. Its machine coding is noisy (a strike notice, a sports "clash"); a share against the place's own
  past dampens that, it does not remove it. GDELT reads mostly online news, more of some countries than others.
- Page views measure attention from English Wikipedia's readers, of any cause. A national election, a disaster or a
  football match raises them as surely as unrest.
- UNHCR's figures are yearly and revised. IDPs here are those of concern to UNHCR, not every IDP: IDMC's totals
  are larger, and UNHCR's copy of them (its idmc endpoint) is third-party data that UNHCR's terms do not let Temper
  reuse.
- **Press freedom is RSF's reading, shown unchanged.** RSF's World Press Freedom Index scores each country yearly
  from a survey of journalists, academics and media specialists and a tally of abuses. RSF's terms for the index
  allow sharing it with the credit "Reporters Without Borders / RSForg", for non-commercial use and without
  modification, so Temper shows each score, rank and RSF's own change exactly as in RSF's CSV (decimal commas shown
  as points in prose and on the page), computes no threshold, ranking or composite from them, and never marks a
  press-freedom item unusual. `check` fails a feed whose figures differ from the record or that lacks the credit.
  The index is yearly (each spring); until the new edition is posted the lane shows the one before.
- **Civil-society pressure is not measured in this version.** CPJ's API is unavailable and its data is
  no-derivatives; Freedom House allows non-commercial use with no data-file terms; CIVICUS's licence may not cover
  its ratings; V-Dem is yearly and ShareAlike. Each needs a decision or the publisher's answer (sources.json).
- Not read: ACLED (account, non-commercial, no direct access to its content), IOM DTM (key, no licence found), IDMC
  (account, licence not confirmed).

## Collection
Every six hours. GDELT's day records (counts only) are kept append-only in `history/gdelt-days.jsonl`, so the
baseline survives a lost cache. Wikimedia's and UNHCR's replies are kept on the runner, hashed, never published.
Each lane fails on its own and keeps its last good copy, and the page says so.
