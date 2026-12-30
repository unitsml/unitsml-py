"""Equivalency, logarithmic and UCUM conversions through the installed wheel."""

import json
import unittest

import unitsml


def exact_ratio(text):
    return text if "/" in text else text + "/1"


def terms(*units):
    return [{"unit": unit} for unit in units]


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


class EquivalencyConversionTests(unittest.TestCase):
    """Cross-dimension conversions through the convert equivalence option."""

    def assert_magnitude(self, result, expected):
        self.assertEqual(exact_ratio(result["magnitude"]), exact_ratio(expected))
        self.assertEqual(result["scale"], "ratio")

    def test_spectral_relations(self):
        cases = [
            ("500", "nm", "THz", "149896229/250000"),
            ("500", "nm", "J", "19864458571489287/50000000000000000000000000000000000"),
            ("500", "nm", "cm^-1", "20000"),
            ("1", "J", "cm^-1", "1000000000000000000000000000000000000000/19864458571489287"),
            ("1", "cm^-1", "GHz", "149896229/5000000"),
            ("1", "GHz", "J", "132521403/200000000000000000000000000000000"),
        ]
        for value, source, target, expected in cases:
            with self.subTest(source=source, target=target):
                self.assert_magnitude(
                    unitsml.convert(value, source, target, equivalence="spectral"), expected)

    def test_mass_energy_relations(self):
        self.assert_magnitude(
            unitsml.convert("1", "kg", "J", equivalence="mass_energy"), "89875517873681764")
        self.assert_magnitude(
            unitsml.convert("1", "J", "kg", equivalence="mass_energy"), "1/89875517873681764")

    def test_temperature_energy_relations(self):
        self.assert_magnitude(
            unitsml.convert("1", "K", "J", equivalence="temperature_energy"),
            "1380649/100000000000000000000000000000")
        # 20 degC is 293.15 K through the Celsius offset; the energy follows kB.
        self.assert_magnitude(
            unitsml.convert("20", "degC", "J", equivalence="temperature_energy"),
            "8094745087/2000000000000000000000000000000")
        self.assert_magnitude(
            unitsml.convert("1", "J", "K", equivalence="temperature_energy"),
            "100000000000000000000000000000/1380649")

    def test_equivalence_is_ignored_when_dimensions_match(self):
        self.assert_magnitude(
            unitsml.convert("500", "nm", "nm", equivalence="spectral"), "500")
        self.assert_magnitude(
            unitsml.convert("1", "km", "m", equivalence="mass_energy"), "1000")

    def test_evaluate_accepts_equivalence_on_structural_requests(self):
        result = unitsml.evaluate({
            "op": "convert",
            "left": {"value": "500", "expression": "nm"},
            "right": {"expression": "THz"},
            "equivalence": "spectral",
        })
        self.assert_magnitude(result, "149896229/250000")
        self.assertEqual(result, unitsml.convert("500", "nm", "THz", equivalence="spectral"))
        self.assertEqual(result, unitsml.convert("500", "nm", "THz", "spectral"))

    def test_equivalence_requires_a_string_when_given(self):
        for bad in (3, b"spectral", True, ["spectral"]):
            with self.subTest(equivalence=bad):
                with self.assertRaises(TypeError):
                    unitsml.convert("1", "nm", "THz", equivalence=bad)
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.evaluate({
                "op": "convert",
                "left": {"value": "1", "expression": "nm"},
                "right": {"expression": "THz"},
                "equivalence": 3,
            })
        self.assertEqual(failure.exception.code, "invalid_request")

    def test_conversion_needs_the_equivalence_to_cross_dimensions(self):
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.convert("500", "nm", "THz")
        self.assertEqual(failure.exception.code, "dimension_mismatch")

    def test_refusals_are_typed(self):
        cases = [
            ("unknown_equivalence", ("1", "m", "s", "thermal"), "unknown equivalence"),
            ("equivalence_mismatch", ("1", "kg", "J", "spectral"),
             "spectral equivalence does not relate mass and energy"),
            ("unclassifiable_dimension", ("1", "m/s", "J", "mass_energy"),
             "equivalence cannot classify the dimensions"),
        ]
        for code, (value, source, target, equivalence), detail in cases:
            with self.subTest(code=code):
                with self.assertRaises(unitsml.EvaluationError) as failure:
                    unitsml.convert(value, source, target, equivalence=equivalence)
                self.assertEqual(failure.exception.code, code)
                self.assertIn(detail, failure.exception.detail)

    def test_differences_are_refused(self):
        difference = unitsml.evaluate({
            "op": "subtract",
            "left": {"value": "25", "expression": "degC"},
            "right": {"value": "20", "expression": "degC"},
        })
        self.assertEqual(difference["scale"], "difference")
        request = {
            "op": "convert",
            "left": {"value": difference["magnitude"], "terms": difference["terms"],
                     "difference": difference["scale"] == "difference"},
            "right": {"expression": "J"},
            "equivalence": "temperature_energy",
        }
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.evaluate(request)
        self.assertEqual(failure.exception.code, "equivalence_difference")
        self.assertIn("applies to absolute quantities, not differences", failure.exception.detail)


