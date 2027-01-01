# How did manufacturing’s share of GDP change?

Open [Year changes](https://vikrammenon09.github.io/eco-evidence/#changes),
choose **Manufacturing share of GDP**, and compare **2019** with **2023**.
The World Bank reports manufacturing value added as a percentage of the
economy's GDP. Value added measures the value of output after deducting
the goods and services used up in production. The share can change when
manufacturing value added changes, when GDP changes, or both.

## What the six-country archive shows

| Country | 2019 share of GDP | 2023 share of GDP | Change in percentage points | Relative change in share |
| --- | ---: | ---: | ---: | ---: |
| Brazil | 10.33% | 13.25% | +2.92 | +28.27% |
| Canada | 9.61% | Missing | Unavailable | Unavailable |
| Germany | 19.20% | 18.62% | −0.58 | −3.04% |
| India | 13.46% | 13.27% | −0.18 | −1.35% |
| United States | 10.53% | 10.16% | −0.37 | −3.55% |
| South Africa | 11.82% | 12.15% | +0.33 | +2.77% |

EcoEvidence calculated the changes from the [archived World Bank
records](../examples/manufacturing-share/data.csv), then rounded the table
to two places. Brazil’s **2.92 percentage point** increase is about
**28.27%** of its earlier share. Neither figure gives the growth rate of
factory production. In India, subtracting the two rounded shares would
give −0.19 points. Subtracting the full source values gives
`13.2738094535561 − 13.4558075633394 = −0.1819981097833` points.

Of the 30 requested country-years, 29 have numbers. The API returned
an explicit null for Canada in 2023. All four comparisons ending in 2023
therefore retain Canada and mark its changes unavailable. The other 56
country comparisons across all ten year pairs have both endpoints.
No earlier observation is carried forward.

These economies form an illustrative sample. The figures describe the
structure of national economies. A change in share cannot establish a
change in physical production, factory energy use, emissions, demand for
a firm's products or the effect of a policy.

## Reproduce a comparison

From the repository root, using Python 3.11 or later, run

```sh
python3 -m eco_evidence change --bundle examples/manufacturing-share \
  --from-year 2019 --to-year 2023 --format json

python3 -m eco_evidence quality --bundle examples/manufacturing-share
```

The first command uses the [endpoint method](ENDPOINT_CHANGE.md) and
retains exact fractions. The second identifies Canada's trailing gap.
The quality screen flags available shares outside 0–100 for review
without changing any values. Neither command uses the network.

In the browser, select **Full precision** for the original share strings,
flags and exact change fractions. The comparison JSON includes all six
countries even when the table is filtered. The CSV and source archive
cover all five years. For a byte-for-byte comparison with a browser
download, use [the matching ZIP](BROWSER_CHANGES.md#download-and-reproduce).
Its re-exported manifest has its own timestamp and hash.

## Which years also have renewable energy data?

For research on business and energy, check the common sample before
comparing sector structure with the national energy mix.

```sh
python3 -m eco_evidence panel-windows \
  --bundle examples/manufacturing-share \
  --bundle examples/output-energy-study/inputs/renewables

python3 -m eco_evidence panel \
  --bundle examples/manufacturing-share \
  --bundle examples/output-energy-study/inputs/renewables \
  --output runs/manufacturing-and-energy
```

All six countries have both shares in **2019–2021**, giving 18 complete
country-years. The panel retains all 30 rows. The original [energy
study](OUTPUT_ENERGY_STUDY.md) has no reported renewable shares in
2022 or 2023. Its observation file carries a database update of
11 November 2026. The manufacturing file carries 16 December 2026.
The two archives come from different releases.

The shares have different denominators. The renewable share covers
economy-wide final energy consumption. It cannot tell us which fuels
manufacturers used. There is no basis here for multiplying the shares
to estimate green manufacturing. Retain both sets of
[energy](../examples/output-energy-study/ATTRIBUTION.md) and
[manufacturing](../examples/manufacturing-share/ATTRIBUTION.md) credits.

## Retrieve and inspect the source

The World Bank, World Development Indicators, [Manufacturing, value
added (% of GDP)](https://data.worldbank.org/indicator/NV.IND.MANF.ZS),
code `NV.IND.MANF.ZS`, credits national statistical offices, central
banks and World Bank staff estimates. See the [definition and measurement
limitations](https://databank.worldbank.org/metadataglossary/world-development-indicators/series/NV.IND.MANF.ZS).
The API supplied a blank unit field. The series name and definition
establish the unit. The [archive](../examples/manufacturing-share/provenance.json)
preserves the original provider list, source URLs, hashes and retrieval
times on 1 January 2027 UTC.

The series page and glossary listed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
on 1 January 2027. See the [attribution record](../examples/manufacturing-share/ATTRIBUTION.md)
and [World Bank dataset terms](https://www.worldbank.org/ext/en/legal/terms-conditions/datasets)
for conditions. This review is separate from the information in the API
responses.

To collect a fresh release into a new folder, run

```sh
python3 -m eco_evidence fetch --indicator manufacturing \
  --countries BRA,CAN,DEU,IND,USA,ZAF --start-year 2019 --end-year 2023 \
  --refresh --output runs/manufacturing-fresh
python3 -m eco_evidence inspect --bundle runs/manufacturing-fresh \
  --baseline examples/manufacturing-share
```

The source may revise historical values or fill gaps. To replay the
existing extract instead, replace `--refresh` with
`--offline examples/manufacturing-share` and choose a new output folder.
