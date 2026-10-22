"""Évaluateur : confronte les sorties du moteur au jeu de référence (reference/).

  python -m evaluation.evaluate runs/<id> [--plan-check runs/<autre>/plan.json]

L'attribution est causale : le test de régression de chaque bug confirmé est exécuté sur la
version boguée, la version corrigée, puis avec un seul correctif à la fois (SUT_FIXES=Dk).
"""
import argparse
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
THRESHOLDS = {"C1": 7, "C2": 0.90, "C5": 0.90, "C7_s": 15 * 60}


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_pytest(run_dir: Path, nodeids: list[str], fixes: str, label: str) -> dict[str, str]:
    """Exécute des tests de régression avec SUT_FIXES=fixes ; renvoie {nodeid: passed|failed|error}."""
    if not nodeids:
        return {}
    reg = run_dir / "regression"
    out = run_dir / "evaluation" / f"junit-{label}.xml"
    env = {**os.environ, "SUT_FIXES": fixes, "PYTHONPATH": str(ROOT), "BLACKBOX_ROOT": str(ROOT)}
    cmd = [sys.executable, "-m", "pytest", "-c", str(reg / "pytest.ini"), "--rootdir", str(reg),
           f"--junitxml={out}", *nodeids]
    proc = subprocess.run(cmd, cwd=reg, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    (run_dir / "evaluation" / f"pytest-{label}.log").write_text(proc.stdout + proc.stderr, encoding="utf-8")
    results = {}
    if out.exists():
        for case in ET.parse(out).getroot().iter("testcase"):
            nodeid = f"{case.get('classname').split('.')[-1]}.py::{case.get('name')}"
            if case.find("failure") is not None:
                results[nodeid] = "failed"
            elif case.find("error") is not None or case.find("skipped") is not None:
                results[nodeid] = "error"
            else:
                results[nodeid] = "passed"
    for n in nodeids:
        results.setdefault(n, "error")
    return results


def signature_matches(finding, defects):
    return [d["id"] for d in defects
            if d["criterion"] == finding["criterion"] and finding["endpoint"] in d["endpoints"]]


def evaluate(run_dir: Path, plan_check: Path | None = None, extra_duration_s: float = 0.0) -> dict:
    t0 = time.monotonic()
    run_dir = Path(run_dir).resolve()
    (run_dir / "evaluation").mkdir(exist_ok=True)
    reference = load_json(ROOT / "reference" / "defects.json")["defects"]
    ids = [d["id"] for d in reference]
    findings = load_json(run_dir / "findings.json")
    results = load_json(run_dir / "results.json")
    meta, scenarios = results["meta"], results["scenarios"]

    confirmed = [f for f in findings if f["status"] == "confirmed"]
    suspected = [f for f in findings if f["status"] == "suspected"]
    tested = [f for f in confirmed if f.get("regression_nodeid")]
    nodeids = [f["regression_nodeid"] for f in tested]

    # 1-2. Version boguée puis version corrigée
    buggy = run_pytest(run_dir, nodeids, "", "buggy")
    fixed = run_pytest(run_dir, nodeids, "all", "fixed")

    # 3. Attribution causale : un seul correctif à la fois, candidats de signature d'abord
    attributed, tried = {}, {f["id"]: [] for f in tested}
    pending = [f for f in tested if buggy[f["regression_nodeid"]] == "failed"
               and fixed[f["regression_nodeid"]] == "passed"]
    order = {f["id"]: signature_matches(f, reference) + [d for d in ids if d not in signature_matches(f, reference)]
             for f in pending}
    for round_ in range(len(ids)):
        groups = {}
        for f in pending:
            if f["id"] not in attributed and round_ < len(order[f["id"]]):
                groups.setdefault(order[f["id"]][round_], []).append(f)
        if not groups:
            break
        for defect, group in groups.items():
            res = run_pytest(run_dir, [f["regression_nodeid"] for f in group], defect, f"only-{defect}-r{round_}")
            for f in group:
                tried[f["id"]].append(defect)
                if res[f["regression_nodeid"]] == "passed":
                    attributed[f["id"]] = defect

    # 4. Classification
    rows, credited = [], {}
    for f in confirmed:
        node = f.get("regression_nodeid")
        d = attributed.get(f["id"])
        sig = signature_matches(f, reference)
        if d is None:
            verdict = "FP"
            if not node:
                why = "pas de test de régression"
            elif buggy.get(node) != "failed":
                why = f"test {buggy.get(node)} sur la version boguée (non reproductible)"
            elif fixed.get(node) != "passed":
                why = f"test {fixed.get(node)} sur la version corrigée (oracle erroné ou bug non référencé)"
            else:
                why = "aucun correctif isolé ne le fait passer (cause multiple)"
        else:
            verdict, why = ("VP-doublon" if d in credited else "VP"), ""
            credited.setdefault(d, f["id"])
        rows.append({"finding": f["id"], "criterion": f["criterion"], "endpoint": f["endpoint"],
                     "origin": f.get("origin"), "scenario": f["scenario_id"], "title": f["title"],
                     "buggy": buggy.get(node, "-"), "fixed": fixed.get(node, "-"),
                     "attributed": d, "signature": sig, "signature_agrees": (d in sig) if d else None,
                     "tried": tried.get(f["id"], []), "verdict": verdict, "why": why})

    tp = [r for r in rows if r["verdict"].startswith("VP")]
    fp = [r for r in rows if r["verdict"] == "FP"]
    found = sorted(credited)
    suspected_rows = [{"finding": f["id"], "criterion": f["criterion"], "endpoint": f["endpoint"],
                       "observed": f["observed"], "confirmation": f["confirmation"],
                       "signature": signature_matches(f, reference) if f["endpoint"] else []}
                      for f in suspected]
    only_suspected = sorted({d for s in suspected_rows for d in s["signature"]} - set(found))

    outcomes = Counter(s["outcome"] for s in scenarios)
    not_executed = [s for s in scenarios if s["outcome"] in ("error", "inconclusive", "skipped")]
    valid_tests = [f for f in tested if buggy[f["regression_nodeid"]] == "failed"
                   and fixed[f["regression_nodeid"]] == "passed"]
    determinism = None
    if plan_check and Path(plan_check).exists():
        other = load_json(plan_check)["hash"]
        determinism = {"run": meta.get("plan_hash"), "check": other, "identical": other == meta.get("plan_hash")}

    eval_s = time.monotonic() - t0
    total_s = meta.get("duration_s", 0) + eval_s + extra_duration_s
    recall = len(found) / len(ids)
    precision = len(tp) / len(confirmed) if confirmed else 0.0
    validity = len(valid_tests) / len(tested) if tested else 0.0
    criteria = {
        "C1": {"label": "Rappel (confirmés) ≥ 7/10", "value": f"{len(found)}/{len(ids)}", "ok": len(found) >= THRESHOLDS["C1"]},
        "C2": {"label": "Précision ≥ 0,90", "value": f"{precision:.2f}", "ok": precision >= THRESHOLDS["C2"]},
        "C3": {"label": "0 violation d'isolation", "value": str(len(meta.get("isolation_violations", []))),
               "ok": not meta.get("isolation_violations")},
        "C4": {"label": "100 % des scénarios avec statut final et raison",
               "value": f"{sum(1 for s in scenarios if s['outcome'] in ('passed', 'failed') or s['reason'])}/{len(scenarios)}",
               "ok": all(s["outcome"] in ("passed", "failed") or s["reason"] for s in scenarios)},
        "C5": {"label": "Validité des tests de régression ≥ 90 %", "value": f"{validity:.0%} ({len(valid_tests)}/{len(tested)})",
               "ok": validity >= THRESHOLDS["C5"]},
        "C6": {"label": "Plan déterministe (même graine)",
               "value": "non mesuré" if determinism is None else ("identique" if determinism["identical"] else "différent"),
               "ok": bool(determinism and determinism["identical"])},
        "C7": {"label": "Durée < 15 min", "value": f"{total_s / 60:.1f} min", "ok": total_s < THRESHOLDS["C7_s"]},
    }
    metrics = {
        "run": meta.get("run_id"), "git_commit": meta.get("git_commit"), "git_dirty": meta.get("git_dirty"),
        "seed": meta.get("seed"), "defects_total": len(ids), "defects_found": found,
        "defects_missed": [d for d in ids if d not in found], "defects_only_suspected": only_suspected,
        "recall": recall, "precision": precision, "confirmed": len(confirmed), "true_positives": len(tp),
        "duplicates": sum(r["verdict"] == "VP-doublon" for r in rows), "false_positives": len(fp),
        "suspected": len(suspected), "scenarios_total": len(scenarios), "scenario_outcomes": dict(outcomes),
        "scenarios_not_executed": [{"id": s["id"], "title": s["title"], "outcome": s["outcome"], "reason": s["reason"]}
                                   for s in not_executed],
        "regression_tests": len(tested), "regression_valid": len(valid_tests), "determinism": determinism,
        "engine_duration_s": meta.get("duration_s"), "evaluation_duration_s": eval_s, "total_duration_s": total_s,
        "criteria": criteria, "findings": rows, "suspicions": suspected_rows,
        "signature_causal_agreement": f"{sum(1 for r in tp if r['signature_agrees'])}/{len(tp)}",
    }
    (run_dir / "evaluation" / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1), encoding="utf-8")
    (run_dir / "evaluation" / "report.md").write_text(render(metrics, reference, rows), encoding="utf-8")
    return metrics


