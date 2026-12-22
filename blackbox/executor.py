"""Exécution d'un scénario dans un environnement neuf (processus serveur + base + navigateur)."""
import json
import re
import time
import traceback
from urllib.parse import urlparse

from . import oracles
from .browser import LINKS_JS, locate_form, new_context
from .dsl import MissingReference, resolve_step
from .model import auth_semantics, booking_semantics, fill_template, path_template
from .target import AppInstance, is_allowed_url

LOGOUT_LINK = re.compile(r"logout|d[ée]connexion|sign.?out", re.I)
SLOW_STEP_S = 3.0
# Message émis par le navigateur pour toute réponse 4xx/5xx : un refus attendu n'est pas une erreur JS,
# et les 5xx sont déjà jugés par l'oracle strict AC-01.
BROWSER_NETWORK_MSG = "Failed to load resource"


class PreconditionFailed(Exception):
    pass


class AppView:
    """Vue du modèle d'exploration utile à l'exécution."""

    def __init__(self, model: dict):
        self.model = model
        forms = model["forms"].values()
        self.register = next((f for f in forms if f["role"] == "register"), None)
        self.login = next((f for f in forms if f["role"] == "login"), None)
        self.booking = next((f for f in forms if f["role"] == "booking"), None)
        self.cancel = next((f for f in forms if f["role"] == "cancel"), None)
        self.roles = booking_semantics(self.booking) if self.booking else {}
        self.detail_template = model.get("detail_template")
        self.rooms = model.get("rooms", [])
        api = {(a["method"], a["path"]): a for a in model.get("api", [])}
        self.api = api
        start, end = self.roles.get("start"), self.roles.get("end")
        self.api_create = next((a for (m, p), a in api.items() if m == "POST" and "<id>" not in p
                                and start in a["params"] and end in a["params"]), None)
        self.api_record = None
        if self.api_create:
            self.api_record = next((a for (m, p), a in api.items() if m == "GET"
                                    and p == self.api_create["path"] + "/<id>"), None)
        self.api_cancel = next((a for (m, p), a in api.items() if m == "POST" and "<id>" in p
                                and re.search(r"cancel|annul", p)), None)
        self.api_dated = [a for (m, p), a in api.items() if m == "GET" and start in a["params"]
                          and end in a["params"]]


def _total_cents(record):
    if not isinstance(record, dict):
        return None
    for k, v in record.items():
        if "total" in k and isinstance(v, (int, float)):
            return int(v) if "cent" in k else int(round(v * 100))
    return None


class _Actor:
    def __init__(self, ctx, page):
        self.ctx, self.page = ctx, page
        self.email = self.password = None
        self.console = []


