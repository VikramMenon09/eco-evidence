# Understanding and maintaining EcoEvidence

EcoEvidence turns reviewed World Bank country/year queries and NOAA global annual climate records into auditable evidence bundles. The scientific boundary is explicit: it validates source data and records any arithmetic separately, without adding missing-value estimates or interpreting an association as a causal effect. Provider estimates and preprocessing remain identified as source methodology.

## Data flow

```mermaid
flowchart LR
  CLI[CLI arguments] --> Q[Validated World Bank Query]
  Q --> R[NetworkReader or BundleReader]
  R --> V[Page and observation validation]
  V --> C[Country-year rows]
  C --> E[Staged bundle export]
  E --> B[CSV + provenance + raw responses]
  CLI --> CQ[Validated ClimateQuery]
  CQ --> CR[Fixed NOAA URL or archived text]
  CR --> CV[Annual identity, units and schema validation]
  CV --> CE[Separate staged climate archive]
  CLI --> CI[Read-only NOAA archive reader]
  CI --> IR[Exact annual rows and source lineage]
  IR --> IC[Optional same-query revision comparison]
  IC --> IT[Bounded JSON or text report]
```

| Boundary | Responsibility | Code |
| --- | --- | --- |
| User input | Normalize country order and case; reject unsupported indicators and years | `cli.py`, `Query` |
| Reviewed definitions | Identify each indicator, its units and source | `registry.py` |
| Source transport | Enforce HTTPS origin, redirect and request budgets; preserve raw bytes and retrieval times | `NetworkReader`, `OfficialRedirectHandler` |
| Local archive | Read bounded regular files, validate the manifest and raw hashes, confine raw paths to the bundle | `BundleReader`, `read_bounded_file` |
| JSON and schema | Reject ambiguous object keys, invalid numeric/text values, unexpected identities, duplicates and inconsistent pagination | `decode_json`, `fetch_pages`, `collect` |
| Transformation | Produce one row per requested country-year, keeping source zero, explicit null and omitted rows distinct | `collect` |
| Publication | Prepare a complete bundle in a sibling temporary directory, then rename it into place | `export_bundle` |

These World Bank functions remain in a small core module because they implement one workflow and share one error contract. Readers are passed into collection/export, so offline tests can supply exact bytes without replacing the scientific transformation. The CLI owns presentation and exit codes. Package metadata and provenance use the version in `eco_evidence.__version__`.

`panel.py` composes two or three distinct archived indicators. It validates each recorded canonical query and delegates raw-response validation to `BundleReader` and `collect`. A frozen in-memory reader then supplies those verified snapshots to the existing exporter for self-contained embedded bundles. This keeps source validation in one place and avoids re-reading mutable raw input files while publishing. The original input CSV is not consumed. A sorted outer union preserves every requested country-year key, adds `not_requested` for each unmatched indicator, and counts coverage before staging the final output. See [the panel contract](PANELS.md) for lineage, limits and interpretation. The acquisition module and the daily scheduler do not gain new responsibilities.

`archive.py` shares canonical-query reconstruction between panels and `inspection.py`. Inspection reads the verified snapshots and reconstructed rows, qualifies catalog-level licensing separately, and optionally compares two identical queries and origins. It compares source update labels independently from exact decimal values, missingness, names and flags. No export timestamp is used to infer a data revision. Report generation is deterministic and read-only; the text renderer escapes source strings. See [the inspection contract](INSPECTION.md) for counts, source-date interpretation and report limits.

`quality.py` reads one World Bank archive through that same loader and shares inspection's metadata overview. It retains every row, applies stated decimal review bounds without changing values, and groups consecutive unavailable years within each country's requested window. Exact counts distinguish nulls, omitted records, numeric zero and source flags. Complete JSON and ASCII text reports are bounded before return. The [quality contract](QUALITY.md) explains the screening rules and their limits; a successful audit is not a quality certification. The new CLI path writes completed report bytes and handles stdout failures without a second shutdown flush.

`study.py` combines three explicitly selected, matching indicator archives into a [worked output-and-energy comparison](OUTPUT_ENERGY_STUDY.md). It retains all original cells and calculates GDP/population with an isolated 28-significant-digit Decimal context. Missing operands and zero population have explicit reasons; unsupported domains or numeric ranges fail the export. Renewable missingness does not suppress a valid GDP-per-person calculation. Per-year coverage and embedded raw inputs make the selected sample and reproduction path explicit. No statistical inference is performed.

