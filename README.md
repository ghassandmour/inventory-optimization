# Safety Stock Economics

**A blanket 95% service level is standard practice in inventory planning. On a real 400,901-transaction dataset, it leaves 8.4% of avoidable stockouts on the table — at no saving.**

Reallocating service levels by cost-efficiency instead of applying one target to every SKU removes 1,605 expected stockout units a year for exactly the same inventory investment. Hold service flat instead, and the same move frees **$562,000/year** in carrying cost.

![Optimal service level against unit price](charts/service_level_vs_price.png)

---

## The finding

A uniform service target quietly makes two opposite mistakes at once.

| Price band | Avg unit price | Blanket policy | Economically optimal |
|---|---|---|---|
| Cheapest 25% | $46 | 95% | **99.9%** |
| Low-mid | $54 | 95% | 99.9% |
| High-mid | $285 | 95% | 98.6% |
| Priciest 25% | $983 | 95% | **94.8%** |

**221 of 283 SKUs are under-protected; 62 are over-protected.** Buffering a $46 part to 99.9% costs almost nothing per unit of risk removed. Buffering a $983 part with erratic demand to 95% is expensive and buys comparatively little. A single number applied across a catalogue with a 25x price spread gets both ends wrong.

![Stockout reduction at equal spend](charts/stockout_reduction.png)

| | Blanket 95% | Cost-weighted |
|---|---|---|
| Safety stock value | $99.6M | $99.6M |
| Carrying cost @ 25%/yr | $24.9M | $24.9M |
| Expected units short/yr | 18,995 | **17,390** |

---

## Method

Service levels are allocated to minimise expected units short subject to a fixed safety-stock budget — a Lagrangian allocation across SKUs.

For each SKU, expected shortage per replenishment cycle is `σ_LT · G(z)`, where `G` is the standard normal loss function and `σ_LT` is the standard deviation of demand over lead time. Minimising total annual shortage subject to a fixed carrying cost gives the stationarity condition:

```
Φ(−zᵢ) = λ · cᵢ / nᵢ
```

where `cᵢ` is the annual cost of carrying one unit of safety stock (`unit price × 25%`) and `nᵢ` is replenishment cycles per year. The multiplier `λ` is solved by bisection so total spend matches the baseline exactly — making the two policies directly comparable.

The result is intuitive once stated: **protect an item in proportion to how cheaply you can protect it.**

---

## The data

400,901 transaction records, 494 SKUs, four manufacturing sites, January 2023 – December 2024. Fields include SKU, inventory type, stocking policy, lead time, unit price, site, division, date, and order quantity.

It arrived dirty, and the cleaning decisions matter more than the modelling:

| Issue | Rows | Treatment |
|---|---|---|
| Negative order quantities | 22,865 | Dropped — returns or sign errors; they understate both mean demand and its variability |
| Non-positive unit prices | 2 | Dropped |
| Lead time of 2,800 days | 1 | Dropped; every other record is 14, 21, or 28 days |
| Missing SKU number | 163 | Dropped — no key, no aggregation |
| Exact duplicate rows | 37 | Dropped |
| Not make-to-stock finished goods | 235,502 | Excluded — safety stock is meaningless for make-to-order and assemble-to-order items, which are built against a specific order |

The column header for the primary key is misspelled `sku_numb3r` in the source file and the site and division columns use inconsistent spacing and case against the data dictionary. Both are normalised on load rather than patched downstream.

**142,331 rows and 283 SKUs** survive to analysis — 35.5% of the raw file. Discarding nearly two-thirds of a dataset is a deliberate decision, not an oversight: the excluded records are real, but they do not belong in a safety stock question.

Days with no transactions are treated as zero demand rather than dropped. A day without an order is information; removing those days inflates mean demand and understates variability, which would bias every safety stock figure upward.

---

## Limitations

Worth stating plainly, because they bound the result:

- **The normal approximation is generous to intermittent SKUs.** The median SKU's safety stock exceeds its lead-time demand, which signals many zero-demand days. The normal distribution overstates the buffer such items need; an empirical-quantile approach would be tighter, and would likely shrink the absolute dollar figures while leaving the reallocation argument intact.
- **8.4% is a real gain, not a dramatic one.** A 95% target is a reasonable starting point, so the headroom above it is bounded. A company starting from 98% across the board would see a much larger effect.
- **Lead time is treated as fixed per SKU.** The data gives a single lead time per item, so lead-time variability — often the larger driver of safety stock in practice — cannot be modelled here.
- **Holding cost is assumed at 25%/year**, the conventional planning figure. The allocation is insensitive to this rate; the absolute dollar figures scale with it.

---

## Running it

```bash
pip install -r requirements.txt
python src/analysis.py
```

Writes `outputs/sku_service_levels.csv` (per-SKU service level, safety stock, and reorder point under both policies), `outputs/results.json`, and both charts.

---

## Stack

Python · pandas · NumPy · SciPy · matplotlib

**Ghassan Al-Dmour** — M.S. Supply Chain Analytics, CSU San Marcos
[LinkedIn](https://www.linkedin.com/in/ghassan-al-dmour-97b096315) · ghassandmour@gmail.com
