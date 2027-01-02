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
| `RenderError` | Subclass of `EvaluationError`: the requested rendering was refused (`render_error`: missing render data or a MathML serialization refusal). |
| `NativeRuntimeError` | The native extension or its reply could not be used. |

`convert(value, source, target, equivalence=None, definitions=None, document_units=None)`
is a small typed helper for the common textual conversion call; it is a thin
wrapper over `evaluate` and returns the same value mapping. The optional
`equivalence` (`spectral`, `mass_energy` or `temperature_energy`) enables the
cross-dimension equivalency relations: `convert("500", "nm", "THz",
equivalence="spectral")` gives the exact `149896229/250000` THz.
Logarithmic level units convert through the same path: `convert("0", "dBm",
"W")` gives `1/1000` W, and a level whose power is not exact raises
`EvaluationError` with code `inexact_power`. Levels such as `dBW`, `dBV` and
`dBuV` also parse as expressions through the installed AsciiUnits artifact.

`definitions` supplies caller conversion definitions: either a mapping from a
unit identifier or symbol to a UnitsML `Float64ConversionFrom` XML string, or
the wire-format list of `{"key", "xml"}` entries. Each definition replaces
that unit's canonical factor and offset for the request only and must agree
with the canonical data within the UnitsDB relative tolerance:

```python
import unitsml

kelvin = ('<Float64ConversionFrom xml:id="K_from_degC" initialUnit="#NISTu23" '
          'finalAddend="273.15" exact="true"/>')
result = unitsml.convert("20", "degC", "K", definitions={"K": kelvin})
print(result["magnitude"])  # 5863/20  (293.15 K)
```

`document_units` maps a document-local `#fragment` identifier to a caller
value; it is forwarded with the request and takes effect on the `definition`
and `resolve_initial_unit` wire operations. Conversion-definition refusals
(non-executable `SpecialConversionFrom` / `WSDLConversionFrom`, an affine
definition at a power, a definition disagreeing with canonical data, and an
unresolvable `initialUnit`) raise `EvaluationError` with code
`conversion_error`. `evaluate` passes `definitions` and `document_units`
through for any request, including the `definition` (metadata, lexical
decimals, optional `direction`/`input` evaluation), `resolve_initial_unit`
(document `#fragment` first, register second) and `canonical` operations.

`to_ucum(expression)` encodes an AsciiUnits unit expression as its UCUM code
string (`to_ucum("kg*m/s^2") == "kg.m.s-2"`), and `from_ucum(code)` decodes a
UCUM code into the native parsed result mapping (`{"terms": [...]}`), resolved
against the installed UnitsDB data; `from_ucum` reuses the UCUM symbol tables
loaded once per process. UCUM refusals (a unit, prefix or exponent
without a UCUM spelling, an unknown UCUM atom, or an empty or malformed code)
raise `UcumError`, an `EvaluationError` subclass with code `ucum_error`.

### Renderers — `render` and the `to_*` helpers

Seven typed helpers render an AsciiUnits unit expression through the native
renderer, each returning the rendered string:

| Function | Format |
|---|---|
| `to_norm_text(expression, ...)` | normalized expression text (`norm_text`) |
| `to_xml(expression, ...)` | UnitsML XML `Unit` document (with `Prefix`, `Dimension` and `Quantity` elements) |
| `to_latex(expression, ...)` | LaTeX formula |
| `to_asciimath(expression, ...)` | AsciiMath formula |
| `to_html(expression, ...)` | HTML formula |
| `to_unicode(expression, ...)` | Unicode formula |
| `to_mathml(expression, ...)` | MathML document |

`render(expression, format, *, extras=None, options=None)` is the generic
entry point (`format` is `norm_text`, `xml`, `latex`, `asciimath`, `html`,
`unicode` or `mathml`); each typed helper calls it with its format.

The expression may carry the `unitsml(...)` wrapper and trailing
comma-separated `key: value` extras (`name`, `symbol`, `multiplier`, `value`,
`quantity`), as in the unitsml-ruby parser:

```python
import unitsml

unitsml.to_xml("unitsml(kg, name: custom kilogram)")
unitsml.to_unicode("unitsml(m, value: 10.5)")   # 10.5 m
unitsml.to_latex("unitsml(Hz^10*darcy^100, multiplier: xx)")
```

The wrapper and extras are split off the input before the post-extras text is
parsed by the installed AsciiUnits parser after U+2212 MINUS SIGN is
normalized to `-`. `extras` maps any of the five extra keys to strings and
overrides inline extras (`name` sets the XML `UnitName`, `quantity` selects a
`Quantity` record, `multiplier` replaces the product glyph, `value` prefixes
the numerical value beside the unit per the SI spacing law, and `symbol` is
accepted but unused). `options` maps the `multiplier` / `value` strings and
the boolean `explicit_parenthesis` (default `True`) to caller render
overrides.

Missing render data or a MathML serialization refusal raises `RenderError`, an
`EvaluationError` subclass with code `render_error`; an unknown format, a
malformed model, or an unknown extras/options key raises `EvaluationError`
with code `invalid_request`.

