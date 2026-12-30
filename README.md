# UnitsML for Python

`unitsml` evaluates exact string magnitudes and unit operands through the
pinned UnitsML Rust runtime. Both this package and its AsciiUnits sibling
use native PyO3 extensions (abi3), so installing the wheels needs no Rust
toolchain.

```python
import unitsml

result = unitsml.convert("1", "km", "m")
print(result["magnitude"])  # 1000
```

`unitsml.evaluate(request)` is the general wrapper: it evaluates exact
string magnitudes and unit operands. The structural request accepts a
producer model or terms containing unit identifiers, optional prefixes and
exact powers. For an `expression` operand, the installed AsciiUnits package
supplies that same structural model.

```python
import unitsml

result = unitsml.evaluate({
    "op": "convert",
    "left": {"value": "1", "expression": "km"},
    "right": {"expression": "m"},
})
print(result["magnitude"])
```

The native result preserves exact rational text and quantity metadata: the
value mapping carries `magnitude`, `canonical_magnitude`, `dimension_id`,
`dimensions`, `scale` and `terms` (operations that compare or reduce return
the corresponding scalar).

Install the matching AsciiUnits wheel from PyPI together with UnitsML; the
platform wheels bundle their compiled PyO3 extensions (abi3).

## API

### `evaluate(request)` — typed convenience wrapper

`evaluate` accepts a request mapping. Textual operands use the installed
AsciiUnits parser; structural operands may supply a `model` or resolved
`terms` directly, and an optional `register` supplies caller conversion
overrides. A `convert` request may also carry an `equivalence`. It returns
the native value mapping on success and raises a typed error on refusal:

| Error class | Meaning |
|---|---|
| `UnitsMLError` | Base exception; exposes `outcome_class`, `error`, `code` and `detail`. |
| `EvaluationError` | Typed refusal of the requested operation. |
| `IndeterminateError` | The result is indeterminate (for example division by zero). |
| `ResourceLimitError` | Subclass of `EvaluationError`: the native arithmetic budget was reached. |
| `UcumError` | Subclass of `EvaluationError`: the requested UCUM code or expression was refused. |
| `NativeRuntimeError` | The native extension or its reply could not be used. |

`convert(value, source, target, equivalence=None)` is a small typed helper for
the common textual conversion call; it is a thin wrapper over `evaluate` and
returns the same value mapping. The optional `equivalence` (`spectral`,
`mass_energy` or `temperature_energy`) enables the cross-dimension equivalency
relations: `convert("500", "nm", "THz", equivalence="spectral")` gives the
exact `149896229/250000` THz. Logarithmic level units convert through the same
path: `convert("0", "dBm", "W")` gives `1/1000` W, and a level whose power is
not exact raises `EvaluationError` with code `inexact_power`. Levels such as
`dBW`, `dBV` and `dBuV` that the installed AsciiUnits grammar does not parse
as expressions can be named directly as `terms` in `evaluate`.

`to_ucum(expression)` encodes an AsciiUnits unit expression as its UCUM code
string (`to_ucum("kg*m/s^2") == "kg.m.s-2"`), and `from_ucum(code)` decodes a
UCUM code into the native parsed result mapping (`{"terms": [...]}`), resolved
against the installed UnitsDB data. UCUM refusals (a unit, prefix or exponent
without a UCUM spelling, an unknown UCUM atom, or an empty or malformed code)
raise `UcumError`, an `EvaluationError` subclass with code `ucum_error`.

### `evaluate_wire(request)` — the low-level wire ABI

`evaluate_wire` accepts JSON text (`str`) or UTF-8 `bytes` and sends the
version-1 structural request to the extension unchanged. It returns the
complete ABI envelope without interpreting it:

```json
{"abi_version": 1, "class": "value", "value": {...}}
{"abi_version": 1, "class": "error", "error": {"code": "...", "detail": "..."}}
{"abi_version": 1, "class": "indeterminate", "error": {"code": "...", "detail": "..."}}
```

