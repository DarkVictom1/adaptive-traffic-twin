import math

import pytest

from twin.lighting import LightingConfig, StreetlightController, energy_kwh
from twin.metrics import parse_tripinfo, percent_change


def test_static_lamps_always_full():
    ctl = StreetlightController(LightingConfig(adaptive=False))
    assert all(ctl.update(t, vehicles_present=0) == 1.0 for t in range(0, 600, 10))


def test_adaptive_dims_when_road_is_empty():
    ctl = StreetlightController(LightingConfig(hold_seconds=20, dim_fraction=0.3))
    assert ctl.update(0, vehicles_present=0) == 0.3


def test_adaptive_brightens_on_vehicle_and_holds():
    ctl = StreetlightController(LightingConfig(hold_seconds=20, dim_fraction=0.3))
    assert ctl.update(100, vehicles_present=2) == 1.0
    assert ctl.update(115, vehicles_present=0) == 1.0   # within hold window
    assert ctl.update(121, vehicles_present=0) == 0.3   # hold expired


def test_power_and_energy():
    ctl = StreetlightController(LightingConfig(lamp_count=8, lamp_watts=150))
    assert math.isclose(ctl.power_kw(1.0), 1.2)
    assert math.isclose(ctl.power_kw(0.3), 0.36)
    assert math.isclose(energy_kwh(1.2, 3600), 1.2)


def test_lighting_config_validation():
    with pytest.raises(ValueError):
        LightingConfig(dim_fraction=1.5)


def test_parse_tripinfo(tmp_path):
    xml = tmp_path / "tripinfo.xml"
    xml.write_text(
        '<tripinfos>'
        '<tripinfo id="a" duration="40.0" waitingTime="10.0"/>'
        '<tripinfo id="b" duration="60.0" waitingTime="30.0"/>'
        '</tripinfos>',
        encoding="utf-8",
    )
    result = parse_tripinfo(xml)
    assert result == {"trips": 2, "avg_wait_s": 20.0, "avg_travel_s": 50.0}


def test_parse_tripinfo_empty(tmp_path):
    xml = tmp_path / "empty.xml"
    xml.write_text("<tripinfos/>", encoding="utf-8")
    assert parse_tripinfo(xml)["trips"] == 0


def test_percent_change():
    assert percent_change(100, 75) == 25.0
    assert percent_change(0, 5) == 0.0
