/** Present Python's archived endpoint reports; never recalculate research results. */
import { archiveDateLabel, escapeHTML, statusLabel, studySources } from './ui.js';

export const CHANGE_INDICATORS = {
  gdp: { label: 'GDP · total output', unit: 'constant 2015 US$', code: 'NY.GDP.MKTP.KD' },
  population: { label: 'Population', unit: 'people', code: 'SP.POP.TOTL' },
  renewables: { label: 'Renewable energy share', unit: '% of total final energy consumption', code: 'EG.FEC.RNEW.ZS' },
};
const reasons = {
  endpoint_unavailable: 'Endpoint unavailable',
  zero_baseline: 'Undefined: earlier value is zero',
  negative_baseline: 'Not reported: earlier value is negative',
};
const object = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
const text = (value) => typeof value === 'string' && value.length <= 20000;
const decimal = (value) => typeof value === 'string' && value.length <= 512 && /^[+-]?\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?$/.test(value);
const integer = (value) => typeof value === 'string' && value.length <= 2048 && /^-?(?:0|[1-9]\d*)$/.test(value);
const zero = (value) => /^[+-]?0+(?:\.0+)?(?:[Ee][+-]?\d+)?$/.test(value);
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const requireValue = (condition) => { if (!condition) throw new Error('The archived comparison data is incomplete or inconsistent.'); };

function validateQuantity(value, unit, reason) {
  requireValue(object(value) && value.unit === unit);
  if (reason) {
    requireValue(value.status === 'not_calculated' && value.reason === reason
      && ['decimal_display', 'exact_numerator', 'exact_denominator'].every((key) => value[key] === null));
  } else {
    requireValue(value.status === 'calculated' && value.reason === null && decimal(value.decimal_display)
      && integer(value.exact_numerator) && integer(value.exact_denominator)
      && /^[1-9]\d*$/.test(value.exact_denominator));
  }
}

