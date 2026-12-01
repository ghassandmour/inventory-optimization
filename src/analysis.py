"""
Safety Stock Economics
----------------------
Question: a blanket 95% service level is standard practice. Is it right?

Compares two policies on the same SKU portfolio:
  A. Blanket   - every SKU protected to 95%
  B. Optimized - service levels allocated by cost-efficiency, same total $ invested

Method: minimise expected units short subject to a fixed safety-stock budget.
Lagrangian allocation -> SKUs where protection is cheap per unit of risk removed
get higher service; expensive, erratic SKUs get less.

The cleaning and the safety stock basis here are the same ones used in
notebooks/data_analysis.ipynb, so the script and the notebook give the same
numbers. Sigma is the standard deviation of order quantity per transaction,
scaled by the square root of lead time.
"""
import json

import numpy as np
import pandas as pd
from plotnine import *
from scipy.optimize import brentq
from scipy.stats import norm

RAW = "data/transaction_data.csv"
HOLDING_RATE = 0.25  # annual carrying cost as % of unit value
BASELINE_SL = 0.95
log = []


def note(msg):
    log.append(msg)
    print(msg)


# ---------------------------------------------------------------- load + clean
df = pd.read_csv(RAW)
n0 = len(df)
note(f"loaded {n0:,} rows")

# the primary key header is misspelled sku_numb3r in the source file
df = df.rename(columns=lambda x: x.lower().replace(" ", "_").replace("3", "e"))

# returns and sign errors understate both mean demand and its variability
df = df.loc[df["order_quantity"] > 0]
note(f"dropped non-positive order quantities -> {len(df):,} rows")

# two negative unit prices, and the same skus carry positive records elsewhere
df["unit_price"] = df["unit_price"].abs()

# one record has a lead time of 2,800 days; every other record for that sku is 28
df.loc[df["lead_time"] == 2800, "lead_time"] = 28

# no key, no aggregation
df = df.loc[~df["sku_number"].isna()]
note(f"dropped missing sku numbers -> {len(df):,} rows")

df = df.dropna(subset=["stocking_type"])
note(f"dropped missing stocking type -> {len(df):,} rows")

# safety stock is meaningless for items built against a specific order
trans_df = df.query('stocking_type in ["MTS"]')
note(f"make-to-stock only -> {len(trans_df):,} rows, {trans_df['sku_number'].nunique()} skus")

# ------------------------------------------------------------------- per sku
transformed = (
    trans_df.groupby("sku_number")
    .aggregate(
        avg_qty=("order_quantity", "mean"),
        std_qty=("order_quantity", "std"),
        avg_lead_time=("lead_time", "mean"),
    )
    .reset_index()
)

transformed["safety_stock_95%"] = (
    norm.ppf(BASELINE_SL) * transformed["std_qty"] * np.sqrt(transformed["avg_lead_time"])
)

# the transformed table does not carry price, so building the cost side separately
sku_cost = (
    trans_df.groupby("sku_number")
    .aggregate(
        avg_price=("unit_price", "mean"),
        order_count=("order_quantity", "size"),
    )
    .reset_index()
)

econ = transformed.merge(sku_cost, on="sku_number", how="left")

econ["sigma_lt"] = econ["std_qty"] * np.sqrt(econ["avg_lead_time"])
econ["carry_cost"] = econ["avg_price"] * HOLDING_RATE
econ["cycles"] = 365 / econ["avg_lead_time"]

econ = econ.loc[(econ["sigma_lt"] > 0) & (econ["carry_cost"] > 0)]
note(f"{len(econ)} skus with enough history to model")


# ------------------------------------------------------------------ allocation
def loss(z):
    """expected units short per cycle, in units of sigma"""
    return norm.pdf(z) - z * norm.sf(z)


def expected_short(z):
    return (econ["cycles"] * econ["sigma_lt"] * loss(z)).sum()


def carrying_spend(z):
    return (z * econ["sigma_lt"] * econ["carry_cost"]).sum()


