from importlib.metadata import requires, version
from importlib.resources import files
import json
import unittest

import asciiunits._native as asciiunits_native
import unitsml._native as unitsml_native


class InstalledDependencyPinTests(unittest.TestCase):
    """The installed extensions carry the pinned PyO3 native builds."""

    def test_asciiunits_native_build(self):
        info = json.loads(files("asciiunits").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["binding"], "pyo3")
        self.assertEqual(info["native_source_commit"], "bda1345c0c9eb46a4220b7abac03911de13f9e73")
        self.assertEqual(info["parsanol"], "1.5.9")
        self.assertEqual(asciiunits_native.abi_version(), 1)

    def test_asciiunits_build_receipt(self):
        # The asciiunits-rs build pins the checksummed asciiunits artifact it
        # embeds. This is a build receipt, not a claim about the current
        # unitsml/asciiunits head.
        info = json.loads(files("asciiunits").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["artifact_repository"], "unitsml/asciiunits")
        self.assertEqual(info["artifact_source"], "b0169df4c952bc2a266006b6f60916b2bd7ae08d")
        self.assertEqual(info["artifact_checksum"],
                         "sha256:8797b849fdd26f9cc2ebb58cf9354049b996ea017e8d941532b8fc2a83275769")

    def test_unitsml_native_build(self):
        info = json.loads(files("unitsml").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["binding"], "pyo3")
        self.assertEqual(info["native_source_commit"], "a359149dd8ceb41a1c3afdeb0fc6a3364ba89b1f")
        self.assertEqual(info["unitsdb_rs_commit"], "eddb060ad68cf6c8e9b60661b82e9add8d3ecf0b")
        self.assertEqual(unitsml_native.abi_version(), 1)

    def test_unitsml_pins_match_installed_metadata(self):
        info = json.loads(files("unitsml").joinpath("provenance.json").read_bytes())
        requirements = requires("unitsml") or []
        self.assertIn(info["asciiunits_dependency"], requirements)
        self.assertIn(info["unitsdb_locale_dependency"], requirements)
        self.assertEqual(version("asciiunits"),
                         info["asciiunits_dependency"].split("==", 1)[1])
        self.assertEqual(version("unitsdb-locale"),
                         info["unitsdb_locale_dependency"].split("==", 1)[1])


if __name__ == "__main__":
    unittest.main()
