# Inspect the sample shared by archived indicators

`panel-coverage` shows which country-year observations are jointly available across two or three World Bank archives. It reports the overall sample, coverage by country and year, pairwise availability, joint status patterns and the complete source-cell ledger. It runs offline, writes no files and does not filter data.

```sh
python3 -m eco_evidence panel-coverage \
  --bundle examples/synthetic-gdp --bundle examples/synthetic-population
python3 -m eco_evidence panel-coverage \
  --bundle examples/output-energy-study/inputs/gdp \
  --bundle examples/output-energy-study/inputs/population \
  --bundle examples/output-energy-study/inputs/renewables --format json
```

The installed `eco-evidence` command accepts the same arguments. Text is the default. The first example uses **invented software-test data**; the second uses the existing attributed [study archives](OUTPUT_ENERGY_STUDY.md), with original retrieval dates and [reuse context](../examples/output-energy-study/ATTRIBUTION.md). Neither command downloads a current vintage. To inspect an exported panel, pass its individual `inputs/ALIAS` bundles; the command does not read `panel.csv` or a panel directory directly.

## Definitions and denominators

The row universe is the **outer union of requested country-year keys**, not a new cross-product of all countries and years. Indicators sort alphabetically; rows sort by country and ascending year. Input argument order does not affect the report.

| Status | Meaning |
| --- | --- |
| `available` | Source supplies a number, including zero |
| `missing` | Source explicitly supplies null for a requested key |
| `not_returned` | Requested key is absent from the complete source response |
| `not_requested` | Key is outside this indicator archive's query |

`jointly_requested_count` counts rows requested by every indicator, including null or omitted observations. `complete_case_count` requires every indicator to be available. `incomplete_case_count` is the remaining union rows. Each indicator's four status counts sum to the group's row count. Country/year groups use subsets of the same union; they do not infer additional requests.

Zero and source-flagged numbers remain available. Availability is not scientific suitability: zero population can be present in a synthetic complete case while remaining unsuitable as a GDP-per-person denominator. Definitions, dates and units still need review. The report does not recommend discarding incomplete rows or diagnose selection bias from counts alone.

## Worked examples

The synthetic inputs have seven union rows. Both indicators requested USA 2021 and USA 2022, but only USA 2022 has two numbers. Its invented population is zero and GDP retains `12345.67890123456789`. There is no IND 2020 row because neither input requested it.

| Synthetic indicator | Available | Missing | Not returned | Not requested |
| --- | ---: | ---: | ---: | ---: |
| GDP | 3 | 1 | 2 | 1 |
| Population | 1 | 1 | 1 | 4 |

For this pair, one row has both values, two have exactly one available value and four have neither. Those categories partition all seven rows. Joint request overlap is a separate count of two.

In the retained real study, all three inputs request six countries over 2019–2023: 30 rows. GDP/population have numbers in all 30; renewables has 18 numbers and 12 explicit nulls. The report keeps all 30 rows and shows:

| Archived year | Union rows | Complete across all three |
| --- | ---: | ---: |
| 2019 | 6 | 6 |
| 2020 | 6 | 6 |
| 2021 | 6 | 6 |
| 2022 | 6 | 0 |
| 2023 | 6 | 0 |

Each country has five union rows and three complete cases. GDP/population has 30 rows with both available; GDP/renewables and population/renewables each have 18. These describe the archived query and vintage, not current availability, country performance or company results.

For a comparison across consecutive years, use [panel windows](PANEL_WINDOWS.md). It checks that the same countries qualify in every year and includes this entire coverage report as evidence.

## Pairwise coverage and patterns

Every pair uses the **full union of all selected indicators**, including rows requested only by a third indicator. `row_count` is this common denominator; `jointly_requested_count` concerns only the two named indicators. `both_available_count`, `one_available_count` and `neither_available_count` partition the full denominator. Adding a third archive can increase a pair's denominator and its neither-available count without changing the pair's observations. No smaller pair-specific denominator or percentage is substituted.

`status_patterns` counts each distinct combination in sorted indicator order. Every row contributes to exactly one pattern. Patterns sort by the status order available, missing, not_returned, not_requested. Query mismatches remain distinct from source omissions.

## Report and lineage contract

JSON uses `schema_version: 1` and `artifact_type: "panel_coverage_audit"`. It contains tool/version, common `data_origin`, `indicator_order`, definitions and limitations, `summary`, `countries`, `years`, `pairs`, `status_patterns`, `rows`, and `inputs` keyed by alias.

Rows retain the flat fields of the [panel CSV](PANELS.md), plus Boolean `complete_case`. Values remain exact reconstructed decimal strings. Units, country names and observation flags stay separate per indicator, including blank names/flags for `not_requested`. Names are not reconciled or used as keys. Text shows every cell and count group, then source metadata and retrieval lineage; source strings use escaped JSON literals.

Inputs use the existing [inspection reader](INSPECTION.md), retaining definitions, providers, units, original manifest hashes, raw-response URLs/hashes and each response's retrieval time. Per-input counts refer to that archive's own query; joint counts use the union. Stored CSVs and derived manifest summaries are not evidence. Hashes identify supplied bytes, not source signatures. Catalog-level license context does not independently authorize indicator-specific reuse.

This report does not embed raw source bodies. Retain original archives, or export a self-contained panel and retain its embedded inputs, for reproduction. Identical archives and tool version produce identical reports; no new timestamp or absolute local path is inserted.

## Failure and preservation

JSON and ASCII text are capped at 5,000,000 encoded bytes before stdout publication. The complete structured report must first fit the JSON bound before either format is rendered; a text request can therefore fail that bound even if its text would be smaller. Input archive limits remain unchanged. A single input, more than three inputs, duplicate indicators, mixed synthetic/live origins, incompatible NOAA archives, corrupt hashes and invalid metadata fail with status 2 and no partial report. Successful reports return 0. The command makes no network requests, opens no file for writing and never reads derived CSVs. A failed stdout returns a concise error without a second shutdown traceback.

Shell redirection is outside this guarantee: redirecting onto an input truncates it before Python starts. Save reports to a separate new destination and retain the archives. The command does not certify quality, convert units, impute values, calculate ratios or infer causal effects.
