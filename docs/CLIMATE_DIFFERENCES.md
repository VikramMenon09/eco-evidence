# Differences between adjacent annual CO2 means

Version 0.12.0 adds an offline report for researchers comparing successive annual means within one retained NOAA global marine-surface CO₂ archive. It calculates the later annual mean minus the earlier annual mean, in ppm, and retains every consecutive calendar-year pair in the recorded query.

```sh
python3 -m eco_evidence climate-differences --bundle examples/noaa-global-co2
python3 -m eco_evidence climate-differences --bundle examples/noaa-global-co2 --format json
```

The installed `eco-evidence climate-differences` command accepts the same arguments. Text is the default; `--format text` selects it explicitly. Both formats go to stdout and contain the complete requested-year source ledger, original uncertainty tokens, metadata and retrieval lineage. No network request, cache update or archive write is performed. The command has no `--output` or `--baseline` option. Ordinary shell redirection is outside its preservation guarantee and can truncate a file before the program starts; never redirect into an input archive.

Version 0.13.0 also displays the six pairs from the retained archive in the [Global CO₂ chart](https://vikrammenon09.github.io/eco-evidence/#climate). The [interface guide](INTERFACE.md#compare-annual-means) explains how to reproduce the JSON download with the ZIP from the same build. The report uses the input manifest inside that ZIP.

## What the calculation means

For years y and y+1, the result is `annual_mean[y+1] - annual_mean[y]`, using only those exact source tokens. It is an **EcoEvidence-derived difference of annual means**, not a new NOAA data product. The input remains a global marine-surface dry-air mole fraction in [parts per million](https://gml.noaa.gov/ccgg/trends/global.html); the difference is also in ppm.

NOAA's [official annual growth-rate series](https://gml.noaa.gov/ccgg/trends/gl_gr.html) uses seasonal-cycle-adjusted December/January averages around consecutive January 1 values. Subtracting two full-year means is a different calculation. This command does not reproduce that series, convert concentration to emissions, test significance, estimate a trend or supply country/company estimates.

The annual source's reported uncertainties remain attached to their original years and keep their original spelling, including zero. The [annual source file](https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_annmean_gl.txt) describes its own Monte Carlo procedure. Those single-year values do not provide a joint uncertainty model for a difference. EcoEvidence does not combine them under an independence assumption, interpret them as confidence bounds, or infer that a zero reported uncertainty makes the difference certain. Each pair explicitly records that difference uncertainty was not calculated.

The command compares observation-year labels in one archived vintage. It does not compare source revisions; use [climate-inspect](CLIMATE_INSPECTION.md) for that separate workflow. A new source revision can change an annual mean and therefore the calculated differences. Retain the original archive and its attribution when sharing a report.

## Worked archived example

The committed [NOAA example](../examples/noaa-global-co2/ATTRIBUTION.md) requests 2020–2026 and retains its November 2026 source and retrieval information. The following differences are calculated from that archived vintage; opening this report does not refresh it.

| Pair | Earlier mean, ppm | Later mean, ppm | Exact difference, ppm |
| --- | ---: | ---: | ---: |
| 2020 → 2021 | 412.44 | 414.70 | 2.26 |
| 2021 → 2022 | 414.70 | 417.08 | 2.38 |
| 2022 → 2023 | 417.08 | 419.35 | 2.27 |
| 2023 → 2024 | 419.35 | 422.79 | 3.44 |
| 2024 → 2025 | 422.79 | 425.63 | 2.84 |
| 2025 → 2026 | 425.63 | not_returned | not calculated |

Seven requested years produce six pairs, five calculated differences and one unavailable difference. The missing 2026 annual mean is not replaced with a monthly observation or another year. A missing interior year makes both adjacent pairs unavailable; the command never bridges that gap. A valid one-year query retains its source row and returns zero pairs. It does not use neighboring years from the full raw source outside the recorded query.

## JSON contract

The report uses schema 1 and `artifact_type: "climate_annual_mean_differences"`. It includes `tool`, `tool_version`, the supplied `data_origin`, `methodology`, `summary`, `rows`, `limitations`, and a complete `input` overview. The overview is reconstructed with the same strict reader used by [NOAA archive inspection](CLIMATE_INSPECTION.md), including all requested source rows, source-wide coverage, literal source header comments, original manifest hash, raw hash/URL/byte count and original retrieval timestamp.

Each interval row contains:

| Field | Content |
| --- | --- |
| `from`, `to` | Complete original source cells for adjacent years, including `co2_mean`, `co2_uncertainty`, `status`, unit, spatial scope and origin. |
| `mean_difference.status` | `calculated` if both endpoints are available; otherwise `not_calculated`. |
| `mean_difference.reason` | `null` when calculated; `endpoint_unavailable` otherwise. |
| `mean_difference.exact_numerator`, `exact_denominator` | Reduced signed numerator and positive denominator strings when calculated; otherwise `null`. |
| `mean_difference.exact_decimal` | The same exact value as a canonical plain decimal, without rounding, exponent notation or insignificant trailing zeros. Zero is `"0"`. Unavailable results use `null`. |
| `mean_difference.unit` | `ppm` for every result, including unavailable pairs. |
| `difference_uncertainty` | `status: "not_calculated"`, `reason: "joint_uncertainty_not_provided"`, `value: null`, `unit: "ppm"` for every pair. This reason describes the absent joint uncertainty model even when an endpoint is unavailable. |

`summary` records `requested_year_count`, `interval_count`, `calculated_count`, `not_calculated_count` and `endpoint_status_counts`. The latter has `from`/`to` maps with `available` and `not_returned` counts. Each endpoint's counts sum to the interval count; calculated plus unavailable also equals that count. For a single-year query all interval counts are zero.

The exact decimal and rational forms both remain exact because the operands are bounded terminating decimal tokens. For example, an invented decrease from 400.10 to 399.90 yields `-1/5` and `"-0.2"`; equal means with different source spelling yield `0/1` and `"0"`. Original source spelling stays in the endpoint cells. Exact arithmetic does not make the underlying observations infinitely precise or establish scientific comparability.

## Validation and preservation

The existing reader verifies archive identity, recorded query, contained regular-file paths, raw hashes, supported source method, units, schema and numeric bounds before any differences are produced. It reconstructs the complete requested-year grid from raw text. Derived `data.csv`, manifest summary values and attribution files are not read as evidence. Hashes identify supplied bytes; they do not authenticate NOAA, a custodian or a historical retrieval claim. Keep trusted version history.

Existing raw and manifest limits remain 1,000,000 bytes each. Means must be positive and uncertainties nonnegative plain decimal tokens of at most 64 characters. No new source-value filter is added. Calculations use rational arithmetic and integer decimal formatting, independent of ambient Decimal precision, traps and rounding. Negative, zero, tiny and large differences remain exact.

Complete JSON and ASCII-safe text reports each have an inclusive 5,000,000-byte cap. The reused inspection overview and complete JSON report must fit their caps before either format is rendered; text output can therefore be refused by a JSON size check even if the text itself would fit. A failure in the shared overview may name the climate inspection report in its diagnostic. Rendering finishes before stdout is written, so validation or size-limit failures emit no partial report. Untrusted source text is represented with escaped JSON literals in both formats; it is never interpreted as terminal commands. This is not an HTML or spreadsheet sanitizer.

Successful commands exit 0. Invalid, corrupt, incompatible or unreadable inputs and output-stream errors exit 2 with a concise stderr diagnostic. The shared output handler also handles a stdout descriptor closed after Python starts without a second shutdown-flush exception. Stdout is still a stream, not a transactional file; an interrupted or failed output stream can receive only part of a valid report.

Python callers can use `climate_differences.annual_mean_differences(bundle_path)` and `climate_differences_text.render_climate_differences_text(report)`. The renderer accepts the trusted builder result, not an arbitrary saved report. Neither function writes an archive.

## Source attribution and review

The [annual file](https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_annmean_gl.txt), [concentration units](https://gml.noaa.gov/ccgg/trends/global.html), [growth method](https://gml.noaa.gov/ccgg/trends/gl_gr.html) and [GML reuse terms](https://gml.noaa.gov/about/disclaimer.html) were rechecked on December 16, 2026 for the browser view. The original [source acknowledgement](../examples/noaa-global-co2/ATTRIBUTION.md) accompanies the ZIP. No new observations were added. That review date is separate from the retained archive's retrieval timestamp. Data are provided by NOAA Global Monitoring Laboratory, Boulder, Colorado, USA, Carbon Cycle and Greenhouse Gases group. Cite Lan, X., Tans, P. and K. W. Thoning, *Trends in globally-averaged CO₂ determined from NOAA Global Monitoring Laboratory measurements*, [DOI: 10.15138/9N0H-ZH07](https://doi.org/10.15138/9N0H-ZH07), with the archived source URL, file-creation label and retrieval date.

The [GML terms](https://gml.noaa.gov/about/disclaimer.html) permit public use of government-server information unless otherwise annotated, require acknowledgement and prohibit implying endorsement or presenting modified material as official. The annual file asks for citation. This report labels its own arithmetic as EcoEvidence output; NOAA has not endorsed or certified it. Synthetic test archives remain explicitly invented and are not empirical observations.
