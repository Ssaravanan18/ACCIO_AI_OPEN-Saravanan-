"""Rebuild the small dashboard data ZIP from the three contest exports.
Usage: python prepare_dashboard_data.py path/to/three_files.zip
Only grouped metrics and arbitrary surrogate customer keys are exported;
no original customer/order/rider/store IDs or raw files are published.
"""
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import pandas as pd
import numpy as np

GROUPS = ["control", "free_delivery"]
BANDS = ["00–04", "04–12", "12–18", "18–24"]
KEYS = ["city", "date", "week", "hour_band", "period", "group"]

def generate(source, target):
    with ZipFile(source) as z:
        def read(name, cols):
            matches = [f for f in z.namelist() if Path(f).name == name]
            if len(matches) != 1:
                raise ValueError(f"Expected one {name} in the input ZIP")
            with z.open(matches[0]) as f:
                return pd.read_csv(f, usecols=cols)
        orders = read("night_owl_dashboard_orders.csv", [
            "order_id", "customer_id", "city", "order_date", "hour",
            "order_period", "gmv", "on_time", "final_contribution", "status",
            "night_store_cost"])
        clean = read("night_owl_cleaned_orders.csv", ["order_id", "status", "gmv"])
        assignment = read("experiment_assignment.csv", ["customer_id", "experiment_group"])
    assert orders["order_id"].is_unique and assignment["customer_id"].is_unique
    assert orders["status"].eq("DELIVERED").all()
    assert not orders[["gmv","final_contribution","on_time"]].isna().any().any()
    orders = orders.merge(assignment, on="customer_id", how="left", validate="many_to_one")
    assert orders["experiment_group"].isin(GROUPS).all()
    refunds = clean.loc[clean["status"].eq("REFUNDED"), ["order_id", "gmv"]].copy()
    refunds["original"] = refunds["order_id"].str.removesuffix("-R")
    refunds["refund_cents"] = (-refunds["gmv"] * 100).round().astype("int64")
    refund_by_order = refunds.groupby("original")["refund_cents"].sum()
    orders["refund_cents"] = orders["order_id"].map(refund_by_order).fillna(0).astype("int64")
    orders["gross_cents"] = (orders["gmv"] * 100).round().astype("int64")
    orders["on_time"] = orders["on_time"].astype(int)
    orders["date"] = pd.to_datetime(orders["order_date"]).dt.normalize()
    orders["week"] = ((orders["date"] - pd.Timestamp("2026-09-28")).dt.days // 7 + 1).astype(int)
    orders["hour_band"] = pd.cut(orders["hour"], [0,4,12,18,24], labels=BANDS, right=False).astype(str)
    orders["period"] = orders["order_period"]
    orders["group"] = orders["experiment_group"]
    assert orders["date"].min() == pd.Timestamp("2026-09-28")
    assert orders["date"].max() == pd.Timestamp("2026-11-22")
    assert ((orders["hour"] < 4) == orders["period"].eq("Night")).all()
    metrics = orders.groupby(KEYS, as_index=False).agg(
        orders=("order_id","size"), gross_cents=("gross_cents","sum"),
        refund_cents=("refund_cents","sum"), on_time=("on_time","sum"),
        contribution=("final_contribution","sum"), night_store_cost=("night_store_cost","sum"))
    # Night-only counts by randomly reassigned key; the original IDs and the
    # mapping are never exported. This allows exact repeat rates under filters.
    night = orders.loc[orders["period"].eq("Night")].copy()
    ids = night["customer_id"].unique()
    remap = dict(zip(ids, np.random.default_rng(2026).permutation(len(ids))+1))
    night["customer_key"] = night["customer_id"].map(remap)
    counts = night.groupby(KEYS+["customer_key"], as_index=False).agg(orders=("order_id","size"))
    assigned = assignment.groupby("experiment_group").size().rename("assigned_users").reset_index()
    assigned = assigned.rename(columns={"experiment_group":"group"})
    assert int(metrics["orders"].sum()) == 173726
    assert int(metrics.loc[metrics["period"].eq("Night"),"orders"].sum()) == 29343
    assert int(metrics["gross_cents"].sum()-metrics["refund_cents"].sum()) == 9512102441
    assert counts["orders"].sum() == 29343 and counts["customer_key"].nunique() == 8968
    assert int(counts.groupby("customer_key")["orders"].sum().ge(2).sum()) == 7687
    assert np.isclose(metrics["night_store_cost"].sum(),2060800.0)
    assert int(assigned["assigned_users"].sum()) == 42000
    with ZipFile(target, "w", compression=ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("metrics.csv", metrics.to_csv(index=False, float_format="%.8f"))
        z.writestr("night_counts.csv", counts.to_csv(index=False))
        z.writestr("assignment_totals.csv", assigned.to_csv(index=False))
    print(f"Created {target}: {target.stat().st_size:,} bytes")
    print(f"Metric rows: {len(metrics):,}; night-count rows: {len(counts):,}")
    print(f"Orders: {metrics['orders'].sum():,}; night: {counts['orders'].sum():,}; "
          f"Net GMV: {(metrics['gross_cents'].sum()-metrics['refund_cents'].sum())/100:,.2f}")

if __name__ == "__main__":
    generate(Path(sys.argv[1]), Path(__file__).with_name("night_owl_data.zip"))
