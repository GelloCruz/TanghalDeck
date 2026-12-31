import _paths  # noqa: F401
import pytest
from audio_routing import (BusDeviceRoute, ChannelRoute, DeviceEndpoint,
                           RoutingPlan, built_in_presets, load_plan, save_plan)


def test_default_plan_is_valid():
    assert RoutingPlan().validate() == []


def test_stereo_master_and_monitor_routes_validate():
    endpoints = [DeviceEndpoint("in", "input", 4), DeviceEndpoint("out", "output", 4)]
    plan = RoutingPlan(
        master_input=BusDeviceRoute("master", "in", (2, 3), True),
        master_output=BusDeviceRoute("master", "out", (0, 1), True),
        monitor_output=BusDeviceRoute("monitor", "out", (2, 3), True),
    )
    assert plan.validate(endpoints) == []


def test_rejects_unavailable_device():
    plan = RoutingPlan(master_output=BusDeviceRoute("master", "gone", (0, 1), True))
    assert "not available" in plan.validate([DeviceEndpoint("out", "output", 2)])[0]


def test_rejects_out_of_range_stereo_pair():
    plan = RoutingPlan(master_output=BusDeviceRoute("master", "out", (0, 2), True))
    assert "outside" in plan.validate([DeviceEndpoint("out", "output", 2)])[0]


def test_rejects_duplicate_channel_and_invalid_bus():
    plan = RoutingPlan(channels=[ChannelRoute("mic", ["master"]), ChannelRoute("MIC", ["alien"])])
    errors = plan.validate()
    assert any("Duplicate" in error for error in errors)
    assert any("unknown buses" in error for error in errors)


def test_rejects_invalid_gain_pan_and_blocksize():
    plan = RoutingPlan(block_size=333, channels=[ChannelRoute("mic", gain_db=30, pan=2)])
    errors = plan.validate()
    assert len(errors) == 3


def test_round_trip(tmp_path):
    path = tmp_path / "routing.json"
    plan = RoutingPlan(master_output=BusDeviceRoute("master", "out", (1, 2), True),
                       channels=[ChannelRoute("vocal", ["master", "stream"], True, -3, .2)])
    save_plan(path, plan)
    restored = load_plan(path)
    assert restored.to_dict() == plan.to_dict()


def test_preset_templates_are_unassigned():
    presets = built_in_presets()
    assert set(presets) == {"Church Setup", "Live Band Setup", "Podcast Setup", "Facebook Live Setup", "Recording Setup"}
    assert all(plan.validate() == [] for plan in presets.values())
