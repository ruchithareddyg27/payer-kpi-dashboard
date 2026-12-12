# Health Plan KPI Dashboard

[![ci](https://github.com/ruchithareddyg27/payer-kpi-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/ruchithareddyg27/payer-kpi-dashboard/actions/workflows/ci.yml)
![dbt](https://img.shields.io/badge/dbt-1.12-FF694B?logo=dbt&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-FFF000?logo=duckdb&logoColor=black)
![GitHub Pages](https://img.shields.io/badge/live-GitHub%20Pages-222?logo=github)

**Live dashboard: https://ruchithareddyg27.github.io/payer-kpi-dashboard/**

A dbt project that turns raw claims and enrollment data into the KPIs a health plan's operations and finance teams
watch every month, published as a static dashboard. The headline and every chart caption are written from the data
during the build, so the story can't drift from the numbers.

![Dashboard](docs/dashboard.png)

## KPIs

| KPI | Definition | Model |
|---|---|---|
| Allowed / paid PMPM | Allowed (or paid) amount ÷ member months | `kpi_monthly`, `kpi_monthly_by_plan` |
| Claims per 1,000 | Claims ÷ member months × 12,000 (annualized) | `kpi_monthly` |
| Denial rate | Denied ÷ adjudicated claims | `kpi_monthly`, `kpi_denials` |
| Denials by reason | CARC code mix, with the prior-auth (CO-197) subset | `kpi_denials` |
| Adjudication speed | Median and p90 days from receipt to decision; share decided within 30 days | `kpi_turnaround` |
| Specialty mix | Share of allowed cost and denial rate by specialty, last 12 complete months | `kpi_specialty` |

**Member months** use the mid-month convention: a member counts in a month if covered on the 15th.
**Complete months** are those that ended at least 60 days before the data cutoff. Later months are still receiving
claims (run-out), so the dashboard greys them out instead of letting them look like a cost drop.

## What the data shows

The data is synthetic (`src/payer_kpi/generate.py`), built with known events so the KPIs have something real to find:

- **Prior-auth rule (Mar 2026):** MRI and CT now need prior authorization. CO-197 denials go from zero to a peak of
  6.4% of all decisions in Apr 2026, then fall to 2.1% as providers adapt.
- **Adjudication backlog (fall 2025):** the share of claims decided within 30 days drops from about 98% to 82%, and
  median days to decide doubles.
- **Plan mix:** Medicare Advantage members cost about 1.8× the commercial plans per member per month.
- **Trend and seasonality:** allowed PMPM is up 7.5% year over year, with a flu-season rise each winter.

## Model lineage

```mermaid
flowchart LR
    subgraph raw[Raw Parquet]
        r1[members] & r2[eligibility] & r3[providers] & r4[claims] & r5[claim_lines]
    end
    subgraph staging
        s1[stg_members] & s2[stg_eligibility] & s3[stg_providers] & s4[stg_claims] & s5[stg_claim_lines]
    end
    i1[int_member_months]
    subgraph marts
        d1[dim_member] & d2[dim_provider] & d3[dim_month] & f1[fct_claims] & f2[fct_member_months]
    end
    subgraph kpi
        k1[kpi_monthly] & k2[kpi_monthly_by_plan] & k3[kpi_denials] & k4[kpi_turnaround] & k5[kpi_specialty]
    end
    r1 --> s1 --> d1
    r2 --> s2 --> i1 --> f2 & d3
    r3 --> s3 --> d2 --> f1
    r4 --> s4 --> f1
    r5 --> s5 --> f1
    d1 --> f2
    f1 & f2 & d3 --> k1 & k2
    f1 --> k3 & k4
    f1 & d3 --> k5
    k1 & k2 & k3 & k4 & k5 --> dash[docs/index.html]
```

## Data tests

`dbt build` runs 43 nodes: 16 models and 27 tests. A failing test stops the build, so a broken number never reaches
the dashboard.

- **Keys:** unique and not-null keys in every staging model and mart
- **Referential integrity:** claims → members and providers, claim lines → claims, eligibility → members
- **Domains:** plan codes, claim statuses, age bands
- **Business rules** (in `tests/`):
  - a member holds one plan per month
  - paid ≤ allowed
  - claim lines reconcile to the header to the cent
  - every claim falls in a month the member was covered by that plan
  - complete-month PMPM and denial rates within sane bounds

CI rebuilds everything from scratch and fails if the published `docs/index.html` differs from what the models
produce, so the live page is always in sync with the code.

## Run it locally

```bash
git clone https://github.com/ruchithareddyg27/payer-kpi-dashboard.git
cd payer-kpi-dashboard
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

payer-kpi all        # generate data → dbt build → docs/index.html   (about 10 s)
pytest               # end-to-end checks of the planted patterns
```

Open `docs/index.html` in a browser. To explore the models:

```bash
export DBT_PROFILES_DIR=.          # Windows: set DBT_PROFILES_DIR=.
dbt docs generate && dbt docs serve
```

## Project structure

```text
├── models/
│   ├── staging/        typed views over the raw Parquet (+ source and column tests)
│   ├── intermediate/   int_member_months: eligibility spans → one row per member per month
│   ├── marts/          dim_member, dim_provider, dim_month, fct_claims, fct_member_months
│   └── kpi/            the five KPI tables the dashboard reads
├── tests/              singular data tests (business rules)
├── macros/             schema naming
├── src/payer_kpi/
│   ├── generate.py     synthetic claims and enrollment data with planted events
│   ├── dashboard.py    KPI tables → static HTML (Chart.js), captions written from the data
│   └── cli.py          payer-kpi all | generate | dbt | dashboard
├── docs/               the published dashboard (GitHub Pages)
└── pytests/            end-to-end tests
```

## Design decisions

**Member months from eligibility spans.** PMPM is only as good as its denominator. Expanding coverage spans into one
row per member per month (and testing for overlaps) makes plan switches and mid-year joins count correctly.

**Completeness flag instead of hiding months.** Recent months are shown but marked, because "why did cost drop in
November?" is the first question a stakeholder asks when run-out isn't visible.

**Denials by decision month.** A rule change shows up when claims are decided, not when the service happened, so the
denial chart uses the adjudication month.

**Static output.** The dashboard is one HTML file with the data embedded: free to host, no credentials, and it
loads instantly.

## License

MIT
