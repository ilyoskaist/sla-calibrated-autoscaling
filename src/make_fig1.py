"""Fig. 1: control loop of the calibrated autoscaler with its input and output (schematic).

Drawn at about 1.35 times the printed width (\\textwidth = 5.15 in), so the text prints at 6-6.5 pt.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Rectangle
from make_figures import BLUE, ORANGE, INK, INK2, AXIS, save

W, H = 7.05, 4.55
fig, ax = plt.subplots(figsize=(W, H))
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")
FILL, FB = "#f4f6f8", "#eaf2fd"
FT, FS = 9, 8                             # title and label font sizes
WHITE = dict(fc="white", ec="none", pad=0.4)


def box(x, y, w, h, title, sub="", fb=False, dy=0.13):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.05", lw=1.0,
                                ec=BLUE if fb else AXIS, fc=FB if fb else FILL, zorder=2))
    ax.text(x + w / 2, y + h / 2 + (dy if sub else 0), title, ha="center", va="center", fontsize=FT,
            color=INK, zorder=3, fontweight="bold" if fb else "normal")
    if sub:
        ax.text(x + w / 2, y + h / 2 - dy, sub, ha="center", va="center", fontsize=FS, color=INK2, zorder=3,
                linespacing=1.1)


def arrow(pts, col=INK2):
    for a, b in zip(pts[:-2], pts[1:-1]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=col, lw=1.1, zorder=1, solid_capstyle="butt")
    ax.annotate("", xy=pts[-1], xytext=pts[-2], zorder=1,
                arrowprops=dict(arrowstyle="-|>", color=col, lw=1.1, shrinkA=0, shrinkB=0, mutation_scale=9))


def label(x, y, s, col=INK2, ha="center", va="bottom", bg=False, **kw):
    ax.text(x, y, s, ha=ha, va=va, fontsize=FS, color=col, zorder=3, bbox=WHITE if bg else None, **kw)


# autoscaler boundary
FX = 5.51
ax.add_patch(Rectangle((0.02, 0.58), FX - 0.02, 3.44, fill=False, ec=AXIS, lw=0.9, ls=(0, (4, 3)), zorder=0))
label(FX - 0.07, 0.64, "Autoscaler", ha="right", style="italic")

# forward path
YT, BH = 3.18, 0.72
ym = YT + BH / 2
box(0.08, YT, 1.30, BH, "Forecaster", r"$F_t$ for step $t+\tau$")
SX = 1.72
ax.add_patch(Circle((SX, ym), 0.12, ec=INK2, fc="white", lw=1.0, zorder=2))
ax.text(SX, ym, "+", ha="center", va="center", fontsize=9.5, color=INK, zorder=3)
box(2.25, YT, 1.45, BH, "Erlang C sizing", "nodes needed")
box(3.92, YT, 1.45, BH, "Scaling logic", "scale up at once,\nrelease with hold", dy=0.17)
CX0, CX1 = 5.65, 6.97
box(CX0, YT, CX1 - CX0, BH, "Cluster", "queue and nodes")
arrow([(1.38, ym), (SX - 0.12, ym)])
arrow([(SX + 0.12, ym), (2.25, ym)])
label(2.01, ym + 0.06, r"$F_t+r_t$")
arrow([(3.70, ym), (3.92, ym)])
arrow([(5.37, ym), (CX0, ym)])
label(FX, ym + 0.06, r"$N_t$", bg=True)

# system input (top) and output (bottom right)
IX = 6.66
arrow([(IX, 4.50), (IX, YT + BH)], col=INK)
label(IX - 0.07, 4.27, "input: arriving jobs", col=INK, ha="right", va="center", bg=True)
arrow([(IX, YT), (IX, 0.62)], col=INK)
label(6.30, 0.55, "output: completed jobs,\nwaiting times", col=INK, va="top", linespacing=1.1)

# observed arrivals to the forecaster
OX = 5.86
arrow([(OX, YT + BH), (OX, 4.14), (0.73, 4.14), (0.73, YT + BH)])
label(3.10, 4.18, "observed arrivals per step")

# service-rate estimate
YM, MH = 1.98, 0.62
box(2.85, YM, 1.80, MH, "Service-rate estimate", r"moving average, $\hat\mu_t$", dy=0.12)
SVX = 6.06
arrow([(SVX, YT), (SVX, YM + MH / 2), (4.65, YM + MH / 2)])
label(5.36, YM + MH / 2 + 0.06, "service times of\nfinished jobs", bg=True, linespacing=1.1)
arrow([(2.85, YM + MH / 2), (2.60, YM + MH / 2), (2.60, YT)])
label(2.53, 2.85, r"$\hat\mu_t$", ha="right", va="center")

# reserve update (feedback from the SLA outcome)
YB, RB = 0.78, 0.70
box(0.47, YB, 2.50, RB, "Reserve update", r"$r_t=r_{t-1}+g\,(\ell_{t-1}-\varepsilon\,n_{t-1})$", fb=True, dy=0.14)
LX = 6.34
arrow([(LX, YT), (LX, YB + RB / 2), (2.97, YB + RB / 2)], col=BLUE)
label(4.24, YB + RB / 2 + 0.06, r"late jobs $\ell_{t-1}$, all jobs $n_{t-1}$", col=BLUE)
arrow([(SX, YB + RB), (SX, ym - 0.12)], col=BLUE)
label(SX + 0.07, 1.75, r"reserve $r_t$", col=BLUE, ha="left", va="center")

# SLA target
arrow([(SX, 0.33), (SX, YB)], col=ORANGE)
label(0.05, 0.16, r"input: SLA, at most a fraction $\varepsilon$ of jobs wait longer than $t^*$", col=ORANGE,
      ha="left", va="center")
save(fig, "fig1_control_loop")
