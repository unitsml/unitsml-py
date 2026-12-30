"""Caller conversion definitions, definition evaluation and initialUnit resolution."""

from fractions import Fraction
import unittest

import unitsml

K_FROM_DEGC = ('<Float64ConversionFrom xml:id="K_from_degC" initialUnit="#NISTu23" '
               'finalAddend="273.15" exact="true"/>')
DEGF_FROM_K = ('<Float64ConversionFrom xml:id="degF_from_K" initialUnit="#NISTu5" '
               'initialAddend="-273.15" multiplicand="9" divisor="5" finalAddend="32" '
               'exact="true"/>')
DEGC_FROM_K = ('<Float64ConversionFrom xml:id="degC_from_K" initialUnit="#UAA033" '
               'finalAddend="273.15" exact="true"/>')
PERCENT_FROM_ONE = ('<Float64ConversionFrom xml:id="pct_from_one" initialUnit="#one" '
                    'divisor="100" exact="true"/>')
NON_EXACT_DEFINITION = ('<Float64ConversionFrom xml:id="ppd_from_deg" initialUnit="#deg" '
                        'finalAddend="0.5729577951308232087679815481"/>')
BAD_DEGC = ('<Float64ConversionFrom xml:id="bad_degC" initialUnit="#NISTu5" '
            'finalAddend="-273.16" exact="true"/>')
SPECIAL_CONVERSION = ('<SpecialConversionFrom xml:id="sp_from_x" initialUnit="#x" '
                      'conversionURL="https://example.com/convert"/>')
WSDL_CONVERSION = ('<WSDLConversionFrom xml:id="wsdl_from_x" initialUnit="#x" '
                   'wsdlURL="https://example.com/convert?wsdl"/>')
DANGLING = '<Float64ConversionFrom xml:id="dangling" initialUnit="#nowhere"/>'


def exact_ratio(value):
    fraction = Fraction(value)
    return f"{fraction.numerator}/{fraction.denominator}"


def matches_pattern(detail, pattern):
    rest = detail
    for part in pattern.replace("\\*", "*").split(".*"):
        if not part:
            continue
        index = rest.find(part)
        if index < 0:
            return False
        rest = rest[index + len(part):]
    return True


class CallerDefinitionConversionTests(unittest.TestCase):
    """definitions on convert replace the named unit's canonical factor and offset."""

    def assert_magnitude(self, result, expected):
        self.assertEqual(exact_ratio(result["magnitude"]), exact_ratio(expected))

    def test_convert_accepts_definitions_as_mapping_or_wire_list(self):
        from_mapping = unitsml.convert("20", "degC", "K", definitions={"K": K_FROM_DEGC})
        from_list = unitsml.convert("20", "degC", "K",
                                    definitions=[{"key": "K", "xml": K_FROM_DEGC}])
        direct = unitsml.evaluate({
            "op": "convert",
            "left": {"value": "20", "expression": "degC"},
            "right": {"expression": "K"},
            "definitions": [{"key": "K", "xml": K_FROM_DEGC}],
        })
        self.assertEqual(from_mapping, direct)
        self.assertEqual(from_list, direct)
        self.assert_magnitude(from_mapping, "293.15")

    def test_affine_definition_scales_through_multiplicand_and_divisor(self):
        for value, expected in (("20", "68"), ("100", "212")):
            with self.subTest(value=value):
                result = unitsml.convert(value, "degC", "degF",
                                         definitions={"degF": DEGF_FROM_K})
                self.assert_magnitude(result, expected)

    def test_difference_conversion_carries_definitions(self):
        difference = unitsml.evaluate({
            "op": "subtract",
            "left": {"value": "20", "expression": "degC"},
            "right": {"value": "15", "expression": "degC"},
        })
        self.assertEqual(difference["scale"], "difference")
        result = unitsml.evaluate({
            "op": "convert",
            "left": {"value": difference["magnitude"], "terms": difference["terms"],
                     "difference": difference["scale"] == "difference"},
            "right": {"expression": "K"},
            "definitions": [{"key": "K", "xml": K_FROM_DEGC}],
        })
        self.assertEqual(result["scale"], "difference")
        self.assert_magnitude(result, "5")

    def test_document_units_is_forwarded(self):
        without = unitsml.convert("20", "degC", "K", definitions={"K": K_FROM_DEGC})
        with_units = unitsml.convert("20", "degC", "K", definitions={"K": K_FROM_DEGC},
                                     document_units={"UAA033": "kelvin"})
        self.assertEqual(without, with_units)
        self.assertEqual(unitsml.evaluate({
            "op": "convert",
            "left": {"value": "20", "expression": "degC"},
            "right": {"expression": "K"},
            "definitions": [{"key": "K", "xml": K_FROM_DEGC}],
            "document_units": {"UAA033": "kelvin"},
        }), without)

    def test_definitions_validate_their_python_shape(self):
        for bad in (3, "K", {"K": 1}, [{"key": "K"}], [{"key": 1, "xml": K_FROM_DEGC}], [3]):
            with self.subTest(definitions=bad):
                with self.assertRaises(TypeError):
                    unitsml.convert("20", "degC", "K", definitions=bad)
        for bad in ("kelvin", ["kelvin"], {1: "kelvin"}):
            with self.subTest(document_units=bad):
                with self.assertRaises(TypeError):
                    unitsml.convert("20", "degC", "K", document_units=bad)


