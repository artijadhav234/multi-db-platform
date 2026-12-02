"""
Multi-Database E-Commerce Analytics Platform

  MySQL    -> transactions (users, orders, order_items)
  MongoDB  -> product catalog, reviews, activity logs
  Oracle   -> reporting warehouse, filled by an ETL job

Open http://localhost:8000/docs for the interactive API.
"""
import logging
from contextlib import asynccontextmanager

import pymongo.errors
import pymysql
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import db_mongo as mongo
import db_mysql as mysql
import db_oracle as oracle
import etl
import logic

log = logging.getLogger("platform")
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        inserted = mongo.seed_if_empty()
        log.info("MongoDB ready (%s products seeded)", inserted)
    except Exception as e:  # the API should still start; /health shows what is down
        log.warning("MongoDB seed skipped: %s", e)
    yield


app = FastAPI(title="Multi-Database E-Commerce Platform", version="1.0.0", lifespan=lifespan)


# ---------- friendly errors when a database is down ----------
@app.exception_handler(pymysql.err.OperationalError)
async def mysql_down(_: Request, exc: Exception):
    return JSONResponse(status_code=503, content={"detail": "MySQL is not reachable right now."})


@app.exception_handler(pymongo.errors.PyMongoError)
async def mongo_down(_: Request, exc: Exception):
    return JSONResponse(status_code=503, content={"detail": "MongoDB is not reachable right now."})


@app.exception_handler(oracle.OracleUnavailable)
async def oracle_down(_: Request, exc: Exception):
    return JSONResponse(status_code=503, content={
        "detail": "Oracle is not reachable. It is optional: start it with "
                  "'docker compose --profile oracle up -d' and wait 2-3 minutes for the first start."})


# ---------- request models ----------
class UserIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(pattern=EMAIL_PATTERN, max_length=150)
    country: str | None = Field(default=None, max_length=60)


class ItemIn(BaseModel):
    sku: str = Field(min_length=1, max_length=30)
    quantity: int = Field(gt=0, le=100)


class OrderIn(BaseModel):
    user_id: int = Field(gt=0)
    items: list[ItemIn] = Field(min_length=1, max_length=50)


class ReviewIn(BaseModel):
    user_id: int = Field(gt=0)
    rating: int = Field(ge=1, le=5)
    comment: str = Field(max_length=500)


# ---------- health ----------
def _check(fn) -> str:
    try:
        fn()
        return "up"
    except Exception as e:
        return f"down ({type(e).__name__})"


@app.get("/health", tags=["system"])
def health():
    return {"mysql": _check(mysql.ping), "mongodb": _check(mongo.ping), "oracle": _check(oracle.ping)}


# ---------- MySQL: users and orders ----------
@app.post("/users", status_code=201, tags=["mysql"])
def create_user(user: UserIn):
    try:
        created = mysql.create_user(user.name, user.email, user.country)
    except mysql.DuplicateEmail:
        raise HTTPException(409, "A user with this email already exists")
    mongo.log_event("user_created", {"user_id": created["id"]})
    return created


@app.get("/users", tags=["mysql"])
def list_users():
    return mysql.list_users()


@app.post("/orders", status_code=201, tags=["mysql"])
def create_order(order: OrderIn):
    """Prices and stock come from MongoDB; the order itself is saved in MySQL in one transaction."""
    products = mongo.get_products_by_skus([i.sku for i in order.items])
    try:
        lines = logic.build_order_lines([i.model_dump() for i in order.items], products)
        created = mysql.create_order(order.user_id, lines)
    except logic.UnknownProduct as e:
        raise HTTPException(404, f"Unknown product: {e}")
    except logic.OutOfStock as e:
        raise HTTPException(409, f"Not enough stock - {e}")
    except mysql.NotFound as e:
        raise HTTPException(404, str(e))

    # The order is committed. Now update stock and write the activity log in MongoDB.
    # (Not part of the MySQL transaction - see 'Limitations' in the README.)
    for line in lines:
        mongo.decrement_stock(line["sku"], line["quantity"])
    mongo.log_event("order_created", {"order_id": created["id"], "user_id": order.user_id,
                                      "total": created["total_amount"]})
    return created


@app.get("/orders/{order_id}", tags=["mysql"])
def get_order(order_id: int):
    try:
        return mysql.get_order(order_id)
    except mysql.NotFound as e:
        raise HTTPException(404, str(e))


# ---------- MongoDB: catalog, reviews, logs ----------
@app.get("/products", tags=["mongodb"])
def list_products(category: str | None = None, q: str | None = Query(default=None, max_length=50),
                  limit: int = Query(default=50, ge=1, le=200)):
    return mongo.list_products(category, q, limit)


@app.get("/products/stats/categories", tags=["mongodb"])
def product_stats():
    """Uses a MongoDB aggregation pipeline."""
    return mongo.category_stats()


@app.get("/products/{sku}", tags=["mongodb"])
def get_product(sku: str):
    product = mongo.get_product(sku)
    if product is None:
        raise HTTPException(404, f"Unknown product: {sku}")
    return product


@app.post("/products/{sku}/reviews", status_code=201, tags=["mongodb"])
def add_review(sku: str, review: ReviewIn):
    if not mongo.add_review(sku, review.model_dump()):
        raise HTTPException(404, f"Unknown product: {sku}")
    mongo.log_event("review_added", {"sku": sku, "rating": review.rating})
    return {"status": "review added"}


@app.get("/logs", tags=["mongodb"])
def logs(limit: int = Query(default=20, ge=1, le=200)):
    return mongo.recent_logs(limit)


# ---------- Oracle: ETL and reports ----------
@app.post("/etl/run", tags=["oracle"])
def run_etl():
    """Extract from MySQL + MongoDB, transform in Python, load into Oracle."""
    result = etl.run()
    mongo.log_event("etl_run", result)
    return result


@app.get("/etl/runs", tags=["oracle"])
def etl_runs():
    return oracle.recent_runs()


@app.get("/reports/sales/daily", tags=["oracle"])
def report_daily():
    return oracle.daily_report()


@app.get("/reports/sales/by-category", tags=["oracle"])
def report_by_category():
    return oracle.category_report()


@app.get("/reports/top-customers", tags=["oracle"])
def report_top_customers(limit: int = Query(default=5, ge=1, le=50)):
    return oracle.top_customers(limit)
