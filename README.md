# Safety Stock Economics

**A blanket 95% service level is standard practice in inventory planning. On a real 400,901-transaction dataset, it leaves 36.6% of avoidable stockouts on the table — at no saving.**

Reallocating service levels by cost-efficiency instead of applying one target to every SKU removes 3,316 expected stockout units a year for exactly the same inventory investment. Hold service flat instead, and the same move frees **$852,035/year** in carrying cost — 12% of the carrying budget.

![Optimal service level by price band](charts/service_level_by_band.png)

---

## The finding

A uniform service target quietly makes two opposite mistakes at once.

| Price band | Avg unit price | Blanket policy | Economically optimal |
|---|---|---|---|
| Cheapest 25% | $47 | 95% | **99.9%** |
| Low-mid | $58 | 95% | 99.8% |
| High-mid | $368 | 95% | 98.0% |
| Priciest 25% | $974 | 95% | **94.1%** |

**273 of 387 SKUs are under-protected; 114 are over-protected.** Buffering a $47 part to 99.9% costs almost nothing per unit of risk removed. Buffering a $974 part with erratic demand to 95% is expensive and buys comparatively little. A single number applied across a catalogue with a 25x price spread gets both ends wrong.

The catalogue is also bimodal, which is why the scatter above is hollow in the middle: 262 SKUs sit below $227 and 125 sit above $794, with nothing priced in between. The blanket 95% target lands in a price band where no SKU actually exists.

---

## Why one target is wrong

A spare part sitting on a shelf costs money to keep — cash tied up, space, insurance. The conventional figure is 25% of the part's value per year, so what a spare costs depends entirely on what the part costs.

![Cost of holding one spare unit for a year](charts/cost_to_hold.png)

Twelve dollars a year for a cheap part, two hundred and forty-three for an expensive one. Same shelf, eighteen times the cost.

The second factor is replenishment frequency: a part on a 14-day lead time is exposed to running out far more often than one on 28 days, so protecting it pays off more often. Put the two together and you get the number that drives the whole result.

![Units of shortage avoided per $1,000 held](charts/units_per_1000.png)

**$1,000 of safety stock on the cheapest quarter avoids about 112 units of shortage a year. The same $1,000 on the priciest quarter avoids 3.** A 41x difference in what a dollar buys — and a blanket service target reacts to none of it.

The method is then just arithmetic: move money from where it buys 3 units of protection to where it buys 112, and keep moving until the next dollar would buy the same amount anywhere. That equal-return point is what the bisection solves for.

---

## The result

![Stockout reduction at equal spend](charts/stockout_reduction.png)

| | Blanket 95% | Cost-weighted |
|---|---|---|
| Safety stock value | $28.4M | $28.4M |
| Carrying cost @ 25%/yr | $7,098,101 | $7,098,101 |
| Expected units short/yr | 9,069 | **5,753** |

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

400,901 transaction records, 494 SKUs, 15 manufacturing sites across four countries, January 2023 – December 2024. Fields include SKU, inventory type, stocking policy, lead time, unit price, site, division, date, and order quantity.

It arrived dirty, and the cleaning decisions matter more than the modelling. Two of them are corrections rather than deletions:

| Issue | Rows | Treatment |
|---|---|---|
| Non-positive order quantities | 22,865 | Dropped — returns or sign errors; they understate both mean demand and its variability |
| Negative unit prices | 2 | Corrected to absolute value — the same SKUs carry positive-priced records elsewhere, so the sign is the error, not the row |
| Lead time of 2,800 days | 1 | Corrected to 28 — every other record for that SKU is 28 days, and the only lead times in the file are 14, 21 and 28 |
| Missing SKU number | 163 | Dropped — no key, no aggregation |
| Missing stocking type | 6,319 | Dropped — the stocking policy is what decides whether safety stock applies at all |
| Not make-to-stock | 141,831 | Excluded — safety stock is meaningless for make-to-order and assemble-to-order items, which are built against a specific order |

The column header for the primary key is misspelled `sku_numb3r` in the source file and the site and division columns use inconsistent spacing and case against the data dictionary. Both are normalised on load rather than patched downstream.

Two issues were found and deliberately *not* fixed: 211 SKUs carry more than one inventory type and 194 carry more than one stocking type. There is no defensible rule for collapsing those, so they stay in the data and go back to the business as a data-quality finding rather than being quietly imputed.

**229,723 rows and 387 SKUs** survive to analysis — 57% of the raw file. Discarding two-fifths of a dataset is a deliberate decision, not an oversight: the excluded records are real, but they do not belong in a safety stock question.

---

## Limitations

Worth stating plainly, because they bound the result:

- **Variability is measured per order, not per period.** `σ` is the standard deviation of order quantity across transactions, scaled by `√lead time`. That is the form the textbook formula takes when the data is a transaction log with no reliable demand calendar, but it treats each order as one demand observation rather than aggregating to days or weeks. A period-based `σ` would change the absolute dollar figures; the reallocation argument does not depend on it, because every SKU is measured the same way on both sides of the comparison.
- **Lead time is treated as fixed per SKU.** The data gives a single lead time per item, so lead-time variability — often the larger driver of safety stock in practice — cannot be modelled here.
- **The normal approximation is generous to intermittent SKUs.** An empirical-quantile approach would be tighter for the slow movers.
- **Holding cost is assumed at 25%/year**, the conventional planning figure. The allocation is insensitive to this rate; the absolute dollar figures scale with it.
- **36.6% is the gain against a 95% baseline specifically.** A company already running 98% across the board has less headroom above it, and would see a smaller reallocation effect.

---

## Running it

```bash
pip install -r requirements.txt
python src/analysis.py
```

Writes `outputs/sku_service_levels.csv` (per-SKU service level, safety stock, and reorder point under both policies), `outputs/results.json`, and all four charts. The script uses the same cleaning and the same safety-stock basis as `notebooks/data_analysis.ipynb`, so the two agree to the dollar.

`notebooks/data_analysis.ipynb` is the working analysis — the data profiling, the NaN investigations, the SME questions, and the modelling, in the order they actually happened.

---

## Stack

Python · pandas · NumPy · SciPy · plotnine

**Ghassan Al-Dmour** — M.S. Supply Chain Analytics, CSU San Marcos
[LinkedIn](https://www.linkedin.com/in/ghassan-al-dmour-97b096315) · ghassandmour@gmail.com
