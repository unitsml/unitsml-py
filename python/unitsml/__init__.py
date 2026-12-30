"""Exact UnitsML quantities backed by the PyO3 extension."""

from collections.abc import Mapping
import json

from ._native import (
    UnitsMLNativeError,
    abi_version,
    evaluate_wire_json as _evaluate_wire_json,
)

__all__ = [
    "UnitsMLError", "EvaluationError", "IndeterminateError", "ResourceLimitError",
    "UcumError", "RenderError", "NativeRuntimeError", "convert", "evaluate",
    "evaluate_wire", "to_ucum", "from_ucum", "render", "to_norm_text", "to_xml",
    "to_latex", "to_asciimath", "to_mathml", "to_html", "to_unicode",
]


class UnitsMLError(Exception):
    """Base exception carrying an ABI outcome class and the native error."""

    def __init__(self, outcome_class, error):
        self.outcome_class = outcome_class
        self.error = error
        self.code = error["code"]
        self.detail = error.get("detail")
        super().__init__(self.detail or self.code)


class EvaluationError(UnitsMLError):
    """Typed refusal of the requested operation."""


class IndeterminateError(UnitsMLError):
    """The requested result is indeterminate, for example division by zero."""


class ResourceLimitError(EvaluationError):
    """The native arithmetic budget was reached."""


class UcumError(EvaluationError):
    """The requested UCUM encoding or decoding was refused."""


class RenderError(EvaluationError):
    """The requested rendering was refused: missing render data or a MathML refusal."""


class NativeRuntimeError(UnitsMLError):
    """The native library or its reply could not be used."""


def _runtime_error(message):
    return NativeRuntimeError("error", {"code": "native_runtime", "detail": message})


def evaluate_wire(request):
    """Send UTF-8 JSON to the extension and return its complete outcome envelope."""
    if not isinstance(request, (str, bytes)):
        raise TypeError("UnitsML wire request must be str or bytes")
    try:
        payload = _evaluate_wire_json(request)
    except UnitsMLNativeError as failure:
        detail = str(failure) or "native UnitsML runtime failed"
        raise _runtime_error(detail) from None
    try:
        reply = json.loads(payload)
    except (TypeError, ValueError):
        raise _runtime_error("UnitsML returned invalid JSON") from None
    if not isinstance(reply, dict) or reply.get("abi_version") != 1:
        raise _runtime_error("UnitsML returned an invalid ABI envelope")
    outcome = reply.get("class")
    if outcome == "value" and "value" in reply:
        return reply
    error = reply.get("error")
    if outcome in ("error", "indeterminate") and isinstance(error, dict) and isinstance(error.get("code"), str):
        return reply
    raise _runtime_error("UnitsML returned an invalid outcome envelope")


def _structural_request(request):
    if not isinstance(request, Mapping):
        raise TypeError("UnitsML request must be a mapping")
    result = dict(request)
    for side in ("left", "right"):
        operand = result.get(side)
        if not isinstance(operand, Mapping) or "expression" not in operand:
            continue
        operand = dict(operand)
        expression = operand.pop("expression")
        if "model" in operand or "terms" in operand:
            raise EvaluationError("error", {
                "code": "unsupported_operand",
                "detail": "expression, model and terms are mutually exclusive",
            })
        from asciiunits import parse
        operand["model"] = parse(expression)
        result[side] = operand
    return result


def evaluate(request):
    """Evaluate exact string operands and raise typed native refusals.

    Textual operands use the installed AsciiUnits parser. Structural
    operands may supply a model or resolved terms directly. Non-operand
    request fields (``register``, ``definitions``, ``document_units``,
    ``xml``, ``direction``, ``input``, ``format`` and ``equivalence``) are
    forwarded unchanged to the native wire operation.
    """
    source = json.dumps(_structural_request(request), allow_nan=False, ensure_ascii=False)
    reply = evaluate_wire(source)
    if reply["class"] == "value":
        return reply["value"]
    _raise_refusal(reply)


def _raise_refusal(reply):
    """Raise the typed exception for a native refusal envelope."""
    outcome = reply["class"]
    error = reply["error"]
    if outcome == "indeterminate":
        raise IndeterminateError(outcome, error)
    if error["code"] == "resource_limit":
        raise ResourceLimitError(outcome, error)
    if error["code"] == "ucum_error":
        raise UcumError(outcome, error)
    if error["code"] == "render_error":
        raise RenderError(outcome, error)
    raise EvaluationError(outcome, error)


