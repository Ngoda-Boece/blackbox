"""Oracles : confrontent les observations aux critères d'acceptation explicites (spec/SPEC.md).

Tous les oracles de ce module sont *stricts* (dérivés d'un critère AC). Les signaux
heuristiques (console, liens cassés, lenteur) sont traités à part et ne produisent
que des suspicions.
"""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

CRITERIA = {
    "AC-01": "Aucune réponse 5xx ; entrée invalide refusée en 4xx",
    "AC-02": "Départ strictement après l'arrivée, 1 à 30 nuits",
    "AC-03": "Arrivée ≥ aujourd'hui, vérifiée côté serveur",
    "AC-04": "1 ≤ voyageurs ≤ capacité",
    "AC-05": "Pas de chevauchement de réservations actives",
    "AC-06": "Prix = nuits × prix × (1 − remise) × 1,10",
    "AC-07": "Code promo utilisable une fois par compte",
    "AC-08": "Une annulation libère les dates",
    "AC-09": "Pas d'accès ni d'annulation sur la réservation d'autrui",
    "AC-10": "Texte saisi affiché littéralement",
    "AC-11": "Réserver/annuler exige d'être connecté",
    "AC-12": "Email unique à l'inscription",
    "AC-13": "Mauvais mot de passe refusé",
    "AC-14": "Une demande valide est acceptée",
}


def expected_total(spec, price_cents: int, nights: int, code: str | None) -> int:
    discount = spec.promo_codes.get((code or "").strip().upper(), Decimal(0))
    total = Decimal(nights * price_cents) * (1 - discount) * (1 + spec.tax_rate)
    return int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _nights(obs, args, roles):
    if args.get("nights") is not None:
        return args["nights"]
    rec = obs.get("record") or {}
    try:
        return (date.fromisoformat(rec[roles["end"]]) - date.fromisoformat(rec[roles["start"]])).days
    except (KeyError, TypeError, ValueError):
        return None


def _fmt(obs):
    parts = [f"statut HTTP {obs.get('status')}"]
    if obs.get("created"):
        parts.append(f"ressource créée (id {obs.get('reservation_id')})")
    elif "created" in obs:
        parts.append("aucune ressource créée")
    if obs.get("blocked_by_client"):
        parts.append("soumission bloquée par le navigateur")
    if obs.get("alerts"):
        parts.append(f"message : {' | '.join(obs['alerts'])}")
    if obs.get("error"):
        parts.append(f"erreur : {obs['error']}")
    return ", ".join(parts)


def evaluate(scenario: dict, steps: list[dict], ctx: dict) -> list[dict]:
    """`steps` : liste d'observations (index = numéro d'étape). `ctx` : spec, rooms, roles."""
    results = []
    for chk in scenario.get("checks", []):
        res = {"id": chk["id"], "criterion": chk["criterion"], "kind": chk["kind"], "step": chk["step"],
               "expected": chk.get("expect", ""), "endpoint": None, "verdict": "inconclusive", "observed": ""}
        if chk["step"] >= len(steps) or steps[chk["step"]] is None:
            res["observed"] = "étape non exécutée"
            results.append(res)
            continue
        obs = steps[chk["step"]]
        res["endpoint"] = obs.get("endpoint")
        if chk["kind"] == "no_markup" and (obs.get("status") is None or obs["status"] >= 400):
            # Page d'erreur : l'absence du balisage n'y prouve rien.
            res["observed"] = _fmt(obs) + " (page non affichée, injection non vérifiable)"
            results.append(res)
            continue
        ok, observed = _judge(chk, obs, ctx)
        res["verdict"] = "passed" if ok else "failed"
        res["observed"] = observed
        results.append(res)
    for i, obs in enumerate(steps):
        if obs is not None and obs.get("status") is not None and obs["status"] >= 500:
            results.append({"id": f"auto-5xx-s{i}", "criterion": "AC-01", "kind": "no_server_error",
                            "step": i, "endpoint": obs.get("endpoint"), "verdict": "failed",
                            "expected": "statut < 500 (entrée invalide → 4xx)", "observed": _fmt(obs)})
    return results


def _judge(chk, obs, ctx):
    kind, args = chk["kind"], chk.get("args", {})
    if kind == "created":
        return bool(obs.get("created")), _fmt(obs)
    if kind == "rejected":
        return not obs.get("created"), _fmt(obs)
    if kind == "denied":
        status = obs.get("status") or 0
        location = obs.get("location") or ""
        denied = status in (401, 403, 404) or (300 <= status < 400 and "login" in location)
        return denied and not obs.get("created"), _fmt(obs) + (f", redirection vers {location}" if location else "")
    if kind == "logged_in":
        return obs.get("logged_in") == args["expected"], _fmt(obs) + f", connecté={obs.get('logged_in')}"
    if kind == "record_status":
        actual = (obs.get("json") or {}).get("status")
        return actual == args["expected"], _fmt(obs) + f", statut de la réservation={actual!r}"
    if kind == "no_markup":
        return not obs.get("marker_found"), _fmt(obs) + (
            f", élément injecté #{obs.get('marker')} présent dans le DOM" if obs.get("marker_found")
            else ", texte affiché littéralement")
    if kind in ("price", "not_discounted"):
        # Un devis (GET) n'a pas à créer de ressource : seul compte le total renvoyé.
        if not obs.get("created") and obs.get("total_cents") is None:
            if kind == "not_discounted":
                return True, _fmt(obs) + " (code refusé : conforme)"
            return False, _fmt(obs) + " (impossible de vérifier le prix)"
        room = next(r for r in ctx["rooms"] if r["id"] == args["room"])
        nights = _nights(obs, args, ctx["roles"])
        code = None if kind == "not_discounted" else args.get("code")
        expected = expected_total(ctx["spec"], room["price_cents"], nights, code)
        actual = obs.get("total_cents")
        return actual == expected, f"total observé {actual} centimes, attendu {expected} ({nights} nuit(s) × " \
                                   f"{room['price_cents']} c, code={code})"
    raise ValueError(f"oracle inconnu : {kind}")