/** Check coverage, identity, missingness and presentation shape, not scientific authenticity. */
export function validateChanges(data) {
  const { changes, study } = data;
  requireValue(object(changes) && changes.schema_version === 1 && object(study));
  requireValue(Object.hasOwn(CHANGE_INDICATORS, changes.default_indicator)
    && study.years.includes(changes.default_from_year) && study.years.includes(changes.default_to_year)
    && changes.default_from_year < changes.default_to_year);
  const aliases = Object.keys(CHANGE_INDICATORS);
  requireValue(Array.isArray(changes.reports)
    && changes.reports.length === aliases.length * study.years.length * (study.years.length - 1) / 2);
  const choices = new Set();
  const countryCodes = study.countries.map((country) => country.code).sort();
  const sourceRows = new Map(study.rows.map((row) => [`${row.country_code}:${row.year}`, row]));
  for (const entry of changes.reports) {
    requireValue(object(entry) && Object.hasOwn(CHANGE_INDICATORS, entry.alias)
      && study.years.includes(entry.from_year) && study.years.includes(entry.to_year) && entry.from_year < entry.to_year);
    const key = `${entry.alias}-${entry.from_year}-${entry.to_year}`;
    requireValue(!choices.has(key) && entry.download === `downloads/changes/${key}.json`);
    choices.add(key);
    const report = entry.report;
    const indicator = CHANGE_INDICATORS[entry.alias];
    const source = study.sources.find((item) => item.alias === entry.alias);
    requireValue(object(report) && report.schema_version === 1 && report.artifact_type === 'endpoint_change_report'
      && report.tool === 'eco-evidence' && report.tool_version === data.tool_version && report.data_origin === study.data_origin
      && report.from_year === entry.from_year && report.to_year === entry.to_year);
    requireValue(object(report.input) && report.input.data_origin === study.data_origin
      && /^[a-f0-9]{64}$/.test(report.input.original_manifest_sha256)
      && same(report.input.indicator, source.indicator) && same(report.input.source, source.source)
      && same(report.input.raw_sources, source.raw_sources) && same(report.input.query, source.query)
      && report.input.indicator.code === indicator.code && report.input.indicator.unit === indicator.unit);
    requireValue(object(report.input.query) && report.input.query.indicator === indicator.code
      && same(report.input.query.countries, countryCodes) && report.input.query.start_year === study.years[0]
      && report.input.query.end_year === study.years.at(-1) && report.input.row_count === study.rows.length
      && object(report.input.counts) && same(report.input.counts, source.counts)
      && object(report.input.licensing) && same(report.input.licensing, source.licensing)
      && ['status', 'catalog_statement', 'catalog_url', 'terms_url', 'scope'].every((key) => text(report.input.licensing[key])));
    for (const status of ['available', 'missing', 'not_returned']) {
      requireValue(report.input.counts[status] === study.rows.filter((row) => row[`${entry.alias}_status`] === status).length);
    }
    requireValue(object(report.methodology) && object(report.methodology.numeric_representation)
      && report.methodology.numeric_representation.authoritative === 'exact_numerator / exact_denominator'
      && report.methodology.numeric_representation.decimal_display_significant_digits === 28
      && report.methodology.numeric_representation.decimal_display_rounding === 'ROUND_HALF_EVEN'
      && report.methodology.numeric_representation.decimal_display_is_authoritative === false
      && Array.isArray(report.limitations) && report.limitations.length > 0 && report.limitations.every(text));
    requireValue(['row_universe', 'endpoint_selection', 'absolute_change', 'relative_change_percent', 'arithmetic_scope', 'chronology', 'summary_counts']
      .every((key) => text(report.methodology[key])) && object(report.methodology.numeric_limits)
      && report.methodology.numeric_limits.max_coefficient_digits === 256
      && report.methodology.numeric_limits.min_adjusted_exponent === -100
      && report.methodology.numeric_limits.max_adjusted_exponent === 100
      && report.methodology.numeric_limits.selected_available_endpoints_only === true);
    requireValue(Array.isArray(report.rows) && same(report.rows.map((row) => row?.country_code).sort(), countryCodes));
    for (const row of report.rows) {
      for (const [endpoint, year] of [['from', entry.from_year], ['to', entry.to_year]]) {
        const cell = row[endpoint];
        const original = sourceRows.get(`${row.country_code}:${year}`);
        requireValue(object(cell) && cell.country_code === row.country_code && cell.year === year
          && cell.indicator_code === indicator.code && cell.indicator_name === source.indicator.name
          && cell.data_origin === study.data_origin);
        for (const field of ['value', 'status', 'unit', 'country_name', 'source_obs_status']) {
          requireValue(cell[field] === original[`${entry.alias}_${field}`]);
        }
      }
      const unavailable = row.from.status !== 'available' || row.to.status !== 'available';
      const relativeReason = unavailable ? 'endpoint_unavailable' : zero(row.from.value) ? 'zero_baseline'
        : row.from.value.startsWith('-') ? 'negative_baseline' : null;
      validateQuantity(row.absolute_change, entry.alias === 'renewables' ? 'percentage points' : indicator.unit,
        unavailable ? 'endpoint_unavailable' : null);
      validateQuantity(row.relative_change_percent, '%', relativeReason);
    }
    requireValue(object(report.summary) && report.summary.country_count === countryCodes.length
      && report.summary.both_endpoints_available_count === report.rows.filter((row) => row.absolute_change.status === 'calculated').length
      && report.summary.absolute_calculated_count === report.summary.both_endpoints_available_count
      && report.summary.relative_calculated_count === report.rows.filter((row) => row.relative_change_percent.status === 'calculated').length);
    requireValue(object(report.summary.endpoint_status_counts) && object(report.summary.relative_not_calculated_counts));
    for (const endpoint of ['from', 'to']) {
      requireValue(object(report.summary.endpoint_status_counts[endpoint]));
      for (const status of ['available', 'missing', 'not_returned']) {
        requireValue(report.summary.endpoint_status_counts[endpoint][status] === report.rows.filter((row) => row[endpoint].status === status).length);
      }
    }
    for (const reason of Object.keys(reasons)) {
      requireValue(report.summary.relative_not_calculated_counts[reason] === report.rows.filter((row) => row.relative_change_percent.reason === reason).length);
    }
  }
  return data;
}

export function selectChange(data, alias, fromYear, toYear, country = 'all') {
  const entry = data.changes.reports.find((item) => item.alias === alias && item.from_year === fromYear && item.to_year === toYear);
  if (!entry || (country !== 'all' && !data.study.countries.some((item) => item.code === country))) {
    throw new Error('Unsupported comparison filter.');
  }
  return { entry, rows: entry.report.rows.filter((row) => country === 'all' || row.country_code === country) };
}