class LogarithmicConversionTests(unittest.TestCase):
    """Logarithmic level units convert through the same convert/evaluate path."""

    def assert_magnitude(self, result, expected):
        self.assertEqual(exact_ratio(result["magnitude"]), exact_ratio(expected))
        self.assertEqual(result["scale"], "ratio")

    def test_power_level_converts_to_and_from_its_reference_unit(self):
        result = unitsml.convert("30", "dBm", "W")
        self.assert_magnitude(result, "1")
        self.assertEqual(result["dimension_id"], "NISTd16")
        self.assertEqual(result["dimensions"], {"Length": "2", "Mass": "1", "Time": "-3"})
        self.assertEqual(result["terms"], [{"unit": "NISTu14", "prefix": None, "power": "1"}])
        self.assert_magnitude(unitsml.convert("0", "dBm", "W"), "1/1000")
        self.assert_magnitude(unitsml.convert("1", "W", "dBm"), "30")
        self.assert_magnitude(unitsml.convert("1000", "mW", "dBm"), "30")
        self.assert_magnitude(unitsml.convert("30", "dBm", "mW"), "1000")
        # Negative exponents are whole powers: -10 dBm is 1/10000 W.
        self.assert_magnitude(unitsml.convert("-10", "dBm", "W"), "1/10000")

    def test_level_units_carry_the_reference_dimension(self):
        dbm = unitsml.evaluate({"op": "resolve", "left": {"value": "30", "expression": "dBm"}})
        self.assertEqual(dbm["dimension_id"], "NISTd16")
        self.assertEqual(dbm["scale"], "ratio")
        self.assertEqual(dbm["dimensions"], {"Length": "2", "Mass": "1", "Time": "-3"})
        self.assertEqual(dbm["terms"], [{"unit": "NISTu381", "prefix": None, "power": "1"}])
        db = unitsml.evaluate({"op": "resolve", "left": {"value": "30", "expression": "dB"}})
        self.assertEqual(db["dimensions"], {})
        self.assertIsNone(db["dimension_id"])

    def test_dimensionless_levels_convert_through_ratio_units(self):
        self.assert_magnitude(unitsml.convert("10", "dB", "m/m"), "10")
        self.assert_magnitude(unitsml.convert("10", "dB", "bel_B"), "1")
        self.assert_magnitude(unitsml.convert("0", "Np", "m/m"), "1")
        self.assert_magnitude(unitsml.convert("0", "mNp", "m/m"), "1")
        self.assert_magnitude(unitsml.evaluate({
            "op": "convert",
            "left": {"value": "10",
                     "terms": [{"unit": "m", "power": "1"}, {"unit": "m", "power": "-1"}]},
            "right": {"terms": terms("dB")}}), "10")
        self.assert_magnitude(unitsml.evaluate({
            "op": "convert", "left": {"value": "1", "terms": [{"unit": "bel_B"}]},
            "right": {"terms": [{"unit": "m", "power": "1"}, {"unit": "m", "power": "-1"}]}}),
            "10")

    def test_level_prefix_scales_the_level_value(self):
        ratio = [{"unit": "m", "power": "1"}, {"unit": "m", "power": "-1"}]
        self.assert_magnitude(unitsml.evaluate({
            "op": "convert", "left": {"value": "10000", "terms": [{"unit": "dB", "prefix": "m"}]},
            "right": {"terms": ratio}}), "10")
        self.assert_magnitude(unitsml.evaluate({
            "op": "convert", "left": {"value": "10", "terms": ratio},
            "right": {"terms": [{"unit": "dB", "prefix": "m"}]}}), "10000")
        self.assert_magnitude(unitsml.evaluate({
            "op": "convert", "left": {"value": "0", "terms": [{"unit": "Np"}]},
            "right": {"terms": [{"unit": "Np", "prefix": "m"}]}}), "0")

    def test_level_to_level_and_field_levels(self):
        self.assert_magnitude(unitsml.evaluate({
            "op": "convert", "left": {"value": "0", "terms": terms("dBW")},
            "right": {"terms": terms("dBm")}}), "30")
        self.assert_magnitude(unitsml.evaluate({
            "op": "convert", "left": {"value": "30", "terms": terms("dBm")},
            "right": {"terms": terms("dBW")}}), "0")
        cases = [
            ("20", "dBV", "V", "10"),
            ("0", "dBV", "V", "1"),
            ("20", "dBuV", "V", "1/100000"),
            ("0", "dBuV", "V", "1/1000000"),
            ("1", "V", "dBV", "0"),
            ("1", "V", "dBuV", "120"),
        ]
        for value, source, target, expected in cases:
            with self.subTest(source=source, target=target):
                self.assert_magnitude(unitsml.evaluate({
                    "op": "convert", "left": {"value": value, "terms": terms(source)},
                    "right": {"terms": terms(target)}}), expected)

    def test_decibel_level_symbols_parse_as_expressions(self):
        self.assert_magnitude(unitsml.convert("0", "dBW", "W"), "1")
        self.assert_magnitude(unitsml.convert("30", "dBm", "dBW"), "0")
        self.assert_magnitude(unitsml.convert("20", "dBV", "V"), "10")
        self.assert_magnitude(unitsml.convert("0", "dBuV", "V"), "1/1000000")

    def test_inexact_conversions_and_dimension_mismatches_refuse(self):
        for request in (
            ("3", "dBm", "W"),
            ("2", "W", "dBm"),
            ("1", "Np", "m/m"),
            ("1000", "mNp", "m/m"),
        ):
            with self.subTest(request=request):
                with self.assertRaises(unitsml.EvaluationError) as failure:
                    unitsml.convert(*request)
                self.assertEqual(failure.exception.code, "inexact_power")
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.convert("30", "dBm", "dB")
        self.assertEqual(failure.exception.code, "dimension_mismatch")

    def test_logarithm_of_a_non_positive_ratio_refuses(self):
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.convert("-1", "W", "dBm")
        self.assertEqual(failure.exception.code, "conversion_error")
        self.assertEqual(failure.exception.detail,
                         "the logarithm of -1000 is not defined")


