import sys, json, os
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

sys.path.insert(0, os.path.dirname(__file__))
from viz_style import apply, finish, SEQ, CAT, GRAY_RULE, GRAY_NOTE, INK

apply()
s = pd.read_csv("outputs/sku_service_levels.csv", index_col=0)
r = json.load(open("outputs/results.json"))

# ── chart 1: optimal service level against unit price ────────────────────────
fig, ax = plt.subplots(figsize=(10, 5.8))

ax.axhline(95, color=GRAY_RULE, lw=1.6, ls="--", zorder=2,
           label="Current policy — every SKU at 95%")
ax.scatter(s.unit_price, s.sl_optimized * 100, s=30, color=SEQ[1],
           alpha=.7, linewidths=.5, edgecolors="white", zorder=3,
           label="Economically optimal level")

ax.set_xscale("log")
ax.set_xlim(35, 1300)
ax.set_ylim(94.3, 100.2)
ax.set_xticks([50, 100, 200, 500, 1000])
ax.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"${v:,.0f}"))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v:.0f}%"))

ax.annotate("Cheap parts under-protected —\nbuffering them costs almost nothing",
            xy=(56, 99.84), xytext=(62, 97.4), color=INK, fontsize=11.5,
            arrowprops=dict(arrowstyle="-", color=GRAY_NOTE, lw=1))
ax.annotate("Expensive parts over-protected —\nevery extra point of service is costly",
            xy=(995, 94.72), xytext=(115, 94.42), color=INK, fontsize=11.5,
            arrowprops=dict(arrowstyle="-", color=GRAY_NOTE, lw=1))

ax.set_xlabel("Unit Price (log scale)")
ax.set_ylabel("Optimal Service Level")
finish(fig, ax,
       "Optimal Service Level by Unit Price",
       "A Single Target Is Wrong at Both Ends of the Catalogue",
       source="Data : transaction_data.csv · 283 make-to-stock finished-goods SKUs")
fig.savefig("charts/service_level_vs_price.png", dpi=170)
plt.close(fig)

# ── chart 2: stockouts under each policy, equal spend ────────────────────────
fig, ax = plt.subplots(figsize=(8.4, 5.2))
labels = ["Blanket 95%\n(current practice)", "Cost-weighted\nallocation"]
vals = [r["short_blanket"], r["short_optimized"]]
bars = ax.bar(labels, vals, width=.4, color=[CAT[1], CAT[0]], zorder=3)
for b, v in zip(bars, vals):
    ax.text(b.get_x() + b.get_width() / 2, v + 300, f"{v:,.0f}",
            ha="center", color=INK, fontsize=14)

ax.set_ylim(0, max(vals) * 1.2)
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v:,.0f}"))
ax.set_ylabel("Expected Units Short per Year")
finish(fig, ax,
       "Same Inventory Spend, Fewer Stockouts",
       f"Reallocating Service Levels Removes {r['shortage_reduction_pct']}% of Expected Shortage",
       source=f"Both policies carry \\${r['budget_per_year']/1e6:,.1f}M/yr of safety-stock cost")
fig.savefig("charts/stockout_reduction.png", dpi=170)
plt.close(fig)

print("charts written")
