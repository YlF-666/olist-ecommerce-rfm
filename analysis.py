from pathlib import Path

import numpy as np
import pandas as pd


DATA_FILES = {
    "customers": "olist_customers_dataset.csv",
    "orders": "olist_orders_dataset.csv",
    "order_items": "olist_order_items_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "products": "olist_products_dataset.csv",
    "category_translation": "product_category_name_translation.csv",
}

DATE_COLUMNS = {
    "orders": [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ],
    "order_items": ["shipping_limit_date"],
    "reviews": ["review_creation_date", "review_answer_timestamp"],
}

TIMELINE_COLUMNS = [
    "order_purchase_timestamp",
    "order_approved_at",
    "order_delivered_carrier_date",
    "order_delivered_customer_date",
]


def load_olist_data(data_dir: str | Path = "data") -> dict[str, pd.DataFrame]:
    """Load all Olist CSVs and parse known timestamp columns."""
    data_path = Path(data_dir)
    if not data_path.is_absolute():
        data_path = Path(__file__).resolve().parent / data_path

    tables = {}
    for table_name, filename in DATA_FILES.items():
        csv_path = data_path / filename
        if not csv_path.is_file():
            raise FileNotFoundError(f"Required Olist dataset not found: {csv_path}")

        table = pd.read_csv(csv_path)
        for column in DATE_COLUMNS.get(table_name, []):
            table[column] = pd.to_datetime(table[column], errors="coerce")
        tables[table_name] = table

    return tables


