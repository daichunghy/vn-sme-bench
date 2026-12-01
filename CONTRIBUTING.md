# Contributing

A task contribution must include:

1.  A clear Vietnamese business scenario and, where useful, an English
    equivalent.
2.  Synthetic initial-state data.
3.  Explicit business rules and their scope.
4.  Expected final-state predicates.
5.  Forbidden side effects.
6.  A deterministic reference solution.
7.  Tests proving both the expected outcome and relevant failure cases.
8.  Source references for regulatory or standards-based claims.

Do not add real customer, supplier, bank, tax, or employee data.

Do not copy task text or datasets from other benchmarks. Study their
methods, then author original scenarios.

## Local quality checks

```bash
pip install -e ".[dev]"
python -m compileall -q src tests
python -m unittest discover -s tests -v
python -m pip wheel --no-deps --no-build-isolation --wheel-dir dist .
```

The GitHub Actions workflow runs these checks on Python 3.11, 3.12, and 3.13. The runtime package has no third-party dependencies; `jsonschema` is a development-only dependency.