/** Display rounding only. Full decimal strings and authoritative fractions stay available. */
export function roundedChange(value) {
  if (!decimal(value)) throw new Error('Expected a decimal string.');
  const number = Number(value);
  if (!Number.isFinite(number) || (number === 0 && !zero(value))) return value;
  if (number !== 0 && (Math.abs(number) < 0.005 || Math.abs(number) >= 1e15)) return number.toExponential(2);
  // Modern Intl formats decimal strings without first losing digits to a double.
  const formatted = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 }).format(number === 0 ? 0 : value);
  return /^-?0$/.test(formatted) && !zero(value) ? number.toExponential(2) : formatted;
}
const sourceCell = (cell) => cell.status === 'available' ? escapeHTML(cell.value)
  : `<span class="missing-value">${statusLabel(cell.status)}</span>`;
const quantity = (value, exact = false) => value.status === 'calculated'
  ? exact ? `${escapeHTML(value.decimal_display)}<span class="cell-note">Exact: ${escapeHTML(value.exact_numerator)} / ${escapeHTML(value.exact_denominator)}</span>`
    : escapeHTML(roundedChange(value.decimal_display))
  : `<span class="missing-value">${escapeHTML(reasons[value.reason])}</span>`;
const option = (value, label, selected) => `<option value="${escapeHTML(value)}"${selected ? ' selected' : ''}>${escapeHTML(label)}</option>`;

