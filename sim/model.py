
from __future__ import annotations

import math
import random
from dataclasses import dataclass, field, asdict
from typing import Optional

from .distributions import Const, Distribution, Unif
from .elements import INF, Channel, Generator, NodeA, NodeB, Packet
from .statistics import Histogram, Tally, TimeWeighted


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
    threshold_off: Optional[int] = None   # поріг вимкнення резерву (гістерезис)
    reserve_enabled: bool = True
    t_mod: float = 100_000.0     # час моделювання, мс
    warmup: float = 0.0          # тривалість перехідного періоду, мс
    seed: Optional[int] = None
    trace: bool = False          # протокол подій для верифікації
    sample_every: float = 0.0    # крок фіксації ковзних середніх (0 - не потрібно)

    def describe(self) -> dict:
        d = asdict(self)
        for key in ("t_arrival", "t_ab1", "t_ab2", "t_bc1", "t_bc2", "t_reserve"):
            d[key] = repr(getattr(self, key))
        return d


@dataclass
class Results:
    """Вихідні змінні одного прогону моделі."""

    p_reserve: float              # імовірність (частка часу) роботи резервної апаратури
    share_reserve_packets: float  # частка пакетів, переданих по BC з резервом
    reserve_switches: int         # кількість підключень резервної апаратури
    mean_reserve_period: float    # середня тривалість одного підключення, мс
    lb_mean: float                # середня за часом довжина черги в B
    lb_std: float
    lb_max: int
    lb1_mean: float
    lb2_mean: float
    wb_mean: float                # середній час очікування в черзі B, мс
    wb_max: float
    p_queue_b: float              # імовірність того, що пакет чекає в B
    p_overflow_b: float           # імовірність втрати пакета через переповнення B
    lost_b: int
    la_mean: float
    la_max: int
    wa_mean: float
    p_loss_a: float
    lost_a: int
    arrived: int
    delivered: int
    throughput: float             # пакетів / мс
    transit_mean: float           # середній час доставки A -> C, мс
    u_ab1: float
    u_ab2: float
    u_bc1: float
    u_bc2: float
    u_reserve: float              # частка часу роботи ліній BC у режимі резерву
    lb_distribution: dict = field(default_factory=dict)
    series: list = field(default_factory=list)
    trace: list = field(default_factory=list)


