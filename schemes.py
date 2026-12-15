"""Схеми для пояснювальної записки: мережа масового обслуговування, BPMN."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, Rectangle, FancyBboxPatch, Polygon  # noqa: E402

FIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "figures")
plt.rcParams.update({"font.family": "Liberation Serif", "mathtext.fontset": "stix",
                     "savefig.dpi": 220, "savefig.bbox": "tight"})


def arrow(ax, p, q, **kw):
    style = kw.pop("style", "-|>")
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=12,
                                 lw=kw.pop("lw", 1.2), color=kw.pop("color", "k"),
                                 shrinkA=0, shrinkB=0, **kw))


def line(ax, xs, ys, **kw):
    ax.plot(xs, ys, color=kw.pop("color", "k"), lw=kw.pop("lw", 1.2), **kw)


def queue(ax, x, y, w=0.9, h=0.9, n=7):
    """Черга: прямокутник з вертикальними лініями (позначення з табл. 3.1)."""
    ax.add_patch(Rectangle((x, y - h / 2), w, h, fill=False, lw=1.2))
    for i in range(n):
        xi = x + w * (0.35 + 0.6 * i / n)
        line(ax, [xi, xi], [y - h / 2 + 0.08, y + h / 2 - 0.08], lw=0.9)


def device(ax, x, y, name, r=0.45):
    ax.add_patch(Circle((x, y), r, fill=False, lw=1.2))
    ax.text(x, y, name, ha="center", va="center", fontsize=10.5, style="italic")


def queueing_network():
    fig, ax = plt.subplots(figsize=(10.0, 4.3))
    ax.set_xlim(-1.4, 17.0)
    ax.set_ylim(-1.0, 6.9)
    ax.set_aspect("equal")
    ax.axis("off")
    yc, y1, y2 = 3.0, 4.6, 1.4

    # генератор
    arrow(ax, (-1.3, yc), (1.2, yc))
    ax.text(-0.05, yc + 0.25, r"$t$=unif(10, 5)", ha="center", fontsize=12)

    # СМО A: черга + 2 канали
    ax.add_patch(FancyBboxPatch((1.0, 0.45), 3.65, 5.0, boxstyle="round,pad=0.05,rounding_size=0.3",
                                fill=False, ls="--", lw=1.0, color="0.35"))
    ax.text(1.15, 5.6, "СМО A", fontsize=11.5, color="0.2")
    queue(ax, 1.2, yc)
    ax.text(1.65, yc - 0.85, "max=20", ha="center", fontsize=12)
    ax.text(1.65, yc + 0.62, r"$L_A$", ha="center", fontsize=12)
    line(ax, [2.1, 2.5], [yc, yc])
    line(ax, [2.5, 2.5], [y2, y1])
    line(ax, [2.5, 3.25], [y1, y1])
    line(ax, [2.5, 3.25], [y2, y2])
    device(ax, 3.7, y1, "AB1")
    device(ax, 3.7, y2, "AB2")
    ax.text(3.7, y1 - 0.85, r"$t$=20", ha="center", fontsize=12)
    ax.text(3.7, y2 - 0.85, r"$t$=unif(20, 5)", ha="center", fontsize=12)
    arrow(ax, (1.65, yc - 1.15), (1.65, -0.2), ls="--", lw=1.0)
    ax.text(1.75, -0.35, r"$N_{failA}$", fontsize=12)

    # маршрути до СМО BC1, BC2 (за номером каналу)
    arrow(ax, (4.15, y1), (6.6, y1))
    arrow(ax, (4.15, y2), (6.6, y2))
    ax.text(5.35, y1 + 0.15, "з каналу 1", ha="center", fontsize=10.5)
    ax.text(5.35, y2 + 0.15, "з каналу 2", ha="center", fontsize=10.5)

    # СМО BC1 і BC2 з окремими чергами та обмеженням на суму довжин
    queue(ax, 6.6, y1, w=1.0, h=0.8, n=7)
    queue(ax, 6.6, y2, w=1.0, h=0.8, n=7)
    ax.text(7.1, y1 + 0.55, r"$L_{B1}$", ha="center", fontsize=12)
    ax.text(7.1, y2 + 0.55, r"$L_{B2}$", ha="center", fontsize=12)
    ax.add_patch(FancyBboxPatch((6.35, 0.55), 1.5, 4.85, boxstyle="round,pad=0.05,rounding_size=0.2",
                                fill=False, ls=":", lw=1.2, color="0.2"))
    ax.text(7.1, 5.75, r"$L_{B1}+L_{B2}\leq 25$", ha="center", fontsize=11.5)
    line(ax, [7.6, 10.05], [y1, y1])
    line(ax, [7.6, 10.05], [y2, y2])
    device(ax, 10.5, y1, "BC1")
    device(ax, 10.5, y2, "BC2")
    ax.text(10.5, y1 + 0.6, "СМО BC1", ha="center", fontsize=11, color="0.2")
    ax.text(10.5, y1 + 1.45, r"$t$=15, якщо $L_{B1}+L_{B2}\geq 20$;" + "\n" + r"інакше $t$=unif(25, 3)",
            ha="center", fontsize=10.5, va="center")
    ax.text(10.5, y2 - 0.75, "СМО BC2", ha="center", fontsize=11, color="0.2")
    ax.text(10.5, y2 - 1.55, r"$t$=15, якщо $L_{B1}+L_{B2}\geq 20$;" + "\n" + r"інакше $t$=25",
            ha="center", fontsize=10.5, va="center")
    # відмови через переповнення
    arrow(ax, (7.1, 0.55), (7.1, -0.3), ls="--", lw=1.0)
    ax.text(6.95, -0.6, r"$N_{failB}$", fontsize=12, ha="right")

    # вихід
    arrow(ax, (10.95, y1), (13.55, y1))
    arrow(ax, (10.95, y2), (13.55, y2))
    line(ax, [13.55, 13.55], [y2, y1])
    arrow(ax, (13.55, yc), (14.5, yc))
    ax.text(14.6, yc - 0.1, r"пункт C,  $N_C$", fontsize=12)
    fig.savefig(os.path.join(FIG, "qnet.png"))
    plt.close(fig)


# ---------------------------------------------------------------------------
def bpmn():
    fig, ax = plt.subplots(figsize=(13, 6.2))
    ax.set_xlim(0, 26)
    ax.set_ylim(0, 12.4)
    ax.axis("off")
    lanes = [("Пункт A", 8.4, 12.0), ("Пункт B", 3.6, 8.4), ("Пункт C", 0.4, 3.6)]
    ax.add_patch(Rectangle((0.2, 0.4), 25.6, 11.6, fill=False, lw=1.3))
    for name, y0, y1 in lanes:
        ax.add_patch(Rectangle((0.2, y0), 25.6, y1 - y0, fill=False, lw=1.0))
        ax.text(0.65, (y0 + y1) / 2, name, rotation=90, ha="center", va="center", fontsize=12)
    line(ax, [1.1, 1.1], [0.4, 12.0], lw=1.0)

    def task(x, y, text, w=3.0, h=1.3):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                    boxstyle="round,pad=0.02,rounding_size=0.25",
                                    fill=False, lw=1.2))
        ax.text(x, y, text, ha="center", va="center", fontsize=10.5, wrap=True)

    def gateway(x, y, s=0.55):
        ax.add_patch(Polygon([(x - s, y), (x, y + s), (x + s, y), (x, y - s)],
                             fill=False, lw=1.2))
        ax.text(x, y, "×", ha="center", va="center", fontsize=14)

    def event(x, y, end=False, r=0.4):
        ax.add_patch(Circle((x, y), r, fill=False, lw=2.6 if end else 1.2))

    ya, yb, yc_ = 10.2, 6.0, 2.0
    event(1.9, ya)
    ax.text(1.9, ya - 0.85, "Надходження\nпакета", ha="center", fontsize=9.5)
    arrow(ax, (2.3, ya), (3.3, ya))
    gateway(3.85, ya)
    ax.text(3.85, ya + 0.75, "Є вільна\nлінія AB?", ha="center", fontsize=9.5)
    arrow(ax, (4.4, ya), (5.2, ya))
    ax.text(4.75, ya + 0.12, "ні", fontsize=9.5)
    gateway(5.75, ya)
    ax.text(5.75, ya + 0.75, "Є місце в\nнакопичувачі A?", ha="center", fontsize=9.5)
    arrow(ax, (5.75, ya - 0.55), (5.75, ya - 1.25))
    ax.text(5.85, ya - 0.95, "ні", fontsize=9.5)
    event(5.75, ya - 1.65, end=True)
    ax.text(6.3, ya - 1.75, "Втрата\nв A", fontsize=9.5)
    arrow(ax, (6.3, ya), (7.2, ya))
    ax.text(6.55, ya + 0.12, "так", fontsize=9.5)
    task(8.8, ya, "Очікування\nв накопичувачі A")
    arrow(ax, (10.3, ya), (11.3, ya))
    line(ax, [3.85, 3.85], [ya - 0.55, ya - 2.2])
    line(ax, [3.85, 11.8], [ya - 2.2, ya - 2.2])
    ax.text(3.95, ya - 1.2, "так", fontsize=9.5)
    arrow(ax, (11.8, ya - 2.2), (11.8, ya - 0.65))
    task(12.9, ya, "Передача по AB1 (20 мс)\nабо AB2 (unif(20,5) мс)", w=3.3)
    arrow(ax, (12.9, ya - 0.65), (12.9, yb + 0.55))

    gateway(12.9, yb)
    ax.text(14.1, yb + 0.55, "Лінія BC\nсвого типу\nвільна?", ha="center", fontsize=9.5)
    arrow(ax, (12.35, yb), (11.2, yb))
    ax.text(11.5, yb + 0.12, "ні", fontsize=9.5)
    gateway(10.65, yb)
    ax.text(10.65, yb + 0.75, "Є місце в\nнакопичувачі B?", ha="center", fontsize=9.5)
    arrow(ax, (10.65, yb - 0.55), (10.65, yb - 1.3))
    ax.text(10.75, yb - 1.0, "ні", fontsize=9.5)
    event(10.65, yb - 1.7, end=True)
    ax.text(9.2, yb - 1.8, "Втрата\n(переповнення)", fontsize=9.5, ha="center")
    arrow(ax, (10.1, yb), (8.9, yb))
    ax.text(9.2, yb + 0.12, "так", fontsize=9.5)
    task(7.3, yb, "Очікування в\nнакопичувачі B")
    arrow(ax, (7.3, yb - 0.65), (7.3, yb - 1.6))
    line(ax, [7.3, 16.0], [yb - 1.6, yb - 1.6])
    arrow(ax, (16.0, yb - 1.6), (16.0, yb - 0.55))
    arrow(ax, (13.45, yb), (15.45, yb))
    ax.text(14.25, yb - 0.35, "так", fontsize=9.5)
    gateway(16.0, yb)
    ax.text(16.0, yb + 0.75, r"$L_B \geq 20$?", ha="center", fontsize=10)
    arrow(ax, (16.55, yb), (17.6, yb + 1.0))
    arrow(ax, (16.55, yb), (17.6, yb - 1.0))
    ax.text(16.7, yb + 0.7, "ні", fontsize=9.5)
    ax.text(16.7, yb - 0.9, "так", fontsize=9.5)
    task(19.6, yb + 1.0, "Передача по BC1 (unif(25,3) мс)\nабо BC2 (25 мс)", w=4.0, h=1.1)
    task(19.6, yb - 1.0, "Підключення резерву:\nпередача по BC за 15 мс", w=4.0, h=1.1)
    line(ax, [21.6, 22.4], [yb + 1.0, yb + 1.0])
    line(ax, [21.6, 22.4], [yb - 1.0, yb - 1.0])
    line(ax, [22.4, 22.4], [yb - 1.0, yb + 1.0])
    arrow(ax, (22.4, yb), (22.4, yc_ + 0.4))
    event(22.4, yc_, end=True)
    ax.text(22.4, yc_ - 0.95, "Пакет доставлено в C", ha="center", fontsize=9.5)
    fig.savefig(os.path.join(FIG, "bpmn.png"))
    plt.close(fig)


if __name__ == "__main__":
    queueing_network()
    print("ok")