`climate.py` implements the separate [NOAA annual global CO₂ contract](CLIMATE.md). A `ClimateQuery` selects years, a bounded snapshot retains the full source text, and the parser validates the reviewed header and annual columns before exporting exact tokens. Offline use reconstructs values and metadata from checksum-verified raw text with the original retrieval time. It reuses bounded-file, hash and path-preservation helpers but does not widen the World Bank transport, registry, archive schema or country joins. Its spatial scope is global marine surface.

`climate_inspection.py` uses the climate adapter's shared read-only reconstruction to inspect and compare NOAA archives. The query and original manifest hash come from one manifest read. Both selected and baseline reports retain complete query rows and metadata reconstructed from verified raw bytes; stored CSV and summary fields are not evidence. Exact decimal equality distinguishes numerical changes from representation changes independently for means and reported uncertainty. Full raw headers and lineage are compared separately from requested annual rows. `climate_inspection_text.py` renders complete ASCII-safe detail, with the same 5,000,000-byte bound as JSON. See the [NOAA inspection contract](CLIMATE_INSPECTION.md).

`panel.reconstruct_panel()` supplies the same verified input snapshots, flat outer-union rows and existing coverage object to both the exporter and the read-only `panel_coverage.py` report. Output-path validation, staging, embedded archives and publication remain in the exporter. The audit copies rows to add a complete-case Boolean, computes reconciled country/year, pair and status-pattern counts, and attaches the existing inspection overviews. Pair denominators always use the full selected-indicator union, including third-only query rows. `panel_coverage_text.py` renders those complete counts and source cells without new counting or arithmetic. Both report formats are bounded at 5,000,000 bytes. See the [joint coverage contract](PANEL_COVERAGE.md).

`change.py` reuses the World Bank archive loader and inspection overview for a read-only [endpoint change report](ENDPOINT_CHANGE.md). Two explicit in-query years select full source cells for every requested country. Bounded decimal operands become exact fractions before subtraction or division; an isolated decimal context supplies a declared 28-digit display. Relative changes require a positive baseline, while absolute differences preserve available zero and signed values. The renderer presents every quantity, endpoint, summary and source lineage without recalculating arithmetic. Each registry entry records its own review date and whether it is a percentage share. For manufacturing and renewable energy shares, the absolute change is in percentage points. `scripts/build_site.py` reconstructs the separate [manufacturing archive](MANUFACTURING.md) from verified snapshots and packages it with its own attribution. The original three-input study remains independent.

`person_change.py` joins verified GDP and population bundles by country code and year after checking the complete query and data origin. Each endpoint retains both source records. It uses the bounded operand and quantity helpers in `change.py` and keeps ratios as fractions until display. Converting the bounded fraction components through exact `Decimal` integers preserves long numerator and denominator strings even when Python's integer conversion limit is set to 640 digits. A difference between two ratios can have a numerator longer than 640 digits. The CLI and site builder call the same [comparison function](PERSON_CHANGE.md).

## Browser entry point

`scripts/build_site.py` reconstructs the existing attributed study and NOAA archives before producing a static research interface. The website source in `web/` displays that generated `data.json` and provides complete CSV and replayable ZIP downloads. Numeric values remain decimal strings and unavailable observations remain explicit. Browser filters change presentation only; the scientific calculation and archive validation stay in the existing Python modules. Source dates are archived retrieval dates, not live updates. See the [interface contract](INTERFACE.md) for build boundaries, data fields and verification.

## What is trusted

World Bank requests are limited to `https://api.worldbank.org` on the default HTTPS port. TLS verification remains enabled. A redirect is checked before the destination is contacted; a final-response origin check remains as a second check. Redirects use the same request budget as initial requests.

NOAA retrieval uses one fixed HTTPS URL at `gml.noaa.gov`, verifies TLS, rejects every redirect before dispatch and validates the final response URL and status. It also requires unambiguous response framing: an exact declared content length or supported chunked decoding. It refuses responses delimited only by connection closure. A bounded HTTP read can otherwise return a short buffer without an exception, allowing a truncated text prefix to look like an ordinary shorter series. The parser requires newline-terminated data rows as an additional check. There is no cache, retry or pagination. The parser separately checks source identity, units, exact column schema and annual ordering; HTTPS alone does not establish those properties. The raw header's creation label has no assumed timezone, and all source revisions remain possible.

