"""Oracle: reporting warehouse (daily sales, customer summary, ETL run history)."""
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal

import oracledb

import settings

_schema_ready = False


class OracleUnavailable(Exception):
    pass


@contextmanager
def connect():
    try:
        conn = oracledb.connect(user=settings.ORACLE_USER, password=settings.ORACLE_PASSWORD,
                                dsn=settings.ORACLE_DSN)
    except oracledb.Error as e:
        raise OracleUnavailable(str(e)) from e
    try:
        yield conn
    finally:
        conn.close()


def ping() -> None:
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM dual")


def ensure_schema() -> None:
    """Create the reporting tables from sql/oracle_init.sql if they do not exist yet."""
    global _schema_ready
    if _schema_ready:
        return
    text = (settings.SQL_DIR / "oracle_init.sql").read_text(encoding="utf-8")
    text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("--"))
    statements = [s.strip() for s in text.split(";") if s.strip()]
    with connect() as conn:
        with conn.cursor() as cur:
            for statement in statements:
                try:
                    cur.execute(statement)
                except oracledb.DatabaseError as e:
                    if "ORA-00955" not in str(e):  # name already used = table exists, fine
                        raise
    _schema_ready = True


def _rows(cur) -> list:
    columns = [c[0].lower() for c in cur.description]
    rows = []
    for values in cur.fetchall():
        row = {}
        for column, value in zip(columns, values):
            if isinstance(value, Decimal):
                value = float(value)
            elif isinstance(value, (datetime, date)):
                value = value.isoformat()
            row[column] = value
        rows.append(row)
    return rows


def load(daily_rows: list, customer_rows: list) -> int:
    """ETL 'L' step: full refresh inside one transaction (rolled back if anything fails)."""
    ensure_schema()
    loaded = len(daily_rows) + len(customer_rows)
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM sales_daily")
            cur.execute("DELETE FROM customer_summary")
            if daily_rows:
                cur.executemany(
                    "INSERT INTO sales_daily (sale_date, category, revenue, units, orders_count) "
                    "VALUES (:sale_date, :category, :revenue, :units, :orders_count)", daily_rows)
            if customer_rows:
                cur.executemany(
                    "INSERT INTO customer_summary (user_id, name, country, orders_count, total_spent, last_order_date) "
                    "VALUES (:user_id, :name, :country, :orders_count, :total_spent, :last_order_date)",
                    customer_rows)
            cur.execute("INSERT INTO etl_runs (rows_loaded, status) VALUES (:n, 'SUCCESS')", n=loaded)
        conn.commit()
    return loaded


def daily_report() -> list:
    ensure_schema()
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT TO_CHAR(sale_date, 'YYYY-MM-DD') AS sale_day,
                                  SUM(revenue) AS revenue, SUM(units) AS units, SUM(orders_count) AS total_orders
                           FROM sales_daily GROUP BY sale_date ORDER BY sale_date""")
            return _rows(cur)


def category_report() -> list:
    ensure_schema()
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT category, SUM(revenue) AS revenue, SUM(units) AS units
                           FROM sales_daily GROUP BY category ORDER BY SUM(revenue) DESC""")
            return _rows(cur)


def top_customers(limit: int = 5) -> list:
    ensure_schema()
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT * FROM (
                               SELECT user_id, name, country, orders_count, total_spent
                               FROM customer_summary ORDER BY total_spent DESC)
                           WHERE ROWNUM <= :n""", n=limit)
            return _rows(cur)


def recent_runs(limit: int = 5) -> list:
    ensure_schema()
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("""SELECT * FROM (
                               SELECT run_id, run_at, rows_loaded, status FROM etl_runs ORDER BY run_id DESC)
                           WHERE ROWNUM <= :n""", n=limit)
            return _rows(cur)
