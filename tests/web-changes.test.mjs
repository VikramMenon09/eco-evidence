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

test('all 50 Python-built choices validate and link to their exact full report', () => {
  const data = validateChanges(validateEvidence(fixture()));
  const before = structuredClone(data);
  assert.equal(data.changes.reports.length, 50);
  for (const entry of data.changes.reports) {
    const { rows } = selectChange(data, entry.alias, entry.from_year, entry.to_year);
    assert.equal(rows.length, 6);
    assert.deepEqual(JSON.parse(readFileSync(join(temporary, 'site', entry.download), 'utf8')), entry.report);
    const markup = changeMarkup(data, entry.alias, entry.from_year, entry.to_year);
    assert.equal(rowMarkup(markup).length, 6);
    assert.ok(markup.includes(`href="./${entry.download}" download`));
    assert.ok(markup.includes(`--from-year ${entry.from_year} --to-year ${entry.to_year} --format json`));
    if (entry.alias === 'gdp_per_person') {
      assert.match(markup, /python3 -m eco_evidence person-change/);
      assert.match(markup, /--gdp-bundle country-study\/inputs\/gdp/);
      assert.match(markup, /--population-bundle country-study\/inputs\/population/);
      assert.doesNotMatch(markup, /--bundle country-study\/inputs\/gdp_per_person/);
    } else if (entry.alias === 'manufacturing') {
      assert.match(markup, /python3 -m eco_evidence change/);
      assert.match(markup, /--bundle manufacturing-share\b/);
      assert.doesNotMatch(markup, /country-study|study\.csv|IEA/);
      for (const path of Object.values(data.manufacturing.downloads)) {
        assert.ok(markup.includes(`href="./${path}" download`), path);
        assert.ok(readFileSync(join(temporary, 'site', path)).length > 0);
      }
    } else {
      assert.ok(markup.includes(`--bundle country-study/inputs/${entry.alias}`));
    }
    assert.doesNotMatch(markup, /\n\+  --/);
  }
  assert.deepEqual(data, before);
});

test('manufacturing uses its own WDI archive, rounds only for display and retains exact source decimals', () => {
  const data = fixture();
  const markup = changeMarkup(data, 'manufacturing', 2019, 2023, 'IND');
  const rows = rowMarkup(markup);
  assert.equal(rows.length, 1);
  // The displayed endpoints differ by 0.19, but the unrounded change rounds to -0.18.
  assert.match(rows[0], />13\.46<.*>13\.27<.*>-0\.18<.*>-1\.35</);
  assert.match(markup, /13\.4558075633394/);
  assert.match(markup, /13\.2738094535561/);
  assert.match(markup, /Exact: -1819981097833 \/ 10000000000000/);
  assert.match(markup, /Manufacturing share of GDP/);
  assert.match(markup, /% of GDP/);
  assert.match(markup, /percentage points/);
  assert.match(markup, /% of the earlier value/);
  assert.match(markup, /NV\.IND\.MANF\.ZS/);
  assert.match(markup, /1 January 2027 UTC/);
  assert.match(markup, /2026-12-16/);
  for (const raw of data.manufacturing.source.raw_sources) {
    assert.ok(markup.includes(raw.sha256));
    assert.ok(markup.includes(raw.retrieved_at));
    assert.ok(markup.includes(raw.url.replaceAll('&', '&amp;')));
  }
  assert.doesNotMatch(markup, /undefined|2026-11-26/);
  assert.doesNotMatch(changeMarkup(data, 'gdp', 2019, 2023), /downloads\/manufacturing|NV\.IND\.MANF\.ZS/);
});

test('Canada’s missing manufacturing share in 2023 affects exactly four year pairs', () => {
  const data = fixture();
  const reports = data.changes.reports.filter((entry) => entry.alias === 'manufacturing');
  assert.equal(reports.length, 10);
  for (const { report, from_year, to_year } of reports) {
    const expected = to_year === 2023 ? 5 : 6;
    assert.equal(report.summary.absolute_calculated_count, expected);
    const markup = changeMarkup(data, 'manufacturing', from_year, to_year);
    assert.ok(markup.includes(`${expected} of 6 with both endpoints available`));
    const [row] = rowMarkup(changeMarkup(data, 'manufacturing', from_year, to_year, 'CAN'));
    if (to_year === 2023) {
      assert.match(row, /Source reports missing/);
      assert.equal([...row.matchAll(/Endpoint unavailable/g)].length, 2);
      assert.doesNotMatch(row, />0<\/td>/);
    } else {
      assert.doesNotMatch(row, /Endpoint unavailable/);
    }
  }
});