The API's content is still validated. A valid transport connection does not prove that its rows, units, names or pagination are suitable for the requested query. The registry checks names and source identity. Metadata and observation unit fields must retain the reviewed blank value; populated or changed fields require registry review. Observation checks reject unexpected country/year pairs, and a reported database revision label must be a real calendar date in `YYYY-MM-DD` form. Source revisions can still occur between independent requests; use fresh retrievals for a current research snapshot and archive the results.

WDI's complete no-records response is a specific exception: on the first requested page, `page`, `pages`, `per_page` and `total` are integer zero; `sourceid`, `lastupdated` and the data payload are null. This exact envelope produces the full requested country-year grid with `not_returned` status and empty values. Country/indicator metadata must still validate, including WDI identity and the curated unit assumption. Provenance retains the validated dataset identity and records `last_updated: null`; it does not fabricate a source revision. A zero marker in a later page, a partial marker or nonempty data with zero counts is an error.

An offline manifest is **not a source signature**. Hashes detect a mismatch between the manifest and files, but a person who can change both can manufacture a coherent bundle. Use a trusted custodian and version history. Replay validates the raw-source hashes and reconstructs the CSV from those responses; it does not read or verify the earlier `data.csv`. Compare CSVs when auditing whether an earlier derived file changed. Raw source paths must resolve inside the bundle. All local inputs must be regular files within the size limits; a pipe or device is rejected before reading its contents.

CSV is a plain data interchange format. Names and observation flags are source text, not executable instructions. When using spreadsheet software, import text columns as text rather than enabling formula interpretation for external data. EcoEvidence does not launch spreadsheets or execute data.

## Enforced limits and remaining limits

The following table describes World Bank ingestion:

| Limit | Enforced value |
| --- | --- |
| Countries/economies per query | 1–20 distinct three-letter codes recognized by WDI country metadata |
| Years | 1960 through the current UTC year |
| Network requests | 30 per reader, including followed redirects |
| Pages | 10 per endpoint |
| Raw response | 5,000,000 bytes, online or archived |
| Cache envelope | 7,000,000 bytes, including base64 data |
| Bundle manifest, reading and writing | 1,000,000 bytes |
| Country name repeated in CSV | 1,024 UTF-8 bytes |
| Observation flag text | 256 UTF-8 bytes |
| Socket-operation timeout | 1–30 seconds, default 15 |

NOAA uses one request with no redirects; its raw text and manifests are each limited to 1,000,000 bytes. Annual queries start at 1979 and end no later than the current UTC year. Plain decimal tokens are limited to 64 characters, and generated CSV to 5,000,000 bytes. It uses the same 1–30 second blocking-operation timeout. The [climate guide](CLIMATE.md) describes the distinct source schema and absent-year semantics.

The network timeout applies to blocking operations, not an overall download deadline. The byte and request limits bound accepted input; they are not a promise of a particular peak memory use. A hard interruption can leave a hidden export staging directory or a temporary cache file, although normal failure paths remove them. The final rename is atomic on the same filesystem; callers must not concurrently replace the output path or modify an input archive while it is being read. Existing nonempty bundles are preserved, and the CLI refuses an already-existing output path.

## Failure behavior

Input and source failures become `EvidenceError`. The CLI prints a short diagnostic on stderr and exits with status 2. Operating-system failures also exit 2. Programmer errors are not swallowed by a broad exception handler. Source JSON is parsed with exact decimal values and a duplicate-key check; unrepresentable decimal exponents, non-finite constants and invalid Unicode text are rejected.

No invented fallback data is substituted after a failed fetch. A final bundle appears only after validation and writing succeed. A failed World Bank cache replacement keeps the prior file and removes the new temporary file. An invalid cache entry is a visible failure with a `--refresh` recovery instruction. NOAA has no cache, and unknown negative tokens are rejected rather than interpreted as an undocumented missing-value sentinel.

## Consecutive panel windows

`panel_windows_report.inspect_panel_windows()` calls `inspect_panel_coverage()` once. Both the result and the embedded evidence use that same validated ledger. The audit retains each source definition, unit, status, observation and retrieval record. The existing coverage command and its schema stay unchanged.

