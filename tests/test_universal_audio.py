import _paths  # noqa: F401
import json
from pathlib import Path

from universal_audio import (AudioDevice, ChannelMapping, DeviceGroup,
                             load_mappings, save_mappings, stable_device_id,
                             stereo_input_pairs, select_stereo_pair, validate_mappings)


def device(name="Interface", channels=8, rates=(44100, 48000, 96000), backend="ASIO"):
    return AudioDevice(stable_device_id(backend, "Test API", name), name, backend,
                       "Test API", channels, 2, 48000, rates)


def test_channel_mapping_accepts_valid_and_named_strips():
    d = device()
    rows = [ChannelMapping(d.id, 0, "Pastor Mic"),
            ChannelMapping(d.id, 1, "Keyboard L"),
            ChannelMapping(d.id, 2, "Keyboard R")]
    assert validate_mappings(rows, [d]) == []


def test_channel_mapping_rejects_duplicate_and_out_of_range_inputs():
    d = device(channels=2)
    rows = [ChannelMapping(d.id, 0, "Mic"), ChannelMapping(d.id, 0, "Guitar"),
            ChannelMapping(d.id, 4, "Keyboard")]
    errors = validate_mappings(rows, [d])
    assert any("assigned more than once" in e for e in errors)
    assert any("outside the reported 2 channels" in e for e in errors)


def test_mapping_persistence_roundtrip(tmp_path):
    d = device()
    path = tmp_path / "profiles" / "mapping.json"
    rows = [ChannelMapping(d.id, 3, "Bass DI", gain_db=3.0, pan=-0.2)]
    save_mappings(path, rows)
    assert load_mappings(path) == rows


def test_multidevice_requires_explicit_clock_policy():
    a, b = device("USB A"), device("USB B")
    group = DeviceGroup([a, b], 48000)
    assert group.validate()[0] is False
    group.allow_unsynchronised = True
    assert group.validate()[0] is True


def test_sample_rate_must_be_reported_by_all_devices():
    a, b = device("USB A", rates=(48000,)), device("USB B", rates=(44100,))
    ok, message = DeviceGroup([a, b], 48000, True).validate()
    assert not ok and "USB B" in message


def test_portaudio_capability_discovery_reports_real_input_count():
    from universal_audio import inspect_sounddevice

    class FakeSD:
        default = type("Default", (), {"device": (0, 0)})()
        @staticmethod
        def query_hostapis():
            return [{"name": "ASIO"}]
        @staticmethod
        def query_devices():
            return [{"name": "Demo USB Mixer", "hostapi": 0,
                     "max_input_channels": 8, "max_output_channels": 2,
                     "default_samplerate": 48000}]
        @staticmethod
        def check_input_settings(device, channels, samplerate):
            if samplerate not in (48000, 96000):
                raise ValueError("unsupported")
        @staticmethod
        def check_output_settings(device, channels, samplerate):
            return None

    rows = inspect_sounddevice(FakeSD)
    assert len(rows) == 1
    assert rows[0].backend == "ASIO"
    assert rows[0].input_channels == 8
    assert rows[0].sample_rates == (48000, 96000)


def test_wasapi_does_not_claim_unprobed_sample_rates():
    from universal_audio import inspect_wasapi

    class Mic:
        name = "USB Mixer"
        channels = 8

    class FakeSoundCard:
        @staticmethod
        def default_microphone():
            return Mic()

        @staticmethod
        def all_microphones(include_loopback=False):
            return [Mic()]

    rows = inspect_wasapi(FakeSoundCard)
    assert len(rows) == 1
    assert rows[0].input_channels == 8
    assert rows[0].sample_rates == ()
    assert rows[0].default_sample_rate == 0


def test_portaudio_default_rate_is_not_mislabeled_as_probed():
    from universal_audio import inspect_sounddevice

    class FakeSD:
        default = type("Default", (), {"device": (0, 0)})()

        @staticmethod
        def query_hostapis():
            return [{"name": "WASAPI"}]

        @staticmethod
        def query_devices():
            return [{"name": "Endpoint", "hostapi": 0,
                     "max_input_channels": 2, "max_output_channels": 0,
                     "default_samplerate": 44100}]

        @staticmethod
        def check_input_settings(device, channels, samplerate):
            if samplerate != 48000:
                raise ValueError("unsupported")

    row = inspect_sounddevice(FakeSD)[0]
    assert row.default_sample_rate == 44100
    assert row.sample_rates == (48000,)


def test_stereo_routes_expose_each_pair_and_center_odd_input():
    assert stereo_input_pairs(0) == []
    assert stereo_input_pairs(1) == [("Mono Input 1 (center)", (0, 0))]
    assert stereo_input_pairs(5) == [
        ("Stereo 1 + 2", (0, 1)),
        ("Stereo 3 + 4", (2, 3)),
        ("Mono Input 5 (center)", (4, 4)),
    ]


def test_select_stereo_pair_extracts_exact_physical_inputs():
    import numpy as np
    block = np.array([[0.1, 0.2, 0.3, 0.4], [0.5, 0.6, 0.7, 0.8]], dtype=np.float32)
    result = select_stereo_pair(block, (2, 3))
    assert np.allclose(result, [[0.3, 0.4], [0.7, 0.8]])


def test_select_stereo_pair_rejects_missing_channels():
    import numpy as np
    block = np.ones((32, 2), dtype=np.float32)
    try:
        select_stereo_pair(block, (2, 3))
    except ValueError as exc:
        assert "outside" in str(exc)
    else:
        raise AssertionError("missing physical inputs must not be silently remapped")
