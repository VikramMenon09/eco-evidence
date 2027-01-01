/** Presentation of build-time validated archives; no economic/source calculations. */
const SOURCE_STATUSES = new Set(["available", "missing", "not_returned"]);
const STATUS_LABELS = { available: "Available", missing: "Source reports missing", not_returned: "Not returned", derived: "Derived", not_derived: "Not derived" };
const DOWNLOADS = {
  study: { csv: "downloads/study.csv", bundle: "downloads/country-study.zip", provenance: "downloads/study-provenance.json", attribution: "downloads/country-ATTRIBUTION.md" },
  climate: { csv: "downloads/global-co2.csv", bundle: "downloads/global-co2.zip", differences: "downloads/global-co2-differences.json", provenance: "downloads/climate-provenance.json", attribution: "downloads/climate-ATTRIBUTION.md" },
};
export const escapeHTML = (value) => String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const isObject = (value) => value && typeof value === "object" && !Array.isArray(value);
const requireValue = (condition) => { if (!condition) throw new Error("The archived data file has an unsupported or incomplete structure."); };
const decimal = (value) => typeof value === "string" && value.length <= 512 && /^[+-]?\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?$/.test(value);
const text = (value) => typeof value === "string" && value.length <= 20000;
const isYears = (value) => Array.isArray(value) && value.length > 0 && value.length <= 250 && value.every((year, i) => Number.isInteger(year) && year >= 1800 && year <= 9999 && (i === 0 || year > value[i - 1]));
const dates = (values) => Array.isArray(values) && values.length > 0 && values.every((date) => typeof date === "string" && /Z$/.test(date) && Number.isFinite(Date.parse(date)));

/** Fail visibly on a partial/wrong payload instead of showing plausible empty data. */
export function validateEvidence(data) {
  requireValue(isObject(data) && data.schema_version === 1 && text(data.tool_version));
  const { study, climate } = data;
  requireValue(isObject(study) && isObject(climate) && study.data_origin === "worldbank_api" && climate.data_origin === "noaa_gml");
  requireValue(isYears(study.years) && study.years.includes(study.default_year));
  requireValue(Array.isArray(study.countries) && study.countries.length > 0 && study.countries.length <= 100);
  const countries = new Set();
  for (const country of study.countries) {
    requireValue(isObject(country) && /^[A-Z]{3}$/.test(country.code) && text(country.name) && country.name.trim() && !countries.has(country.code));
    countries.add(country.code);
  }
  requireValue(Array.isArray(study.rows) && study.rows.length === countries.size * study.years.length);
  const seen = new Set();
  for (const row of study.rows) {
    requireValue(isObject(row) && countries.has(row.country_code) && study.years.includes(row.year) && row.data_origin === study.data_origin);
    const key = `${row.country_code}:${row.year}`;
    requireValue(!seen.has(key)); seen.add(key);
    for (const alias of ["gdp", "population", "renewables"]) {
      const status = row[`${alias}_status`];
      requireValue(SOURCE_STATUSES.has(status));
      requireValue(status === "available" ? decimal(row[`${alias}_value`]) : row[`${alias}_value`] === "");
      for (const field of ["unit", "country_name", "source_obs_status"]) requireValue(text(row[`${alias}_${field}`]));
    }
    requireValue(row.gdp_unit === "constant 2015 US$" && row.population_unit === "people" && row.renewables_unit === "% of total final energy consumption");
    requireValue(["derived", "not_derived"].includes(row.gdp_per_person_status));
    requireValue(row.gdp_per_person_status === "derived" ? decimal(row.gdp_per_person) : row.gdp_per_person === "");
    requireValue(row.gdp_per_person_unit === "constant 2015 US$ per person" && text(row.gdp_per_person_reason));
    requireValue(["true", "false"].includes(row.pair_complete) && text(row.pair_exclusion_reasons));
  }
  requireValue(dates(study.retrieved_at) && Array.isArray(study.sources) && study.sources.length === 3);
  const aliases = study.sources.map((source) => source.alias);
  requireValue(["gdp", "population", "renewables"].every((alias) => aliases.filter((item) => item === alias).length === 1));
  for (const source of study.sources) {
    requireValue(isObject(source.indicator) && text(source.indicator.name) && text(source.indicator.code) && text(source.indicator.source_note) && text(source.indicator.source_organization));
    requireValue(isObject(source.source) && text(source.source.name));
    requireValue(Array.isArray(source.raw_sources) && source.raw_sources.length > 0 && source.raw_sources.every((item) =>
      isObject(item) && text(item.url) && dates([item.retrieved_at]) && /^[a-f0-9]{64}$/.test(item.sha256)
      && (!Object.hasOwn(item, "role") || text(item.role))));
  }
  requireValue(isObject(study.calculation) && text(study.interpretation));
  requireValue(isYears(climate.years) && Array.isArray(climate.rows) && climate.rows.length === climate.years.length);
  const climateYears = new Set();
  for (const row of climate.rows) {
    requireValue(isObject(row) && climate.years.includes(row.year) && !climateYears.has(row.year)); climateYears.add(row.year);
    requireValue(row.data_origin === climate.data_origin && row.unit === "ppm" && row.spatial_scope === "global_marine_surface" && ["available", "not_returned"].includes(row.status));
    requireValue(row.status === "available" ? decimal(row.co2_mean) && decimal(row.co2_uncertainty) : row.co2_mean === "" && row.co2_uncertainty === "");
  }
  requireValue(dates(climate.retrieved_at) && isObject(climate.source)
    && ["name", "uncertainty_definition", "revision_caveat", "source_file_creation", "citation_doi", "data_use_url"]
      .every((field) => text(climate.source[field])));
  requireValue(isObject(climate.raw_source) && text(climate.raw_source.url) && dates([climate.raw_source.retrieved_at]) && /^[a-f0-9]{64}$/.test(climate.raw_source.sha256));
  for (const [key, dataset] of [["study", study], ["climate", climate]]) {
    requireValue(isObject(dataset.downloads));
    for (const [name, path] of Object.entries(DOWNLOADS[key])) requireValue(dataset.downloads[name] === path);
  }
  return data;
}