`panel_windows.find_panel_windows()` groups complete codes by year. At each ending year it keeps only currently complete countries and resets all runs after a gap in calendar years. A run of length L covers every shorter period ending then. For a threshold K, the Kth largest run is therefore the longest period ending then with at least K stable countries. Extending that period by one more year leaves fewer than K qualifying countries. All codes reaching that length qualify. The global search retains every positive tie in chronological order. With R ledger rows, Y distinct years and C distinct codes, the work is bounded by O(R + Y log Y + Y C log C). There is no search over country subsets.

The minimum defaults to the union of requested codes and must be a positive integer no greater than its size. The search cannot create rows for absent years. The complete JSON and text reports each have a 5,000,000-byte limit including the evidence appendix and final newline. Both use the existing read-only stdout path. See the [window guide](PANEL_WINDOWS.md).

The same sorted run lengths give the maximum duration ending in each year for every possible minimum. Each minimum keeps its best duration and a count of matching end years. A longer run resets that count to one. A tie adds one, since duration and end year uniquely determine the interval. Minimums that exceed the number of complete countries in a year receive no update. This adds O(C) summary space and leaves the time bound unchanged.

## Adjacent annual-mean differences

`climate_differences.py` obtains the complete verified overview through the existing NOAA inspection entry point. It uses only the reconstructed requested-year ledger, preserving every adjacent pair and all original source cells. Fractions are built directly from validated plain-decimal tokens; subtraction and terminating-decimal formatting use integer arithmetic, so ambient Decimal settings cannot round or trap a calculation. Source uncertainties remain unchanged and a joint uncertainty model is not invented. The new renderer retains the full bounded report as ASCII-safe text; the CLI writes either complete format through the shared output handler.

This addition changes no source parser, archive format, World Bank calculation, browser control or scheduler behavior. The shared output handler has one repaired edge case: when stdout is closed after Python initializes it, opening the null device can reuse the same descriptor. That descriptor must remain open for shutdown flushing; closing it again caused exit 120 instead of the intended exit 2. The regression exercises both new and existing reports in text and JSON.

The verification plan checks independently worked differences, unavailable and single-year pairs, original source tokens/metadata/hashes, hostile Decimal contexts, strict archive failures, output bounds, literal control characters and read-only behavior. The installed check exercises both console and isolated module entry points outside the checkout, retains synthetic origins, compares the archived NOAA worked values and rejects a World Bank archive. For the 0.12.0 release, local verification passes 283 project tests, 54 routine tests and 24 browser tests, plus the installed command and site build. A separate oracle uses independently parsed source records and scaled-integer expectations, cross-checked with fractions, without importing project calculations. Its 176 installed executions cover eight valid and twenty-nine invalid archives, both formats and entry points, hostile numeric contexts, read-only behavior and clean failures. Eighty-three protected files remain byte-identical, and eleven earlier read-only outputs differ only in tool version labels. The fifty-five-file site retains its source values and controls; rebuilt export timestamps, tool labels, dependent manifest hashes and ZIP packaging can change. Actual Claude static review is required before publication; retained release evidence records its real scope and result. The [report guide](CLIMATE_DIFFERENCES.md) documents the separate NOAA growth definition and limits.

## Maintenance workflow

1. Reproduce a problem through the CLI or a narrowly scoped source fixture before editing. Keep synthetic fixtures explicitly labeled.
2. State the invariant that should hold: identity, units, coverage, no network during offline replay, bounded input, or preservation of earlier evidence.
3. Fix the responsible boundary and add a regression that fails on the previous behavior. Do not replace a behavior check with a test that only repeats implementation details.
4. Run the core tests and a representative CLI retrieval/replay. If networking changes, verify all registered indicators against the real API with TLS enabled.
5. Obtain the independent Claude review required by `AGENTS.md`; address material findings, then verify the finished change on the supported CI Python versions. CI builds and installs a wheel, runs `scripts/check_installed.py` with isolated Python mode outside the source checkout, then runs the core and routine suites. The installed check exercises the console command, version parity, synthetic offline replay, hashes/status distinctions and preservation of an earlier output. It also composes the seven-row synthetic panel and reconstructs identical CSV and coverage files from its embedded inputs.
6. Keep historical example bundles intact. A new source acquisition gets a new directory and timestamps. A code change gets a version update so later provenance identifies its behavior.

