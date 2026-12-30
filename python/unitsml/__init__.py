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
    "UcumError", "NativeRuntimeError", "convert", "evaluate", "evaluate_wire",
    "to_ucum", "from_ucum",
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
    operands may supply a model or resolved terms directly.
    """
    source = json.dumps(_structural_request(request), allow_nan=False, ensure_ascii=False)
    reply = evaluate_wire(source)
    outcome = reply["class"]
    if outcome == "value":
        return reply["value"]
    error = reply["error"]
    if outcome == "indeterminate":
        raise IndeterminateError(outcome, error)
    if error["code"] == "resource_limit":
        raise ResourceLimitError(outcome, error)
    if error["code"] == "ucum_error":
        raise UcumError(outcome, error)
    raise EvaluationError(outcome, error)


def convert(value, source, target, equivalence=None):
    """Convert ``value`` from the unit expression ``source`` to ``target``.

    A thin wrapper over :func:`evaluate` for the common conversion call: the
    value and both unit expressions are textual, and the result is the same
    value mapping ``evaluate`` returns (exact rational ``magnitude``, resolved
    ``terms``, ``dimensions``, ``dimension_id`` and ``scale``).

    The optional ``equivalence`` (``spectral``, ``mass_energy`` or
    ``temperature_energy``) enables the cross-dimension equivalency relations.
    Logarithmic level units such as ``dBm`` convert through the same call.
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