export function changeMarkup(data, alias = data.changes.default_indicator,
  fromYear = data.changes.default_from_year, toYear = data.changes.default_to_year, country = 'all') {
  const { entry, rows } = selectChange(data, alias, fromYear, toYear, country);
  const report = entry.report;
  const indicator = CHANGE_INDICATORS[alias];
  const name = (code) => data.study.countries.find((item) => item.code === code).name;
  const unit = alias === 'renewables' ? 'percentage points' : indicator.unit;
  const available = rows.filter((row) => row.absolute_change.status === 'calculated').length;
  return `<section class="dataset-header"><p class="source-label">World Bank · World Development Indicators</p><p class="archive-date">Source archive retrieved ${archiveDateLabel(report.input.raw_sources.map((source) => source.retrieved_at))}</p><p class="scope-note">Compare two selected years in the existing six-country archive. These differences do not show the path between years, annualized growth or a causal effect.</p></section>
    <form id="change-filters" class="filter-bar change-filters" aria-label="Compare two archived years">
      <div class="filter-field"><label for="change-indicator">Measure</label><select id="change-indicator">${Object.entries(CHANGE_INDICATORS).map(([key, item]) => option(key, item.label, key === alias)).join('')}</select></div>
      <div class="filter-field"><label for="change-from">From year</label><select id="change-from">${data.study.years.filter((year) => year < toYear).map((year) => option(year, year, year === fromYear)).join('')}</select></div>
      <div class="filter-field"><label for="change-to">To year</label><select id="change-to">${data.study.years.filter((year) => year > fromYear).map((year) => option(year, year, year === toYear)).join('')}</select></div>
      <div class="filter-field"><label for="change-country">Country</label><select id="change-country">${option('all', 'All six countries', country === 'all')}${data.study.countries.map((item) => option(item.code, item.name, item.code === country)).join('')}</select></div>
      <p class="filter-help">The earlier year must come first. Missing endpoints stay missing; nearby years are never substituted.</p>
    </form>
    <div class="download-bar"><a class="button button-primary" id="change-download" href="./${entry.download}" download>Download this comparison (JSON)</a><a class="button" href="./${data.study.downloads.bundle}" download>Download full source archive</a></div><p class="download-note">The comparison download includes all ${report.rows.length} countries for ${fromYear}–${toYear}, regardless of the country filter, with exact arithmetic, definitions and original source dates. This is an archived extract, not a live feed.</p>
    <section aria-labelledby="results-heading"><div class="section-heading"><h2 id="results-heading" tabindex="-1">${escapeHTML(indicator.label)} · ${fromYear} to ${toYear}</h2><p class="coverage-summary">${available} of ${rows.length} with both endpoints available</p></div>
      <p class="change-scroll-note" id="change-scroll-help">Scroll sideways to see every value. With the table focused, use the left and right arrow keys.</p><div class="table-scroll" tabindex="0" role="region" aria-label="Endpoint comparison table" aria-describedby="change-scroll-help"><table class="data-table change-table"><caption>Source values in ${escapeHTML(indicator.unit)}. Calculated changes are rounded for reading; full precision is below.</caption><thead><tr><th scope="col">Country</th><th scope="col">${fromYear}<span class="cell-note">Source value</span></th><th scope="col">${toYear}<span class="cell-note">Source value</span></th><th scope="col">Change<span class="cell-note">${escapeHTML(unit)}</span></th><th scope="col">Relative change<span class="cell-note">% of the earlier value</span></th></tr></thead><tbody>${rows.map((row) => `<tr data-change-country="${row.country_code}"><th scope="row">${escapeHTML(name(row.country_code))}<span class="country-code">${row.country_code}</span></th><td class="numeric">${sourceCell(row.from)}</td><td class="numeric">${sourceCell(row.to)}</td><td class="numeric">${quantity(row.absolute_change)}</td><td class="numeric">${quantity(row.relative_change_percent)}</td></tr>`).join('')}</tbody></table></div>
      <p class="legend-note">${alias === 'renewables' ? 'Renewable share is a percentage of total final energy consumption, not electricity generation. Its absolute change is in percentage points; relative change is in percent.' : alias === 'gdp' ? 'GDP here is total domestic output in constant 2015 US dollars, not GDP per person, household income or company performance.' : 'Population is the source’s total population estimate, not a count of customers or workers.'} No missing value becomes zero. Relative change is not reported for a zero or negative earlier value.</p>
    </section>
    <details class="detail-panel" data-detail="change-exact"><summary>Full precision, exact fractions and source flags</summary><div class="detail-body"><p>Main changes are rounded to two decimal places, with scientific notation for very small or large values. The displays below use 28 significant digits with half-even rounding. Exact fractions are authoritative; extra digits do not imply measurement accuracy.</p><div class="table-scroll" tabindex="0" role="region" aria-label="Exact change and source flag table"><table class="data-table exact-table"><caption>${fromYear}–${toYear}: full calculations and original endpoint labels</caption><thead><tr><th scope="col">Country and endpoint labels</th><th scope="col">Absolute change<span class="cell-note">${escapeHTML(unit)}</span></th><th scope="col">Relative change<span class="cell-note">%</span></th><th scope="col">Source status and flags</th></tr></thead><tbody>${rows.map((row) => `<tr><th scope="row">${row.country_code}<span class="cell-note">${fromYear}: ${escapeHTML(row.from.country_name)}<br>${toYear}: ${escapeHTML(row.to.country_name)}</span></th><td class="numeric">${quantity(row.absolute_change, true)}</td><td class="numeric">${quantity(row.relative_change_percent, true)}</td><td>${fromYear}: ${statusLabel(row.from.status)}; ${escapeHTML(row.from.source_obs_status || 'No source flag')}<br>${toYear}: ${statusLabel(row.to.status)}; ${escapeHTML(row.to.source_obs_status || 'No source flag')}</td></tr>`).join('')}</tbody></table></div></div></details>
    <details class="detail-panel" data-detail="change-method"><summary>How to interpret and reproduce this comparison</summary><div class="detail-body"><p>Absolute change is later minus earlier. Relative change is that difference divided by the positive earlier value, times 100. Only the selected years enter the calculation. Available values and country codes alone do not establish historical comparability or suitability for a research question.</p><p>Download and extract the full source archive. From an EcoEvidence checkout, run:</p><pre class="code-block"><code>python3 -m eco_evidence change \\\n  --bundle country-study/inputs/${alias} \\\n  --from-year ${fromYear} --to-year ${toYear} --format json</code></pre><p>This uses the same offline calculation as the downloaded comparison. Rebuilding the archive creates new manifest hashes, but retains original response bytes and retrieval dates. Hashes show consistency with supplied files, not source authentication. Built with EcoEvidence ${escapeHTML(data.tool_version)}.</p></div></details>
    ${studySources(data.study)}`;
}