A native refusal is returned as an `error` or `indeterminate` envelope, not
raised. `evaluate_wire` raises `TypeError` for input that is neither `str`
nor bytes, and `NativeRuntimeError` only when the extension or its reply is
unusable (a panic, invalid JSON or an invalid envelope). `evaluate` is the
typed wrapper over this ABI.

The wire operations are `identify`, `resolve`, `convert`, `add`,
`subtract`, `multiply`, `divide`, `scale`, `divide_by`, `compare`, `ratio`,
`to_ucum` and `from_ucum`. Numeric fields are exact strings; a request may
carry `left`, `right`, `scalar`, `register`, `code` and, on `convert`, an
optional `equivalence`. The wire ABI takes structural operands (`model` or
`terms`); the `evaluate` wrapper resolves an `expression` operand through the
installed AsciiUnits parser before sending the request. `to_ucum` returns the
UCUM code as its string value; `from_ucum` reads `code` and returns the
`terms` mapping. AsciiUnits refusals preserve their UTF-8 byte offsets on
`ParseError.byte_offset`.

## Support matrix

`ci/testsuite-replay.json` records what this package executes from the
pinned `unitsml/unitsml-testsuite` corpora (pinned in
`ci/testsuite-pin.yml`, currently the same commit as unitsml-ruby).
`scripts/corpus_replay.py` verifies the pinned checkout against the record
before replaying any row and writes per-row evidence. The corpora are
append-only generations (`v2/`, `v3/`... beside the generation-1 file at
the root); the replay selects the newest generation present, as unitsml-ruby
and unitsml-ts do, and the record names the selected generation.

| Capability | Python | Ruby | TypeScript |
|---|---|---|---|
| Exact evaluation and arithmetic wire operations (`evaluate` / `evaluate_wire`) | Yes | Yes | Yes |
| Textual unit expressions (AsciiUnits edition-2 grammar) | Yes (`asciiunits`) | Yes | Yes |
| Conversion corpus rows needing no caller definition (including equivalence conversions and equivalence refusals) | 25 of 41 executed | Yes | Yes |
| Equivalency conversions (`equivalence` on `convert`: `spectral`, `mass_energy`, `temperature_energy`) | Yes | Yes | Yes |
| Logarithmic level conversions (e.g. `dBm`, `dBW`, `dBV`; through `convert` / `evaluate`) | Yes | Yes | Yes |
| UCUM codes (`to_ucum`, `from_ucum`) | Yes | Yes | Yes |
| Renderers: UnitsML XML, MathML, LaTeX, AsciiMath, Unicode, HTML | **No** — 0 of 93 render rows executed | Yes | Yes |
| Caller-supplied conversion definitions, definition execution, initialUnit resolution, typed conversion-XML refusals | **No** — 16 of 41 conversion rows unsupported | Yes | Yes |
| Localized display names and expression formatting (`unitsml.localization`, `unitsdb-locale` corpus) | Yes | Yes (via unitsdb-locale) | Yes (via unitsml/localization) |

The 16 unsupported conversion rows are counted by family in
`ci/testsuite-replay.json` (`convert-with-caller-definition` 3,
`difference-with-caller-definition` 1, `definition` 4, `resolve` 3,
`error` 5); the 93 render rows are `render` 91 and `ruby_error` 2. The
Python wheel exposes only the evaluation/conversion wire calls, including
equivalency and UCUM encoding/decoding; logarithmic level units convert
through the same `convert` and `resolve` paths. No renderer is emulated or
faked in Python; renderer support is tracked as a follow-up
in the audit issue for this package. `unitsml.localization` is separate
from those renderers: it renders localized names and expressions from the
`unitsdb-locale` conformance corpus and does not provide UnitsML XML,
MathML, LaTeX, AsciiMath, Unicode or HTML unit renderers.

## Localized rendering

