# Change in GDP per person

Did output per person rise or fall between two years? Total GDP alone cannot answer that question when the population also changes. EcoEvidence divides each year's constant-price GDP by that year's population, then compares the two ratios.

## Reproduce the six-country example

In [Year changes](https://vikrammenon09.github.io/eco-evidence/#changes), choose **GDP per person**, **2019** and **2023**. Or run this command in the repository with Python 3.11 or later.

```sh
python3 -m eco_evidence person-change \
  --gdp-bundle examples/output-energy-study/inputs/gdp \
  --population-bundle examples/output-energy-study/inputs/population \
  --from-year 2019 --to-year 2023
```

Add `--format json` for the structured report. Both formats work offline and leave the inputs unchanged. For a byte-for-byte copy of a browser download, use the [matching source ZIP and toolkit version](BROWSER_CHANGES.md#download-and-reproduce).

The archived example covers Brazil, Canada, Germany, India, South Africa and the United States from 2019 through 2023. All 60 country comparisons across the ten ascending year pairs have both inputs. Missing renewable shares in 2022 and 2023 do not affect the calculation.

| Derived result for Germany | Constant 2015 US$ per person |
| --- | ---: |
| 2019 | 44,235.27 |
| 2023 | 44,368.99 |
| Change from 2019 to 2023 | +133.73 |

Subtracting the two displayed values gives 133.72. The difference of the unrounded ratios is about 133.726112, which rounds to **133.73**. The relative change over the full interval is about **0.30%**.

For a separate **invented example**, suppose total output rises from 120 to 150 while population rises from 3 to 5. Output per person falls from 40 to 30, a change of −10 or −25%. This example illustrates the arithmetic only.

## Reading the report

`person_change(gdp_path, population_path, from_year, to_year)` in `eco_evidence.person_change` returns a version 1 `gdp_per_person_change_report`. It checks each bundle against its archived responses and requires the same country codes, full query years and data origin. The selected years must be distinct, ascending integers inside the query. The inputs can have different retrieval dates or revisions. Check both before interpreting a change.

- `inputs.gdp` and `inputs.population` identify the supplied manifests, source definitions, providers, retrieval times, response URLs, hashes and licensing context. Keep the source bundles alongside the report for replay.
- Each `rows` entry preserves both original observations, names, units and flags under `from` and `to`. Each endpoint also contains the derived `gdp_per_person`. All requested countries stay in the result.
- `absolute_change` is the later ratio minus the earlier ratio. `relative_change_percent` is 100 times that difference divided by the earlier ratio, when positive. `summary` counts available results and exclusion reasons.
- `exact_numerator` and `exact_denominator` are integer strings and specify the result exactly. The `decimal_display` string uses 28 significant digits with half-even rounding. The browser rounds again for readability. Arithmetic precision does not imply measurement accuracy.

| Condition | Result |
| --- | --- |
| A source reports a missing value or omits the requested row | The ratio records `gdp_missing`, `gdp_not_returned`, `population_missing` or `population_not_returned`. |
| Population is zero | The ratio records `population_zero`. Multiple reasons are separated by `;` in GDP then population order. |
| Either ratio is unavailable | Both changes have reason `endpoint_unavailable`. No other year is substituted. |
| Earlier GDP is zero and both ratios are available | The absolute change is defined. Relative change has reason `zero_baseline`. |
| Later GDP is zero and the earlier ratio is positive | Relative change is −100%. |

An unavailable quantity has status `not_calculated` with null fraction and display fields. Negative selected values fail the report. A selected available number may have at most 256 coefficient digits and a nonzero value must have an adjusted exponent from −100 to 100. The limits apply even if the other input is missing. Both the full JSON and the requested output must fit the 5,000,000-byte report limit. Invalid inputs produce an error on stderr and no partial report.

## Source and interpretation

EcoEvidence computed the ratios and changes from two World Development Indicators series. In the example, `inputs.gdp` and `inputs.population` record retrieval on 26 November 2026 UTC under `raw_sources[*].retrieved_at`. Both record a database update of 11 November 2026 under `source.last_updated`.

- The World Bank, World Development Indicators, [GDP in constant 2015 US dollars](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/NY.GDP.MKTP.KD) (`NY.GDP.MKTP.KD`). Providers include national statistical organizations, central banks, the OECD and World Bank staff.
- The World Bank, World Development Indicators, [total midyear population](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/SP.POP.TOTL) (`SP.POP.TOTL`). Providers include the UN Population Division, national statistical offices, Eurostat and the UN Statistics Division.

Follow the [archive’s attribution and reuse notes](../examples/output-energy-study/ATTRIBUTION.md). A separate check of the linked series pages on 30 December 2026 found [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) on each page. For each input, `licensing.status` records that the archived API responses do not establish those terms. See `licensing.catalog_statement` and `licensing.scope` for the catalog guidance and its limits. Keep the full provider credit, license link and description of the calculations when sharing the results. Check the [World Bank dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets) and any applicable third-party conditions.

The ratios are EcoEvidence calculations from those two series. They describe domestic output per person and cannot establish household income, purchasing power, customer demand or company performance. The endpoints alone cannot establish annual growth, changes between those years or a causal effect.
