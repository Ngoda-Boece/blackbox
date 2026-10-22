"""Exécution autonome d'un scénario depuis un test de régression pytest généré."""
import json
import os
from pathlib import Path

from . import guard
from .executor import Runner
from .target import ROOT, load_target


def replay(scenario: dict, model_path) -> dict:
    guard.install()
    from playwright.sync_api import sync_playwright

    target = load_target(os.environ.get("BLACKBOX_TARGET", ROOT / "targets" / "booking.toml"))
    model = json.loads(Path(model_path).read_text(encoding="utf-8"))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            return Runner(browser, target, model).run(scenario)
        finally:
            browser.close()


def assert_check_passes(scenario: dict, check_id: str, model_path) -> None:
    """Échoue tant que le comportement attendu (critère AC) n'est pas observé."""
    import pytest

    res = replay(scenario, model_path)
    if res["outcome"] in ("error", "inconclusive"):
        pytest.fail(f"scénario non exécutable ({res['outcome']}) : {res['reason']}")
    target = [c for c in res["checks"] if c["id"] == check_id]
    if check_id.startswith("auto-5xx"):
        bad = [c for c in target if c["verdict"] == "failed"]
    else:
        if not target:
            pytest.fail(f"vérification {check_id} introuvable dans le résultat")
        bad = [c for c in target if c["verdict"] != "passed"]
    if bad:
        c = bad[0]
        pytest.fail(f"{c['criterion']} non respecté sur {c['endpoint']}\n"
                    f"  attendu : {c['expected']}\n  observé : {c['observed']}")
