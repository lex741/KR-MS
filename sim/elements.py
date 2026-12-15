"""Універсальні елементи мережі масового обслуговування (табл. 3.1, 3.5 посібника).

Мережа конструюється з генераторів надходження запитів (Create) та систем
масового обслуговування (Process), з'єднаних маршрутами (Router). Жоден клас
не містить логіки конкретної системи: особливості задачі задаються під час
конструювання мережі параметрами елементів.
"""
from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Optional

from .distributions import Distribution
from .statistics import Tally, TimeWeighted

INF = math.inf


@dataclass
class Request:
    """Запит (заявка) мережі масового обслуговування."""

    rid: int
    t_create: float
    t_queue: float = 0.0
    tags: dict = field(default_factory=dict)


class StateDependentDelay:
    """Часова затримка, закон розподілу якої визначається логічною умовою
    на стан мережі: якщо condition() істинна - if_true, інакше - if_false."""

    def __init__(self, condition: Callable[[], bool], if_true: Distribution,
                 if_false: Distribution):
        self.condition = condition
        self.if_true = if_true
        self.if_false = if_false

    def sample(self, rng: random.Random) -> tuple[float, bool]:
        case = bool(self.condition())
        dist = self.if_true if case else self.if_false
        return dist.sample(rng), case


class QueueGroup:
    """Обмеження на сумарну довжину кількох черг (спільна ємність)."""

    def __init__(self, name: str, max_total: int):
        self.name = name
        self.max_total = max_total
        self.members: list[Process] = []

    @property
    def length(self) -> int:
        return sum(p.queue_length for p in self.members)

    def has_space(self) -> bool:
        return self.length < self.max_total


@dataclass
class Route:
    """Дуга мережі: цільова СМО, ймовірність та умова вибору маршруту."""

    target: "Process"
    probability: float = 1.0
    condition: Optional[Callable[[Request], bool]] = None


class Router:
    """Розгалуження маршруту: серед дуг, умова яких виконується, обирається
    одна з урахуванням ймовірностей."""

    def __init__(self, routes: list[Route], rng: random.Random):
        self.routes = routes
        self.rng = rng

    def choose(self, req: Request) -> "Process":
        cands = [r for r in self.routes if r.condition is None or r.condition(req)]
        if not cands:
            raise RuntimeError("немає маршруту для запиту")
        if len(cands) == 1:
            return cands[0].target
        total = sum(r.probability for r in cands)
        x = self.rng.random() * total
        for r in cands:
            x -= r.probability
            if x < 0:
                return r.target
        return cands[-1].target


class Element:
    def __init__(self, name: str):
        self.name = name
        self.router: Optional[Router] = None

    @property
    def tnext(self) -> float:
        raise NotImplementedError


class Create(Element):
    """Надходження запитів ззовні: стан - момент наступного надходження t0."""

    def __init__(self, name: str, delay: Distribution, rng: random.Random, t_first: float = 0.0):
        super().__init__(name)
        self.delay = delay
        self.rng = rng
        self.t0 = t_first
        self.created = 0

    @property
    def tnext(self) -> float:
        return self.t0

    def out_act(self, t: float, collect: bool) -> Request:
        req = Request(self.created, t)
        self.created += 1
        self.t0 = t + self.delay.sample(self.rng)
        return req


class Channel:
    """Канал (пристрій) обслуговування: стан K та момент завершення t."""

    def __init__(self, index: int, delay, rng: random.Random, tag=None):
        self.index = index
        self.delay = delay
        self.rng = rng
        self.tag = tag
        self.state = 0
        self.t_end = INF
        self.request: Optional[Request] = None
        self.case = False
        self.busy_time = 0.0
        self.busy_true_time = 0.0
        self.started = 0
        self.started_true = 0

    @property
    def free(self) -> bool:
        return self.state == 0

    def occupy(self, req: Request, t: float, collect: bool) -> None:
        if isinstance(self.delay, StateDependentDelay):
            value, case = self.delay.sample(self.rng)
        else:
            value, case = self.delay.sample(self.rng), False
        self.state = 1
        self.request = req
        self.case = case
        self.t_end = t + value
        if self.tag is not None:
            req.tags["channel"] = self.tag
        req.tags["case"] = case
        if collect:
            self.started += 1
            self.started_true += case

    def release(self) -> Request:
        req = self.request
        self.state = 0
        self.request = None
        self.t_end = INF
        return req


class Process(Element):
    """Система масового обслуговування: черга (FIFO) з обмеженням max_queue
    та n каналів обслуговування (затримка може бути своєю для кожного каналу)."""

    def __init__(self, name: str, delays: list, rng: random.Random, max_queue: int = 10 ** 9,
                 group: Optional[QueueGroup] = None, channel_tags: Optional[list] = None,
                 random_free_channel: bool = False):
        super().__init__(name)
        tags = channel_tags or [None] * len(delays)
        self.channels = [Channel(i, d, rng, tags[i]) for i, d in enumerate(delays)]
        self.rng = rng
        self.max_queue = max_queue
        self.queue: deque[Request] = deque()
        self.group = group
        if group is not None:
            group.members.append(self)
        self.random_free_channel = random_free_channel
        self.n_input = 0
        self.n_failure = 0
        self.n_processed = 0
        self.st_queue = TimeWeighted()
        self.wait = Tally()
        self.observed_queue: list[int] = []

    @property
    def queue_length(self) -> int:
        return len(self.queue)

    @property
    def tnext(self) -> float:
        return min(ch.t_end for ch in self.channels)

    def _can_queue(self) -> bool:
        if len(self.queue) >= self.max_queue:
            return False
        return self.group is None or self.group.has_space()

    def in_act(self, req: Request, t: float, collect: bool) -> str:
        """Подія «надходження запиту в СМО»."""
        if collect:
            self.n_input += 1
        free = [ch for ch in self.channels if ch.free]
        if free:
            ch = self.rng.choice(free) if (self.random_free_channel and len(free) > 1) else free[0]
            ch.occupy(req, t, collect)
            if collect:
                self.wait.add(0.0)
            return "served"
        if self._can_queue():
            req.t_queue = t
            self.queue.append(req)
            return "queued"
        if collect:
            self.n_failure += 1
        return "failure"

    def out_act(self, ch: Channel, t: float, collect: bool) -> Request:
        """Подія «завершення обробки в каналі ch»: звільнити канал, взяти
        наступний запит з черги, повернути оброблений запит для передачі далі."""
        req = ch.release()
        if collect:
            self.n_processed += 1
        if self.queue:
            nxt = self.queue.popleft()
            ch.occupy(nxt, t, collect)
            if collect:
                self.wait.add(t - nxt.t_queue)
        return req
