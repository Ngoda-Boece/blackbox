<p align="right"><sub><a href="./README.fr.md">Lire en français</a></sub></p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/banner-dark.svg">
  <img src="./docs/assets/banner-light.svg" alt="BLACKBOX: explores a web app it cannot read, confirms every bug on fresh replays, and writes the regression test. 10/10 injected defects found, 0 false positives, 27/27 regression tests valid." width="100%">
</picture>

<p align="center">
  <a href="https://github.com/Ngoda-Boece/blackbox/actions/workflows/ci.yml"><img src="https://github.com/Ngoda-Boece/blackbox/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-3776ab" alt="Python 3.11+">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

**BLACKBOX is a black-box bug finder for web applications.** It explores a running app with Playwright, generates test scenarios from what it discovers, runs each one in a fresh environment, judges the results against written acceptance criteria, replays every failure to separate a **confirmed bug** from a mere **suspicion**, and turns each confirmed bug into a pytest regression test.

It ships with **RésaLocale**, a small booking app with **10 injected defects**, and with a separate **evaluator** that measures what the engine finds. The success criteria were [written and committed before the engine](docs/PROTOCOLE.md) (first commit), so the results could not bend them.

## Results

Same seed (42), same machine. Full reports in [`docs/experiments/`](docs/experiments/).

| Measure | EXP-001 | EXP-002 (after fixing an engine bug) |
|---|---|---|
| Injected defects found (confirmed, causally attributed) | 10/10 | **10/10** |
| Confirmed bugs reported | 27 | 27 |
| False positives | 2 | **0** |
| Precision | 0.93 | **1.00** |
| Valid regression tests | 25/27 | **27/27** |
| Scenarios (generator + Hypothesis) | 60 (54 + 6) | 60 (54 + 6) |
| Deterministic plan | identical | identical |
| Total duration | 10.2 min | 9.9 min |
| Protocol criteria C1–C7 | 7/7 | 7/7 |

**What EXP-001 revealed.** Its 2 false positives came from a bug in the *engine*: the price oracle expected a resource to be created, but a `GET /api/quote` never creates one. The evaluator rejected both findings because their regression tests also failed on the fixed app. The engine was fixed with a unit test, and the fix was validated by a full new experiment (EXP-002), not by assertion. EXP-001 is kept as it was.

