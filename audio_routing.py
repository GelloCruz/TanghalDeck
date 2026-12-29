"""Validated, serializable routing plans for TanghalDeck audio buses.

This module defines routing state independently of Qt and audio callbacks. The
live mixer/stream graph must consume these plans before routes affect sound.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
from typing import Iterable

BUS_MASTER = "master"
BUS_MONITOR = "monitor"
BUS_STREAM = "stream"
BUS_RECORD = "record"
VALID_BUSES = {BUS_MASTER, BUS_MONITOR, BUS_STREAM, BUS_RECORD}


@dataclass(frozen=True)
class DeviceEndpoint:
    device_id: str
    direction: str  # input | output
    channel_count: int


@dataclass
class ChannelRoute:
    source_key: str
    buses: list[str] = field(default_factory=lambda: [BUS_MASTER, BUS_STREAM])
    enabled: bool = True
    gain_db: float = 0.0
    pan: float = 0.0


@dataclass
class BusDeviceRoute:
    bus: str
    device_id: str
    channels: tuple[int, int] = (0, 1)
    enabled: bool = False


@dataclass
class RoutingPlan:
    version: int = 1
    sample_rate: int = 48000
    block_size: int = 512
    master_input: BusDeviceRoute | None = None
    master_output: BusDeviceRoute | None = None
    monitor_output: BusDeviceRoute | None = None
    channels: list[ChannelRoute] = field(default_factory=list)
    preset_name: str = "Default"

    def validate(self, endpoints: Iterable[DeviceEndpoint] = ()) -> list[str]:
        known = {(e.device_id, e.direction): e for e in endpoints}
        errors: list[str] = []
        if self.sample_rate not in (44100, 48000, 88200, 96000, 176400, 192000):
            errors.append("Unsupported sample-rate value in routing plan.")
        if self.block_size not in (64, 128, 256, 512, 1024, 2048, 4096):
            errors.append("Block size must be one of 64, 128, 256, 512, 1024, 2048 or 4096.")
        for route, direction, label in (
            (self.master_input, "input", "Master input"),
            (self.master_output, "output", "Master output"),
            (self.monitor_output, "output", "Monitor output"),
        ):
            if route is None or not route.enabled:
                continue
            if route.bus not in VALID_BUSES:
                errors.append(f"{label}: unknown bus '{route.bus}'.")
            if len(route.channels) != 2 or min(route.channels) < 0:
                errors.append(f"{label}: stereo channel pair must contain two non-negative indexes.")
                continue
            endpoint = known.get((route.device_id, direction))
            if known and endpoint is None:
                errors.append(f"{label}: selected {direction} device is not available.")
            elif endpoint and max(route.channels) >= endpoint.channel_count:
                errors.append(f"{label}: selected channel is outside the device's {endpoint.channel_count} {direction} channels.")
        names: set[str] = set()
        for channel in self.channels:
            key = channel.source_key.strip().casefold()
            if not key:
                errors.append("Channel route source keys cannot be blank.")
            elif key in names:
                errors.append(f"Duplicate channel route: {channel.source_key}")
            names.add(key)
            unknown_buses = set(channel.buses) - VALID_BUSES
            if unknown_buses:
                errors.append(f"{channel.source_key}: unknown buses {', '.join(sorted(unknown_buses))}.")
            if not -60 <= float(channel.gain_db) <= 24:
                errors.append(f"{channel.source_key}: gain must be between -60 and +24 dB.")
            if not -1 <= float(channel.pan) <= 1:
                errors.append(f"{channel.source_key}: pan must be between -1 and +1.")
        return errors

    def to_dict(self) -> dict:
        def route_dict(route):
            if route is None:
                return None
            value = asdict(route)
            value["channels"] = list(route.channels)
            return value
        return {
            "version": self.version, "sample_rate": self.sample_rate,
            "block_size": self.block_size, "preset_name": self.preset_name,
            "master_input": route_dict(self.master_input),
            "master_output": route_dict(self.master_output),
            "monitor_output": route_dict(self.monitor_output),
            "channels": [asdict(item) for item in self.channels],
        }

    @classmethod
    def from_dict(cls, value: dict) -> "RoutingPlan":
        def make_route(raw):
            if raw is None:
                return None
            raw = dict(raw)
            raw["channels"] = tuple(raw.get("channels", (0, 1)))
            return BusDeviceRoute(**raw)
        return cls(version=int(value.get("version", 1)),
                   sample_rate=int(value.get("sample_rate", 48000)),
                   block_size=int(value.get("block_size", 512)),
                   preset_name=str(value.get("preset_name", "Default")),
                   master_input=make_route(value.get("master_input")),
                   master_output=make_route(value.get("master_output")),
                   monitor_output=make_route(value.get("monitor_output")),
                   channels=[ChannelRoute(**item) for item in value.get("channels", [])])


def save_plan(path: str | Path, plan: RoutingPlan) -> None:
    errors = plan.validate()
    if errors:
        raise ValueError("Invalid routing plan: " + "; ".join(errors))
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(plan.to_dict(), indent=2), encoding="utf-8")
    temporary.replace(target)


def load_plan(path: str | Path) -> RoutingPlan:
    target = Path(path)
    if not target.exists():
        return RoutingPlan()
    value = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Routing plan must be a JSON object.")
    plan = RoutingPlan.from_dict(value)
    errors = plan.validate()
    if errors:
        raise ValueError("Invalid saved routing plan: " + "; ".join(errors))
    return plan


def built_in_presets() -> dict[str, RoutingPlan]:
    """Return safe templates; device selections remain unassigned until chosen."""
    return {
        "Church Setup": RoutingPlan(preset_name="Church Setup"),
        "Live Band Setup": RoutingPlan(preset_name="Live Band Setup"),
        "Podcast Setup": RoutingPlan(preset_name="Podcast Setup"),
        "Facebook Live Setup": RoutingPlan(preset_name="Facebook Live Setup"),
        "Recording Setup": RoutingPlan(preset_name="Recording Setup"),
    }