`unitsml.localization` adapts UnitsML terms and expressions to the
[`unitsdb-locale`](https://github.com/unitsml/unitsdb-locale) model and renders
localized forms from its conformance corpus. Terms use UnitsDB identities
only; both UnitsML (`u:meter`) and UnitsDB (`NISTu1`) identifiers resolve to
the UnitsML identity (`u:meter`, `p:kilo`). Pass a corpus with
`Localization.from_path(...)` or `UNITSDB_LOCALE_CORPUS`.

## Benchmarks

`scripts/benchmark_unitsml.py` is the reproducible benchmark: cold start,
then throughput and memory footprint over a fixed 10-operation corpus per
row. One round is one pass over a row's corpus, so the default 1000 rounds
is 10_000 operations per row. Every run prints the versions and the hardware
it measured with — compare numbers within one environment only.

```sh
python scripts/benchmark_unitsml.py [rounds]
```

The rows cover what the Python wheel exposes: process and import start-up,
`asciiunits.parse`, canonical, equivalence and logarithmic conversions
(logarithmic levels in both the expression and the structural-term form),
`to_ucum`/`from_ucum`, and `unitsml.localization` display names, formatting
and expression formatting. There is no renderer row: the wheel exposes no
renderer (see the support matrix above). Each row prints current and peak
RSS; the localization rows include the loaded conformance corpus.

The localization rows need the unitsdb-locale conformance corpus. Pass it
with `--locale-corpus` or set `UNITSDB_LOCALE_CORPUS`; a `manifest.json`
beside the corpus is checked against the corpus sha256 before running.

```sh
python scripts/benchmark_unitsml.py --locale-corpus \
  ../unitsdb-locale/conformance/index.json
```

The `benchmarks` workflow runs it nightly and on dispatch (informational,
never a gate), plus on a pull request that touches the benchmark. It builds
the wheel and the pinned `asciiunits` sibling the same way `ci.yml` does,
fetches the unitsdb-locale conformance corpus at the commit recorded in
`python/unitsml/provenance.json` (`unitsdb_locale_commit`), verifies it
against its manifest, runs the benchmark and writes the full output to the
job summary.

Each run's output — versions, source revisions, hardware, cold start and the
throughput table — is the published record; the latest `benchmarks` run's
job summary holds the current numbers. Quote a hosted run, not a local
machine: a shared or loaded machine is not comparable (the localization
corpus load alone ranged from about 4 s to over a minute while other builds
ran).

## Provenance and dependency pins

`ci/native-source.json` is the single canonical provenance manifest: it
pins the native `unitsml-rs` revision, the `unitsdb-rs` dependency, the
`asciiunits-py` sibling revision, the F40 corpus revision and payload
digest, the runtime wheels and the installed test list. `native-source.json`
is a flat projection of that manifest, and `python/unitsml/provenance.json`
is the copy packaged into the wheel. `scripts/check_provenance.py` checks
that these records, `pyproject.toml`, the workflow pins and
`tests/f40-quantities.json` agree; it runs in CI. The CI workflows read the
asciiunits-py revision from `ci/native-source.json` rather than copying the
SHA.

`pyproject.toml` pins exact sibling versions: `asciiunits==0.1.1` and
`unitsdb-locale==0.1.4`. The exact pins keep the installed sibling runtime
in step with the provenance record, so a sibling patch requires a
coordinated unitsml-py release. A compatible-range policy (for example
`asciiunits~=0.1` or `>=0.1,<0.2`) would decouple releases at the cost of
allowing unbounded sibling changes; this is a maintainer compatibility
decision and is not changed here.

The installed-wheel tests also assert that the distribution metadata
carries these exact pins and that the installed `asciiunits` build receipt
records the artifact it embeds (`unitsml/asciiunits` source
`0780018c4ebbaf036dacde2ef5329e4f0834da94`, checksum
`sha256:3a5d423ea975d46e9ab4b98a652e9276849f540226466dbacdd5001b2f6a5016`).
That receipt describes the build pinned by the sibling; it is not a claim
about the current head of the `unitsml/asciiunits` repository.
