import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { after, test } from 'node:test';
import { validateEvidence } from '../web/ui.js';
import { changeMarkup, roundedChange, selectChange, validateChanges } from '../web/changes.js';

const root = fileURLToPath(new URL('../', import.meta.url));
const temporary = mkdtempSync(join(tmpdir(), 'eco-browser-changes-'));
after(() => rmSync(temporary, { recursive: true, force: true }));
execFileSync(process.env.PYTHON || 'python3', ['scripts/build_site.py', '--output', join(temporary, 'site')], { cwd: root });
const archive = JSON.parse(readFileSync(join(temporary, 'site/data.json'), 'utf8'));
const fixture = () => structuredClone(archive);
const rowMarkup = (markup) => [...markup.matchAll(/<tr data-change-country="[^>]+>[\s\S]*?<\/tr>/g)].map(([row]) => row);

test('all 30 Python-built choices validate and link to their exact full report', () => {
  const data = validateChanges(validateEvidence(fixture()));
  const before = structuredClone(data);
  assert.equal(data.changes.reports.length, 30);
  for (const entry of data.changes.reports) {
    const { rows } = selectChange(data, entry.alias, entry.from_year, entry.to_year);
    assert.equal(rows.length, 6);
    assert.deepEqual(JSON.parse(readFileSync(join(temporary, 'site', entry.download), 'utf8')), entry.report);
    const markup = changeMarkup(data, entry.alias, entry.from_year, entry.to_year);
    assert.equal(rowMarkup(markup).length, 6);
    assert.ok(markup.includes(`href="./${entry.download}" download`));
    assert.ok(markup.includes(`--from-year ${entry.from_year} --to-year ${entry.to_year} --format json`));
    assert.ok(markup.includes(`--bundle country-study/inputs/${entry.alias}`));
    assert.doesNotMatch(markup, /\n\+  --/);
  }
  assert.deepEqual(data, before);
});

test('renewable percentage points and percent remain distinct with exact fractions available', () => {
  const data = fixture();
  const { rows } = selectChange(data, 'renewables', 2019, 2021, 'BRA');
  assert.equal(rows[0].from.value, '47.5');
  assert.equal(rows[0].to.value, '46.5');
  assert.equal(rows[0].absolute_change.decimal_display, '-1');
  assert.equal(rows[0].relative_change_percent.exact_numerator, '-40');
  assert.equal(rows[0].relative_change_percent.exact_denominator, '19');
  const markup = changeMarkup(data, 'renewables', 2019, 2021, 'BRA');
  assert.equal(rowMarkup(markup).length, 1);
  assert.match(rowMarkup(markup)[0], />-1<\/td>/);
  assert.match(rowMarkup(markup)[0], />-2\.11<\/td>/);
  assert.match(markup, /Exact: -40 \/ 19/);
  assert.match(markup, /percentage points/);
  assert.match(markup, /% of the earlier value/);
  assert.match(markup, /all 6 countries for 2019–2021, regardless of the country filter/);
});

test('missing 2023 endpoints stay visible and are never replaced by 2021', () => {
  const markup = changeMarkup(fixture(), 'renewables', 2019, 2023);
  const rows = rowMarkup(markup);
  assert.equal(rows.length, 6);
  for (const row of rows) {
    assert.match(row, /Source reports missing/);
    assert.equal([...row.matchAll(/Endpoint unavailable/g)].length, 2);
    assert.doesNotMatch(row, />0<\/td>/);
  }
  assert.match(markup, /0 of 6 with both endpoints available/);
  assert.match(markup, /renewables-2019-2023.json/);
});

test('total GDP and population keep source units and source values', () => {
  const data = fixture();
  for (const alias of ['gdp', 'population']) {
    const { rows } = selectChange(data, alias, 2019, 2023, 'USA');
    const markup = changeMarkup(data, alias, 2019, 2023, 'USA');
    assert.ok(rowMarkup(markup)[0].includes(rows[0].from.value));
    assert.ok(rowMarkup(markup)[0].includes(rows[0].to.value));
    assert.match(markup, alias === 'gdp' ? /not GDP per person, household income or company performance/ : /not a count of customers or workers/);
  }
});

test('filters reject unsupported choices and expose only ascending year options', () => {
  const data = fixture();
  for (const selection of [['renewables', 2021, 2021], ['gdp', 2023, 2019], ['gdp_per_person', 2019, 2021], ['gdp', 2018, 2021], ['gdp', 2019, 2021, 'XYZ']]) {
    assert.throws(() => selectChange(data, ...selection));
  }
  const markup = changeMarkup(data, 'gdp', 2021, 2022);
  assert.deepEqual([...markup.match(/<select id="change-from">([\s\S]*?)<\/select>/)[1].matchAll(/value="(\d+)"/g)].map((match) => Number(match[1])), [2019, 2020, 2021]);
  assert.deepEqual([...markup.match(/<select id="change-to">([\s\S]*?)<\/select>/)[1].matchAll(/value="(\d+)"/g)].map((match) => Number(match[1])), [2022, 2023]);
});

test('partial matrices, mismatched source cells and unsafe downloads fail validation', () => {
  const mutations = [
    (d) => { delete d.changes; },
    (d) => { d.changes.default_from_year = 2025; },
    (d) => { d.changes.reports.pop(); },
    (d) => { d.changes.reports[0] = structuredClone(d.changes.reports[1]); },
    (d) => { d.changes.reports[0].download = 'https://example.org/report.json'; },
    (d) => { d.changes.reports[0].download = 'downloads/../private.json'; },
    (d) => { d.changes.reports[0].report.rows.pop(); },
    (d) => { d.changes.reports[0].report.rows[0].from.value = '0'; },
    (d) => { d.changes.reports[0].report.rows[0].from.source_obs_status = 'unverified'; },
    (d) => { d.changes.reports[0].report.input.raw_sources[0].retrieved_at = '2020-01-01T00:00:00Z'; },
    (d) => { d.changes.reports[0].report.rows[0].absolute_change.exact_denominator = '0'; },
    (d) => { d.changes.reports[0].report.rows[0].absolute_change.decimal_display = 'NaN'; },
    (d) => { d.changes.reports[0].report.rows[0].absolute_change.unit = '%'; },
    (d) => { d.changes.reports[0].report.summary.country_count = 0; },
    (d) => { d.changes.reports[0].report.tool_version = 'older'; },
    (d) => { d.changes.reports[0].report.input.original_manifest_sha256 = 'short'; },
    (d) => { d.changes.reports[0].report.methodology.numeric_representation.decimal_display_is_authoritative = true; },
    (d) => { delete d.changes.reports[0].report.input.licensing; },
    (d) => { delete d.changes.reports[0].report.summary.endpoint_status_counts; },
    (d) => { delete d.changes.reports[0].report.methodology.absolute_change; },
    (d) => { d.changes.reports[0].report.summary.relative_not_calculated_counts.endpoint_unavailable = 900; },
    (d) => { delete d.study.sources[0].query; for (const entry of d.changes.reports.filter((entry) => entry.alias === 'gdp')) delete entry.report.input.query; },
  ];
  for (const mutate of mutations) {
    const data = fixture(); mutate(data);
    assert.throws(() => validateChanges(data));
  }
});

test('synthetic presentation-only zero and negative baselines retain absolute changes', () => {
  // Mutations below are invented UI cases, never published observations.
  for (const [value, reason, label] of [['0', 'zero_baseline', 'earlier value is zero'], ['-1', 'negative_baseline', 'earlier value is negative']]) {
    const data = fixture();
    const entry = data.changes.reports.find((item) => item.alias === 'renewables' && item.from_year === 2019 && item.to_year === 2021);
    const row = entry.report.rows[0];
    row.from.value = value;
    row.absolute_change = { status: 'calculated', reason: null, decimal_display: value === '0' ? '46.5' : '47.5', exact_numerator: value === '0' ? '93' : '95', exact_denominator: '2', unit: 'percentage points' };
    row.relative_change_percent = { status: 'not_calculated', reason, decimal_display: null, exact_numerator: null, exact_denominator: null, unit: '%' };
    const markup = rowMarkup(changeMarkup(data, 'renewables', 2019, 2021, 'BRA'))[0];
    assert.ok(markup.includes(label));
    assert.ok(markup.includes(row.absolute_change.decimal_display));
    assert.doesNotMatch(markup, /Endpoint unavailable/);
  }
});

test('presentation rounding does not turn a tiny nonzero result into zero', () => {
  assert.equal(roundedChange('0.00000000000001'), '1.00e-14');
  assert.equal(roundedChange('1e-400'), '1e-400');
  assert.equal(roundedChange('1e400'), '1e400');
  assert.equal(roundedChange('-0.00'), '0');
  assert.equal(roundedChange('1234567.125'), '1,234,567.13');
  assert.equal(roundedChange('90000000000000.12'), '90,000,000,000,000.12');
  assert.equal(roundedChange('99999999999999.99'), '99,999,999,999,999.99');
  assert.equal(roundedChange('70000000000000.005'), '70,000,000,000,000.01');
  assert.equal(roundedChange('0.0049999999999999999'), '5.00e-3');
  assert.equal(roundedChange('-0.0049999999999999999'), '-5.00e-3');
  assert.throws(() => roundedChange(''));
});

test('source text is escaped and disclosure tables have keyboard scroll regions', () => {
  const data = fixture();
  data.study.countries[0].name = '<img src=x onerror=alert(1)>';
  const entry = selectChange(data, 'renewables', 2019, 2021).entry;
  entry.report.rows[0].from.source_obs_status = '<script>alert(1)</script>';
  const markup = changeMarkup(data);
  assert.doesNotMatch(markup, /<img|<script/);
  assert.match(markup, /&lt;img/);
  assert.match(markup, /&lt;script/);
  assert.equal([...markup.matchAll(/tabindex="0" role="region" aria-label=/g)].length, 2);
  assert.match(markup, /28 significant digits with half-even rounding/);
  assert.match(markup, /Exact fractions are authoritative/);
});

test('no-JavaScript default comparison is a real relative downloadable report', () => {
  const html = readFileSync(join(root, 'web/index.html'), 'utf8');
  const noscript = html.match(/<noscript>([\s\S]*?)<\/noscript>/)[1];
  assert.match(noscript, /href="\.\/downloads\/changes\/renewables-2019-2021.json" download/);
  assert.match(html, /href="#changes" data-route="changes"/);
  const download = JSON.parse(readFileSync(join(temporary, 'site/downloads/changes/renewables-2019-2021.json'), 'utf8'));
  assert.equal(download.rows.length, 6);
});
