"""Recherche de contre-exemples par propriétés (Hypothesis) sur les API découvertes.

Chaque propriété correspond à un critère AC. Hypothesis cherche puis réduit (shrink) un
contre-exemple ; celui-ci est converti en scénario DSL et passe ensuite par la même
confirmation (rejouées en environnement neuf) que les scénarios générés.
L'API est à état (les réservations s'accumulent) : si Hypothesis signale une réduction
non reproductible (Flaky), on garde le plus petit échec réellement observé.
"""
from datetime import date, timedelta

from hypothesis import HealthCheck, given, seed as hseed, settings, strategies as st

from .executor import AppView
from .generator import check, reg
from .model import auth_semantics, rel, resolve_dates
from .oracles import expected_total
from .target import AppInstance


def _strategies(view: AppView, spec):
    year = date.today().year
    raw_date = st.one_of(
        st.builds(lambda y, m, d: f"{y:04d}-{m:02d}-{d:02d}",
                  st.integers(year + 1, year + 2), st.integers(1, 13), st.integers(1, 32)),
        st.text(alphabet="0123456789-/", max_size=11),
    )
    rel_pair = st.tuples(st.integers(-3, 90), st.integers(-2, spec.max_nights + 3)).map(
        lambda t: (rel(t[0]), rel(t[0] + t[1])))
    pair = st.one_of(rel_pair, rel_pair, st.tuples(raw_date, raw_date))
    guests = st.one_of(st.integers(-1, 8), st.sampled_from(["", "abc", "2.5"]))
    codes = st.sampled_from([None, *sorted(spec.promo_codes), "INCONNU"])
    rooms = st.sampled_from([r["id"] for r in view.rooms])
    return pair, guests, codes, rooms


def _nights(body, roles):
    try:
        b = resolve_dates(body)
        return (date.fromisoformat(b[roles["end"]]) - date.fromisoformat(b[roles["start"]])).days
    except (KeyError, TypeError, ValueError):
        return None


def _properties(view: AppView, spec):
    roles = view.roles
    caps = {r["id"]: r for r in view.rooms}
    today = date.today

    def created(res):
        return res["status"] in (200, 201) and isinstance(res["json"], dict) and "id" in res["json"]

    def ac02(body, res):
        n = _nights(body, roles)
        return not created(res) or (n is not None and spec.min_nights <= n <= spec.max_nights)

    def ac03(body, res):
        if not created(res):
            return True
        return date.fromisoformat(res["json"][roles["start"]]) >= today()

    def ac04(body, res):
        if not created(res):
            return True
        g = res["json"].get(roles["quantity"])
        return isinstance(g, int) and 1 <= g <= caps[body["room_id"]]["capacity"]

    def ac06(body, res):
        if not created(res):
            return True
        n = _nights(body, roles)
        exp = expected_total(spec, caps[body["room_id"]]["price_cents"], n, body.get(roles.get("code", "")))
        total = next((v for k, v in res["json"].items() if "total" in k), None)
        return total == exp

    props = []
    if view.api_create:
        p = view.api_create["path"]
        props += [("AC-01", "POST", p, lambda b, r: r["status"] < 500), ("AC-02", "POST", p, ac02),
                  ("AC-03", "POST", p, ac03), ("AC-04", "POST", p, ac04), ("AC-06", "POST", p, ac06)]
    for a in view.api_dated:
        props.append(("AC-01", "GET", a["path"], lambda b, r: r["status"] < 500))
    return props


def _body(case, roles, method):
    (start, end), guests, code, room = case
    body = {"room_id": room, roles["start"]: start, roles["end"]: end}
    if method == "POST" and "quantity" in roles:
        body[roles["quantity"]] = guests
    if code is not None and "code" in roles:
        body[roles["code"]] = code
    return body


