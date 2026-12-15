"""Збір статистики з урахуванням нерівних інтервалів між подіями."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class TimeWeighted:
    """Середнє за часом значення величини x(t): sum(x_i * dt_i) / sum(dt_i)."""

    area: float = 0.0
    area_sq: float = 0.0
    duration: float = 0.0
    max_value: float = 0.0
    min_value: float = float("inf")

    def add(self, value: float, dt: float) -> None:
        if dt <= 0:
            return
        self.area += value * dt
        self.area_sq += value * value * dt
        self.duration += dt
        if value > self.max_value:
            self.max_value = value
        if value < self.min_value:
            self.min_value = value

    @property
    def mean(self) -> float:
        return self.area / self.duration if self.duration > 0 else 0.0

    @property
    def std(self) -> float:
        if self.duration <= 0:
            return 0.0
        var = self.area_sq / self.duration - self.mean ** 2
        return max(var, 0.0) ** 0.5


@dataclass
class Tally:
    """Статистика по окремих спостереженнях (час очікування, час доставки)."""

    n: int = 0
    total: float = 0.0
    total_sq: float = 0.0
    max_value: float = 0.0

    def add(self, x: float) -> None:
        self.n += 1
        self.total += x
        self.total_sq += x * x
        if x > self.max_value:
            self.max_value = x

    @property
    def mean(self) -> float:
        return self.total / self.n if self.n else 0.0

    @property
    def std(self) -> float:
        if self.n < 2:
            return 0.0
        var = (self.total_sq - self.n * self.mean ** 2) / (self.n - 1)
        return max(var, 0.0) ** 0.5
