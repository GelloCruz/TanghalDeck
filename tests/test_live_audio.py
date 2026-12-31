"""The real Mixer thread and the Router, with fake channels and a fake sound card."""
import _paths  # noqa: F401
import collections, time
import numpy as np
import camera_live as cl
from audio_outputs import DriftBuffer, Router
from feedback import FeedbackSuppressor


class Channel:
    def __init__(self, level, **flags):
        self.chunks, self.ready = collections.deque(maxlen=32), False
        self.level, self.loopback, self.source = level, False, "Mic"
        self.__dict__.update(flags)

    def close(self):
        pass


class Capture:
    def __init__(self):
        self.heard = {}

    def captured(self, bus, name):
        return name == "Speakers"

    def send(self, bus, block):
        self.heard.setdefault(bus, []).append(float(block.max()))


def run(channels):
    mixer, router = cl.Mixer(), Capture()
    mixer.router = router
    for key, channel in channels.items():
        mixer.set_channel(key, channel)
    for _ in range(40):
        for channel in channels.values():
            channel.chunks.append(np.full((cl.CHUNK, 2), channel.level, np.float32))
        time.sleep(cl.CHUNK / 48000)
    mixer.alive = False
    return {bus: max(values[-10:]) for bus, values in router.heard.items()}


def test_buses_are_independent():
    heard = run({"a": Channel(.2, to_master=False), "b": Channel(.1, solo=True)})
    assert abs(heard["master"] - .1) < .01      # only b goes to Master
    assert abs(heard["monitor"] - .1) < .01     # solo: only b in headphones


def test_desktop_audio_is_not_played_back_into_itself():
    heard = run({"spk": Channel(.3, loopback=True, source="Speakers"), "mic": Channel(.1)})
    assert abs(heard["master"] - .1) < .01


def test_drift_buffer_follows_a_faster_clock():
    buffer = DriftBuffer(4096)
    fed = 0.0
    for _ in range(3000):
        fed += 1024 * 1.0002                    # the input clock is 200 ppm fast
        buffer.push(np.zeros((int(fed), 2)))
        fed -= int(fed)
        buffer.pull(1024)
    assert buffer.primed and buffer.ratio > 1 and len(buffer.data) < 4096 * 2


def feed(wave, blocks=200):
    guard, cuts = FeedbackSuppressor(), []
    for n in range(blocks):
        t = np.arange(n * 1024, (n + 1) * 1024) / 48000
        out, tone = guard.process(np.repeat(wave(t)[:, None], 2, 1).astype(np.float32))
        cuts += [tone] if tone else []
    return cuts, float(np.abs(out).max())


def test_growing_howl_is_cut():
    cuts, left = feed(lambda t: np.minimum(.06 * 10 ** (t * 12 / 20), .7) * np.sin(2 * np.pi * 1000 * t))
    assert cuts and abs(cuts[0] - 1000) < 5 and left < .1


def test_long_notes_are_left_alone():
    sine = lambda f, t: np.sin(2 * np.pi * f * t)
    assert not feed(lambda t: .4 * sine(440, t))[0]                                     # held pure note
    assert not feed(lambda t: np.minimum(.1 + t * .2, .4) * (sine(440, t) + .3 * sine(880, t)))[0]  # swelling organ
    vibrato = lambda t: np.minimum(.1 + t * .2, .4) * np.sin(2 * np.pi * 1000 * t + 4 * np.sin(2 * np.pi * 5 * t))
    assert not feed(vibrato)[0]                                                         # flute with vibrato


def test_router_opens_one_stream_for_two_pairs():
    opened = []

    class Stream:
        def __init__(self, **options):
            opened.append(options)

        def start(self):
            pass

        def close(self):
            pass

    class SD:
        OutputStream = Stream
        query_hostapis = staticmethod(lambda: [{"name": "MME"}])

        @staticmethod
        def query_devices():
            return [{"name": "USB", "hostapi": 0, "max_output_channels": 4}]

    errors = []
    router = Router(errors, call=lambda job: job(SD))
    router.configure({"master": {"device_name": "USB", "channels": [0, 1]},
                      "monitor": {"device_name": "USB", "channels": [2, 3]}})
    assert not errors and len(opened) == 1 and opened[0]["channels"] == 4
    for _ in range(6):
        router.send("master", np.full((1024, 2), .5))
    out = np.zeros((512, 4), np.float32)
    opened[0]["callback"](out, 512, None, None)
    assert out[:, :2].max() == .5 and out[:, 2:].max() == 0
    router.close()
    assert not router.has("master")


def test_record_and_stream_files_get_different_sound(tmp_path):
    """Real FFmpeg, real sockets: MIC goes only to the stream, the second input only to the recording."""
    import socket, subprocess, threading
    import camera_qt
    camera_qt._VIDEO_ENCODER = "libx264"
    mixer = cl.Mixer()
    loud = Channel(.3, to_record=False)
    quiet = Channel(.05, to_stream=False)
    for key, channel in (("a", loud), ("b", quiet)):
        channel.anti_feedback = False
        mixer.set_channel(key, channel)
    ports = []
    mixer.record_held = collections.deque(maxlen=1500)
    for target in ("sink", "record_sink"):
        server = socket.create_server(("127.0.0.1", 0))
        server.settimeout(20)
        ports.append(server.getsockname()[1])
        threading.Thread(target=mixer.accept, args=(server, target), daemon=True).start()
    record, stream = tmp_path / "record.mp4", tmp_path / "stream.flv"
    cfg = dict(vbitrate="500", abitrate="128", stream_fps="30", rate="48000", channels="Stereo", preset="ultrafast")
    command = camera_qt.encoder(cfg, (64, 36), ports[0], record, str(stream), ports[1])
    command[command.index("-loglevel") + 1] = "verbose"
    print("\n========== FFMPEG COMMAND ==========")
    print("\n".join(command))
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    for n in range(150):
        for channel in (loud, quiet):
            channel.chunks.append(np.full((cl.CHUNK, 2), channel.level, np.float32))
        process.stdin.write(bytes(64 * 36 * 4))
        time.sleep(cl.CHUNK / 48000)
    mixer.alive = False
    mixer.sink.close(); mixer.record_sink.close(); process.stdin.close()
    errors = process.stderr.read().decode()
    print("\n========== FFMPEG STDERR ==========")
    print(errors)
    print("========== OUTPUT FILES ==========")
    print("Record exists:", record.exists(), record.stat().st_size if record.exists() else 0)
    print("Stream exists:", stream.exists(), stream.stat().st_size if stream.exists() else 0)
    assert process.wait(30) == 0, errors

    def peak(path):
        raw = subprocess.run([cl.ffmpeg_exe(), "-i", str(path), "-f", "f32le", "-"], capture_output=True).stdout
        return float(np.median(np.abs(np.frombuffer(raw, np.float32))))

    assert .2 < peak(stream) < .4 and .02 < peak(record) < .1
