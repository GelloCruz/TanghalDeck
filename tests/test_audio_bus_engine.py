import _paths  # noqa: F401
import numpy as np
import pytest
from audio_bus_engine import (AudioBusEngine, EngineConfig, StripState,
    ClockDriftController, FeedbackError, validate_output_routes)

def test_routes_independent_buses():
    e=AudioBusEngine(); e.configure_strip('vocal', StripState(buses=('master','monitor')))
    b=e.process({'vocal':np.ones((32,1),np.float32)*.1})
    assert np.max(b.master) > 0 and np.max(b.monitor) > 0
    assert np.max(b.stream) == 0 and np.max(b.record) == 0

def test_mute_and_gain():
    e=AudioBusEngine(); e.configure_strip('x',StripState(gain_db=-6,buses=('master',),muted=True))
    assert np.max(e.process({'x':np.ones((8,2),np.float32)}).master)==0

def test_stereo_and_mono_inputs():
    e=AudioBusEngine(); b=e.process({'m':np.ones((16,),np.float32)})
    assert b.master.shape==(16,2)

def test_feedback_guard_blocks_loopback():
    e=AudioBusEngine()
    with pytest.raises(FeedbackError): e.process({'x':np.zeros((8,2))},external_returns={'master':np.ones((8,2))})

def test_feedback_guard_clips_runaway_sum():
    e=AudioBusEngine(); b=e.process({'a':np.ones((8,2)), 'b':np.ones((8,2))})
    assert np.max(b.master)<=1

def test_clock_controller_bounds_and_ratio():
    c=ClockDriftController(48000)
    s=c.update(4096)
    assert abs(s.correction_ppm)<=500
    assert ClockDriftController.resample_ratio(s)>1

def test_output_route_overlap_rejected():
    assert validate_output_routes('usb','usb',(0,1),(1,2))
    assert validate_output_routes('usb','usb',(0,1),(2,3))==[]
