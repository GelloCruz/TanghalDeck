"""Carry instrument audio to the Live Studio mixer, which runs in another process."""
import socket
import threading

import numpy as np

ADDRESS = ("127.0.0.1", 47815)
KEY = "instrument"


class Sender:
    def __init__(self, address=ADDRESS):
        self.address = address
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setblocking(False)            # never stall the audio callback

    def send(self, block, master=False):
        if not block.any():
            return
        try:
            self.sock.sendto(np.asarray(block, dtype=np.float32).tobytes() + (b"MSTR" if master else b""), self.address)
        except OSError:
            pass


def serve(mixer, make_channel, address=ADDRESS):
    """Add a mixer channel when instrument audio first arrives. Returns the socket."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(address)
    except OSError:
        sock.close()
        return None
    sock.settimeout(0.5)

    def run():
        channel = None
        with sock:
            while mixer.alive:
                try:
                    packet = sock.recv(65536)
                    master = len(packet) % 8 == 4 and packet.endswith(b"MSTR")
                    if master:
                        packet = packet[:-4]
                    if not packet or len(packet) % 8:
                        continue
                    if channel is None or mixer.channels.get(KEY) is not channel:
                        channel = make_channel()
                        mixer.set_channel(KEY, channel)
                    channel.to_master = master
                    channel.take(np, np.frombuffer(packet, dtype=np.float32).reshape(-1, 2).copy())
                except socket.timeout:
                    continue
                except Exception as exc:
                    if mixer.errors is not None:
                        mixer.errors.append(f"Virtual instrument audio: {exc}")

    threading.Thread(target=run, name="instrument-link", daemon=True).start()
    return sock
