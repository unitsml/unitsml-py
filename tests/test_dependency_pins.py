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
        self.assertEqual(info["native_source_commit"], "5aa3325b5738596e5f8073fbe4dab8165dd3e738")
        self.assertEqual(info["parsanol"], "1.5.9")
        self.assertEqual(asciiunits_native.abi_version(), 1)

    def test_asciiunits_build_receipt(self):
        # The asciiunits-rs build pins the checksummed asciiunits artifact it
        # embeds. This is a build receipt, not a claim about the current
        # unitsml/asciiunits head.
        info = json.loads(files("asciiunits").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["artifact_repository"], "unitsml/asciiunits")
        self.assertEqual(info["artifact_source"], "64712d1db8ec4fc4b902c18ffff0f4240513fc5e")
        self.assertEqual(info["artifact_checksum"],
                         "sha256:9336bbe8b3477c4793bd0e4114c41e9c273f751812649e56dd99cbbaa3a44c30")

    def test_unitsml_native_build(self):
        info = json.loads(files("unitsml").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["binding"], "pyo3")
        self.assertEqual(info["native_source_commit"], "7ef6d936126d6426442b65919b17d31b707fb7bd")
        self.assertEqual(info["unitsdb_rs_commit"], "53fc9c5311d51583eb597273d498d9e55cc01ab7")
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