export function statusLabel(status) {
  if (!Object.hasOwn(STATUS_LABELS, status)) throw new Error("Unsupported source status.");
  return STATUS_LABELS[status];
}

/** Display rounding only; original decimal strings remain in detail and CSV. */
export function roundedDerived(value) {
  if (!decimal(value)) throw new Error("Expected a decimal string.");
  const number = Number(value);
  const zero = /^[+-]?0+(?:\.0+)?(?:[Ee][+-]?\d+)?$/.test(value);
  if (!Number.isFinite(number) || (number === 0 && !zero)) return value;
  if (number !== 0 && Math.abs(number) < 1) return number.toExponential(2);
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(number === 0 ? 0 : number);
}

export function selectStudyRows(study, year, country = "all") {
  if (!study.years.includes(year) || (country !== "all" && !study.countries.some((item) => item.code === country))) throw new Error("Unsupported study filter.");
  return study.rows.filter((row) => row.year === year && (country === "all" || row.country_code === country));
}

export function archiveDateLabel(timestamps) {
  const days = [...new Set(timestamps.map((stamp) => new Date(stamp).toISOString().slice(0, 10)))].sort();
  const label = (day) => new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(day));
  return days.length === 1 ? `${label(days[0])} UTC` : `${label(days[0])} – ${label(days.at(-1))} UTC`;
}

function externalLink(url, label) {
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== "https:") return escapeHTML(label);
    return `<a href="${escapeHTML(parsed.href)}" target="_blank" rel="noreferrer">${escapeHTML(label)}</a>`;
  } catch { return escapeHTML(label); }
}
const downloadable = (href, label, primary = false) => `<a class="button${primary ? " button-primary" : ""}" href="./${escapeHTML(href)}" download>${escapeHTML(label)}</a>`;
const sourceValue = (row, alias) => row[`${alias}_status`] === "available" ? escapeHTML(row[`${alias}_value`]) : `<span class="missing-value">${statusLabel(row[`${alias}_status`])}</span>`;
const countryName = (study, code) => study.countries.find((country) => country.code === code).name;
const exactGDP = (row) => row.gdp_per_person_status === "derived" ? escapeHTML(row.gdp_per_person) : `<span class="missing-value">Not derived</span><span class="cell-note">${escapeHTML(row.gdp_per_person_reason)}</span>`;

function sourceArticle(item, alias) {
  return `<article class="source-item">
    <h3>${escapeHTML(item.indicator.name)}</h3>
    <p>${escapeHTML(item.indicator.source_note)}</p>
    <dl class="metadata-list">
      <dt>Series</dt><dd>${escapeHTML(item.indicator.code)}</dd>
      <dt>Provider</dt><dd>${escapeHTML(item.indicator.source_organization)}</dd>
      <dt>Dataset</dt><dd>${escapeHTML(item.source.name)}</dd>
      <dt>Database update label</dt><dd>${escapeHTML(item.source.last_updated ?? "Not reported")}. This is not an observation's measurement date.</dd>
    </dl>
    <details class="detail-panel" data-detail="study-requests-${escapeHTML(alias)}">
      <summary>Original requests and hashes</summary>
      <div class="detail-body">${item.raw_sources.map((raw) => `<p>${externalLink(raw.url, raw.role || "Original source request")}
        <br>Retrieved ${escapeHTML(raw.retrieved_at)}<br><span class="hash-value">SHA-256 ${escapeHTML(raw.sha256)}</span></p>`).join("")}</div>
    </details>
  </article>`;
}

