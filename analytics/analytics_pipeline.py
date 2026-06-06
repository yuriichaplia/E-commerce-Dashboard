"""
Analytics pipeline for the E-Commerce Dashboard project.

Reads data from PostgreSQL, builds KPI tables, exports chart images, and writes
analytics_summary.json for the dashboard.
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
import seaborn as sns
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler


load_dotenv()

REF_DATE = pd.Timestamp("2025-01-01")
EXCLUDED_STATUSES = ("Cancelled", "Returned")
RANDOM_STATE = 42

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent if BASE_DIR.name.lower() in {"analytics", "src", "scripts"} else BASE_DIR

OUTPUT_CSV_DIR = PROJECT_ROOT / "output_csv"
OUTPUT_CHARTS_DIR = PROJECT_ROOT / "output_charts"
SUMMARY_PATH = PROJECT_ROOT / "analytics_summary.json"


SQL = {
    "monthly_revenue": """
        SELECT
            TO_CHAR(order_date, 'YYYY-MM') AS month,
            COUNT(order_id) AS n_orders,
            ROUND(SUM(total_revenue)::numeric, 2) AS revenue,
            ROUND(SUM(total_profit)::numeric, 2) AS profit,
            ROUND(AVG(total_revenue)::numeric, 2) AS aov
        FROM orders
        WHERE status NOT IN ('Cancelled', 'Returned')
        GROUP BY 1
        ORDER BY 1;
    """,

    "top_products": """
        SELECT
            p.product_id,
            p.name,
            p.category,
            SUM(oi.quantity) AS units_sold,
            ROUND(SUM(oi.line_revenue)::numeric, 2) AS revenue,
            ROUND(SUM(oi.line_revenue - oi.line_cost)::numeric, 2) AS profit,
            ROUND(AVG(oi.discount)::numeric * 100, 1) AS avg_discount_pct
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
        JOIN orders o ON oi.order_id = o.order_id
        WHERE o.status NOT IN ('Cancelled', 'Returned')
        GROUP BY p.product_id, p.name, p.category
        ORDER BY revenue DESC
        LIMIT 20;
    """,

    "clv": """
        SELECT
            c.customer_id,
            c.segment,
            c.region,
            COUNT(DISTINCT o.order_id) AS n_orders,
            ROUND(SUM(o.total_revenue)::numeric, 2) AS total_revenue,
            ROUND(AVG(o.total_revenue)::numeric, 2) AS avg_order_value,
            MIN(o.order_date) AS first_order,
            MAX(o.order_date) AS last_order,
            (MAX(o.order_date) - MIN(o.order_date))::int AS customer_tenure_days
        FROM customers c
        JOIN orders o ON c.customer_id = o.customer_id
        WHERE o.status NOT IN ('Cancelled', 'Returned')
        GROUP BY c.customer_id, c.segment, c.region
        HAVING COUNT(DISTINCT o.order_id) >= 1;
    """,

    "new_vs_repeat": """
        WITH first_orders AS (
            SELECT customer_id, MIN(order_date) AS first_date
            FROM orders
            WHERE status NOT IN ('Cancelled', 'Returned')
            GROUP BY customer_id
        )
        SELECT
            TO_CHAR(o.order_date, 'YYYY-MM') AS month,
            SUM(CASE WHEN o.order_date = f.first_date THEN 1 ELSE 0 END) AS new_customers,
            SUM(CASE WHEN o.order_date > f.first_date THEN 1 ELSE 0 END) AS repeat_orders
        FROM orders o
        JOIN first_orders f ON o.customer_id = f.customer_id
        WHERE o.status NOT IN ('Cancelled', 'Returned')
        GROUP BY 1
        ORDER BY 1;
    """,

    "low_performers": """
        SELECT
            p.product_id,
            p.name,
            p.category,
            p.price,
            COALESCE(SUM(oi.quantity), 0) AS units_sold,
            COALESCE(ROUND(SUM(oi.line_revenue)::numeric, 2), 0) AS revenue,
            COALESCE(ROUND(AVG(oi.discount)::numeric * 100, 1), 0) AS avg_discount_pct
        FROM products p
        LEFT JOIN order_items oi ON p.product_id = oi.product_id
        LEFT JOIN orders o ON oi.order_id = o.order_id
            AND o.status NOT IN ('Cancelled', 'Returned')
        GROUP BY p.product_id, p.name, p.category, p.price
        HAVING COALESCE(SUM(oi.quantity), 0) < 100
        ORDER BY revenue ASC
        LIMIT 15;
    """,

    "category_perf": """
        SELECT
            p.category,
            COUNT(DISTINCT o.order_id) AS n_orders,
            SUM(oi.quantity) AS units_sold,
            ROUND(SUM(oi.line_revenue)::numeric, 2) AS revenue,
            ROUND(SUM(oi.line_revenue - oi.line_cost)::numeric, 2) AS profit,
            ROUND(
                SUM(oi.line_revenue - oi.line_cost)::numeric
                / NULLIF(SUM(oi.line_revenue)::numeric, 0) * 100,
                1
            ) AS margin_pct,
            ROUND(AVG(oi.discount)::numeric * 100, 1) AS avg_discount_pct
        FROM order_items oi
        JOIN products p ON oi.product_id = p.product_id
        JOIN orders o ON oi.order_id = o.order_id
        WHERE o.status NOT IN ('Cancelled', 'Returned')
        GROUP BY p.category
        ORDER BY revenue DESC;
    """,

    "region": """
        SELECT
            c.region,
            c.state,
            COUNT(DISTINCT o.order_id) AS n_orders,
            ROUND(SUM(o.total_revenue)::numeric, 2) AS revenue,
            ROUND(AVG(o.total_revenue)::numeric, 2) AS aov
        FROM orders o
        JOIN customers c ON o.customer_id = c.customer_id
        WHERE o.status NOT IN ('Cancelled', 'Returned')
        GROUP BY c.region, c.state
        ORDER BY revenue DESC;
    """,
}


RAW_SQL = {
    "orders": "SELECT * FROM orders;",
    "customers": "SELECT * FROM customers;",
    "products": "SELECT * FROM products;",
    "order_items": "SELECT * FROM order_items;",
}


CHART = {
    "bg": "#f3f1ea",
    "surface": "#fffdf8",
    "surface_2": "#f8f5ed",
    "line": "#ded8ca",
    "line_strong": "#c8beac",
    "text": "#18212b",
    "muted": "#6d746f",
    "soft": "#9da39d",
    "navy": "#1f3a5f",
    "forest": "#2f5d50",
    "clay": "#a85f3d",
    "gold": "#9b7b37",
    "plum": "#654d73",
    "teal": "#356f73",
}

COLORS = [
    CHART["navy"],
    CHART["forest"],
    CHART["gold"],
    CHART["clay"],
    CHART["plum"],
    CHART["teal"],
]


def db_engine():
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

    url = URL.create(
        drivername="postgresql+psycopg2",
        username=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        host=os.getenv("DB_HOST"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=database,
    )

    return create_engine(url)


def load_data(engine) -> dict[str, pd.DataFrame]:
    data = {}

    with engine.connect() as conn:
        for name, query in SQL.items():
            data[name] = pd.read_sql_query(query, conn)

        for name, query in RAW_SQL.items():
            data[name] = pd.read_sql_query(query, conn)

    return data


def to_numeric(df: pd.DataFrame) -> pd.DataFrame:
    numeric_cols = [
        "n_orders", "units_sold", "revenue", "profit", "aov", "avg_discount_pct",
        "margin_pct", "price", "cost", "stock_qty", "total_revenue", "total_cost",
        "total_profit", "total_qty", "n_items", "quantity", "unit_price",
        "discount", "line_revenue", "line_cost", "avg_order_value",
        "customer_tenure_days",
    ]

    df = df.copy()
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df


def prepare(data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    data = {name: to_numeric(df) for name, df in data.items()}

    orders = data["orders"].copy()
    customers = data["customers"].copy()
    clv = data["clv"].copy()
    monthly = data["monthly_revenue"].copy()

    orders["order_date"] = pd.to_datetime(orders["order_date"])
    customers["registration_date"] = pd.to_datetime(customers["registration_date"])
    clv["first_order"] = pd.to_datetime(clv["first_order"])
    clv["last_order"] = pd.to_datetime(clv["last_order"])
    monthly["month"] = pd.to_datetime(monthly["month"])

    orders["year"] = orders["order_date"].dt.year
    orders["month"] = orders["order_date"].dt.month
    orders["quarter"] = orders["order_date"].dt.quarter
    orders["day_of_week"] = orders["order_date"].dt.dayofweek
    orders["week"] = orders["order_date"].dt.isocalendar().week.astype(int)
    orders["profit_margin"] = (
        orders["total_profit"] / orders["total_revenue"].replace(0, np.nan)
    ).round(3)

    clv["days_since_last"] = (REF_DATE - clv["last_order"]).dt.days
    clv["clv_score"] = clv["total_revenue"] * np.log1p(clv["n_orders"])

    monthly["mom_growth"] = monthly["revenue"].pct_change() * 100

    data["orders"] = orders
    data["customers"] = customers
    data["clv"] = clv
    data["monthly_revenue"] = monthly

    return data


def active_orders(orders: pd.DataFrame) -> pd.DataFrame:
    return orders[~orders["status"].isin(EXCLUDED_STATUSES)].copy()


def kpis(orders: pd.DataFrame, clv: pd.DataFrame) -> dict[str, float | int]:
    active = active_orders(orders)

    total_revenue = active["total_revenue"].sum()
    total_profit = active["total_profit"].sum()
    repeat_customers = (clv["n_orders"] > 1).sum()
    inactive_customers = (clv["days_since_last"] > 180).sum()

    return {
        "total_revenue": round(total_revenue, 2),
        "total_profit": round(total_profit, 2),
        "overall_margin": round(total_profit / total_revenue * 100, 1),
        "aov": round(active["total_revenue"].mean(), 2),
        "n_orders": int(len(active)),
        "n_customers": int(clv["customer_id"].nunique()),
        "avg_clv": round(clv["total_revenue"].mean(), 2),
        "median_clv": round(clv["total_revenue"].median(), 2),
        "repeat_buyer_rate": round(repeat_customers / len(clv) * 100, 1),
        "inactive_customer_rate_180d": round(inactive_customers / len(clv) * 100, 1),
        "cancel_rate": round((orders["status"] == "Cancelled").mean() * 100, 1),
        "return_rate": round((orders["status"] == "Returned").mean() * 100, 1),
    }


def cohort_retention(orders: pd.DataFrame, periods: int = 13) -> pd.DataFrame:
    df = orders[["customer_id", "order_date"]].copy()

    df["cohort_month"] = df.groupby("customer_id")["order_date"].transform("min").dt.to_period("M")
    df["order_period"] = df["order_date"].dt.to_period("M")
    df["period_number"] = (df["order_period"] - df["cohort_month"]).apply(lambda x: x.n)

    pivot = df.groupby(["cohort_month", "period_number"])["customer_id"].nunique().unstack()
    retention = pivot.divide(pivot[0], axis=0).round(3) * 100

    return retention.iloc[:, :periods]


def rfm_segments(clv: pd.DataFrame) -> tuple[pd.DataFrame, dict[int, float], int]:
    rfm = clv[["customer_id", "days_since_last", "n_orders", "total_revenue"]].copy()
    rfm.columns = ["customer_id", "recency", "frequency", "monetary"]
    rfm = rfm.dropna()

    if len(rfm) < 3:
        rfm["cluster"] = 0
        rfm["segment"] = "Customers"
        return rfm, {}, 1

    scaled = StandardScaler().fit_transform(rfm[["recency", "frequency", "monetary"]])

    scores = {}
    max_k = min(7, len(rfm) - 1)

    for k in range(2, max_k + 1):
        model = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=10)
        labels = model.fit_predict(scaled)
        scores[k] = float(silhouette_score(scaled, labels))

    best_k = max(scores, key=scores.get)

    final_model = KMeans(n_clusters=best_k, random_state=RANDOM_STATE, n_init=10)
    rfm["cluster"] = final_model.fit_predict(scaled)

    means = rfm.groupby("cluster")[["recency", "frequency", "monetary"]].mean()
    ordered_clusters = means["monetary"].sort_values(ascending=False).index.tolist()

    labels = [
        "Champions",
        "Loyal Customers",
        "Potential Loyalists",
        "At Risk / Churn",
        "Occasional Buyers",
        "Low Value Buyers",
    ]

    mapping = {
        cluster: labels[i] if i < len(labels) else f"Segment {i + 1}"
        for i, cluster in enumerate(ordered_clusters)
    }

    rfm["segment"] = rfm["cluster"].map(mapping)

    return rfm, scores, best_k


def segment_summary(rfm: pd.DataFrame) -> list[dict[str, Any]]:
    return (
        rfm.groupby("segment")
        .agg(
            count=("customer_id", "count"),
            avg_revenue=("monetary", "mean"),
            avg_recency=("recency", "mean"),
            avg_frequency=("frequency", "mean"),
        )
        .round(1)
        .reset_index()
        .sort_values("avg_revenue", ascending=False)
        .to_dict(orient="records")
    )


def cohort_json(retention: pd.DataFrame) -> dict[str, Any]:
    return {
        "headers": [f"M+{int(col)}" for col in retention.columns],
        "rows": [
            {
                "label": str(idx),
                "vals": [None if pd.isna(v) else round(float(v), 1) for v in row.values],
            }
            for idx, row in retention.iterrows()
        ],
    }


def set_chart_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": CHART["bg"],
        "savefig.facecolor": CHART["bg"],
        "axes.facecolor": CHART["surface"],
        "axes.edgecolor": CHART["line"],
        "axes.labelcolor": CHART["muted"],
        "axes.titlecolor": CHART["text"],
        "text.color": CHART["text"],
        "xtick.color": CHART["muted"],
        "ytick.color": CHART["muted"],
        "grid.color": CHART["line"],
        "grid.alpha": 0.7,
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 15,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "legend.fontsize": 9,
    })


def clean_axes(ax) -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(CHART["line"])
    ax.spines["bottom"].set_color(CHART["line"])
    ax.grid(axis="y", linestyle="-", linewidth=0.8)
    ax.set_axisbelow(True)


def money_k(value: float, _pos: int) -> str:
    return f"${value / 1000:.0f}K" if value >= 1000 else f"${value:.0f}"


def save_revenue_chart(monthly: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(13, 5.2))

    ax.fill_between(monthly["month"], monthly["revenue"], alpha=0.10, color=CHART["navy"])
    ax.plot(monthly["month"], monthly["revenue"], color=CHART["navy"], lw=2.7, label="Revenue")

    ax.fill_between(monthly["month"], monthly["profit"], alpha=0.08, color=CHART["forest"])
    ax.plot(monthly["month"], monthly["profit"], color=CHART["forest"], lw=2.4, ls="--", label="Profit")

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(money_k))
    ax.set_title("Monthly revenue and profit")
    ax.set_xlabel("")
    ax.set_ylabel("USD")
    ax.legend(frameon=False, loc="upper left")
    clean_axes(ax)

    fig.tight_layout()
    fig.savefig(OUTPUT_CHARTS_DIR / "revenue_trend.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_category_chart(category: pd.DataFrame) -> None:
    fig, ax1 = plt.subplots(figsize=(11, 5.2))

    ax1.bar(category["category"], category["revenue"] / 1e6, color=COLORS[:len(category)], alpha=0.88, zorder=3)
    ax1.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:.1f}M"))
    ax1.set_title("Category revenue and margin")
    ax1.set_ylabel("Revenue")
    ax1.tick_params(axis="x", rotation=18)
    clean_axes(ax1)

    ax2 = ax1.twinx()
    ax2.plot(category["category"], category["margin_pct"], marker="o", color=CHART["clay"], lw=2.2, ms=6)
    ax2.set_ylabel("Margin %", color=CHART["clay"])
    ax2.tick_params(axis="y", colors=CHART["clay"])
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_color(CHART["line"])

    fig.tight_layout()
    fig.savefig(OUTPUT_CHARTS_DIR / "category_perf.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_top_products_chart(top_products: pd.DataFrame) -> None:
    top10 = top_products.head(10).sort_values("revenue")

    fig, ax = plt.subplots(figsize=(10.5, 6))
    ax.barh(top10["name"], top10["revenue"] / 1000, color=CHART["navy"], alpha=0.88, label="Revenue")

    ax2 = ax.twiny()
    ax2.barh(top10["name"], top10["profit"] / 1000, color=CHART["forest"], alpha=0.42, label="Profit")

    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:.0f}K"))
    ax2.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:.0f}K"))

    ax.set_title("Top products by revenue")
    ax.set_xlabel("Revenue", color=CHART["navy"])
    ax2.set_xlabel("Profit", color=CHART["forest"])
    clean_axes(ax)
    ax2.spines["top"].set_color(CHART["line"])
    ax2.spines["right"].set_visible(False)
    ax2.spines["left"].set_visible(False)

    fig.tight_layout()
    fig.savefig(OUTPUT_CHARTS_DIR / "top_products.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_rfm_chart(rfm: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(10, 6))
    segment_colors = {segment: color for segment, color in zip(rfm["segment"].unique(), COLORS)}

    for segment, group in rfm.groupby("segment"):
        ax.scatter(
            group["recency"],
            group["monetary"],
            s=18,
            alpha=0.52,
            color=segment_colors.get(segment, CHART["soft"]),
            label=segment,
            edgecolors="none",
        )

    ax.set_xlabel("Recency, days since last purchase")
    ax.set_ylabel("Customer revenue")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(money_k))
    ax.set_title("RFM customer segments")
    ax.legend(frameon=False, loc="upper right")
    clean_axes(ax)

    fig.tight_layout()
    fig.savefig(OUTPUT_CHARTS_DIR / "rfm_segments.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_cohort_chart(retention: pd.DataFrame) -> None:
    plot_data = retention.tail(24).iloc[:, :12].copy()
    plot_data.index = plot_data.index.astype(str)

    fig, ax = plt.subplots(figsize=(13.5, 7))
    sns.heatmap(
        plot_data,
        annot=True,
        fmt=".0f",
        cmap=sns.light_palette(CHART["navy"], as_cmap=True),
        ax=ax,
        linewidths=0.4,
        linecolor=CHART["surface"],
        cbar_kws={"label": "Retention %"},
        annot_kws={"size": 7, "color": CHART["text"]},
    )

    ax.set_title("Monthly cohort retention")
    ax.set_xlabel("Months since first purchase")
    ax.set_ylabel("Cohort month")
    ax.tick_params(colors=CHART["muted"])
    ax.figure.axes[-1].tick_params(colors=CHART["muted"])

    fig.tight_layout()
    fig.savefig(OUTPUT_CHARTS_DIR / "cohort_retention.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_new_repeat_chart(df: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(12.5, 4.5))

    ax.bar(df["month"], df["new_customers"], label="New customers", color=CHART["navy"], alpha=0.88)
    ax.bar(df["month"], df["repeat_orders"], bottom=df["new_customers"], label="Repeat orders", color=CHART["forest"], alpha=0.82)

    ax.set_title("New and repeat orders")
    ax.set_xlabel("")
    ax.set_ylabel("Orders")
    ax.legend(frameon=False, loc="upper left")
    ax.tick_params(axis="x", rotation=45)
    clean_axes(ax)

    fig.tight_layout()
    fig.savefig(OUTPUT_CHARTS_DIR / "new_vs_repeat.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_clv_chart(clv: pd.DataFrame, metrics: dict[str, Any]) -> None:
    fig, ax = plt.subplots(figsize=(10, 5.2))
    clipped = clv["total_revenue"].clip(upper=clv["total_revenue"].quantile(0.99))

    ax.hist(clipped, bins=55, color=CHART["navy"], alpha=0.86, edgecolor=CHART["surface"])
    ax.axvline(metrics["avg_clv"], color=CHART["gold"], lw=2.3, ls="--", label=f"Mean ${metrics['avg_clv']:,.0f}")
    ax.axvline(metrics["median_clv"], color=CHART["forest"], lw=2.3, label=f"Median ${metrics['median_clv']:,.0f}")

    ax.set_title("Customer revenue distribution")
    ax.set_xlabel("Revenue per customer")
    ax.set_ylabel("Customers")
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(money_k))
    ax.legend(frameon=False)
    clean_axes(ax)

    fig.tight_layout()
    fig.savefig(OUTPUT_CHARTS_DIR / "clv_dist.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_region_chart(region: pd.DataFrame) -> None:
    region_agg = region.groupby("region")[["revenue", "n_orders"]].sum().sort_values("revenue", ascending=False)

    fig, ax = plt.subplots(figsize=(8.5, 5.2))
    bars = ax.bar(region_agg.index, region_agg["revenue"] / 1e6, color=COLORS[:len(region_agg)], alpha=0.88)

    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"${x:.1f}M"))
    ax.set_title("Revenue by region")
    ax.set_xlabel("")
    ax.set_ylabel("Revenue")
    clean_axes(ax)

    for bar, value in zip(bars, region_agg["revenue"]):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.025,
            f"${value / 1e6:.1f}M",
            ha="center",
            fontsize=9,
            color=CHART["text"],
        )

    fig.tight_layout()
    fig.savefig(OUTPUT_CHARTS_DIR / "region_revenue.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def save_charts(data: dict[str, pd.DataFrame], rfm: pd.DataFrame, retention: pd.DataFrame, metrics: dict[str, Any]) -> None:
    set_chart_style()

    save_revenue_chart(data["monthly_revenue"])
    save_category_chart(data["category_perf"])
    save_top_products_chart(data["top_products"])
    save_rfm_chart(rfm)
    save_cohort_chart(retention)
    save_new_repeat_chart(data["new_vs_repeat"])
    save_clv_chart(data["clv"], metrics)
    save_region_chart(data["region"])


def json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}

    if isinstance(value, list):
        return [json_safe(item) for item in value]

    if isinstance(value, tuple):
        return [json_safe(item) for item in value]

    if isinstance(value, Decimal):
        return float(value)

    if isinstance(value, (pd.Timestamp, datetime, date)):
        return value.isoformat()

    if isinstance(value, np.integer):
        return int(value)

    if isinstance(value, (np.floating, float)):
        if np.isnan(value) or np.isinf(value):
            return None
        return float(value)

    if pd.isna(value):
        return None

    return value


def summary_json(
    data: dict[str, pd.DataFrame],
    metrics: dict[str, Any],
    rfm: pd.DataFrame,
    scores: dict[int, float],
    best_k: int,
    retention: pd.DataFrame,
) -> dict[str, Any]:
    monthly = data["monthly_revenue"].copy()
    monthly["month"] = monthly["month"].dt.strftime("%Y-%m")

    region = (
        data["region"]
        .groupby("region")[["revenue", "n_orders"]]
        .sum()
        .reset_index()
        .sort_values("revenue", ascending=False)
    )

    summary = {
        "kpis": metrics,
        "monthly_revenue": monthly.to_dict(orient="records"),
        "category_performance": data["category_perf"].to_dict(orient="records"),
        "top_products": data["top_products"].head(10).to_dict(orient="records"),
        "customer_segments": segment_summary(rfm),
        "region_performance": region.to_dict(orient="records"),
        "low_performers": data["low_performers"].head(10).to_dict(orient="records"),
        "new_vs_repeat": data["new_vs_repeat"].to_dict(orient="records"),
        "silhouette_scores": scores,
        "best_k": best_k,
        "cohort": cohort_json(retention),
        "metadata": {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "reference_date": REF_DATE.strftime("%Y-%m-%d"),
            "excluded_statuses": list(EXCLUDED_STATUSES),
        },
    }

    return json_safe(summary)


def save_outputs(data: dict[str, pd.DataFrame], rfm: pd.DataFrame, retention: pd.DataFrame, summary: dict[str, Any]) -> None:
    active_orders(data["orders"]).to_csv(OUTPUT_CSV_DIR / "clean_orders.csv", index=False)
    data["clv"].to_csv(OUTPUT_CSV_DIR / "clean_clv.csv", index=False)
    rfm.to_csv(OUTPUT_CSV_DIR / "clean_rfm_segments.csv", index=False)
    retention.to_csv(OUTPUT_CSV_DIR / "cohort_retention.csv")

    with SUMMARY_PATH.open("w", encoding="utf-8") as file:
        json.dump(summary, file, indent=2, allow_nan=False)


def print_run_summary(data: dict[str, pd.DataFrame], metrics: dict[str, Any], best_k: int, scores: dict[int, float]) -> None:
    print("\nData loaded")
    print(f"orders: {data['orders'].shape}")
    print(f"order_items: {data['order_items'].shape}")
    print(f"customers: {data['customers'].shape}")

    print("\nKPIs")
    for key, value in metrics.items():
        print(f"{key}: {value}")

    print("\nSegmentation")
    print(f"best_k: {best_k}")
    print(f"silhouette_scores: {scores}")


def run() -> None:
    OUTPUT_CSV_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_CHARTS_DIR.mkdir(parents=True, exist_ok=True)

    engine = db_engine()
    data = load_data(engine)

    data = prepare(data)
    metrics = kpis(data["orders"], data["clv"])
    retention = cohort_retention(active_orders(data["orders"]))
    rfm, scores, best_k = rfm_segments(data["clv"])
    summary = summary_json(data, metrics, rfm, scores, best_k, retention)

    save_outputs(data, rfm, retention, summary)
    save_charts(data, rfm, retention, metrics)
    print_run_summary(data, metrics, best_k, scores)

    print("\nDone")
    print(f"CSV: {OUTPUT_CSV_DIR}")
    print(f"Charts: {OUTPUT_CHARTS_DIR}")
    print(f"JSON: {SUMMARY_PATH}")


if __name__ == "__main__":
    run()