def _definition_entries(definitions):
    """Encode caller conversion definitions for the wire request.

    A mapping from a unit identifier or symbol to a UnitsML conversion
    element XML string becomes the wire ``definitions`` array; a list or
    tuple of ``{"key", "xml"}`` mappings is forwarded as given.
    """
    if definitions is None:
        return None
    if isinstance(definitions, Mapping):
        entries = []
        for key, xml in definitions.items():
            if not isinstance(key, str) or not isinstance(xml, str):
                raise TypeError("UnitsML definitions must map str unit keys to conversion XML str")
            entries.append({"key": key, "xml": xml})
        return entries
    if isinstance(definitions, (list, tuple)):
        entries = []
        for entry in definitions:
            if not isinstance(entry, Mapping):
                raise TypeError('UnitsML definition entries must be {"key", "xml"} mappings')
            if not isinstance(entry.get("key"), str) or not isinstance(entry.get("xml"), str):
                raise TypeError('UnitsML definition entries need a str "key" and str "xml"')
            entries.append(dict(entry))
        return entries
    raise TypeError('UnitsML definitions must be a mapping or a list of {"key", "xml"} entries')


def _document_units_field(document_units):
    """Encode caller document-local unit values for the wire request."""
    if document_units is None:
        return None
    if not isinstance(document_units, Mapping):
        raise TypeError("UnitsML document_units must be a mapping")
    if any(not isinstance(key, str) for key in document_units):
        raise TypeError("UnitsML document_units keys must be str")
    return dict(document_units)


def convert(value, source, target, equivalence=None, definitions=None, document_units=None):
    """Convert ``value`` from the unit expression ``source`` to ``target``.

    A thin wrapper over :func:`evaluate` for the common conversion call: the
    value and both unit expressions are textual, and the result is the same
    value mapping ``evaluate`` returns (exact rational ``magnitude``, resolved
    ``terms``, ``dimensions``, ``dimension_id`` and ``scale``).

    The optional ``equivalence`` (``spectral``, ``mass_energy`` or
    ``temperature_energy``) enables the cross-dimension equivalency relations.
    Logarithmic level units such as ``dBm`` convert through the same call.

    ``definitions`` supplies caller conversion definitions: a mapping from a
    unit identifier or symbol to a UnitsML ``Float64ConversionFrom`` XML
    string (or the wire-format list of ``{"key", "xml"}`` entries). Each
    definition replaces that unit's canonical factor and offset for this
    request only. ``document_units`` maps a document-local ``#fragment``
    identifier to a caller value.
    """
    for name, text in (("source", source), ("target", target)):
        if not isinstance(text, str):
            raise TypeError(f"UnitsML {name} unit expression must be str")
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise TypeError("UnitsML value must be an exact str or int")
    if equivalence is not None and not isinstance(equivalence, str):
        raise TypeError("UnitsML equivalence must be str or None")
    request = {
        "op": "convert",
        "left": {"value": str(value), "expression": source},
        "right": {"expression": target},
    }
    if equivalence is not None:
        request["equivalence"] = equivalence
    entries = _definition_entries(definitions)
    if entries is not None:
        request["definitions"] = entries
    units = _document_units_field(document_units)
    if units is not None:
        request["document_units"] = units
    return evaluate(request)


def to_ucum(expression):
    """Encode the AsciiUnits unit ``expression`` as a UCUM code string.

    A unit, prefix or exponent without a UCUM spelling raises
    :class:`UcumError`, an :class:`EvaluationError` with code ``ucum_error``.
    """
    if not isinstance(expression, str):
        raise TypeError("UnitsML unit expression must be str")
    return evaluate({"op": "to_ucum", "left": {"expression": expression}})


def from_ucum(code):
    """Decode the UCUM ``code`` into the native parsed result mapping.

    The value mapping carries the ``terms`` resolved against the installed
    UnitsDB data. An unknown atom, malformed code or code without a UnitsML
    spelling raises :class:`UcumError`.
    """
    if not isinstance(code, str):
        raise TypeError("UnitsML UCUM code must be str")
    return evaluate({"op": "from_ucum", "code": code})


_EXTRA_KEYS = ("quantity", "name", "symbol", "multiplier", "value")


def _has_extra_marker(text):
    return any(f"{key}:" in text for key in _EXTRA_KEYS)


