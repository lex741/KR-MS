"""Універсальний алгоритм імітації мережі масового обслуговування
(алгоритми 3.1 та 3.2 посібника): просування часу до найближчої події,
уніфікована зміна стану генераторів і СМО."""
from __future__ import annotations

from typing import Callable, Optional

from .elements import INF, Create, Process, Request
from .statistics import Tally, TimeWeighted


class Monitor:
    """Спостереження за логічною умовою на стан мережі (тільки статистика)."""

    def __init__(self, name: str, condition: Callable[[], bool]):
        self.name = name
        self.condition = condition
        self.st = TimeWeighted()
        self.switches = 0
        self.value = False

    def check(self, collect: bool) -> None:
        v = bool(self.condition())
        if v and not self.value and collect:
            self.switches += 1
        self.value = v


class Model:
    def __init__(self, creates: list[Create], processes: list[Process], t_mod: float,
                 warmup: float = 0.0, monitors: Optional[list[Monitor]] = None,
                 group_stats: Optional[list] = None, trace: bool = False,
                 sample_every: float = 0.0, series_fn: Optional[Callable[[], tuple]] = None):
        self.creates = creates
        self.processes = processes
        self.t_mod = t_mod
        self.warmup = warmup
        self.monitors = monitors or []
        self.groups = group_stats or []
        self.t = 0.0
        self.trace_on = trace
        self.trace: list[dict] = []
        self.transit = Tally()
        self.sample_every = sample_every
        self.series_fn = series_fn
        self.series: list[tuple] = []
        self._next_sample = sample_every if sample_every > 0 else INF

    def collecting(self, t: float) -> bool:
        return t >= self.warmup

    # ------------------------------------------------------------------
    def simulate(self) -> None:
        if self.trace_on:
            self._log("початковий стан")
        while True:
            t_next = min([c.tnext for c in self.creates] + [p.tnext for p in self.processes])
            if t_next > self.t_mod:
                self.update_statistics(self.t, self.t_mod)
                self.t = self.t_mod
                break
            self.update_statistics(self.t, t_next)
            self.t = t_next
            self.state_transformation(t_next)

    # ------------------------------------------------------------------
    def state_transformation(self, t: float) -> None:
        """E(S, t): спочатку завершення обробки в каналах СМО (у порядку
        списку processes), потім надходження запитів ззовні."""
        collect = self.collecting(t)
        for p in self.processes:
            for ch in p.channels:
                if ch.t_end == t:
                    req = p.out_act(ch, t, collect)
                    self._route(p, req, t, collect)
                    if self.trace_on:
                        self._log(f"кінець обробки {p.name}.{ch.index + 1} (запит {req.rid})")
        for c in self.creates:
            if c.t0 == t:
                req = c.out_act(t, collect)
                self._route(c, req, t, collect)
                if self.trace_on:
                    self._log(f"надходження запиту {req.rid} ({c.name})")
        for m in self.monitors:
            m.check(collect)

    def _route(self, src, req: Request, t: float, collect: bool) -> None:
        if src.router is None:
            if collect:
                self.transit.add(t - req.t_create)
            req.tags["exit"] = t
            return
        target = src.router.choose(req)
        for g in self.groups:
            if target in g.group.members:
                g.observe(collect)
        status = target.in_act(req, t, collect)
        req.tags["last_status"] = status

    # ------------------------------------------------------------------
    def update_statistics(self, t_from: float, t_to: float) -> None:
        start = max(t_from, self.warmup)
        dt = t_to - start
        if dt > 0:
            for p in self.processes:
                p.st_queue.add(p.queue_length, dt)
                for ch in p.channels:
                    if ch.state == 1:
                        ch.busy_time += dt
                        if ch.case:
                            ch.busy_true_time += dt
            for m in self.monitors:
                m.st.add(1.0 if m.value else 0.0, dt)
            for g in self.groups:
                g.update(dt)
        if self.series_fn is not None:
            while self._next_sample <= t_to:
                self.series_fn(self, self._next_sample, t_from, t_to)
                self._next_sample += self.sample_every

    # ------------------------------------------------------------------
    def _log(self, event: str) -> None:
        row = {"t": round(self.t, 3), "event": event}
        for c in self.creates:
            row[f"t0[{c.name}]"] = _r(c.t0)
        for p in self.processes:
            row[f"L[{p.name}]"] = p.queue_length
            for ch in p.channels:
                row[f"K[{p.name}.{ch.index + 1}]"] = ch.state
                row[f"t[{p.name}.{ch.index + 1}]"] = _r(ch.t_end)
        self.trace.append(row)


class GroupStats:
    """Статистика сумарної довжини черг групи (спільного накопичувача)."""

    def __init__(self, group):
        self.group = group
        self.st = TimeWeighted()
        self.time_at: dict[int, float] = {}
        self.min_value = 10 ** 9
        self.observed: list[int] = []

    def update(self, dt: float) -> None:
        L = self.group.length
        self.st.add(L, dt)
        self.time_at[L] = self.time_at.get(L, 0.0) + dt
        if L < self.min_value:
            self.min_value = L

    def observe(self, collect: bool) -> None:
        """Довжина черги, яку застає запит у момент надходження."""
        if collect:
            self.observed.append(self.group.length)


def _r(x: float):
    return "∞" if x == INF else round(x, 3)