def _scenario(criterion, method, path, body, view, spec, index):
    roles = view.roles
    sid = f"H{index:03d}"
    if method == "POST":
        steps = [reg("alice", tag=sid.lower()),
                 {"op": "api", "actor": "alice", "method": "POST", "path": path, "json": body}]
        if criterion == "AC-06":
            nights = _nights(body, roles)
            checks = [check("AC-06", "price", 1, "prix conforme à la formule", room=body["room_id"],
                            nights=nights, code=body.get(roles.get("code", "")))]
        else:
            checks = [check(criterion, "rejected", 1, "requête refusée (4xx)")]
    else:
        steps = [{"op": "api", "actor": "visiteur", "method": "GET", "path": path, "params": body}]
        checks = []
    for i, c in enumerate(checks, 1):
        c["id"] = f"c{i}"
    return {"id": sid, "title": f"Contre-exemple Hypothesis {criterion} sur {method} {path}",
            "strategy": "property-based", "criteria": [criterion], "origin": "hypothesis",
            "steps": steps, "checks": checks}


def search(playwright, target, model, store, seed=42, max_examples=60):
    view = AppView(model)
    if not (view.rooms and view.roles and (view.api_create or view.api_dated)):
        store.log("fuzz", "aucune API exploitable : recherche par propriétés non exécutée", level="warn")
        return [], []
    pair, guests, codes, rooms = _strategies(view, target.spec)
    scenarios, stats = [], []
    for criterion, method, path, prop in _properties(view, target.spec):
        failures, examples = [], [0]
        with AppInstance(target, store.run_dir / "server_logs" / f"fuzz-{criterion}-{method}.log") as app:
            req = playwright.request.new_context(base_url=app.base_url)
            reg_form = view.register
            if method == "POST":
                r = auth_semantics(reg_form)
                signup = req.post(reg_form["action"], form={r["email"]: "fuzz@example.test", r["password"]: "Motdepasse-123",
                                                            r.get("name", "name"): "Fuzz"})
                if not signup.ok:  # sans compte, tout est refusé et chaque propriété semblerait respectée
                    store.error("fuzz", f"inscription refusée ({signup.status}) : {criterion} {method} {path} non testé")
                    stats.append({"criterion": criterion, "endpoint": f"{method} {path}", "examples": 0,
                                  "counterexample": None, "observed": None, "error": f"inscription refusée ({signup.status})"})
                    req.dispose()
                    continue

            @hseed(seed)
            @settings(max_examples=max_examples, deadline=None, database=None,
                      suppress_health_check=list(HealthCheck), print_blob=False)
            @given(st.tuples(pair, guests, codes, rooms))
            def prop_test(case):
                examples[0] += 1
                body = _body(case, view.roles, method)
                concrete = resolve_dates(body)
                if method == "POST":
                    resp = req.post(path, data=concrete)
                else:
                    resp = req.get(path, params={k: str(v) for k, v in concrete.items() if v is not None})
                try:
                    j = resp.json()
                except Exception:
                    j = None
                res = {"status": resp.status, "json": j}
                if not prop(body, res):
                    failures.append((body, res))
                    raise AssertionError(f"{criterion} violé : {body} -> {res}")

            error = None
            try:
                prop_test()
            except Exception as exc:  # AssertionError, Flaky, ExceptionGroup…
                if not failures:
                    error = f"{type(exc).__name__} : recherche interrompue"
                    store.error("fuzz", f"propriété {criterion} {method} {path} : erreur", exc)
            req.dispose()
        found = failures[-1] if failures else None
        stats.append({"criterion": criterion, "endpoint": f"{method} {path}", "examples": examples[0],
                      "counterexample": found[0] if found else None,
                      "observed": found[1] if found else None, **({"error": error} if error else {})})
        store.log("fuzz", f"{criterion} {method} {path} : {examples[0]} exemples, "
                  f"{'contre-exemple ' + str(found[0]) if found else error or 'aucun contre-exemple'}")
        if found:
            scenarios.append(_scenario(criterion, method, path, found[0], view, target.spec, len(scenarios) + 1))
    return scenarios, stats