def _split_input(expression):
    """Split a ``unitsml(...)`` input into post-extras text and inline extras.

    Strips a leading ``unitsml(`` and one trailing ``)``, then splits trailing
    comma-separated ``key: value`` extras (``name``, ``symbol``,
    ``multiplier``, ``value``, ``quantity``). The first occurrence of a key
    wins; other comma-separated parts are ignored, as in the native parser.
    """
    if expression.startswith("unitsml("):
        rest = expression[len("unitsml("):]
        stripped = rest[:-1] if rest.endswith(")") else rest
    else:
        stripped = expression
    extras = {}
    if not _has_extra_marker(stripped):
        return stripped, extras
    parts = [part.strip() for part in stripped.split(",")]
    head = parts[0] if parts else ""
    for part in parts[1:]:
        if not _has_extra_marker(part) or ":" not in part:
            continue
        key, value = part.split(":", 1)
        if key in _EXTRA_KEYS and key not in extras:
            extras[key] = value.strip()
    return head, extras


def _normalize_expression(text):
    """Map U+2212 MINUS SIGN to ``-`` before the AsciiUnits parse."""
    return text.replace("\u2212", "-")


def _render_extras(extras):
    if extras is None:
        return None
    if not isinstance(extras, Mapping):
        raise TypeError("UnitsML render extras must be a mapping or None")
    result = {}
    for key, value in extras.items():
        if not isinstance(key, str):
            raise TypeError("UnitsML render extra keys must be str")
        if value is None:
            continue
        if not isinstance(value, str):
            raise TypeError(f"UnitsML render extra {key!r} must be str")
        result[key] = value
    return result


def _render_options(options):
    if options is None:
        return None
    if not isinstance(options, Mapping):
        raise TypeError("UnitsML render options must be a mapping or None")
    result = {}
    for key, value in options.items():
        if not isinstance(key, str):
            raise TypeError("UnitsML render option keys must be str")
        if value is None:
            continue
        if key == "explicit_parenthesis":
            if not isinstance(value, bool):
                raise TypeError("UnitsML explicit_parenthesis must be bool")
        elif not isinstance(value, str):
            raise TypeError(f"UnitsML render option {key!r} must be str")
        result[key] = value
    return result


def render(expression, format, *, extras=None, options=None):
    """Render the AsciiUnits unit ``expression`` in one of seven formats.

    ``format`` is one of ``norm_text``, ``xml``, ``latex``, ``asciimath``,
    ``html``, ``unicode`` or ``mathml``. The expression may carry the
    ``unitsml(...)`` wrapper and trailing comma-separated ``key: value``
    extras (``name``, ``symbol``, ``multiplier``, ``value``, ``quantity``).
    The post-extras text is parsed with the installed AsciiUnits parser after
    U+2212 MINUS SIGN is normalized to ``-``, matching the native renderers.

    ``extras`` maps any of the five extra keys to strings and overrides inline
    extras. ``options`` maps the ``multiplier`` / ``value`` strings and the
    boolean ``explicit_parenthesis`` to caller render overrides.

    Returns the rendered string. Missing render data or a MathML serialization
    refusal raises :class:`RenderError` (an :class:`EvaluationError` with code
    ``render_error``); an unknown format or a malformed model raises
    :class:`EvaluationError` with code ``invalid_request``.
    """
    if not isinstance(expression, str):
        raise TypeError("UnitsML unit expression must be str")
    if not isinstance(format, str):
        raise TypeError("UnitsML render format must be str")
    from asciiunits import parse
    text, inline = _split_input(expression)
    model = parse(_normalize_expression(text))
    operand = {"model": model, "text": text}
    merged_extras = dict(inline)
    merged_extras.update(_render_extras(extras) or {})
    if merged_extras:
        operand["extras"] = merged_extras
    caller_options = _render_options(options)
    if caller_options:
        operand["options"] = caller_options
    return evaluate({"op": "render", "format": format, "left": operand})


def to_norm_text(expression, *, extras=None, options=None):
    """Return the normalized expression text for ``expression``."""
    return render(expression, "norm_text", extras=extras, options=options)


def to_xml(expression, *, extras=None, options=None):
    """Return the UnitsML XML document for ``expression``."""
    return render(expression, "xml", extras=extras, options=options)


def to_latex(expression, *, extras=None, options=None):
    """Return the LaTeX formula for ``expression``."""
    return render(expression, "latex", extras=extras, options=options)


def to_asciimath(expression, *, extras=None, options=None):
    """Return the AsciiMath formula for ``expression``."""
    return render(expression, "asciimath", extras=extras, options=options)


def to_html(expression, *, extras=None, options=None):
    """Return the HTML formula for ``expression``."""
    return render(expression, "html", extras=extras, options=options)


def to_unicode(expression, *, extras=None, options=None):
    """Return the Unicode formula for ``expression``."""
    return render(expression, "unicode", extras=extras, options=options)


def to_mathml(expression, *, extras=None, options=None):
    """Return the MathML document for ``expression``."""
    return render(expression, "mathml", extras=extras, options=options)
