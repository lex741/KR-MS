"""Проведення верифікації та експериментального дослідження моделі."""
from __future__ import annotations

import csv
import json
import math
import os
from dataclasses import replace
from typing import Callable, Iterable

import numpy as np
from scipy import stats

from .distributions import Const, Exp, Unif
from .network import Config, Results, simulate

RESULTS_DIR = os.path.join(os.path.dirname(__file__), "..", "results")

# Умови проведення одного експерименту (визначені в підрозділі 4.2)
WARMUP = 5_000.0           # тривалість перехідного періоду, мс
COLLECT = 100_000.0        # тривалість збору статистики, мс
T_MOD = WARMUP + COLLECT   # час моделювання одного прогону, мс
P_RUNS = 20                # кількість повторних прогонів (нерівність Чебишева)

OUTPUTS = [
    "share_reserve_packets", "p_reserve", "reserve_switches", "mean_reserve_period",
    "u_reserve", "lb_mean", "lb_std", "lb_min", "lb_max", "lb1_mean", "lb2_mean", "wb_mean",
    "wb_max", "p_overflow_b", "la_mean", "la_max", "wa_mean", "p_loss_a",
    "throughput", "transit_mean", "u_ab1", "u_ab2", "u_bc1", "u_bc2",
]


def base_config(**kw) -> Config:
    cfg = Config(t_mod=T_MOD, warmup=WARMUP)
    return replace(cfg, **kw)


def replicate(cfg: Config, runs: int = P_RUNS, seed0: int = 1) -> list[Results]:
    """Повторні прогони моделі з різними зернами генератора."""
    return [simulate(replace(cfg, seed=seed0 + i)) for i in range(runs)]


def summarize(results: list[Results], keys: Iterable[str] = OUTPUTS) -> dict:
    out = {}
    for k in keys:
        a = np.array([getattr(r, k) for r in results], dtype=float)
        n = len(a)
        sd = a.std(ddof=1) if n > 1 else 0.0
        half = stats.t.ppf(0.975, n - 1) * sd / math.sqrt(n) if n > 1 else 0.0
        out[k] = {"mean": a.mean(), "std": sd, "min": a.min(), "max": a.max(),
                  "ci95": half}
    return out


