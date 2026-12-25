"""TraCI wiring: installs the signal program and drives it step by step."""

from __future__ import annotations

from typing import Any

from twin.signal_logic import (
    EW_APPROACHES,
    GREEN_NS,
    NS_APPROACHES,
    SignalConfig,
    build_phase_states,
    decide_switch,
    is_green,
)

TLS_ID = "J0"
PROGRAM_ID = "adaptive-twin"
GREEN_HOLD_S = 1000  # greens are ended by the controller, not by SUMO's timer


def _edge_of(lane_id: str) -> str:
    """'n2c_0' -> 'n2c'. Lane ids are '<edge>_<index>' in this network."""
    return lane_id.rsplit("_", 1)[0]


def install_program(traci: Any, cfg: SignalConfig, tls: str = TLS_ID) -> tuple[str, ...]:
    """Replace the junction's program with the four-phase program and activate it.

    Returns the phase state strings that were installed.
    """
    controlled = traci.trafficlight.getControlledLinks(tls)
    link_edges: list[tuple[str, str]] = []
    for link in controlled:
        if link:
            in_lane, out_lane, _via = link[0]
            link_edges.append((_edge_of(in_lane), _edge_of(out_lane)))
        else:
            link_edges.append(("", ""))

    states = build_phase_states(link_edges)
    phases = [
        traci.trafficlight.Phase(GREEN_HOLD_S, states[0]),
        traci.trafficlight.Phase(cfg.yellow, states[1]),
        traci.trafficlight.Phase(GREEN_HOLD_S, states[2]),
        traci.trafficlight.Phase(cfg.yellow, states[3]),
    ]
    logic = traci.trafficlight.Logic(PROGRAM_ID, 0, 0, phases)
    traci.trafficlight.setProgramLogic(tls, logic)
    traci.trafficlight.setProgram(tls, PROGRAM_ID)
    return states


class SignalDriver:
    """Ends greens early when the rules say so. Yellows advance on their own."""

    def __init__(self, traci: Any, cfg: SignalConfig, tls: str = TLS_ID) -> None:
        self.traci = traci
        self.cfg = cfg
        self.tls = tls
        self._last_phase: int | None = None
        self._green_started = 0.0

    def queues(self) -> tuple[int, int]:
        """Halting vehicles on the NS and EW approaches."""
        ns = sum(self.traci.edge.getLastStepHaltingNumber(e) for e in NS_APPROACHES)
        ew = sum(self.traci.edge.getLastStepHaltingNumber(e) for e in EW_APPROACHES)
        return int(ns), int(ew)

    def step(self, now: float) -> dict[str, Any] | None:
        """Call once per simulation step. Returns a switch event, or None."""
        phase = int(self.traci.trafficlight.getPhase(self.tls))
        if phase != self._last_phase:
            if is_green(phase):
                self._green_started = now
            self._last_phase = phase

        if not is_green(phase):
            return None

        ns_q, ew_q = self.queues()
        own, cross = (ns_q, ew_q) if phase == GREEN_NS else (ew_q, ns_q)
        reason = decide_switch(self.cfg, now - self._green_started, own, cross)
        if reason is None:
            return None

        self.traci.trafficlight.setPhase(self.tls, phase + 1)
        self.traci.trafficlight.setPhaseDuration(self.tls, self.cfg.yellow)
        return {
            "time": now,
            "from_phase": phase,
            "reason": reason,
            "green_duration": round(now - self._green_started, 1),
            "own_queue": own,
            "cross_queue": cross,
        }
