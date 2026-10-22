"""DSL des scénarios : résolution des références et description lisible des étapes.

Une étape est un dict JSON, par exemple :
  {"op": "register", "actor": "alice"}
  {"op": "book_ui", "actor": "bob", "room": 2, "values": {"start": "$today+10", ...},
   "bypass_client_validation": true, "save": "b1", "require": "created"}
  {"op": "api", "actor": "bob", "method": "POST", "path": "/api/reservations", "json": {...}}
  {"op": "post_form", "actor": "bob", "path": "/reservations/@{b1.reservation_id}/cancel", "fields": {}}
  {"op": "view", "actor": "alice", "path": "/reservations/@{b1.reservation_id}", "marker": "bbx-1a2b"}
  {"op": "login", "actor": "eve", "email": "@{alice.email}", "password": "faux"}
"""
import json
import re

from .model import resolve_dates

REF = re.compile(r"@\{(\w+)\.(\w+)\}")


class MissingReference(LookupError):
    pass


def resolve_refs(value, saved: dict):
    if isinstance(value, str):
        full = REF.fullmatch(value)
        if full:
            return _lookup(saved, *full.groups())
        return REF.sub(lambda m: str(_lookup(saved, *m.groups())), value)
    if isinstance(value, list):
        return [resolve_refs(v, saved) for v in value]
    if isinstance(value, dict):
        return {k: resolve_refs(v, saved) for k, v in value.items()}
    return value


def _lookup(saved, name, key):
    if name not in saved or saved[name].get(key) is None:
        raise MissingReference(f"référence @{{{name}.{key}}} indisponible")
    return saved[name][key]


def resolve_step(step: dict, saved: dict, today=None) -> dict:
    return resolve_refs(resolve_dates(step, today), saved)


def describe(step: dict) -> str:
    who = f"[{step.get('actor', 'anonyme')}] "
    op = step["op"]
    if op == "register":
        extra = f" (nom={step['name']!r})" if step.get("name") else ""
        extra += f" avec l'email {step['email']}" if step.get("email") else ""
        return who + f"S'inscrire via le formulaire d'inscription{extra}"
    if op == "login":
        return who + f"Se connecter avec {step.get('email')} / mot de passe {step.get('password')!r}"
    if op == "book_ui":
        v = step["values"]
        txt = (f"Ouvrir la page de la chambre {step['room']}, remplir arrivée={v.get('start')}, "
               f"départ={v.get('end')}, voyageurs={v.get('quantity')}")
        if v.get("code"):
            txt += f", code promo={v['code']}"
        if v.get("free_text"):
            txt += f", note={v['free_text']!r}"
        if step.get("bypass_client_validation"):
            txt += " (validation du navigateur désactivée : form.noValidate = true)"
        return who + txt + ", puis soumettre"
    if op == "post_form":
        return who + f"Soumettre directement POST {step['path']} avec {json.dumps(step.get('fields', {}), ensure_ascii=False)}"
    if op == "api":
        body = f" corps JSON {json.dumps(step['json'], ensure_ascii=False)}" if step.get("json") is not None else ""
        params = f" paramètres {json.dumps(step['params'], ensure_ascii=False)}" if step.get("params") else ""
        return who + f"Appeler {step['method']} {step['path']}{params}{body}"
    if op == "view":
        return who + f"Afficher la page {step['path']}"
    return who + json.dumps(step, ensure_ascii=False)