TO_UCUM_CASES = [
    ("kg*m/s^2", "kg.m.s-2"),
    ("km/h", "km.h-1"),
    ("(m/s)*kg", "m.s-1.kg"),
    ("MHz", "MHz"),
    ("um", "um"),
    ("degC", "Cel"),
    ("degK", "K"),
    ("m^2", "m2"),
    ("m^2/s", "m2.s-1"),
    ("eV", "eV"),
    ("rad", "rad"),
    ("mN", "mN"),
    ("g/cm^3", "g.cm-3"),
    ("h", "h"),
]

FROM_UCUM_CASES = [
    ("kg.m.s-2", "kg*m*s^-2", True),
    ("km/h", "km*h^-1", False),
    ("kg.m/s2", "kg*m*s^-2", False),
    ("MHz", "MHz", True),
    ("Cel", "degC", True),
    ("[degF]", "degF", True),
    ("m2", "m^2", True),
    ("[degF]2", "degF^2", True),
    ("min", "min", True),
    ("cd", "cd", True),
    ("dam", "dam", True),
]

UCUM_ERROR_CASES = [
    ("to", "sqrt(Hz)", "Cannot express Sqrt"),
    ("to", "m^(1/2)", "exponents are integers"),
    ("to", "rem", 'No UCUM code for the unit "rem"'),
    ("from", "bogus", 'Unknown UCUM unit "bogus"'),
    ("from", "10*3.m", 'Unknown UCUM unit "10\\*"'),
    ("from", "[degF", "Unterminated UCUM atom"),
    ("from", "", "Empty UCUM code"),
]