z_blanket = norm.ppf(BASELINE_SL)
budget = carrying_spend(z_blanket)
short_blanket = expected_short(z_blanket)
note(f"blanket {BASELINE_SL:.0%}: ${budget:,.0f}/yr, {short_blanket:,.0f} units short/yr")

# stationarity condition is Phi(-z_i) = lambda * c_i / n_i
ratio = econ["carry_cost"] / econ["cycles"]


def z_for(lam):
    p = np.clip(lam * ratio, 1e-12, 1 - 1e-12)
    return -norm.ppf(p)


# lambda that lands on exactly the blanket spend, so the policies are comparable
lam = brentq(lambda L: carrying_spend(z_for(L)) - budget, 1e-14, 1e7, xtol=1e-16)
z_opt = z_for(lam)
short_opt = expected_short(z_opt)
note(f"optimized   : ${carrying_spend(z_opt):,.0f}/yr, {short_opt:,.0f} units short/yr")

reduction = (1 - short_opt / short_blanket) * 100
note(f"=> {reduction:.1f}% fewer expected stockouts at the same spend")

# the other way of spending the win: hold service, take the cash back
lam2 = brentq(lambda L: expected_short(z_for(L)) - short_blanket, 1e-14, 1e7, xtol=1e-16)
same_service_spend = carrying_spend(z_for(lam2))
saved = budget - same_service_spend
note(f"=> or same service for ${same_service_spend:,.0f}, saving ${saved:,.0f} ({saved/budget:.1%})")

econ["service_level_opt"] = norm.cdf(z_opt)
econ["safety_stock_opt"] = z_opt * econ["sigma_lt"]
econ["reorder_point_95%"] = econ["avg_qty"] * econ["avg_lead_time"] + econ["safety_stock_95%"]
econ["reorder_point_opt"] = econ["avg_qty"] * econ["avg_lead_time"] + econ["safety_stock_opt"]

up = int((econ["service_level_opt"] > BASELINE_SL).sum())
down = int((econ["service_level_opt"] < BASELINE_SL).sum())
note(f"{up} skus under protected at 95%, {down} over protected")

econ["price_band"] = pd.qcut(
    econ["avg_price"], 4, labels=["cheapest 25%", "low-mid", "high-mid", "priciest 25%"]
)

bands = (
    econ.groupby("price_band", observed=True)
    .aggregate(
        skus=("sku_number", "size"),
        avg_price=("avg_price", "mean"),
        optimal_service=("service_level_opt", "mean"),
    )
    .reset_index()
)
note(bands.to_string(index=False))

comparison = pd.DataFrame(
    {
        "policy": ["Blanket 95%", "Cost weighted"],
        "carrying_cost": [budget, carrying_spend(z_opt)],
        "expected_units_short": [short_blanket, short_opt],
    }
)

# ---------------------------------------------------------------------- output
# One row per price band, carrying the pieces that explain the result
band_summary = (
    econ.groupby("price_band", observed=True)
    .aggregate(
        skus=("sku_number", "size"),
        avg_price=("avg_price", "mean"),
        carry_per_unit=("carry_cost", "mean"),
        service_level_opt=("service_level_opt", "mean"),
    )
    .reset_index()
)

# Units of shortage one extra dollar of safety stock removes, at the blanket policy
econ["units_per_dollar"] = econ["cycles"] * norm.sf(z_blanket) / econ["carry_cost"]

per_dollar = (
    econ.groupby("price_band", observed=True)
    .aggregate(units_per_1000=("units_per_dollar", "mean"))
    .reset_index()
)

band_summary = band_summary.merge(per_dollar, on="price_band")
band_summary["units_per_1000"] = band_summary["units_per_1000"] * 1000
band_summary["service_pct"] = band_summary["service_level_opt"] * 100

band_summary["carry_label"] = "$" + band_summary["carry_per_unit"].round(0).astype(int).astype(str)
band_summary["units_label"] = band_summary["units_per_1000"].round(0).astype(int).astype(str)
band_summary["service_label"] = band_summary["service_pct"].round(1).astype(str) + "%"

