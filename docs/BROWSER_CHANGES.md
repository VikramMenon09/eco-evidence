# Compare two archived years in your browser

Open [EcoEvidence’s year comparisons](https://vikrammenon09.github.io/eco-evidence/#changes), choose a measure and two years, then optionally select a country. The page uses [`change`](ENDPOINT_CHANGE.md) for single indicators and [`person-change`](PERSON_CHANGE.md) for derived output per person. The [output and energy study](OUTPUT_ENERGY_STUDY.md) and separate [manufacturing archive](MANUFACTURING.md) cover the same six countries and years, 2019–2023. It does not fetch new observations.

The unit depends on the measure.

| Measure | Endpoint unit | Absolute-change unit |
| --- | --- | --- |
| Total GDP | Constant 2015 US dollars | Constant 2015 US dollars |
| GDP per person | Constant 2015 US dollars per person | Constant 2015 US dollars per person |
| Population | People | People |
| Renewable energy share | Percent of total final energy consumption | Percentage points |
| [Manufacturing share of GDP](MANUFACTURING.md) | Manufacturing value added as a percent of GDP | Percentage points |

GDP per person is the same ratio used in the Country study. Expand **Full precision** for the original GDP and population values, flags and exact ratios. A missing input or zero population leaves the ratio unavailable. Renewable share covers total final energy consumption. The measures describe historical country conditions and cannot establish company performance.

The default compares renewable share in 2019 and 2021. Each of the five measures offers ten ascending year pairs. Selecting a country filters the table. Downloads always include all six countries.

## Reading a comparison

Each country keeps its earlier value, later value, absolute change and relative percent change. Absolute change is the later value minus the earlier value. Relative change is that difference divided by the earlier value, multiplied by 100, and is calculated only for a positive earlier value. For both manufacturing and renewable energy, percentage-point change and relative percent change are different quantities.

Missing values stay visible. For example, renewable observations in 2023 are explicitly missing in this archive, so a comparison ending in 2023 retains all six countries without calculating their changes. The page does not substitute 2021 or a nearby year. A reported zero remains zero. For a single indicator, a zero or negative earlier value can have an absolute change while relative change remains unavailable. GDP per person requires nonnegative inputs and positive population. Source observation flags stay attached to their endpoints.

Exact fractions in the detail view and JSON are authoritative. The full decimal displays come from the Python calculation with 28 significant digits and half-even rounding. The main table rounds those displays further for reading, to two decimal places or scientific notation for very small or large values. That presentation rounding does not change the calculated results, full displays or fractions. The browser does not recompute endpoint arithmetic. Original source strings, names, units and statuses are retained alongside the selected years.

Two endpoints do not describe the intervening path, annualized growth, causality, a forecast or a country ranking. Country codes alone do not prove that definitions or boundaries are comparable across years. Consult the source definitions and attribution before interpreting or reusing a comparison.

## Download and reproduce

The comparison download is a complete JSON report for the selected measure and two years, including all six requested countries regardless of the country filter. It contains the source definitions, original providers, retrieval dates, raw-response hashes, exact arithmetic, missingness counts and interpretation limits. Download the full source archive as well to obtain the raw responses and attribution needed for replay; the JSON report alone does not contain those raw bytes.

For **Manufacturing share of GDP**, download and extract
`manufacturing-share.zip`. The extracted folder is a single indicator
bundle. The CSV contains all 30 country-years, including the missing
Canadian observation in 2023. The [source notes](../examples/manufacturing-share/ATTRIBUTION.md)
identify the January 2027 retrieval and the providers. To reproduce the
2019–2023 comparison from the matching source ZIP, run

```sh
python3 -m eco_evidence change --bundle manufacturing-share \
  --from-year 2019 --to-year 2023 --format json \
  > manufacturing-2019-2023.json
```

The other four measures use `country-study.zip`. Extract the ZIP and
run the command for your measure. The default comparison uses

```sh
python3 -m eco_evidence change \
  --bundle country-study/inputs/renewables \
  --from-year 2019 --to-year 2021 --format json \
  > renewables-2019-2021.json
```

Use `gdp` or `population` for another single indicator. For GDP per person use both inputs from that ZIP.

```sh
python3 -m eco_evidence person-change \
  --gdp-bundle country-study/inputs/gdp \
  --population-bundle country-study/inputs/population \
  --from-year 2019 --to-year 2023 --format json \
  > gdp_per_person-2019-2023.json
```

With the same toolkit version and the input archive downloaded from the same site build, this produces the same JSON bytes as the comparison download. Replaying makes no network requests and does not modify the archive.

Each report identifies its one or two embedded input manifests in that build’s source ZIP. A later site rebuild creates new export timestamps in those manifests, so their hashes and the comparison JSON bytes can change even when the original retrieved responses, selected values and calculated results stay identical. Those new export timestamps are not new retrieval dates or evidence of revised observations. Retain the comparison and its matching source archive together. Hashes establish consistency with supplied files, not independent authentication of the source or proof of historical retrieval.

## Build contract

`scripts/build_site.py` reconstructs the source archives, then calls
`endpoint_change` for 40 single-indicator comparisons and `person_change`
for ten GDP per person comparisons. `data.json` embeds the full reports
under `changes.reports`. Each also has a JSON download at
`downloads/changes/{alias}-{from_year}-{to_year}.json`. The browser displays
the reports built from the corresponding source ZIP's input files.

The existing limits remain: each public JSON payload is at most 5,000,000 bytes and the complete site at most 25,000,000 bytes. The build fails on invalid source data, unsupported arithmetic bounds or oversized output rather than dropping rows. It writes a new destination only after successful reconstruction and packaging; it never intentionally replaces an earlier site or modifies its source archives. The [endpoint guide](ENDPOINT_CHANGE.md) and [GDP per person guide](PERSON_CHANGE.md) specify numeric bounds and reasons for unavailable results.

The [manufacturing archive](../examples/manufacturing-share/ATTRIBUTION.md)
and the [country study](../examples/output-energy-study/ATTRIBUTION.md)
carry separate data credits and licensing notes. Keep them with the
matching downloads.

On 8 December 2026, the official [GDP](https://data.worldbank.org/indicator/NY.GDP.MKTP.KD), [population](https://data.worldbank.org/indicator/SP.POP.TOTL) and [renewable-energy](https://data.worldbank.org/indicator/EG.FEC.RNEW.ZS) indicator pages were rechecked and displayed CC BY 4.0. The [World Bank dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets) retain attribution requirements and exceptions for third-party materials; review the original providers’ terms and the archive’s attribution notes for the intended reuse. This source-page check is not a new observation retrieval, a license for all third-party material or authentication of the historical archive.
