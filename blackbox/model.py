"""Modèle de l'application construit par exploration (aucune connaissance du code source)."""
import re
from datetime import date, timedelta
from urllib.parse import urlparse

ID_SEGMENT = re.compile(r"^\d+$")
TOKEN = re.compile(r"\$today([+-]\d+)?")


def path_template(url_or_path: str) -> str:
    """/rooms/3/book?x=1 -> /rooms/<id>/book ; /api/rooms/<id> reste inchangé."""
    path = urlparse(url_or_path).path or "/"
    parts = ["<id>" if ID_SEGMENT.match(p) or p in ("<id>", "{id}") else p for p in path.split("/")]
    return "/".join(parts)


def fill_template(template: str, value) -> str:
    return template.replace("<id>", str(value))


def resolve_dates(value, today: date | None = None):
    """Remplace les jetons `$today+N` (dates relatives) de façon récursive."""
    today = today or date.today()
    if isinstance(value, str):
        return TOKEN.sub(lambda m: (today + timedelta(days=int(m.group(1) or 0))).isoformat(), value)
    if isinstance(value, list):
        return [resolve_dates(v, today) for v in value]
    if isinstance(value, dict):
        return {k: resolve_dates(v, today) for k, v in value.items()}
    return value


def rel(offset: int) -> str:
    return f"$today{offset:+d}"


def classify_form(form: dict) -> str:
    types = [f["type"] for f in form["fields"]]
    names = " ".join(f["name"] for f in form["fields"]).lower()
    action = form["action"].lower()
    if "password" in types:
        return "register" if len(form["fields"]) >= 3 else "login"
    if types.count("date") >= 2:
        return "booking"
    if re.search(r"cancel|annul", action + names):
        return "cancel"
    return "other"


def booking_semantics(form: dict) -> dict:
    """Associe les champs d'un formulaire de réservation à des rôles sémantiques."""
    roles = {}
    dates = [f for f in form["fields"] if f["type"] == "date"]
    roles["start"], roles["end"] = dates[0]["name"], dates[1]["name"]
    for f in form["fields"]:
        n = f["name"].lower()
        if f["type"] == "number" and "quantity" not in roles:
            roles["quantity"] = f["name"]
        elif f["tag"] == "textarea" and "free_text" not in roles:
            roles["free_text"] = f["name"]
        elif f["type"] == "text" and re.search(r"promo|coupon|code|voucher", n):
            roles["code"] = f["name"]
    return roles


def auth_semantics(form: dict) -> dict:
    roles = {}
    for f in form["fields"]:
        if f["type"] == "password":
            roles["password"] = f["name"]
        elif f["type"] == "email" or "mail" in f["name"].lower():
            roles["email"] = f["name"]
        elif f["type"] == "text":
            roles.setdefault("name", f["name"])
    return roles
