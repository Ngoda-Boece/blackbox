from datetime import date, timedelta
from decimal import Decimal

import pytest
from hypothesis import given, strategies as st

from blackbox.dsl import MissingReference, resolve_step
from blackbox.model import classify_form, path_template, resolve_dates
from blackbox.oracles import evaluate, expected_total
from blackbox.target import Spec

SPEC = Spec(Decimal("0.10"), 1, 30, {"BIENVENUE10": Decimal("0.10"), "ETE15": Decimal("0.15")})


def test_path_template():
    assert path_template("http://127.0.0.1:5000/rooms/3/book?x=1") == "/rooms/<id>/book"
    assert path_template("/api/reservations/<id>/cancel") == "/api/reservations/<id>/cancel"


def test_relative_dates_and_references():
    today = date(2026, 10, 22)
    step = {"path": "/reservations/@{b1.reservation_id}", "values": {"start": "$today+3", "end": "$today-1"}}
    out = resolve_step(step, {"b1": {"reservation_id": 7}}, today)
    assert out == {"path": "/reservations/7", "values": {"start": "2026-10-25", "end": "2026-10-21"}}
    assert resolve_dates("contact@example.test") == "contact@example.test"
    with pytest.raises(MissingReference):
        resolve_step({"path": "@{absent.id}"}, {})


def test_expected_total_follows_spec_example():
    # 3 nuits × 90 € avec BIENVENUE10 : 270 × 0,9 × 1,1 = 267,30 €
    assert expected_total(SPEC, 9000, 3, "BIENVENUE10") == 26730
    assert expected_total(SPEC, 9000, 3, "bienvenue10") == 26730
    assert expected_total(SPEC, 6000, 2, None) == 13200


@given(st.integers(1, 30), st.integers(100, 100_000), st.sampled_from([None, "BIENVENUE10", "ETE15"]))
def test_discount_never_increases_price(nights, price, code):
    assert expected_total(SPEC, price, nights, code) <= expected_total(SPEC, price, nights, None)


def test_form_classification():
    f = lambda *types: {"action": "/x", "fields": [{"name": f"f{i}", "type": t, "tag": "input"} for i, t in enumerate(types)]}
    assert classify_form(f("text", "email", "password")) == "register"
    assert classify_form(f("email", "password")) == "login"
    assert classify_form(f("date", "date", "number")) == "booking"


def test_oracle_flags_server_errors_and_distinguishes_inconclusive():
    scenario = {"checks": [{"id": "c1", "criterion": "AC-02", "kind": "rejected", "step": 1, "expect": "refus"},
                           {"id": "c2", "criterion": "AC-14", "kind": "created", "step": 2, "expect": "ok"}]}
    obs = [{"status": 302}, {"status": 500, "created": False, "endpoint": "/e"}, None]
    res = {c["id"]: c for c in evaluate(scenario, obs, {"spec": SPEC, "rooms": [], "roles": {}})}
    assert res["c1"]["verdict"] == "passed"          # pas de création…
    assert res["auto-5xx-s1"]["verdict"] == "failed"  # …mais une erreur serveur (AC-01)
    assert res["c2"]["verdict"] == "inconclusive"     # étape jamais exécutée


def test_price_oracle():
    scenario = {"checks": [{"id": "c1", "criterion": "AC-06", "kind": "price", "step": 0, "expect": "",
                            "args": {"room": 2, "nights": 3, "code": "ETE15"}}]}
    ctx = {"spec": SPEC, "rooms": [{"id": 2, "price_cents": 9000, "capacity": 2}], "roles": {}}
    ok = evaluate(scenario, [{"status": 201, "created": True, "total_cents": 25245}], ctx)
    bad = evaluate(scenario, [{"status": 201, "created": True, "total_cents": 25650}], ctx)
    assert ok[0]["verdict"] == "passed" and bad[0]["verdict"] == "failed"


def test_price_oracle_on_quote_without_creation():
    """Régression EXP-001 (F-008, F-010) : un devis GET ne crée rien, seul son total compte."""
    scenario = {"checks": [{"id": "c1", "criterion": "AC-06", "kind": "price", "step": 0, "expect": "",
                            "args": {"room": 2, "nights": 3, "code": "BIENVENUE10"}}]}
    ctx = {"spec": SPEC, "rooms": [{"id": 2, "price_cents": 9000, "capacity": 2}], "roles": {}}
    quote = {"status": 200, "created": False, "total_cents": 26730}
    assert evaluate(scenario, [quote], ctx)[0]["verdict"] == "passed"
    assert evaluate(scenario, [{**quote, "total_cents": 27000}], ctx)[0]["verdict"] == "failed"
