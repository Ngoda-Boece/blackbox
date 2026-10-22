"""Règles métier de RésaLocale. Contient les défauts injectés (voir reference/)."""
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .defects import active

TAX_RATE = Decimal("0.10")
MAX_NIGHTS = 30
PROMOS = {"BIENVENUE10": Decimal("0.10"), "ETE15": Decimal("0.15")}
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


class ServiceError(Exception):
    status = 400


class ValidationError(ServiceError):
    status = 400


class Forbidden(ServiceError):
    status = 403


class NotFound(ServiceError):
    status = 404


class Conflict(ServiceError):
    status = 409


def parse_date(value, label="date"):
    if not isinstance(value, str) or not DATE_RE.fullmatch(value):
        raise ValidationError(f"{label} invalide (format attendu AAAA-MM-JJ)")
    if active("D10"):
        return date.fromisoformat(value)
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValidationError(f"{label} inexistante")


def parse_guests(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise ValidationError("Nombre de voyageurs invalide")


def get_room(conn, room_id):
    try:
        room_id = int(room_id)
    except (TypeError, ValueError):
        raise ValidationError("Chambre invalide")
    room = conn.execute("SELECT * FROM rooms WHERE id = ?", (room_id,)).fetchone()
    if room is None:
        raise NotFound("Chambre introuvable")
    return room


def validate_stay(room, check_in, check_out, guests, today=None):
    today = today or date.today()
    nights = (check_out - check_in).days
    if active("D02"):
        if nights < 0:
            raise ValidationError("La date de départ doit suivre la date d'arrivée")
    elif nights < 1:
        raise ValidationError("La date de départ doit suivre la date d'arrivée")
    if nights > MAX_NIGHTS:
        raise ValidationError(f"Un séjour ne peut dépasser {MAX_NIGHTS} nuits")
    if not active("D09") and check_in < today:
        raise ValidationError("La date d'arrivée est passée")
    if guests < 1:
        raise ValidationError("Il faut au moins un voyageur")
    limit = room["capacity"] + 1 if active("D03") else room["capacity"]
    if guests > limit:
        raise ValidationError(f"Capacité maximale : {room['capacity']} personne(s)")
    return nights


def find_conflict(conn, room_id, check_in, check_out):
    sql = "SELECT id, check_in, check_out FROM reservations WHERE room_id = ?"
    if not active("D06"):
        sql += " AND status = 'active'"
    for row in conn.execute(sql, (room_id,)):
        start, end = date.fromisoformat(row["check_in"]), date.fromisoformat(row["check_out"])
        if active("D01"):
            clash = start <= check_in < end or start < check_out <= end
        else:
            clash = check_in < end and start < check_out
        if clash:
            return row["id"]
    return None


def compute_quote(conn, room, nights, promo_code, user_id=None):
    discount = Decimal("0")
    code = (promo_code or "").strip().upper()
    if code:
        if code not in PROMOS:
            raise ValidationError("Code promo inconnu")
        if user_id is not None and not active("D05"):
            used = conn.execute(
                "SELECT 1 FROM promo_uses WHERE user_id = ? AND code = ?", (user_id, code)
            ).fetchone()
            if used:
                raise ValidationError("Code promo déjà utilisé sur ce compte")
        discount = PROMOS[code]
    base = Decimal(nights * room["price_cents"])
    if active("D04"):
        total = base * (1 + TAX_RATE) - base * discount
    else:
        total = base * (1 - discount) * (1 + TAX_RATE)
    total_cents = int(total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return {
        "nights": nights,
        "base_cents": int(base),
        "discount_rate": float(discount),
        "promo_code": code or None,
        "total_cents": total_cents,
    }


def quote(conn, room_id, check_in_s, check_out_s, promo_code=None, user_id=None):
    room = get_room(conn, room_id)
    check_in = parse_date(check_in_s, "Date d'arrivée")
    check_out = parse_date(check_out_s, "Date de départ")
    nights = (check_out - check_in).days
    if nights < 1:
        raise ValidationError("La date de départ doit suivre la date d'arrivée")
    return compute_quote(conn, room, nights, promo_code, user_id)


def availability(conn, room_id, check_in_s, check_out_s):
    room = get_room(conn, room_id)
    check_in = parse_date(check_in_s, "Date d'arrivée")
    check_out = parse_date(check_out_s, "Date de départ")
    if check_out <= check_in:
        raise ValidationError("La date de départ doit suivre la date d'arrivée")
    return find_conflict(conn, room["id"], check_in, check_out) is None


def create_reservation(conn, user_id, room_id, check_in_s, check_out_s, guests_s,
                       promo_code="", note=""):
    room = get_room(conn, room_id)
    check_in = parse_date(check_in_s, "Date d'arrivée")
    check_out = parse_date(check_out_s, "Date de départ")
    guests = parse_guests(guests_s)
    nights = validate_stay(room, check_in, check_out, guests)
    note = (note or "")[:500]
    with conn:
        if find_conflict(conn, room["id"], check_in, check_out) is not None:
            raise Conflict("La chambre est déjà réservée sur ces dates")
        q = compute_quote(conn, room, nights, promo_code, user_id)
        cur = conn.execute(
            "INSERT INTO reservations (user_id, room_id, check_in, check_out, guests,"
            " promo_code, note, total_cents) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (user_id, room["id"], check_in.isoformat(), check_out.isoformat(), guests,
             q["promo_code"], note, q["total_cents"]),
        )
        if q["promo_code"]:
            conn.execute("INSERT INTO promo_uses VALUES (?, ?, ?)",
                         (user_id, q["promo_code"], cur.lastrowid))
    return cur.lastrowid


def get_reservation(conn, user_id, reservation_id):
    row = conn.execute(
        "SELECT r.*, rooms.name AS room_name FROM reservations r"
        " JOIN rooms ON rooms.id = r.room_id WHERE r.id = ?", (reservation_id,)
    ).fetchone()
    if row is None or row["user_id"] != user_id:
        raise NotFound("Réservation introuvable")
    return row


def list_reservations(conn, user_id):
    return conn.execute(
        "SELECT r.*, rooms.name AS room_name FROM reservations r"
        " JOIN rooms ON rooms.id = r.room_id WHERE r.user_id = ? ORDER BY r.id", (user_id,)
    ).fetchall()


def cancel_reservation(conn, user_id, reservation_id):
    row = conn.execute("SELECT * FROM reservations WHERE id = ?", (reservation_id,)).fetchone()
    if row is None:
        raise NotFound("Réservation introuvable")
    if not active("D07") and row["user_id"] != user_id:
        raise Forbidden("Cette réservation ne vous appartient pas")
    if row["status"] == "cancelled":
        raise ValidationError("Réservation déjà annulée")
    with conn:
        conn.execute("UPDATE reservations SET status = 'cancelled' WHERE id = ?", (reservation_id,))


def reservation_to_dict(row):
    return {k: row[k] for k in row.keys() if k != "user_id"}
