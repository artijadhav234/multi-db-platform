"""MySQL: transactional data (users, orders, order_items)."""
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal

import pymysql
from pymysql.cursors import DictCursor

import settings


class NotFound(Exception):
    pass


class DuplicateEmail(Exception):
    pass


@contextmanager
def connection():
    conn = pymysql.connect(**settings.MYSQL, cursorclass=DictCursor, autocommit=False)
    try:
        yield conn
    finally:
        conn.close()


def _clean(row: dict) -> dict:
    """Make a row JSON-friendly (Decimal -> float, dates -> text)."""
    out = {}
    for key, value in row.items():
        if isinstance(value, Decimal):
            value = float(value)
        elif isinstance(value, (datetime, date)):
            value = value.isoformat()
        out[key] = value
    return out


def ping() -> None:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")


def create_user(name: str, email: str, country: str | None) -> dict:
    with connection() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO users (name, email, country) VALUES (%s, %s, %s)",
                            (name, email, country))
                user_id = cur.lastrowid
            conn.commit()
        except pymysql.err.IntegrityError as e:
            conn.rollback()
            if e.args and e.args[0] == 1062:  # duplicate key
                raise DuplicateEmail(email) from e
            raise
    return {"id": user_id, "name": name, "email": email, "country": country}


def list_users() -> list:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, name, email, country FROM users ORDER BY id")
            return [_clean(r) for r in cur.fetchall()]


def create_order(user_id: int, lines: list) -> dict:
    """One ACID transaction: the order header and all its items are saved together, or not at all."""
    total = sum(line["unit_price"] * line["quantity"] for line in lines)
    with connection() as conn:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM users WHERE id = %s", (user_id,))
                if cur.fetchone() is None:
                    raise NotFound(f"user {user_id} does not exist")
                cur.execute("INSERT INTO orders (user_id, status, total_amount) VALUES (%s, 'PAID', %s)",
                            (user_id, total))
                order_id = cur.lastrowid
                cur.executemany(
                    "INSERT INTO order_items (order_id, sku, quantity, unit_price) VALUES (%s, %s, %s, %s)",
                    [(order_id, l["sku"], l["quantity"], l["unit_price"]) for l in lines])
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return get_order(order_id)


def get_order(order_id: int) -> dict:
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, user_id, status, total_amount, created_at FROM orders WHERE id = %s",
                        (order_id,))
            order = cur.fetchone()
            if order is None:
                raise NotFound(f"order {order_id} does not exist")
            cur.execute("SELECT sku, quantity, unit_price FROM order_items WHERE order_id = %s ORDER BY id",
                        (order_id,))
            items = [_clean(r) for r in cur.fetchall()]
    result = _clean(order)
    result["items"] = items
    return result


def extract_sales():
    """ETL 'E' step: one row per sold item (PAID orders only), plus the users table."""
    with connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """SELECT o.id AS order_id, o.user_id, DATE(o.created_at) AS order_date,
                          oi.sku, oi.quantity, oi.unit_price
                   FROM orders o
                   JOIN order_items oi ON oi.order_id = o.id
                   WHERE o.status = 'PAID'""")
            rows = cur.fetchall()
            cur.execute("SELECT id, name, country FROM users")
            users = cur.fetchall()
    return rows, users
