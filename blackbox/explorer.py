"""Exploration de la cible avec Playwright : pages, formulaires, API, données de référence.

L'explorateur agit comme un visiteur : il parcourt les liens, s'inscrit si un formulaire
d'inscription existe, effectue une réservation nominale pour découvrir les pages qui en
découlent, et écoute le trafic réseau pour repérer les appels d'API.
"""
import re
import uuid
from collections import Counter, deque
from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

from .browser import FORMS_JS, LINKS_JS, locate_form, new_context
from .model import auth_semantics, booking_semantics, classify_form, fill_template, path_template
from .target import AppInstance
from .executor import BROWSER_NETWORK_MSG

API_DOC = re.compile(r"\b(GET|POST|PUT|PATCH|DELETE)\s+(/api/\S+)(?:[^\n(]*\(JSON\s*:\s*([\w ,]+)\))?")
SKIP_LINK = re.compile(r"logout|d[ée]connexion|sign.?out", re.I)


def _api_entry(method, raw_path, json_params=None):
    raw_path = raw_path.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
    parsed = urlparse(raw_path)
    params = list(parse_qs(parsed.query, keep_blank_values=True).keys())
    if json_params:
        params += [p.strip() for p in json_params.split(",") if p.strip()]
    return {"method": method, "path": path_template(parsed.path), "params": params}


