"""Replay the pinned unitsml-testsuite corpora on the installed unitsml wheel.

ci/testsuite-pin.yml pins the same testsuite commit as unitsml-ruby
(spec/fixtures/testsuite-pin.yml). ci/testsuite-replay.json is this
package's own record of what it executes. Both corpora are append-only
generations (v2/, v3/... beside the generation-1 file at the root): the
newest generation present is replayed, as unitsml-ruby and unitsml-ts
select it, and the record names the selected generation. Before any row
runs, the script checks that the checkout is at the pinned commit, that the
record names the generations present in the checkout, and that each corpus
file matches the recorded SHA-256, git blob id and row count.

corpora/conversions: every ``convert`` and ``difference`` row runs through
``unitsml.evaluate`` (``convert`` and ``subtract`` operations), including
rows carrying the optional ``equivalence`` request key (``spectral``,
``mass_energy`` or ``temperature_energy``) and rows carrying caller
``definitions``. The result is compared as an exact rational: the reduced
``numerator/denominator`` text of the native magnitude must equal that of
the Ruby expected decimal. ``definition`` rows evaluate the conversion
element through the ``definition`` wire operation (metadata, lexical
decimals and forward/inverse operations); ``resolve`` rows resolve the
``initialUnit`` through ``resolve_initial_unit`` (caller ``document_units``
first, the register second); every ``error`` row runs the same request path
and must raise the typed ``EvaluationError`` carrying the expected native
code and diagnostic text.

corpora/renders: every ``render`` row replays through ``unitsml.render``
across all seven formats (``norm_text``, ``asciimath``, ``latex``, ``html``,
``unicode``, ``xml`` and ``mathml``). XML and MathML are compared
semantically (entities decoded, whitespace between tags collapsed, attribute
quoting unified), the other formats exactly. The two frozen ``ruby_error``
rows are skipped and counted.

corpora/ucum: every ``to_ucum`` row checks the composed code; every
``from_ucum`` row compares the decoded ``terms`` with the identified terms of
the expected expression and, when ``round_trip`` is true, encodes them back
to the code; every ``ucum_error`` row raises ``UcumError`` with code
``ucum_error`` and a detail matching the row's ``matches`` pattern.

The executed id set must equal the recorded one, and the unsupported and
skipped counts must equal the record. A per-row report is written to
.ci-evidence/corpus-replay-report.json.

Usage: python scripts/corpus_replay.py [--checkout DIR] [--report FILE]
"""
from __future__ import annotations
import argparse
from collections import Counter
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "ci/testsuite-pin.yml"
EXPECTATION = ROOT / "ci/testsuite-replay.json"
REPOSITORY = "https://github.com/unitsml/unitsml-testsuite"
RENDERS_DIR = "corpora/renders"
CONVERSIONS_DIR = "corpora/conversions"
UCUM_DIR = "corpora/ucum"
RENDERS_FILE = "expected-renders.json"
CONVERSIONS_FILE = "expected-conversions.json"
UCUM_FILE = "expected-ucum.json"
CORPORA = (
    ("renders", RENDERS_DIR, RENDERS_FILE),
    ("conversions", CONVERSIONS_DIR, CONVERSIONS_FILE),
    ("ucum", UCUM_DIR, UCUM_FILE),
)
RENDER_FORMATS = ("norm_text", "asciimath", "latex", "html", "unicode", "xml", "mathml")
SEMANTIC_FORMATS = ("xml", "mathml")