class DefinitionEvaluationTests(unittest.TestCase):
    """The definition wire operation evaluates conversion elements."""

    def test_forward_and_inverse_with_document_units(self):
        metadata = unitsml.evaluate({
            "op": "definition",
            "xml": DEGC_FROM_K,
            "document_units": {"UAA033": "kelvin"},
        })
        self.assertEqual(metadata["kind"], "Float64ConversionFrom")
        self.assertEqual(metadata["id"], "degC_from_K")
        self.assertEqual(metadata["initial_unit"], "#UAA033")
        self.assertTrue(metadata["exact"])
        self.assertEqual(metadata["lexical"], {
            "initial_addend": "0",
            "multiplicand": "1",
            "divisor": "1",
            "final_addend": "273.15",
        })
        for direction, value, expected in (
            ("forward", "0", "273.15"),
            ("forward", "100", "373.15"),
            ("inverse", "273.15", "0"),
            ("inverse", "373.15", "100"),
        ):
            with self.subTest(direction=direction, value=value):
                applied = unitsml.evaluate({
                    "op": "definition",
                    "xml": DEGC_FROM_K,
                    "document_units": {"UAA033": "kelvin"},
                    "direction": direction,
                    "input": value,
                })
                self.assertEqual(exact_ratio(applied["value"]), exact_ratio(expected))

    def test_register_initial_unit_needs_no_document_units(self):
        applied = unitsml.evaluate({
            "op": "definition",
            "xml": PERCENT_FROM_ONE,
            "direction": "forward",
            "input": "1",
        })
        self.assertEqual(exact_ratio(applied["value"]), "1/100")
        inverse = unitsml.evaluate({
            "op": "definition",
            "xml": PERCENT_FROM_ONE,
            "direction": "inverse",
            "input": "0.01",
        })
        self.assertEqual(exact_ratio(inverse["value"]), "1/1")

    def test_lexical_decimal_and_exactness_are_preserved(self):
        metadata = unitsml.evaluate({"op": "definition", "xml": NON_EXACT_DEFINITION})
        self.assertFalse(metadata["exact"])
        self.assertEqual(metadata["lexical"]["final_addend"],
                         "0.5729577951308232087679815481")

    def test_initial_unit_resolution_prefers_document_units(self):
        local = unitsml.evaluate({
            "op": "resolve_initial_unit",
            "xml": DEGC_FROM_K,
            "document_units": {"UAA033": "kelvin"},
        })
        self.assertEqual(local, {"source": "document", "document_unit": "kelvin"})
        fallback = unitsml.evaluate({
            "op": "resolve_initial_unit",
            "xml": '<Float64ConversionFrom xml:id="d" initialUnit="#NISTu23" finalAddend="273.15"/>',
        })
        self.assertEqual(fallback["source"], "register")
        self.assertIn("NISTu23", fallback["identifiers"])
        uri = unitsml.evaluate({
            "op": "resolve_initial_unit",
            "xml": ('<Float64ConversionFrom xml:id="d" '
                    'initialUnit="http://si-digital-framework.org/SI/units/degreeCelsius" '
                    'finalAddend="273.15"/>'),
        })
        self.assertEqual(uri["source"], "register")
        self.assertIn("NISTu23", uri["identifiers"])


class DefinitionRefusalTests(unittest.TestCase):
    """Conversion-definition refusals are typed conversion_error refusals."""

    def assert_conversion_refusal(self, request, pattern):
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.evaluate(request)
        self.assertEqual(failure.exception.code, "conversion_error")
        self.assertEqual(failure.exception.outcome_class, "error")
        self.assertTrue(matches_pattern(failure.exception.detail, pattern),
                        f"{failure.exception.detail!r} does not match {pattern!r}")

    def test_affine_definition_at_power_refuses(self):
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.evaluate({
                "op": "canonical",
                "left": {"expression": "degF^2"},
                "definitions": [{"key": "degF", "xml": DEGF_FROM_K}],
            })
        self.assertEqual(failure.exception.code, "conversion_error")
        self.assertTrue(matches_pattern(failure.exception.detail, "affine unit raised to power"))

    def test_definition_disagreeing_with_canonical_data_refuses(self):
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.convert("20", "K", "degC", definitions={"degC": BAD_DEGC})
        self.assertEqual(failure.exception.code, "conversion_error")
        self.assertTrue(matches_pattern(failure.exception.detail, "disagrees with canonical data"))

    def test_unresolvable_initial_unit_refuses(self):
        self.assert_conversion_refusal(
            {"op": "resolve_initial_unit", "xml": DANGLING, "document_units": {}},
            'unresolvable initialUnit "#nowhere"')

    def test_non_executable_conversion_kinds_refuse(self):
        self.assert_conversion_refusal(
            {"op": "resolve_initial_unit", "xml": SPECIAL_CONVERSION},
            "SpecialConversionFrom .*not executable")
        self.assert_conversion_refusal(
            {"op": "resolve_initial_unit", "xml": WSDL_CONVERSION},
            "WSDLConversionFrom .*not executable")


if __name__ == "__main__":
    unittest.main()
