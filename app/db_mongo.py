"""MongoDB: product catalog (flexible documents), reviews and activity logs."""
import json
import re
from datetime import datetime, timezone

from pymongo import ASCENDING, MongoClient

import settings

_client = None


def db():
    global _client
    if _client is None:
        _client = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=3000)
    return _client[settings.MONGO_DB]


def ping() -> None:
    db().command("ping")


def seed_if_empty() -> int:
    """Load seed/products.json on first start. Returns how many products were inserted."""
    database = db()
    database.products.create_index([("sku", ASCENDING)], unique=True)
    database.products.create_index([("category", ASCENDING)])
    if database.products.count_documents({}) > 0:
        return 0
    products = json.loads((settings.SEED_DIR / "products.json").read_text(encoding="utf-8"))
    database.products.insert_many(products)
    return len(products)


def list_products(category: str | None = None, q: str | None = None, limit: int = 50) -> list:
    query = {}
    if category:
        query["category"] = category
    if q:
        pattern = {"$regex": re.escape(q), "$options": "i"}
        query["$or"] = [{"name": pattern}, {"description": pattern}, {"tags": pattern}]
    return list(db().products.find(query, {"_id": 0, "reviews": 0}).limit(limit))


def get_product(sku: str):
    return db().products.find_one({"sku": sku}, {"_id": 0})


def get_products_by_skus(skus: list) -> dict:
    cursor = db().products.find({"sku": {"$in": list(skus)}}, {"_id": 0, "reviews": 0})
    return {p["sku"]: p for p in cursor}


def category_stats() -> list:
    """MongoDB aggregation pipeline: product count, average price and total stock per category."""
    pipeline = [
        {"$group": {"_id": "$category", "products": {"$sum": 1},
                    "avg_price": {"$avg": "$price"}, "total_stock": {"$sum": "$stock"}}},
        {"$project": {"_id": 0, "category": "$_id", "products": 1,
                      "avg_price": {"$round": ["$avg_price", 2]}, "total_stock": 1}},
        {"$sort": {"category": 1}},
    ]
    return list(db().products.aggregate(pipeline))


def add_review(sku: str, review: dict) -> bool:
    review = {**review, "date": datetime.now(timezone.utc).date().isoformat()}
    result = db().products.update_one({"sku": sku}, {"$push": {"reviews": review}})
    return result.matched_count == 1


def decrement_stock(sku: str, quantity: int) -> None:
    db().products.update_one({"sku": sku, "stock": {"$gte": quantity}}, {"$inc": {"stock": -quantity}})


def log_event(event_type: str, details: dict) -> None:
    db().activity_logs.insert_one({"type": event_type, "details": details,
                                   "at": datetime.now(timezone.utc).isoformat()})


def recent_logs(limit: int = 20) -> list:
    return list(db().activity_logs.find({}, {"_id": 0}).sort("at", -1).limit(limit))
