"""
Build the InsightCrew database from the real Olist e-commerce data.

Source: Brazilian E-Commerce Public Dataset by Olist, https://github.com/olist/work-at-olist-data (MIT License).
About 100,000 real, anonymized orders from the Olist marketplace in Brazil, 2016-2018.

Usage:  uv run python data/build_database.py
Reads the compressed CSV files in data/raw/ (downloading them from Olist's GitHub repo if they are missing)
and writes data/olist.db (SQLite, about 110 MB, not committed) with clean, English column names.
The app builds it automatically on first run (about 15 seconds).
"""
import gzip
import sqlite3
import urllib.request
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parent
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "olist.db"
SOURCE = "https://raw.githubusercontent.com/olist/work-at-olist-data/master/datasets/"
FILES = [
    "olist_customers_dataset.csv",
    "olist_orders_dataset.csv",
    "olist_order_items_dataset.csv",
    "olist_order_payments_dataset.csv",
    "olist_order_reviews_dataset.csv",
    "olist_products_dataset.csv",
    "olist_sellers_dataset.csv",
    "product_category_name_translation.csv",
]

SCHEMA = """
CREATE TABLE customers (
    customer_id TEXT PRIMARY KEY,          -- one per order (Olist creates a new id for every order)
    customer_unique_id TEXT NOT NULL,      -- PERSONAL IDENTIFIER: the same person across orders (blocked for the AI)
    zip_code_prefix TEXT NOT NULL,         -- PERSONAL DATA (blocked for the AI)
    city TEXT NOT NULL,
    state TEXT NOT NULL                    -- Brazilian state code, e.g. SP, RJ, MG
);
CREATE TABLE sellers (
    seller_id TEXT PRIMARY KEY,
    zip_code_prefix TEXT NOT NULL,         -- blocked for the AI
    city TEXT NOT NULL,
    state TEXT NOT NULL
);
CREATE TABLE products (
    product_id TEXT PRIMARY KEY,
    category TEXT,                         -- English category name, e.g. bed_bath_table
    weight_g REAL,
    photos_qty INTEGER
);
CREATE TABLE orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(customer_id),
    status TEXT NOT NULL,                  -- delivered | shipped | canceled | unavailable | invoiced | processing | ...
    purchased_at TEXT NOT NULL,            -- 'YYYY-MM-DD HH:MM:SS'
    approved_at TEXT,
    shipped_at TEXT,                       -- handed to the carrier
    delivered_at TEXT,                     -- delivered to the customer
    estimated_delivery_at TEXT             -- the delivery date promised to the customer
);
CREATE TABLE order_items (
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    item_no INTEGER NOT NULL,
    product_id TEXT NOT NULL REFERENCES products(product_id),
    seller_id TEXT NOT NULL REFERENCES sellers(seller_id),
    price REAL NOT NULL,                   -- Brazilian reais (R$), freight not included
    freight REAL NOT NULL,
    PRIMARY KEY (order_id, item_no)
);
CREATE TABLE payments (
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    payment_no INTEGER NOT NULL,
    payment_type TEXT NOT NULL,            -- credit_card | boleto | voucher | debit_card
    installments INTEGER NOT NULL,
    amount REAL NOT NULL,
    PRIMARY KEY (order_id, payment_no)
);
CREATE TABLE reviews (
    review_id TEXT NOT NULL,
    order_id TEXT NOT NULL REFERENCES orders(order_id),
    score INTEGER NOT NULL,                -- 1 to 5 stars
    comment_title TEXT,                    -- Portuguese, free text
    comment_message TEXT,                  -- Portuguese, free text
    created_at TEXT NOT NULL,
    PRIMARY KEY (review_id, order_id)
);
CREATE INDEX idx_orders_purchased ON orders(purchased_at);
CREATE INDEX idx_orders_customer ON orders(customer_id);
CREATE INDEX idx_items_product ON order_items(product_id);
CREATE INDEX idx_items_seller ON order_items(seller_id);
CREATE INDEX idx_reviews_order ON reviews(order_id);
"""


def download_missing():
    RAW_DIR.mkdir(exist_ok=True)
    for name in FILES:
        target = RAW_DIR / f"{name}.gz"
        if not target.exists():
            print(f"Downloading {name} ...")
            with urllib.request.urlopen(SOURCE + name) as response:
                target.write_bytes(gzip.compress(response.read()))


def build(db_path: Path = DB_PATH) -> dict:
    download_missing()
    read = lambda name: pd.read_csv(RAW_DIR / f"{name}.gz", dtype=str, keep_default_na=False)  # noqa: E731

    customers = read("olist_customers_dataset.csv").rename(columns={
        "customer_zip_code_prefix": "zip_code_prefix", "customer_city": "city", "customer_state": "state"})
    sellers = read("olist_sellers_dataset.csv").rename(columns={
        "seller_zip_code_prefix": "zip_code_prefix", "seller_city": "city", "seller_state": "state"})
    translation = dict(read("product_category_name_translation.csv").values)
    products = read("olist_products_dataset.csv")
    products = pd.DataFrame({
        "product_id": products.product_id,
        "category": products.product_category_name.map(lambda c: translation.get(c, c) if c else None),
        "weight_g": pd.to_numeric(products.product_weight_g, errors="coerce"),
        "photos_qty": pd.to_numeric(products.product_photos_qty, errors="coerce"),
    })
    orders = read("olist_orders_dataset.csv").rename(columns={
        "order_status": "status", "order_purchase_timestamp": "purchased_at", "order_approved_at": "approved_at",
        "order_delivered_carrier_date": "shipped_at", "order_delivered_customer_date": "delivered_at",
        "order_estimated_delivery_date": "estimated_delivery_at"})
    orders = orders.replace({"": None})
    items = read("olist_order_items_dataset.csv")
    items = pd.DataFrame({
        "order_id": items.order_id, "item_no": items.order_item_id.astype(int), "product_id": items.product_id,
        "seller_id": items.seller_id, "price": items.price.astype(float), "freight": items.freight_value.astype(float)})
    payments = read("olist_order_payments_dataset.csv")
    payments = pd.DataFrame({
        "order_id": payments.order_id, "payment_no": payments.payment_sequential.astype(int),
        "payment_type": payments.payment_type, "installments": payments.payment_installments.astype(int),
        "amount": payments.payment_value.astype(float)})
    reviews = read("olist_order_reviews_dataset.csv")
    reviews = pd.DataFrame({
        "review_id": reviews.review_id, "order_id": reviews.order_id, "score": reviews.review_score.astype(int),
        "comment_title": reviews.review_comment_title.replace({"": None}),
        "comment_message": reviews.review_comment_message.replace({"": None}),
        "created_at": reviews.review_creation_date}).drop_duplicates(["review_id", "order_id"])

    tmp = db_path.with_suffix(".building")
    if tmp.exists():
        tmp.unlink()
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    for name, df in [("customers", customers), ("sellers", sellers), ("products", products), ("orders", orders),
                     ("order_items", items), ("payments", payments), ("reviews", reviews)]:
        df.to_sql(name, con, if_exists="append", index=False)
    con.commit()
    con.execute("VACUUM")
    counts = {name: con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
              for name in ["customers", "sellers", "products", "orders", "order_items", "payments", "reviews"]}
    con.close()
    tmp.replace(db_path)  # only appears once complete, so a half-built database is never used
    return counts


if __name__ == "__main__":
    counts = build()
    print(f"Created {DB_PATH.name}: " + ", ".join(f"{k}={v:,}" for k, v in counts.items()))
