# Find consecutive years with the same countries

A researcher comparing economic output with renewable energy needs the same countries to have observations in every year of a study. Two years can each have six complete countries and still share only five. `panel-windows` finds the longest consecutive periods that meet a minimum country count without swapping countries between years.

## Reproduce the six-country result

From the checkout, run this offline with Python 3.11 or newer.

```sh
python3 -m eco_evidence panel-windows \
  --bundle examples/output-energy-study/inputs/gdp \
  --bundle examples/output-energy-study/inputs/population \
  --bundle examples/output-energy-study/inputs/renewables
```

The installed command is `eco-evidence panel-windows`. The default includes **all countries requested in any of the selected archives**, even countries with no complete row. Use `--min-countries N` once to require at least N. Add `--format json` for structured output. Both formats go to standard output.

The [archived study](OUTPUT_ENERGY_STUDY.md) requests Brazil, Canada, Germany, India, South Africa and the United States from 2019 through 2023. In this extract the complete three-indicator period is **2019–2021**. GDP and population are present throughout all five years. The renewable series contains twelve explicit nulls in 2022 and 2023. Dropping the renewables input extends the complete period to **2019–2023** and changes the research question.

| Ending year | Countries complete in that year | Consecutive years ending there with all six countries complete |
| ---: | ---: | ---: |
| 2019 | 6 | 1 |
| 2020 | 6 | 2 |
| 2021 | 6 | 3 |
| 2022 | 0 | 0 |
| 2023 | 0 | 0 |

The full report retains all 30 requested country-years, including the 12 gaps. The end of the longest period describes this particular archived sample. It cannot tell you whether a newer data release has filled those gaps.

Check the table of minimum country counts before reducing your sample. In this extract every minimum from one through six gives the same three years. Accepting fewer countries would add no years to this comparison.

## Why annual counts can mislead

Consider these **invented** availability records for three countries. A check means all selected indicators have a number for that country and year.

| Year | A | B | C | Complete that year |
| --- | :---: | :---: | :---: | ---: |
| 2019 | ✓ | ✓ | | 2 |
| 2020 | ✓ | ✓ | | 2 |
| 2021 | | ✓ | ✓ | 2 |
| 2022 | | ✓ | ✓ | 2 |

For a minimum of two countries, both 2019–2020 (A and B) and 2021–2022 (B and C) qualify for the longest period. Both are returned. For a minimum of one, B covers all four years. Requiring all three yields no qualifying year.

| Minimum countries | Longest run in years | Periods of that length |
| ---: | ---: | ---: |
| 1 | 4 | 1 |
| 2 | 2 | 2 |
| 3 | 0 | 0 |

Each distinct start and end year counts once, even if more than one group of countries qualifies. Overlapping intervals count separately. Use `--min-countries` to see the dates and full membership behind a row. Changing this option leaves the table and source records unchanged.

Try a separate **synthetic software fixture** with mismatched requests.

```sh
python3 -m eco_evidence panel-windows \
  --bundle examples/synthetic-gdp \
  --bundle examples/synthetic-population \
  --min-countries 1 --format json
```

The only complete row is USA 2022. Its invented population of zero counts as available, even though a zero denominator would prevent a GDP-per-person calculation. Omit the minimum and the default requires both IND and USA. No year qualifies. Both runs retain exactly the same seven evidence rows.

## Reading the report

- `minimum_countries` is the effective threshold. `requested_min_countries` records the explicit integer or `null` when the default applies. `country_count` counts the union of requested country codes. The threshold must be between one and that count, inclusive.
- `longest_year_count` is the maximum number of consecutive calendar years, including both endpoints. A single year qualifies. If no year qualifies the report returns zero and an empty `windows` list.
- `windows` lists **every** interval tied for maximum duration in chronological order. Each entry contains `start_year`, `end_year` and all qualifying `country_codes` in code order. When more than the minimum qualify, all are included. Different tied intervals may have different membership or breadth.
- `by_minimum_countries` gives `longest_year_count` and `window_count` at each `minimum_countries` from one through the full country count. A unique longest period counts as one. When none qualifies, both counts are zero. The selected row's `window_count` equals the number of entries in `windows`.
- `by_end_year` has one row per year requested anywhere. `complete_country_count` describes that year alone. Its `longest_year_count` is the longest qualifying period ending in that year. A year absent from every query interrupts all runs and adds no invented ledger row.
- `coverage` is the complete [panel coverage report](PANEL_COVERAGE.md). It retains exact numbers, flags, units, each source's country names, the four availability states, metadata, hashes and retrieval times. The text view appends the same coverage report after the answer. The JSON artifact has type `panel_windows` and schema version 1.

For each ending year, the tool counts each country's uninterrupted run of complete observations. With a minimum of three, the third-longest count determines how many consecutive years at least three countries share. It then includes every country with a run at least that long. A missing value, a requested observation absent from the response, a cell outside an indicator's query or a missing year breaks continuity. Zero and flagged numbers count as available.

## Interpretation and sources

The results identify data availability. They cannot establish comparability of definitions or population coverage. Choosing an interval based on coverage can change which countries appear in a study. Document the minimum and report exclusions. Check original source flags and definitions before analysis.

The worked example uses the [retained World Development Indicators archives](../examples/output-energy-study/ATTRIBUTION.md) retrieved 26 November 2026 UTC. [GDP](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/NY.GDP.MKTP.KD) uses constant 2015 US dollars, [population](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/SP.POP.TOTL) uses people, and [renewable energy](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/EG.FEC.RNEW.ZS) is a percentage of total final energy consumption. Original providers, observation years and retrieval timestamps remain in the archives. EcoEvidence derives the coverage counts and intervals.

The three World Bank indicator pages, [dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets), [IEA Energy Statistics Data Browser](https://www.iea.org/data-and-statistics/data-tools/energy-statistics-data-browser) and [IEA licensing terms](https://www.iea.org/terms/creative-commons-cc-licenses) were rechecked on 17 and 26 December 2026. Retain the linked attribution and [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) notices with the example, including the IEA derived-work notice. No new observations were collected.

## Reproduction and limits

Keep the source archives with the result. The report contains their identifiers and reconstructed cells. An offline rerun needs the archived raw bytes. The same two or three distinct World Bank archives in any argument order produce identical reports with the same tool version. Mixing synthetic and real inputs is rejected. Only the selected archive snapshots participate.

The complete JSON must fit the 5,000,000-byte limit before either format is returned. The final ASCII text also has that limit. Invalid inputs and oversized reports exit with status 2 and no result. Avoid redirecting output into a source archive, since the shell can truncate a destination before the program starts.
