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
        self.assertEqual(info["native_source_commit"], "c09fd8cb3afcfd31223200ff4bdca81c15064b26")
        self.assertEqual(info["parsanol"], "1.5.9")
        self.assertEqual(asciiunits_native.abi_version(), 1)

    def test_asciiunits_build_receipt(self):
        # The asciiunits-rs build pins the checksummed asciiunits artifact it
        # embeds. This is a build receipt, not a claim about the current
        # unitsml/asciiunits head.
        info = json.loads(files("asciiunits").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["artifact_repository"], "unitsml/asciiunits")
        self.assertEqual(info["artifact_source"], "fda74f6562ff5300fcff45fbb5f45637a999b31a")
        self.assertEqual(info["artifact_checksum"],
                         "sha256:0c9e939cb83b15f44654c603e05f0faefb547d32bfd73f9151b46f8dabf80aaf")

    def test_unitsml_native_build(self):
        info = json.loads(files("unitsml").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["binding"], "pyo3")
        self.assertEqual(info["native_source_commit"], "ed3d298e20d89ac0a92df0002f5bd8b0df788370")
        self.assertEqual(info["unitsdb_rs_commit"], "3c67248f9e79f8b6fa3897d0250396fce078324e")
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
