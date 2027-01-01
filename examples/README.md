# Example evidence bundles

`manufacturing-share/` is a **real World Bank archive** of manufacturing
value added as a share of GDP for six economies, 2019–2023. It includes
29 reported values and an explicit null for Canada in 2023. The
[worked comparison](../docs/MANUFACTURING.md) shows how to check which
years also have renewable energy data. Keep the separate [attribution
and reuse notes](manufacturing-share/ATTRIBUTION.md) with these files.

`noaa-global-co2/` is an attributed **real NOAA GML archive** for 2020–2026. It retains six annual global marine-surface CO₂ means and reported uncertainties, plus an explicit `not_returned` row for 2026. Its full raw file includes 1979–2025. See [NOAA attribution](noaa-global-co2/ATTRIBUTION.md) and the [offline reproduction guide](../docs/CLIMATE.md). It has a distinct global climate schema and cannot be passed into the World Bank country-indicator commands.

`output-energy-study/` is a complete **real-data worked study**, including three source bundles for BRA, CAN, DEU, IND, USA and ZAF, 2019–2023. It retains 30 country-years, derives 30 GDP-per-person values, and identifies 18 complete pairs with renewable-energy shares. The 12 renewable observations for 2022–2023 are explicitly missing in this retrieval. See its [attribution and licenses](output-energy-study/ATTRIBUTION.md) and the [reproduction guide](../docs/OUTPUT_ENERGY_STUDY.md). Its `inputs/` directories are ordinary evidence bundles; the top-level directory is a study output.

- `population-2020-2022/` is a real World Bank API retrieval for India and the United States, years 2020–2022. It contains six reported values, full raw responses and provenance. Use the recorded retrieval timestamp and original providers when citing it. Values may be revised by the source later.
- `synthetic-population/` is an invented software-test fixture, not country statistics. It intentionally returns zero for one year, `null` for another, and no row for a third. Every exported row and its provenance are marked `synthetic_fixture`; its source names and definitions explicitly identify the fixture.
- `synthetic-gdp/` is an invented GDP fixture for IND and USA, 2021–2023. It includes zero, an exact decimal, explicit null and omitted observations. Source definitions, observation flags and origin identify it as software-test data. Combined with `synthetic-population/`, it demonstrates unmatched country/year coverage and all four panel statuses; see the [panel guide](../docs/PANELS.md). None of its values is an observed country statistic.
- `synthetic-population-revised/` is an invented second archive of the same query as `synthetic-population/`. Its 2020 row changes from omitted to null, 2021 from null to the invented value 42, and 2022 from zero to the invented value 10. Its definition, response pagination and retrieval timestamp also differ; the database update label deliberately stays unchanged. It demonstrates [archive inspection and comparison](../docs/INSPECTION.md), not actual source revisions.

Replay a bundle without network access using the same query and `--offline PATH`, with a new `--output` directory. The main README includes exact commands. Retain all files in a bundle together; hashes in provenance let you check each raw response and exported CSV against that manifest. The manifest and origin label are not source-authenticated; use a trusted bundle custodian and preserve repository history.

Real World Bank archives retain World Bank and original-provider attribution and remain subject to their upstream data terms. The NOAA archive has its own public-data terms and attribution record. Synthetic fixtures are project-authored test material. None of the examples is a causal estimate or forecast.
