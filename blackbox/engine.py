"""Orchestration : exploration → génération → exécution isolée → confirmation → régression → rapport."""
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from . import fuzz, guard
from .dsl import describe
from .executor import Runner
from .explorer import Explorer
from .generator import generate, plan_hash
from .regression import write_tests
from .report import engine_report
from .store import RunStore
from .target import load_target


def _dump(path: Path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


class Engine:
    def __init__(self, args, out: Path, meta: dict):
        self.args, self.out, self.meta = args, out, meta
        self.store = RunStore(out)
        self.target = load_target(args.target)
        self.results, self.findings, self.scenarios = {}, [], []

    # ----------------------------------------------------------- confirmation
    def execute(self, runner, scenario):
        s = self.store
        s.log("execute", f"{scenario['id']} {scenario['title']}")
        res = runner.run(scenario, attempt=1)
        s.add_execution(scenario["id"], 1, res)
        self.results[scenario["id"]] = res
        if res["outcome"] == "error":
            s.error("execute", f"{scenario['id']} non exécuté : {res['reason']}", traceback=res.get("traceback"))
        elif res["outcome"] == "inconclusive":
            s.log("execute", f"{scenario['id']} non concluant : {res['reason']}", level="warn")
        for slow in res["slow_steps"]:
            self._heuristic("HEUR-slow", scenario, f"étape {slow['step']} lente ({slow['duration_s']} s)")
        for ce in res["console_errors"]:
            self._heuristic("HEUR-console", scenario, f"erreur console sur {ce['url']} : {ce['text']}")
        failed = [c for c in res["checks"] if c["verdict"] == "failed"]
        if not failed:
            s.set_scenario_status(scenario["id"], res["outcome"], res["reason"])
            return
        replays = []
        for k in range(2, 2 + self.args.replays):
            r = runner.run(scenario, attempt=k)
            s.add_execution(scenario["id"], k, r)
            replays.append(r)
        for c in failed:
            reproduced = sum(1 for r in replays if any(x["id"] == c["id"] and x["verdict"] == "failed"
                                                       for x in r["checks"]))
            confirmed = bool(replays) and reproduced == len(replays)  # sans rejeu, rien n'est confirmé
            self._add_finding(scenario, res, c, "confirmed" if confirmed else "suspected",
                              f"reproduit {1 + reproduced}/{1 + len(replays)} exécutions en environnement neuf")
        s.set_scenario_status(scenario["id"], "failed",
                              "; ".join(f"{c['criterion']} {c['endpoint']}" for c in failed))

    def _add_finding(self, scenario, res, c, status, confirmation):
        fid = f"F-{len(self.findings) + 1:03d}"
        f = {"id": fid, "scenario_id": scenario["id"], "check_id": c["id"], "criterion": c["criterion"],
             "endpoint": c["endpoint"], "status": status, "confirmation": confirmation,
             "title": scenario["title"], "expected": c["expected"], "observed": c["observed"],
             "origin": scenario.get("origin", "generator"),
             "repro": [describe(st["step"]) for st in res["steps"][: c["step"] + 1]],
             "steps_resolved": [st["step"] for st in res["steps"][: c["step"] + 1]]}
        self.findings.append(f)
        self.store.add_finding(f)
        self.store.log("finding", f"{fid} [{status}] {c['criterion']} {c['endpoint']} — {scenario['title']}",
                       level="warn")

    def _heuristic(self, kind, scenario, message):
        if any(f["criterion"] == kind and f["observed"] == message for f in self.findings):
            return
        f = {"id": f"F-{len(self.findings) + 1:03d}", "scenario_id": scenario["id"] if scenario else "exploration",
             "check_id": None, "criterion": kind, "endpoint": None, "status": "suspected",
             "confirmation": "oracle heuristique (non lié à un critère d'acceptation)",
             "title": "Signal heuristique", "expected": "aucun signal anormal", "observed": message,
             "origin": "heuristic", "repro": []}
        self.findings.append(f)
        self.store.add_finding(f)
        self.store.log("finding", f"{f['id']} [suspected] {kind} — {message}", level="warn")

    # -------------------------------------------------------------------- run
    def run(self) -> int:
        a, s, t0 = self.args, self.store, time.monotonic()
        s.log("run", f"démarrage — cible {self.target.name}, graine {a.seed}", **self.meta)
        logs = self.out / "server_logs"
        logs.mkdir(exist_ok=True)
        fuzz_stats = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=not a.headed)
            try:
                model = Explorer(browser, self.target, s).run()
                _dump(self.out / "model.json", model)
                for h in model["heuristics"]:
                    self._heuristic("HEUR-link", None, f"{h['path']} -> {h['status']} ({h['phase']})")
                for ce in model["console_errors"]:
                    self._heuristic("HEUR-console", None, f"{ce['url']} : {ce['text']}")

                plan = generate(model, self.target.spec, a.seed)
                self.meta["plan_hash"] = plan_hash(plan)
                _dump(self.out / "plan.json", {"seed": a.seed, "hash": self.meta["plan_hash"], "scenarios": plan})
                s.log("generate", f"{len(plan)} scénarios générés (empreinte {self.meta['plan_hash'][:16]})")
                for sc in plan:
                    s.add_scenario(sc)
                self.scenarios = list(plan)
                if a.plan_only:
                    return 0

                runner = Runner(browser, self.target, model, s, logs)
                budget = a.max_scenarios or len(plan)
                for sc in plan[budget:]:
                    self.results[sc["id"]] = {"outcome": "skipped", "reason": "budget --max-scenarios atteint"}
                    s.set_scenario_status(sc["id"], "skipped", "budget --max-scenarios atteint")
                for sc in plan[:budget]:
                    self.execute(runner, sc)

                if a.fuzz_examples > 0:
                    hyp, fuzz_stats = fuzz.search(pw, self.target, model, s, a.seed, a.fuzz_examples)
                    for sc in hyp:
                        s.add_scenario(sc)
                        self.scenarios.append(sc)
                        self.execute(runner, sc)
            finally:
                browser.close()

        by_id = {sc["id"]: sc for sc in self.scenarios}
        tests = write_tests(self.out, self.findings, by_id, self.out / "model.json")
        for f in self.findings:
            self.store.add_finding(f)
        s.log("regression", f"{len(tests)} tests de régression générés dans {self.out / 'regression'}")

        self.meta.update(duration_s=time.monotonic() - t0, target=self.target.name,
                         isolation_violations=list(guard.violations))
        _dump(self.out / "findings.json", self.findings)
        _dump(self.out / "results.json", {"meta": self.meta, "fuzz": fuzz_stats,
                                          "scenarios": [{"id": sc["id"], "title": sc["title"],
                                                         "strategy": sc["strategy"], "criteria": sc["criteria"],
                                                         "origin": sc.get("origin"),
                                                         "outcome": self.results.get(sc["id"], {}).get("outcome", "skipped"),
                                                         "reason": self.results.get(sc["id"], {}).get("reason", "")}
                                                        for sc in self.scenarios]})
        (self.out / "engine_report.md").write_text(
            engine_report(self.meta, self.scenarios, self.results, self.findings, fuzz_stats), encoding="utf-8")
        s.set_meta("meta", self.meta)
        confirmed = sum(f["status"] == "confirmed" for f in self.findings)
        s.log("run", f"fin : {len(self.scenarios)} scénarios, {confirmed} bugs confirmés, "
                     f"{len(self.findings) - confirmed} suspicions")
        done = sum(r["outcome"] in ("passed", "failed") for r in self.results.values())
        lost = len(self.scenarios) - done
        if lost:
            s.log("run", f"{lost}/{len(self.scenarios)} scénarios sans résultat (erreur, non concluant ou budget) : "
                         "l'absence de bug n'y est pas démontrée", level="warn")
        if self.scenarios and not done:
            s.log("run", "aucun scénario n'a pu être exécuté : ce rapport ne dit rien de la cible", level="error")
        s.close()
        return 0 if done or not self.scenarios else 2


def run_engine(args, out: Path, meta: dict) -> int:
    if (out / "blackbox.db").exists():
        raise SystemExit(f"{out} contient déjà une exécution : les constats se mélangeraient. Choisissez un autre --out.")
    engine = Engine(args, out, meta)
    try:
        return engine.run()
    except Exception as exc:
        engine.store.error("run", "échec de l'exécution du moteur", exc)
        raise
