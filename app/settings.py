"""All configuration comes from environment variables (set by docker-compose)."""
import os
from pathlib import Path

BASE = Path(__file__).resolve().parent
SQL_DIR = Path(os.getenv("SQL_DIR", BASE.parent / "sql"))
SEED_DIR = Path(os.getenv("SEED_DIR", BASE.parent / "seed"))

MYSQL = {
    "host": os.getenv("MYSQL_HOST", "localhost"),
    "port": int(os.getenv("MYSQL_PORT", "3306")),
    "user": os.getenv("MYSQL_USER", "shop_user"),
    "password": os.getenv("MYSQL_PASSWORD", ""),
    "database": os.getenv("MYSQL_DATABASE", "shop"),
    "connect_timeout": 5,
}

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "shop")

ORACLE_USER = os.getenv("ORACLE_USER", "report_user")
ORACLE_PASSWORD = os.getenv("ORACLE_PASSWORD", "")
ORACLE_DSN = (f"{os.getenv('ORACLE_HOST', 'localhost')}:{os.getenv('ORACLE_PORT', '1521')}"
              f"/{os.getenv('ORACLE_SERVICE', 'FREEPDB1')}")
