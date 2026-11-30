# EcoEvidence research interface

The [public interface](https://vikrammenon09.github.io/eco-evidence/) gives a browser entry point to two existing research workflows. It uses warm paper tones, editorial headings and restrained controls, taking visual inspiration from [Anthropic](https://www.anthropic.com/) while retaining EcoEvidence's identity. Essential filters and downloads precede the longer source and method notes. Licensed local fonts are included with their license files; the browser does not load remote font services.

## What you can explore

**Country evidence** displays the six-country, 2019–2023 [output and energy study](OUTPUT_ENERGY_STUDY.md). The initial year is the latest year with complete pairs for every country in this archived selection: 2021. Choosing a later year keeps each country's GDP-per-person calculation visible and explicitly identifies missing renewable observations. The selected countries are illustrative, not representative. Values are descriptive country context, not household income, purchasing power, company performance or a causal result. Renewable share means final energy consumption, not electricity generation.

**Global CO₂** displays the [NOAA global marine-surface archive](CLIMATE.md) for 2020–2026. Means and reported uncertainties retain their original decimal strings and ppm units. The absent 2026 record remains `not_returned`; it is not zero or an estimate. These values are atmospheric concentrations, not national emissions or company footprints. Reported uncertainty does not by itself establish a confidence interval or uncertainty for a difference.

Both views are archived examples. Their original UTC retrieval timestamps are distinct from a build/export timestamp or source revision label. Rebuilding the website does not collect a new source vintage. Full downloads include every requested row, regardless of the active browser filter. Unavailable values are never replaced or interpolated. Display rounding of derived GDP per person does not change its exact stored 28-significant-digit calculation or imply measurement accuracy.

## Build and preview

From a checkout with Python 3.11 or newer:

```sh
python3 scripts/build_site.py --output build/site
python3 -m http.server 4191 --bind 127.0.0.1 --directory build/site
```

Open `http://127.0.0.1:4191/`. The builder needs only Python's standard library. It refuses an existing output destination; use a new directory for the next build and point the preview server at that directory. Opening the HTML directly with a `file:` URL cannot reliably fetch the local JSON; use the HTTP preview. Stop the preview with Ctrl+C.

Browser markup, scripts and styles live in `web/`. The builder copies only approved public assets, reconstructs the attributed country and climate archives through the existing strict exporters/readers, and publishes a complete output directory after validation. It does not consume a stored derived CSV as scientific evidence. A failed source validation, missing asset or study with no complete comparison year leaves no partially published destination. The new public site uses readable files and traversable directories; existing research archive permissions and output directories are preserved.

## Browser data and downloads

`data.json` is schema version 1. It records the tool version and two views:

- `study` contains the complete reconstructed study rows, coverage summary, country/year choices, default year, calculation, source overviews and original retrieval timestamps.
- `climate` contains the complete requested-year rows, source overview, reported availability counts, original raw-source identity and retrieval timestamp.

Years are integers; source and derived numeric values remain decimal strings. Source overviews retain identifiers, definitions, units, providers, source URLs and hashes. `data.json` omits newly generated export timestamps, so rebuilding unchanged inputs and code produces the same browser data. The downloadable provenance files separately record the new export timestamp. Hashes establish consistency with the trusted supplied archive; they are not signatures from the upstream provider.

Each view provides its full CSV, provenance, attribution and ZIP bundle under relative `downloads/` URLs. Country ZIPs contain `country-study/` with the complete study and self-contained input bundles. Climate ZIPs contain `global-co2/` with the reconstructed NOAA archive. Attribution accompanies each; the code license does not replace data licenses. Original and newly embedded manifest lineage must be interpreted as described in the underlying study and climate guides.

After extracting the ZIPs, reproduce them from the repository checkout using new output directories:

```sh
python3 -m eco_evidence study \
  --gdp-bundle country-study/inputs/gdp \
  --population-bundle country-study/inputs/population \
  --renewables-bundle country-study/inputs/renewables \
  --output runs/country-replay
python3 -m eco_evidence climate --start-year 2020 --end-year 2026 \
  --offline global-co2 --output runs/climate-replay
```

The frontend reads this generated public JSON and changes the view locally. It does not run Python, fetch new observations, accept archive uploads or send filter selections to an application server. If data cannot load, the interface offers a retry and a link to the repository. JavaScript is required for filtering; the no-JavaScript message identifies the alternative.

## Verification and deployment

Run the Python suite from the README, then the Node UI checks and a complete static build. Meaningful interface verification includes both routes, the default and missing-data years, a country selection, exact download bytes, ZIP replay, keyboard access, 320px/375px/desktop layouts and data-load failure/retry. Static and unit checks complement actual browser interaction.

GitHub Actions verifies the interface on pull requests alongside the existing Python and installed-package checks. The Pages workflow rebuilds from verified archives and deploys `build/site` from `main`. Relative asset and download URLs support the `/eco-evidence/` project path. Pages configuration uses a custom Actions workflow; see [GitHub's Pages documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages).
