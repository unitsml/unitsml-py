# Contributing

Contributions to `unitsml-py` are welcome.

## Development

The package is a PyO3 extension built with [maturin](https://www.maturin.rs):

```sh
python -m venv .venv && . .venv/bin/activate
python -m pip install "maturin>=1.5,<2.0"
maturin build --release --locked --out dist
python -m pip install --find-links dist dist/unitsml-*.whl
python -m unittest discover -s tests -p 'test_*.py' -v
```

The installed tests need the pinned sibling `asciiunits` wheel and the
`unitsdb-locale` wheel; `scripts/ci.py` builds and stages them in CI.
`python scripts/check_provenance.py` checks the provenance manifests,
dependency pins and workflow references without network access.

The shared corpus tests use the pinned `unitsml/unitsml-testsuite` checkout;
`ci/testsuite-pin.yml` and `ci/testsuite-replay.json` move forward together
in one deliberate commit.

## Pull Requests

- Branch from `main`; never commit or push directly to `main`.
- Keep changes focused and add or update tests for behavior changes.
- Run the relevant tests and `python scripts/check_provenance.py`.
- Do not change dependency requirements or version numbers without
  maintainer agreement.

By contributing, you agree to follow the project's
[Code of Conduct](CODE_OF_CONDUCT.md).
