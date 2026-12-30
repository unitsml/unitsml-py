"""The seven formula renderers through the installed wheel."""

import unittest

import asciiunits
import unitsml

M_XML = ('<Unit xmlns="https://schema.unitsml.org/unitsml/1.0" dimensionURL="#NISTd1" xml:id="U_NISTu1">\n'
         '  <UnitSystem name="SI" type="SI_base" xml:lang="en"/>\n'
         '  <UnitName xml:lang="en">metre</UnitName>\n'
         '  <UnitSymbol type="HTML">m</UnitSymbol>\n'
         '  <UnitSymbol type="MathMl">\n'
         '<math xmlns="http://www.w3.org/1998/Math/MathML" display="block">\n'
         '  <mi mathvariant="normal">m</mi>\n'
         '</math>\n'
         '  </UnitSymbol>\n'
         '\n'
         '</Unit>\n'
         '\n'
         '<Dimension xmlns="https://schema.unitsml.org/unitsml/1.0" xml:id="NISTd1">\n'
         '  <Length symbol="L" powerNumerator="1"/>\n'
         '</Dimension>')
M_MATHML = ('<math xmlns="http://www.w3.org/1998/Math/MathML" display="block">\n'
            '  <mi mathvariant="normal">m</mi>\n'
            '</math>')
KG_XML = ('<Unit xmlns="https://schema.unitsml.org/unitsml/1.0" dimensionURL="#NISTd2" xml:id="U_NISTu2">\n'
          '  <UnitSystem name="SI" type="SI_base" xml:lang="en"/>\n'
          '  <UnitName xml:lang="en">kilogram</UnitName>\n'
          '  <UnitSymbol type="HTML">kg</UnitSymbol>\n'
          '  <UnitSymbol type="MathMl">\n'
          '<math xmlns="http://www.w3.org/1998/Math/MathML" display="block">\n'
          '  <mi mathvariant="normal">kg</mi>\n'
          '</math>\n'
          '  </UnitSymbol>\n'
          '  <RootUnits>\n'
          '    <EnumeratedRootUnit unit="gram" prefix="k"/>\n'
          '  </RootUnits>\n'
          '</Unit>\n'
          '\n'
          '<Prefix xmlns:xml="http://www.w3.org/XML/1998/namespace" '
          'xmlns="https://schema.unitsml.org/unitsml/1.0" prefixBase="10" prefixPower="3" '
          'xml:id="NISTp10_3">\n'
          '  <PrefixName xml:lang="en">kilo</PrefixName>\n'
          '  <PrefixSymbol type="ASCII">k</PrefixSymbol>\n'
          '  <PrefixSymbol type="unicode">k</PrefixSymbol>\n'
          '  <PrefixSymbol type="LaTeX">k</PrefixSymbol>\n'
          '  <PrefixSymbol type="HTML">k</PrefixSymbol>\n'
          '</Prefix>\n'
          '\n'
          '<Dimension xmlns="https://schema.unitsml.org/unitsml/1.0" xml:id="NISTd2">\n'
          '  <Mass symbol="M" powerNumerator="1"/>\n'
          '</Dimension>\n'
          '\n'
          '<Quantity xmlns:xml="http://www.w3.org/XML/1998/namespace" '
          'xmlns="https://schema.unitsml.org/unitsml/1.0" xml:id="NISTq2" quantityType="base" '
          'dimensionURL="#NISTd2">\n'
          '  <QuantityName xml:lang="en">mass</QuantityName>\n'
          '</Quantity>')

FORMATS = ("norm_text", "xml", "latex", "asciimath", "html", "unicode", "mathml")


