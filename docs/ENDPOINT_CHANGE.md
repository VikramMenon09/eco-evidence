# Changes between two archived years

Version 0.10.0 adds `change`, a read-only report for one archived World Bank indicator. Choose two explicit years and see each requested country's endpoint values, absolute difference and relative percent change. All requested countries remain in the report, including unavailable endpoints and zero baselines.

```sh
python3 -m eco_evidence change \
  --bundle examples/output-energy-study/inputs/renewables \
  --from-year 2019 --to-year 2021

python3 -m eco_evidence change \
  --bundle examples/output-energy-study/inputs/gdp \
  --from-year 2019 --to-year 2023 --format json
```

These commands reuse the attributed historical archives in the [worked study](OUTPUT_ENERGY_STUDY.md). They make no new retrievals. The renewable example has six countries with both 2019 and 2021 available. Selecting 2023 instead retains all six countries with their explicit missing endpoints and no calculated changes; the command does not substitute 2021. For your own research, pass a trusted bundle produced by `fetch`.

## Arithmetic and units

`--from-year` must be earlier than `--to-year`, and both must lie within the archive's original query window. Country order follows the canonical recorded query. Intermediate years do not enter the arithmetic. The report describes the selected endpoints, not a trend, annualized growth rate, cumulative total, forecast or causal effect.

| Quantity | Rule | Unit |
| --- | --- | --- |
| Absolute change | Later value minus earlier value, when both endpoints are available | Original unit for GDP and population, percentage points for renewable energy and [manufacturing shares](MANUFACTURING.md) |
| Relative change | `(later - earlier) / earlier * 100`, only with both endpoints available and a positive earlier value | Percent (`%`) |

An **invented illustration**: a renewable share moving from 20% to 25% changes by 5 percentage points and by 25% relative to its earlier share. These are different quantities. The [World Bank renewable indicator](https://data.worldbank.org/indicator/EG.FEC.RNEW.ZS) measures the share of total final energy consumption. It does not measure electricity generation or emissions. [GDP](https://data.worldbank.org/indicator/NY.GDP.MKTP.KD) keeps constant 2015 US dollars; population keeps people.

Each calculated quantity contains `status: calculated`, a null `reason`, `exact_numerator`, `exact_denominator`, `decimal_display` and `unit`. The authoritative result is the exact rational number given by the two integer strings. Its denominator is positive. The display uses 28 significant digits with `ROUND_HALF_EVEN`; it may round a nonzero difference and is not authoritative. Integer fractions and zero remain valid calculated results.

Unavailable quantities have `status: not_calculated`, a reason, null numeric fields and the applicable unit:

- `endpoint_unavailable`: at least one selected endpoint is `missing` or `not_returned`. Both source cells retain their distinct statuses. No missing endpoint becomes zero.
- `zero_baseline`: both endpoints are available but the earlier number is zero. Absolute change is still calculated; relative percent is undefined.
- `negative_baseline`: both endpoints are available but the earlier number is negative. Absolute change is still calculated; relative percent is deliberately not reported because the usual positive-baseline interpretation does not apply.

The last two reasons apply only to relative change. If an endpoint is unavailable, `endpoint_unavailable` takes precedence. An available negative later value is retained and can yield a relative change below -100% when the earlier value is positive. This is arithmetic on supplied numbers, not a statement that the source value lies in a plausible indicator domain. Use the [quality audit](QUALITY.md) to inspect source flags and domain review bounds. Flags and zero do not remove available endpoints.

## Exactness and computational limits

The command reconstructs all source rows from the checksum-verified raw responses, then calculates differences and relative changes with exact rational arithmetic. It does not subtract rounded displays or use binary floating point. A fresh decimal context isolates the final display and reconstructed scientific-notation spelling from ambient precision, rounding, exponent settings and traps.

Each selected available endpoint supports at most 256 coefficient digits and, when nonzero, an adjusted decimal exponent from -100 through 100 inclusive. For example, `1E+100` is supported and `1E+101` is outside this computational range. Trailing coefficient zeros count toward the digit limit. Zero is exempt from the magnitude limit. The check happens before conversion to a rational number and applies even if the other endpoint is unavailable. An unsupported endpoint fails the whole report explicitly; it is never removed or replaced. Unselected years are validated by the archive loader but are not subject to these new arithmetic limits. These are computation bounds, not economic plausibility bounds.

The derived exact fraction may exceed the endpoint exponent range, including a tiny difference between nearly equal numbers. Its decimal display uses a separate exponent range from -1000 through 1000, sufficient for the bounded operands. Exact fractions remain authoritative even when the 28-digit display rounds. Complete JSON and text reports are each limited to 5,000,000 bytes. An oversized report is refused before stdout receives any report bytes.

## Report and provenance

Text is the default; `--format json` emits a deterministic structured report. Both formats include:

- The original query, selected years, origin, method, units, rounding rules and computation bounds.
- Counts of countries, both-available endpoints, absolute and relative calculations, each endpoint's three source statuses and every reason relative change was not calculated.
- One ledger entry per requested country with complete `from` and `to` source rows, including names, flags, exact reconstructed value strings, years, units and missingness.
- Definitions, original providers, source update label, each raw response's URL, original retrieval timestamp and hash, and the original manifest hash.
- Qualified licensing context and interpretation limits.

The source overview's counts describe the full original query; the change summary counts countries and the two selected endpoints. Both are retained and labeled separately. No intermediate-year values are presented as part of the endpoint ledger. Text quotes source strings as ASCII-safe JSON literals so control characters cannot alter the terminal display.

There is no network access, archive/cache write, report timestamp or new directory. The input's earlier `data.csv` and derived manifest summaries are not evidence. As with [inspection](INSPECTION.md), a coherent hash-verified bundle is not a source signature. Use trusted custodians and version history. Country codes do not establish stable historical boundaries or comparable measurement methods across years; inspect the source's definitions and methodology before interpreting the difference. Source update labels and original retrieval times remain distinct from the endpoint observation years.

Existing data attribution and provider terms remain applicable to derived results. The command preserves the archived API metadata and qualified catalog context; it does not grant new reuse rights. The official [World Bank terms](https://data.worldbank.org/summary-terms-of-use) and GDP/renewable indicator pages were rechecked on 2 December 2026; the series pages display CC BY 4.0. That review does not change the historical archive dates or authenticate their contents. No new dataset is redistributed by this feature.