class Runner:
    def __init__(self, browser, target, model: dict, store=None, log_dir=None):
        self.browser, self.target, self.store = browser, target, store
        self.view = AppView(model)
        self.log_dir = log_dir

    def log(self, *a, **k):
        if self.store:
            self.store.log(*a, **k)

    # ------------------------------------------------------------------ run
    def run(self, scenario: dict, attempt: int = 1) -> dict:
        t0 = time.monotonic()
        result = {"scenario_id": scenario["id"], "attempt": attempt, "steps": [], "checks": [],
                  "outcome": None, "reason": "", "console_errors": [], "slow_steps": []}
        observations = [None] * len(scenario["steps"])
        actors: dict[str, _Actor] = {}
        saved: dict[str, dict] = {}
        log_path = (self.log_dir / f"{scenario['id']}-a{attempt}.log") if self.log_dir else None
        try:
            with AppInstance(self.target, log_path) as app:
                self.base = app.base_url
                try:
                    for i, step in enumerate(scenario["steps"]):
                        concrete = resolve_step(step, saved)
                        ts = time.monotonic()
                        obs = self._do(concrete, actors)
                        obs["duration_s"] = round(time.monotonic() - ts, 3)
                        if obs["duration_s"] > SLOW_STEP_S:
                            result["slow_steps"].append({"step": i, "duration_s": obs["duration_s"]})
                        observations[i] = obs
                        result["steps"].append({"index": i, "step": concrete, "obs": obs})
                        if step.get("save"):
                            saved[step["save"]] = obs
                        self._require(step, obs, i)
                except (PreconditionFailed, MissingReference) as exc:
                    result["outcome"], result["reason"] = "inconclusive", str(exc)
                finally:
                    for a in actors.values():
                        result["console_errors"] += a.console
                        a.ctx.close()
        except Exception as exc:  # erreur d'infrastructure ou du moteur : scénario non exécuté
            result["outcome"] = "error"
            result["reason"] = f"{type(exc).__name__}: {exc}"
            result["traceback"] = traceback.format_exc()
        ctx = {"spec": self.target.spec, "rooms": self.view.rooms, "roles": self.view.roles}
        result["checks"] = oracles.evaluate(scenario, observations, ctx)
        failed = [c for c in result["checks"] if c["verdict"] == "failed"]
        if failed:
            result["outcome"] = "failed"
        elif result["outcome"] is None:
            unclear = [c for c in result["checks"] if c["verdict"] == "inconclusive"]
            result["outcome"] = "inconclusive" if unclear else "passed"
            if unclear:
                result["reason"] = f"vérification impossible : {unclear[0]['observed']}"
        result["duration_s"] = round(time.monotonic() - t0, 3)
        return result

    @staticmethod
    def _require(step, obs, i):
        need = step.get("require")
        if need == "created" and not obs.get("created"):
            raise PreconditionFailed(f"précondition non remplie à l'étape {i} : création refusée "
                                     f"(statut {obs.get('status')}, {obs.get('alerts') or obs.get('json')})")
        if need == "logged_in" and not obs.get("logged_in"):
            raise PreconditionFailed(f"précondition non remplie à l'étape {i} : connexion impossible")
        if need == "ok" and not (obs.get("status") or 0) < 400:
            raise PreconditionFailed(f"précondition non remplie à l'étape {i} : statut {obs.get('status')}")

    # ---------------------------------------------------------------- steps
    def _actor(self, actors, name) -> _Actor:
        if name not in actors:
            ctx = new_context(self.browser, self.target, self.store)
            ctx.set_default_timeout(10_000)
            page = ctx.new_page()
            a = _Actor(ctx, page)
            page.on("console", lambda m: m.type == "error" and not m.text.startswith(BROWSER_NETWORK_MSG)
                    and a.console.append({"actor": name, "url": page.url, "text": m.text}))
            page.on("pageerror", lambda e: a.console.append({"actor": name, "url": page.url, "text": str(e)}))
            actors[name] = a
        return actors[name]

    def _url(self, path):
        url = self.base + path
        if not is_allowed_url(url, self.target.allowed_hosts):
            raise PermissionError(f"URL hors périmètre : {url}")
        return url

    def _do(self, step, actors) -> dict:
        op = step["op"]
        a = self._actor(actors, step.get("actor", "anonyme"))
        handler = getattr(self, f"_op_{op}", None)
        if handler is None:
            raise ValueError(f"opération inconnue : {op}")
        obs = handler(a, step)
        obs["op"] = op
        return obs

    def _logged_in(self, page):
        return any(LOGOUT_LINK.search(l["href"] + l["text"]) for l in page.evaluate(LINKS_JS))

    def _submit_form(self, page, action, values):
        form = locate_form(page, action)
        for name, value in values.items():
            form.locator(f"[name='{name}']").fill("" if value is None else str(value))
        with page.expect_response(lambda r: r.request.method == "POST"
                                  and path_template(r.url) == action) as info:
            form.locator("[type=submit]").first.click()
        page.wait_for_load_state()
        return info.value.status

    def _op_register(self, a, step):
        f = self.view.register
        roles = auth_semantics(f)
        a.email = step.get("email") or f"{step['actor']}-{step.get('tag', 'x')}@example.test".lower()
        a.password = step.get("password") or "Motdepasse-123"
        a.page.goto(self._url(f["page"]))
        values = {roles["email"]: a.email, roles["password"]: a.password}
        if "name" in roles:
            values[roles["name"]] = step.get("name") or step["actor"].capitalize()
        status = self._submit_form(a.page, f["action"], values)
        return {"endpoint": f["action"], "status": status, "logged_in": self._logged_in(a.page),
                "email": a.email, "url": a.page.url, "alerts": a.page.locator("[role=alert]").all_inner_texts()}

    def _op_login(self, a, step):
        f = self.view.login
        roles = auth_semantics(f)
        a.page.goto(self._url(f["page"]))
        status = self._submit_form(a.page, f["action"], {roles["email"]: step["email"],
                                                          roles["password"]: step["password"]})
        return {"endpoint": f["action"], "status": status, "logged_in": self._logged_in(a.page),
                "alerts": a.page.locator("[role=alert]").all_inner_texts()}

    def _created_from_path(self, path):
        if self.view.detail_template and path_template(path) == self.view.detail_template:
            ids = [p for p in urlparse(path).path.split("/") if p.isdigit()]
            return True, int(ids[-1]) if ids else None
        return False, None

    def _enrich_record(self, a, obs):
        if obs.get("created") and obs.get("reservation_id") and self.view.api_record:
            r = a.ctx.request.get(self._url(fill_template(self.view.api_record["path"], obs["reservation_id"])))
            try:
                obs["record"] = r.json()
                obs["total_cents"] = _total_cents(obs["record"])
            except Exception:
                pass

    def _op_book_ui(self, a, step):
        f = self.view.booking
        page = a.page
        page.goto(self._url(fill_template(f["page"], step["room"])))
        form = locate_form(page, f["action"])
        for role, value in step["values"].items():
            if value is None:
                continue
            name = self.view.roles.get(role)
            if name is None:
                raise LookupError(f"champ de rôle '{role}' absent du formulaire")
            form.locator(f"[name='{name}']").fill(str(value))
        endpoint = f["action"]
        if step.get("bypass_client_validation"):
            form.evaluate("f => { f.noValidate = true; }")
        elif not form.evaluate("f => f.checkValidity()"):
            return {"endpoint": endpoint, "status": None, "created": False, "blocked_by_client": True}
        with page.expect_response(lambda r: r.request.method == "POST"
                                  and path_template(r.url) == endpoint) as info:
            form.locator("[type=submit]").first.click()
        page.wait_for_load_state()
        created, rid = self._created_from_path(page.url)
        obs = {"endpoint": endpoint, "status": info.value.status, "url": page.url, "created": created,
               "reservation_id": rid, "alerts": page.locator("[role=alert]").all_inner_texts()}
        self._enrich_record(a, obs)
        return obs

    def _op_post_form(self, a, step):
        r = a.ctx.request.post(self._url(step["path"]), form=step.get("fields", {}), max_redirects=0)
        location = r.headers.get("location", "")
        created, rid = self._created_from_path(location) if location else (False, None)
        obs = {"endpoint": path_template(step["path"]), "status": r.status, "location": location,
               "created": created, "reservation_id": rid}
        self._enrich_record(a, obs)
        return obs

    def _op_api(self, a, step):
        kwargs = {"method": step["method"], "max_redirects": 0}
        if step.get("params") is not None:
            kwargs["params"] = step["params"]
        if step.get("json") is not None:
            kwargs["data"] = json.dumps(step["json"])
            kwargs["headers"] = {"Content-Type": "application/json"}
        r = a.ctx.request.fetch(self._url(step["path"]), **kwargs)
        try:
            body = r.json()
        except Exception:
            body = None
        created = (step["method"] == "POST" and 200 <= r.status < 300 and isinstance(body, dict)
                   and "id" in body)
        obs = {"endpoint": path_template(step["path"]), "status": r.status, "json": body,
               "created": created, "reservation_id": body.get("id") if created else None}
        if created:
            obs["record"] = body
        if 200 <= r.status < 300:
            obs["total_cents"] = _total_cents(body)
        if body is None:
            obs["text"] = r.text()[:300]
        return obs

    def _op_view(self, a, step):
        resp = a.page.goto(self._url(step["path"]))
        obs = {"endpoint": path_template(step["path"]), "status": resp.status if resp else None,
               "url": a.page.url}
        if step.get("marker"):
            obs["marker"] = step["marker"]
            obs["marker_found"] = a.page.locator(f"#{step['marker']}").count() > 0
        return obs
