import os
import secrets
from datetime import date

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template, request,
                   session, url_for)
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash

from . import services as svc
from .db import connect, init_db
from .defects import active


def create_app(db_path: str) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SUT_SECRET_KEY") or secrets.token_hex(16)
    app.config["DB_PATH"] = db_path
    init_db(db_path)

    def db():
        if "db" not in g:
            g.db = connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    def current_user():
        uid = session.get("user_id")
        if uid is None:
            return None
        return db().execute("SELECT id, name, email FROM users WHERE id = ?", (uid,)).fetchone()

    @app.context_processor
    def inject_user():
        return {"user": current_user(), "today": date.today().isoformat()}

    def is_api():
        return request.path.startswith("/api/")

    @app.errorhandler(svc.ServiceError)
    def service_error(err):
        if is_api():
            return jsonify(error=str(err)), err.status
        flash(str(err), "error")
        return render_template("error.html", message=str(err)), err.status

    def login_required():
        user = current_user()
        if user is None:
            if is_api():
                abort(401)
            return None
        return user

    @app.errorhandler(401)
    def unauthorized(_e):
        return jsonify(error="Authentification requise"), 401

    # ------------------------------------------------------------------ pages
    @app.get("/health")
    def health():
        return "ok"

    @app.get("/")
    def index():
        rooms = db().execute("SELECT * FROM rooms ORDER BY id").fetchall()
        return render_template("index.html", rooms=rooms)

    @app.get("/help")
    def help_page():
        return render_template("help.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if not name or "@" not in email or len(password) < 8:
                flash("Nom, email valide et mot de passe de 8 caractères minimum requis", "error")
                return render_template("register.html"), 400
            try:
                with db():
                    cur = db().execute(
                        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                        (name, email, generate_password_hash(password, method="pbkdf2:sha256:1000")))
            except Exception:
                flash("Cet email est déjà utilisé", "error")
                return render_template("register.html"), 400
            session["user_id"] = cur.lastrowid
            flash("Compte créé", "success")
            return redirect(url_for("index"))
        return render_template("register.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            row = db().execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if row is None or not check_password_hash(row["password_hash"], request.form.get("password", "")):
                flash("Identifiants incorrects", "error")
                return render_template("login.html"), 401
            session["user_id"] = row["id"]
            flash("Connexion réussie", "success")
            return redirect(url_for("index"))
        return render_template("login.html")

    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.get("/rooms/<int:room_id>")
    def room_page(room_id):
        room = svc.get_room(db(), room_id)
        return render_template("room.html", room=room)

    @app.post("/rooms/<int:room_id>/book")
    def book(room_id):
        user = login_required()
        if user is None:
            return redirect(url_for("login"))
        f = request.form
        try:
            rid = svc.create_reservation(db(), user["id"], room_id, f.get("check_in"),
                                         f.get("check_out"), f.get("guests"),
                                         f.get("promo_code"), f.get("note"))
        except svc.ServiceError as err:
            flash(str(err), "error")
            room = svc.get_room(db(), room_id)
            return render_template("room.html", room=room), err.status
        flash("Réservation confirmée", "success")
        return redirect(url_for("reservation_page", reservation_id=rid))

    @app.get("/reservations")
    def reservations_page():
        user = login_required()
        if user is None:
            return redirect(url_for("login"))
        return render_template("reservations.html",
                               reservations=svc.list_reservations(db(), user["id"]))

    @app.get("/reservations/<int:reservation_id>")
    def reservation_page(reservation_id):
        user = login_required()
        if user is None:
            return redirect(url_for("login"))
        r = svc.get_reservation(db(), user["id"], reservation_id)
        note = Markup(r["note"]) if active("D08") else r["note"]
        return render_template("reservation.html", r=r, note=note)

    @app.post("/reservations/<int:reservation_id>/cancel")
    def cancel(reservation_id):
        user = login_required()
        if user is None:
            return redirect(url_for("login"))
        svc.cancel_reservation(db(), user["id"], reservation_id)
        flash("Réservation annulée", "success")
        return redirect(url_for("reservations_page"))

    # -------------------------------------------------------------------- API
    @app.get("/api/rooms")
    def api_rooms():
        rows = db().execute("SELECT * FROM rooms ORDER BY id").fetchall()
        return jsonify([dict(r) for r in rows])

    @app.get("/api/rooms/<int:room_id>")
    def api_room(room_id):
        return jsonify(dict(svc.get_room(db(), room_id)))

    @app.get("/api/availability")
    def api_availability():
        a = request.args
        ok = svc.availability(db(), a.get("room_id"), a.get("check_in"), a.get("check_out"))
        return jsonify(available=ok)

    @app.get("/api/quote")
    def api_quote():
        a = request.args
        user = current_user()
        q = svc.quote(db(), a.get("room_id"), a.get("check_in"), a.get("check_out"),
                      a.get("promo_code"), user["id"] if user else None)
        return jsonify(q)

    @app.get("/api/reservations")
    def api_list():
        user = login_required()
        return jsonify([svc.reservation_to_dict(r) for r in svc.list_reservations(db(), user["id"])])

    @app.post("/api/reservations")
    def api_create():
        user = login_required()
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise svc.ValidationError("Corps JSON attendu")
        rid = svc.create_reservation(db(), user["id"], body.get("room_id"), body.get("check_in"),
                                     body.get("check_out"), body.get("guests"),
                                     body.get("promo_code"), body.get("note"))
        return jsonify(svc.reservation_to_dict(svc.get_reservation(db(), user["id"], rid))), 201

    @app.get("/api/reservations/<int:reservation_id>")
    def api_get(reservation_id):
        user = login_required()
        return jsonify(svc.reservation_to_dict(svc.get_reservation(db(), user["id"], reservation_id)))

    @app.post("/api/reservations/<int:reservation_id>/cancel")
    def api_cancel(reservation_id):
        user = login_required()
        svc.cancel_reservation(db(), user["id"], reservation_id)
        return jsonify(status="cancelled")

    return app
