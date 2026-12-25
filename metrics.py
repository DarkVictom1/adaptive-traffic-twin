"""Trip statistics from SUMO's tripinfo output."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path


def parse_tripinfo(path: str | Path) -> dict[str, float]:
    """Average waiting and travel time over every completed trip.

    A waiting time counts time spent at zero speed, which is the delay a
    driver actually feels at a signal.
    """
    waits: list[float] = []
    durations: list[float] = []
    for _, elem in ET.iterparse(str(path), events=("end",)):
        if elem.tag == "tripinfo":
            waits.append(float(elem.get("waitingTime", 0.0)))
            durations.append(float(elem.get("duration", 0.0)))
            elem.clear()

    n = len(waits)
    return {
        "trips": n,
        "avg_wait_s": round(sum(waits) / n, 2) if n else 0.0,
        "avg_travel_s": round(sum(durations) / n, 2) if n else 0.0,
    }


def percent_change(baseline: float, value: float) -> float:
    """Positive means value is lower than baseline (an improvement for waits and energy)."""
    if baseline == 0:
        return 0.0
    return round((baseline - value) / baseline * 100.0, 1)
