"""Побудова графіків за результатами експериментів (results/ -> figures/)."""
import csv
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sim.experiments import window_means  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(ROOT, "results")
FIG = os.path.join(ROOT, "figures")
os.makedirs(FIG, exist_ok=True)

plt.rcParams.update({
    "font.family": "Liberation Serif", "font.size": 12, "mathtext.fontset": "stix", "axes.grid": True,
    "grid.alpha": 0.35, "figure.dpi": 100, "savefig.dpi": 200,
    "savefig.bbox": "tight", "axes.spines.top": False, "axes.spines.right": False,
})
C1, C2, C3 = "#1f5fa8", "#d1495b", "#2a9d8f"


def read_csv(name):
    with open(os.path.join(RES, name), encoding="utf-8") as f:
        return [{k: (float(v) if k not in ("experiment", "variant") else v)
                 for k, v in r.items()} for r in csv.DictReader(f)]


def save(fig, name):
    fig.savefig(os.path.join(FIG, name))
    plt.close(fig)


def transient():
    d = json.load(open(os.path.join(RES, "transient.json")))
    t = np.array(d["t"])
    p = np.array(d["p_res"])
    lb = np.array(d["lb"])

    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    for i in range(5):
        ax.plot(t / 1000, p[i], lw=1.1, label=f"прогін {i + 1}")
    ax.set_xlabel("Час моделювання, с")
    ax.set_ylabel("Ймовірність підключення\nрезерву $P_{res}$")
    ax.set_ylim(0, 0.6)
    ax.legend(ncol=5, fontsize=10, loc="lower right")
    save(fig, "transient_pres.png")

    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    for i in range(5):
        ax.plot(t / 1000, lb[i], lw=1.1, label=f"прогін {i + 1}")
    ax.set_xlabel("Час моделювання, с")
    ax.set_ylabel("Середня довжина черги\nу пункті B, пакетів")
    ax.set_ylim(0, 22)
    ax.legend(ncol=5, fontsize=10, loc="lower right")
    save(fig, "transient_lb.png")

    w = window_means(t, lb)
    tm = (t[1:] + t[:-1]) / 2
    m, s = w.mean(axis=0), w.std(axis=0)
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    sel = tm <= 12_000
    ax.fill_between(tm[sel] / 1000, (m - s)[sel], (m + s)[sel], color=C1, alpha=0.2,
                    label="±σ за 20 прогонами")
    ax.plot(tm[sel] / 1000, m[sel], color=C1, lw=1.5, label="середнє за 20 прогонами")
    ax.axvline(5.0, color=C2, ls="--", lw=1.2, label="прийнятий перехідний період 5 с")
    ax.set_xlabel("Час моделювання, с")
    ax.set_ylabel("Довжина черги в B на\nінтервалі 250 мс, пакетів")
    ax.legend(fontsize=10, loc="lower right")
    save(fig, "transient_window.png")


def base_distribution():
    d = json.load(open(os.path.join(RES, "distribution_law.json")))
    vals = d["values"]
    cnt = d["counts"]
    n = d["n"]
    x = np.arange(len(vals))
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    ax.bar(x - 0.27, cnt, width=0.27, color=C1, label="спостережувані частоти")
    ax.bar(x, d["normal"]["expected"], width=0.27, color="#bbbbbb", label="нормальний закон")
    if d["symmetric"]:
        ax.bar(x + 0.27, d["symmetric"]["expected"], width=0.27, color=C3,
               label="симетричний дискретний закон")
    for xi, c in zip(x, cnt):
        ax.text(xi - 0.27, c + n * 0.01, str(c), ha="center", fontsize=9.5)
    ax.set_xticks(x)
    ax.set_xticklabels([str(v) for v in vals])
    ax.set_xlabel("Довжина черги в пункті B, яку застає пакет, $L_B$")
    ax.set_ylabel("Частота")
    ax.set_ylim(0, max(cnt) * 1.45)
    ax.legend(fontsize=10, loc="upper center", ncol=1)
    save(fig, "lb_distribution.png")


