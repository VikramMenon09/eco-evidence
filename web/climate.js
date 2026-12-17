/** Display the Python report. Only the lengths of the bars use floating point. */
import { archiveDateLabel, climateMarkup, escapeHTML } from './ui.js';

const check = (ok) => { if (!ok) throw new Error('Incomplete or inconsistent global CO₂ comparison.'); };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const numeric = (token, pattern) => typeof token === 'string' && token.length <= 140 && pattern.test(token);
const fields = ['exact_decimal', 'exact_numerator', 'exact_denominator'];

// Represent plain decimals as exact integers in their quoted units. Multiplying
// by the other denominators lets us check the supplied identities without
// replacing any of the Python results or passing source values through Number.
function decimalRatio(token) {
  const [whole, fraction = ''] = token.split('.');
  return [BigInt(whole + fraction), 10n ** BigInt(fraction.length)];
}

function checkPair(pair, before, after) {
  check(same(pair.from, before) && same(pair.to, after) && after.year === before.year + 1);
  const uncertainty = pair.difference_uncertainty;
  check(uncertainty.status === 'not_calculated' && uncertainty.reason === 'joint_uncertainty_not_provided'
    && uncertainty.unit === 'ppm' && uncertainty.value === null);
  const difference = pair.mean_difference;
  check(difference.unit === 'ppm');
  if (before.status !== 'available' || after.status !== 'available') {
    check(difference.status === 'not_calculated' && difference.reason === 'endpoint_unavailable'
      && fields.every((key) => difference[key] === null));
    return;
  }
  check(difference.status === 'calculated' && difference.reason === null
    && numeric(difference.exact_decimal, /^-?(?:0|[1-9]\d*)(?:\.\d*[1-9])?$/)
    && difference.exact_decimal !== '-0'
    && numeric(difference.exact_numerator, /^(?:0|-?[1-9]\d*)$/)
    && numeric(difference.exact_denominator, /^[1-9]\d*$/));
  const [d, scale] = decimalRatio(difference.exact_decimal);
  const [a, startScale] = decimalRatio(before.co2_mean);
  const [b, endScale] = decimalRatio(after.co2_mean);
  check(d * BigInt(difference.exact_denominator) === BigInt(difference.exact_numerator) * scale);
  // A valid value from another pair must not be shown alongside these endpoints.
  check((a * scale + d * startScale) * endScale === b * startScale * scale);
}

/** Validate against the source ledger already checked by validateEvidence. */
export function validateClimateDifferences(data) {
  const { climate } = data;
  const report = climate.differences;
  check(climate.downloads.differences === 'downloads/global-co2-differences.json'
    && report?.schema_version === 1 && report.artifact_type === 'climate_annual_mean_differences'
    && report.tool === 'eco-evidence' && report.tool_version === data.tool_version
    && report.data_origin === 'noaa_gml' && report.input.data_origin === climate.data_origin);
  const { input, rows, summary } = report;
  check(input && summary && input.counts && input.source && input.raw_source && input.query);
  const ledger = climate.rows.toSorted((a, b) => a.year - b.year);
  for (const row of ledger) {
    if (row.status === 'available') {
      check(/[1-9]/.test(row.co2_mean) && [row.co2_mean, row.co2_uncertainty].every((token) =>
        typeof token === 'string' && token.length <= 64 && /^\d+(?:\.\d+)?$/.test(token)));
    }
  }
  check(['source', 'raw_source', 'query', 'counts'].every((key) => same(input[key], climate[key]))
    && input.query.series === 'co2_global_annual' && input.query.start_year === ledger[0].year
    && input.query.end_year === ledger.at(-1).year && input.row_count === ledger.length
    && same(ledger, input.rows) && same(climate.retrieved_at, [input.raw_source.retrieved_at])
    && typeof input.original_manifest_sha256 === 'string' && /^[a-f0-9]{64}$/.test(input.original_manifest_sha256));
  const note = (value) => typeof value === 'string' && value.length > 0 && value.length <= 20000;
  check(['calculation', 'adjacency', 'exact_arithmetic', 'missingness', 'uncertainty', 'source_basis', 'lineage', 'product_distinction']
    .every((key) => note(report.methodology?.[key])) && Array.isArray(report.limitations)
    && report.limitations.length && report.limitations.every(note));
  check(Array.isArray(rows) && rows.length === ledger.length - 1 && rows.length > 0);
  rows.forEach((pair, index) => checkPair(pair, ledger[index], ledger[index + 1]));
  const count = rows.filter((pair) => pair.mean_difference.status === 'calculated').length;
  check(summary.requested_year_count === ledger.length && summary.interval_count === rows.length
    && summary.calculated_count === count && summary.not_calculated_count === rows.length - count);
  for (const status of ['available', 'not_returned']) {
    check(input.counts[status] === ledger.filter((row) => row.status === status).length);
    for (const side of ['from', 'to']) {
      check(summary.endpoint_status_counts[side][status] === rows.filter((row) => row[side].status === status).length);
    }
  }
  return data;
}

