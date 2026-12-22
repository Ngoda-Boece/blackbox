"""Rapport du moteur (sans vérité terrain : il ne sait pas quels défauts existent)."""
from collections import Counter


def engine_report(meta, scenarios, results, findings, fuzz_stats) -> str:
    status = Counter(r["outcome"] for r in results.values())
    executed = status["passed"] + status["failed"]
    not_executed = [s for s in scenarios if results.get(s["id"], {}).get("outcome") in
                    (None, "error", "inconclusive", "skipped")]
    confirmed = [f for f in findings if f["status"] == "confirmed"]
    suspected = [f for f in findings if f["status"] == "suspected"]
    L = [f"# Rapport BLACKBOX — {meta['run_id']}", "",
         f"- Cible : {meta['target']}", f"- Commit : `{meta['git_commit']}`{' (arbre modifié)' if meta['git_dirty'] else ''}",
         f"- Graine : {meta['seed']} — empreinte du plan : `{meta['plan_hash'][:16]}`",
         f"- Durée : {meta['duration_s']:.0f} s", "",
         "## Synthèse", "", "| Mesure | Valeur |", "|---|---|",
         f"| Scénarios (générateur + Hypothesis) | {len(scenarios)} |",
         f"| Exécutés (passed + failed) | {executed} |",
         f"| — dont conformes | {status['passed']} |", f"| — dont en échec | {status['failed']} |",
         f"| Non exécutés (error / inconclusive / skipped) | {len(not_executed)} |",
         f"| Bugs confirmés | {len(confirmed)} |", f"| Suspicions | {len(suspected)} |",
         f"| Tests de régression générés | {sum(1 for f in confirmed if f.get('regression_test'))} |", ""]
    L += ["## Bugs confirmés", ""]
    for f in confirmed:
        L += _finding(f)
    L += ["## Suspicions (non confirmées)", ""]
    if not suspected:
        L.append("Aucune.")
    for f in suspected:
        L += _finding(f)
    L += ["", "## Scénarios non exécutés", ""]
    if not not_executed:
        L.append("Aucun.")
    for s in not_executed:
        r = results.get(s["id"], {})
        L.append(f"- **{s['id']}** {s['title']} — `{r.get('outcome', 'skipped')}` : {r.get('reason', '')}")
    L += ["", "## Recherche par propriétés (Hypothesis)", "", "| Critère | Point d'entrée | Exemples | Contre-exemple |",
          "|---|---|---|---|"]
    for st in fuzz_stats:
        ce = f"`{st['counterexample']}`" if st["counterexample"] else (f"⚠ non testé : {st['error']}" if st.get("error") else "—")
        L.append(f"| {st['criterion']} | {st['endpoint']} | {st['examples']} | {ce} |")
    L += ["", "## Tous les scénarios", "", "| ID | Stratégie | Critères | Titre | Résultat |", "|---|---|---|---|---|"]
    for s in scenarios:
        L.append(f"| {s['id']} | {s['strategy']} | {', '.join(s['criteria'])} | {s['title']} | "
                 f"{results.get(s['id'], {}).get('outcome', 'skipped')} |")
    return "\n".join(L) + "\n"


def _finding(f):
    out = [f"### {f['id']} — {f['criterion']} — {f['title']}", "",
           f"- Statut : **{f['status']}** ({f['confirmation']})",
           f"- Point d'entrée : `{f['endpoint']}` — scénario {f['scenario_id']}",
           f"- Attendu : {f['expected']}", f"- Observé : {f['observed']}"]
    if f.get("regression_test"):
        out.append(f"- Test de régression : `{f['regression_test']}`")
    out += ["- Étapes pour reproduire :"] + [f"  {i}. {s}" for i, s in enumerate(f["repro"], 1)] + [""]
    return out
