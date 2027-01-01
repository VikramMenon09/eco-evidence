import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import {
  archiveDateLabel, climateMarkup, escapeHTML, roundedDerived,
  selectStudyRows, statusLabel, studyMarkup, validateEvidence,
} from '../web/ui.js';

// Synthetic presentation fixtures. These are not observations or source archives.
function fixture() {
  const countries = [{ code: 'AAA', name: 'Example A' }, { code: 'BBB', name: 'Example B' }];
  const row = (code, year) => ({
    country_code: code, year, data_origin: 'worldbank_api',
    gdp_value: '17598.45891621798440425953304', gdp_status: 'available',
    gdp_unit: 'constant 2015 US$', gdp_country_name: code, gdp_source_obs_status: '',
    population_value: '2', population_status: 'available', population_unit: 'people',
    population_country_name: code, population_source_obs_status: '',
    renewables_value: '46.50', renewables_status: 'available',
    renewables_unit: '% of total final energy consumption', renewables_country_name: code,
    renewables_source_obs_status: '', gdp_per_person: '8799.229458108992202129766518',
    gdp_per_person_unit: 'constant 2015 US$ per person', gdp_per_person_status: 'derived',
    gdp_per_person_reason: '', pair_complete: 'true', pair_exclusion_reasons: '',
  });
  const retrieved = '2026-11-26T00:30:00Z';
  return {
    schema_version: 1, tool_version: 'test-fixture',
    study: {
      data_origin: 'worldbank_api', countries, years: [2021, 2022], default_year: 2021,
      rows: countries.flatMap(({ code }) => [row(code, 2021), row(code, 2022)]),
      retrieved_at: [retrieved], calculation: {}, interpretation: 'Synthetic presentation fixture.',
      sources: ['gdp', 'population', 'renewables'].map((alias) => ({
        alias, indicator: { name: `Synthetic ${alias}`, code: alias,
          source_note: 'Synthetic test definition.', source_organization: 'Example source' },
        source: { name: 'Synthetic dataset', last_updated: '2026-11-11' },
        raw_sources: [{ role: 'Synthetic request', url: 'https://example.org/archive',
          retrieved_at: retrieved, sha256: 'a'.repeat(64) }],
      })),
      downloads: {
        csv: 'downloads/study.csv', bundle: 'downloads/country-study.zip',
        provenance: 'downloads/study-provenance.json', attribution: 'downloads/country-ATTRIBUTION.md',
      },
    },
    climate: {
      data_origin: 'noaa_gml', years: [2023, 2024, 2025, 2026],
      rows: [
        { year: 2023, co2_mean: '419.35', co2_uncertainty: '0.10', status: 'available' },
        { year: 2024, co2_mean: '422.79', co2_uncertainty: '0.09', status: 'available' },
        { year: 2025, co2_mean: '425.63', co2_uncertainty: '0.05', status: 'available' },
        { year: 2026, co2_mean: '', co2_uncertainty: '', status: 'not_returned' },
      ].map((row) => ({ ...row, unit: 'ppm', spatial_scope: 'global_marine_surface', data_origin: 'noaa_gml' })),
      retrieved_at: [retrieved],
      source: { name: 'Synthetic concentration record', uncertainty_definition: 'Reported synthetic uncertainty.',
        revision_caveat: 'Synthetic revision caveat.', citation_doi: 'https://example.org/doi',
        source_file_creation: 'Synthetic source label', data_use_url: 'https://example.org/terms' },
      raw_source: { url: 'https://example.org/climate', retrieved_at: retrieved, sha256: 'b'.repeat(64) },
      downloads: {
        csv: 'downloads/global-co2.csv', bundle: 'downloads/global-co2.zip',
        differences: 'downloads/global-co2-differences.json',
        provenance: 'downloads/climate-provenance.json', attribution: 'downloads/climate-ATTRIBUTION.md',
      },
    },
  };
}
const primaryRows = (markup) => [...markup.matchAll(/<tr data-country="[^>]+>[\s\S]*?<\/tr>/g)].map(([row]) => row);

test('filters return original rows without changing exact values or the full download', () => {
  const data = validateEvidence(fixture());
  const before = structuredClone(data);
  const rows = selectStudyRows(data.study, 2022, 'BBB');
  assert.equal(rows.length, 1);
  assert.strictEqual(rows[0], data.study.rows[3]);
  const markup = studyMarkup(data, 2022, 'BBB');
  assert.equal(primaryRows(markup).length, 1);
  assert.match(markup, /Download all 4 rows \(CSV\)/);
  assert.match(markup, /regardless of the filters/);
  assert.match(markup, /href="\.\/downloads\/study\.csv" download/);
  assert.match(markup, /2022 country comparison/);
  assert.deepEqual(data, before);
  assert.throws(() => selectStudyRows(data.study, 2030));
  assert.throws(() => selectStudyRows(data.study, 2021, 'ZZZ'));
});

test('source missing, not returned and an observed zero remain distinct', () => {
  const data = fixture();
  Object.assign(data.study.rows[0], { renewables_value: '0', renewables_status: 'available' });
  Object.assign(data.study.rows[2], { renewables_value: '', renewables_status: 'missing',
    pair_complete: 'false', pair_exclusion_reasons: 'renewables_missing' });
  Object.assign(data.study.rows[3], { renewables_value: '', renewables_status: 'not_returned',
    pair_complete: 'false', pair_exclusion_reasons: 'renewables_not_returned' });
  validateEvidence(data);
  const rows = primaryRows(studyMarkup(data, 2021));
  assert.match(rows[0], /<td class="numeric">0<\/td>/);
  assert.doesNotMatch(rows[0], /missing-value/);
  assert.match(rows[1], /Source reports missing/);
  assert.match(primaryRows(studyMarkup(data, 2022, 'BBB'))[0], /Not returned/);
  assert.equal(statusLabel('missing'), 'Source reports missing');
  assert.equal(statusLabel('not_returned'), 'Not returned');
  assert.throws(() => statusLabel('unknown'));
});

test('Python not_derived status is accepted and explained without a zero substitute', () => {
  const data = fixture();
  Object.assign(data.study.rows[0], { population_value: '0', gdp_per_person: '',
    gdp_per_person_status: 'not_derived', gdp_per_person_reason: 'population_zero',
    pair_complete: 'false', pair_exclusion_reasons: 'population_zero' });
  validateEvidence(data);
  const markup = studyMarkup(data, 2021, 'AAA');
  assert.match(primaryRows(markup)[0], /Not derived/);
  assert.doesNotMatch(primaryRows(markup)[0], /<td class="numeric">0<\/td>/);
  assert.match(markup, /population_zero/);
  const exactTable = markup.match(/<table class="data-table exact-table">([\s\S]*?)<\/table>/)[1];
  assert.equal([...exactTable.matchAll(/Not derived/g)].length, 1);
  assert.match(exactTable, /population_zero/);
  assert.equal(statusLabel('not_derived'), 'Not derived');
  data.study.rows[0].gdp_per_person_status = 'unavailable';
  assert.throws(() => validateEvidence(data));
});

test('GDP presentation rounds only the main cell and keeps the original exact string in detail', () => {
  const data = fixture();
  const exact = data.study.rows[0].gdp_per_person;
  const markup = studyMarkup(data, 2021, 'AAA');
  assert.match(primaryRows(markup)[0], />8,799<\/td>/);
  assert.ok(markup.includes(exact));
  assert.match(markup, /constant 2015 US\$ per person/);
  assert.match(markup, /28 significant digits and half-even rounding/);
  assert.equal(data.study.rows[0].gdp_per_person, exact);
  assert.equal(roundedDerived('0.004'), '4.00e-3');
  assert.equal(roundedDerived('1e-400'), '1e-400');
  assert.equal(roundedDerived('1e400'), '1e400');
  assert.equal(roundedDerived('-0.0000'), '0');
  assert.throws(() => roundedDerived(''));
  assert.throws(() => roundedDerived('NaN'));
});

test('climate retains exact decimal spelling, all requested years and the absent-year row', () => {
  const data = fixture();
  const before = structuredClone(data);
  data.climate.rows.reverse();
  const markup = climateMarkup(validateEvidence(data));
  assert.match(markup, /<td class="numeric">0\.10<\/td>/);
  assert.match(markup, /Latest available in this archive · 2025/);
  assert.match(markup, /425\.63 <span>ppm/);
  assert.match(markup, /<tr data-year="2026">[\s\S]*?Not returned/);
  assert.match(markup, /2026 was requested but not returned/);
  assert.ok(markup.indexOf('data-year="2023"') < markup.indexOf('data-year="2026"'));
  assert.match(markup, /Download all 4 years \(CSV\)/);
  assert.deepEqual(data.climate.rows, before.climate.rows.toReversed());
});

test('an entirely unavailable climate extract has no invented latest value', () => {
  const data = fixture();
  data.climate.rows.forEach((row) => Object.assign(row, { co2_mean: '', co2_uncertainty: '', status: 'not_returned' }));
  const markup = climateMarkup(validateEvidence(data));
  assert.match(markup, /No annual means were returned/);
  assert.doesNotMatch(markup, /class="summary-value"/);
  assert.equal([...markup.matchAll(/<tr data-year=/g)].length, 4);
});

test('scope and download meaning remain outside optional disclosures', () => {
  const data = fixture();
  const country = studyMarkup(data).split('<details')[0];
  assert.match(country, /not household income, purchasing power or company performance/);
  assert.match(country, /do not establish causality/);
  assert.match(country, /in this archived extract/);
  assert.match(country, /% of total final energy consumption/);
  assert.match(country, /not electricity generation/);
  assert.match(country, /Neither means zero/);
  assert.match(country, /Download full source archive/);
  const climate = climateMarkup(data).split('<details')[0];
  assert.match(climate, /not emissions, national inventories or a company footprint/);
  assert.match(climate, /not converted to a confidence interval/);
  assert.match(climate, /archived extract, not a live feed/);
});

test('archive dates use original UTC days and disclose source date meaning separately', () => {
  assert.equal(archiveDateLabel(['2026-11-26T00:30:00Z', '2026-11-26T23:59:00Z']), '26 November 2026 UTC');
  assert.equal(archiveDateLabel(['2026-11-27T01:00:00Z', '2026-11-26T23:00:00Z']), '26 November 2026 – 27 November 2026 UTC');
  const data = fixture();
  assert.match(studyMarkup(data), /not an observation's measurement date/);
  assert.match(studyMarkup(data), /2026-11-26T00:30:00Z/);
  assert.match(climateMarkup(data), /no timezone is reported; this is separate from retrieval/);
});

test('source and country strings render as text and unsafe external links stay inert', () => {
  const data = fixture();
  data.study.countries[0].name = '<img src=x onerror=alert(1)> & "country"';
  data.study.sources[0].indicator.source_note = '<script>alert(1)</script>';
  data.study.sources[0].raw_sources[0].url = 'javascript:alert(1)';
  data.climate.source.citation_doi = 'data:text/html,<svg onload=alert(1)>';
  const country = studyMarkup(validateEvidence(data));
  const climate = climateMarkup(data);
  assert.doesNotMatch(country, /<img|<script|href="javascript:/);
  assert.match(country, /&lt;img src=x onerror=alert\(1\)&gt;/);
  assert.doesNotMatch(climate, /href="data:/);
  assert.equal(escapeHTML('<&"\''), '&lt;&amp;&quot;&#39;');
});

test('malformed matrices, missing values and redirected downloads fail before presentation', () => {
  const mutations = [
    (d) => { d.schema_version = 2; },
    (d) => { d.study.data_origin = 'synthetic'; },
    (d) => { d.study.rows.pop(); },
    (d) => { d.study.rows[1] = structuredClone(d.study.rows[0]); },
    (d) => { d.study.rows[0].gdp_value = ''; },
    (d) => { d.study.rows[0].renewables_status = 'missing'; },
    (d) => { d.study.rows[0].gdp_per_person_status = 'available'; },
    (d) => { d.study.rows[0].pair_complete = true; },
    (d) => { d.study.default_year = 2001; },
    (d) => { d.study.retrieved_at = ['2026-11-26']; },
    (d) => { d.study.sources[0].raw_sources[0].sha256 = 'short'; },
    (d) => { d.study.downloads.csv = 'https://example.org/other.csv'; },
    (d) => { d.climate.rows[1].year = d.climate.rows[0].year; },
    (d) => { d.climate.rows[0].co2_uncertainty = null; },
    (d) => { d.climate.rows[0].spatial_scope = 'national'; },
    (d) => { d.climate.rows[3].co2_mean = '0'; },
  ];
  for (const mutate of mutations) {
    const data = fixture();
    mutate(data);
    assert.throws(() => validateEvidence(data));
  }
});

test('rendered NOAA metadata is required text and optional request roles are checked when present', () => {
  for (const field of ['source_file_creation', 'citation_doi', 'data_use_url']) {
    const missing = fixture();
    delete missing.climate.source[field];
    assert.throws(() => validateEvidence(missing), /unsupported or incomplete structure/);
    for (const value of [null, 42, {}, []]) {
      const invalid = fixture();
      invalid.climate.source[field] = value;
      assert.throws(() => validateEvidence(invalid), /unsupported or incomplete structure/);
    }
  }
  const noRole = fixture();
  delete noRole.study.sources[0].raw_sources[0].role;
  assert.doesNotThrow(() => validateEvidence(noRole));
  assert.match(studyMarkup(noRole), />Original source request<\/a>/);
  for (const value of [null, 42, {}, []]) {
    const invalid = fixture();
    invalid.study.sources[0].raw_sources[0].role = value;
    assert.throws(() => validateEvidence(invalid), /unsupported or incomplete structure/);
  }
});

test('only the wide exact audit adds a named keyboard-scroll region', () => {
  const data = fixture();
  const country = studyMarkup(data);
  const climate = climateMarkup(data);
  const wrapper = (html, table) => html.match(new RegExp(`<div class="table-scroll"([^>]*)><table class="data-table ${table}">`))[1];
  assert.equal(wrapper(country, 'study-table'), '');
  assert.equal(wrapper(climate, 'climate-table'), '');
  const exact = wrapper(country, 'exact-table');
  assert.match(exact, /tabindex="0"/);
  assert.match(exact, /role="region"/);
  assert.match(exact, /aria-label="Exact country values and source status, horizontally scrollable"/);
});

test('disclosures have unique stable keys for state retention across filters and navigation', () => {
  const data = fixture();
  const keys = (html) => [...html.matchAll(/data-detail="([^"]+)"/g)].map(([, key]) => key);
  const initial = keys(studyMarkup(data));
  assert.equal(new Set(initial).size, initial.length);
  assert.deepEqual(keys(studyMarkup(data, 2022, 'BBB')), initial);
  assert.equal(initial.length, 6);
  assert.equal(keys(climateMarkup(data)).length, 2);
});

test('no-JavaScript fallback offers the same complete archive files directly', () => {
  const html = readFileSync(new URL('../web/index.html', import.meta.url), 'utf8');
  const noscript = html.match(/<noscript>([\s\S]*?)<\/noscript>/)[1];
  for (const path of ['study.csv', 'country-study.zip', 'manufacturing-share.csv',
    'manufacturing-share.zip', 'global-co2.csv', 'global-co2.zip']) {
    assert.ok(noscript.includes(`href="./downloads/${path}" download`));
  }
  assert.match(noscript, /JavaScript is needed/);
  assert.match(noscript, /archived extracts, not live feeds/);
  assert.match(html, /class="skip-link" href="#main"/);
});
