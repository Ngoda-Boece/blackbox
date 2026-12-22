"""Expérience complète et mesurée (protocole docs/PROTOCOLE.md, section 6).

  python -m evaluation.experiment --id EXP-001 --seed 42

1. moteur (sous-processus isolé) ; 2. seconde génération du plan (déterminisme) ;
3. évaluation ; 4. archivage du rapport dans docs/experiments/.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .evaluate import ROOT, evaluate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--fuzz-examples", type=int, default=60)
    ap.add_argument("--replays", type=int, default=2)
    a = ap.parse_args()

    run_dir = ROOT / "runs" / a.id
    if run_dir.exists():
        sys.exit(f"{run_dir} existe déjà : choisissez un autre --id")
    archived = sorted((ROOT / "docs" / "experiments").glob(f"{a.id}-*"))
    if archived:  # runs/ n'est pas suivi par Git : sur un clone neuf, seule l'archive prouve que l'expérience existe
        sys.exit(f"{a.id} est déjà archivée ({archived[0].name}) : une expérience enregistrée n'est jamais remplacée")
    # Un SUT_FIXES resté dans le terminal ferait tester une version corrigée sans que rien ne le dise.
    if os.environ.pop("SUT_FIXES", None):
        print("ATTENTION : SUT_FIXES était défini ; ignoré, l'expérience porte sur la version boguée.")
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        print("ATTENTION : arbre Git modifié, l'expérience ne sera pas exactement reproductible.\n" + dirty)

    t0 = time.monotonic()
    engine = [sys.executable, "-m", "blackbox", "run", "--target", "targets/booking.toml", "--seed", str(a.seed),
              "--fuzz-examples", str(a.fuzz_examples), "--replays", str(a.replays)]
    code = subprocess.run(engine + ["--out", str(run_dir)], cwd=ROOT).returncode
    if code != 0:
        sys.exit(f"le moteur a échoué (code {code}) — voir {run_dir / 'journal.jsonl'}")
    check_dir = ROOT / "runs" / f"{a.id}-plancheck"
    subprocess.run(engine + ["--out", str(check_dir), "--plan-only"], cwd=ROOT, check=True,
                   stdout=subprocess.DEVNULL)
    engine_wall = time.monotonic() - t0
    meta = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))["meta"]
    m = evaluate(run_dir, check_dir / "plan.json", extra_duration_s=engine_wall - meta["duration_s"])

    dest = ROOT / "docs" / "experiments"
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(run_dir / "evaluation" / "report.md", dest / f"{a.id}-evaluation.md")
    shutil.copy(run_dir / "engine_report.md", dest / f"{a.id}-moteur.md")
    shutil.copy(run_dir / "evaluation" / "metrics.json", dest / f"{a.id}-metrics.json")
    print()
    for cid, c in m["criteria"].items():
        print(f"{cid} {c['label']:<50} {c['value']:<20} {'OK' if c['ok'] else 'ÉCHEC'}")
    print(f"\nRapports archivés dans {dest}")


if __name__ == "__main__":
    main()
