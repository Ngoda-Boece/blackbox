"""La garde d'isolation empêche le moteur de lire les réponses cachées ou de sortir du réseau local.

Chaque vérification tourne dans un sous-processus : un hook d'audit est irréversible.
"""
import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def run_guarded(code: str) -> subprocess.CompletedProcess:
    prog = "from blackbox import guard; guard.install()\n" + code
    return subprocess.run([sys.executable, "-c", prog], cwd=ROOT, capture_output=True, text=True)


@pytest.mark.parametrize("code", [
    "open('reference/defects.json').read()",
    "open(r'%s').read()" % (ROOT / "reference" / "DEFECTS.md"),
    "open('sut/services.py').read()",
    "import os; os.listdir('reference')",
    "import reference",
    "import sut.app",
    "import evaluation.evaluate",
    "import subprocess, sys; subprocess.run([sys.executable, '-m', 'evaluation.evaluate', 'x'])",
    "import socket; socket.create_connection(('93.184.216.34', 80), timeout=1)",
])
def test_forbidden_access_is_blocked(code):
    proc = run_guarded(code)
    assert proc.returncode != 0
    assert "IsolationViolation" in proc.stderr


def test_allowed_access_still_works():
    proc = run_guarded("open('spec/SPEC.md', encoding='utf-8').read(); open('targets/booking.toml').read()\n"
                       "import blackbox.engine, blackbox.fuzz")
    assert proc.returncode == 0, proc.stderr


def test_engine_source_never_mentions_hidden_modules():
    """Contrôle statique complémentaire : aucun import de sut/reference/evaluation dans le moteur."""
    for path in (ROOT / "blackbox").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
                assert not any(n.split(".")[0] in ("sut", "reference", "evaluation") for n in names), path
