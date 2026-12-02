"""ETL job: MySQL (orders) + MongoDB (categories)  ->  transform  ->  Oracle (reports)."""
import time

import db_mongo
import db_mysql
import db_oracle
import logic


def run() -> dict:
    started = time.time()

    # Extract
    rows, users = db_mysql.extract_sales()
    skus = {r["sku"] for r in rows}
    products = db_mongo.get_products_by_skus(list(skus))
    category_of = {sku: p.get("category", "Unknown") for sku, p in products.items()}

    # Transform
    daily_rows, customer_rows = logic.transform_sales(rows, users, category_of)

    # Load
    loaded = db_oracle.load(daily_rows, customer_rows)

    return {
        "order_item_rows_read": len(rows),
        "daily_rows_loaded": len(daily_rows),
        "customers_loaded": len(customer_rows),
        "total_rows_loaded": loaded,
        "duration_seconds": round(time.time() - started, 2),
    }
