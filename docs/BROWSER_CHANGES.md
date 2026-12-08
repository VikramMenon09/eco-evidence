# Compare two archived years in your browser

Open [EcoEvidence’s year comparisons](https://vikrammenon09.github.io/eco-evidence/#changes), choose an indicator and two years, then optionally select a country. The page presents the same endpoint calculations as the existing [`change` command](ENDPOINT_CHANGE.md). It uses the attributed six-country World Bank archives from the [output and energy study](OUTPUT_ENERGY_STUDY.md), covering 2019–2023. It does not fetch new observations.

The three choices retain their source meanings:

| Indicator | Endpoint unit | Absolute-change unit |
| --- | --- | --- |
| Total GDP | Constant 2015 US dollars | Constant 2015 US dollars |
| Population | People | People |
| Renewable energy share | Percent of total final energy consumption | Percentage points |

Total GDP here is not the derived output-per-person measure on the Country study page. Renewable energy share is not electricity generation or emissions. These are country-level historical observations, not business forecasts or estimates of company performance.

The default compares renewable share in 2019 and 2021. Both selected years are explicit: the earlier year must precede the later year. All ten ascending year pairs are available for each of the three indicators. Selecting a country changes the displayed rows; it does not change the downloaded comparison’s six-country scope.

## Reading a comparison

Each country keeps its earlier value, later value, absolute change and relative percent change. Absolute change is the later value minus the earlier value. Relative change is that difference divided by the earlier value, multiplied by 100, and is calculated only for a positive earlier value. For renewable share, percentage-point change and relative percent change are different quantities.

Missing values stay visible. For example, renewable observations in 2023 are explicitly missing in this archive, so a comparison ending in 2023 retains all six countries without calculating their changes. The page does not substitute 2021 or a nearby year. A reported zero remains zero; a zero or negative earlier value can have an absolute change while relative change remains explicitly uncalculated. Source observation flags stay attached to their endpoints.

Exact fractions in the detail view and JSON are authoritative. The full decimal displays come from the Python calculation with 28 significant digits and half-even rounding. The main table rounds those displays further for reading, to two decimal places or scientific notation for very small or large values. That presentation rounding does not change the calculated results, full displays or fractions. The browser does not recompute endpoint arithmetic. Original source strings, names, units and statuses are retained alongside the selected years.

Two endpoints do not describe the intervening path, annualized growth, causality, a forecast or a country ranking. Country codes alone do not prove that definitions or boundaries are comparable across years. Consult the source definitions and attribution before interpreting or reusing a comparison.

## Download and reproduce

The comparison download is a complete JSON report for the selected indicator and two years, including all six requested countries regardless of the country filter. It contains the source definitions, original providers, retrieval dates, raw-response hashes, exact arithmetic, missingness counts and interpretation limits. Download the full source archive as well to obtain the raw responses and attribution needed for replay; the JSON report alone does not contain those raw bytes.

After extracting `country-study.zip`, run the existing command from an EcoEvidence checkout. For the default comparison:

```sh
python3 -m eco_evidence change \
  --bundle country-study/inputs/renewables \
  --from-year 2019 --to-year 2021 --format json \
  > renewables-2019-2021.json
```

Use `gdp` or `population` and the matching years for another selection. With the same toolkit version and the input archive downloaded from the same site build, this produces the same JSON bytes as the comparison download. Replaying makes no network requests and does not modify the archive.

Each report identifies the exact embedded input manifest in that build’s source ZIP. A later site rebuild creates new export timestamps in those manifests, so their hashes and the comparison JSON bytes can change even when the original retrieved responses, selected values and calculated results stay identical. Those new export timestamps are not new retrieval dates or evidence of revised observations. Retain the comparison and its matching source archive together. Hashes establish consistency with supplied files, not independent authentication of the source or proof of historical retrieval.

## Build contract

`scripts/build_site.py` reconstructs the source archives, then calls the unchanged `endpoint_change` function for all 30 indicator/year-pair combinations. `data.json` embeds those full reports under `changes.reports`; each report is also serialized at `downloads/changes/{alias}-{from_year}-{to_year}.json`. Reports use the same reconstructed inputs packaged in `downloads/country-study.zip`. The browser selects and displays these reports rather than implementing another economic calculation.

The existing limits remain: each public JSON payload is at most 5,000,000 bytes and the complete site at most 25,000,000 bytes. The build fails on invalid source data, unsupported arithmetic bounds or oversized output rather than dropping rows. It writes a new destination only after successful reconstruction and packaging; it never intentionally replaces an earlier site or modifies its source archives. The [endpoint guide](ENDPOINT_CHANGE.md) specifies numeric bounds and all uncalculated-result reasons.

No new dataset or reuse permission is introduced. The original World Bank and provider attribution, qualified licensing context and [study reuse notes](../examples/output-energy-study/ATTRIBUTION.md) continue to apply.

On 8 December 2026, the official [GDP](https://data.worldbank.org/indicator/NY.GDP.MKTP.KD), [population](https://data.worldbank.org/indicator/SP.POP.TOTL) and [renewable-energy](https://data.worldbank.org/indicator/EG.FEC.RNEW.ZS) indicator pages were rechecked and displayed CC BY 4.0. The [World Bank dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets) retain attribution requirements and exceptions for third-party materials; review the original providers’ terms and the archive’s attribution notes for the intended reuse. This source-page check is not a new observation retrieval, a license for all third-party material or authentication of the historical archive.
