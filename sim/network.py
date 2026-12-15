"""Конструювання мережі масового обслуговування системи передачі даних
A -> B -> C (завдання B3) з універсальних елементів та обчислення вихідних
характеристик."""
from __future__ import annotations

import random
from dataclasses import asdict, dataclass, field
from typing import Optional

from .distributions import Const, Distribution, Unif
from .elements import Create, Process, QueueGroup, Route, Router, StateDependentDelay
from .model import GroupStats, Model, Monitor


@dataclass
class Config:
    """Вхідні змінні та параметри моделі (одиниця часу - 1 мс)."""

    t_arrival: Distribution = field(default_factory=lambda: Unif(10, 5))
    t_ab1: Distribution = field(default_factory=lambda: Const(20))
    t_ab2: Distribution = field(default_factory=lambda: Unif(20, 5))
    t_bc1: Distribution = field(default_factory=lambda: Unif(25, 3))
    t_bc2: Distribution = field(default_factory=lambda: Const(25))
    t_reserve: Distribution = field(default_factory=lambda: Const(15))
    capacity_a: int = 20
    capacity_b: int = 25
    threshold_b: int = 20
    reserve_enabled: bool = True
    t_mod: float = 100_000.0
    warmup: float = 0.0
    seed: Optional[int] = None
    trace: bool = False
    sample_every: float = 0.0

    def describe(self) -> dict:
        d = asdict(self)
        for key in ("t_arrival", "t_ab1", "t_ab2", "t_bc1", "t_bc2", "t_reserve"):
            d[key] = repr(getattr(self, key))
        return d


@dataclass
class Results:
    share_reserve_packets: float
    p_reserve: float
    reserve_switches: int
    mean_reserve_period: float
    u_reserve: float
    lb_mean: float
    lb_std: float
    lb_min: int
    lb_max: int
    lb1_mean: float
    lb2_mean: float
    wb_mean: float
    wb_max: float
    p_overflow_b: float
    lost_b: int
    la_mean: float
    la_max: int
    wa_mean: float
    p_loss_a: float
    lost_a: int
    arrived: int
    delivered: int
    throughput: float
    transit_mean: float
    u_ab1: float
    u_ab2: float
    u_bc1: float
    u_bc2: float
    lb_time_distribution: dict = field(default_factory=dict)
    lb_observed: list = field(default_factory=list)
    series: list = field(default_factory=list)
    trace: list = field(default_factory=list)


def build(cfg: Config):
    """Конструювання мережі: генератор, СМО «A», СМО «BC1», СМО «BC2»."""
    rng = random.Random(cfg.seed)
    group_b = QueueGroup("B", cfg.capacity_b)
    thr = cfg.threshold_b if cfg.reserve_enabled else 10 ** 9

    def reserve_condition() -> bool:
        return group_b.length >= thr

    bc1 = Process("BC1", [StateDependentDelay(reserve_condition, cfg.t_reserve, cfg.t_bc1)], rng,
                  group=group_b)
    bc2 = Process("BC2", [StateDependentDelay(reserve_condition, cfg.t_reserve, cfg.t_bc2)], rng,
                  group=group_b)
    a = Process("A", [cfg.t_ab1, cfg.t_ab2], rng, max_queue=cfg.capacity_a,
                channel_tags=[1, 2], random_free_channel=True)
    a.router = Router([Route(bc1, condition=lambda r: r.tags["channel"] == 1),
                       Route(bc2, condition=lambda r: r.tags["channel"] == 2)], rng)
    gen = Create("Генератор", cfg.t_arrival, rng)
    gen.router = Router([Route(a)], rng)
    return gen, a, bc1, bc2, group_b, reserve_condition


def simulate(cfg: Config) -> Results:
    gen, a, bc1, bc2, group_b, cond = build(cfg)
    gstats = GroupStats(group_b)
    monitor = Monitor("L_B >= L_thr", cond)
    run = {"lb": 0.0, "res": 0.0}

    def series_fn(model: Model, ts: float, t_from: float, t_to: float) -> None:
        st = gstats.st
        rem = t_to - ts
        L = group_b.length
        lb = (st.area - L * rem) / max(st.duration - rem, 1e-9)
        started = bc1.channels[0].started + bc2.channels[0].started
        started_true = bc1.channels[0].started_true + bc2.channels[0].started_true
        model.series.append((ts, lb, started_true / max(started, 1), a.st_queue.mean))

    model = Model([gen], [bc1, bc2, a], cfg.t_mod, cfg.warmup, monitors=[monitor],
                  group_stats=[gstats], trace=cfg.trace, sample_every=cfg.sample_every,
                  series_fn=series_fn if cfg.sample_every > 0 else None)
    model.simulate()

    horizon = cfg.t_mod - cfg.warmup
    bcs = [bc1.channels[0], bc2.channels[0]]
    started = sum(c.started for c in bcs)
    started_true = sum(c.started_true for c in bcs)
    wb_n = bc1.wait.n + bc2.wait.n
    total_time = sum(gstats.time_at.values()) or 1.0
    p_state = monitor.st.mean
    arrived_b = bc1.n_input + bc2.n_input
    lost_b = bc1.n_failure + bc2.n_failure
    delivered = bc1.n_processed + bc2.n_processed
    return Results(
        share_reserve_packets=started_true / started if started else 0.0,
        p_reserve=p_state,
        reserve_switches=monitor.switches,
        mean_reserve_period=(p_state * horizon / monitor.switches) if monitor.switches else 0.0,
        u_reserve=sum(c.busy_true_time for c in bcs) / (2 * horizon),
        lb_mean=gstats.st.mean, lb_std=gstats.st.std,
        lb_min=int(gstats.min_value) if gstats.min_value < 10 ** 9 else 0,
        lb_max=int(gstats.st.max_value),
        lb1_mean=bc1.st_queue.mean, lb2_mean=bc2.st_queue.mean,
        wb_mean=(bc1.wait.total + bc2.wait.total) / wb_n if wb_n else 0.0,
        wb_max=max(bc1.wait.max_value, bc2.wait.max_value),
        p_overflow_b=lost_b / arrived_b if arrived_b else 0.0,
        lost_b=lost_b,
        la_mean=a.st_queue.mean, la_max=int(a.st_queue.max_value), wa_mean=a.wait.mean,
        p_loss_a=a.n_failure / a.n_input if a.n_input else 0.0,
        lost_a=a.n_failure, arrived=a.n_input, delivered=delivered,
        throughput=delivered / horizon if horizon > 0 else 0.0,
        transit_mean=model.transit.mean,
        u_ab1=a.channels[0].busy_time / horizon, u_ab2=a.channels[1].busy_time / horizon,
        u_bc1=bcs[0].busy_time / horizon, u_bc2=bcs[1].busy_time / horizon,
        lb_time_distribution={k: v / total_time for k, v in sorted(gstats.time_at.items())},
        lb_observed=gstats.observed,
        series=model.series, trace=model.trace,
    )
