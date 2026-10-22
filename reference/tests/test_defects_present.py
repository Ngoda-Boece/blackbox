"""Vérité terrain : chaque défaut est présent dans la version boguée et absent quand
seul son correctif est activé. Ces tests appartiennent à la référence, pas au moteur."""
from datetime import date, timedelta

import pytest

import sut.defects
from sut.app import create_app


def d(offset):
    return (date.today() + timedelta(days=offset)).isoformat()


@pytest.fixture
def make_client(tmp_path, monkeypatch):
    def factory(fixes=()):
        monkeypatch.setattr(sut.defects, "FIXED", frozenset(fixes))
        app = create_app(str(tmp_path / f"db_{len(list(tmp_path.iterdir()))}.sqlite"))
        return app
    return factory


def login(app, email):
    c = app.test_client()
    r = c.post("/register", data={"name": "T", "email": email, "password": "motdepasse1"})
    assert r.status_code == 302
    return c


def book(c, **kw):
    body = {"room_id": 2, "check_in": d(10), "check_out": d(12), "guests": 1}
    body.update(kw)
    return c.post("/api/reservations", json=body)


@pytest.mark.parametrize("fixed", [False, True])
def test_D01_enclosing_overlap(make_client, fixed):
    app = make_client(("D01",) if fixed else ())
    a, b = login(app, "a@x.io"), login(app, "b@x.io")
    assert book(a, check_in=d(11), check_out=d(12)).status_code == 201
    assert book(b, check_in=d(10), check_out=d(11)).status_code == 201  # contigu : OK
    assert book(b, check_in=d(11), check_out=d(13)).status_code == 409  # partiel : refusé
    r = book(b, check_in=d(9), check_out=d(14))
    assert r.status_code == (409 if fixed else 201)


@pytest.mark.parametrize("fixed", [False, True])
def test_D02_zero_night(make_client, fixed):
    app = make_client(("D02",) if fixed else ())
    c = login(app, "a@x.io")
    assert book(c, check_in=d(10), check_out=d(9)).status_code == 400
    assert book(c, check_in=d(10), check_out=d(10)).status_code == (400 if fixed else 201)


@pytest.mark.parametrize("fixed", [False, True])
def test_D03_capacity_plus_one(make_client, fixed):
    app = make_client(("D03",) if fixed else ())
    c = login(app, "a@x.io")
    assert book(c, guests=4).status_code == 400
    assert book(c, guests=3).status_code == (400 if fixed else 201)


@pytest.mark.parametrize("fixed", [False, True])
def test_D04_tax_before_discount(make_client, fixed):
    app = make_client(("D04",) if fixed else ())
    c = login(app, "a@x.io")
    r = book(c, promo_code="BIENVENUE10")  # 2 nuits x 90 € = 180 €
    assert r.status_code == 201
    assert r.get_json()["total_cents"] == (17820 if fixed else 18000)


@pytest.mark.parametrize("fixed", [False, True])
def test_D05_promo_reuse(make_client, fixed):
    app = make_client(("D05",) if fixed else ())
    c = login(app, "a@x.io")
    assert book(c, promo_code="ETE15").status_code == 201
    r = book(c, check_in=d(20), check_out=d(22), promo_code="ETE15")
    assert r.status_code == (400 if fixed else 201)


@pytest.mark.parametrize("fixed", [False, True])
def test_D06_cancel_frees_dates(make_client, fixed):
    app = make_client(("D06",) if fixed else ())
    a, b = login(app, "a@x.io"), login(app, "b@x.io")
    rid = book(a).get_json()["id"]
    assert a.post(f"/api/reservations/{rid}/cancel").status_code == 200
    assert book(b).status_code == (201 if fixed else 409)


@pytest.mark.parametrize("fixed", [False, True])
def test_D07_cancel_other_users_reservation(make_client, fixed):
    app = make_client(("D07",) if fixed else ())
    a, b = login(app, "a@x.io"), login(app, "b@x.io")
    rid = book(a).get_json()["id"]
    assert b.get(f"/api/reservations/{rid}").status_code == 404  # consultation protégée
    assert b.post(f"/reservations/{rid}/cancel").status_code == (403 if fixed else 302)
    assert a.get(f"/api/reservations/{rid}").get_json()["status"] == ("active" if fixed else "cancelled")


@pytest.mark.parametrize("fixed", [False, True])
def test_D08_stored_xss(make_client, fixed):
    app = make_client(("D08",) if fixed else ())
    c = login(app, "a@x.io")
    rid = book(c, note="<i id=pwn>x</i>").get_json()["id"]
    html = c.get(f"/reservations/{rid}").get_data(as_text=True)
    assert ("<i id=pwn>" in html) == (not fixed)
    assert "<i id=pwn>" not in c.get("/reservations").get_data(as_text=True)


@pytest.mark.parametrize("fixed", [False, True])
def test_D09_past_date(make_client, fixed):
    app = make_client(("D09",) if fixed else ())
    c = login(app, "a@x.io")
    assert book(c, check_in=d(-1), check_out=d(1)).status_code == (400 if fixed else 201)


@pytest.mark.parametrize("fixed", [False, True])
def test_D10_impossible_date(make_client, fixed):
    app = make_client(("D10",) if fixed else ())
    c = login(app, "a@x.io")
    year = date.today().year + 1
    r = c.get(f"/api/quote?room_id=1&check_in={year}-02-30&check_out={year}-03-02")
    assert r.status_code == (400 if fixed else 500)


def test_fixed_version_has_no_known_defect(make_client):
    """Contrôle global : version entièrement corrigée, parcours nominal OK."""
    app = make_client(sut.defects.ALL_DEFECTS)
    c = login(app, "a@x.io")
    r = book(c, promo_code="BIENVENUE10", note="<b>x</b>")
    assert r.status_code == 201 and r.get_json()["total_cents"] == 17820
    assert "<b>x</b>" not in c.get(f"/reservations/{r.get_json()['id']}").get_data(as_text=True)
