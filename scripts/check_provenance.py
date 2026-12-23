#!/usr/bin/env python3
"""Check the repository provenance record against its canonical manifest.

`ci/native-source.json` is the single canonical provenance manifest for this
package.  The other records are projections or consumers of it:

* `native-source.json` is the flat projection kept for build scripts;
* `python/unitsml/provenance.json` is packaged into the wheel;
* `pyproject.toml` pins the sibling runtime dependencies;
* the CI workflows read the asciiunits-py revision from the canonical
  manifest instead of copying the SHA;
* `tests/f40-quantities.json` must match the recorded F40 payload digest.

Run from the repository root: ``python scripts/check_provenance.py``.
The script uses only the standard library and never touches the network.
"""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
CANONICAL = ROOT / "ci/native-source.json"
FLAT = ROOT / "native-source.json"
PROVENANCE = ROOT / "python/unitsml/provenance.json"
PYPROJECT = ROOT / "pyproject.toml"
TESTS_PIN = ROOT / "ci/testsuite-pin.yml"
REPLAY = ROOT / "ci/testsuite-replay.json"
F40 = ROOT / "tests/f40-quantities.json"
WORKFLOWS = ROOT / ".github/workflows"


class CheckError(Exception):
    pass


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise CheckError(message)


def flat_projection(manifest):
    """Expected flat `native-source.json` values derived from the canonical manifest."""
    native = manifest["native"]
    deps = native["deps"]
    return {
        "canonical_manifest": "ci/native-source.json",
        "binding": native["kind"],
        "native_repository": native["repository"],
        "native_source_commit": native["revision"],
        "unitsdb_rs_repository": deps["unitsdb_rs"]["repository"],
        "unitsdb_rs_commit": deps["unitsdb_rs"]["revision"],
        "asciiunits_repository": deps["asciiunits"]["repository"],
        "asciiunits_revision": deps["asciiunits"]["revision"],
        "f40_corpus_repository": deps["f40_corpus"]["repository"],
        "f40_corpus_commit": deps["f40_corpus"]["revision"],
        "f40_payload_sha256": deps["f40_corpus"]["payload_sha256"],
    }


def project_dependencies(text):
    match = re.search(r"^dependencies\s*=\s*(\[[^\]]*\])", text, re.MULTILINE)
    if not match:
        raise CheckError("pyproject.toml has no dependencies list")
    return re.findall(r'"([^"]+)"', match.group(1))


def check_flat(manifest):
    flat = load_json(FLAT)
    expected = flat_projection(manifest)
    require(flat == expected,
            "native-source.json differs from the ci/native-source.json projection")
    return expected


def check_provenance(manifest, flat):
    provenance = load_json(PROVENANCE)
    native = manifest["native"]
    require(provenance["abi_version"] == 1, "provenance abi_version is not 1")
    require(provenance["binding"] == native["kind"],
            "provenance binding differs from the canonical manifest")
    require(provenance["native_source_commit"] == native["revision"],
            "provenance native_source_commit differs from the canonical manifest")
    require(provenance["unitsdb_rs_commit"] == native["deps"]["unitsdb_rs"]["revision"],
            "provenance unitsdb_rs_commit differs from the canonical manifest")
    return provenance


def check_pyproject_dependencies(provenance, manifest):
    requirements = project_dependencies(PYPROJECT.read_text(encoding="utf-8"))
    by_name = {item.split("==", 1)[0]: item for item in requirements}
    require(provenance["asciiunits_dependency"] == by_name.get("asciiunits"),
            "pyproject asciiunits pin differs from provenance asciiunits_dependency")
    require(provenance["unitsdb_locale_dependency"] == by_name.get("unitsdb-locale"),
            "pyproject unitsdb-locale pin differs from provenance unitsdb_locale_dependency")
    require(provenance["unitsdb_locale_dependency"] in manifest["native"]["runtime_wheels"],
            "provenance unitsdb-locale pin is not in the manifest runtime wheels")
    return requirements


def check_workflows(manifest):
    revision = manifest["native"]["deps"]["asciiunits"]["revision"]
    expression = "${{ steps.pins.outputs.asciiunits_revision }}"
    for path in sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        if revision in text:
            raise CheckError(f"{path.name}: hardcodes the asciiunits-py revision {revision}")
        if "unitsml/asciiunits-py" not in text:
            continue
        require(expression in text,
                f"{path.name}: asciiunits-py checkout does not read {expression}")
        require("ci/native-source.json" in text,
                f"{path.name}: does not read ci/native-source.json for the asciiunits-py pin")


def check_testsuite():
    pin = {}
    for line in TESTS_PIN.read_text(encoding="utf-8").splitlines():
        if line.startswith("#") or not line.strip() or line.strip() == "---":
            continue
        match = re.fullmatch(r"(repository|commit): (\S+)", line)
        if match:
            pin[match.group(1)] = match.group(2)
    record = load_json(REPLAY)
    require(pin.get("repository") == "https://github.com/unitsml/unitsml-testsuite",
            "testsuite-pin.yml repository is not unitsml/unitsml-testsuite")
    require(re.fullmatch(r"[0-9a-f]{40}", pin.get("commit", "")),
            "testsuite-pin.yml commit is not a full SHA")
    require(record.get("schema") == "unitsml/replay/1",
            "testsuite-replay.json schema is not unitsml/replay/1")
    require(record.get("commit") == pin["commit"],
            "testsuite-pin.yml and ci/testsuite-replay.json disagree on the commit")


def check_payloads(manifest, flat):
    digest = sha256(F40.read_bytes()).hexdigest()
    require(digest == flat["f40_payload_sha256"],
            f"tests/f40-quantities.json sha256 {digest} differs from the manifest pin")
    require(digest == manifest["native"]["deps"]["f40_corpus"]["payload_sha256"],
            "canonical manifest and flat manifest disagree on the F40 payload digest")


def check_tests(manifest):
    for test in manifest.get("tests", []):
        require((ROOT / test).is_file(), f"canonical manifest names a missing test {test}")


def main():
    manifest = load_json(CANONICAL)
    flat = check_flat(manifest)
    provenance = check_provenance(manifest, flat)
    check_pyproject_dependencies(provenance, manifest)
    check_workflows(manifest)
    check_testsuite()
    check_payloads(manifest, flat)
    check_tests(manifest)
    print("provenance manifests, dependency pins, workflows and payloads agree")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except CheckError as error:
        print(f"provenance check failed: {error}", file=sys.stderr)
        sys.exit(1)
