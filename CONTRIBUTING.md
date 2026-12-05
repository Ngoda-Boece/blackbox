# Contributing

Thanks for your interest. The most useful contribution is the one the README asks for: **defects written by someone other than the engine's author**, to measure whether BLACKBOX generalises.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium
python -m pytest
```

## Rules of the house

- The engine (`blackbox/`) must never read `sut/`, `reference/` or `evaluation/`. `tests/test_isolation.py` enforces it; keep it green.
- Every new oracle maps to an acceptance criterion in `spec/SPEC.md`.
- A claim about results comes with an archived experiment (`python -m evaluation.experiment --id EXP-00N`), not with a sentence.
- Open an issue before a large change.
