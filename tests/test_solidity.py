"""Non-régression : constats « confirmés » ou absences de bug annoncés sans preuve."""
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from blackbox.engine import Engine, run_engine
from blackbox.oracles import evaluate
from blackbox.report import engine_report

ROOT = Path(__file__).resolve().parents[1]
CHECK = {"id": "c1", "criterion": "AC-04", "endpoint": "/x", "verdict": "failed", "expected": "", "observed": "", "step": 0}


class FakeRunner:
    def run(self, scenario, attempt):
        return {"outcome": "failed", "reason": "", "slow_steps": [], "console_errors": [], "checks": [CHECK],
                "steps": [{"step": {"op": "view", "path": "/"}}]}


@pytest.mark.parametrize("replays,status", [(0, "suspected"), (1, "confirmed")])
def test_nothing_is_confirmed_without_replay(tmp_path, replays, status):
    engine = Engine(SimpleNamespace(replays=replays, target=ROOT / "targets" / "booking.toml"), tmp_path, {})
    engine.execute(FakeRunner(), {"id": "S1", "title": "t"})
    assert [f["status"] for f in engine.findings] == [status]
    engine.store.close()


def test_a_run_directory_is_never_reused(tmp_path):
    (tmp_path / "blackbox.db").touch()
    with pytest.raises(SystemExit, match="déjà une exécution"):
        run_engine(None, tmp_path, {})


def test_injection_is_not_judged_on_an_error_page():
    scenario = {"checks": [{"id": "c1", "criterion": "AC-10", "kind": "no_markup", "step": 0}]}
    obs = {"endpoint": "/r", "status": 404, "marker": "m", "marker_found": False}
    assert evaluate(scenario, [obs], {})[0]["verdict"] == "inconclusive"
    assert evaluate(scenario, [{**obs, "status": 200}], {})[0]["verdict"] == "passed"


def test_report_shows_an_interrupted_property_search():
    meta = {"run_id": "r", "target": "t", "git_commit": "", "git_dirty": False, "seed": 1, "plan_hash": "x", "duration_s": 1}
    fuzz = [{"criterion": "AC-02", "endpoint": "POST /x", "examples": 0, "counterexample": None, "error": "inscription refusée (500)"}]
    assert "non testé : inscription refusée" in engine_report(meta, [], {}, [], fuzz)


def test_archived_experiment_is_never_replaced():
    before = {p: p.read_bytes() for p in (ROOT / "docs" / "experiments").iterdir()}
    r = subprocess.run([sys.executable, "-X", "utf8", "-m", "evaluation.experiment", "--id", "EXP-001"], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode != 0 and "déjà archivée" in r.stderr
    assert {p: p.read_bytes() for p in (ROOT / "docs" / "experiments").iterdir()} == before
