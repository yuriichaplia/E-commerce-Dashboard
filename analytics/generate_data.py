"""
Synthetic data generator for the E-Commerce Dashboard project.

Creates products, customers, orders, and order_items, then loads them into
PostgreSQL. Run this before analytics_pipeline.py.
"""

from __future__ import annotations

import io
import os
import random
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import psycopg2
from dotenv import load_dotenv


load_dotenv()

SEED = 42
START_DATE = datetime(2022, 1, 1)
END_DATE = datetime(2024, 12, 31)

N_CUSTOMERS = 2_000
N_ORDERS = 18_000

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent if BASE_DIR.name.lower() in {"analytics", "src", "scripts"} else BASE_DIR
OUTPUT_CSV_DIR = PROJECT_ROOT / "output_csv"


CATEGORIES = {
    "Electronics": {
        "products": [
            "Wireless Earbuds", "Smart Watch", "Laptop Stand", "USB-C Hub",
            "Webcam", "Portable Speaker", "Phone Case", "Screen Protector",
            "Keyboard", "Mouse",
        ],
        "base_price": (15, 350),
    },
    "Home & Kitchen": {
        "products": [
            "Coffee Maker", "Air Fryer", "Knife Set", "Cutting Board",
            "Blender", "Toaster", "Dish Rack", "Food Container",
            "Tea Kettle", "Spice Rack",
        ],
        "base_price": (10, 180),
    },
    "Clothing": {
        "products": [
            "Running Shoes", "Denim Jeans", "Casual T-Shirt", "Winter Jacket",
            "Sports Socks", "Baseball Cap", "Hoodie", "Dress Shirt",
            "Yoga Pants", "Sneakers",
        ],
        "base_price": (8, 120),
    },
    "Books": {
        "products": [
            "Python for Data Science", "Business Analytics", "Machine Learning",
            "Marketing Strategy", "Leadership", "Finance Basics",
            "Design Thinking", "UX Research", "Product Management", "Statistics",
        ],
        "base_price": (8, 45),
    },
    "Beauty": {
        "products": [
            "Face Serum", "Moisturizer", "Lip Gloss", "Mascara",
            "Foundation", "Perfume", "Hair Mask", "Nail Polish",
            "Eye Cream", "Sunscreen",
        ],
        "base_price": (5, 80),
    },
    "Sports": {
        "products": [
            "Yoga Mat", "Resistance Bands", "Dumbbells", "Jump Rope",
            "Water Bottle", "Gym Bag", "Protein Shaker", "Foam Roller",
            "Fitness Tracker", "Swim Goggles",
        ],
        "base_price": (6, 90),
    },
}

CITIES = [
    ("New York", "NY", "Northeast"),
    ("Los Angeles", "CA", "West"),
    ("Chicago", "IL", "Midwest"),
    ("Houston", "TX", "South"),
    ("Phoenix", "AZ", "West"),
    ("Philadelphia", "PA", "Northeast"),
    ("San Antonio", "TX", "South"),
    ("San Diego", "CA", "West"),
    ("Dallas", "TX", "South"),
    ("San Jose", "CA", "West"),
    ("Austin", "TX", "South"),
    ("Jacksonville", "FL", "South"),
    ("Seattle", "WA", "West"),
    ("Denver", "CO", "West"),
    ("Boston", "MA", "Northeast"),
    ("Nashville", "TN", "South"),
    ("Portland", "OR", "West"),
    ("Las Vegas", "NV", "West"),
    ("Memphis", "TN", "South"),
    ("Atlanta", "GA", "South"),
]

CUSTOMER_SEGMENTS = ["Consumer", "Corporate", "Home Office"]
ORDER_STATUSES = ["Delivered", "Shipped", "Processing", "Returned", "Cancelled"]
ORDER_STATUS_WEIGHTS = [72, 10, 5, 8, 5]


def db_connection():
    database = os.getenv("DATABASE") or os.getenv("DB_NAME")

    required = {
        "DB_USER": os.getenv("DB_USER"),
        "DB_HOST": os.getenv("DB_HOST"),
        "DATABASE or DB_NAME": database,
        "DB_PASSWORD": os.getenv("DB_PASSWORD"),
        "DB_PORT": os.getenv("DB_PORT", "5432"),
    }

    missing = [key for key, value in required.items() if not value]
    if missing:
        raise RuntimeError(f"Missing database environment variables: {', '.join(missing)}")

    return psycopg2.connect(
        user=os.getenv("DB_USER"),
        host=os.getenv("DB_HOST"),
        database=database,
        password=os.getenv("DB_PASSWORD"),
        port=os.getenv("DB_PORT", "5432"),
    )


def reset_random_state() -> None:
    random.seed(SEED)
    np.random.seed(SEED)


def random_date(start: datetime, end: datetime) -> datetime:
    days = (end - start).days
    return start + timedelta(days=random.randint(0, days))


def seasonal_weight(dt: datetime) -> float:
    weights = {
        1: 0.60,
        2: 0.70,
        3: 0.80,
        4: 0.90,
        5: 0.95,
        6: 1.00,
        7: 1.10,
        8: 1.00,
        9: 0.90,
        10: 1.10,
        11: 1.40,
        12: 1.50,
    }

    return weights[dt.month]


def seasonal_order_date() -> datetime:
    while True:
        order_date = random_date(START_DATE, END_DATE)
        if random.random() < seasonal_weight(order_date) / 1.5:
            return order_date


