"""Генератори випадкових величин у позначеннях навчального посібника.

d          - детерміноване значення;
unif(d, s) - рівномірний розподіл на інтервалі (d - s, d + s);
exp(d)     - експоненціальний розподіл із середнім значенням d.
"""
from __future__ import annotations

import random
from abc import ABC, abstractmethod


class Distribution(ABC):
    @abstractmethod
    def sample(self, rng: random.Random) -> float:
        """Повертає одне згенероване значення часової затримки."""

    @property
    @abstractmethod
    def mean(self) -> float:
        """Математичне сподівання (для аналітичних перевірок)."""


class Const(Distribution):
    def __init__(self, d: float):
        self.d = float(d)

    def sample(self, rng: random.Random) -> float:
        return self.d

    @property
    def mean(self) -> float:
        return self.d

    def __repr__(self) -> str:
        return f"{self.d:g}"


class Unif(Distribution):
    """unif(d, s): x = d - s + 2*s*r, r ~ U[0, 1)."""

    def __init__(self, d: float, s: float):
        if s < 0 or d - s < 0:
            raise ValueError("unif(d, s) потребує 0 <= s <= d")
        self.d = float(d)
        self.s = float(s)

    def sample(self, rng: random.Random) -> float:
        return self.d - self.s + 2.0 * self.s * rng.random()

    @property
    def mean(self) -> float:
        return self.d

    def __repr__(self) -> str:
        return f"unif({self.d:g}, {self.s:g})"


class Exp(Distribution):
    """exp(d): x = -d * ln(r), r ~ U(0, 1]."""

    def __init__(self, d: float):
        self.d = float(d)

    def sample(self, rng: random.Random) -> float:
        return rng.expovariate(1.0 / self.d)

    @property
    def mean(self) -> float:
        return self.d

    def __repr__(self) -> str:
        return f"exp({self.d:g})"
