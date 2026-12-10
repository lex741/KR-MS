"""Збір статистики з урахуванням нерівних інтервалів між подіями."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TimeWeighted:
    """Середнє за часом значення величини x(t): sum(x_i * dt_i) / sum(dt_i)."""

    area: float = 0.0
    area_sq: float = 0.0
    duration: float = 0.0
    max_value: float = 0.0

    def add(self, value: float, dt: float) -> None:
        if dt <= 0:
            return
        self.area += value * dt
        self.area_sq += value * value * dt
        self.duration += dt
        if value > self.max_value:
            self.max_value = value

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


@dataclass
class Histogram:
    """Розподіл довжини черги за часом: частка часу, коли L = n."""

    time_at: dict[int, float] = field(default_factory=dict)

    def add(self, value: int, dt: float) -> None:
        if dt > 0:
            self.time_at[value] = self.time_at.get(value, 0.0) + dt

    def probabilities(self) -> dict[int, float]:
        total = sum(self.time_at.values())
        if total <= 0:
            return {}
        return {k: v / total for k, v in sorted(self.time_at.items())}