The installed check also inspects an archived replay, compares the revised synthetic population fixture, checks its two status transitions and one numerical revision despite an unchanged update label, and rejects an incompatible baseline without changing inputs. Inspection regressions exercise definition/provider differences, exact decimal equivalence, unknown source updates, raw-response changes and corrupt archives.

The worked-study check reproduces the licensed six-country example and then replays from its embedded inputs, checking exact CSV/summary bytes, output hashes, version, coverage and overwrite refusal. Source and installed journeys both retain the later years with missing renewable observations. Synthetic tests cover zero population, exact decimal rounding, hostile ambient contexts, invalid domains, numeric bounds and output preservation.

The NOAA installed check reproduces the attributed seven-year archive, including the absent 2026 annual row, then replays the newly created archive. It checks exact CSV bytes, reported uncertainty, spatial scope, units, source retrieval lineage, version and overwrite refusal. Module and CLI acceptance cover schema drift, source bounds, changed query/hash/origin, transport failures and input preservation. Truncation regressions exercise real HTTP response parsing, including a short body that otherwise ends at a valid annual-row boundary.

NOAA inspection checks separate mean and uncertainty revisions, representation-only changes, availability transitions, source metadata and raw-file changes. Both complete ledgers and all source strings are retained in bounded ASCII-safe reports. Guarded CLI tests reject network activity, writable files and derived CSV reads; installed checks compare module and console reports and exercise a clearly synthetic uncertainty revision without changing the historical NOAA example.

Quality checks cover mixed-status gap runs and their positions, exact boundary comparisons, zero preservation, source flags, reconciled counts, complete row retention and bounded literal output. The installed check audits both the synthetic population fixture and the retained real renewable archive, comparing module and console entry points outside the checkout. Independent CLI checks verify no archive/cache writes or network access, rejection of corrupt or incompatible inputs, and clean handling of failed stdout streams.

The joint-coverage installed check compares console and module reports in both formats, verifies the synthetic and retained real overlap counts, and checks every ledger row against the exported panel. Guarded CLI tests forbid network access, archive writes and derived-file reads. Hand-worked third-only query rows test the common pair denominator; reconciliation tests preserve every status and zero. Prior-version CSV and coverage hashes protect the shared reconstruction extraction.

Window tests include rotating country membership, ties with different numbers of countries, gaps in calendar years, reported zero, unavailable cells, checksum failures, report bounds and strict threshold validation. The installed check compares the embedded audit against `panel-coverage` and exercises both entry points with the historical six-country study and synthetic archives.

Endpoint checks cover exact differences, repeating ratios, zero/negative baselines, explicit nulls and absent records, fixed endpoints, computational bounds and hostile ambient decimal contexts. Guarded CLI tests prohibit network access, writes and derived CSV reads. Installed console and module reports must agree in both formats, retain the real renewable archive's missing 2023 endpoints, and match hand-calculated fractions from the invented population fixture.

The daily scheduler is a separate local operations helper described in [DAILY_ROUTINE.md](DAILY_ROUTINE.md). Research ingestion changes do not require changing its implementation or state schema; routine execution still follows the publication and scheduling protocol.

CI's direct third-party actions are referenced by immutable commit IDs. When updating them, check the official repository/release, review the change and retain the least permissions needed. Pinning these direct actions does not freeze their transitive dependencies or the build backend; treat successful clean-wheel checks as release evidence rather than assuming a tag or pin proves the whole dependency chain.

CI keeps the Python 3.11/3.13 Linux checks and adds a Python 3.13 macOS job. The macOS run exercises directory aliases that depend on filesystem case and Unicode-normalization behavior; those tests skip when the temporary filesystem treats the spellings as distinct. All jobs build and exercise the installed distribution before running project and routine tests.

## Engineering references

- Python's [JSON documentation](https://docs.python.org/3/library/json.html) explains numeric customization, repeated-name behavior and the need to limit untrusted input sizes.
- [RFC 8259, section 4](https://www.rfc-editor.org/rfc/rfc8259#section-4) describes interoperability problems with repeated object names. EcoEvidence chooses to reject ambiguity.
- Python's [urllib documentation](https://docs.python.org/3/library/urllib.request.html) defines redirect handlers and blocking-operation timeouts. These mechanisms are exercised by the transport tests.
