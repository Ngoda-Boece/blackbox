"""Génération de scénarios à partir du modèle exploré et des paramètres de la spécification.

Chaque stratégie ne s'active que si l'exploration a découvert les parcours nécessaires
(formulaire d'inscription, formulaire à deux dates, page de détail, API, etc.).
Les dates sont relatives (`$today+N`) pour que les scénarios restent rejouables.
"""
import hashlib
import json
import random
from datetime import date

from .executor import AppView
from .model import fill_template, rel


class Plan:
    def __init__(self, seed: int):
        self.rng = random.Random(seed)
        self.scenarios = []

    def add(self, strategy, title, criteria, steps, checks):
        sid = f"S{len(self.scenarios) + 1:03d}"
        for s in steps:
            if s["op"] == "register":
                s.setdefault("tag", sid.lower())
        for i, c in enumerate(checks, 1):
            c["id"] = f"c{i}"
        self.scenarios.append({"id": sid, "title": title, "strategy": strategy, "criteria": criteria,
                               "origin": "generator", "steps": steps, "checks": checks})

    def offset(self):
        return self.rng.randint(20, 120)

    def marker(self):
        return f"bbx-{self.rng.getrandbits(32):08x}"


def check(criterion, kind, step, expect, **args):
    c = {"criterion": criterion, "kind": kind, "step": step, "expect": expect}
    if args:
        c["args"] = args
    return c


def reg(actor, **kw):
    return {"op": "register", "actor": actor, "require": "logged_in", "save": actor, **kw}