def sweep():
    rows = read_csv("threshold_sweep.csv")
    x = np.array([r["L_thr"] for r in rows])
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    ax.plot(x, [r["lb_mean"] for r in rows], "o-", color=C1, ms=4,
            label="середня довжина черги $\\bar L_B$")
    ax.plot(x, [r["lb_max"] for r in rows], "s--", color=C3, ms=4,
            label="максимальна довжина черги $L_{B,max}$")
    ax.axhline(25, color=C2, ls=":", lw=1.2, label="ємність накопичувача 25")
    ax.set_xlabel("Граничне значення $L_{thr}$, пакетів")
    ax.set_ylabel("Довжина черги, пакетів")
    ax2 = ax.twinx()
    ax2.plot(x, [r["wb_mean"] for r in rows], "^-", color="#7a5195", ms=4,
             label="середній час очікування $\\bar W_B$")
    ax2.set_ylabel("Час очікування в B, мс")
    ax2.grid(False)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, fontsize=10, loc="upper left")
    save(fig, "sweep_queue.png")

    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    ax.errorbar(x, [r["p_res"] for r in rows], yerr=[r["p_res_ci"] for r in rows],
                fmt="o-", color=C1, ms=4, capsize=2, label="$P_{res}$ (частка пакетів)")
    ax.plot(x, [r["p_state"] for r in rows], "s-", color=C3, ms=4,
            label="$P_{thr}$ (частка часу $L_B \\geq L_{thr}$)")
    ax.plot(x, [r["p_overflow"] for r in rows], "x-", color=C2, ms=6,
            label="$P_{ovf}$ (втрати через переповнення)")
    ax.set_xlabel("Граничне значення $L_{thr}$, пакетів")
    ax.set_ylabel("Ймовірність")
    ax.set_ylim(0, 1.0)
    ax.legend(fontsize=10, loc="center left")
    save(fig, "sweep_prob.png")

    st = read_csv("threshold_sweep_stress.csv")
    xs = np.array([r["L_thr"] for r in st])
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    ax.plot(xs, [100 * r["p_overflow"] for r in st], "o-", color=C2, ms=4,
            label="потік з більшою мінливістю")
    base = [r for r in rows if r["L_thr"] >= 10]
    ax.plot([r["L_thr"] for r in base], [100 * r["p_overflow"] for r in base], "s-",
            color=C1, ms=4, label="базові закони розподілу")
    ax.set_xlabel("Граничне значення $L_{thr}$, пакетів")
    ax.set_ylabel("Ймовірність переповнення\nнакопичувача B, %")
    ax.legend(fontsize=10, loc="upper left")
    save(fig, "sweep_stress.png")


def regression():
    f = json.load(open(os.path.join(RES, "factorial.json")))
    g = np.array(f["grid"])
    fig, ax = plt.subplots(figsize=(7.0, 3.6))
    marks = {5: "o", 10: "s", 15: "^", 20: "D"}
    for thr in (5, 10, 15, 20):
        sel = g[:, 1] == thr
        ax.plot(g[sel, 0], g[sel, 2], marks[thr], ms=6, mfc="none",
                label=f"імітація, $L_{{thr}}$={thr}")
    ta = np.linspace(10.5, 12, 50)
    b = f["b"]
    x1 = (ta - f["ta0"]) / f["dta"]
    ax.plot(ta, b[0] + b[1] * x1, color=C2, lw=1.3, label="рівняння регресії ($x_2$=0)")
    ax.set_xlabel("Середній інтервал надходження пакетів $T_a$, мс")
    ax.set_ylabel("Ймовірність підключення\nрезерву $P_{res}$")
    ax.legend(fontsize=10)
    save(fig, "regression.png")


if __name__ == "__main__":
    transient()
    base_distribution()
    sweep()
    regression()
    print("ok")
