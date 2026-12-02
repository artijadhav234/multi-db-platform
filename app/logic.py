"""Pure business logic with no database imports, so it can be unit-tested anywhere."""
from decimal import Decimal, ROUND_HALF_UP


class UnknownProduct(Exception):
    pass


class OutOfStock(Exception):
    pass


def money(value) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def merge_items(items) -> dict:
    """Combine repeated SKUs: [{sku:A,quantity:1},{sku:A,quantity:2}] -> {A: 3}."""
    merged = {}
    for item in items:
        merged[item["sku"]] = merged.get(item["sku"], 0) + int(item["quantity"])
    return merged


def build_order_lines(items, products: dict) -> list:
    """Check every SKU exists and is in stock, and take the price from the catalog (MongoDB),
    never from the client. Returns the lines to store in MySQL."""
    lines = []
    for sku, quantity in merge_items(items).items():
        product = products.get(sku)
        if product is None:
            raise UnknownProduct(sku)
        if product["stock"] < quantity:
            raise OutOfStock(f"{sku}: requested {quantity}, in stock {product['stock']}")
        lines.append({"sku": sku, "quantity": quantity, "unit_price": money(str(product["price"]))})
    return lines


def transform_sales(rows, users, category_of: dict):
    """ETL 'T' step. rows come from MySQL (one row per order item), users from MySQL,
    category_of maps sku -> category from MongoDB.
    Returns (daily_rows, customer_rows) ready to load into Oracle."""
    user_info = {u["id"]: u for u in users}
    daily, per_user = {}, {}

    for r in rows:
        quantity = int(r["quantity"])
        amount = Decimal(str(r["unit_price"])) * quantity
        category = category_of.get(r["sku"], "Unknown")

        d = daily.setdefault((r["order_date"], category), {"revenue": Decimal(0), "units": 0, "orders": set()})
        d["revenue"] += amount
        d["units"] += quantity
        d["orders"].add(r["order_id"])

        u = per_user.setdefault(r["user_id"], {"orders": set(), "total": Decimal(0), "last": r["order_date"]})
        u["orders"].add(r["order_id"])
        u["total"] += amount
        if r["order_date"] > u["last"]:
            u["last"] = r["order_date"]

    daily_rows = [
        {"sale_date": day, "category": category, "revenue": money(v["revenue"]),
         "units": v["units"], "orders_count": len(v["orders"])}
        for (day, category), v in sorted(daily.items(), key=lambda kv: (kv[0][0], kv[0][1]))
    ]
    customer_rows = [
        {"user_id": uid, "name": user_info.get(uid, {}).get("name", "Unknown"),
         "country": user_info.get(uid, {}).get("country"),
         "orders_count": len(v["orders"]), "total_spent": money(v["total"]), "last_order_date": v["last"]}
        for uid, v in sorted(per_user.items())
    ]
    return daily_rows, customer_rows