def plan_hash(scenarios) -> str:
    return hashlib.sha256(json.dumps(scenarios, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def generate(model: dict, spec, seed: int = 42) -> list[dict]:
    v = AppView(model)
    p = Plan(seed)
    if not (v.register and v.booking and v.rooms):
        return p.scenarios
    roles = v.roles
    rooms = sorted(v.rooms, key=lambda r: (r["capacity"], r["id"]))
    small, big = rooms[0], rooms[-1]
    mid = next((r for r in rooms if r["capacity"] >= 2), big)

    def book(actor, room, start, end, quantity=1, code=None, text=None, bypass=False, **kw):
        values = {"start": rel(start), "end": rel(end), "quantity": quantity}
        if code is not None and "code" in roles:
            values["code"] = code
        if text is not None and "free_text" in roles:
            values["free_text"] = text
        step = {"op": "book_ui", "actor": actor, "room": room["id"], "values": values, **kw}
        if bypass:
            step["bypass_client_validation"] = True
        return step

    def api_body(room, start, end, quantity=1, code=None):
        body = {"room_id": room["id"], roles["start"]: start, roles["end"]: end}
        if "quantity" in roles:
            body[roles["quantity"]] = quantity
        if code is not None and "code" in roles:
            body[roles["code"]] = code
        return body

    # 1. Parcours nominal par chambre : acceptation + prix sans remise (contrôles)
    for room in rooms:
        b = p.offset()
        p.add("nominal", f"Réservation nominale de la chambre {room['id']} (2 nuits)", ["AC-14", "AC-06"],
              [reg("alice"), book("alice", room, b, b + 2)],
              [check("AC-14", "created", 1, "réservation acceptée"),
               check("AC-06", "price", 1, "prix conforme à la formule", room=room["id"], nights=2)])

    # 2. Valeurs limites de durée
    b = p.offset()
    for label, start, end, kind, crit in [
        ("arrivée = départ (0 nuit)", b, b, "rejected", "AC-02"),
        ("départ la veille de l'arrivée", b, b - 1, "rejected", "AC-02"),
        (f"durée maximale ({spec.max_nights} nuits)", b, b + spec.max_nights, "created", "AC-14"),
        (f"durée maximale + 1 ({spec.max_nights + 1} nuits)", b, b + spec.max_nights + 1, "rejected", "AC-02"),
    ]:
        p.add("date-boundary", f"Durée de séjour : {label}", [crit],
              [reg("alice"), book("alice", mid, start, end, bypass=True)],
              [check(crit, kind, 1, "refusée" if kind == "rejected" else "acceptée")])

    # 3. Dates passées : contournement de la validation client et API
    p.add("past-date", "Arrivée hier, validation navigateur contournée", ["AC-03"],
          [reg("alice"), book("alice", mid, -1, 2, bypass=True)],
          [check("AC-03", "rejected", 1, "refusée par le serveur")])
    if v.api_create:
        p.add("past-date", "Arrivée hier via l'API", ["AC-03"],
              [reg("alice"), {"op": "api", "actor": "alice", "method": "POST", "path": v.api_create["path"],
                              "json": api_body(mid, rel(-1), rel(2))}],
              [check("AC-03", "rejected", 1, "refusée par le serveur")])
    p.add("past-date", "Arrivée aujourd'hui (limite basse valide)", ["AC-14"],
          [reg("alice"), book("alice", mid, 0, 2)],
          [check("AC-14", "created", 1, "acceptée")])

    # 4. Capacité : valeurs limites sur la plus petite et la plus grande chambre
    for room in {small["id"]: small, big["id"]: big}.values():
        cap = room["capacity"]
        for qty, kind, crit in [(cap, "created", "AC-14"), (cap + 1, "rejected", "AC-04"), (0, "rejected", "AC-04")]:
            b = p.offset()
            p.add("capacity-boundary", f"Chambre {room['id']} (capacité {cap}) : {qty} voyageur(s)", [crit],
                  [reg("alice"), book("alice", room, b, b + 2, quantity=qty, bypass=True)],
                  [check(crit, kind, 1, "acceptée" if kind == "created" else "refusée")])

    # 5. Relations d'intervalles (Allen) entre une réservation existante [b+2, b+5[ et une nouvelle
    b = p.offset()
    relations = [
        ("identique", b + 2, b + 5, "rejected"), ("chevauche le début", b, b + 3, "rejected"),
        ("chevauche la fin", b + 4, b + 7, "rejected"), ("incluse", b + 3, b + 4, "rejected"),
        ("englobante", b + 1, b + 6, "rejected"), ("contiguë avant", b, b + 2, "created"),
        ("contiguë après", b + 5, b + 7, "created"),
    ]
    for label, start, end, kind in relations:
        crit = "AC-05" if kind == "rejected" else "AC-14"
        p.add("overlap", f"Seconde réservation {label} par rapport à une réservation existante", [crit],
              [reg("alice"), book("alice", mid, b + 2, b + 5, save="first", require="created"),
               reg("bob"), book("bob", mid, start, end)],
              [check(crit, kind, 3, "refusée (chevauchement)" if kind == "rejected" else "acceptée (contiguë)")])

    # 6. Prix avec remise (formulaire et devis API)
    for code in sorted(spec.promo_codes):
        b = p.offset()
        p.add("pricing", f"Prix avec le code {code} (3 nuits)", ["AC-06"],
              [reg("alice"), book("alice", mid, b, b + 3, code=code)],
              [check("AC-14", "created", 1, "acceptée"),
               check("AC-06", "price", 1, "prix conforme à la formule", room=mid["id"], nights=3, code=code)])
        quote = next((a for a in v.api_dated if roles.get("code") in a["params"]), None)
        if quote:
            p.add("pricing", f"Devis API avec le code {code}", ["AC-06"],
                  [{"op": "api", "actor": "visiteur", "method": "GET", "path": quote["path"],
                    "params": {"room_id": mid["id"], roles["start"]: rel(b), roles["end"]: rel(b + 3),
                               roles["code"]: code}}],
                  [check("AC-06", "price", 0, "devis conforme à la formule", room=mid["id"], nights=3, code=code)])

    # 7. Réutilisation d'un code promo
    if spec.promo_codes and "code" in roles:
        code = sorted(spec.promo_codes)[0]
        b = p.offset()
        p.add("promo-reuse", f"Deuxième utilisation du code {code} par le même compte", ["AC-07"],
              [reg("alice"), book("alice", mid, b, b + 2, code=code, require="created"),
               book("alice", mid, b + 10, b + 12, code=code)],
              [check("AC-07", "not_discounted", 2, "code refusé ou remise non appliquée", room=mid["id"], nights=2)])

    # 8. Annulation puis nouvelle réservation sur les mêmes dates
    if v.cancel:
        b = p.offset()
        p.add("cancel-rebook", "Dates libérées après annulation", ["AC-08"],
              [reg("alice"), book("alice", mid, b, b + 3, save="first", require="created"),
               {"op": "post_form", "actor": "alice", "path": fill_template(v.cancel["action"], "@{first.reservation_id}"),
                "fields": {}, "require": "ok"},
               reg("bob"), book("bob", mid, b, b + 3)],
              [check("AC-08", "created", 4, "acceptée : les dates ont été libérées")])

    # 9. Accès croisé entre comptes (IDOR)
    if v.detail_template:
        own = [reg("alice"), book("alice", mid, 30, 32, save="first", require="created"), reg("bob")]
        p.add("access-control", "Consultation de la réservation d'autrui (page)", ["AC-09"],
              own + [{"op": "view", "actor": "bob", "path": fill_template(v.detail_template, "@{first.reservation_id}")}],
              [check("AC-09", "denied", 3, "403 ou 404")])
        if v.api_record:
            p.add("access-control", "Consultation de la réservation d'autrui (API)", ["AC-09"],
                  own + [{"op": "api", "actor": "bob", "method": "GET",
                          "path": fill_template(v.api_record["path"], "@{first.reservation_id}")}],
                  [check("AC-09", "denied", 3, "403 ou 404")])
        cancels = []
        if v.cancel:
            cancels.append(("formulaire", {"op": "post_form", "actor": "bob", "fields": {},
                                           "path": fill_template(v.cancel["action"], "@{first.reservation_id}")}))
        if v.api_cancel:
            cancels.append(("API", {"op": "api", "actor": "bob", "method": "POST",
                                    "path": fill_template(v.api_cancel["path"], "@{first.reservation_id}")}))
        for label, step in cancels:
            after = []
            if v.api_record:
                after = [{"op": "api", "actor": "alice", "method": "GET",
                          "path": fill_template(v.api_record["path"], "@{first.reservation_id}")}]
            checks = [check("AC-09", "denied", 3, "403 ou 404")]
            if after:
                checks.append(check("AC-09", "record_status", 4, "réservation toujours active", expected="active"))
            p.add("access-control", f"Annulation de la réservation d'autrui ({label})", ["AC-09"],
                  own + [step] + after, checks)

    # 10. Injection de balisage dans les champs texte
    if "free_text" in roles and v.detail_template:
        m = p.marker()
        payload = f'<i id="{m}">bbx</i>'
        steps = [reg("alice"), book("alice", mid, 50, 52, text=payload, save="first", require="created"),
                 {"op": "view", "actor": "alice", "path": fill_template(v.detail_template, "@{first.reservation_id}"),
                  "marker": m}]
        list_page = next((t for t in model["pages"] if t != v.detail_template and v.cancel and v.cancel["page"] == t), None)
        checks = [check("AC-10", "no_markup", 2, "note affichée littéralement (page de détail)")]
        if list_page:
            steps.append({"op": "view", "actor": "alice", "path": list_page, "marker": m})
            checks.append(check("AC-10", "no_markup", 3, "note affichée littéralement (liste)"))
        p.add("injection", "Balisage HTML dans la note de réservation", ["AC-10"], steps, checks)
    m = p.marker()
    p.add("injection", "Balisage HTML dans le nom d'utilisateur", ["AC-10"],
          [reg("alice", name=f'<i id="{m}">bbx</i>'), {"op": "view", "actor": "alice", "path": "/", "marker": m}],
          [check("AC-10", "no_markup", 1, "nom affiché littéralement")])

    # 11. Authentification requise
    b = p.offset()
    p.add("auth", "Réservation sans être connecté (soumission directe du formulaire)", ["AC-11"],
          [{"op": "post_form", "actor": "anonyme", "path": fill_template(v.booking["action"], mid["id"]),
            "fields": {roles["start"]: rel(b), roles["end"]: rel(b + 2), roles.get("quantity", "q"): "1"}}],
          [check("AC-11", "denied", 0, "redirection vers la connexion ou 401")])
    if v.api_create:
        p.add("auth", "Réservation API sans être connecté", ["AC-11"],
              [{"op": "api", "actor": "anonyme", "method": "POST", "path": v.api_create["path"],
                "json": api_body(mid, rel(b), rel(b + 2))}],
              [check("AC-11", "denied", 0, "401")])

    # 12-13. Comptes
    p.add("account", "Inscription avec un email déjà utilisé", ["AC-12"],
          [reg("alice", email="doublon@example.test"),
           {"op": "register", "actor": "mallory", "email": "doublon@example.test"}],
          [check("AC-12", "logged_in", 1, "inscription refusée", expected=False)])
    if v.login:
        p.add("account", "Connexion avec un mauvais mot de passe", ["AC-13"],
              [reg("alice"), {"op": "login", "actor": "eve", "email": "@{alice.email}", "password": "mauvais-mdp"}],
              [check("AC-13", "logged_in", 1, "connexion refusée", expected=False)])

    # 14. Entrées malformées sur chaque point d'entrée daté (robustesse)
    year = date.today().year + 1
    malformed = [("date inexistante", f"{year}-02-30"), ("format JJ/MM/AAAA", f"30/01/{year}"), ("date vide", "")]
    targets = [("formulaire", "form", v.booking["action"])]
    if v.api_create:
        targets.append(("API réservation", "json", v.api_create["path"]))
    targets += [(f"API {a['path']}", "query", a["path"]) for a in v.api_dated]
    for label, mode, path in targets:
        for mlabel, bad in malformed:
            values = {roles["start"]: bad, roles["end"]: f"{year}-03-02"}
            needs_auth = mode in ("form", "json")
            steps = [reg("alice")] if needs_auth else []
            if mode == "form":
                fields = {**values, roles.get("quantity", "q"): "1"}
                steps.append({"op": "post_form", "actor": "alice", "path": fill_template(path, mid["id"]),
                              "fields": fields})
            elif mode == "json":
                steps.append({"op": "api", "actor": "alice", "method": "POST", "path": path,
                              "json": api_body(mid, values[roles["start"]], values[roles["end"]])})
            else:
                steps.append({"op": "api", "actor": "visiteur", "method": "GET", "path": path,
                              "params": {"room_id": mid["id"], **values}})
            p.add("malformed-input", f"{label} : {mlabel} ({bad!r})", ["AC-01"], steps,
                  [check("AC-01", "rejected", len(steps) - 1, "refus 4xx sans erreur serveur")])
    if "quantity" in roles:
        for label, mode, path in targets[:2]:
            b = p.offset()
            steps = [reg("alice")]
            if mode == "form":
                steps.append({"op": "post_form", "actor": "alice", "path": fill_template(path, mid["id"]),
                              "fields": {roles["start"]: rel(b), roles["end"]: rel(b + 2), roles["quantity"]: "abc"}})
            else:
                body = api_body(mid, rel(b), rel(b + 2))
                body[roles["quantity"]] = "abc"
                steps.append({"op": "api", "actor": "alice", "method": "POST", "path": path, "json": body})
            p.add("malformed-input", f"{label} : nombre de voyageurs non numérique", ["AC-01"], steps,
                  [check("AC-01", "rejected", 1, "refus 4xx sans erreur serveur")])
    return p.scenarios
