# Multi-Database E-Commerce Analytics Platform

A containerized backend that uses **three databases, each for what it does best** (polyglot persistence),
orchestrated with **Docker Compose** and exposed through a **Python FastAPI** service.

| Database | Role in this project | Why this database |
|---|---|---|
| **MySQL** | users, orders, order items | transactions need ACID guarantees and foreign keys |
| **MongoDB** | product catalog, reviews, activity logs | documents with different fields per category, flexible and fast to read |
| **Oracle** | reporting warehouse (daily sales, customer summary) | analytical tables fed by an ETL job |
| **Docker Compose** | runs everything with one command | reproducible setup, health checks, volumes |

## Architecture

```mermaid
flowchart LR
    Client[Client / Swagger UI] --> API[FastAPI service]
    API -->|orders, users - ACID transaction| MySQL[(MySQL)]
    API -->|catalog, reviews, logs| Mongo[(MongoDB)]
    MySQL -->|extract| ETL{{ETL job}}
    Mongo -->|categories| ETL
    ETL -->|transform + load| Oracle[(Oracle)]
    API -->|reports| Oracle
```

**Order flow:** the API reads price and stock from MongoDB (the client never sets the price), saves the order and
its items in one MySQL transaction, then decrements stock and writes an activity log in MongoDB.

**ETL flow (`POST /etl/run`):** extract paid order items from MySQL, look up each product's category in MongoDB,
transform into daily-sales and customer summaries in Python, and load them into Oracle in one transaction.

## Quick start (Windows, macOS, Linux)

1. Install **Docker Desktop** (on Windows it needs WSL2) and make sure it is running.
2. Create your env file and change the passwords:
   ```
   copy .env.example .env        (Windows)     |     cp .env.example .env   (macOS / Linux)
   ```
3. Start the core stack (MySQL + MongoDB + API):
   ```
   docker compose up --build
   ```
4. Open **http://localhost:8000/docs** (interactive API) and **http://localhost:8000/health**.

### Adding Oracle (optional and heavy)
Oracle needs roughly 2 GB+ of RAM and a large first download, so it is an optional profile:
```
docker compose --profile oracle up -d
```
The first start takes a few minutes. Watch `/health` until `oracle` shows `up`. The core API works without it.

## Try it (in Swagger UI at /docs, click "Try it out")
1. `GET /products` shows the 12 seeded products. `GET /products/stats/categories` runs a MongoDB aggregation.
2. `GET /users` lists the sample users. `POST /users` creates a new one.
3. `POST /orders` with:
   ```json
   {"user_id": 1, "items": [{"sku": "E-1001", "quantity": 2}, {"sku": "B-2002", "quantity": 1}]}
   ```
4. `GET /products/E-1001`: the stock went down by 2. `GET /logs` shows the activity log.
5. `POST /products/E-1001/reviews` adds a review inside the product document.
6. With Oracle running: `POST /etl/run`, then `GET /reports/sales/daily`, `GET /reports/sales/by-category`,
   `GET /reports/top-customers`, `GET /etl/runs`.

Failure cases to try: an unknown SKU (404), more quantity than stock (409), a duplicate email (409), a missing user (404).

## Connect with a database client (good for screenshots)
| Database | Address | Login |
|---|---|---|
| MySQL | `localhost:3307`, database `shop` | user and password from `.env` |
| MongoDB | `localhost:27017`, database `shop` | no login (local only) |
| Oracle | `localhost:1521/FREEPDB1` | `report_user` and the app password from `.env` |

All database ports are bound to `127.0.0.1`, so they are not reachable from other machines.

## Project structure
```
docker-compose.yml     MySQL, MongoDB, Oracle (profile), API
app/
  main.py              FastAPI routes and error handling
  logic.py             pure business logic (order lines, ETL transform), unit tested
  db_mysql.py          MySQL access (transaction for orders)
  db_mongo.py          MongoDB access (catalog, aggregation, logs)
  db_oracle.py         Oracle access (schema, load, reports)
  etl.py               extract -> transform -> load
  settings.py          configuration from environment variables
sql/                   MySQL schema + sample data, Oracle reporting tables
seed/products.json     sample product documents
tests/test_logic.py    unit tests
```

## Tests
```
python -m unittest discover -s tests -v
```
Covers order-line building (duplicate SKUs, stock, catalog prices) and the ETL transform (grouping, totals,
rounding, unknown categories). The database-backed parts are checked by running the stack.

## Design decisions
- **Price comes from the catalog, not the client**, so a client cannot choose its own price.
- **SKU is the shared key** between MySQL order items and MongoDB products.
- **Money uses `DECIMAL` / `Decimal`**, never floating point, so totals stay exact.
- **Oracle load is a full refresh in one transaction**, so the ETL is idempotent: running it twice gives the same result.
- **Ports bound to localhost, passwords in `.env`** (not committed), and the API runs as a non-root container user.

## Limitations and next steps
- **No distributed transaction.** MySQL commits the order first, then MongoDB stock is updated. If the stock update
  fails, the systems can disagree. A production system would use an outbox table or a saga pattern.
- ETL is a manual full refresh. Next: incremental loads using `MERGE`, and a scheduler (cron or Airflow).
- No authentication or rate limiting. Next: JWT auth and per-user order history.
- No payments or shipping states beyond `PAID` and `CANCELLED`.
- Add integration tests (for example with Testcontainers) and a CI pipeline.

## Troubleshooting
| Problem | Fix |
|---|---|
| `Copy .env.example to .env first` | Create the `.env` file (step 2 above) |
| Port 8000, 3307 or 27017 already in use | Stop the other program, or change the left-hand port number in `docker-compose.yml` |
| MySQL seed data missing after editing SQL | Init scripts run only on the first start: `docker compose down -v`, then start again (this deletes the data) |
| `/health` shows `oracle: down` | Start it with `--profile oracle` and wait a few minutes. It is optional |
| Oracle container exits | Give Docker Desktop more memory (Settings > Resources) |

## Screenshots
(Add: Swagger UI, `/health`, a MongoDB Compass view, a MySQL query, and the Oracle report output.)
