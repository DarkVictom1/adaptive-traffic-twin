"""Pure signal-timing logic for the four-arm intersection.

No SUMO or TraCI imports live here, so every rule can be unit-tested directly.
The TraCI wiring is in traci_control.py.
"""

from __future__ import annotations

from dataclasses import dataclass

# Approach edges (traffic entering J0) and the straight movements they make.
NS_APPROACHES = ("n2c", "s2c")
EW_APPROACHES = ("e2c", "w2c")
STRAIGHT_MOVES = {
    ("n2c", "c2s"),
    ("s2c", "c2n"),
    ("e2c", "c2w"),
    ("w2c", "c2e"),
}

# Phase indices in the program installed on the traffic light.
GREEN_NS, YELLOW_NS, GREEN_EW, YELLOW_EW = 0, 1, 2, 3
PHASE_NAMES = ("NS green", "NS yellow", "EW green", "EW yellow")


@dataclass(frozen=True)
class SignalConfig:
    """Timing rules. mode="static" is the fixed-timer baseline."""

    mode: str = "adaptive"
    min_green: int = 8        # seconds; never end a green earlier than this (adaptive)
    max_green: int = 45       # seconds; always end a green by this (adaptive)
    static_green: int = 30    # seconds; fixed green for the baseline
    yellow: int = 3           # seconds
    queue_margin: int = 2     # cross queue must exceed own queue by more than this

    def __post_init__(self) -> None:
        if self.mode not in ("static", "adaptive"):
            raise ValueError(f"mode must be 'static' or 'adaptive', got {self.mode!r}")
        if not 0 < self.min_green <= self.max_green:
            raise ValueError("require 0 < min_green <= max_green")
        if self.static_green <= 0 or self.yellow <= 0:
            raise ValueError("static_green and yellow must be positive")


def is_green(phase: int) -> bool:
    return phase in (GREEN_NS, GREEN_EW)


def decide_switch(
    cfg: SignalConfig, elapsed: float, own_queue: int, cross_queue: int
) -> str | None:
    """Decide whether to end the current green now.

    Returns a reason string ("timer", "max_green", "demand") or None to keep green.
    """
    if cfg.mode == "static":
        return "timer" if elapsed >= cfg.static_green else None

    if elapsed < cfg.min_green:
        return None
    if elapsed >= cfg.max_green:
        return "max_green"
    if own_queue == 0 and cross_queue > 0:
        return "demand"
    if cross_queue > own_queue + cfg.queue_margin:
        return "demand"
    return None


def build_phase_states(link_edges: list[tuple[str, str]]) -> tuple[str, str, str, str]:
    """Build the four TraCI state strings from the controlled links.

    link_edges[i] is (incoming edge, outgoing edge) for controlled link i, in the
    order returned by traci.trafficlight.getControlledLinks(). Only straight
    movements get a green/yellow signal; everything else stays red, which keeps
    conflicting movements apart.
    """

    def state(approaches: tuple[str, ...], char: str) -> str:
        return "".join(
            char if (inc, out) in STRAIGHT_MOVES and inc in approaches else "r"
            for inc, out in link_edges
        )

    states = (
        state(NS_APPROACHES, "G"),
        state(NS_APPROACHES, "y"),
        state(EW_APPROACHES, "G"),
        state(EW_APPROACHES, "y"),
    )
    for name, s in zip(PHASE_NAMES, states):
        if "G" not in s and "y" not in s:
            raise ValueError(f"no controlled straight links found for {name}")
    return states  # type: ignore[return-value]