test('manufacturing rejects an inconsistent ledger, substituted archive or unsafe download', () => {
  const mutations = [
    (m) => { m.downloads.csv = 'downloads/study.csv'; },
    (m) => { m.downloads.bundle = 'https://example.org/manufacturing-share.zip'; },
    (m) => { delete m.downloads.attribution; },
    (m) => { m.downloads.provenance = '../provenance.json'; },
    (m) => { m.rows.pop(); },
    (m) => { m.source.row_count--; },
    (m) => { m.rows[1] = m.rows[0]; },
    (m) => { m.rows.find((row) => row.status === 'missing').value = '0'; },
    (m) => { m.rows[0].value = 'NaN'; },
    (m) => { m.source.indicator.code = 'EG.FEC.RNEW.ZS'; },
    (m) => { m.source.data_origin = 'synthetic_fixture'; },
    (m, r) => { r.rows[0].from.source_obs_status = 'X'; },
    (m, r) => { r.input.original_manifest_sha256 = 'a'.repeat(64); },
    (m, r) => { r.rows[0].absolute_change.unit = '%'; },
  ];
  for (const mutate of mutations) {
    const data = fixture();
    mutate(data.manufacturing, selectChange(data, 'manufacturing', 2019, 2023).entry.report);
    assert.throws(() => validateChanges(data));
  }
  // Matching embedded copies alone cannot establish that the source URL is safe.
  const data = fixture();
  const source = data.manufacturing.source;
  source.raw_sources[0].url = 'https://example.org/v2/redirect';
  for (const entry of data.changes.reports.filter((item) => item.alias === 'manufacturing')) {
    entry.report.input = source;
  }
  assert.throws(() => validateChanges(data));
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
  for (const selection of [['renewables', 2021, 2021], ['gdp', 2023, 2019], ['income', 2019, 2021], ['gdp', 2018, 2021], ['gdp', 2019, 2021, 'XYZ']]) {
    assert.throws(() => selectChange(data, ...selection));
  }
  const markup = changeMarkup(data, 'gdp', 2021, 2022);
  assert.deepEqual([...markup.match(/<select id="change-from">([\s\S]*?)<\/select>/)[1].matchAll(/value="(\d+)"/g)].map((match) => Number(match[1])), [2019, 2020, 2021]);
  assert.deepEqual([...markup.match(/<select id="change-to">([\s\S]*?)<\/select>/)[1].matchAll(/value="(\d+)"/g)].map((match) => Number(match[1])), [2022, 2023]);
});

test('GDP per person stays available without renewable data and exposes both exact ratios and inputs', () => {
  const data = fixture();
  const markup = changeMarkup(data, 'gdp_per_person', 2019, 2023, 'BRA');
  assert.equal(rowMarkup(markup).length, 1);
  assert.match(rowMarkup(markup)[0], />8,771\.44<.*>9,288\.03<.*>516\.59<.*>5\.89</);
  assert.match(markup, /1 of 1 with both endpoints available/);
  assert.match(markup, /all 6 countries for 2019–2023/);
  assert.match(markup, /constant 2015 US\$ per person/);
  assert.match(markup, /Derived value/);
  assert.doesNotMatch(markup, /Source value|Endpoint unavailable|undefined/);
  assert.match(markup, /Exact: 90984160884969 \/ 10372772950/);
  assert.match(markup, /Exact: 3268467991426 \/ 351901215/);
  assert.match(markup, /Exact: 377127921645675677873 \/ 730038280804826850/);
  const { rows } = selectChange(data, 'gdp_per_person', 2019, 2023, 'BRA');
  for (const cell of [rows[0].from, rows[0].to]) {
    for (const alias of ['gdp', 'population']) assert.ok(markup.includes(cell[alias].value));
  }
  assert.equal([...markup.matchAll(/tabindex="0" role="region" aria-label=/g)].length, 3);
});

test('paired inputs, study values and summary counts must agree across all comparisons', () => {
  const mutations = [
    (r) => { delete r.inputs.population; },
    (r) => { r.inputs.gdp.original_manifest_sha256 = 'a'.repeat(64); },
    (r) => { r.inputs.population.licensing.scope = ''; },
    (r) => { r.inputs.population = r.inputs.gdp; },
    (r) => { delete r.methodology.gdp_per_person; },
    (r) => { r.rows[0].from.population.source_obs_status = 'X'; },
    (r) => { r.rows[0].to.gdp.value = '100'; },
    (r) => { r.rows[0].to.year = 2022; },
    (r) => { r.rows[0].from.gdp_per_person.decimal_display = '8771.440512921764088165064869'; },
    (r) => { r.rows[0].from.gdp_per_person.exact_denominator = '0'; },
    (r) => { r.rows[0].to.gdp_per_person.unit = 'people'; },
    (r) => { r.rows[0].from.gdp_per_person.reason = 'population_zero'; },
    (r) => { r.summary.endpoint_status_counts.to.calculated = 2; },
    (r) => { r.summary.relative_not_calculated_counts.zero_baseline = 1; },
  ];
  const data = fixture();
  const entry = selectChange(data, 'gdp_per_person', 2019, 2023).entry;
  const original = entry.report;
  for (const mutate of mutations) {
    entry.report = structuredClone(original);
    mutate(entry.report);
    assert.throws(() => validateChanges(data));
  }
  entry.report = original;
  original.rows[0].from.gdp_per_person.decimal_display += '0';
  validateChanges(data);
});

test('synthetic missing inputs remain distinct and both original provider flags are escaped', () => {
  const data = fixture();
  const { rows } = selectChange(data, 'gdp_per_person', 2019, 2023, 'BRA');
  const row = rows[0];
  const missing = (reason) => ({ status: 'not_calculated', reason });
  row.from.gdp_per_person = missing('gdp_missing;population_not_returned');
  row.to.gdp_per_person = missing('population_zero');
  row.absolute_change = row.relative_change_percent = missing('endpoint_unavailable');
  row.from.gdp.source_obs_status = '<img src=x>';
  row.to.population.source_obs_status = '<script>';
  const markup = changeMarkup(data, 'gdp_per_person', 2019, 2023, 'BRA');
  assert.match(rowMarkup(markup)[0], /GDP missing · Population not returned/);
  assert.match(rowMarkup(markup)[0], /Population is zero/);
  assert.match(markup, /0 of 1 with both endpoints available/);
  assert.doesNotMatch(markup, /<img|<script|undefined/);
  assert.match(markup, /&lt;img/);
  assert.match(markup, /&lt;script/);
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