def build_analysis_tables(
    tables: dict[str, pd.DataFrame],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return enriched order items and one row per order with quality flags."""
    missing_tables = set(DATA_FILES) - set(tables)
    if missing_tables:
        raise ValueError(f"Missing loaded Olist tables: {sorted(missing_tables)}")

    customers = tables["customers"]
    orders = tables["orders"]
    items = tables["order_items"]
    products = tables["products"]
    payments = tables["payments"]
    reviews = tables["reviews"]
    translations = tables["category_translation"]

    item_facts = (
        items.merge(
            orders[
                [
                    "order_id",
                    "customer_id",
                    "order_status",
                    "order_purchase_timestamp",
                ]
            ],
            on="order_id",
            how="left",
            validate="many_to_one",
        )
        .merge(
            customers[
                [
                    "customer_id",
                    "customer_unique_id",
                    "customer_city",
                    "customer_state",
                ]
            ],
            on="customer_id",
            how="left",
            validate="many_to_one",
        )
        .merge(products, on="product_id", how="left", validate="many_to_one")
        .merge(
            translations,
            on="product_category_name",
            how="left",
            validate="many_to_one",
        )
    )
    item_facts["category_name_for_analysis"] = (
        item_facts["product_category_name_english"]
        .fillna(item_facts["product_category_name"])
        .fillna("unknown")
    )

    item_summary = (
        items.groupby("order_id", as_index=False)
        .agg(
            item_count=("order_item_id", "count"),
            product_count=("product_id", "nunique"),
            merchandise_value=("price", "sum"),
            freight_value=("freight_value", "sum"),
        )
    )
    payment_summary = (
        payments.groupby("order_id", as_index=False)
        .agg(
            payment_value=("payment_value", "sum"),
            payment_count=("payment_sequential", "count"),
        )
    )
    review_summary = reviews.groupby("order_id", as_index=False).agg(
        review_count=("review_id", "nunique"),
        review_score_mean=("review_score", "mean"),
    )

    order_facts = (
        orders.merge(customers, on="customer_id", how="left", validate="many_to_one")
        .merge(item_summary, on="order_id", how="left", validate="one_to_one")
        .merge(payment_summary, on="order_id", how="left", validate="one_to_one")
        .merge(review_summary, on="order_id", how="left", validate="one_to_one")
    )
    additive_columns = [
        "item_count",
        "product_count",
        "merchandise_value",
        "freight_value",
        "payment_value",
        "payment_count",
        "review_count",
    ]
    order_facts[additive_columns] = order_facts[additive_columns].fillna(0)
    order_facts[["item_count", "product_count", "payment_count", "review_count"]] = (
        order_facts[
            ["item_count", "product_count", "payment_count", "review_count"]
        ].astype("int64")
    )

    order_facts["has_valid_timeline"] = True
    for earlier, later in zip(TIMELINE_COLUMNS, TIMELINE_COLUMNS[1:]):
        both_present = order_facts[earlier].notna() & order_facts[later].notna()
        order_facts.loc[both_present, "has_valid_timeline"] &= (
            order_facts.loc[both_present, earlier]
            <= order_facts.loc[both_present, later]
        )

    order_facts["is_eligible_sales_order"] = (
        order_facts["order_status"].eq("delivered")
        & order_facts["order_delivered_customer_date"].notna()
        & order_facts["item_count"].gt(0)
        & order_facts["has_valid_timeline"]
    )
    order_facts["exclusion_reason"] = ""
    order_facts.loc[
        order_facts["order_status"].ne("delivered"), "exclusion_reason"
    ] = "non_delivered_status"
    order_facts.loc[
        order_facts["order_status"].eq("delivered")
        & order_facts["order_delivered_customer_date"].isna(),
        "exclusion_reason",
    ] = "missing_delivery_timestamp"
    order_facts.loc[
        order_facts["order_status"].eq("delivered")
        & order_facts["item_count"].eq(0),
        "exclusion_reason",
    ] = "no_order_items"
    order_facts.loc[
        order_facts["order_status"].eq("delivered")
        & ~order_facts["has_valid_timeline"],
        "exclusion_reason",
    ] = "invalid_timestamp_order"

    return item_facts, order_facts


def build_rfm(
    order_facts: pd.DataFrame,
    reference_date: str | pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Calculate customer-level RFM values, quintile scores, and segments."""
    required_columns = {
        "order_id",
        "customer_unique_id",
        "order_purchase_timestamp",
        "payment_value",
        "payment_count",
        "is_eligible_sales_order",
    }
    missing_columns = required_columns - set(order_facts.columns)
    if missing_columns:
        raise ValueError(f"Order facts are missing columns: {sorted(missing_columns)}")

    eligible = order_facts.loc[
        order_facts["is_eligible_sales_order"]
        & order_facts["payment_count"].gt(0)
        & order_facts["customer_unique_id"].notna()
        & order_facts["order_purchase_timestamp"].notna()
    ].copy()
    if eligible.empty:
        raise ValueError("No eligible paid orders are available for RFM analysis.")

    latest_purchase = order_facts["order_purchase_timestamp"].max()
    if reference_date is None:
        snapshot_date = latest_purchase.normalize() + pd.Timedelta(days=1)
    else:
        snapshot_date = pd.Timestamp(reference_date)
        if pd.isna(snapshot_date):
            raise ValueError("reference_date must be a valid date.")
        if snapshot_date.tz is not None:
            snapshot_date = snapshot_date.tz_localize(None)
        snapshot_date = snapshot_date.normalize()
        if snapshot_date <= latest_purchase.normalize():
            raise ValueError("reference_date must be after the latest eligible purchase date.")

    rfm = (
        eligible.groupby("customer_unique_id", as_index=False)
        .agg(
            last_purchase=("order_purchase_timestamp", "max"),
            frequency=("order_id", "nunique"),
            monetary=("payment_value", "sum"),
        )
        .sort_values("customer_unique_id", kind="stable")
        .reset_index(drop=True)
    )
    rfm["recency"] = (snapshot_date - rfm["last_purchase"].dt.normalize()).dt.days
    rfm["snapshot_date"] = snapshot_date

    for metric, ascending in (
        ("recency", False),
        ("frequency", True),
        ("monetary", True),
    ):
        percentile_rank = rfm[metric].rank(
            method="average", ascending=ascending, pct=True
        )
        rfm[metric[0].upper() + "_score"] = (
            np.ceil(percentile_rank * 5).clip(1, 5).astype("int64")
        )

    rfm["rfm_score"] = (
        rfm["R_score"].astype(str)
        + rfm["F_score"].astype(str)
        + rfm["M_score"].astype(str)
    )
    conditions = [
        rfm["R_score"].ge(4) & rfm["frequency"].ge(2) & rfm["M_score"].ge(4),
        rfm["R_score"].ge(4) & rfm["frequency"].ge(2),
        rfm["R_score"].ge(3) & rfm["frequency"].ge(2),
        rfm["R_score"].ge(4) & rfm["frequency"].eq(1),
        rfm["R_score"].le(2) & rfm["frequency"].ge(2),
        rfm["R_score"].eq(1) & rfm["frequency"].le(2),
        rfm["R_score"].le(2) & rfm["frequency"].le(2),
    ]
    segments = [
        "高价值客户",
        "潜力客户",
        "忠诚客户",
        "新客户",
        "流失风险客户",
        "流失客户",
        "休眠客户",
    ]
    rfm["segment"] = pd.Series(
        np.select(conditions, segments, default="普通客户"),
        index=rfm.index,
    )
    return rfm