class RendererTests(unittest.TestCase):
    """Each typed renderer returns the native rendered string."""

    def test_simple_unit_renders_every_format(self):
        self.assertEqual(unitsml.to_norm_text("unitsml(m)"), "m")
        self.assertEqual(unitsml.to_xml("unitsml(m)"), M_XML)
        self.assertEqual(unitsml.to_latex("unitsml(m)"), "\\ensuremath{\\mathrm{m}}")
        self.assertEqual(unitsml.to_asciimath("unitsml(m)"), "m")
        self.assertEqual(unitsml.to_html("unitsml(m)"), "m")
        self.assertEqual(unitsml.to_unicode("unitsml(m)"), "m")
        self.assertEqual(unitsml.to_mathml("unitsml(m)"), M_MATHML)

    def test_generic_render_matches_the_typed_helpers(self):
        helpers = {
            "norm_text": unitsml.to_norm_text,
            "xml": unitsml.to_xml,
            "latex": unitsml.to_latex,
            "asciimath": unitsml.to_asciimath,
            "html": unitsml.to_html,
            "unicode": unitsml.to_unicode,
            "mathml": unitsml.to_mathml,
        }
        self.assertEqual(set(helpers), set(FORMATS))
        for fmt in FORMATS:
            with self.subTest(format=fmt):
                self.assertEqual(unitsml.render("unitsml(m)", fmt), helpers[fmt]("unitsml(m)"))

    def test_expression_without_wrapper_renders(self):
        self.assertEqual(unitsml.to_latex("m"), "\\ensuremath{\\mathrm{m}}")
        self.assertEqual(unitsml.to_mathml("m"), M_MATHML)

    def test_evaluate_render_operation_uses_the_wire_contract(self):
        result = unitsml.evaluate({
            "op": "render",
            "format": "latex",
            "left": {"model": asciiunits.parse("m"), "text": "m"},
        })
        self.assertEqual(result, "\\ensuremath{\\mathrm{m}}")

    def test_inline_extras_are_split_from_the_expression_text(self):
        self.assertEqual(unitsml.to_norm_text("unitsml(Hz^10*darcy^100, multiplier: xx)"),
                         "Hz^10*darcy^100")
        self.assertEqual(unitsml.to_latex("unitsml(Hz^10*darcy^100, multiplier: xx)"),
                         "\\ensuremath{\\mathrm{Hz}}^10xx\\ensuremath{\\mathrm{d}}^100")
        self.assertEqual(unitsml.to_asciimath("unitsml(Hz^10*darcy^100, multiplier: xx)"),
                         "Hz^10xxd^100")
        self.assertEqual(unitsml.to_unicode("unitsml(Hz^10*darcy^100, multiplier: xx)"),
                         "Hz^10xxd^100")
        self.assertEqual(unitsml.to_html("unitsml(Hz^10*darcy^100, multiplier: xx)"),
                         "Hz<sup>10</sup>xxd<sup>100</sup>")
        # symbol is accepted and carried without affecting the formula text.
        self.assertEqual(
            unitsml.to_norm_text("unitsml(cd*sr*m^(-2),symbol:cd cdot sr cdot m^(-2))"),
            "cd*sr*m^(-2)")
        self.assertEqual(unitsml.to_unicode("unitsml(um, name: micro meter)"), "\u03bcm")

    def test_value_extra_prefixes_the_quantity_per_the_spacing_law(self):
        self.assertEqual(unitsml.to_unicode("unitsml(m, value: 10.5)"), "10.5 m")
        self.assertEqual(unitsml.to_asciimath("unitsml(m, value: 10.5)"), "10.5 m")
        self.assertEqual(unitsml.to_html("unitsml(m, value: 10.5)"), "10.5&#xa0;m")
        self.assertEqual(unitsml.to_latex("unitsml(m, value: 10.5)"),
                         "10.5 \\ensuremath{\\mathrm{m}}")
        self.assertEqual(unitsml.to_unicode("unitsml(deg, value: 30)"), "30\u00ba")
        self.assertEqual(unitsml.to_asciimath("unitsml(deg, value: 30)"), "30deg")
        self.assertEqual(unitsml.to_unicode("unitsml(m/s^2, value: 9.80665)"), "9.80665 m/s^-2")
        self.assertEqual(unitsml.to_latex("unitsml(m/s^2, value: 9.80665)"),
                         "9.80665 \\ensuremath{\\mathrm{m}}\\cdot \\ensuremath{\\mathrm{s}}^-2")

    def test_name_extra_sets_the_xml_unit_name(self):
        self.assertEqual(unitsml.to_xml("unitsml(kg, name: custom kilogram)"),
                         KG_XML.replace("kilogram", "custom kilogram"))
        self.assertEqual(unitsml.to_xml("kg", extras={"name": "custom kilogram"}),
                         unitsml.to_xml("unitsml(kg, name: custom kilogram)"))

    def test_caller_extras_override_inline_extras(self):
        self.assertEqual(unitsml.to_unicode("m", extras={"value": "10.5"}), "10.5 m")
        self.assertEqual(
            unitsml.to_unicode("unitsml(m, value: 10.5)", extras={"value": "20"}),
            "20 m")

    def test_caller_options_override_extras_and_parenthesis_rendering(self):
        self.assertEqual(
            unitsml.to_unicode("unitsml(m, value: 10.5)", options={"value": "20"}),
            "20 m")
        self.assertEqual(
            unitsml.to_latex("unitsml(Hz*darcy)", options={"multiplier": "xx"}),
            "\\ensuremath{\\mathrm{Hz}}xx\\ensuremath{\\mathrm{d}}")
        self.assertEqual(
            unitsml.to_latex("unitsml(((Hz)))", options={"explicit_parenthesis": False}),
            "\\ensuremath{\\mathrm{Hz}}")
        self.assertEqual(
            unitsml.to_latex("unitsml(((Hz)))"), "(\\ensuremath{\\mathrm{Hz}})")

    def test_unicode_minus_sign_normalizes_before_parsing(self):
        self.assertEqual(unitsml.to_norm_text("unitsml(m^\u22122)"), "m^-2")
        self.assertEqual(unitsml.to_unicode("unitsml(m^\u22122)"), "m^-2")
        self.assertEqual(
            unitsml.to_unicode("unitsml(m^\u22122)"),
            unitsml.to_unicode("unitsml(m^-2)"))

    def test_renderers_validate_python_arguments(self):
        for bad in (1, b"m", None, ["m"]):
            with self.subTest(expression=bad):
                with self.assertRaises(TypeError):
                    unitsml.to_latex(bad)
                with self.assertRaises(TypeError):
                    unitsml.render("m", bad)
        for bad in ("name", [("name", "x")]):
            with self.subTest(extras=bad):
                with self.assertRaises(TypeError):
                    unitsml.to_xml("m", extras=bad)
                with self.assertRaises(TypeError):
                    unitsml.to_xml("m", options=bad)
        with self.assertRaises(TypeError):
            unitsml.to_xml("m", extras={"name": 3})
        with self.assertRaises(TypeError):
            unitsml.to_latex("m", options={"explicit_parenthesis": "no"})
        with self.assertRaises(TypeError):
            unitsml.to_latex("m", options={"multiplier": 3})

    def test_unknown_format_and_malformed_model_are_invalid_request(self):
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.render("m", "pdf")
        self.assertEqual(failure.exception.code, "invalid_request")
        self.assertNotIsInstance(failure.exception, unitsml.RenderError)
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.evaluate({
                "op": "render",
                "format": "latex",
                "left": {"model": {"nonsense": True}},
            })
        self.assertEqual(failure.exception.code, "invalid_request")
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.to_xml("m", extras={"bogus": "x"})
        self.assertEqual(failure.exception.code, "invalid_request")
        with self.assertRaises(unitsml.EvaluationError) as failure:
            unitsml.to_latex("m", options={"bogus": "x"})
        self.assertEqual(failure.exception.code, "invalid_request")

    def test_render_error_maps_native_render_error_refusals(self):
        # The pinned UnitsDB data produces no native render_error today; the
        # reply mapping is exercised with the envelope shape evaluate_wire
        # returns for a RenderError::Data or RenderError::Mathml refusal.
        reply = {
            "abi_version": 1,
            "class": "error",
            "error": {"code": "render_error", "detail": "missing render data"},
        }
        with self.assertRaises(unitsml.RenderError) as failure:
            unitsml._raise_refusal(reply)
        self.assertIsInstance(failure.exception, unitsml.EvaluationError)
        self.assertIsInstance(failure.exception, unitsml.UnitsMLError)
        self.assertEqual(failure.exception.outcome_class, "error")
        self.assertEqual(failure.exception.code, "render_error")
        self.assertEqual(failure.exception.detail, "missing render data")


if __name__ == "__main__":
    unittest.main()
