"""Streetlight dimming model and energy accounting.

Baseline ("static") lamps run at full power all night. The adaptive mode dims
them to `dim_fraction` whenever no vehicle has been seen on the approaches for
`hold_seconds`, and brings them back to full as soon as a vehicle appears.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class LightingConfig:
    lamp_count: int = 8
    lamp_watts: float = 150.0
    dim_fraction: float = 0.3
    hold_seconds: float = 20.0
    adaptive: bool = True

    def __post_init__(self) -> None:
        if not 0.0 <= self.dim_fraction <= 1.0:
            raise ValueError("dim_fraction must be between 0 and 1")
        if self.lamp_count <= 0 or self.lamp_watts <= 0:
            raise ValueError("lamp_count and lamp_watts must be positive")


class StreetlightController:
    def __init__(self, cfg: LightingConfig) -> None:
        self.cfg = cfg
        self._last_activity = -math.inf

    def update(self, now: float, vehicles_present: int) -> float:
        """Return the brightness fraction (0..1) for this step."""
        if not self.cfg.adaptive:
            return 1.0
        if vehicles_present > 0:
            self._last_activity = now
        if now - self._last_activity <= self.cfg.hold_seconds:
            return 1.0
        return self.cfg.dim_fraction

    def power_kw(self, fraction: float) -> float:
        return self.cfg.lamp_count * self.cfg.lamp_watts * fraction / 1000.0


def energy_kwh(power_kw: float, step_seconds: float) -> float:
    return power_kw * step_seconds / 3600.0
