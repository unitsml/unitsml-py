# UnitsML for Python

`unitsml.evaluate(request)` evaluates exact string magnitudes and unit
operands. The structural request accepts a producer model or terms
containing unit identifiers, optional prefixes and exact powers. For an
`expression` operand, the installed AsciiUnits package supplies that same
structural model. Both packages use their native PyO3 extensions.

```python
import unitsml

result = unitsml.evaluate({
    "op": "convert",
    "left": {"value": "1", "expression": "km"},
    "right": {"expression": "m"},
})
print(result["magnitude"])
```

The native result preserves exact rational text and quantity metadata.
`evaluate_wire` accepts JSON text or UTF-8 bytes and exposes the full
ABI outcome. `evaluate` raises typed errors carrying the outcome class,
native code and detail. AsciiUnits refusals preserve their byte offsets.

Install the matching AsciiUnits wheel from PyPI together with UnitsML; the
platform wheels bundle their compiled PyO3 extensions (abi3), so installing
needs no Rust toolchain.

## Localized rendering

`unitsml.localization` adapts UnitsML terms and expressions to the
[`unitsdb-locale`](https://github.com/unitsml/unitsdb-locale) model and renders
localized forms from its conformance corpus. Terms use UnitsDB identities
only; both UnitsML (`u:meter`) and UnitsDB (`NISTu1`) identifiers resolve to
the UnitsML identity (`u:meter`, `p:kilo`). Pass a corpus with
`Localization.from_path(...)` or `UNITSDB_LOCALE_CORPUS`.
