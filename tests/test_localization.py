import json
import tempfile
from pathlib import Path
import unittest

from unitsml.localization import Localization, MissingForm, expression, identity


def write_corpus():
    corpus = {
        "schema_version": "1.0.0",
        "corpus_version": "test",
        "forms": [
            {
                "identity": {"unit": "u:meter", "prefix": "p:kilo"},
                "locale": "en",
                "width": "long",
                "features": {"plural_category": "one"},
                "value": "{0} kilometer",
                "display_name": "kilometer",
                "status": "verified",
                "source": {"corpus": "test"},
            },
            {
                "identity": {"unit": "u:meter", "prefix": "p:kilo"},
                "locale": "en",
                "width": "long",
                "features": {"plural_category": "other"},
                "value": "{0} kilometers",
                "display_name": "kilometer",
                "status": "verified",
                "source": {"corpus": "test"},
            },
            {
                "identity": {"unit": "u:second"},
                "locale": "en",
                "width": "long",
                "features": {"plural_category": "one"},
                "value": "{0} per second",
                "display_name": "second",
                "status": "verified",
                "source": {"corpus": "test"},
            },
        ],
        "quantity_forms": [],
        "composition": [
            {
                "locale": "en",
                "product": {"separator": " "},
                "quotient": {"pattern": "{0} per {1}", "order": "numerator_first"},
                "power": {"2": "{0}^2"},
                "number_unit_space": " ",
            }
        ],
        "locale_chain": {},
        "vectors": {"format": [], "display_name": [], "quantity_name": [],
                    "composition": [], "fallback": [], "missing": []},
    }
    directory = tempfile.mkdtemp()
    path = Path(directory) / "index.json"
    path.write_text(json.dumps(corpus), encoding="utf-8")
    return path


class LocalizationTests(unittest.TestCase):
    def test_adapts_unitsdb_identifiers_without_source_ids(self):
        mapped = identity({"unit": "NISTu1", "prefix": "NISTp10_3"})
        self.assertEqual((mapped.unit, mapped.prefix, mapped.power), ("u:meter", "p:kilo", 1))
        mapped = identity({"unit": "u:second"})
        self.assertEqual((mapped.unit, mapped.prefix), ("u:second", None))
        with self.assertRaises(MissingForm):
            identity({"unit": "not-a-unit"})

    def test_renders_forms_and_expressions(self):
        localization = Localization.from_path(write_corpus())
        self.assertEqual(
            localization.format({"unit": "NISTu1", "prefix": "NISTp10_3"}, "2", "other", "en"),
            "2 kilometers",
        )
        self.assertEqual(
            localization.display_name({"unit": "u:meter", "prefix": "p:kilo"}, "en"),
            "kilometer",
        )
        terms = [
            {"unit": "NISTu1", "prefix": "NISTp10_3", "power": "1"},
            {"unit": "NISTu3", "power": "-1"},
        ]
        self.assertEqual(
            localization.format_expression(terms, "30.2", "en"),
            "30.2 kilometer per second",
        )
        self.assertEqual(expression(terms).denominator[0].unit, "u:second")


if __name__ == "__main__":
    unittest.main()