export function manufacturingSources({ source, downloads }) {
  return `<details class="detail-panel" data-detail="manufacturing-sources">
    <summary>Sources, attribution and retrieval dates</summary><div class="detail-body">
      <div class="source-list">${sourceArticle(source, "manufacturing")}</div>
      <p class="attribution-note">The World Bank, World Development Indicators.
        The ${externalLink("https://data.worldbank.org/indicator/NV.IND.MANF.ZS", "manufacturing series")}
        is licensed under ${externalLink("https://creativecommons.org/licenses/by/4.0/", "CC BY 4.0")}.
        Keep the source credits and ${externalLink("https://www.worldbank.org/ext/en/legal/terms-conditions/datasets", "World Bank dataset terms")} with the data.
        EcoEvidence calculated the changes independently.</p>
      <div class="provenance-links">${downloadable(downloads.attribution, "Full attribution and reuse notes")}${downloadable(downloads.provenance, "Manufacturing provenance")}</div>
    </div></details>`;
}

export function studySources(study) {
  return `<details class="detail-panel" data-detail="study-sources"><summary>Sources, attribution and retrieval dates</summary><div class="detail-body">
    <div class="source-list">${study.sources.map((item) => sourceArticle(item, item.alias)).join("")}</div>
    <p class="attribution-note">World Bank World Development Indicators. Renewable-energy series: IEA, Energy Statistics Data Browser (accessed by the World Bank 25 March 2025). The three series and named IEA product were reviewed as CC BY 4.0; retain the attribution and terms in the archive. ${externalLink("https://creativecommons.org/licenses/by/4.0/", "CC BY 4.0")} · ${externalLink("https://www.worldbank.org/ext/en/legal/terms-conditions/datasets", "World Bank dataset terms")}</p>
    <p class="attribution-note">This is a work derived by EcoEvidence from IEA material and EcoEvidence is solely liable and responsible for this derived work. The derived work is not endorsed by the IEA or its Member countries in any manner.</p>
    <div class="provenance-links">${downloadable(study.downloads.attribution, "Full attribution and reuse notes")}${downloadable(study.downloads.provenance, "Study provenance")}</div>
  </div></details>`;
}