class ReplayError(RuntimeError):
    """The pinned testsuite failed verification or replay."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_pin(path=PIN) -> dict:
    pin = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or line.strip() in ("", "---"):
            continue
        match = re.fullmatch(r"(repository|commit): (\S+)", line)
        if not match or match.group(1) in pin:
            raise ReplayError(f"unexpected pin line: {line!r}")
        pin[match.group(1)] = match.group(2)
    if set(pin) != {"repository", "commit"}:
        raise ReplayError("pin must carry exactly repository and commit")
    if pin["repository"] != REPOSITORY:
        raise ReplayError("pin repository is not unitsml/unitsml-testsuite")
    if not re.fullmatch(r"[0-9a-f]{40}", pin["commit"]):
        raise ReplayError("pin commit must be a full 40-hex SHA")
    return pin


def checkout(pin: dict, destination: Path) -> Path:
    """Fetch exactly the pinned commit into a fresh directory."""
    destination = Path(destination)
    if destination.exists() and any(destination.iterdir()):
        raise ReplayError(f"{destination} is not empty; replay needs a fresh checkout")
    destination.mkdir(parents=True, exist_ok=True)

    def git(*args):
        return subprocess.run(["git", *args], cwd=destination, check=True, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout.strip()

    git("init", "-q")
    git("config", "core.autocrlf", "false")
    git("remote", "add", "origin", pin["repository"] + ".git")
    git("fetch", "-q", "--depth", "1", "origin", pin["commit"])
    git("checkout", "-q", "--detach", "FETCH_HEAD")
    return destination


def newest_generation(directory: Path, filename: str) -> str:
    """Newest ``v<N>`` generation present, else the root file.

    Generations are append-only (v2/, v3/... beside the generation-1 file at
    the root); the highest numbered directory carrying the corpus file wins.
    """
    generations = []
    for entry in Path(directory).iterdir():
        match = re.fullmatch(r"v(\d+)", entry.name)
        if match and (entry / filename).is_file():
            generations.append(int(match.group(1)))
    return f"v{max(generations)}/{filename}" if generations else filename


def select_corpora(root: Path) -> dict:
    """Relative path of the selected generation for each corpus."""
    return {name: f"{relative}/{newest_generation(root / relative, filename)}"
            for name, relative, filename in CORPORA}


def verify(root: Path, pin: dict, record: dict, selection: dict) -> dict:
    """Check commit, file bytes and row counts; return the parsed corpora."""
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, check=True, text=True,
                          stdout=subprocess.PIPE).stdout.strip()
    if head != pin["commit"] or record["commit"] != pin["commit"]:
        raise ReplayError(f"checkout {head}, pin {pin['commit']}, record {record['commit']} must agree")
    if set(record["files"]) != set(selection.values()):
        raise ReplayError(f"record files {sorted(record['files'])} differ from the selected "
                          f"generations {sorted(selection.values())}")
    corpora = {}
    for name, expected in record["files"].items():
        data = (root / name).read_bytes()
        if sha256(data) != expected["sha256"]:
            raise ReplayError(f"{name}: sha256 differs from the record")
        blob = subprocess.run(["git", "rev-parse", f"HEAD:{name}"], cwd=root, check=True, text=True,
                              stdout=subprocess.PIPE).stdout.strip()
        if blob != expected["git_blob"]:
            raise ReplayError(f"{name}: git blob differs from the record")
        corpus = json.loads(data)
        ids = [row.get("id", row.get("input")) for row in corpus["cases"]]
        if len(ids) != expected["rows"] or len(set(ids)) != len(ids):
            raise ReplayError(f"{name}: {len(ids)} rows ({len(set(ids))} unique), record says {expected['rows']}")
        corpora[name] = corpus
    return corpora


def classify_conversion(row: dict) -> str | None:
    """Return None when this package can execute the row, else its unsupported family."""
    kind = row["kind"]
    if kind not in ("convert", "difference", "definition", "resolve", "error"):
        raise ReplayError(f"{row['id']}: unknown conversion kind {kind!r}")
    return None


def ratio_text(value) -> str:
    if isinstance(value, Fraction):
        fraction = value
    elif "/" in value:
        fraction = Fraction(value)
    else:
        fraction = Fraction(Decimal(value))
    return f"{fraction.numerator}/{fraction.denominator}"


def exact_ratio(text: str) -> str:
    return text if "/" in text else text + "/1"


ERROR_CODES = {
    "err-equivalence-unrelated-pair": "equivalence_mismatch",
    "err-equivalence-unclassifiable-dimension": "unclassifiable_dimension",
    "err-equivalence-unknown-name": "unknown_equivalence",
    "err-equivalence-refuses-difference": "equivalence_difference",
    "err-affine-definition-at-power": "conversion_error",
    "err-definition-disagrees-with-canonical": "conversion_error",
    "err-unresolvable-initial-unit": "conversion_error",
    "err-special-conversion-refused": "conversion_error",
    "err-wsdl-conversion-refused": "conversion_error",
}


def conversion_error_code(row_id: str) -> str:
    """The wire error code a conversion error row reports."""
    try:
        return ERROR_CODES[row_id]
    except KeyError:
        raise ReplayError(f"{row_id}: unlisted conversion error row") from None


def matches_pattern(detail: str, pattern: str) -> bool:
    """Match a corpus ``matches`` pattern: literal parts separated by ``.*``.

    The regex escape ``\\*`` is read as a literal asterisk, as in the
    unitsml-rs testsuite replay.
    """
    rest = detail
    for part in pattern.replace("\\*", "*").split(".*"):
        if not part:
            continue
        index = rest.find(part)
        if index < 0:
            return False
        rest = rest[index + len(part):]
    return True


def operand(value, expression):
    return {"value": value, "expression": expression}


def carry_definition_fields(request: dict, row: dict) -> dict:
    if row.get("definitions") is not None:
        request["definitions"] = row["definitions"]
    if row.get("document_units") is not None:
        request["document_units"] = row["document_units"]
    return request


def execute(unitsml, row: dict) -> str:
    """Run one convert or difference row and return the native exact ratio text."""
    if row["kind"] == "convert":
        request = {"op": "convert", "left": operand(row["value"], row["unit_expression"]),
                   "right": {"expression": row["target"]}}
        if row.get("equivalence"):
            request["equivalence"] = row["equivalence"]
        result = unitsml.evaluate(carry_definition_fields(request, row))
    else:
        difference = unitsml.evaluate({"op": "subtract", "left": operand(row["value"], row["unit_expression"]),
                                       "right": operand(row["other_value"], row["other_unit_expression"])})
        request = {
            "op": "convert",
            "left": {"value": difference["magnitude"], "terms": difference["terms"],
                     "difference": difference["scale"] == "difference"},
            "right": {"expression": row["target"]}}
        result = unitsml.evaluate(carry_definition_fields(request, row))
    return exact_ratio(result["magnitude"])


def execute_definition(unitsml, row: dict) -> str | None:
    """Run one definition row; return None when it matches, else the mismatch."""
    request = {"op": "definition", "xml": row["xml"]}
    if row.get("document_units") is not None:
        request["document_units"] = row["document_units"]
    metadata = unitsml.evaluate(request)
    if metadata["exact"] is not row["exact"]:
        return f"exact {metadata['exact']!r} != {row['exact']!r}"
    for name, expected in (row.get("lexical") or {}).items():
        if metadata["lexical"].get(name) != expected:
            return f"lexical {name} {metadata['lexical'].get(name)!r} != {expected!r}"
    for operation in row["operations"]:
        apply = dict(request, direction=operation["op"], input=operation["input"])
        reply = unitsml.evaluate(apply)
        got = exact_ratio(reply["value"])
        want = ratio_text(operation["expected"])
        if got != want:
            return f"{operation['op']} {operation['input']}: expected {want}, got {got}"
    return None


def execute_resolve(unitsml, row: dict) -> str | None:
    """Run one resolve_initial_unit row; return None when it matches, else the mismatch."""
    request = {"op": "resolve_initial_unit", "xml": row["xml"]}
    if row.get("document_units") is not None:
        request["document_units"] = row["document_units"]
    reply = unitsml.evaluate(request)
    if row.get("resolves_to") is not None:
        if reply.get("source") != "document" or reply.get("document_unit") != row["resolves_to"]:
            return f"expected document unit {row['resolves_to']!r}, got {reply}"
        return None
    if row.get("resolves_to_identifier") is not None:
        identifiers = reply.get("identifiers") or []
        if reply.get("source") != "register" or row["resolves_to_identifier"] not in identifiers:
            return f"expected register identifier {row['resolves_to_identifier']!r}, got {reply}"
        return None
    raise ReplayError(f"{row['id']}: resolve case names no expectation")


def execute_refusal(unitsml, row: dict) -> str | None:
    """Run one conversion error row; return None when it refuses as recorded.

    A non-None string describes the mismatch otherwise.
    """
    left = operand(row.get("value"), row.get("unit_expression"))
    if row.get("operation") == "canonical":
        request = {"op": "canonical", "left": {"expression": row["expression"]}}
        carry_definition_fields(request, row)
    elif row.get("xml") is not None:
        request = {"op": "resolve_initial_unit", "xml": row["xml"]}
        if row.get("document_units") is not None:
            request["document_units"] = row["document_units"]
    elif row["id"] == "err-equivalence-refuses-difference":
        difference = unitsml.evaluate({
            "op": "subtract",
            "left": left,
            "right": operand(row["other_value"], row["other_unit_expression"]),
        })
        request = {"op": "convert",
                   "left": {"value": difference["magnitude"], "terms": difference["terms"],
                            "difference": difference["scale"] == "difference"},
                   "right": {"expression": row["target"]},
                   "equivalence": row["equivalence"]}
    else:
        request = {"op": "convert", "left": left, "right": {"expression": row["target"]}}
        if row.get("equivalence"):
            request["equivalence"] = row["equivalence"]
        carry_definition_fields(request, row)
    expected = conversion_error_code(row["id"])
    if row.get("error") != "ConversionError":
        return f"unexpected corpus error {row.get('error')!r}"
    try:
        unitsml.evaluate(request)
    except unitsml.EvaluationError as refusal:
        if refusal.code != expected:
            return f"expected {expected}, got {refusal.code}"
        if not matches_pattern(refusal.detail or "", row["matches"]):
            return f"{refusal.detail!r} does not match {row['matches']!r}"
        return None
    return "row was accepted, expected a refusal"


_NAMED_ENTITIES = {
    "micro": "\u00b5",
    "Omega": "\u03a9",
    "deg": "\u00b0",
    "prime": "\u2032",
    "minus": "\u2212",
    "sdot": "\u22c5",
    "amp": "&",
    "lt": "<",
    "gt": ">",
    "quot": '"',
    "apos": "'",
    "nbsp": " ",
}


def decode_entities(text: str) -> str:
    """Decode the entity forms the render corpus uses (mirrors unitsml-rs)."""
    def decode_numeric(input_text: str, hex_digits: bool) -> str:
        out = []
        index = 0
        length = len(input_text)
        while index < length:
            handle = input_text[index]
            if handle == "&" and index + 2 < length and input_text[index + 1] == "#":
                start = index + 2
                if hex_digits and start < length and input_text[start] == "x":
                    digits = start + 1
                    end = digits
                    while end < length and input_text[end] in "0123456789abcdefABCDEF":
                        end += 1
                    if end > digits and end < length and input_text[end] == ";":
                        try:
                            out.append(chr(int(input_text[digits:end], 16)))
                            index = end + 1
                            continue
                        except (ValueError, OverflowError):
                            pass
                elif not hex_digits and start < length and input_text[start].isascii() and input_text[start].isdigit():
                    end = start
                    while end < length and input_text[end].isascii() and input_text[end].isdigit():
                        end += 1
                    if end < length and input_text[end] == ";":
                        try:
                            out.append(chr(int(input_text[start:end], 10)))
                            index = end + 1
                            continue
                        except (ValueError, OverflowError):
                            pass
            out.append(handle)
            index += 1
        return "".join(out)

    hex_decoded = decode_numeric(text, True)
    decimal_decoded = decode_numeric(hex_decoded, False)
    out = []
    index = 0
    length = len(decimal_decoded)
    ascii_letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
    ascii_alnum = ascii_letters + "0123456789"
    while index < length:
        char = decimal_decoded[index]
        if char == "&" and index + 1 < length and decimal_decoded[index + 1] in ascii_letters:
            end = index + 1
            while end < length and decimal_decoded[end] in ascii_alnum:
                end += 1
            if end < length and decimal_decoded[end] == ";":
                name = decimal_decoded[index + 1:end]
                if name in _NAMED_ENTITIES:
                    out.append(_NAMED_ENTITIES[name])
                    index = end + 1
                    continue
        out.append(char)
        index += 1
    return "".join(out)


def normalize_xml(text: str) -> str:
    """The corpus's semantic XML/MathML comparison.

    Whitespace between tags is collapsed, whitespace runs collapse to one
    space, attribute quoting is unified, entities are decoded and the result
    is trimmed, as the unitsml-rs replay compares render XML.
    """
    collapsed = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char == ">":
            collapsed.append(char)
            end = index + 1
            while end < length and text[end].isspace():
                end += 1
            if end > index + 1 and end < length and text[end] == "<":
                index = end
                continue
            index += 1
            continue
        collapsed.append(char)
        index += 1
    spaced = []
    in_space = False
    for char in collapsed:
        if char.isspace():
            if not in_space:
                spaced.append(" ")
                in_space = True
        else:
            spaced.append(char)
            in_space = False
    quoted = "".join(spaced).replace('"', "'")
    return decode_entities(quoted).strip()


def replay_renders(unitsml, rows: list, record_path: str, report: dict) -> dict:
    """Replay every render row across the seven formats and collect counts."""
    executed, skipped, unsupported = [], Counter(), Counter()
    failures = []
    formats = {fmt: {"rows": 0, "passed": 0, "failed": 0} for fmt in RENDER_FORMATS}
    for row in rows:
        key = row.get("id", row.get("input"))
        kind = row["kind"]
        if kind == "ruby_error":
            skipped[kind] += 1
            report["rows"].append({"file": record_path, "id": key, "status": "skipped", "family": kind})
            continue
        if kind != "render":
            raise ReplayError(f"{key}: unknown render kind {kind!r}")
        executed.append(key)
        row_failures = []
        for fmt in RENDER_FORMATS:
            formats[fmt]["rows"] += 1
            want = row["renders"][fmt]
            try:
                got = unitsml.render(row["input"], fmt)
            except Exception as error:  # a crash here is a failed row, never a skip
                formats[fmt]["failed"] += 1
                row_failures.append(f"{fmt}: {type(error).__name__}: {error}")
                continue
            if fmt in SEMANTIC_FORMATS:
                matches = normalize_xml(got) == normalize_xml(want)
            else:
                matches = got == want
            if matches:
                formats[fmt]["passed"] += 1
            else:
                formats[fmt]["failed"] += 1
                row_failures.append(f"{fmt}: got {got!r}, want {want!r}")
        status = "pass" if not row_failures else "fail"
        if row_failures:
            failures.extend(f"{key}: {problem}" for problem in row_failures)
        entry = {"file": record_path, "id": key, "status": status, "formats": len(RENDER_FORMATS)}
        if row_failures:
            entry["failures"] = row_failures
        report["rows"].append(entry)
    digest = sha256("\n".join(sorted(executed)).encode("utf-8"))
    return {"executed": executed, "digest": digest, "skipped": skipped,
            "unsupported": unsupported, "formats": formats, "failures": failures}


def replay_to_ucum(unitsml, row: dict) -> str | None:
    got = unitsml.to_ucum(row["expression"])
    want = row["expected"]
    return None if got == want else f"expected {want!r}, got {got!r}"


def replay_from_ucum(unitsml, row: dict) -> str | None:
    decoded = unitsml.from_ucum(row["code"])
    if not isinstance(decoded, dict) or "terms" not in decoded:
        return f"from_ucum returned {decoded!r}, expected a terms mapping"
    identified = unitsml.evaluate({
        "op": "identify", "left": {"value": "1", "expression": row["expected"]}})
    if decoded["terms"] != identified["terms"]:
        return f"terms {decoded['terms']!r} differ from {identified['terms']!r}"
    if row.get("round_trip"):
        code = unitsml.evaluate({"op": "to_ucum", "left": {"terms": decoded["terms"]}})
        if code != row["code"]:
            return f"round trip expected {row['code']!r}, got {code!r}"
    return None


def replay_ucum_error(unitsml, row: dict) -> str | None:
    if row["direction"] == "to":
        call, argument = unitsml.to_ucum, row["expression"]
    else:
        call, argument = unitsml.from_ucum, row["code"]
    try:
        call(argument)
    except unitsml.UcumError as error:
        if error.code != "ucum_error":
            return f"error code {error.code!r}, expected 'ucum_error'"
        if not matches_pattern(error.detail, row["matches"]):
            return f"{error.detail!r} does not match {row['matches']!r}"
        return None
    return f"no UcumError raised for {argument!r}"


def replay(selection: dict, record: dict, corpora: dict, unitsml) -> dict:
    report = {"commit": record["commit"], "boundaries": {}, "rows": [], "failures": []}

    renders_path = selection["renders"]
    rows = corpora[renders_path]["cases"]
    expected = record["files"][renders_path]
    renders = replay_renders(unitsml, rows, renders_path, report)
    if len(renders["executed"]) != expected["executed"]:
        raise ReplayError(f"{renders_path}: executed {len(renders['executed'])} rows, "
                          f"record says {expected['executed']}")
    if renders["digest"] != expected["executed_ids_sha256"]:
        raise ReplayError(f"{renders_path}: executed id digest {renders['digest']} differs from the record")
    if dict(renders["skipped"]) != expected["skipped"]:
        raise ReplayError(f"{renders_path}: skipped counts {dict(renders['skipped'])} differ from the record")
    if dict(renders["unsupported"]) != expected["unsupported"]:
        raise ReplayError(f"{renders_path}: unsupported counts {dict(renders['unsupported'])} differ from the record")
    report["failures"].extend(renders["failures"])
    report["boundaries"][renders_path] = {
        "rows": len(rows), "executed": len(renders["executed"]),
        "failed": len(renders["failures"]), "skipped": dict(renders["skipped"]),
        "unsupported": dict(renders["unsupported"]),
        "formats": {fmt: {"passed": counts["passed"], "failed": counts["failed"]}
                    for fmt, counts in renders["formats"].items()},
    }

    conversions_path = selection["conversions"]
    rows = corpora[conversions_path]["cases"]
    expected = record["files"][conversions_path]
    executed, unsupported, skipped, failures = [], Counter(), Counter(), []
    for row in rows:
        family = classify_conversion(row)
        if family:
            unsupported[family] += 1
            report["rows"].append({"file": conversions_path, "id": row["id"],
                                   "status": "unsupported", "family": family})
            continue
        executed.append(row["id"])
        kind = row["kind"]
        if kind == "error":
            try:
                problem = execute_refusal(unitsml, row)
            except Exception as error:  # a crash here is a failed row, never a skip
                problem = f"{type(error).__name__}: {error}"
            status = "pass" if problem is None else "fail"
            if status == "fail":
                failures.append(f"{row['id']}: {problem}")
            report["rows"].append({"file": conversions_path, "id": row["id"], "status": status,
                                   "kind": "refusal",
                                   "expected": {"code": conversion_error_code(row["id"]),
                                                "matches": row["matches"]},
                                   "actual": problem or "refused"})
            continue
        if kind == "definition":
            want = "definition response"
        elif kind == "resolve":
            want = row.get("resolves_to") or row.get("resolves_to_identifier")
        else:
            want = ratio_text(row["expected"])
        try:
            if kind == "definition":
                problem = execute_definition(unitsml, row)
                got = problem or "matched"
            elif kind == "resolve":
                problem = execute_resolve(unitsml, row)
                got = problem or want
            else:
                got = execute(unitsml, row)
                problem = None if got == want else f"expected {want}, got {got}"
        except Exception as error:  # a refusal here is a failed row, never a skip
            got = f"{type(error).__name__}: {error}"
            problem = got
        status = "pass" if problem is None else "fail"
        if status == "fail":
            failures.append(f"{row['id']}: {problem}")
        report["rows"].append({"file": conversions_path, "id": row["id"], "status": status,
                               "kind": kind, "expected": want, "actual": got})
    digest = sha256("\n".join(sorted(executed)).encode("utf-8"))
    if (len(executed), digest) != (expected["executed"], expected["executed_ids_sha256"]):
        raise ReplayError(f"{conversions_path}: executed {len(executed)} rows, digest {digest}; "
                          f"record says {expected['executed']}, {expected['executed_ids_sha256']}")
    if dict(unsupported) != expected["unsupported"]:
        raise ReplayError(f"{conversions_path}: unsupported counts {dict(unsupported)} differ from the record")
    if dict(skipped) != expected["skipped"]:
        raise ReplayError(f"{conversions_path}: skipped counts {dict(skipped)} differ from the record")
    report["boundaries"][conversions_path] = {"rows": len(rows), "executed": len(executed),
                                              "failed": len(failures), "skipped": dict(skipped),
                                              "unsupported": dict(unsupported)}
    report["failures"].extend(failures)

    ucum_path = selection["ucum"]
    rows = corpora[ucum_path]["cases"]
    expected = record["files"][ucum_path]
    executed, failures, kinds = [], [], Counter()
    for row in rows:
        kind = row["kind"]
        kinds[kind] += 1
        executed.append(row["id"])
        try:
            if kind == "to_ucum":
                problem = replay_to_ucum(unitsml, row)
            elif kind == "from_ucum":
                problem = replay_from_ucum(unitsml, row)
            elif kind == "ucum_error":
                problem = replay_ucum_error(unitsml, row)
            else:
                raise ReplayError(f"{row['id']}: unknown ucum kind {kind!r}")
        except Exception as error:  # a refusal here is a failed row, never a skip
            problem = f"{type(error).__name__}: {error}"
        status = "pass" if problem is None else "fail"
        if status == "fail":
            failures.append(f"{row['id']}: {problem}")
        report["rows"].append({"file": ucum_path, "id": row["id"], "status": status,
                               "kind": kind, "actual": problem or "ok"})
    digest = sha256("\n".join(sorted(executed)).encode("utf-8"))
    if (len(executed), digest) != (expected["executed"], expected["executed_ids_sha256"]):
        raise ReplayError(f"{ucum_path}: executed {len(executed)} rows, digest {digest}; "
                          f"record says {expected['executed']}, {expected['executed_ids_sha256']}")
    if expected.get("skipped"):
        raise ReplayError(f"{ucum_path}: record names skipped rows this replay does not skip")
    if expected.get("unsupported"):
        raise ReplayError(f"{ucum_path}: record names unsupported rows this replay executes")
    report["boundaries"][ucum_path] = {"rows": len(rows), "executed": len(executed),
                                       "failed": len(failures), "by_kind": dict(kinds)}
    report["failures"].extend(failures)
    return report


def main(argv=None) -> int:
    cli = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    cli.add_argument("--checkout", help="empty directory for the pinned testsuite (default: a temporary one)")
    cli.add_argument("--report", default=str(ROOT / ".ci-evidence/corpus-replay-report.json"))
    args = cli.parse_args(argv)
    pin = load_pin()
    record = json.loads(EXPECTATION.read_bytes())
    with tempfile.TemporaryDirectory(prefix="unitsml-testsuite-") as scratch:
        root = checkout(pin, Path(args.checkout) if args.checkout else Path(scratch) / "testsuite")
        selection = select_corpora(root)
        corpora = verify(root, pin, record, selection)
        import unitsml
        report = replay(selection, record, corpora, unitsml)
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, summary in report["boundaries"].items():
        print(name, json.dumps(summary, sort_keys=True))
    for failure in report["failures"]:
        print("FAIL", failure)
    return 1 if report["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
