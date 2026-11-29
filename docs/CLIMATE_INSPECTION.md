# Inspect NOAA archives and review source revisions

`climate-inspect` reads one NOAA annual global CO₂ archive and optionally compares another archive with the same query. It works entirely offline and writes a report to stdout. It never edits an archive, reads its derived `data.csv`, fetches new observations, or fills absent years.

```sh
python3 -m eco_evidence climate-inspect --bundle examples/noaa-global-co2
python3 -m eco_evidence climate-inspect --bundle examples/noaa-global-co2 --format json
```

The installed `eco-evidence climate-inspect` entry point accepts the same arguments. Text is the default. Both formats retain all requested years, exact mean and uncertainty tokens, ppm units, global marine-surface scope, origin, source metadata and retrieval lineage. The committed example is an attributed real NOAA archive, with six available years and one `not_returned` year; it is not automatically refreshed by inspection.

## Compare two archives

Create a second archive using a new output directory and the same requested years, then inspect it relative to the retained baseline:

```sh
python3 -m eco_evidence climate --start-year 2020 --end-year 2026 \
  --output runs/noaa-new-vintage
python3 -m eco_evidence climate-inspect --bundle runs/noaa-new-vintage \
  --baseline examples/noaa-global-co2 --format json
```

Only the first command uses the network. A new retrieval need not contain a source revision. The baseline argument selects the direction **baseline → selected bundle**; it does not establish that either archive is newer. Source creation labels are retained literally and have no assumed timezone. Retrieval timestamps record when each supplied archive says it obtained the source, and are compared literally and independently of observation values. Different timestamp spellings such as `Z` and `+00:00` count as a field change even if they represent the same instant; no elapsed-time claim is made.

For an entirely offline demonstration, replay the committed archive into a new directory and compare it to its input:

```sh
python3 -m eco_evidence climate --start-year 2020 --end-year 2026 \
  --offline examples/noaa-global-co2 --output runs/noaa-inspection-replay
python3 -m eco_evidence climate-inspect --bundle runs/noaa-inspection-replay \
  --baseline examples/noaa-global-co2
```

This should show no changed observations, source metadata, raw bytes or retrieval timestamp. The new manifest can have a different hash because replay records its own export metadata and lineage. A manifest change alone is not a source revision.

Both archives must have exactly the same series and start/end years, and the same `data_origin`. A synthetic fixture and a NOAA source archive cannot be compared. The World Bank `inspect` command remains separate; neither command treats global concentrations as country indicators.

## What changes mean

| Report category | Rule |
| --- | --- |
| Numerical mean change | Both rows are `available` and their mean tokens have unequal exact decimal values |
| Numerical uncertainty change | Both rows are `available` and their uncertainty tokens have unequal exact decimal values |
| Representation change | Both rows are `available`, the given field has equal decimal values, and the original strings differ, such as `0.10` and `0.100` |
| Availability change | One requested year changes between `available` and `not_returned` |
| Metadata change | A reconstructed source field differs, including creation label, revision caveat, parsed source-wide coverage or preserved header comments |
| Raw-source change | A raw hash, byte count, URL or retrieval timestamp differs |

An availability transition also changes the relevant token strings, but is excluded from numerical and representation-only counts. Both numerical-change flags are `false` for that transition because there is no pair of available values to compare, not because the absent value is known to be equal. A zero uncertainty is an available source value, never an absent value. Mean and uncertainty revisions are counted independently. `changed_row_count` counts affected years once, even when several fields changed; field counts are therefore not additive row totals.

A representation-only change establishes numerical equality, not equivalence of all source information. Trailing zeroes can convey stated precision; the report preserves their exact spelling and does not infer why it changed.

The mean and uncertainty are compared exactly without rounding or arithmetic. The report does not subtract vintages, propagate uncertainty, compute significance, classify a revision as an error, or estimate an atmospheric trend. A change between two source vintages for 2020 is distinct from the atmospheric difference between 2020 and 2021. NOAA's reported uncertainty remains the source's annual-mean uncertainty, not uncertainty in the difference between archives.

