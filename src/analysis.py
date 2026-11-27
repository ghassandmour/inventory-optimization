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
"""
import pandas as pd, numpy as np
from scipy.stats import norm
from scipy.optimize import brentq
import json

RAW = "data/transaction_data.csv"
HOLDING_RATE = 0.25          # annual carrying cost as % of unit value
BASELINE_SL  = 0.95
log = []

def note(msg):
    log.append(msg); print(msg)

# ---------------------------------------------------------------- load + clean
d = pd.read_csv(RAW)
n0 = len(d)
note(f"loaded {n0:,} rows")

# column names in the file disagree with meta_data.csv: fix both the typo and
# the inconsistent spacing/case before anything else touches them
d.columns = [c.strip().lower().replace(" ", "_") for c in d.columns]
d = d.rename(columns={"sku_numb3r": "sku_number"})

drops = {}

n = len(d); d = d.drop_duplicates(); drops["exact duplicate rows"] = n - len(d)

# a transaction cannot have a negative quantity; these are returns or sign
# errors and would understate both mean demand and its variability
n = len(d); d = d[d.order_quantity > 0]; drops["non-positive order_quantity"] = n - len(d)

n = len(d); d = d[d.unit_price > 0]; drops["non-positive unit_price"] = n - len(d)

# lead time is 14/21/28 days for every SKU bar one record at 2,800 days
n = len(d); d = d[d.lead_time.between(1, 365)]; drops["lead_time outside 1-365 days"] = n - len(d)

n = len(d); d = d[d.sku_number.notna()]; drops["missing sku_number"] = n - len(d)

# safety stock only applies to make-to-stock finished goods: MTO and ATO items
# are built against an order, so holding buffer stock of them is meaningless
n = len(d)
d = d[(d.stocking_type == "MTS") & (d.inventory_type == "FG")]
drops["not make-to-stock finished goods"] = n - len(d)

for k, v in drops.items():
    note(f"  dropped {v:>7,}  {k}")
note(f"analysis set: {len(d):,} rows ({len(d)/n0:.1%} of raw), {d.sku_number.nunique()} SKUs")

d["transaction_date"] = pd.to_datetime(d.transaction_date)

# ------------------------------------------------------- per-SKU demand stats
# aggregate to daily demand per SKU, filling absent days with zero: a day with
# no order is real demand information, and dropping it inflates the mean
span = pd.date_range(d.transaction_date.min(), d.transaction_date.max(), freq="D")
daily = (d.groupby(["sku_number", "transaction_date"]).order_quantity.sum()
           .unstack(fill_value=0).reindex(columns=span, fill_value=0))

sku = pd.DataFrame({
    "mu_daily":    daily.mean(axis=1),
    "sigma_daily": daily.std(axis=1, ddof=1),
})
sku["lead_time"]  = d.groupby("sku_number").lead_time.median()
sku["unit_price"] = d.groupby("sku_number").unit_price.mean()
sku["annual_demand"] = sku.mu_daily * 365

# demand over lead time, assuming lead time is fixed per SKU
sku["sigma_LT"] = sku.sigma_daily * np.sqrt(sku.lead_time)
sku = sku[(sku.sigma_LT > 0) & (sku.mu_daily > 0)].copy()
note(f"{len(sku)} SKUs with usable demand signal")

# annual cost of carrying one unit of safety stock
sku["carry_cost"] = sku.unit_price * HOLDING_RATE

# orders per year drives how often you are exposed to a stockout
sku["cycles"] = (sku.annual_demand / (sku.mu_daily * sku.lead_time)).clip(lower=1)

# --------------------------------------------- expected shortage per unit sigma
# G(z) = standard normal loss function: expected units short per cycle,
# in units of sigma_LT, when safety factor is z
def G(z):
    return norm.pdf(z) - z * norm.sf(z)

def shortage(z_arr):
    """expected units short per year across the portfolio"""
    return float((sku.cycles * sku.sigma_LT * G(z_arr)).sum())

def investment(z_arr):
    """annual carrying cost of the safety stock implied by z"""
    return float((z_arr * sku.sigma_LT * sku.carry_cost).sum())

# ------------------------------------------------------------- policy A: blanket
z_base = np.full(len(sku), norm.ppf(BASELINE_SL))
budget = investment(z_base)
short_base = shortage(z_base)

note("")
note(f"POLICY A  blanket {BASELINE_SL:.0%} service level")
note(f"  safety stock carrying cost : ${budget:,.0f}/yr")
note(f"  expected units short       : {short_base:,.0f}/yr")

# ------------------------------------------------------------ policy B: optimal
# minimise sum(cycles*sigma*G(z)) s.t. sum(z*sigma*carry) = budget
# stationarity -> cycles*sigma*G'(z) + L*sigma*carry = 0, and G'(z) = -Phi(-z)
# => Phi(-z_i) = L * carry_i / cycles_i   =>  z_i = -Phi^-1(L*carry_i/cycles_i)
ratio = (sku.carry_cost / sku.cycles).values

def z_for(lam):
    p = np.clip(lam * ratio, 1e-12, 1 - 1e-12)
    return -norm.ppf(p)

lam = brentq(lambda L: investment(z_for(L)) - budget, 1e-12, 1e6, xtol=1e-14)
z_opt = z_for(lam)
short_opt = shortage(z_opt)

note("")
note(f"POLICY B  cost-weighted allocation, same budget")
note(f"  safety stock carrying cost : ${investment(z_opt):,.0f}/yr  (matched)")
note(f"  expected units short       : {short_opt:,.0f}/yr")

cut = 1 - short_opt / short_base
note("")
note(f"=> {cut:.1%} fewer expected units short for the same inventory spend")

# ------------------------------------------ the mirror result: same service, less $
target = short_base
lam2 = brentq(lambda L: shortage(z_for(L)) - target, 1e-12, 1e6, xtol=1e-14)
spend2 = investment(z_for(lam2))
note(f"=> or hold the 95% service outcome for ${spend2:,.0f}/yr, "
     f"${budget - spend2:,.0f} less ({1 - spend2/budget:.1%})")

# ------------------------------------------------------------------- per-SKU out
sku["sl_blanket"]   = BASELINE_SL
sku["sl_optimized"] = norm.cdf(z_opt)
sku["ss_blanket"]   = z_base * sku.sigma_LT
sku["ss_optimized"] = z_opt * sku.sigma_LT
sku["reorder_point_opt"] = sku.mu_daily * sku.lead_time + sku.ss_optimized
sku["price_band"] = pd.qcut(sku.unit_price, 4, labels=["cheapest 25%", "low-mid", "high-mid", "priciest 25%"])

note("")
note("where the service level moves, by price band:")
band = sku.groupby("price_band", observed=True).agg(
    skus=("unit_price", "size"),
    avg_price=("unit_price", "mean"),
    optimized_service=("sl_optimized", "mean"))
for b, row in band.iterrows():
    note(f"  {b:<14} {int(row.skus):>3} SKUs  avg ${row.avg_price:>7,.0f}  "
         f"95% -> {row.optimized_service:.1%}")

sku.round(4).to_csv("outputs/sku_service_levels.csv")
json.dump({
    "skus": int(len(sku)),
    "rows_raw": int(n0),
    "rows_used": int(len(d)),
    "budget_per_year": round(budget, 2),
    "short_blanket": round(short_base, 1),
    "short_optimized": round(short_opt, 1),
    "shortage_reduction_pct": round(cut * 100, 1),
    "equal_service_spend": round(spend2, 2),
    "savings_pct": round((1 - spend2 / budget) * 100, 1),
}, open("outputs/results.json", "w"), indent=2)

open("outputs/run_log.txt", "w").write("\n".join(log))