def save_csv(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def save_json(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=float)


# ---------------------------------------------------------------------------
# 1. Протокол подій (покрокова перевірка алгоритму)
# ---------------------------------------------------------------------------
def event_trace(seed: int = 7, t_mod: float = 1100.0) -> list[dict]:
    return simulate(Config(t_mod=t_mod, seed=seed, trace=True)).trace


# ---------------------------------------------------------------------------
# 2. Верифікація: зміна вхідних змінних і параметрів
# ---------------------------------------------------------------------------
VERIFICATION = [
    ("1 (базовий)", {}),
    ("2 надх. unif(12,5)", {"t_arrival": Unif(12, 5)}),
    ("3 надх. unif(8,4)", {"t_arrival": Unif(8, 4)}),
    ("4 AB: 15, unif(15,5)", {"t_ab1": Const(15), "t_ab2": Unif(15, 5)}),
    ("5 BC: unif(20,3), 20", {"t_bc1": Unif(20, 3), "t_bc2": Const(20)}),
    ("6 резерв 20 мс", {"t_reserve": Const(20)}),
    ("7 L_thr = 10", {"threshold_b": 10}),
    ("8 max_A = 5", {"capacity_a": 5}),
    ("9 без резерву", {"reserve_enabled": False}),
    ("10 max_B = 15", {"capacity_b": 15}),
]


def analytic(cfg: Config, res: dict) -> dict:
    """Аналітичні оцінки для порівняння з результатами імітації."""
    lam_b = res["throughput"]["mean"] / (1 - res["p_overflow_b"]["mean"]) \
        if res["p_overflow_b"]["mean"] < 1 else 0.0
    t_bc = (cfg.t_bc1.mean + cfg.t_bc2.mean) / 2
    t_res = cfg.t_reserve.mean
    lam_line = lam_b / 2
    # частка пакетів, переданих з резервом, з умови балансу потоків
    p_res = (t_bc - 1 / lam_line) / (t_bc - t_res) if lam_line > 0 else 0.0
    p_res = min(max(p_res, 0.0), 1.0)
    return {
        "p_res_analytic": p_res,
        "u_reserve_analytic": lam_line * p_res * t_res,
        "little_lb": lam_b * res["wb_mean"]["mean"],
        "u_ab_analytic": min(1.0, (1 - res["p_loss_a"]["mean"]) / cfg.t_arrival.mean
                             * (cfg.t_ab1.mean + cfg.t_ab2.mean) / 4),
    }


def verification(runs: int = P_RUNS) -> list[dict]:
    rows = []
    for name, kw in VERIFICATION:
        cfg = base_config(**kw)
        res = summarize(replicate(cfg, runs, seed0=101))
        an = analytic(cfg, res)
        row = {"experiment": name}
        for k in ("share_reserve_packets", "p_reserve", "u_reserve", "lb_mean", "lb_max",
                  "wb_mean", "p_overflow_b", "la_mean", "p_loss_a", "throughput",
                  "u_ab1", "u_ab2", "u_bc1", "u_bc2", "transit_mean"):
            row[k] = res[k]["mean"] if k != "lb_max" else res[k]["max"]
        row.update(an)
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# 3. Перехідний період
# ---------------------------------------------------------------------------
def transient(runs: int = 20, t_mod: float = 60_000.0, step: float = 250.0) -> dict:
    data = []
    for i in range(runs):
        r = simulate(Config(t_mod=t_mod, warmup=0.0, seed=500 + i, sample_every=step))
        data.append(r.series)
    arr = np.array(data)   # runs x samples x 4
    return {"t": arr[0, :, 0].tolist(), "lb": arr[:, :, 1].tolist(),
            "p_res": arr[:, :, 2].tolist(), "la": arr[:, :, 3].tolist()}


def window_means(t: np.ndarray, running: np.ndarray) -> np.ndarray:
    """Середні значення на окремих інтервалах між точками фіксації."""
    area = running * t
    return np.diff(area, axis=-1) / np.diff(t)


# ---------------------------------------------------------------------------
# 3а. Ідентифікація закону розподілу довжини черги в пункті B
# ---------------------------------------------------------------------------
def distribution_law(runs: int = P_RUNS, thin: int = 50) -> dict:
    """Масив спостережень: довжина черги L_B, яку застає пакет у момент
    надходження в пункт B; береться кожне thin-те спостереження, щоб
    спостереження були практично незалежними."""
    full, sample = [], []
    acf = []
    for i in range(runs):
        r = simulate(replace(base_config(), seed=1 + i))
        o = np.array(r.lb_observed)
        full.append(o)
        sample.append(o[::thin])
        if i == 0:
            acf = [float(np.corrcoef(o[:-k], o[k:])[0, 1]) for k in (1, 2, 5, 10, 20, 50)]
    x = np.concatenate(sample)
    xf = np.concatenate(full)
    vals = np.arange(x.min(), x.max() + 1)
    cnt = np.array([(x == v).sum() for v in vals])
    n = len(x)
    mu, sd = float(x.mean()), float(x.std(ddof=1))
    # гіпотеза 1: нормальний закон (з округленням до цілого)
    edges = np.concatenate(([-np.inf], vals[:-1] + 0.5, [np.inf]))
    p_norm = np.diff(stats.norm.cdf(edges, mu, sd))
    chi_norm = float(((cnt - n * p_norm) ** 2 / (n * p_norm)).sum())
    df_norm = len(vals) - 1 - 2
    # гіпотеза 2: симетричний дискретний закон на {m-1, m, m+1, m+2}:
    # P(m) = P(m+1) = (1 - q) / 2, P(m-1) = P(m+2) = q / 2
    q = float((cnt[0] + cnt[-1]) / n)
    p_sym = np.array([q / 2, (1 - q) / 2, (1 - q) / 2, q / 2]) if len(vals) == 4 else None
    res_sym = None
    if p_sym is not None:
        chi_sym = float(((cnt - n * p_sym) ** 2 / (n * p_sym)).sum())
        df_sym = len(vals) - 1 - 1
        res_sym = {"q": q, "p": p_sym.tolist(), "expected": (n * p_sym).tolist(), "chi2": chi_sym,
                   "df": df_sym, "crit": float(stats.chi2.ppf(0.95, df_sym)),
                   "p_value": float(1 - stats.chi2.cdf(chi_sym, df_sym))}
    return {"n": int(n), "n_full": int(len(xf)), "thin": thin, "acf": acf,
            "values": vals.tolist(), "counts": cnt.tolist(),
            "full_counts": [int((xf == v).sum()) for v in vals],
            "mean": mu, "std": sd, "min": int(x.min()), "max": int(x.max()),
            "full_mean": float(xf.mean()), "full_std": float(xf.std(ddof=1)),
            "normal": {"p": p_norm.tolist(), "expected": (n * p_norm).tolist(), "chi2": chi_norm,
                       "df": df_norm, "crit": float(stats.chi2.ppf(0.95, df_norm))},
            "symmetric": res_sym}


# ---------------------------------------------------------------------------
# 4. Кількість прогонів
# ---------------------------------------------------------------------------
def chebyshev_runs(sigma: float, eps: float, beta: float = 0.95) -> int:
    return math.ceil(sigma ** 2 / (eps ** 2 * (1 - beta)))


def runs_study(pilot: int = 40) -> dict:
    res = replicate(base_config(), pilot, seed0=1001)
    s = summarize(res)
    plan = {}
    for k, eps in (("share_reserve_packets", None), ("lb_mean", None), ("wb_mean", None)):
        sd = s[k]["std"]
        plan[k] = {"sigma": sd, "p_eps_sigma": chebyshev_runs(sd, sd),
                   "p_eps_half": chebyshev_runs(sd, sd / 2)}
    return {"pilot": pilot, "summary": s, "plan": plan}


# ---------------------------------------------------------------------------
# 5. Перебір граничного значення
# ---------------------------------------------------------------------------
def threshold_sweep(levels=range(1, 26), runs: int = P_RUNS, **kw) -> list[dict]:
    rows = []
    for thr in levels:
        rs = replicate(base_config(threshold_b=thr, **kw), runs, seed0=2001)
        s = summarize(rs)
        rows.append({
            "L_thr": thr,
            "p_res": s["share_reserve_packets"]["mean"],
            "p_res_ci": s["share_reserve_packets"]["ci95"],
            "p_state": s["p_reserve"]["mean"],
            "switch_per_s": s["reserve_switches"]["mean"] / (COLLECT / 1000),
            "lb_mean": s["lb_mean"]["mean"],
            "lb_max": s["lb_max"]["max"],
            "wb_mean": s["wb_mean"]["mean"],
            "transit": s["transit_mean"]["mean"],
            "p_overflow": s["p_overflow_b"]["mean"],
            "throughput": s["throughput"]["mean"],
        })
    return rows


# ---------------------------------------------------------------------------
# 6. Дисперсійний аналіз (однофакторний, критерій Фішера)
# ---------------------------------------------------------------------------
def anova(levels=(5, 10, 15, 20), runs: int = P_RUNS,
          responses=("share_reserve_packets", "wb_mean")) -> dict:
    samples = {lv: replicate(base_config(threshold_b=lv), runs, seed0=3001) for lv in levels}
    out = {}
    for resp in responses:
        y = np.array([[getattr(r, resp) for r in samples[lv]] for lv in levels])  # q x p
        q, p = y.shape
        ybar_j = y.mean(axis=1)
        ybar = y.mean()
        ss_f = p * ((ybar_j - ybar) ** 2).sum()
        ss_r = ((y - ybar_j[:, None]) ** 2).sum()
        df_f, df_r = q - 1, q * (p - 1)
        d_f, d_r = ss_f / df_f, ss_r / df_r
        f = d_f / d_r
        f_crit = stats.f.ppf(0.95, df_f, df_r)
        out[resp] = {"levels": list(levels), "means": ybar_j.tolist(), "SS_f": ss_f,
                     "SS_r": ss_r, "df_f": df_f, "df_r": df_r, "D_f": d_f, "D_r": d_r,
                     "F": f, "F_crit": f_crit, "p_value": 1 - stats.f.cdf(f, df_f, df_r)}
    return out


# ---------------------------------------------------------------------------
# 7. Регресійний аналіз: повний факторний експеримент 2^2
# ---------------------------------------------------------------------------
def factorial(ta=(10.5, 12.0), thr=(5, 20), runs: int = P_RUNS,
              response: str = "share_reserve_packets") -> dict:
    ta0, dta = (ta[0] + ta[1]) / 2, (ta[1] - ta[0]) / 2
    th0, dth = (thr[0] + thr[1]) / 2, (thr[1] - thr[0]) / 2
    plan = [(+1, +1), (-1, +1), (+1, -1), (-1, -1)]
    rows = []
    for x1, x2 in plan:
        t_a = ta0 + x1 * dta
        l_thr = int(round(th0 + x2 * dth))
        rs = replicate(base_config(t_arrival=Unif(t_a, 5), threshold_b=l_thr), runs, seed0=4001)
        y = float(np.mean([getattr(r, response) for r in rs]))
        rows.append({"x1": x1, "x2": x2, "T_a": t_a, "L_thr": l_thr, "y": y})
    X = np.array([[1, r["x1"], r["x2"], r["x1"] * r["x2"]] for r in rows], float)
    Y = np.array([r["y"] for r in rows])
    b = X.T @ Y / len(rows)
    # перевірка в центрі плану (точка поза матрицею планування)
    rs_c = replicate(base_config(t_arrival=Unif(ta0, 5), threshold_b=int(th0)), runs, seed0=4101)
    y_c = float(np.mean([getattr(r, response) for r in rs_c]))
    # регресія на розширеній сітці для індексу кореляції
    grid = []
    for t_a in np.linspace(ta[0], ta[1], 4):
        for l_thr in (5, 10, 15, 20):
            rs = replicate(base_config(t_arrival=Unif(float(t_a), 5), threshold_b=l_thr),
                           runs, seed0=4201)
            grid.append((float(t_a), l_thr, float(np.mean([getattr(r, response) for r in rs]))))
    g = np.array(grid)
    x1g = (g[:, 0] - ta0) / dta
    x2g = (g[:, 1] - th0) / dth
    y_hat = b[0] + b[1] * x1g + b[2] * x2g + b[3] * x1g * x2g
    ss_res = ((g[:, 2] - y_hat) ** 2).sum()
    ss_tot = ((g[:, 2] - g[:, 2].mean()) ** 2).sum()
    r_index = math.sqrt(max(0.0, 1 - ss_res / ss_tot))
    return {"rows": rows, "b": b.tolist(), "ta0": ta0, "dta": dta, "th0": th0, "dth": dth,
            "center": {"T_a": ta0, "L_thr": int(th0), "y": y_c,
                       "y_hat": float(b[0])}, "grid": grid, "R": r_index}


# ---------------------------------------------------------------------------
# 8. Стійкість висновків до мінливості потоку та пропозиції
# ---------------------------------------------------------------------------
STRESS = {"t_arrival": Exp(10), "t_ab1": Exp(20), "t_ab2": Exp(20)}

PROPOSALS = [
    ("Базова система (L_thr = 20)", {}),
    ("L_thr = 15", {"threshold_b": 15}),
    ("L_thr = 10", {"threshold_b": 10}),
    ("L_thr = 5", {"threshold_b": 5}),
    ("L_thr = 3", {"threshold_b": 3}),
]


def proposals(runs: int = P_RUNS) -> list[dict]:
    rows = []
    for name, kw in PROPOSALS:
        s = summarize(replicate(base_config(**kw), runs, seed0=5001))
        rows.append({"variant": name,
                     "p_res": s["share_reserve_packets"]["mean"],
                     "switch_per_s": s["reserve_switches"]["mean"] / (COLLECT / 1000),
                     "mean_period": s["mean_reserve_period"]["mean"],
                     "u_reserve": s["u_reserve"]["mean"],
                     "lb_mean": s["lb_mean"]["mean"], "lb_max": s["lb_max"]["max"],
                     "wb_mean": s["wb_mean"]["mean"], "transit": s["transit_mean"]["mean"],
                     "p_overflow": s["p_overflow_b"]["mean"],
                     "throughput": s["throughput"]["mean"]})
    return rows
