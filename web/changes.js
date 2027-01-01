/** Present Python's archived endpoint reports; never recalculate research results. */
import { archiveDateLabel, escapeHTML, manufacturingSources, statusLabel, studySources } from './ui.js';

export const CHANGE_INDICATORS = {
  gdp: { label: 'GDP · total output', unit: 'constant 2015 US$', code: 'NY.GDP.MKTP.KD' },
  gdp_per_person: { label: 'GDP per person', unit: 'constant 2015 US$ per person' },
  manufacturing: { label: 'Manufacturing share of GDP', unit: '% of GDP', code: 'NV.IND.MANF.ZS', changeUnit: 'percentage points' },
  population: { label: 'Population', unit: 'people', code: 'SP.POP.TOTL' },
  renewables: { label: 'Renewable energy share', unit: '% of total final energy consumption', code: 'EG.FEC.RNEW.ZS', changeUnit: 'percentage points' },
};
const components = ['gdp', 'population'];
const statuses = ['available', 'missing', 'not_returned'];
const ratioReasons = {
  gdp_missing: 'GDP missing', gdp_not_returned: 'GDP not returned',
  population_missing: 'Population missing', population_not_returned: 'Population not returned',
  population_zero: 'Population is zero',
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

function validateInput(study, countryCodes, alias, input, manufacturing) {
  const source = manufacturing ? manufacturing.source : study.sources.find((item) => item.alias === alias);
  const rows = manufacturing ? manufacturing.rows : study.rows;
  const field = manufacturing ? 'status' : `${alias}_status`;
  const indicator = CHANGE_INDICATORS[alias];
  requireValue(object(input) && object(source) && input.data_origin === study.data_origin
    && /^[a-f0-9]{64}$/.test(input.original_manifest_sha256)
    && input.original_manifest_sha256 === source.original_manifest_sha256
    && same(input.indicator, source.indicator) && same(input.source, source.source)
    && same(input.raw_sources, source.raw_sources) && same(input.query, source.query)
    && input.indicator.code === indicator.code && input.indicator.unit === indicator.unit);
  requireValue(object(input.query) && input.query.indicator === indicator.code
    && same(input.query.countries, countryCodes) && input.query.start_year === study.years[0]
    && input.query.end_year === study.years.at(-1) && input.row_count === rows.length
    && object(input.counts) && same(input.counts, source.counts)
    && object(input.licensing) && same(input.licensing, source.licensing)
    && ['status', 'catalog_statement', 'catalog_url', 'terms_url', 'scope'].every((key) => text(input.licensing[key])));
  for (const status of statuses) {
    requireValue(input.counts[status] === rows.filter((row) => row[field] === status).length);
  }
}

// This archive has its own retrieval dates and manifest. Its rows are the
// standalone WDI CSV cells, independent of the three-input country study.
function manufacturingLedger(archive, countryCodes, years) {
  const { code, unit } = CHANGE_INDICATORS.manufacturing;
  requireValue(object(archive) && object(archive.source) && object(archive.downloads)
    && archive.downloads.bundle === 'downloads/manufacturing-share.zip'
    && archive.downloads.csv === 'downloads/manufacturing-share.csv'
    && archive.downloads.provenance === 'downloads/manufacturing-provenance.json'
    && archive.downloads.attribution === 'downloads/manufacturing-ATTRIBUTION.md');
  const { indicator, source, raw_sources: requests, data_origin: origin } = archive.source;
  requireValue(origin === 'worldbank_api' && indicator?.name === 'Manufacturing, value added (% of GDP)'
    && indicator.api_unit === '' && indicator.code === code && indicator.unit === unit
    && text(indicator.source_note) && indicator.source_note.trim()
    && text(indicator.source_organization) && indicator.source_organization.trim()
    && source?.id === '2' && source.name === 'World Development Indicators'
    && (source.last_updated === null || /^\d{4}-\d{2}-\d{2}$/.test(source.last_updated)));
  const countries = `country/${countryCodes.join(';')}`;
  const urls = {
    country_metadata: `${countries}?`,
    indicator_metadata: `indicator/${code}?source=2&`,
    observations: `${countries}/indicator/${code}?source=2&date=${years[0]}%3A${years.at(-1)}&`,
  };
  requireValue(Array.isArray(requests) && requests.length === 3);
  for (const [role, path] of Object.entries(urls)) {
    const request = requests.find((item) => item?.role === role);
    requireValue(request?.url === `https://api.worldbank.org/v2/${path}format=json&per_page=1000&page=1`
      && text(request.retrieved_at) && request.retrieved_at.endsWith('Z')
      && Number.isFinite(Date.parse(request.retrieved_at)) && /^[a-f0-9]{64}$/.test(request.sha256));
  }
  requireValue(Array.isArray(archive.rows) && archive.source.row_count === archive.rows.length
    && archive.rows.length === countryCodes.length * years.length);
  const ledger = new Map();
  for (const row of archive.rows) {
    requireValue(object(row) && countryCodes.includes(row.country_code) && years.includes(row.year)
      && row.data_origin === origin && row.indicator_code === code && row.indicator_name === indicator.name
      && text(row.country_name) && row.country_name.trim() && text(row.source_obs_status)
      && row.unit === unit && statuses.includes(row.status)
      && (row.status === 'available' ? decimal(row.value) : row.value === ''));
    const key = `${row.country_code}:${row.year}`;
    requireValue(!ledger.has(key));
    ledger.set(key, row);
  }
  return ledger;
}

function validateSource(cell, original, alias, input) {
  requireValue(object(cell) && cell.country_code === original.country_code && cell.year === original.year
    && cell.indicator_code === input.indicator.code && cell.indicator_name === input.indicator.name
    && cell.data_origin === input.data_origin);
  for (const field of ['value', 'status', 'unit', 'country_name', 'source_obs_status']) {
    requireValue(cell[field] === original[`${alias}_${field}`]);
  }
}

// Exact division can retain trailing zeros in the study but omit them in
// the comparison. Match decimal strings without reducing them to floats.
function decimalKey(value) {
  requireValue(decimal(value));
  if (zero(value)) return '0';
  const [coefficient, exponent = '0'] = value.toLowerCase().split('e');
  requireValue(Math.abs(Number(exponent)) <= 1000);
  const [whole, part = ''] = coefficient.split('.');
  const digits = (whole + part).replace(/^\+?0*/, '');
  const significant = digits.replace(/0+$/, '');
  return `${significant}e${Number(exponent) - part.length + digits.length - significant.length}`;
}

function validateRatio(cell, original, inputs) {
  requireValue(object(cell) && cell.country_code === original.country_code && cell.year === original.year);
  const missing = [];
  for (const alias of components) {
    validateSource(cell[alias], original, alias, inputs[alias]);
    if (cell[alias].status !== 'available') missing.push(`${alias}_${cell[alias].status}`);
  }
  if (cell.population.status === 'available' && zero(cell.population.value)) missing.push('population_zero');
  const reason = missing.join(';');
  requireValue(original.gdp_per_person_reason === reason
    && original.gdp_per_person_status === (reason ? 'not_derived' : 'derived'));
  validateQuantity(cell.gdp_per_person, CHANGE_INDICATORS.gdp_per_person.unit, reason);
  if (!reason) requireValue(decimalKey(cell.gdp_per_person.decimal_display) === decimalKey(original.gdp_per_person));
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
  const manufacturingRows = manufacturingLedger(data.manufacturing, countryCodes, study.years);
  for (const entry of changes.reports) {
    requireValue(object(entry) && Object.hasOwn(CHANGE_INDICATORS, entry.alias)
      && study.years.includes(entry.from_year) && study.years.includes(entry.to_year) && entry.from_year < entry.to_year);
    const key = `${entry.alias}-${entry.from_year}-${entry.to_year}`;
    requireValue(!choices.has(key) && entry.download === `downloads/changes/${key}.json`);
    choices.add(key);
    const report = entry.report;
    const indicator = CHANGE_INDICATORS[entry.alias];
    const derived = entry.alias === 'gdp_per_person';
    const manufacturing = entry.alias === 'manufacturing';
    const type = derived ? 'gdp_per_person_change_report' : 'endpoint_change_report';
    requireValue(object(report) && report.schema_version === 1 && report.artifact_type === type
      && report.tool === 'eco-evidence' && report.tool_version === data.tool_version && report.data_origin === study.data_origin
      && report.from_year === entry.from_year && report.to_year === entry.to_year);
    if (derived) {
      requireValue(object(report.inputs) && same(Object.keys(report.inputs).sort(), components)
        && text(report.methodology?.gdp_per_person));
      for (const alias of components) validateInput(study, countryCodes, alias, report.inputs[alias]);
    } else {
      validateInput(study, countryCodes, entry.alias, report.input, manufacturing ? data.manufacturing : null);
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
        const key = `${row.country_code}:${year}`;
        const original = sourceRows.get(key);
        if (derived) validateRatio(cell, original, report.inputs);
        else if (manufacturing) requireValue(same(cell, manufacturingRows.get(key)));
        else validateSource(cell, original, entry.alias, report.input);
      }
      const unavailable = [row.from, row.to].some((cell) => derived
        ? cell.gdp_per_person.status !== 'calculated' : cell.status !== 'available');
      const baseline = derived ? row.from.gdp_per_person.decimal_display : row.from.value;
      const relativeReason = unavailable ? 'endpoint_unavailable' : zero(baseline) ? 'zero_baseline'
        : baseline.startsWith('-') ? 'negative_baseline' : null;
      validateQuantity(row.absolute_change, indicator.changeUnit ?? indicator.unit,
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
      const endpointStatus = (row) => derived ? row[endpoint].gdp_per_person.status : row[endpoint].status;
      for (const status of derived ? ['calculated', 'not_calculated'] : statuses) {
        requireValue(report.summary.endpoint_status_counts[endpoint][status] === report.rows.filter((row) => endpointStatus(row) === status).length);
      }
    }
    for (const reason of derived ? ['endpoint_unavailable', 'zero_baseline'] : Object.keys(reasons)) {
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
const sourceCell = (cell, round = false) => cell.status === 'available' ? escapeHTML(round ? roundedChange(cell.value) : cell.value)
  : `<span class="missing-value">${statusLabel(cell.status)}</span>`;
const reasonLabel = (reason) => reasons[reason] ?? reason.split(';').map((key) => ratioReasons[key]).join(' · ');
const quantity = (value, exact = false) => value.status === 'calculated'
  ? exact ? `${escapeHTML(value.decimal_display)}<span class="cell-note">Exact: ${escapeHTML(value.exact_numerator)} / ${escapeHTML(value.exact_denominator)}</span>`
    : escapeHTML(roundedChange(value.decimal_display))
  : `<span class="missing-value">${escapeHTML(reasonLabel(value.reason))}</span>`;
const option = (value, label, selected) => `<option value="${escapeHTML(value)}"${selected ? ' selected' : ''}>${escapeHTML(label)}</option>`;

const flag = (cell) => `${statusLabel(cell.status)} · ${escapeHTML(cell.source_obs_status || 'No source flag')}`;
const componentCell = (cell) => `<td class="numeric">${sourceCell(cell)}
  <span class="cell-note">${escapeHTML(cell.country_name)}<br>${flag(cell)}</span></td>`;

function ratioDetails(rows) {
  return `<div class="table-scroll" tabindex="0" role="region" aria-label="GDP and population inputs by year">
    <table class="data-table exact-table">
      <caption>Both source values, original country labels and flags for each year</caption>
      <thead><tr><th scope="col">Country and year</th>
        <th scope="col">GDP<span class="cell-note">constant 2015 US$</span></th>
        <th scope="col">Population<span class="cell-note">people</span></th>
        <th scope="col">GDP per person<span class="cell-note">constant 2015 US$ per person</span></th></tr></thead>
      <tbody>${rows.flatMap((row) => [row.from, row.to]).map((cell) => `<tr>
        <th scope="row">${cell.country_code} · ${cell.year}</th>
        ${componentCell(cell.gdp)}${componentCell(cell.population)}
        <td class="numeric">${quantity(cell.gdp_per_person, true)}</td></tr>`).join('')}</tbody>
    </table></div>`;
}

function exactDetails(rows, unit, derived, manufacturing) {
  const { from, to } = rows[0];
  const sourceDetail = (cell) => `${cell.year}: ${manufacturing && cell.status === 'available' ? sourceCell(cell) + ' · ' : ''}${flag(cell)}`;
  return `<details class="detail-panel" data-detail="change-exact">
    <summary>Full precision, exact fractions and source flags</summary><div class="detail-body">
    <p>The main table rounds calculated values to two decimal places, with scientific notation for very small or large values. The displays below use 28 significant digits with half-even rounding. Exact fractions are authoritative. Extra digits do not imply measurement accuracy.</p>
    <div class="table-scroll" tabindex="0" role="region" aria-label="Exact changes by country">
      <table class="data-table exact-table"><caption>${from.year}–${to.year} full calculations</caption>
        <thead><tr><th scope="col">${derived ? 'Country' : 'Country and endpoint labels'}</th>
          <th scope="col">Absolute change<span class="cell-note">${escapeHTML(unit)}</span></th>
          <th scope="col">Relative change<span class="cell-note">%</span></th>
          ${derived ? '' : `<th scope="col">${manufacturing ? 'Source values (% of GDP), status and flags' : 'Source status and flags'}</th>`}</tr></thead>
        <tbody>${rows.map((row) => `<tr><th scope="row">${row.country_code}${derived ? '' :
          `<span class="cell-note">${from.year}: ${escapeHTML(row.from.country_name)}<br>${to.year}: ${escapeHTML(row.to.country_name)}</span>`}</th>
          <td class="numeric">${quantity(row.absolute_change, true)}</td>
          <td class="numeric">${quantity(row.relative_change_percent, true)}</td>
          ${derived ? '' : `<td>${sourceDetail(row.from)}<br>${sourceDetail(row.to)}</td>`}</tr>`).join('')}</tbody>
      </table></div>
    ${derived ? ratioDetails(rows) : ''}
    </div></details>`;
}

function replayCommand(alias, fromYear, toYear) {
  const command = alias === 'gdp_per_person'
    ? ['person-change', '--gdp-bundle country-study/inputs/gdp', '--population-bundle country-study/inputs/population']
    : ['change', alias === 'manufacturing' ? '--bundle manufacturing-share' : `--bundle country-study/inputs/${alias}`];
  return `python3 -m eco_evidence ${[...command, `--from-year ${fromYear} --to-year ${toYear} --format json`].join(' \\\n  ')}`;
}

const interpretation = {
  gdp_per_person: 'Each year uses total GDP divided by that year’s population. This measures domestic output per person. It cannot tell us what a household earns or how a company performs.',
  gdp: 'GDP here is total domestic output in constant 2015 US dollars, not GDP per person, household income or company performance.',
  renewables: 'Renewable share covers total final energy consumption. It differs from the share of electricity generation. Absolute change is in percentage points. Relative change is in percent.',
  manufacturing: 'This share measures manufacturing value added as a percentage of GDP. A change can reflect movements in either manufacturing value added or GDP. It cannot tell us how factory output, emissions or company performance changed.',
  population: 'Population is the source’s total population estimate, not a count of customers or workers.',
};

export function changeMarkup(data, alias = data.changes.default_indicator,
  fromYear = data.changes.default_from_year, toYear = data.changes.default_to_year, country = 'all') {
  const { entry, rows } = selectChange(data, alias, fromYear, toYear, country);
  const report = entry.report;
  const indicator = CHANGE_INDICATORS[alias];
  const derived = alias === 'gdp_per_person';
  const manufacturing = alias === 'manufacturing';
  const downloads = manufacturing ? data.manufacturing.downloads : data.study.downloads;
  const inputs = derived ? Object.values(report.inputs) : [report.input];
  const dates = inputs.flatMap((input) => input.raw_sources.map((source) => source.retrieved_at));
  const endpoint = (cell) => derived ? quantity(cell.gdp_per_person) : sourceCell(cell, manufacturing);
  const endpointLabel = derived ? 'Derived value' : manufacturing ? '% of GDP' : 'Source value';
  const name = (code) => data.study.countries.find((item) => item.code === code).name;
  const unit = indicator.changeUnit ?? indicator.unit;
  const caption = derived ? 'Values in constant 2015 US$ per person. Changes use both ratios before rounding.'
    : manufacturing ? 'Shares and changes are rounded for display. The calculations use the full source values.'
      : `Source values in ${escapeHTML(indicator.unit)}. Changes are rounded for display.`;
  const available = rows.filter((row) => row.absolute_change.status === 'calculated').length;
  return `<section class="dataset-header"><p class="source-label">World Bank · World Development Indicators</p><p class="archive-date">Source archive retrieved ${archiveDateLabel(dates)}</p><p class="scope-note">Compare two selected years in the existing six-country archive. These differences do not show the path between years, annualized growth or a causal effect.</p></section>
    <form id="change-filters" class="filter-bar change-filters" aria-label="Compare two archived years">
      <div class="filter-field"><label for="change-indicator">Measure</label><select id="change-indicator">${Object.entries(CHANGE_INDICATORS).map(([key, item]) => option(key, item.label, key === alias)).join('')}</select></div>
      <div class="filter-field"><label for="change-from">From year</label><select id="change-from">${data.study.years.filter((year) => year < toYear).map((year) => option(year, year, year === fromYear)).join('')}</select></div>
      <div class="filter-field"><label for="change-to">To year</label><select id="change-to">${data.study.years.filter((year) => year > fromYear).map((year) => option(year, year, year === toYear)).join('')}</select></div>
      <div class="filter-field"><label for="change-country">Country</label><select id="change-country">${option('all', 'All six countries', country === 'all')}${data.study.countries.map((item) => option(item.code, item.name, item.code === country)).join('')}</select></div>
      <p class="filter-help">Missing values stay visible. The comparison never fills gaps with zero or substitutes nearby years.</p>
    </form>
    <div class="download-bar">
      <a class="button button-primary" id="change-download" href="./${entry.download}" download>Download this comparison (JSON)</a>
      ${manufacturing ? `<a class="button" href="./${downloads.csv}" download>All manufacturing shares (CSV)</a>` : ''}
      <a class="button" href="./${downloads.bundle}" download>Download full source archive</a>
    </div><p class="download-note">The JSON includes all ${report.rows.length} countries for ${fromYear}–${toYear}, regardless of the country filter.${manufacturing ? ' The CSV and archive cover all five years.' : ''}</p>
    <section aria-labelledby="results-heading"><div class="section-heading"><h2 id="results-heading" tabindex="-1">${escapeHTML(indicator.label)} · ${fromYear} to ${toYear}</h2><p class="coverage-summary">${available} of ${rows.length} with both endpoints available</p></div>
      <p class="change-scroll-note" id="change-scroll-help">Scroll sideways to see every value. With the table focused, use the left and right arrow keys.</p><div class="table-scroll" tabindex="0" role="region" aria-label="Endpoint comparison table" aria-describedby="change-scroll-help"><table class="data-table change-table"><caption>${caption}</caption><thead><tr><th scope="col">Country</th><th scope="col">${fromYear}<span class="cell-note">${endpointLabel}</span></th><th scope="col">${toYear}<span class="cell-note">${endpointLabel}</span></th><th scope="col">Change<span class="cell-note">${escapeHTML(unit)}</span></th><th scope="col">Relative change<span class="cell-note">% of the earlier value</span></th></tr></thead><tbody>${rows.map((row) => `<tr data-change-country="${row.country_code}"><th scope="row">${escapeHTML(name(row.country_code))}<span class="country-code">${row.country_code}</span></th><td class="numeric">${endpoint(row.from)}</td><td class="numeric">${endpoint(row.to)}</td><td class="numeric">${quantity(row.absolute_change)}</td><td class="numeric">${quantity(row.relative_change_percent)}</td></tr>`).join('')}</tbody></table></div>
      <p class="legend-note">${interpretation[alias]} Relative change requires a positive earlier value.</p>
    </section>
    ${exactDetails(rows, unit, derived, manufacturing)}
    <details class="detail-panel" data-detail="change-method"><summary>How to interpret and reproduce this comparison</summary><div class="detail-body">
      ${derived ? '<p>EcoEvidence derives both values from the GDP and population archives. Either missing input or a population of zero leaves that year unavailable. Renewable energy data is independent of this calculation.</p>' : ''}
      <p>Absolute change is later minus earlier. Relative change is that difference divided by the positive earlier value, times 100. Check source definitions and boundaries before comparing countries or years.</p>
      <p>Extract the full source archive into an EcoEvidence checkout and run the following command there.</p>
      <pre class="code-block"><code>${escapeHTML(replayCommand(alias, fromYear, toYear))}</code></pre>
      <p>This uses the same offline calculation as the downloaded comparison. Rebuilding the archive creates new manifest hashes while retaining original response bytes and retrieval dates. Hashes check file consistency. They cannot authenticate the source. Built with EcoEvidence ${escapeHTML(data.tool_version)}.</p>
    </div></details>
    ${manufacturing ? manufacturingSources(data.manufacturing) : studySources(data.study)}`;
}