def build_products() -> pd.DataFrame:
    products = []
    product_number = 1

    for category, details in CATEGORIES.items():
        low_price, high_price = details["base_price"]

        for product_name in details["products"]:
            price = round(random.uniform(low_price, high_price), 2)
            cost = round(price * random.uniform(0.35, 0.65), 2)

            products.append({
                "product_id": f"P{product_number:04d}",
                "name": product_name,
                "category": category,
                "price": price,
                "cost": cost,
                "stock_qty": random.randint(50, 500),
            })

            product_number += 1

    return pd.DataFrame(products)


def build_customers() -> pd.DataFrame:
    customers = []

    for customer_number in range(1, N_CUSTOMERS + 1):
        city, state, region = random.choice(CITIES)
        registration_date = random_date(START_DATE, END_DATE)

        customers.append({
            "customer_id": f"C{customer_number:05d}",
            "first_name": f"FirstName{customer_number}",
            "last_name": f"LastName{customer_number}",
            "email": f"customer{customer_number}@email.com",
            "city": city,
            "state": state,
            "region": region,
            "segment": random.choice(CUSTOMER_SEGMENTS),
            "registration_date": registration_date.strftime("%Y-%m-%d"),
        })

    return pd.DataFrame(customers)


def build_orders(customers: pd.DataFrame, products: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    orders = []
    order_items = []

    for order_number in range(1, N_ORDERS + 1):
        order_date = seasonal_order_date()
        customer = customers.sample(1).iloc[0]

        item_count = random.choices([1, 2, 3, 4, 5], weights=[45, 30, 15, 7, 3])[0]
        selected_products = products.sample(item_count)

        order_revenue = 0
        order_cost = 0
        order_quantity = 0

        for _, product in selected_products.iterrows():
            quantity = random.randint(1, 4)
            discount = random.choices([0, 0.05, 0.10, 0.15, 0.20], weights=[55, 20, 12, 8, 5])[0]
            unit_revenue = round(product["price"] * (1 - discount), 2)

            order_items.append({
                "item_id": f"I{order_number:06d}{len(order_items) + 1:02d}",
                "order_id": f"O{order_number:06d}",
                "product_id": product["product_id"],
                "quantity": quantity,
                "unit_price": product["price"],
                "discount": discount,
                "line_revenue": round(unit_revenue * quantity, 2),
                "line_cost": round(product["cost"] * quantity, 2),
            })

            order_revenue += unit_revenue * quantity
            order_cost += product["cost"] * quantity
            order_quantity += quantity

        orders.append({
            "order_id": f"O{order_number:06d}",
            "customer_id": customer["customer_id"],
            "order_date": order_date.strftime("%Y-%m-%d"),
            "status": random.choices(ORDER_STATUSES, weights=ORDER_STATUS_WEIGHTS)[0],
            "total_revenue": round(order_revenue, 2),
            "total_cost": round(order_cost, 2),
            "total_profit": round(order_revenue - order_cost, 2),
            "total_qty": order_quantity,
            "n_items": item_count,
        })

    return pd.DataFrame(orders), pd.DataFrame(order_items)


def copy_dataframe(conn, df: pd.DataFrame, table_name: str) -> None:
    buffer = io.StringIO()
    df.to_csv(buffer, index=False, header=False)
    buffer.seek(0)

    columns = ", ".join(df.columns)
    copy_sql = f"COPY {table_name} ({columns}) FROM STDIN WITH CSV"

    with conn.cursor() as cursor:
        cursor.copy_expert(copy_sql, buffer)


def clear_tables(conn) -> None:
    with conn.cursor() as cursor:
        cursor.execute("""
            TRUNCATE TABLE
                order_items,
                orders,
                customers,
                products
            RESTART IDENTITY CASCADE;
        """)


def load_to_postgres(tables: dict[str, pd.DataFrame], replace_existing: bool = True) -> None:
    with db_connection() as conn:
        if replace_existing:
            clear_tables(conn)

        copy_dataframe(conn, tables["products"], "products")
        copy_dataframe(conn, tables["customers"], "customers")
        copy_dataframe(conn, tables["orders"], "orders")
        copy_dataframe(conn, tables["order_items"], "order_items")

        conn.commit()


def save_raw_csv(tables: dict[str, pd.DataFrame]) -> None:
    OUTPUT_CSV_DIR.mkdir(parents=True, exist_ok=True)

    tables["products"].to_csv(OUTPUT_CSV_DIR / "products.csv", index=False)
    tables["customers"].to_csv(OUTPUT_CSV_DIR / "customers.csv", index=False)
    tables["orders"].to_csv(OUTPUT_CSV_DIR / "orders.csv", index=False)
    tables["order_items"].to_csv(OUTPUT_CSV_DIR / "order_items.csv", index=False)


def print_summary(tables: dict[str, pd.DataFrame]) -> None:
    print("\nGenerated data")
    print(f"products: {len(tables['products']):,}")
    print(f"customers: {len(tables['customers']):,}")
    print(f"orders: {len(tables['orders']):,}")
    print(f"order_items: {len(tables['order_items']):,}")


def generate_tables() -> dict[str, pd.DataFrame]:
    reset_random_state()

    products = build_products()
    customers = build_customers()
    orders, order_items = build_orders(customers, products)

    return {
        "products": products,
        "customers": customers,
        "orders": orders,
        "order_items": order_items,
    }


def run(save_csv: bool = False) -> None:
    tables = generate_tables()

    print_summary(tables)
    load_to_postgres(tables, replace_existing=True)

    if save_csv:
        save_raw_csv(tables)
        print(f"Raw CSV files saved to: {OUTPUT_CSV_DIR}")

    print("Data loaded into PostgreSQL")


if __name__ == "__main__":
    run(save_csv=False)
