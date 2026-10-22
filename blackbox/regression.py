"""Génération des tests de régression pytest pour les bugs confirmés."""
import json
import re
import shutil
from pathlib import Path

CONFTEST = '''"""Généré par BLACKBOX. Rend le moteur importable et installe la garde d'isolation."""
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("BLACKBOX_ROOT", Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(ROOT))

from blackbox import guard  # noqa: E402

guard.install()
'''

PYTEST_INI = "[pytest]\naddopts = -q -p no:cacheprovider\n"

TEMPLATE = '''"""{title}

Constat {fid} ({status}) — critère {criterion} sur {endpoint}
Attendu : {expected}
Observé : {observed}

Étapes pour reproduire :
{repro}

Ce test échoue tant que le défaut est présent et passe quand le comportement est conforme.
"""
import json
from pathlib import Path

from blackbox.replay import assert_check_passes

SCENARIO = json.loads(r"""{scenario}""")


def test_{name}():
    assert_check_passes(SCENARIO, {check_id!r}, Path(__file__).with_name("model.json"))
'''


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def write_tests(run_dir: Path, findings: list[dict], scenarios: dict, model_path: Path) -> list[Path]:
    out = run_dir / "regression"
    out.mkdir(exist_ok=True)
    (out / "conftest.py").write_text(CONFTEST, encoding="utf-8")
    (out / "pytest.ini").write_text(PYTEST_INI, encoding="utf-8")
    shutil.copy(model_path, out / "model.json")
    paths = []
    for f in findings:
        if f["status"] != "confirmed":
            continue
        name = _slug(f"{f['id']}_{f['criterion']}_{f['scenario_id']}")
        path = out / f"test_{name}.py"
        scenario = json.dumps(scenarios[f["scenario_id"]], ensure_ascii=False, indent=1)
        path.write_text(TEMPLATE.format(
            title=f["title"].replace('"', "'"), fid=f["id"], status=f["status"], criterion=f["criterion"],
            endpoint=f["endpoint"], expected=f["expected"].replace('"', "'"),
            observed=f["observed"].replace('"', "'"),
            repro="\n".join(f"  {i}. {s}" for i, s in enumerate(f["repro"], 1)).replace('"', "'"),
            scenario=scenario, name=name, check_id=f["check_id"]), encoding="utf-8")
        f["regression_test"] = str(path.relative_to(run_dir)).replace("\\", "/")
        f["regression_nodeid"] = f"test_{name}.py::test_{name}"
        paths.append(path)
    return paths
