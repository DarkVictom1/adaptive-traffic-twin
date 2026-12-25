import pytest

from twin.signal_logic import (
    GREEN_EW,
    GREEN_NS,
    SignalConfig,
    build_phase_states,
    decide_switch,
    is_green,
)


def test_static_ends_green_on_timer_only():
    cfg = SignalConfig(mode="static", static_green=30)
    assert decide_switch(cfg, 29, own_queue=0, cross_queue=50) is None
    assert decide_switch(cfg, 30, own_queue=50, cross_queue=0) == "timer"


def test_adaptive_respects_min_green():
    cfg = SignalConfig(mode="adaptive", min_green=8, max_green=45)
    assert decide_switch(cfg, 7, own_queue=0, cross_queue=20) is None


def test_adaptive_hard_caps_green():
    cfg = SignalConfig(mode="adaptive", min_green=8, max_green=45)
    assert decide_switch(cfg, 45, own_queue=30, cross_queue=0) == "max_green"


def test_adaptive_gives_green_to_waiting_cross_traffic():
    cfg = SignalConfig(mode="adaptive")
    assert decide_switch(cfg, 12, own_queue=0, cross_queue=1) == "demand"


def test_adaptive_switches_when_cross_queue_clearly_larger():
    cfg = SignalConfig(mode="adaptive", queue_margin=2)
    assert decide_switch(cfg, 12, own_queue=3, cross_queue=6) == "demand"


def test_adaptive_keeps_green_when_queues_are_similar():
    cfg = SignalConfig(mode="adaptive", queue_margin=2)
    assert decide_switch(cfg, 12, own_queue=4, cross_queue=5) is None


def test_config_rejects_bad_values():
    with pytest.raises(ValueError):
        SignalConfig(mode="magic")
    with pytest.raises(ValueError):
        SignalConfig(min_green=50, max_green=10)


def test_is_green():
    assert is_green(GREEN_NS) and is_green(GREEN_EW)
    assert not is_green(1) and not is_green(3)


def test_build_phase_states_greens_only_straight_moves():
    # Controlled links in SUMO's order, including two turning movements.
    links = [
        ("n2c", "c2s"),  # NS straight
        ("n2c", "c2e"),  # NS turn -> must stay red
        ("s2c", "c2n"),  # NS straight
        ("e2c", "c2w"),  # EW straight
        ("w2c", "c2e"),  # EW straight
    ]
    ns_g, ns_y, ew_g, ew_y = build_phase_states(links)
    assert ns_g == "GrGrr"
    assert ns_y == "yryrr"
    assert ew_g == "rrrGG"
    assert ew_y == "rrryy"


def test_build_phase_states_rejects_missing_approach():
    with pytest.raises(ValueError):
        build_phase_states([("e2c", "c2w")])
