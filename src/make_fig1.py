"""Fig. 1: control loop of the calibrated autoscaler (schematic)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Rectangle
from make_figures import BLUE, ORANGE, INK, INK2, AXIS, save

W, H = 8.9, 4.1
fig, ax = plt.subplots(figsize=(W, H))
ax.set_xlim(0, W)
ax.set_ylim(0, H)
ax.axis("off")
FILL, FB = "#f4f6f8", "#eaf2fd"


def box(x, y, w, h, title, sub="", fb=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.06", lw=1.0,
                                ec=BLUE if fb else AXIS, fc=FB if fb else FILL, zorder=2))
    ax.text(x + w / 2, y + h / 2 + (0.13 if sub else 0), title, ha="center", va="center", fontsize=8.5,
            color=INK, zorder=3, fontweight="bold" if fb else "normal")
    if sub:
        ax.text(x + w / 2, y + h / 2 - 0.15, sub, ha="center", va="center", fontsize=7.5, color=INK2, zorder=3)


def arrow(pts, col=INK2, label="", lx=0.0, ly=0.0, ha="center", va="bottom", ls="-"):
    for a, b in zip(pts[:-2], pts[1:-1]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=col, lw=1.2, ls=ls, zorder=1, solid_capstyle="butt")
    ax.annotate("", xy=pts[-1], xytext=pts[-2], zorder=1,
                arrowprops=dict(arrowstyle="-|>", color=col, lw=1.2, ls=ls, shrinkA=0, shrinkB=0, mutation_scale=9))
    if label:
        ax.text(lx, ly, label, ha=ha, va=va, fontsize=7.5, color=col if col != INK2 else INK2, zorder=3)


YT, BH = 2.95, 0.80                       # forward path
ax.add_patch(Rectangle((0.02, 0.36), 5.98, 3.50, fill=False, ec=AXIS, lw=0.9, ls=(0, (4, 3)), zorder=0))
ax.text(5.92, 0.44, "Autoscaler", ha="right", va="bottom", fontsize=8, color=INK2, style="italic")
ym = YT + BH / 2
box(0.10, YT, 1.30, BH, "Forecaster", r"$F_t$ for step $t+\tau$")
ax.add_patch(Circle((1.85, ym), 0.13, ec=INK2, fc="white", lw=1.0, zorder=2))
ax.text(1.85, ym, "+", ha="center", va="center", fontsize=10, color=INK, zorder=3)
box(2.55, YT, 1.50, BH, "Erlang C sizing", "nodes needed")
box(4.40, YT, 1.45, BH, "Scaling logic", "scale up at once,\nrelease with hold")
ax.texts[-2].set_y(ym + 0.20)
ax.texts[-1].set_y(ym - 0.12)
box(6.35, YT, 1.30, BH, "Cluster", "queue and nodes")
arrow([(1.40, ym), (1.72, ym)])
arrow([(1.98, ym), (2.55, ym)], label=r"$F_t+r_t$", lx=2.26, ly=ym + 0.07)
arrow([(4.05, ym), (4.40, ym)])
arrow([(5.85, ym), (6.35, ym)], label=r"$N_t$", lx=6.20, ly=ym + 0.07)

YM, MH = 1.75, 0.70                       # service-rate estimate
box(3.75, YM, 1.65, MH, "Service-rate estimate", r"moving average, $\hat\mu_t$")
arrow([(6.75, YT), (6.75, YM + MH / 2), (5.40, YM + MH / 2)], )
ax.text(6.08, YM + MH / 2 + 0.07, "service times of\nfinished jobs", ha="center", va="bottom", fontsize=7.5, color=INK2,
        zorder=3, bbox=dict(fc="white", ec="none", pad=0.5))
arrow([(3.75, YM + MH / 2), (3.30, YM + MH / 2), (3.30, YT)], label=r"$\hat\mu_t$", lx=3.22, ly=2.55, ha="right",
      va="center")

YB = 0.55                                 # feedback path
box(0.75, YB, 2.20, BH, "Reserve update", r"$r_t=r_{t-1}+g\,(\ell_{t-1}-\varepsilon\,n_{t-1})$", fb=True)
arrow([(7.30, YT), (7.30, YB + BH / 2), (2.95, YB + BH / 2)], col=BLUE,
      label=r"late jobs $\ell_{t-1}$ and all jobs $n_{t-1}$ of the last step", lx=4.50, ly=YB + BH / 2 + 0.07)
arrow([(1.85, YB + BH), (1.85, ym - 0.13)], col=BLUE, label=r"reserve $r_t$", lx=1.93, ly=2.1, ha="left", va="center")
arrow([(7.45, YT + BH), (7.45, 3.95), (0.75, 3.95), (0.75, YT + BH)], label="observed arrivals per step", lx=4.0, ly=3.98)
arrow([(1.85, 0.27), (1.85, YB)], col=ORANGE)
ax.text(1.85, 0.14, r"input: SLA, at most a fraction $\varepsilon$ of jobs wait longer than $t^*$", ha="center", va="center",
        fontsize=7.5, color=ORANGE)
# system input and output
arrow([(8.86, ym + 0.20), (7.65, ym + 0.20)], col=INK, label="input:\narriving jobs", lx=8.30, ly=ym + 0.27)
arrow([(7.65, ym - 0.20), (8.86, ym - 0.20)], col=INK, label="output: completed\njobs, waiting times", lx=8.30,
      ly=ym - 0.27, va="top")
save(fig, "fig1_control_loop")