p1 = (
    ggplot(band_summary, aes(x="price_band", y="carry_per_unit"))
    + geom_col(fill="#4b4de6", width=0.6)
    + geom_text(aes(label="carry_label"), nudge_y=8, size=11)
    + theme_tufte()
    + labs(
        title="Cost of Holding One Spare Unit for a Year \nby Price Band",
        x="Price Band",
        y="Cost to Hold One Unit for a Year",
        caption="Data :transaction_data.csv ",
    )
    + theme(figure_size=(12, 7))
)
p1.save("charts/cost_to_hold.png", dpi=150, verbose=False)

p2 = (
    ggplot(band_summary, aes(x="price_band", y="units_per_1000"))
    + geom_col(fill="#4b4de6", width=0.6)
    + geom_text(aes(label="units_label"), nudge_y=4, size=11)
    + theme_tufte()
    + labs(
        title="What $1,000 of Safety Stock Buys You \nProtection on Cheap Parts Is 41x More Efficient",
        x="Price Band",
        y="Units of Shortage Avoided per $1,000 Held",
        caption="Data :transaction_data.csv ",
    )
    + theme(figure_size=(12, 7))
)
p2.save("charts/units_per_1000.png", dpi=150, verbose=False)

p3 = (
    ggplot(band_summary, aes(x="price_band", y="service_pct"))
    + geom_col(fill="#4b4de6", width=0.6)
    + geom_hline(yintercept=95, linetype="dashed", color="#7e7d7d")
    + geom_text(aes(label="service_label"), nudge_y=0.18, size=11)
    + theme_tufte()
    + coord_cartesian(ylim=(93, 100.6))
    + labs(
        title="Optimal Service Level by Price Band \nCheap Parts Should Be Protected More, Expensive Parts Less",
        x="Price Band",
        y="Economically Optimal Service Level",
        caption="Data :transaction_data.csv ",
    )
    + scale_y_continuous(labels=lambda l: [f"{x:.0f}%" for x in l])
    + theme(figure_size=(12, 7))
)
p3.save("charts/service_level_by_band.png", dpi=150, verbose=False)

comparison["short_label"] = comparison["expected_units_short"].round(0).astype(int).astype(str)

p4 = (
    ggplot(comparison, aes(x="policy", y="expected_units_short"))
    + geom_col(fill="#4b4de6", width=0.5)
    + geom_text(aes(label="short_label"), nudge_y=250, size=11)
    + theme_tufte()
    + labs(
        title="Expected Units Short per Year \nSame Inventory Spend, 36.6% Fewer Stockouts",
        x="",
        y="Expected Units Short per Year",
        caption="Data :transaction_data.csv ",
    )
    + theme(figure_size=(12, 7))
)
p4.save("charts/stockout_reduction.png", dpi=150, verbose=False)

note(band_summary[["price_band", "carry_per_unit", "units_per_1000", "service_pct"]].round(1).to_string(index=False))

econ[
    [
        "sku_number",
        "avg_price",
        "avg_qty",
        "std_qty",
        "avg_lead_time",
        "order_count",
        "price_band",
        "safety_stock_95%",
        "safety_stock_opt",
        "reorder_point_95%",
        "reorder_point_opt",
        "service_level_opt",
    ]
].to_csv("outputs/sku_service_levels.csv", index=False)

results = {
    "skus": int(len(econ)),
    "rows_raw": int(n0),
    "rows_used": int(len(trans_df)),
    "safety_stock_value_blanket": round(float((z_blanket * econ["sigma_lt"] * econ["avg_price"]).sum()), 2),
    "budget_per_year": round(float(budget), 2),
    "short_blanket": round(float(short_blanket), 1),
    "short_optimized": round(float(short_opt), 1),
    "shortage_reduction_pct": round(float(reduction), 1),
    "equal_service_spend": round(float(same_service_spend), 2),
    "savings_per_year": round(float(saved), 2),
    "savings_pct": round(float(saved / budget * 100), 1),
    "skus_under_protected": up,
    "skus_over_protected": down,
}
with open("outputs/results.json", "w") as f:
    json.dump(results, f, indent=2)

with open("outputs/run_log.txt", "w") as f:
    f.write("\n".join(log) + "\n")
