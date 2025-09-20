
from __future__ import annotations
from dataclasses import dataclass
from typing import Optional, List, Tuple
from sqlalchemy import create_engine, text
import pandas as pd

class DB:
    def __init__(self, url: str):
        self.engine = create_engine(url, future=True)

    def read_df(self, sql: str, params: dict | None = None) -> pd.DataFrame:
        with self.engine.connect() as con:
            return pd.read_sql(text(sql), con, params=params or {})

    def execute(self, sql: str, params: dict | None = None) -> None:
        with self.engine.begin() as con:
            con.execute(text(sql), params or {})

    def write_df(self, df: pd.DataFrame, table: str, if_exists: str = "append") -> None:
        with self.engine.begin() as con:
            df.to_sql(table, con, if_exists=if_exists, index=False)

def init_schema(db: DB) -> None:
    ddl = """
    CREATE TABLE IF NOT EXISTS dim_customer (
        customer_id TEXT PRIMARY KEY,
        customer_name TEXT NOT NULL,
        parent_id TEXT,
        lvl INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS dim_material (
        material_id TEXT PRIMARY KEY,
        material_name TEXT NOT NULL,
        parent_id TEXT,
        lvl INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS fact_history (
        year INTEGER NOT NULL,
        iso_week INTEGER NOT NULL,
        customer_id TEXT NOT NULL,
        material_id TEXT NOT NULL,
        qty REAL DEFAULT 0,
        revenue REAL DEFAULT 0,
        price REAL,
        PRIMARY KEY(year, iso_week, customer_id, material_id)
    );
    CREATE TABLE IF NOT EXISTS plan_header (
        plan_id TEXT PRIMARY KEY,
        plan_name TEXT NOT NULL,
        year INTEGER NOT NULL,
        plan_type TEXT NOT NULL, -- BASE or PROMO
        base_ref TEXT,
        created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS plan_line (
        plan_id TEXT NOT NULL,
        year INTEGER NOT NULL,
        iso_week INTEGER NOT NULL,
        plan_type TEXT NOT NULL, -- BASE or PROMO
        customer_id TEXT NOT NULL,
        material_id TEXT NOT NULL,
        qty REAL DEFAULT 0,
        revenue REAL DEFAULT 0,
        price REAL,
        promo_name TEXT,
        discount_pct REAL,
        updated_at TEXT,
        updated_by TEXT,
        PRIMARY KEY(plan_id, year, iso_week, customer_id, material_id)
    );
    """
    for stmt in ddl.strip().split(";"):
        s = stmt.strip()
        if s:
            db.execute(s + ";")

def seed_sample(db: DB) -> None:
    # Seed dims if empty
    n = db.read_df("SELECT COUNT(*) as n FROM dim_customer")["n"].iloc[0]
    if n == 0:
        customers = [
            ("C-GRP", "Retail Group", None, 0),
            ("C-ALDI", "ALDI Süd", "C-GRP", 1),
            ("C-REWE", "REWE Group", "C-GRP", 1),
            ("C-ALDI-01", "ALDI Region 01", "C-ALDI", 2),
            ("C-ALDI-02", "ALDI Region 02", "C-ALDI", 2),
            ("C-REWE-01", "REWE Region 01", "C-REWE", 2),
            ("C-REWE-02", "REWE Region 02", "C-REWE", 2),
        ]
        materials = [
            ("M-ALL", "All Products", None, 0),
            ("M-DAIRY", "Dairy", "M-ALL", 1),
            ("M-CHEESE", "Cheese", "M-ALL", 1),
            ("M-YOG", "Yogurt", "M-DAIRY", 2),
            ("M-MOZ", "Mozzarella", "M-CHEESE", 2),
            ("P-100", "Drinkable Yogurt 500ml", "M-YOG", 3),
            ("P-200", "Mozzarella 200g", "M-MOZ", 3),
        ]
        pd.DataFrame(customers, columns=["customer_id","customer_name","parent_id","lvl"]).to_sql("dim_customer", db.engine, if_exists="append", index=False)
        pd.DataFrame(materials, columns=["material_id","material_name","parent_id","lvl"]).to_sql("dim_material", db.engine, if_exists="append", index=False)

    # Seed weekly history for last year if not present
    y = pd.Timestamp.now().year - 1
    existing = db.read_df("SELECT COUNT(*) as n FROM fact_history WHERE year=:y", {"y": y})["n"].iloc[0]
    if existing == 0:
        weeks = list(range(1, 53))
        leaves_c = db.read_df("SELECT customer_id FROM dim_customer WHERE lvl=2")["customer_id"].tolist()
        leaves_m = ["P-100","P-200"]
        rows = []
        for w in weeks:
            for c in leaves_c:
                for m in leaves_m:
                    base_qty = 2200 if m=="P-100" else 1300
                    seasonality = 1.0 + 0.15*np.sin(2*np.pi*(w/52.0))
                    qty = base_qty * seasonality
                    price = 0.95 if m=="P-100" else 1.29
                    revenue = qty*price
                    rows.append((y, w, c, m, qty, revenue, price))
        dfh = pd.DataFrame(rows, columns=["year","iso_week","customer_id","material_id","qty","revenue","price"])
        dfh.to_sql("fact_history", db.engine, if_exists="append", index=False)