> **Read this before quoting 10/10.** The same author (an AI assistant) wrote both the defects and the engine. A technical guard stops the engine from reading the answers, but its strategies were designed knowing the *kind* of defects to expect. 10/10 is an optimistic bound: it shows the pipeline works end to end, not that the engine generalises. See [Limits](#limits-and-biases).

## Quick start

Python 3.11+.

```bash
git clone https://github.com/Ngoda-Boece/blackbox && cd blackbox
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install chromium

python -m pytest                                         # 40 tests, about 10 s
python -m blackbox run --target targets/booking.toml --seed 42 --out runs/try --plan-only   # explore + plan, about 7 s
```

The plan-only run explores the app and generates **54 scenarios** (fingerprint `a01e3dbf441f1478` for seed 42). A full run, then the evaluation:

```bash
python -m blackbox run --target targets/booking.toml --seed 42 --out runs/try     # about 10 min
python -m evaluation.evaluate runs/try                                            # the only reader of reference/
python -m evaluation.experiment --id EXP-003 --seed 42                            # full protocol run, archived
```

Engine logs are in French for now.

## How it works

```mermaid
flowchart LR
    A[Explore<br/>links, forms, XHR, API docs] --> B[Generate<br/>54 scenarios + Hypothesis]
    B --> C[Run each in isolation<br/>new server, new SQLite, new browser]
    C --> D{Oracle<br/>acceptance criteria}
    D -- fails --> E[Replay x2<br/>fresh environment]
    E -- fails every time --> F[Confirmed bug<br/>+ pytest regression test]
    E -- not always --> G[Suspicion]
    F --> H[Evaluator<br/>causal attribution]
```

1. **Explore** (`explorer.py`): breadth-first crawl, form discovery (fields, types, `min`/`max`), automatic sign-up, a nominal booking to discover detail and cancel pages, `fetch`/XHR listening, reading of the API docs page. Saved to `model.json`.
2. **Generate** (`generator.py`): each scenario is enabled only if exploration found the path it needs. Boundary values, Allen interval relations, prices and discounts, code reuse, cancel then re-book, cross-account access (IDOR), markup injection, authentication, malformed input. Dates are relative and the plan is deterministic for a given seed (SHA-256 fingerprint).
3. **Run in isolation** (`executor.py`): every run starts a **new server process** on a free port, with a **new temporary SQLite database** and a new browser context per actor.
4. **Judge** (`oracles.py`): every check maps to an acceptance criterion of the [spec](spec/SPEC.md). Any 5xx violates AC-01. A check on a step that was never reached is *inconclusive*, not *failed*.
5. **Confirm**: each failure is replayed twice in a fresh environment. A bug is **confirmed** only if the same check fails every time. Heuristic signals (JS errors, broken links, slow steps) can only ever produce suspicions.
6. **Fuzz** (`fuzz.py`): property-based search on the API with Hypothesis, one property per criterion. Each shrunk counterexample goes through the same confirmation.
7. **Regress** (`regression.py`): one pytest test per confirmed bug, with the finding, expected and observed behaviour, and reproduction steps in its docstring.

### The engine cannot read the answers

`blackbox/guard.py` installs a Python audit hook (`sys.addaudithook`, which cannot be removed) that raises `IsolationViolation` on any attempt to:

- open, list or import `sut/`, `reference/` or `evaluation/`;
- start a subprocess aimed at `reference/` or `evaluation/`;
- open a socket to a non-loopback address. **No external service is ever called.**

The Playwright browser also blocks every request outside `127.0.0.1`/`localhost`. `tests/test_isolation.py` checks each of these rules.

### How the evaluator scores

For each confirmed bug it **runs** the regression test (it never claims anything without running it):

1. on the buggy app, where the test must fail;
2. on the fixed app (`SUT_FIXES=all`), where it must pass;
3. with **only one** fix, `SUT_FIXES=Dk`: if the test passes, the finding is causally attributed to defect Dk.

A finding is a true positive if it is attributed to a defect, a duplicate if that defect was already found, and a false positive otherwise (with the reason).

## Example finding

From [EXP-002](docs/experiments/EXP-002-moteur.md), confirmed 3 out of 3 times in a fresh environment:

> **F-001, AC-02: stay length, check-in = check-out (0 nights).** Entry point `/rooms/<id>/book`. Expected: refused. Observed: HTTP 302, resource created. Steps: sign up, open room 2, fill check-in = check-out, disable browser validation (`form.noValidate = true`), submit. Regression test: `regression/test_f_001_ac_02_s005.py`.

## Repository layout

```
spec/SPEC.md            public spec: acceptance criteria AC-01 … AC-14
targets/booking.toml    how to start the target, numeric parameters of the spec
sut/                    the app under test (Flask + SQLite), defects switchable with SUT_FIXES
blackbox/               the engine: only knows spec + target + what it observes over HTTP
reference/              ground truth (defects D01 … D10), read by the evaluator only
evaluation/             the evaluator: compares engine output to the reference
tests/                  engine tests (isolation, oracles, DSL)
reference/tests/        proof that each defect exists and that its fix removes it
docs/experiments/       archived experiment reports
```

## Limits and biases

- **Human leakage, the main bias.** See the note under [Results](#results). Only defects written by someone else, or automatic mutations, can measure generalisation.
- The generator's strategies are specific to booking: two date fields, a quantity, a code. On another app, exploration, isolated execution, confirmation, Hypothesis and evaluation carry over as they are; the strategies do not.
- RésaLocale's API is stateful, which sometimes prevents Hypothesis from shrinking a counterexample to the minimum. The engine then keeps the smallest failure it actually observed.
- One app, 10 defects, one seed: no statistical significance.

## Roadmap

1. Defects written by a third party, or automatic mutations of `sut/` (mutmut or similar).
2. Several seeds and several target apps, with confidence intervals.
3. Scenario generation from the spec by an LLM, under the same isolation guard, compared with the hand-written strategies.
4. A Hypothesis state machine (`RuleBasedStateMachine`) for book / cancel / re-book sequences.
5. Automatic minimisation of reproduction steps (delta debugging).

## FAQ

**Does BLACKBOX send anything over the network?** No. The audit hook refuses any non-loopback socket, and the browser blocks any request outside localhost.

**Can I point it at my own app?** Yes, through a `targets/*.toml` file that says how to start the app. Exploration, isolation, confirmation and evaluation work as they are; scenario strategies are written for booking flows and would need adapting.

**Why replay every failure?** A flaky test that fails once is not a bug. A finding is confirmed only if the same check fails in every fresh replay; everything else stays a suspicion.

**Does it use an LLM?** No. Generation is rule-based and Hypothesis-based. LLM generation is on the roadmap, to be compared against these rules.

## License and citation

[Apache-2.0](./LICENSE). If you use BLACKBOX in research or teaching, GitHub's "Cite this repository" button uses [`CITATION.cff`](./CITATION.cff).

Built by [Ngoda Boece](https://ngoda-boece.pages.dev/en/), AI & data student in Paris.