class UcumTests(unittest.TestCase):
    """UCUM encoding and decoding through to_ucum/from_ucum."""

    def test_to_ucum_composes_products_of_unit_powers(self):
        for expression, code in TO_UCUM_CASES:
            with self.subTest(expression=expression):
                self.assertEqual(unitsml.to_ucum(expression), code)

    def test_from_ucum_reads_codes_into_unitsdb_terms(self):
        for code, identity, _ in FROM_UCUM_CASES:
            with self.subTest(code=code):
                decoded = unitsml.from_ucum(code)
                self.assertIsInstance(decoded, dict)
                identified = unitsml.evaluate({
                    "op": "identify",
                    "left": {"value": "1", "expression": identity},
                })
                self.assertEqual(decoded["terms"], identified["terms"])

    def test_to_ucum_and_from_ucum_round_trip(self):
        for expression, code in TO_UCUM_CASES:
            with self.subTest(expression=expression):
                self.assertEqual(unitsml.from_ucum(code)["terms"],
                                 unitsml.evaluate({
                                     "op": "identify",
                                     "left": {"value": "1", "expression": expression},
                                 })["terms"])
        for code, _, round_trip in FROM_UCUM_CASES:
            if not round_trip:
                continue
            with self.subTest(code=code):
                self.assertEqual(unitsml.evaluate({
                    "op": "to_ucum", "left": {"terms": unitsml.from_ucum(code)["terms"]},
                }), code)

    def test_ucum_refusals_raise_ucum_error(self):
        for direction, argument, pattern in UCUM_ERROR_CASES:
            with self.subTest(direction=direction, argument=argument):
                call = unitsml.to_ucum if direction == "to" else unitsml.from_ucum
                with self.assertRaises(unitsml.UcumError) as failure:
                    call(argument)
                self.assertIsInstance(failure.exception, unitsml.EvaluationError)
                self.assertIsInstance(failure.exception, unitsml.UnitsMLError)
                self.assertEqual(failure.exception.outcome_class, "error")
                self.assertEqual(failure.exception.code, "ucum_error")
                self.assertTrue(matches_pattern(failure.exception.detail, pattern),
                                f"{failure.exception.detail!r} does not match {pattern!r}")

    def test_direct_evaluate_and_wire_report_ucum_refusals(self):
        with self.assertRaises(unitsml.UcumError) as failure:
            unitsml.evaluate({"op": "to_ucum", "left": {"expression": "rem"}})
        self.assertEqual(failure.exception.code, "ucum_error")
        with self.assertRaises(unitsml.UcumError):
            unitsml.evaluate({"op": "from_ucum", "code": "bogus"})
        reply = unitsml.evaluate_wire(json.dumps({"op": "from_ucum", "code": "bogus"}))
        self.assertEqual(reply["class"], "error")
        self.assertEqual(reply["error"]["code"], "ucum_error")
        malformed = unitsml.evaluate_wire(json.dumps({"op": "from_ucum"}))
        self.assertEqual(malformed["error"]["code"], "invalid_request")
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.evaluate({"op": "from_ucum"})
        self.assertEqual(failure.exception.code, "invalid_request")

    def test_ucum_helpers_require_text(self):
        for bad in (1, b"MHz", None, ["MHz"]):
            with self.subTest(value=bad):
                with self.assertRaises(TypeError):
                    unitsml.to_ucum(bad)
                with self.assertRaises(TypeError):
                    unitsml.from_ucum(bad)


if __name__ == "__main__":
    unittest.main()