The extension is built with default Cargo features (`render`), so every
published wheel except `manylinux2014` i686 includes the renderers. That one
wheel is built with `--no-default-features` because `mml-rs` 0.1.1 exceeds the
address space of the 32-bit rustc that builds it; there `render` and the
`to_*` helpers raise `EvaluationError` with code `invalid_request`.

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
`to_ucum`, `from_ucum`, `canonical`, `definition`, `resolve_initial_unit`
and `render`. Numeric fields are exact strings; a request may carry `left`,
`right`, `scalar`, `register`, `code`, `definitions`, `document_units`,
`xml`, `direction`, `input` and `format`, and, on `convert`, an optional
`equivalence`. The wire ABI takes structural operands (`model` or `terms`);
the `evaluate` wrapper resolves an `expression` operand through the installed
AsciiUnits parser before sending the request. `to_ucum` returns the UCUM code
as its string value; `from_ucum` reads `code` and returns the `terms`
mapping. `canonical` returns the canonical `factor` and `offset` of the
operand (including any `definitions`); `definition` evaluates a conversion
element `xml` with optional `document_units` and optional `direction`
(`forward` or `inverse`) plus exact `input`, returning `kind`, `id`,
`exact`, `initial_unit`, `lexical` decimals and the evaluated `value`;
`resolve_initial_unit` returns `document_units` values first and register
identities second; `render` takes `format` and a `left` operand with `model`,
`text`, optional `extras` and `options`, returning the rendered string.
Conversion-definition refusals and render data/MathML refusals use codes
`conversion_error` and `render_error`. AsciiUnits refusals preserve their
UTF-8 byte offsets on `ParseError.byte_offset`.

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
| Conversion corpus rows (exact conversions and differences, equivalence, caller definitions, definition evaluation, `initialUnit` resolution and typed refusals) | 41 of 41 executed | Yes | Yes |
| Equivalency conversions (`equivalence` on `convert`: `spectral`, `mass_energy`, `temperature_energy`) | Yes | Yes | Yes |
| Logarithmic level conversions (e.g. `dBm`, `dBW`, `dBV`; through `convert` / `evaluate`) | Yes | Yes | Yes |
| UCUM codes (`to_ucum`, `from_ucum`) | Yes — 32 of 32 UCUM corpus rows executed | Yes | Yes |
| Caller-supplied conversion definitions (`definitions`), definition evaluation (`definition`), `initialUnit` resolution (`resolve_initial_unit`), typed conversion-XML refusals | Yes | Yes | Yes |
| Renderers: UnitsML XML, MathML, LaTeX, AsciiMath, Unicode, HTML, normalized text (`render`, `to_*`) | Yes — 91 of 93 render rows executed (2 frozen `ruby_error` rows skipped) | Yes | Yes |
| Localized display names and expression formatting (`unitsml.localization`, `unitsdb-locale` corpus) | Yes | Yes (via unitsdb-locale) | Yes (via unitsml/localization) |

The conversion corpus executes all 41 rows with no unsupported rows. The
render corpus replays all 91 `render` rows across all seven formats; the two
frozen `ruby_error` rows (pre-existing upstream mml rendering failures) are
skipped and counted in `ci/testsuite-replay.json`. The UCUM corpus executes
all 32 rows: 14 `to_ucum` codes, 11 `from_ucum` terms (and the corpus
round-trip flag) and 7 `ucum_error` refusals matched by pattern. `unitsml.localization` is
separate from the formula renderers: it renders localized names and
expressions from the `unitsdb-locale` conformance corpus and does not provide
UnitsML XML, MathML, LaTeX, AsciiMath, Unicode or HTML unit renderers.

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

The rows cover what the benchmark measures: process and import start-up,
`asciiunits.parse`, LaTeX, UnitsML XML, MathML, AsciiMath, HTML and Unicode
rendering, canonical, equivalence and logarithmic conversions
(logarithmic levels in both the expression and the structural-term form),
`to_ucum`/`from_ucum`, and `unitsml.localization` display names, formatting
and expression formatting. Each
row prints current and peak RSS; the localization rows include the loaded
conformance corpus.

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

`pyproject.toml` pins exact sibling versions: `asciiunits==0.1.6` and
`unitsdb-locale==0.1.6`. The exact pins keep the installed sibling runtime
in step with the provenance record, so a sibling patch requires a
coordinated unitsml-py release. A compatible-range policy (for example
`asciiunits~=0.1` or `>=0.1,<0.2`) would decouple releases at the cost of
allowing unbounded sibling changes; this is a maintainer compatibility
decision and is not changed here.

The installed-wheel tests also assert that the distribution metadata
carries these exact pins and that the installed `asciiunits` build receipt
records the artifact it embeds (`unitsml/asciiunits` source
`64712d1db8ec4fc4b902c18ffff0f4240513fc5e`, checksum
`sha256:9336bbe8b3477c4793bd0e4114c41e9c273f751812649e56dd99cbbaa3a44c30`).
That receipt describes the build pinned by the sibling; it is not a claim
about the current head of the `unitsml/asciiunits` repository.
