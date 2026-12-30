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
        self.assertEqual(info["native_source_commit"], "eb296d31353c65ce888d1477b620527e0af5c459")
        self.assertEqual(info["parsanol"], "1.5.9")
        self.assertEqual(asciiunits_native.abi_version(), 1)

    def test_asciiunits_build_receipt(self):
        # The asciiunits-rs build pins the checksummed asciiunits artifact it
        # embeds. This is a build receipt, not a claim about the current
        # unitsml/asciiunits head.
        info = json.loads(files("asciiunits").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["artifact_repository"], "unitsml/asciiunits")
        self.assertEqual(info["artifact_source"], "9521ffc8579c3e3e5162b6bb8f015b92bb277891")
        self.assertEqual(info["artifact_checksum"],
                         "sha256:b0285e504b050b6854b6f73ba598bb1d820c5914bf5cff9c800ddabb63aeafcb")

    def test_unitsml_native_build(self):
        info = json.loads(files("unitsml").joinpath("provenance.json").read_bytes())
        self.assertEqual(info["binding"], "pyo3")
        self.assertEqual(info["native_source_commit"], "79c9c5cdcb8d584855ba9a1ad6500d51cffc6403")
        self.assertEqual(info["unitsdb_rs_commit"], "9c7b211a4d8cd67609a8e348ac8229ca8983deb1")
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