class Model:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.rng = random.Random(cfg.seed)
        threshold = cfg.threshold_b if cfg.reserve_enabled else 10 ** 9

        self.generator = Generator(cfg.t_arrival, self.rng)
        self.ab = [Channel("AB1", 0, cfg.t_ab1, self.rng),
                   Channel("AB2", 1, cfg.t_ab2, self.rng)]
        self.bc = [Channel("BC1", 0, cfg.t_bc1, self.rng, cfg.t_reserve),
                   Channel("BC2", 1, cfg.t_bc2, self.rng, cfg.t_reserve)]
        self.node_a = NodeA(cfg.capacity_a, self.ab, self.rng)
        self.node_b = NodeB(cfg.capacity_b, threshold, self.bc, self._reserve_changed,
                            cfg.threshold_off if cfg.reserve_enabled else None)

        self.t = 0.0
        # статистика
        self.st_la = TimeWeighted()
        self.st_lb = TimeWeighted()
        self.st_lb1 = TimeWeighted()
        self.st_lb2 = TimeWeighted()
        self.st_res = TimeWeighted()
        self.hist_lb = Histogram()
        self.wait_a = Tally()
        self.wait_b = Tally()
        self.transit = Tally()
        self.waited_b = 0
        self.delivered = 0
        self.delivered_reserve = 0
        self.switches = 0
        self.series: list[tuple] = []
        self.trace: list[dict] = []
        self._next_sample = cfg.sample_every if cfg.sample_every > 0 else INF
        # нескінченні (від t = 0) накопичувачі для ковзних середніх
        self._run_res = 0.0
        self._run_lb = 0.0
        self._run_la = 0.0
        self._run_arr = 0
        self._run_lost_a = 0
        self._run_lost_b = 0
        self._run_deliv = 0
        self._run_deliv_res = 0

    # ------------------------------------------------------------------
    def _collecting(self, t: float) -> bool:
        return t >= self.cfg.warmup

    def _reserve_changed(self, on: bool, t: float) -> None:
        if on and self._collecting(t):
            self.switches += 1
        if self.cfg.trace:
            self._log(t, "резерв " + ("ПІДКЛЮЧЕНО" if on else "вимкнено"))

    def _log(self, t: float, event: str) -> None:
        self.trace.append({
            "t": round(t, 3), "event": event,
            "LA": self.node_a.length,
            "KAB1": self.ab[0].state, "KAB2": self.ab[1].state,
            "LB1": len(self.node_b.queues[0]), "LB2": len(self.node_b.queues[1]),
            "LB": self.node_b.length,
            "KBC1": self.bc[0].state, "KBC2": self.bc[1].state,
            "R": int(self.node_b.reserve),
            "t0": round(self.generator.tnext, 3),
            "tAB1": _r(self.ab[0].tnext), "tAB2": _r(self.ab[1].tnext),
            "tBC1": _r(self.bc[0].tnext), "tBC2": _r(self.bc[1].tnext),
        })

    # ------------------------------------------------------------------
    def _update_statistics(self, t_from: float, t_to: float) -> None:
        """Збір статистики на інтервалі [t_from, t_to) між подіями."""
        la, lb = self.node_a.length, self.node_b.length
        res = 1.0 if self.node_b.reserve else 0.0
        dt_all = t_to - t_from
        self._run_res += res * dt_all
        self._run_lb += lb * dt_all
        self._run_la += la * dt_all

        start = max(t_from, self.cfg.warmup)
        dt = t_to - start
        if dt > 0:
            self.st_la.add(la, dt)
            self.st_lb.add(lb, dt)
            self.st_lb1.add(len(self.node_b.queues[0]), dt)
            self.st_lb2.add(len(self.node_b.queues[1]), dt)
            self.st_res.add(res, dt)
            self.hist_lb.add(lb, dt)
            for ch in self.ab + self.bc:
                if ch.state == 1:
                    ch.busy_time += dt
                    if ch.in_reserve:
                        ch.reserve_busy_time += dt

        while self._next_sample <= t_to:
            ts = self._next_sample
            # значення на момент ts (стан сталий на всьому інтервалі)
            rem = t_to - ts
            run_res = self._run_res - res * rem
            run_lb = self._run_lb - lb * rem
            run_la = self._run_la - la * rem
            arr = max(self._run_arr, 1)
            self.series.append((ts, run_res / ts, run_lb / ts, run_la / ts,
                                self._run_lost_a / arr, self._run_lost_b / arr,
                                self._run_deliv_res / max(self._run_deliv, 1)))
            self._next_sample += self.cfg.sample_every

    # ------------------------------------------------------------------
    def _state_transformation(self, t: float) -> None:
        """Зміна стану моделі E(S, t). Пріоритет: завершення передачі в B,
        завершення передачі в A, надходження пакета ззовні."""
        count = self._collecting(t)
        for ch in self.bc:
            if ch.tnext == t:
                packet, taken = self.node_b.end_service(ch, t)
                self._run_deliv += 1
                self._run_deliv_res += packet.reserve
                if count:
                    self.delivered += 1
                    if packet.reserve:
                        self.delivered_reserve += 1
                    self.transit.add(t - packet.t_created)
                if taken is not None and count:
                    self.wait_b.add(t - taken.t_queue_b)
                    self.waited_b += 1
                if self.cfg.trace:
                    self._log(t, f"кінець передачі {ch.name} (пакет {packet.pid})")
        for ch in self.ab:
            if ch.tnext == t:
                q_before = self.node_a.length
                packet = self.node_a.end_service(ch, t)
                if self.node_a.length < q_before and count:
                    self.wait_a.add(t - ch.packet.t_queue_a)
                status = self.node_b.arrive(packet, t, count)
                if count and status == "direct":
                    self.wait_b.add(0.0)
                if status == "lost":
                    self._run_lost_b += 1
                if self.cfg.trace:
                    note = ", ПЕРЕПОВНЕННЯ B (втрата)" if status == "lost" else ""
                    self._log(t, f"кінець передачі {ch.name} (пакет {packet.pid}){note}")
        if self.generator.tnext == t:
            packet = self.generator.fire(t)
            self._run_arr += 1
            status = self.node_a.arrive(packet, t, count)
            if count and status == "direct":
                self.wait_a.add(0.0)
            if status == "lost":
                self._run_lost_a += 1
            if self.cfg.trace:
                note = {"direct": f" -> {self.ab[packet.line].name}",
                        "queued": " -> накопичувач A", "lost": ", ВІДМОВА в A"}[status]
                self._log(t, f"надходження пакета {packet.pid}{note}")

    # ------------------------------------------------------------------
    def run(self) -> Results:
        cfg = self.cfg
        if cfg.trace:
            self._log(0.0, "початковий стан")
        while True:
            t_next = min(self.generator.tnext, *(c.tnext for c in self.ab),
                         *(c.tnext for c in self.bc))
            if t_next > cfg.t_mod:
                self._update_statistics(self.t, cfg.t_mod)
                self.t = cfg.t_mod
                break
            self._update_statistics(self.t, t_next)
            self.t = t_next
            self._state_transformation(t_next)
        return self._results()

    def _results(self) -> Results:
        cfg = self.cfg
        horizon = cfg.t_mod - cfg.warmup
        arrived = self.node_a.arrived
        entered_b = self.node_b.arrived
        p_res = self.st_res.mean
        return Results(
            p_reserve=p_res,
            share_reserve_packets=self.delivered_reserve / self.delivered if self.delivered else 0.0,
            reserve_switches=self.switches,
            mean_reserve_period=(p_res * horizon / self.switches) if self.switches else 0.0,
            lb_mean=self.st_lb.mean, lb_std=self.st_lb.std, lb_max=int(self.st_lb.max_value),
            lb1_mean=self.st_lb1.mean, lb2_mean=self.st_lb2.mean,
            wb_mean=self.wait_b.mean, wb_max=self.wait_b.max_value,
            p_queue_b=self.waited_b / self.wait_b.n if self.wait_b.n else 0.0,
            p_overflow_b=self.node_b.lost / entered_b if entered_b else 0.0,
            lost_b=self.node_b.lost,
            la_mean=self.st_la.mean, la_max=int(self.st_la.max_value),
            wa_mean=self.wait_a.mean,
            p_loss_a=self.node_a.lost / arrived if arrived else 0.0,
            lost_a=self.node_a.lost, arrived=arrived, delivered=self.delivered,
            throughput=self.delivered / horizon if horizon > 0 else 0.0,
            transit_mean=self.transit.mean,
            u_ab1=self.ab[0].busy_time / horizon, u_ab2=self.ab[1].busy_time / horizon,
            u_bc1=self.bc[0].busy_time / horizon, u_bc2=self.bc[1].busy_time / horizon,
            u_reserve=(self.bc[0].reserve_busy_time + self.bc[1].reserve_busy_time) / (2 * horizon),
            lb_distribution=self.hist_lb.probabilities(),
            series=self.series, trace=self.trace,
        )


def _r(x: float):
    return "∞" if x == INF else round(x, 3)


def simulate(cfg: Config) -> Results:
    return Model(cfg).run()
