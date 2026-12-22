"""CLI du moteur BLACKBOX.

  python -m blackbox run --target targets/booking.toml --seed 42 --out runs/exp
  python -m blackbox run --plan-only ...   (exploration + génération, sans exécution)
"""
import argparse
import json
import platform
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from . import guard


def _git(*args):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""


def main(argv=None):
    ap = argparse.ArgumentParser(prog="blackbox", description="Moteur de découverte de bugs BLACKBOX")
    sub = ap.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="explorer, générer, exécuter, rapporter")
    run.add_argument("--target", default="targets/booking.toml")
    run.add_argument("--out", default=None, help="dossier de sortie (défaut : runs/<horodatage>)")
    run.add_argument("--seed", type=int, default=42)
    run.add_argument("--replays", type=int, default=2, help="rejouées de confirmation par échec")
    run.add_argument("--fuzz-examples", type=int, default=60, help="exemples Hypothesis par propriété (0 = désactivé)")
    run.add_argument("--max-scenarios", type=int, default=0, help="budget de scénarios générés (0 = illimité)")
    run.add_argument("--plan-only", action="store_true")
    run.add_argument("--headed", action="store_true", help="navigateur visible")
    args = ap.parse_args(argv)
    if min(args.replays, args.fuzz_examples, args.max_scenarios) < 0:
        ap.error("--replays, --fuzz-examples et --max-scenarios doivent être positifs ou nuls")

    guard.install()  # avant tout import susceptible de toucher au disque de la cible
    from .engine import run_engine

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    out = Path(args.out or f"runs/{run_id}")
    meta = {"run_id": out.name, "seed": args.seed, "git_commit": _git("rev-parse", "--short", "HEAD"),
            "git_dirty": bool(_git("status", "--porcelain")), "python": platform.python_version(),
            "argv": sys.argv, "started_at": datetime.now().isoformat(timespec="seconds")}
    t0 = time.monotonic()
    code = run_engine(args, out, meta)
    print(f"\nTerminé en {time.monotonic() - t0:.0f} s — résultats dans {out}")
    if guard.violations:
        print(f"VIOLATIONS D'ISOLATION : {guard.violations}", file=sys.stderr)
        return 3
    return code


if __name__ == "__main__":
    sys.exit(main())
