"""Build the maturin/PyO3 wheel, install it in a fresh environment, run installed tests.

Configuration lives in ci/native-source.json. The wheel embeds the compiled
PyO3 extension built from the pinned Rust core through this repository's
Cargo manifest. The installed asciiunits runtime wheel is staged through
CI_EXTRA_WHEELS (or .native/extra); unitsdb-locale is downloaded from PyPI.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile, time, venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / "ci/native-source.json").read_text(encoding="utf-8"))
PACKAGE = CONFIG["package"]
NATIVE = CONFIG.get("native") or {}
TESTS = CONFIG.get("tests") or []
EVIDENCE = ROOT / ".ci-evidence"
STAGING = ROOT / ".native"
BUILD_ENV = ROOT / ".ci-build-venv"
RUN_ENV = ROOT / ".ci-venv"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run(command, label, cwd=ROOT, env=None, timeout=3600):
    EVIDENCE.mkdir(exist_ok=True)
    start = time.monotonic()
    result = subprocess.run([str(c) for c in command], cwd=cwd, env=env, text=True,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    (EVIDENCE / f"{label}.log").write_text(result.stdout, encoding="utf-8")
    (EVIDENCE / f"{label}.json").write_text(json.dumps({
        "command": [str(c) for c in command], "exit_code": result.returncode,
        "seconds": round(time.monotonic() - start, 3)}, indent=2) + "\n", encoding="utf-8")
    if result.returncode:
        print(result.stdout[-6000:])
        raise SystemExit(f"{label} exited {result.returncode}; full output in .ci-evidence")
    return result.stdout


def python_in(directory):
    return directory / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def build_python():
    """Isolated build environment with the maturin backend."""
    python = python_in(BUILD_ENV)
    if not python.exists():
        venv.EnvBuilder(with_pip=True, clear=True).create(BUILD_ENV)
        run([python, "-m", "pip", "install", "--quiet", "maturin>=1.5,<2.0"], "build-env")
    return python


def build_wheel(dist=None):
    dist = Path(dist) if dist is not None else ROOT / "dist"
    dist.mkdir(parents=True, exist_ok=True)
    run([build_python(), "-m", "maturin", "build", "--release", "--locked",
         "--out", dist.resolve()], "wheel")
    wheels = sorted(dist.glob("*.whl"))
    if not wheels:
        raise SystemExit("maturin produced no wheel")
    return wheels


def environment():
    return RUN_ENV


def install_wheel():
    dist = ROOT / "dist"
    if dist.exists():
        shutil.rmtree(dist)
    wheels = build_wheel(dist)
    if len(wheels) != 1:
        raise SystemExit(f"expected one wheel, found {[w.name for w in wheels]}")
    extra = STAGING / "extra"
    for requirement in NATIVE.get("runtime_wheels", []):
        extra.mkdir(parents=True, exist_ok=True)
        run([sys.executable, "-m", "pip", "download", "--quiet", "--no-deps",
             "--only-binary=:all:", requirement, "-d", extra], f"download-{requirement}")
    if RUN_ENV.exists():
        shutil.rmtree(RUN_ENV)
    venv.EnvBuilder(with_pip=True, clear=True).create(RUN_ENV)
    staged = [str(path) for path in sorted(extra.glob("*.whl"))]
    extra_wheels = json.loads(os.environ.get("CI_EXTRA_WHEELS", "[]"))
    run([python_in(RUN_ENV), "-m", "pip", "install", "--no-index",
         *extra_wheels, *staged, wheels[0]], "install")
    (EVIDENCE / "wheel.json").write_text(json.dumps(
        {"wheel": wheels[0].name, "sha256": digest(wheels[0])}, indent=2) + "\n")


def test_installed():
    python = python_in(RUN_ENV)
    with tempfile.TemporaryDirectory(prefix=f"{PACKAGE}-installed-") as work:
        tests = Path(work) / "tests"
        if (ROOT / "tests").exists():
            shutil.copytree(ROOT / "tests", tests)
        location = run([python, "-c", f"import {PACKAGE}, pathlib; print(pathlib.Path({PACKAGE}.__file__).resolve())"],
                       "import-location", cwd=work).strip()
        if Path(location).is_relative_to(ROOT / "python"):
            raise SystemExit(f"{PACKAGE} imported from the source tree, not the installed wheel: {location}")
        names = [Path(test).stem for test in TESTS]
        run([python, "-m", "unittest", "-v", *names], "test-installed", cwd=tests)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("step", choices=("build-wheel", "install-wheel", "test-installed"))
    step = cli.parse_args().step
    {"build-wheel": build_wheel, "install-wheel": install_wheel,
     "test-installed": test_installed}[step]()


if __name__ == "__main__":
    main()