All raw header comments are retained and compared literally. A whitespace change may therefore change a header even if the validated scientific method is unchanged. A parsed metadata field and its corresponding header text may both appear in `metadata_changes`; these are field differences, not separate scientific events. Changed units, unsupported uncertainty-method text, malformed rows and other schema drift fail validation instead of producing a comparison across unreviewed definitions.

The report's row comparison covers the requested query only. The raw file can contain more years. A revision outside the query can change the raw hash without changing any requested row. `source.parsed_coverage` describes the full parsed file; `query`, `row_count` and `counts` describe the selected year window. A raw-body change is not by itself proof that requested values changed.

## Report contract

JSON uses `schema_version: 1` and `artifact_type: climate_inspection`. It records `tool`, `tool_version`, evidence/interpretation `policies`, the selected `bundle`, and either a `comparison` object or `null`.

Each overview, including `comparison.baseline`, contains:

- `query`, `data_origin`, `original_manifest_sha256`, `row_count`, status `counts`, and all annual `rows` in ascending year order.
- Complete reconstructed `source` metadata: unit definition, global scope, citation, uncertainty method, revision caveat, literal creation label, parsed source coverage, header comments and qualified data-use context.
- `raw_source`: the fixed source URL, SHA-256, original retrieval timestamp and byte count.

Each row contains `year`, `co2_mean`, `co2_uncertainty`, `status`, `unit`, `spatial_scope` and `data_origin`. Absent years have empty numerical strings and `not_returned` status. Exact source spelling, including trailing zeroes, remains visible.

The comparison includes:

- `direction: baseline_to_bundle`, `chronology_inferred: false`, and the complete baseline overview.
- `row_count`, `changed_row_count`, `row_field_change_counts`, `numeric_value_change_counts`, `representation_change_counts` and `availability_change_count`.
- `row_changes`, with each changed year's before/after field strings and separate mean/uncertainty numerical and representation flags.
- `metadata_changes` and `metadata_change_count`, with full before/after values; `source_file_creation_changed` summarizes that one literal field.
- `raw_source_changes`, `raw_source_field_change_count`, `raw_body_changed`, `retrieval_timestamp_changed`, and `original_manifest_changed`.

Text presents the same information with complete selected and baseline row ledgers, policies, metadata, lineage and change details. Source strings are JSON-quoted, and Unicode and terminal control characters are escaped. Text is intended for reading; use JSON for machine processing. Neither report includes a newly generated timestamp, so repeated inspection of unchanged inputs with the same tool version is deterministic.

Both complete JSON and text outputs are limited to 5,000,000 encoded ASCII bytes, including indentation and the final newline. The limit is checked before stdout is written; no rows or changes are silently truncated. A corrupt, incompatible or oversized report exits with status 2 and no partial report. Output-device failures also exit 2, although bytes already accepted by a failing device cannot be recalled.

## Evidence and source review

The loader reads the manifest once to obtain its query, raw-source reference and manifest hash. It validates bounded regular files, path containment, the raw SHA-256, fixed URL, origin, timestamp and existing NOAA schema. It reconstructs values and source metadata from that verified text. Derived manifest summaries and earlier `data.csv` contents are neither consumed nor authenticated. Do not modify an input concurrently while it is being read.

Hashes identify supplied bytes and detect inconsistency; they are not NOAA signatures or independent proof that a historical retrieval occurred. Use trusted archives and retain their version history. A preserved `noaa_gml` origin label is not newly authenticated by an offline command. Synthetic test fixtures remain explicitly labeled as invented data.

The [annual source file](https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_annmean_gl.txt), [product explanation](https://gml.noaa.gov/ccgg/trends/global.html) and [GML terms](https://gml.noaa.gov/about/disclaimer.html) were checked on **29 November 2026** for this feature. NOAA explains that quality checks and recalibration can revise recent and earlier annual records; comparing retained vintages makes those changes inspectable. Source-specific attribution remains in the [existing archive attribution](../examples/noaa-global-co2/ATTRIBUTION.md). This release does not alter or replace that historical archive or claim NOAA endorsement. The code license does not create rights over third-party material.