export function studyMarkup(data, year = data.study.default_year, country = "all") {
  const study = data.study;
  const rows = selectStudyRows(study, year, country);
  const complete = rows.filter((row) => row.pair_complete === "true").length;
  const tableRows = rows.map((row) => `<tr data-country="${row.country_code}" data-year="${row.year}"><th scope="row">${escapeHTML(countryName(study, row.country_code))}<span class="country-code">${row.country_code}</span></th><td class="numeric">${row.gdp_per_person_status === "derived" ? escapeHTML(roundedDerived(row.gdp_per_person)) : '<span class="missing-value">Not derived</span>'}</td><td class="numeric">${sourceValue(row, "renewables")}</td></tr>`).join("");
  return `<section class="dataset-header"><p class="source-label">World Bank · World Development Indicators</p><p class="archive-date">Source archive retrieved ${archiveDateLabel(study.retrieved_at)}</p><p class="scope-note">Country-level domestic output and final energy use. GDP per person is not household income, purchasing power or company performance. These comparisons do not establish causality.</p></section>
    <form class="filter-bar" id="study-filters"><div class="filter-field"><label for="study-year">Year</label><select id="study-year" name="year" aria-describedby="study-year-help">${study.years.map((value) => `<option value="${value}"${value === year ? " selected" : ""}>${value}</option>`).join("")}</select></div><div class="filter-field"><label for="study-country">Country</label><select id="study-country" name="country"><option value="all"${country === "all" ? " selected" : ""}>All ${study.countries.length} countries</option>${study.countries.map((item) => `<option value="${item.code}"${country === item.code ? " selected" : ""}>${escapeHTML(item.name)}</option>`).join("")}</select></div><p class="filter-help" id="study-year-help">${study.default_year} is the latest year with both measures for every country in this archived extract.</p></form>
    <div class="download-bar">${downloadable(study.downloads.csv, `Download all ${study.rows.length} rows (CSV)`, true)}${downloadable(study.downloads.bundle, "Download full source archive")}</div><p class="download-note">Downloads contain all ${study.countries.length} countries and ${study.years[0]}–${study.years.at(-1)}, regardless of the filters. GDP per person is rounded here; its original calculated decimal string is retained in the CSV and exact-value detail.</p>
    <section aria-labelledby="results-heading"><div class="section-heading"><h2 id="results-heading" tabindex="-1">${year} country comparison</h2><p class="coverage-summary">${rows.length} ${rows.length === 1 ? "record" : "records"} · ${complete} with both measures available</p></div><div class="table-scroll"><table class="data-table study-table"><caption>${year} · ${country === "all" ? "All selected countries" : escapeHTML(countryName(study, country))}</caption><thead><tr><th scope="col">Country</th><th scope="col">GDP per person<span class="cell-note">constant 2015 US$ per person · derived, rounded</span></th><th scope="col">Renewable energy share<span class="cell-note">% of total final energy consumption</span></th></tr></thead><tbody>${tableRows}</tbody></table></div><p class="legend-note">“Source reports missing” means the source returned no value. “Not returned” means the requested record was absent. Neither means zero. Renewable energy share concerns final energy use, not electricity generation.</p></section>
    <details class="detail-panel" data-detail="study-exact"><summary>Exact values and source status</summary><div class="detail-body"><p>These are the stored strings for the filtered records. GDP per person was calculated offline from GDP and population using 28 significant digits and half-even rounding; this page does not recalculate it.</p><div class="table-scroll" tabindex="0" role="region" aria-label="Exact country values and source status, horizontally scrollable"><table class="data-table exact-table"><caption>${year} exact values · ${rows.length} ${rows.length === 1 ? "record" : "records"}</caption><thead><tr><th scope="col">Country</th><th scope="col">GDP per person<span class="cell-note">constant 2015 US$ per person</span></th><th scope="col">GDP<span class="cell-note">constant 2015 US$</span></th><th scope="col">Population<span class="cell-note">people</span></th><th scope="col">Renewables<span class="cell-note">% of total final energy</span></th><th scope="col">Source flags and pair status</th></tr></thead><tbody>${rows.map((row) => `<tr><th scope="row">${escapeHTML(countryName(study, row.country_code))}</th><td class="numeric">${exactGDP(row)}${row.gdp_per_person_status === "derived" ? '<span class="cell-note">Derived</span>' : ""}</td><td class="numeric">${sourceValue(row, "gdp")}<span class="cell-note">${statusLabel(row.gdp_status)}</span></td><td class="numeric">${sourceValue(row, "population")}<span class="cell-note">${statusLabel(row.population_status)}</span></td><td class="numeric">${sourceValue(row, "renewables")}<span class="cell-note">${statusLabel(row.renewables_status)}</span></td><td>GDP: ${escapeHTML(row.gdp_source_obs_status || "No source flag")}<br>Population: ${escapeHTML(row.population_source_obs_status || "No source flag")}<br>Renewables: ${escapeHTML(row.renewables_source_obs_status || "No source flag")}<span class="cell-note">${row.pair_complete === "true" ? "Both measures available" : escapeHTML(row.pair_exclusion_reasons)}</span></td></tr>`).join("")}</tbody></table></div></div></details>
    ${studySources(study)}
    <details class="detail-panel" data-detail="study-reproduce"><summary>Reproduce this study</summary><div class="detail-body"><p>Download and extract the full source archive. From an EcoEvidence checkout, reconstruct the study into a new output directory without requesting new data:</p><pre class="code-block"><code>python3 -m eco_evidence study \\\n  --gdp-bundle country-study/inputs/gdp \\\n  --population-bundle country-study/inputs/population \\\n  --renewables-bundle country-study/inputs/renewables \\\n  --output runs/country-study-replay</code></pre><p>Hash checks establish consistency with the supplied files, not independent source authentication. Retain the archive, source attribution and repository history together. Built with EcoEvidence ${escapeHTML(data.tool_version)}.</p></div></details>`;
}

