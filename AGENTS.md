# AGENTS.md

Instructions for coding agents working in `daichunghy/vn-sme-bench`.

## Scope

Deterministic benchmark foundation for AI agents performing Vietnamese SME operating workflows.

## Safety Boundaries

- Use synthetic data only. Never commit real customer, bank, invoice, credential, or personal data.
- Keep benchmark evaluation deterministic and reproducible (seeded offline smoke tests must not require live API keys).

## Setup, build and tests (Python 3.11+)

```bash
python -m pip install -e ".[dev]"
python -m compileall -q src tests
python -m unittest discover -s tests -v
vn-sme-bench workflow validate
```

Verify packaged task resources still ship inside the built wheel when touching `src/`, `schemas/`, or `pyproject.toml`.

## Conventions

- Follow `CONTRIBUTING.md`, `SECURITY.md`, and keep `CITATION.cff` / `CHANGELOG.md` accurate.
- Report verified local checks honestly; do not claim external adoption or real-model leaderboard scores from offline reference runs.
