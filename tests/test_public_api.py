import unittest

import unitsml

EXPECTED_EXPORTS = {
    "UnitsMLError",
    "EvaluationError",
    "IndeterminateError",
    "ResourceLimitError",
    "UcumError",
    "RenderError",
    "NativeRuntimeError",
    "convert",
    "evaluate",
    "evaluate_wire",
    "to_ucum",
    "from_ucum",
    "render",
    "to_norm_text",
    "to_xml",
    "to_latex",
    "to_asciimath",
    "to_mathml",
    "to_html",
    "to_unicode",
}


class PublicApiTests(unittest.TestCase):
    def test_every_all_name_resolves(self):
        self.assertEqual(len(unitsml.__all__), len(set(unitsml.__all__)))
        for name in unitsml.__all__:
            with self.subTest(name=name):
                self.assertTrue(hasattr(unitsml, name), f"{name} is not defined")
                getattr(unitsml, name)

    def test_export_set(self):
        self.assertEqual(set(unitsml.__all__), EXPECTED_EXPORTS)

    def test_exception_hierarchy(self):
        self.assertTrue(issubclass(unitsml.EvaluationError, unitsml.UnitsMLError))
        self.assertTrue(issubclass(unitsml.IndeterminateError, unitsml.UnitsMLError))
        self.assertTrue(issubclass(unitsml.ResourceLimitError, unitsml.EvaluationError))
        self.assertTrue(issubclass(unitsml.UcumError, unitsml.EvaluationError))
        self.assertTrue(issubclass(unitsml.RenderError, unitsml.EvaluationError))
        self.assertTrue(issubclass(unitsml.NativeRuntimeError, unitsml.UnitsMLError))

    def test_evaluate_wire_returns_the_complete_envelope(self):
        request = (
            '{"op":"convert","left":{"value":"1","terms":[{"unit":"m","prefix":"k","power":"1"}]},'
            '"right":{"terms":[{"unit":"m","power":"1"}]}}'
        )
        envelope = unitsml.evaluate_wire(request)
        self.assertEqual(envelope["abi_version"], 1)
        self.assertEqual(envelope["class"], "value")
        value = unitsml.evaluate({
            "op": "convert",
            "left": {"value": "1", "terms": [{"unit": "m", "prefix": "k", "power": "1"}]},
            "right": {"terms": [{"unit": "m", "power": "1"}]},
        })
        self.assertEqual(envelope["value"], value)
        self.assertEqual(value["magnitude"], "1000")

    def test_evaluate_wire_returns_refusals_as_envelopes(self):
        reply = unitsml.evaluate_wire(
            b'{"op":"not-an-operation","left":{"value":"1","terms":[{"unit":"m","power":"1"}]}}'
        )
        self.assertEqual(reply["abi_version"], 1)
        self.assertEqual(reply["class"], "error")
        self.assertEqual(reply["error"]["code"], "invalid_request")
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.evaluate({"op": "not-an-operation",
                              "left": {"value": "1", "terms": [{"unit": "m", "power": "1"}]}})
        self.assertEqual(failure.exception.code, "invalid_request")

    def test_convert_helper_matches_evaluate(self):
        direct = unitsml.evaluate({
            "op": "convert",
            "left": {"value": "1", "expression": "km"},
            "right": {"expression": "m"},
        })
        result = unitsml.convert("1", "km", "m")
        self.assertEqual(result, direct)
        self.assertEqual(unitsml.convert(1, "km", "m"), direct)

    def test_convert_helper_rejects_non_textual_arguments(self):
        with self.assertRaises(TypeError):
            unitsml.convert("1", b"km", "m")
        with self.assertRaises(TypeError):
            unitsml.convert("1", "km", 1)
        with self.assertRaises(TypeError):
            unitsml.convert(True, "km", "m")


if __name__ == "__main__":
    unittest.main()
