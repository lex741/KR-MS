
from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass
from typing import Callable, Optional

from .distributions import Distribution

INF = math.inf


@dataclass
class Packet:
    pid: int
    t_created: float
    line: int = -1          # 0 - маршрут AB1-BC1, 1 - маршрут AB2-BC2
    t_queue_a: float = 0.0  # момент постановки в накопичувач A
    t_queue_b: float = 0.0  # момент постановки в накопичувач B
    reserve: bool = False   # чи передавався по BC у режимі резервної апаратури


class Generator:
    """Надходження пакетів ззовні у пункт A: t = unif(10, 5) мс."""

    def __init__(self, delay: Distribution, rng: random.Random):
        self.delay = delay
        self.rng = rng
        self.tnext = 0.0      # перший пакет надходить у момент t = 0
        self.next_id = 0

    def fire(self, t: float) -> Packet:
        packet = Packet(self.next_id, t)
        self.next_id += 1
        self.tnext = t + self.delay.sample(self.rng)
        return packet


class Channel:
    """Пристрій обслуговування (лінія зв'язку) з однією заявкою в обробці."""

    def __init__(self, name: str, index: int, delay: Distribution,
                 rng: random.Random, reserve_delay: Optional[Distribution] = None):
        self.name = name
        self.index = index
        self.delay = delay
        self.reserve_delay = reserve_delay
        self.rng = rng
        self.state = 0          # K_j,r
        self.tnext = INF        # t_j,r
        self.packet: Optional[Packet] = None
        self.started = 0.0
        self.busy_time = 0.0    # накопичується лише в період збору статистики
        self.reserve_busy_time = 0.0  # з них - передача в режимі резерву
        self.in_reserve = False
        self.served = 0

    @property
    def free(self) -> bool:
        return self.state == 0

    def start(self, packet: Packet, t: float, reserve: bool = False) -> float:
        dist = self.reserve_delay if (reserve and self.reserve_delay) else self.delay
        service = dist.sample(self.rng)
        self.in_reserve = bool(reserve and self.reserve_delay)
        self.state = 1
        self.packet = packet
        self.started = t
        self.tnext = t + service
        return service

    def finish(self) -> Packet:
        packet = self.packet
        self.state = 0
        self.packet = None
        self.tnext = INF
        self.in_reserve = False
        self.served += 1
        return packet


class NodeA:


    def __init__(self, capacity: int, channels: list[Channel], rng: random.Random):
        self.capacity = capacity
        self.channels = channels
        self.rng = rng
        self.queue: deque[Packet] = deque()
        self.lost = 0
        self.arrived = 0

    @property
    def length(self) -> int:
        return len(self.queue)

    def arrive(self, packet: Packet, t: float, count: bool) -> str:
        """Повертає 'direct' (одразу на лінію), 'queued' або 'lost'."""
        if count:
            self.arrived += 1
        free = [ch for ch in self.channels if ch.free]
        if free:
            ch = free[0] if len(free) == 1 else self.rng.choice(free)
            packet.line = ch.index
            ch.start(packet, t)
            return "direct"
        if len(self.queue) < self.capacity:
            packet.t_queue_a = t
            self.queue.append(packet)
            return "queued"
        if count:
            self.lost += 1
        return "lost"

    def end_service(self, ch: Channel, t: float) -> Packet:
        packet = ch.finish()
        if self.queue:
            nxt = self.queue.popleft()
            nxt.line = ch.index
            ch.start(nxt, t)
        return packet


class NodeB:


    def __init__(self, capacity: int, threshold: int, channels: list[Channel],
                 on_reserve_change: Callable[[bool, float], None],
                 threshold_off: Optional[int] = None):
        self.capacity = capacity
        self.threshold = threshold
        # резерв вимикається, коли L_B <= threshold_off (за замовчуванням -
        # одразу після того, як черга стала меншою за граничне значення)
        self.threshold_off = threshold - 1 if threshold_off is None else threshold_off
        self.channels = channels
        self.queues: list[deque[Packet]] = [deque(), deque()]
        self.lost = 0
        self.arrived = 0
        self.reserve = False
        self._on_reserve_change = on_reserve_change

    @property
    def length(self) -> int:
        return len(self.queues[0]) + len(self.queues[1])

    def _update_reserve(self, t: float) -> None:
        if not self.reserve and self.length >= self.threshold:
            new_state = True
        elif self.reserve and self.length <= self.threshold_off:
            new_state = False
        else:
            return
        if new_state != self.reserve:
            self.reserve = new_state
            self._on_reserve_change(new_state, t)

    def arrive(self, packet: Packet, t: float, count: bool) -> str:
        """Повертає 'direct', 'queued' або 'lost' (переповнення накопичувача)."""
        if count:
            self.arrived += 1
        k = packet.line
        ch = self.channels[k]
        if ch.free and not self.queues[k]:
            packet.t_queue_b = t
            packet.reserve = self.reserve
            ch.start(packet, t, reserve=self.reserve)
            return "direct"
        if self.length < self.capacity:
            packet.t_queue_b = t
            self.queues[k].append(packet)
            self._update_reserve(t)
            return "queued"
        if count:
            self.lost += 1
        return "lost"

    def end_service(self, ch: Channel, t: float) -> tuple[Packet, Optional[Packet]]:
        """Завершення передачі по BC_k. Повертає (доставлений, взятий з черги)."""
        packet = ch.finish()
        q = self.queues[ch.index]
        taken = None
        if q:
            # режим передачі визначається станом резерву на момент початку
            # передачі (до вилучення пакета з накопичувача)
            reserve_now = self.reserve
            taken = q.popleft()
            taken.reserve = reserve_now
            ch.start(taken, t, reserve=reserve_now)
            self._update_reserve(t)
        return packet, taken
