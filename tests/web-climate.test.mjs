import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { climatePage, initialPair, pairDetail, validateClimateDifferences } from '../web/climate.js';
import { validateEvidence } from '../web/ui.js';

const root = fileURLToPath(new URL('../', import.meta.url));
const tmp = mkdtempSync(join(tmpdir(), 'eco-co2-site-'));
after(() => rmSync(tmp, { recursive: true, force: true }));
const site = join(tmp, 'site');
execFileSync(process.env.PYTHON || 'python3', ['scripts/build_site.py', '--output', site], { cwd: root });
const archive = JSON.parse(readFileSync(join(site, 'data.json'), 'utf8'));
const validate = (data) => validateClimateDifferences(validateEvidence(data));

test('all pairs are selectable and share the same complete report and archive', () => {
  const data = validate(structuredClone(archive));
  const report = data.climate.differences;
  assert.equal(initialPair(report).to.year, 2025);
  assert.deepEqual(JSON.parse(readFileSync(join(site, data.climate.downloads.differences), 'utf8')), report);
  for (const pair of report.rows) {
    const html = climatePage(data, pair);
    assert.equal((html.match(/type="radio" name="co2-pair"/g) || []).length, 6);
    assert.equal((html.match(/ checked>/g) || []).length, 1);
    assert.ok(html.includes(`value="${pair.to.year}" aria-controls="pair-detail" checked`));
    assert.match(html, /5 of 6 pairs calculated/);
    assert.match(html, /aria-live="polite" aria-atomic="true"/);
    assert.match(html, /NOAA’s official growth rate/);
    assert.match(html, /href="\.\/downloads\/global-co2-differences\.json" download/);
    assert.match(html, /climate-differences --bundle global-co2 --format json/);
    assert.equal((html.match(/class="pair-track"/g) || []).length, 5);
    assert.equal((html.match(/class="pair-gap"/g) || []).length, 1);
    const detail = pairDetail(pair);
    for (const row of [pair.from, pair.to]) {
      assert.ok(detail.includes(String(row.year)));
      if (row.status === 'available') {
        assert.ok(detail.includes(`<td>${row.co2_mean}</td>`));
        assert.ok(detail.includes(`<td>${row.co2_uncertainty}</td>`));
      }
    }
    if (pair.to.year === 2026) {
      assert.match(detail, /No comparison/);
      assert.match(detail, /no annual mean for 2026/);
      assert.doesNotMatch(detail, /summary-value|NaN|null/);
    } else {
      assert.ok(detail.includes(`+${pair.mean_difference.exact_decimal} <span>ppm`));
    }
  }
  assert.deepEqual(data, archive);
});

test('inconsistent calculations, substituted endpoints, missing context and unsafe paths fail closed', () => {
  for (const mutate of [
    (c) => { delete c.differences; },
    (c) => { c.downloads.differences = 'https://example.org/report'; },
    (c, r) => { r.rows.pop(); },
    (c, r) => { r.tool_version = 'other'; },
    (c, r) => { r.input.original_manifest_sha256 = 'broken'; },
    (c, r) => { r.input.raw_source.sha256 = '0'.repeat(64); },
    (c, r) => { r.input.rows[0].co2_mean = '410'; },
    (c, r) => { r.rows[0].mean_difference = r.rows[1].mean_difference; },
    (c, r) => { r.rows[0].from.co2_uncertainty = '0.0700'; },
    (c, r) => { r.rows[0].to = r.rows[1].to; },
    (c, r) => { r.rows[0].mean_difference.exact_numerator = '1'; },
    (c, r) => { r.rows[0].mean_difference.exact_denominator = '0'; },
    (c, r) => { r.rows[0].mean_difference.exact_decimal = '2.26<script>'; },
    (c, r) => { r.rows[0].mean_difference.exact_decimal = '2.260'; },
    (c, r) => { r.rows[0].mean_difference.unit = '%'; },
    (c, r) => { r.rows[5].mean_difference.exact_decimal = '0'; },
    (c, r) => { r.rows[0].difference_uncertainty.value = '0.10'; },
    (c, r) => { r.summary.calculated_count = 6; },
    (c, r) => { r.summary.endpoint_status_counts.to.available = 6; },
    (c, r) => { delete r.methodology.product_distinction; },
    (c, r) => { r.limitations = []; },
  ]) {
    const data = structuredClone(archive);
    mutate(data.climate, data.climate.differences);
    assert.throws(() => validate(data), String(mutate));
  }
});

// Synthetic presentation cases only. Retain the real build's shape while
// replacing every observation and pair in memory. Never publish these values.
function synthetic(first, next, difference) {
  const data = structuredClone(archive);
  const climate = data.climate;
  const report = climate.differences;
  const missing = report.rows.at(-1);
  const entry = (year, token) => token === null ? { ...missing.to, year }
    : { ...missing.from, year, co2_mean: token, co2_uncertainty: '0.00' };
  const from = entry(2020, first);
  const to = entry(2021, next);
  climate.rows = report.input.rows = [from, to];
  climate.years = [2020, 2021];
  report.input.row_count = 2;
  climate.query.end_year = report.input.query.end_year = 2021;
  const counts = (rows) => {
    const available = rows.filter((row) => row.status === 'available').length;
    return { available, not_returned: rows.length - available };
  };
  climate.counts = report.input.counts = counts(climate.rows);
  report.rows = [{ ...missing, from, to }];
  if (difference) {
    const [exact_decimal, exact_numerator, exact_denominator] = difference;
    report.rows[0].mean_difference = { status: 'calculated', unit: 'ppm', reason: null,
      exact_decimal, exact_numerator, exact_denominator };
  }
  report.summary = { requested_year_count: 2, interval_count: 1, calculated_count: difference ? 1 : 0,
    not_calculated_count: difference ? 0 : 1, endpoint_status_counts: { from: counts([from]), to: counts([to]) } };
  return data;
}

test('negative, true zero and very small changes retain exact signed decimal labels', () => {
  for (const [before, after, difference] of [
    ['1.02', '1', ['-0.02', '-1', '50']],
    ['1.00', '1', ['0', '0', '1']],
    ['1', '1.00000000000000000001', ['0.00000000000000000001', '1', '100000000000000000000']],
  ]) {
    const data = validate(synthetic(before, after, difference));
    const html = climatePage(data, initialPair(data.climate.differences));
    assert.ok(html.includes(`${difference[0]} <span>ppm`));
    assert.match(html, /<td>0\.00<\/td>/);
    assert.doesNotMatch(html, /No result|NaN|Infinity|>\+0 <span>/);
    if (difference[0] === '0') assert.match(html, /width:0%/);
    if (difference[0].startsWith('-')) assert.match(html, /--origin:100%/);
  }
  assert.throws(() => validate(synthetic('1', '1.00000000000000000001', ['0', '0', '1'])));
});

test('an unavailable earlier or later mean never becomes a zero-length bar', () => {
  for (const [before, after] of [[null, '1'], ['1', null], [null, null]]) {
    const data = validate(synthetic(before, after, null));
    const html = climatePage(data, initialPair(data.climate.differences));
    assert.match(html, /No comparison/);
    assert.match(html, /class="pair-gap"/);
    assert.doesNotMatch(html, /class="pair-track"|class="summary-value"/);
  }
});

test('a direct report link is available without JavaScript', () => {
  const html = readFileSync(join(site, 'index.html'), 'utf8');
  const noscript = html.match(/<noscript>([\s\S]*?)<\/noscript>/)[1];
  assert.match(noscript, /href="\.\/downloads\/global-co2-differences\.json" download/);
});