class Explorer:
    def __init__(self, browser, target, store, max_pages=40):
        self.browser, self.target, self.store, self.max_pages = browser, target, store, max_pages
        self.pages, self.forms, self.api = {}, {}, {}
        self.heuristics, self.console_errors = [], []
        self.detail_template = None
        self.credentials = None

    # --------------------------------------------------------------- helpers
    def _add_api(self, entry):
        key = (entry["method"], entry["path"])
        known = self.api.setdefault(key, {**entry, "params": []})
        known["params"] = sorted(set(known["params"]) | set(entry["params"]))

    def _on_request(self, request):
        if request.resource_type in ("fetch", "xhr"):
            self.store.log("explore", f"appel réseau observé : {request.method} {request.url}")
            self._add_api(_api_entry(request.method, urlparse(request.url).path + "?" +
                                     (urlparse(request.url).query or "")))

    def _record_page(self, page, path, status, phase):
        tpl = path_template(path)
        info = self.pages.setdefault(tpl, {"template": tpl, "examples": [], "statuses": [], "title": None})
        info["examples"].append(path)
        info["statuses"].append(status)
        info["title"] = page.title()
        for f in page.evaluate(FORMS_JS):
            f["action"] = path_template(f["action"])
            f["page"] = tpl
            f["role"] = classify_form(f)
            key = f"{f['method'].upper()} {f['action']}"
            if key not in self.forms:
                self.forms[key] = f
                self.store.log("explore", f"formulaire découvert ({f['role']}) : {key} sur {tpl}",
                               fields=[x["name"] for x in f["fields"]])
        body = page.inner_text("body")
        for m in API_DOC.finditer(body):
            self._add_api(_api_entry(m.group(1), m.group(2), m.group(3)))
        return page.evaluate(LINKS_JS)

    def _crawl(self, page, base, phase):
        queue, seen, per_tpl = deque(["/"]), set(), Counter()
        while queue and len(seen) < self.max_pages:
            path = queue.popleft()
            tpl = path_template(path)
            if path in seen or per_tpl[tpl] >= 2:
                continue
            seen.add(path)
            per_tpl[tpl] += 1
            resp = page.goto(base + path)
            status = resp.status if resp else None
            self.store.log("explore", f"[{phase}] GET {path} -> {status}")
            if status and status >= 400:
                self.heuristics.append({"kind": "broken-link", "path": path, "status": status, "phase": phase})
            for link in self._record_page(page, path, status, phase):
                u = urlparse(link["href"])
                if u.netloc != urlparse(base).netloc or SKIP_LINK.search(link["href"] + link["text"]):
                    continue
                queue.append(u.path + (f"?{u.query}" if u.query else ""))

    def _form_by_role(self, role):
        return next((f for f in self.forms.values() if f["role"] == role), None)

    def _submit(self, page, form, values):
        loc = locate_form(page, form["action"])
        for name, value in values.items():
            loc.locator(f"[name='{name}']").fill(str(value))
        with page.expect_navigation():
            loc.locator("[type=submit]").first.click()

    # ------------------------------------------------------------------ main
    def run(self) -> dict:
        log_dir = self.store.run_dir / "server_logs"
        log_dir.mkdir(exist_ok=True)
        with AppInstance(self.target, log_dir / "exploration.log") as app:
            ctx = new_context(self.browser, self.target, self.store)
            page = ctx.new_page()
            page.on("request", self._on_request)
            page.on("console", lambda m: m.type == "error" and not m.text.startswith(BROWSER_NETWORK_MSG)
                    and self.console_errors.append({"url": page.url, "text": m.text}))
            page.on("pageerror", lambda e: self.console_errors.append({"url": page.url, "text": str(e)}))
            self._crawl(page, app.base_url, "anonyme")

            register = self._form_by_role("register")
            if register:
                roles = auth_semantics(register)
                email = f"explorateur-{uuid.uuid4().hex[:8]}@example.test"
                page.goto(app.base_url + fill_template(register["page"], 1))
                values = {roles["email"]: email, roles["password"]: "Blackbox-1234"}
                if "name" in roles:
                    values[roles["name"]] = "Explorateur"
                self._submit(page, register, values)
                self.credentials = {"email": email}
                self.store.log("explore", f"inscription effectuée ({email}) -> {page.url}")
                self._crawl(page, app.base_url, "authentifié")

            booking = self._form_by_role("booking")
            if booking:
                roles = booking_semantics(booking)
                example = self.pages[booking["page"]]["examples"][0]
                page.goto(app.base_url + example)
                start = date.today() + timedelta(days=40)
                values = {roles["start"]: start.isoformat(),
                          roles["end"]: (start + timedelta(days=2)).isoformat()}
                if "quantity" in roles:
                    values[roles["quantity"]] = "1"
                self._submit(page, booking, values)
                self.detail_template = path_template(page.url)
                self.store.log("explore", f"réservation nominale -> {page.url} "
                               f"(modèle de page de détail : {self.detail_template})")
                self._crawl(page, app.base_url, "après réservation")
                self._crawl_path(page, app.base_url, urlparse(page.url).path)

            rooms = self._discover_rooms(ctx, app.base_url)
            ctx.close()

        return {
            "target": self.target.name,
            "pages": self.pages,
            "forms": self.forms,
            "api": sorted(self.api.values(), key=lambda a: (a["path"], a["method"])),
            "rooms": rooms,
            "detail_template": self.detail_template,
            "heuristics": self.heuristics,
            "console_errors": self.console_errors,
        }

    def _crawl_path(self, page, base, path):
        resp = page.goto(base + path)
        self._record_page(page, path, resp.status if resp else None, "détail")

    def _discover_rooms(self, ctx, base):
        """Cherche une collection JSON décrivant les ressources réservables (capacité + prix)."""
        for a in self.api.values():
            if a["method"] != "GET" or "<id>" in a["path"] or a["params"]:
                continue
            r = ctx.request.get(base + a["path"])
            try:
                data = r.json()
            except Exception:
                continue
            if not (isinstance(data, list) and data and isinstance(data[0], dict)):
                continue
            keys = data[0].keys()
            cap = next((k for k in keys if re.search(r"capac|max_?guest|places", k)), None)
            price = next((k for k in keys if "price" in k or "prix" in k), None)
            if cap and price and "id" in keys:
                factor = 1 if "cent" in price else 100
                rooms = [{"id": d["id"], "name": d.get("name"), "capacity": int(d[cap]),
                          "price_cents": int(round(float(d[price]) * factor))} for d in data]
                self.store.log("explore", f"{len(rooms)} ressources réservables via {a['path']}")
                return rooms
        return []
