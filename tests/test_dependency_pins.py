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
        self.assertEqual(info["native_source_commit"], "5d917151d5ef6964015af696e3d69ca4ceea0f1a")
        self.assertEqual(info["parsanol"], "1.5.9")
        self.assertEqual(asciiunits_native.abi_version(), 1)

    def test_asciiunits_build_receipt(self):
        # The asciiunits-rs build pins the checksummed asciiunits artifact it
        # embeds. This is a build receipt, not a claim about the current
        # unitsml/asciiunits head.
        info = json.loads(files("asciiunits").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["artifact_repository"], "unitsml/asciiunits")
        self.assertEqual(info["artifact_source"], "0780018c4ebbaf036dacde2ef5329e4f0834da94")
        self.assertEqual(info["artifact_checksum"],
                         "sha256:3a5d423ea975d46e9ab4b98a652e9276849f540226466dbacdd5001b2f6a5016")

    def test_unitsml_native_build(self):
        info = json.loads(files("unitsml").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["binding"], "pyo3")
        self.assertEqual(info["native_source_commit"], "cdfbcc3087f271d8723b3c3d1e4764860601e570")
        self.assertEqual(info["unitsdb_rs_commit"], "969a131b8992930a6ff6f869291f1f0d7cb68d33")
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