export function climateMarkup(data) {
  const climate = data.climate;
  const ordered = [...climate.rows].sort((a, b) => a.year - b.year);
  const latest = ordered.filter((row) => row.status === "available").at(-1);
  const absent = ordered.filter((row) => row.status === "not_returned").map((row) => row.year);
  return `<div class="download-bar co2-downloads">
      ${downloadable(climate.downloads.differences, "Download all changes (JSON)", true)}
      ${downloadable(climate.downloads.csv, `Download all ${ordered.length} years (CSV)`)}
      ${downloadable(climate.downloads.bundle, "Download full source archive")}
    </div>
    <p class="download-note">The ${climate.years[0]}–${climate.years.at(-1)} data come from an archived extract, not a live feed. Each download covers the full period.</p>
    ${latest ? `<p class="climate-latest">Latest available in this archive · ${latest.year} <strong>${escapeHTML(latest.co2_mean)} <span>ppm</span></strong> with reported uncertainty of ${escapeHTML(latest.co2_uncertainty)} ppm</p>` : '<p class="empty-state">No annual means were returned for the requested years. Every requested year remains in the table.</p>'}
    <p class="scope-note">Global marine-surface atmospheric concentration, not emissions, national inventories or a company footprint. Reported uncertainty is not converted to a confidence interval.</p>
    <section aria-labelledby="results-heading"><div class="section-heading"><h2 id="results-heading" tabindex="-1">The annual record</h2><p class="coverage-summary">${ordered.filter((row) => row.status === "available").length} available · ${absent.length} not returned</p></div><div class="table-scroll"><table class="data-table climate-table"><caption>Global marine-surface CO₂ · annual means in dry-air ppm</caption><thead><tr><th scope="col">Year</th><th scope="col">Annual mean<span class="cell-note">ppm</span></th><th scope="col">Reported uncertainty<span class="cell-note">ppm</span></th><th scope="col">Status</th></tr></thead><tbody>${ordered.map((row) => `<tr data-year="${row.year}"><th scope="row">${row.year}</th><td class="numeric">${row.status === "available" ? escapeHTML(row.co2_mean) : '<span class="missing-value">Not returned</span>'}</td><td class="numeric">${row.status === "available" ? escapeHTML(row.co2_uncertainty) : '<span class="missing-value">Not returned</span>'}</td><td>${statusLabel(row.status)}</td></tr>`).join("")}</tbody></table></div>${absent.length ? `<p class="legend-note">${absent.join(", ")} ${absent.length === 1 ? "was" : "were"} requested but not returned in the archived source. Missing entries are not zero or estimates.</p>` : ""}</section>
    <details class="detail-panel" data-detail="climate-source"><summary>Source, uncertainty and revision notes</summary><div class="detail-body"><p>NOAA Global Monitoring Laboratory, Boulder, Colorado, USA, Carbon Cycle and Greenhouse Gases group. Cite Lan, X., Tans, P. and K. W. Thoning, <em>Trends in globally-averaged CO₂ determined from NOAA Global Monitoring Laboratory measurements</em>. ${externalLink(climate.source.citation_doi, "Dataset DOI")}</p><dl class="metadata-list"><dt>Series</dt><dd>${escapeHTML(climate.source.name)}</dd><dt>Source file creation label</dt><dd>${escapeHTML(climate.source.source_file_creation)} · no timezone is reported; this is separate from retrieval.</dd><dt>Original retrieval</dt><dd>${escapeHTML(climate.raw_source.retrieved_at)}</dd><dt>Source</dt><dd>${externalLink(climate.raw_source.url, "NOAA archived-source endpoint")}</dd><dt>SHA-256</dt><dd class="hash-value">${escapeHTML(climate.raw_source.sha256)}</dd></dl><h3>Reported uncertainty</h3><p>${escapeHTML(climate.source.uncertainty_definition)}</p><h3>Source revision caveat</h3><p>${escapeHTML(climate.source.revision_caveat)}</p><p>${externalLink(climate.source.data_use_url, "NOAA data-use policy")}. No Creative Commons license is inferred. EcoEvidence is independent and is not endorsed by NOAA.</p><div class="provenance-links">${downloadable(climate.downloads.attribution, "Full attribution and reuse notes")}${downloadable(climate.downloads.provenance, "Archive provenance")}</div></div></details>
    <details class="detail-panel" data-detail="climate-reproduce"><summary>Reproduce the changes and the annual record</summary><div class="detail-body">
      <p>Extract the full source archive. Run the following command from the matching EcoEvidence checkout to reproduce the changes JSON using the extracted folder.</p>
      <pre class="code-block"><code>python3 -m eco_evidence climate-differences --bundle global-co2 --format json</code></pre>
      <p>To rebuild the annual record offline, choose a new output directory.</p><pre class="code-block"><code>python3 -m eco_evidence climate --start-year ${climate.years[0]} --end-year ${climate.years.at(-1)} \\\n  --offline global-co2 --output runs/global-co2-replay</code></pre><p>The full original source file, exact query, source headers and attribution travel with the archive. Hashes establish consistency with supplied files, not independent source authentication. Built with EcoEvidence ${escapeHTML(data.tool_version)}.</p></div></details>`;
}
