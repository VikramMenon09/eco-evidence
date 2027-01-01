# EcoEvidence research interface

The [public interface](https://vikrammenon09.github.io/eco-evidence/) gives a browser entry point to the existing country study, endpoint comparisons and climate archive. It uses warm paper tones, editorial headings and restrained controls, taking visual inspiration from [Anthropic](https://www.anthropic.com/) while retaining EcoEvidence's identity. Essential filters and downloads precede the longer source and method notes. Licensed local fonts are included with their license files; the browser does not load remote font services.

## What you can explore

**Country evidence** displays the six-country, 2019–2023 [output and energy study](OUTPUT_ENERGY_STUDY.md). The initial year is the latest year with complete pairs for every country in this archived selection: 2021. Choosing a later year keeps each country's GDP-per-person calculation visible and explicitly identifies missing renewable observations. The selected countries are illustrative, not representative. Values are descriptive country context, not household income, purchasing power, company performance or a causal result. Renewable share means final energy consumption, not electricity generation.

**Global CO₂** displays the [NOAA global marine-surface archive](CLIMATE.md) for 2020–2026. Means and reported uncertainties retain their original decimal strings and ppm units. The absent 2026 record remains `not_returned`; it is not zero or an estimate. These values are atmospheric concentrations, not national emissions or company footprints. Reported uncertainty does not by itself establish a confidence interval or uncertainty for a difference.

**Year changes** compares total GDP, GDP per person, population, renewable energy share or [manufacturing share of GDP](MANUFACTURING.md) between two selected years in 2019–2023. The [GDP per person comparison](PERSON_CHANGE.md) shows the two source records behind each ratio. It keeps every country and unavailable endpoint, distinguishes percentage points from relative percent, and offers the full six-country report as JSON. Main changes are rounded for reading; exact fractions and the full 28-significant-digit displays are available in a disclosure. See [browser comparisons](BROWSER_CHANGES.md).

All views are archived examples. Their original UTC retrieval timestamps are distinct from a build/export timestamp or source revision label. Rebuilding the website does not collect a new source vintage. Full downloads include every requested row, regardless of the active browser filter. Unavailable values are never replaced or interpolated. Display rounding of derived GDP per person does not change its exact stored 28-significant-digit calculation or imply measurement accuracy.

## Compare annual means

Open [Global CO₂](https://vikrammenon09.github.io/eco-evidence/#climate). The chart starts on the latest consecutive pair with two reported values. Select a row or move through the radio buttons with the arrow keys. The detail panel shows both original annual means, the reported uncertainty for each year and the signed change in parts per million (ppm). Moving to another view and back keeps the selection until the page reloads.

For example, the archived annual mean rose from 419.35 ppm in 2023 to 422.79 ppm in 2024. The difference was **+3.44 ppm**. These two source means carry separate uncertainties of 0.10 and 0.09 ppm. The archive does not supply a joint uncertainty model for their difference. The [NOAA growth series](https://gml.noaa.gov/ccgg/trends/gl_gr.html) uses seasonally adjusted values around January 1. EcoEvidence subtracts full-year means and labels the calculation separately.

All six intervals from 2020 through 2026 stay selectable. Five have results. The dashed row for 2025–2026 has no bar because the 2026 annual mean is absent. Choose it to inspect the available 2025 record and the missing 2026 row. A measured zero change would display 0. The bars share a zero baseline and scale, and exact labels remain readable without interpreting color or length.

Download **all changes (JSON)** and the **full source archive** together. The CSV contains annual observations. The JSON includes every pair, the exact decimal and fraction for each calculated difference, reasons for unavailable results, methods, source rows and provenance. The selection only affects the detail panel. With JavaScript disabled, the same files are accessible from the direct download list.

Extract the ZIP and point the matching version of EcoEvidence at its `global-co2` directory. From the checkout, use the actual extracted path if it differs from the example.

```sh
python3 -m eco_evidence climate-differences --bundle global-co2 --format json
```

This reproduces the downloaded JSON byte for byte. A later site build can change the hash of the packaged input manifest when its export time changes. Save both files from the same build. The [calculation guide](CLIMATE_DIFFERENCES.md) covers exact arithmetic, missingness and interpretation.

## Build and preview

From a checkout with Python 3.11 or newer:

```sh
python3 scripts/build_site.py --output build/site
python3 -m http.server 4191 --bind 127.0.0.1 --directory build/site
```

Open `http://127.0.0.1:4191/`. The builder needs only Python's standard library. It refuses an existing output destination; use a new directory for the next build and point the preview server at that directory. Opening the HTML directly with a `file:` URL cannot reliably fetch the local JSON; use the HTTP preview. Stop the preview with Ctrl+C.

Browser markup, scripts and styles live in `web/`. The builder copies only approved public assets, reconstructs the attributed country and climate archives through the existing strict exporters/readers, and publishes a complete output directory after validation. It does not consume a stored derived CSV as scientific evidence. A failed source validation, missing asset or study with no complete comparison year leaves no partially published destination. The new public site uses readable files and traversable directories; existing research archive permissions and output directories are preserved.

## Browser data and downloads

`data.json` is schema version 1. It records the tool version and four sections.

- `study` contains the complete reconstructed study rows, coverage summary, country/year choices, default year, calculation, source overviews and original retrieval timestamps.
- `manufacturing` contains the separate manufacturing source overview, all 30 country-year records and download paths. Its `source.original_manifest_sha256` identifies the manifest in `manufacturing-share.zip`.
- `changes` contains all 50 build-time endpoint reports, their relative JSON downloads and default selection. Reports are reconstructed from the same embedded inputs as the source ZIP; the browser does not calculate differences.
- `climate` contains the complete requested-year rows, source overview, reported availability counts, original raw-source identity and retrieval timestamp. Its `differences` field holds the full CLI report from the packaged input, also published at `downloads/global-co2-differences.json`. The browser checks the year pairs, source tokens, availability, counts and exact arithmetic identities against the annual ledger before rendering. Bar positions use floating point only for display.

Years are integers. Source and derived numeric values remain decimal strings. Source overviews retain identifiers, definitions, units, providers, source URLs and hashes. Only the downloadable provenance files include the new export timestamps. When only those timestamps change, the observations and calculations stay the same. The hashes in `study.sources[*].original_manifest_sha256` and the corresponding report fields, such as `inputs.gdp.original_manifest_sha256`, change to identify the new manifests in the ZIP. These hashes check file consistency and cannot authenticate the source.

Country and climate views provide full CSV, provenance, attribution and ZIP bundles under relative `downloads/` URLs. Year changes provides a JSON report for the selected measure and year pair, plus the corresponding source ZIP. Manufacturing offers a separate `manufacturing-share/` archive, CSV and source credits. The other four measures use the country study archive. The country filter does not narrow a download. Country ZIPs contain `country-study/` with the complete study and self-contained input bundles. Climate ZIPs contain `global-co2/` with the reconstructed NOAA archive. Attribution accompanies each; the code license does not replace data licenses. Original and newly embedded manifest lineage must be interpreted as described in the underlying study and climate guides.

The browser validates all four sections together before displaying any
view. The manufacturing archive must cover the same six countries and
five years as the country study. A row with a missing observation is
valid. A missing `manufacturing` section in `data.json`, or a mismatch
in country or year coverage, stops the views from loading and offers a retry.

To [reproduce a manufacturing comparison](BROWSER_CHANGES.md#download-and-reproduce),
extract `manufacturing-share.zip` from the same build as the JSON report.
Use the same EcoEvidence version as the report and run

```sh
python3 -m eco_evidence change --bundle manufacturing-share \
  --from-year 2019 --to-year 2023 --format json
```

To rebuild the country study and climate archive, extract their ZIPs and use new output directories.

```sh
python3 -m eco_evidence study \
  --gdp-bundle country-study/inputs/gdp \
  --population-bundle country-study/inputs/population \
  --renewables-bundle country-study/inputs/renewables \
  --output runs/country-replay
python3 -m eco_evidence climate --start-year 2020 --end-year 2026 \
  --offline global-co2 --output runs/climate-replay
```

The frontend reads this generated public JSON and changes the view locally. In Year changes, changing either year retains a strictly ascending pair; only compatible year options appear. Keyboard focus returns to the changed control, disclosures retain their state, and comparison tables can be focused and scrolled on narrow screens. It does not run Python, fetch new observations, accept archive uploads or send filter selections to an application server. If data cannot load, the interface offers a retry and a link to the repository. JavaScript is required for filtering; the no-JavaScript message identifies the alternative.

## Verification and deployment

Run the Python suite from the README, then the Node UI checks and a complete static build. Meaningful interface verification includes all three routes, all six climate pairs, all 50 country endpoint selections and their JSON downloads, the default and missing-data years, a country selection, exact download bytes, ZIP replay, keyboard access, 320px/375px/desktop layouts and data-load failure/retry. Static and unit checks complement actual browser interaction.

GitHub Actions verifies the interface on pull requests alongside the existing Python and installed-package checks. The Pages workflow rebuilds from verified archives and deploys `build/site` from `main`. Relative asset and download URLs support the `/eco-evidence/` project path. Pages configuration uses a custom Actions workflow; see [GitHub's Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
