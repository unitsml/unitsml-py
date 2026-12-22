#!/usr/bin/env python3
"""Verify the built wheel set against the supported platform matrix.

Usage: python scripts/verify_wheels.py DIST_DIR

The package is a PyO3 abi3 extension, so every wheel is cp39-abi3. The
platform matrix is: macOS universal2; manylinux2014 x86_64, i686, aarch64,
armv7l, ppc64le and s390x; musllinux_1_2 x86_64, i686, aarch64 and armv7l;
Windows win32, win_amd64 and win_arm64.
"""
from pathlib import Path
import re
import sys

NAME = "unitsml"
GNU_ARCHES = ("x86_64", "i686", "aarch64", "armv7l", "ppc64le", "s390x")
MUSL_ARCHES = ("x86_64", "i686", "aarch64", "armv7l")
WHEEL = re.compile(r"^(?P<name>[^-]+)-(?P<version>[^-]+)-(?P<python>[^-]+)-(?P<abi>[^-]+)-(?P<platform>[^-]+)\.whl$")


def categories(platform):
    tags = platform.split(".")
    if any(tag in ("win32", "win_amd64", "win_arm64") for tag in tags):
        return next(tag for tag in tags if tag in ("win32", "win_amd64", "win_arm64"))
    if any(tag.endswith("_universal2") and tag.startswith("macosx") for tag in tags):
        return "macos-universal2"
    for arch in GNU_ARCHES:
        if any(tag in (f"manylinux2014_{arch}", f"manylinux_2_17_{arch}") for tag in tags):
            return f"manylinux2014-{arch}"
    for arch in MUSL_ARCHES:
        if any(tag == f"musllinux_1_2_{arch}" for tag in tags):
            return f"musllinux_1_2-{arch}"
    return None


def main(dist):
    wheels = sorted(Path(dist).glob("*.whl"))
    seen = []
    for wheel in wheels:
        match = WHEEL.match(wheel.name)
        if not match:
            raise AssertionError(f"unparsable wheel name {wheel.name}")
        fields = match.groupdict()
        if fields["name"] != NAME:
            raise AssertionError(f"unexpected package {fields['name']} in {wheel.name}")
        if fields["python"] != "cp39" or fields["abi"] != "abi3":
            raise AssertionError(
                f"{wheel.name}: expected cp39-abi3, got {fields['python']}-{fields['abi']}"
            )
        category = categories(fields["platform"])
        if category is None:
            raise AssertionError(f"{wheel.name}: unsupported platform tag {fields['platform']}")
        seen.append(category)
        print(f"{wheel.name} -> {category}")
    expected = ([f"manylinux2014-{arch}" for arch in GNU_ARCHES]
                + [f"musllinux_1_2-{arch}" for arch in MUSL_ARCHES]
                + ["macos-universal2", "win32", "win_amd64", "win_arm64"])
    missing = sorted(set(expected) - set(seen))
    duplicates = sorted({category for category in set(seen) if seen.count(category) > 1})
    if missing:
        raise AssertionError(f"missing wheels for {missing}")
    if duplicates:
        raise AssertionError(f"duplicate wheels for {duplicates}")
    if len(seen) != len(expected):
        raise AssertionError(f"expected {len(expected)} wheels, found {len(seen)}")
    print(f"all {len(expected)} platform wheels verified")


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except AssertionError as error:
        print(f"FAIL: {error}", file=sys.stderr)
        sys.exit(1)
