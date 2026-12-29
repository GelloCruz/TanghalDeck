"""Cancellable background jobs: after X is pressed, nothing from that job reaches the window."""
import threading
from PySide6.QtCore import QObject, Signal


class Cancelled(BaseException):
    """Not an Exception, so the workers' own error handling does not swallow it."""


class _Bridge(QObject):
    call = Signal(object)

    def __init__(self):
        super().__init__()
        self.call.connect(self.run)

    def run(self, fn):
        fn()


_bridge = None


class Job(threading.Event):
    def __init__(self):                 # make it on the window's thread
        super().__init__()
        global _bridge
        _bridge = _bridge or _Bridge()

    def check(self, *_):
        if self.is_set():
            raise Cancelled

    def post(self, fn, *args):
        """Call fn on the window's thread, unless the job was cancelled by then."""
        self.check()
        _bridge.call.emit(lambda: None if self.is_set() else fn(*args))

    def start(self, work):
        def run():
            try:
                work()
            except Cancelled:
                pass
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread
