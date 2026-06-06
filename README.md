# E-Commerce Analytics Dashboard

An end-to-end data analytics project that simulates an online retail business, stores the data in PostgreSQL, analyzes sales and customer behavior with Python and SQL, and presents the results in an interactive HTML dashboard.

The project covers the full workflow from data generation to database loading, KPI calculation, customer segmentation, cohort analysis, and dashboard reporting.

---

## Project Overview

This project answers common business questions for an e-commerce company:

- How much revenue and profit did the business generate?
- Which product categories and products perform best?
- Which customer segments are the most valuable?
- How does revenue change over time?
- How many customers make repeat purchases?
- Which customers have become inactive?
- How does retention behave by monthly cohort?
- Which regions generate the most revenue?

The data is synthetic, but it is structured to behave like a realistic retail dataset, including seasonal demand, discounts, returns, cancellations, customer segments, and regional distribution.

---

## Tech Stack

- **Python** - data generation, analytics pipeline, chart exports
- **PostgreSQL** - relational database
- **SQL** - joins, aggregations, KPI extraction
- **pandas / NumPy** - data cleaning and feature engineering
- **scikit-learn** - RFM customer segmentation with K-Means
- **matplotlib / seaborn** - exported PNG charts
- **HTML / CSS / JavaScript** - dashboard frontend
- **Chart.js** - interactive browser charts
- **SQLAlchemy / psycopg2** - PostgreSQL connection from Python

---

## Project Structure

```text
ecommerce-analytics-dashboard/
├── analytics/
│   └── analytics_pipeline.py
    └── generate_data.py
├── dashboard/
│   ├── ecommerce_dashboard.html
│   ├── main.css
│   └── script.js
├── output_charts/
│   └── *.png
├── output_csv/
│   └── *.csv
├── database/
│   └── sql_scripts.sql 
├── analytics_summary.json
├── .env
├── .gitignore
├── requirements.txt
└── README.md
```

The current pipeline uses paths based on `Path(__file__)`, so outputs are created relative to the project root.

---

## Database Schema

The project uses four main PostgreSQL tables:

### `products`

Stores the product catalogue.

| Column | Description |
|---|---|
| `product_id` | Unique product ID |
| `name` | Product name |
| `category` | Product category |
| `price` | Selling price |
| `cost` | Product cost |
| `stock_qty` | Available stock quantity |

### `customers`

Stores synthetic customer profiles.

| Column | Description |
|---|---|
| `customer_id` | Unique customer ID |
| `first_name` | Customer first name |
| `last_name` | Customer last name |
| `email` | Customer email |
| `city` | Customer city |
| `state` | Customer state |
| `region` | US region |
| `segment` | Customer type |
| `registration_date` | Registration date |

### `orders`

Stores order-level data.

| Column | Description |
|---|---|
| `order_id` | Unique order ID |
| `customer_id` | Customer placing the order |
| `order_date` | Order date |
| `status` | Delivered, Shipped, Processing, Returned, or Cancelled |
| `total_revenue` | Order revenue |
| `total_cost` | Order cost |
| `total_profit` | Revenue minus cost |
| `total_qty` | Total item quantity |
| `n_items` | Number of unique items in the order |

### `order_items`

Stores item-level order details.

| Column | Description |
|---|---|
| `item_id` | Unique order item ID |
| `order_id` | Related order |
| `product_id` | Related product |
| `quantity` | Quantity purchased |
| `unit_price` | Product unit price |
| `discount` | Discount applied |
| `line_revenue` | Item revenue after discount |
| `line_cost` | Item cost |

---

## Setup Instructions

### 1. Clone the repository

```bash
git clone https://github.com/your-username/ecommerce-analytics-dashboard.git
cd ecommerce-analytics-dashboard
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it:

```bash
# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Edit `.env` with your local PostgreSQL credentials:

```env
DB_USER=postgres
DB_HOST=localhost
DB_NAME=data_ecommerce
DB_PASSWORD=your_password_here
DB_PORT=5432
```

Do not commit `.env` to GitHub.

---

## How to Run the Project

### 1. Create the PostgreSQL database

Create the database manually in PostgreSQL:

```sql
CREATE DATABASE data_ecommerce;
```

### 2. Create tables

Run the schema file:

```bash
psql -U postgres -d data_ecommerce -f sql/sql_scripts.sql
```

### 3. Generate and load data

```bash
python generate_data.py
```

This creates synthetic e-commerce data and loads it into PostgreSQL.

### 4. Run the analytics pipeline

```bash
python analytics/analytics_pipeline.py
```

This generates:

- cleaned CSV files
- PNG charts
- `analytics_summary.json`
- cohort retention output
- customer segmentation output

### 5. Open the dashboard

Start a local server from the project root:

```bash
python -m http.server
```

Then open:

```text
http://localhost:8000/dashboard/ecommerce_dashboard.html
```

The dashboard reads data dynamically from:

```text
analytics_summary.json
```

---

## Main Outputs

### `analytics_summary.json`

Main data source for the dashboard. It contains:

- KPI values
- monthly revenue and profit
- category performance
- top products
- customer segments
- regional performance
- new vs repeat orders
- cohort retention
- model metadata

### `output_csv/`

Contains cleaned data exports:

- `clean_orders.csv`
- `clean_clv.csv`
- `clean_rfm_segments.csv`
- `cohort_retention.csv`

### `output_charts/`

Contains static chart images exported by the pipeline:

- `revenue_trend.png`
- `category_perf.png`
- `top_products.png`
- `rfm_segments.png`
- `cohort_retention.png`
- `new_vs_repeat.png`
- `clv_dist.png`
- `region_revenue.png`

---

## KPI Definitions

### Total Revenue

Revenue from valid orders, excluding cancelled and returned orders.

### Total Profit

Total revenue minus total cost for valid orders.

### Overall Margin

```text
total_profit / total_revenue * 100
```

### Average Order Value

```text
total_revenue / number_of_valid_orders
```

### Average CLV

Average historical customer revenue in the dataset.

This is a descriptive CLV proxy, not a predictive lifetime value model.

### Repeat Buyer Rate

Percentage of customers who made more than one valid order.

```text
customers with more than 1 valid order / active customers * 100
```

This was previously called retention rate, but “Repeat Buyer Rate” is more accurate.

### Inactive Customer Rate (180d)

Percentage of customers whose last valid order was more than 180 days before the analysis reference date.

```text
customers inactive for more than 180 days / active customers * 100
```

This was previously called churn rate, but “Inactive Customer Rate” is more accurate for this dataset.

### Cancel Rate

Percentage of all generated orders with status `Cancelled`.

### Return Rate

Percentage of all generated orders with status `Returned`.

---

## Customer Segmentation

The project uses an RFM-style customer segmentation approach:

- **Recency** - days since last purchase
- **Frequency** - number of valid orders
- **Monetary** - total customer revenue

The pipeline standardizes those features and applies K-Means clustering. The best value of `k` is selected using the silhouette score.

Segments are labeled based on average monetary value, for example:

- Champions
- Loyal Customers
- Potential Loyalists
- At Risk / Churn
- Occasional Buyers

The labels are business-friendly interpretations of the clusters.

---

## Dashboard

The dashboard is built with HTML, CSS, JavaScript, and Chart.js.

It includes:

- KPI cards
- revenue and profit trend
- new vs repeat orders
- category performance
- top product chart
- customer segment breakdown
- revenue by region
- cohort retention table
- product performance table
- dynamic insight cards

The dashboard is not hardcoded. It loads its data from `analytics_summary.json`.

---

## Example Insights

Typical insights generated from the dataset include:

- Electronics is usually the strongest revenue category.
- A small number of customer segments often contribute a large share of revenue.
- Q4 months usually show stronger sales due to seasonal demand.
- Some customers are repeat buyers historically but inactive in the last 180 days.
- Regional revenue is uneven and can suggest different market opportunities.

Exact values may change if the dataset is regenerated.

---

## Notes and Limitations

- The dataset is synthetic and does not represent a real company.
- CLV is calculated as historical revenue, not as a predictive model.
- Customer names and emails are generated placeholders.
- The segmentation labels are heuristic and based on cluster ordering.
- Marketing channels, acquisition costs, and return reasons are not included yet.

---
#   E - c o m m e r c e - D a s h b o a r d 
 
 # E-commerce-Dashboard