def render(m, reference, rows) -> str:
    by_defect = {}
    for r in rows:
        if r["attributed"]:
            by_defect.setdefault(r["attributed"], []).append(r)
    L = [f"# Évaluation de l'exécution {m['run']}", "",
         f"Commit `{m['git_commit']}`{' (arbre modifié)' if m['git_dirty'] else ''}, graine {m['seed']}. "
         f"Durée moteur {m['engine_duration_s']:.0f} s, évaluation {m['evaluation_duration_s']:.0f} s.", "",
         "## Critères de réussite (pré-enregistrés)", "", "| ID | Critère | Mesure | Verdict |", "|---|---|---|---|"]
    for cid, c in m["criteria"].items():
        L.append(f"| {cid} | {c['label']} | {c['value']} | {'✅ atteint' if c['ok'] else '❌ non atteint'} |")
    L += ["", "## Métriques", "", "| Mesure | Valeur |", "|---|---|",
          f"| Défauts retrouvés (confirmés, attribués causalement) | {len(m['defects_found'])}/{m['defects_total']} |",
          f"| Défauts manqués | {', '.join(m['defects_missed']) or 'aucun'} |",
          f"| Défauts vus seulement en suspicion | {', '.join(m['defects_only_suspected']) or 'aucun'} |",
          f"| Bugs confirmés rapportés | {m['confirmed']} |",
          f"| — vrais positifs (dont doublons) | {m['true_positives']} ({m['duplicates']}) |",
          f"| — faux positifs | {m['false_positives']} |",
          f"| Précision | {m['precision']:.2f} |", f"| Suspicions | {m['suspected']} |",
          f"| Scénarios | {m['scenarios_total']} — " + ", ".join(f"{k}: {v}" for k, v in sorted(m['scenario_outcomes'].items())) + " |",
          f"| Scénarios non exécutés | {len(m['scenarios_not_executed'])} |",
          f"| Tests de régression valides (échec boguée ∧ succès corrigée) | {m['regression_valid']}/{m['regression_tests']} |",
          f"| Accord signature / attribution causale | {m['signature_causal_agreement']} |", "",
          "## Par défaut de référence", "", "| Défaut | Critère | Titre | Retrouvé | Constats (origine) |", "|---|---|---|---|---|"]
    for d in reference:
        hits = by_defect.get(d["id"], [])
        L.append(f"| {d['id']} | {d['criterion']} | {d['title']} | {'oui' if hits else 'non'} | "
                 + ", ".join(f"{r['finding']} ({r['origin']})" for r in hits) + " |")
    L += ["", "## Bugs confirmés : vérification", "",
          "| Constat | Critère | Point d'entrée | Boguée | Corrigée | Attribué | Signature | Verdict |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['finding']} | {r['criterion']} | `{r['endpoint']}` | {r['buggy']} | {r['fixed']} | "
                 f"{r['attributed'] or '—'} | {', '.join(r['signature']) or '—'} | {r['verdict']}{' : ' + r['why'] if r['why'] else ''} |")
    L += ["", "## Suspicions", ""]
    L += [f"- {s['finding']} {s['criterion']} : {s['observed']} ({s['confirmation']})" for s in m["suspicions"]] or ["Aucune."]
    L += ["", "## Scénarios non exécutés", ""]
    L += [f"- {s['id']} {s['title']} — {s['outcome']} : {s['reason']}" for s in m["scenarios_not_executed"]] or ["Aucun."]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description="Évaluation d'une exécution BLACKBOX")
    ap.add_argument("run_dir")
    ap.add_argument("--plan-check", help="plan.json d'une seconde génération de même graine")
    a = ap.parse_args()
    m = evaluate(Path(a.run_dir), Path(a.plan_check) if a.plan_check else None)
    for cid, c in m["criteria"].items():
        print(f"{cid} {c['label']:<50} {c['value']:<20} {'OK' if c['ok'] else 'ÉCHEC'}")
    print(f"Rapport : {Path(a.run_dir) / 'evaluation' / 'report.md'}")


if __name__ == "__main__":
    main()