export function initialPair(report) {
  return report.rows.findLast((pair) => pair.mean_difference.status === 'calculated') ?? report.rows[0];
}

function signed(token) {
  return token === '0' || token.startsWith('-') ? token : '+' + token;
}

function endpoint(row) {
  const available = row.status === 'available';
  return `<tr><th scope="row">${row.year}</th>
    <td>${available ? escapeHTML(row.co2_mean) : 'Not returned'}</td>
    <td>${available ? escapeHTML(row.co2_uncertainty) : 'Not returned'}</td></tr>`;
}

export function pairDetail(pair) {
  const { from, to, mean_difference: difference } = pair;
  const omitted = [from, to].filter((row) => row.status === 'not_returned').map((row) => row.year);
  const result = omitted.length
    ? `<strong class="pair-unavailable">No comparison</strong>
       <p>The archive has no annual mean for ${omitted.join(' or ')}.</p>`
    : `<strong class="summary-value">${escapeHTML(signed(difference.exact_decimal))} <span>ppm</span></strong>
       <p>${escapeHTML(to.co2_mean)} ppm − ${escapeHTML(from.co2_mean)} ppm</p>`;
  return `<h3>${from.year} to ${to.year}</h3>${result}
    <table class="pair-table"><caption class="visually-hidden">NOAA annual means and reported uncertainties in ppm</caption>
      <thead><tr><th scope="col">Year</th><th scope="col">Mean</th><th scope="col">Uncertainty</th></tr></thead>
      <tbody>${endpoint(from)}${endpoint(to)}</tbody>
    </table>
    <p>Values are in ppm. Each uncertainty belongs to one annual mean. The archive supplies no uncertainty for the difference.</p>`;
}

function chart(report, selected) {
  const values = report.rows.filter((pair) => pair.mean_difference.status === 'calculated')
    .map((pair) => Number(pair.mean_difference.exact_decimal));
  const min = Math.min(0, ...values);
  const span = Math.max(0, ...values) - min || 1;
  const origin = -min / span * 100;
  return report.rows.map(({ from, to, mean_difference: difference }) => {
    const available = difference.status === 'calculated';
    const width = available ? Math.abs(Number(difference.exact_decimal)) / span * 100 : 0;
    const start = available && difference.exact_decimal.startsWith('-') ? origin - width : origin;
    const bar = available
      ? `<span class="pair-track" aria-hidden="true" style="--origin:${origin}%"><span style="left:${start}%;width:${width}%"></span></span>`
      : '<span class="pair-gap" aria-hidden="true"></span>';
    const label = available ? escapeHTML(signed(difference.exact_decimal)) : 'No result';
    return `<label class="pair-option">
      <input type="radio" name="co2-pair" value="${to.year}" aria-controls="pair-detail"${to.year === selected.to.year ? ' checked' : ''}>
      <span>${from.year}–${to.year}</span>${bar}
      <span class="pair-value">${label}${available ? '<span class="visually-hidden"> ppm</span>' : ''}</span>
    </label>`;
  }).join('');
}

export function climatePage(data, selected) {
  const { climate } = data;
  const report = climate.differences;
  return `<section class="dataset-header">
      <p class="source-label">NOAA · Global Monitoring Laboratory</p>
      <p class="archive-date">Retrieved ${archiveDateLabel(climate.retrieved_at)}</p>
    </section>
    <section class="co2-comparison" aria-labelledby="pair-heading">
      <div>
        <div class="section-heading"><h2 id="pair-heading" tabindex="-1">Change in annual mean CO₂</h2>
          <p class="coverage-summary">${report.summary.calculated_count} of ${report.rows.length} pairs calculated</p>
        </div>
        <p id="pair-help">Choose a pair to see both values in parts per million (ppm).</p>
        <fieldset class="pair-chart" aria-describedby="pair-help">
          <legend class="visually-hidden">Change by year pair, in ppm</legend>
          ${chart(report, selected)}
        </fieldset>
      </div>
      <div id="pair-detail" class="pair-detail" aria-live="polite" aria-atomic="true">${pairDetail(selected)}</div>
    </section>
    <p class="scope-note pair-method">EcoEvidence subtracts the earlier annual mean from the later one. <a href="https://gml.noaa.gov/ccgg/trends/gl_gr.html">NOAA’s official growth rate</a> uses seasonally adjusted values around January 1.</p>
    ${climateMarkup(data)}`;
}
