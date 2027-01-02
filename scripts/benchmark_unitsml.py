"""Reproducible unitsml-py benchmark (unitsml-py#32).

Measures cold start (interpreter, ``import unitsml``, the first parse, the
first convert, and the localization corpus load), throughput over a fixed
10-operation corpus per row, and memory footprint (current and peak RSS).
One round is one pass over a row's corpus, so the default 1000 rounds is
10_000 operations per row.  Every run prints the versions and the hardware it
measured with; compare numbers within one environment only.

    python scripts/benchmark_unitsml.py [rounds]

The localization rows need the unitsdb-locale conformance corpus: pass
``--locale-corpus PATH`` or set ``UNITSDB_LOCALE_CORPUS``.  Without it the
localization rows are skipped.  Renderer rows cover LaTeX, UnitsML XML,
MathML, AsciiMath, HTML and Unicode over the parse corpus.

The script uses only the standard library and the installed wheel.  The
``benchmarks`` workflow runs it nightly (informational, never a gate) and
writes the output to the job summary; README.md documents the commands and
the published record.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import importlib.metadata
import importlib.resources
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

try:
    import resource
except ImportError:  # Windows has no resource module
    resource = None

# Fixed 10-operation corpora.  Deterministic inputs only; every run measures
# the same operations.
PARSE_CORPUS = (
    "m", "kg*m/s^2", "degC", "mol/(m^2*s)", "km/h",
    "nm", "THz", "J", "K", "degK",
)
CONVERSIONS = (
    ("42", "km/h", "m/s"),
    ("42", "nm", "m"),
    ("42", "THz", "Hz"),
    ("42", "J", "N*m"),
    ("42", "kg", "g"),
    ("42", "K", "degC"),
    ("42", "degC", "K"),
    ("42", "m/s", "km/h"),
    ("42", "cm^-1", "m^-1"),
    ("42", "GHz", "Hz"),
)
EQUIVALENCES = (
    ("42", "nm", "THz", "spectral"),
    ("42", "nm", "J", "spectral"),
    ("42", "cm^-1", "GHz", "spectral"),
    ("42", "THz", "J", "spectral"),
    ("42", "kg", "J", "mass_energy"),
    ("42", "J", "kg", "mass_energy"),
    ("42", "K", "J", "temperature_energy"),
    ("42", "degC", "J", "temperature_energy"),
    ("42", "J", "K", "temperature_energy"),
    ("42", "m", "m", "spectral"),
)
LOGARITHMIC = (
    ("30", "dBm", "W"),
    ("0", "dBm", "W"),
    ("1", "W", "dBm"),
    ("1000", "mW", "dBm"),
    ("30", "dBm", "mW"),
    ("-10", "dBm", "W"),
    ("10", "dB", "m/m"),
    ("10", "dB", "bel_B"),
    ("0", "Np", "m/m"),
    ("0", "mNp", "m/m"),
)

RATIO_TERMS = [{"unit": "m", "power": "1"}, {"unit": "m", "power": "-1"}]


def _convert_request(value, source_terms, target_terms):
    return {
        "op": "convert",
        "left": {"value": value, "terms": [dict(term) for term in source_terms]},
        "right": {"terms": [dict(term) for term in target_terms]},
    }


# Level units such as dBW, dBV and dBuV are sent as structural terms; the
# benchmark drives the wire ABI directly.
LOGARITHMIC_TERMS = (
    _convert_request("0", [{"unit": "dBW"}], [{"unit": "dBm"}]),
    _convert_request("30", [{"unit": "dBm"}], [{"unit": "dBW"}]),
    _convert_request("20", [{"unit": "dBV"}], [{"unit": "V"}]),
    _convert_request("1", [{"unit": "V"}], [{"unit": "dBV"}]),
    _convert_request("20", [{"unit": "dBuV"}], [{"unit": "V"}]),
    _convert_request("1", [{"unit": "V"}], [{"unit": "dBuV"}]),
    _convert_request("10", [{"unit": "dB"}], RATIO_TERMS),
    _convert_request("1", [{"unit": "bel_B"}], RATIO_TERMS),
    _convert_request("0", [{"unit": "Np"}], RATIO_TERMS),
    _convert_request("0", [{"unit": "Np", "prefix": "m"}], RATIO_TERMS),
)

TO_UCUM_CORPUS = (
    "kg*m/s^2", "km/h", "(m/s)*kg", "MHz", "um",
    "degC", "degK", "m^2", "m^2/s", "eV",
)
FROM_UCUM_CORPUS = (
    "kg.m.s-2", "km/h", "kg.m/s2", "MHz", "Cel",
    "[degF]", "m2", "[degF]2", "min", "cd",
)

# Terms use UnitsML identities (u:..., p:...) and UnitsDB identities
# (NISTu..., NISTp...); the localization adapter maps both to UnitsML.
LOCALIZED_NAMES = (
    ({"unit": "u:meter", "prefix": "p:kilo"}, "en", "long"),
    ({"unit": "NISTu1", "prefix": "NISTp10_3"}, "fr", "long"),
    ({"unit": "u:second"}, "ja", "long"),
    ({"unit": "u:liter", "prefix": "p:centi"}, "af", "narrow"),
    ({"unit": "u:meter", "power": 2}, "en", "long"),
    ({"unit": "u:kilogram"}, "ru", "long"),
    ({"unit": "u:joule"}, "zh", "long"),
    ({"unit": "u:newton"}, "ar", "long"),
    ({"unit": "u:hertz", "prefix": "p:mega"}, "de", "short"),
    ({"unit": "u:degree_Celsius"}, "en", "long"),
)
LOCALIZED_FORMATS = (
    ({"unit": "u:meter", "prefix": "p:kilo"}, "2", "other", "en", "long"),
    ({"unit": "NISTu1", "prefix": "NISTp10_3"}, "1", "one", "fr", "long"),
    ({"unit": "u:second"}, "5", "few", "ru", "long"),
    ({"unit": "u:liter", "prefix": "p:centi"}, "2", "other", "af", "narrow"),
    ({"unit": "u:kilogram"}, "3", "two", "ar", "long"),
    ({"unit": "u:hour"}, "5", "many", "ru", "long"),
    ({"unit": "u:newton"}, "2", "other", "ja", "long"),
    ({"unit": "u:hertz", "prefix": "p:mega"}, "10", "other", "de", "short"),
    ({"unit": "u:degree_Celsius"}, "1", "one", "en", "long"),
    ({"unit": "u:meter", "prefix": "p:kilo"}, "2", "other", "fr-CA", "long"),
)
LOCALIZED_EXPRESSIONS = (
    ([{"unit": "NISTu1", "prefix": "NISTp10_3", "power": "1"},
      {"unit": "NISTu3", "power": "-1"}], "30.2", "en", "long"),
    ([{"unit": "u:kilogram"}, {"unit": "u:meter", "power": "-2"}], "9.81", "fr", "long"),
    ([{"unit": "u:meter"}, {"unit": "u:second", "power": "-1"}], "5", "ru", "long"),
    ([{"unit": "u:meter"}, {"unit": "u:second", "power": "-1"}], "5", "ja", "long"),
    ([{"unit": "u:meter"}, {"unit": "u:second", "power": "-1"}], "5", "zh", "long"),
    ([{"unit": "u:meter"}, {"unit": "u:second", "power": "-1"}], "5", "ar", "long"),
    ([{"unit": "u:joule"}, {"unit": "u:mole", "power": "-1"},
      {"unit": "u:kelvin", "power": "-1"}], "8.314", "en", "long"),
    ([{"unit": "u:newton"}, {"unit": "u:meter", "power": "-2"}], "101325", "de", "short"),
    ([{"unit": "u:mole"}, {"unit": "u:liter", "power": "-1"}], "0.5", "en", "long"),
    ([{"unit": "u:watt"}, {"unit": "u:meter", "power": "-1"}], "4", "fr-CA", "long"),
)

# A cold-start probe prints its own peak RSS after the measured code.
RSS_PROBE_SUFFIX = (
    "; import resource, sys; raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss; "
    "print(round(raw / (1024 * 1024) if sys.platform == 'darwin' else raw / 1024, 1))"
)


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Run the reproducible unitsml-py benchmark.")
    parser.add_argument("rounds", nargs="?", type=int, default=1000,
                        help="passes over each row's corpus (default: 1000)")
    parser.add_argument("--locale-corpus", type=Path,
                        help="unitsdb-locale conformance index.json "
                             "(default: $UNITSDB_LOCALE_CORPUS)")
    parser.add_argument("--samples", type=int, default=5,
                        help="cold-start samples per probe (default: 5)")
    args = parser.parse_args(argv)
    if args.rounds < 1:
        parser.error("rounds must be at least 1")
    if args.samples < 1:
        parser.error("samples must be at least 1")
    return args


def resolve_corpus(args):
    path = args.locale_corpus
    if path is None:
        env = os.environ.get("UNITSDB_LOCALE_CORPUS")
        if env:
            path = Path(env)
    if path is None:
        return None
    if not path.is_file():
        raise SystemExit(f"locale corpus not found: {path}")
    return path


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def corpus_record(path):
    """Hash the corpus and check it against a sibling manifest when present."""
    digest = sha256_file(path)
    manifest = None
    manifest_path = path.with_name("manifest.json")
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        expected = manifest.get("sha256")
        if expected and expected != digest:
            raise SystemExit(f"locale corpus sha256 {digest} differs from manifest {expected}")
    return digest, manifest


def peak_rss_mb():
    if resource is None:
        return None
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes; Linux reports kilobytes.
    return raw / (1024 * 1024) if sys.platform == "darwin" else raw / 1024


def current_rss_mb():
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/self/status").read_text(encoding="utf-8").splitlines():
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
        except (OSError, ValueError):
            return None
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())],
                                 check=True, capture_output=True, text=True).stdout.strip()
            return int(out) / 1024
        except (OSError, ValueError, subprocess.CalledProcessError):
            return None
    return None


def mb_column(value):
    return "     n/a" if value is None else f"{value:8.1f}"


def mb_text(value):
    return "n/a" if value is None else f"{value:.1f} MB"


def counted(count, singular, plural=None):
    return f"{count} {singular if count == 1 else plural or singular + 's'}"


def cpu_model():
    system = platform.system()
    try:
        if system == "Darwin":
            return subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"],
                                  check=True, capture_output=True, text=True).stdout.strip()
        if system == "Linux":
            text = Path("/proc/cpuinfo").read_text(encoding="utf-8", errors="replace")
            for line in text.splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except (OSError, subprocess.CalledProcessError):
        pass
    return platform.processor() or platform.machine()


def run_probe(code):
    result = subprocess.run([sys.executable, "-I", "-c", code],
                            check=False, capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(f"cold start probe failed: {result.stderr.strip() or code}")
    return result.stdout


def cold_start(code, samples):
    timings = []
    for _ in range(samples):
        started = time.perf_counter()
        run_probe(code)
        timings.append(time.perf_counter() - started)
    return sorted(timings)[len(timings) // 2]


def probe_peak_rss(code):
    try:
        return float(run_probe(code + RSS_PROBE_SUFFIX).strip())
    except (ValueError, SystemExit):
        return None


def measure(rounds, body):
    gc.collect()
    started = time.perf_counter()
    for _ in range(rounds):
        body()
    return time.perf_counter() - started


def installed_version(name):
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def provenance(name):
    try:
        data = importlib.resources.files(name).joinpath("provenance.json").read_bytes()
        return json.loads(data)
    except (OSError, ValueError, ModuleNotFoundError):
        return {}


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        import asciiunits
        import unitsml
        from unitsml.localization import Localization
    except ImportError as error:
        print(f"unitsml is not importable ({error}); install the wheel first "
              "(see CONTRIBUTING.md)", file=sys.stderr)
        return 2

    corpus_path = resolve_corpus(args)
    corpus_sha, corpus_manifest = corpus_record(corpus_path) if corpus_path else (None, None)

    unitsml_provenance = provenance("unitsml")
    asciiunits_provenance = provenance("asciiunits")
    print(f"unitsml {installed_version('unitsml')}, asciiunits "
          f"{installed_version('asciiunits')}, unitsdb-locale "
          f"{installed_version('unitsdb-locale')}, python {platform.python_version()} "
          f"({platform.platform()}), {counted(args.rounds, 'round')}")
    print(f"sources: unitsml-rs {unitsml_provenance.get('native_source_commit', 'unknown')}, "
          f"unitsdb-rs {unitsml_provenance.get('unitsdb_rs_commit', 'unknown')}, "
          f"asciiunits-rs {asciiunits_provenance.get('native_source_commit', 'unknown')}")
    print(f"hardware: {cpu_model()} x {os.cpu_count()} cores")
    if corpus_path is not None:
        manifest = corpus_manifest or {}
        corpus_version = manifest.get("corpus_version", "unknown")
        forms = (manifest.get("counts") or {}).get("forms")
        forms_text = f", {forms} forms" if forms is not None else ""
        print(f"locale corpus: unitsdb-locale {corpus_version}{forms_text}, "
              f"sha256 {corpus_sha}, {corpus_path}")
    print()

    probes = [
        ("interpreter", "pass"),
        ("import unitsml", "import unitsml"),
        ("import + first parse", "import asciiunits; asciiunits.parse('kg*m/s^2')"),
        ("import + first convert", "import unitsml; unitsml.convert('42', 'km/h', 'm/s')"),
    ]
    if corpus_path is not None:
        localization_probe = (
            "from unitsml.localization import Localization; "
            f"Localization.from_path({str(corpus_path)!r})"
        )
        probes.append(("import + localization corpus load", localization_probe))
    timings = []
    footprints = []
    for label, code in probes:
        timings.append(f"{label} {cold_start(code, args.samples):.3f} s")
        footprints.append(f"{label} {mb_text(probe_peak_rss(code))}")
    print(f"cold start (median of {counted(args.samples, 'fresh process', 'fresh processes')}): "
          + ", ".join(timings))
    print("peak RSS: " + ", ".join(footprints))
    print()

    def parse_round():
        for text in PARSE_CORPUS:
            asciiunits.parse(text)

    def convert_round():
        for value, source, target in CONVERSIONS:
            unitsml.convert(value, source, target)

    def equivalence_round():
        for value, source, target, equivalence in EQUIVALENCES:
            unitsml.convert(value, source, target, equivalence=equivalence)

    def logarithmic_round():
        for value, source, target in LOGARITHMIC:
            unitsml.convert(value, source, target)

    def logarithmic_terms_round():
        for request in LOGARITHMIC_TERMS:
            unitsml.evaluate(request)

    def to_ucum_round():
        for expression in TO_UCUM_CORPUS:
            unitsml.to_ucum(expression)

    def from_ucum_round():
        for code in FROM_UCUM_CORPUS:
            unitsml.from_ucum(code)

    def render_round(renderer):
        for text in PARSE_CORPUS:
            renderer(text)

    def render_latex_round():
        render_round(unitsml.to_latex)

    def render_xml_round():
        render_round(unitsml.to_xml)

    def render_mathml_round():
        render_round(unitsml.to_mathml)

    def render_asciimath_round():
        render_round(unitsml.to_asciimath)

    def render_html_round():
        render_round(unitsml.to_html)

    def render_unicode_round():
        render_round(unitsml.to_unicode)

    rows = [
        ("parse", len(PARSE_CORPUS), parse_round),
        ("render LaTeX", len(PARSE_CORPUS), render_latex_round),
        ("render UnitsML XML", len(PARSE_CORPUS), render_xml_round),
        ("render MathML", len(PARSE_CORPUS), render_mathml_round),
        ("render AsciiMath", len(PARSE_CORPUS), render_asciimath_round),
        ("render HTML", len(PARSE_CORPUS), render_html_round),
        ("render Unicode", len(PARSE_CORPUS), render_unicode_round),
        ("convert (canonical)", len(CONVERSIONS), convert_round),
        ("convert (equivalence)", len(EQUIVALENCES), equivalence_round),
        ("convert (logarithmic)", len(LOGARITHMIC), logarithmic_round),
        ("evaluate (logarithmic terms)", len(LOGARITHMIC_TERMS), logarithmic_terms_round),
        ("to_ucum", len(TO_UCUM_CORPUS), to_ucum_round),
        ("from_ucum", len(FROM_UCUM_CORPUS), from_ucum_round),
    ]

    # Exercise every fixed input once before timing so a broken corpus fails
    # fast instead of mid-row.
    for _, _, body in rows:
        body()

    results = []

    def record(label, operations_per_round, body):
        seconds = measure(args.rounds, body)
        results.append((label, operations_per_round * args.rounds, seconds,
                        current_rss_mb(), peak_rss_mb()))

    for label, operations_per_round, body in rows:
        record(label, operations_per_round, body)

    if corpus_path is not None:
        started = time.perf_counter()
        localization = Localization.from_path(corpus_path)
        load_seconds = time.perf_counter() - started
        print(f"localization corpus loaded in {load_seconds:.3f} s: "
              f"corpus {localization.corpus.corpus_version}, {len(localization.corpus.forms)} "
              f"forms, RSS {mb_text(current_rss_mb())}, peak {mb_text(peak_rss_mb())}")

        def localized_names_round():
            for term, locale, width in LOCALIZED_NAMES:
                localization.display_name(term, locale, width)

        def localized_formats_round():
            for term, number, plural_category, locale, width in LOCALIZED_FORMATS:
                localization.format(term, number, plural_category, locale, width)

        def localized_expressions_round():
            for terms, number, locale, width in LOCALIZED_EXPRESSIONS:
                localization.format_expression(terms, number, locale, width)

        localization_rows = [
            ("localization display_name", len(LOCALIZED_NAMES), localized_names_round),
            ("localization format", len(LOCALIZED_FORMATS), localized_formats_round),
            ("localization format_expression", len(LOCALIZED_EXPRESSIONS),
             localized_expressions_round),
        ]
        for _, _, body in localization_rows:
            body()
        for label, operations_per_round, body in localization_rows:
            record(label, operations_per_round, body)
    else:
        print("localization rows skipped: pass --locale-corpus or set UNITSDB_LOCALE_CORPUS")

    print()
    print(f"{'row':<30} {'ops':>7} {'seconds':>9} {'ops/s':>9} {'us/op':>8} "
          f"{'RSS MB':>8} {'peak MB':>8}")
    for label, operations, seconds, rss, peak in results:
        print(f"{label:<30} {operations:7d} {seconds:9.3f} {operations / seconds:9.0f} "
              f"{seconds / operations * 1e6:8.1f} {mb_column(rss)} {mb_column(peak)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
