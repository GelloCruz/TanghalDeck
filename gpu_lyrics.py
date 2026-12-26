"""Video background lyrics drawn by the graphics card.

Tk paints every video picture with the processor (about 34 ms for one full screen on a fast laptop),
so a 30 FPS video cannot stay smooth. Here a small separate Qt process plays the video and the words
on top of the Tk display window. On a test screen it draws off the desktop, or in a window on the laptop when
"show the smooth view window" is on; the small preview and the live stream copy that window. If it cannot start, the Tk drawing simply carries on."""
import base64
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import performance

VIDEO_EXTS = (".mp4", ".m4v", ".mov", ".wmv", ".avi", ".mpg", ".mpeg", ".mkv", ".webm")

# Compiled from shaders/fx.vert and shaders/fx.frag:  pyside6-qsb --qt6 --qsbversion 64 (add -b for the .vert)
FX_VERT = (
    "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"
    "vgb8BQvf66F9sb4z7SNjH2ZX/B9K0ZCV")
FX_FRAG = (
    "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"
    "/ppc8W+hTBmM")

QML = """
import QtQuick
import QtMultimedia

Window {
    id: win
    objectName: "win"
    visible: false
    color: "black"
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus | Qt.Tool

    property string msg: ""
    property bool windowed: false
    property bool userClosed: false
    onClosing: userClosed = true
    property string error: ""
    property bool black: false      // Emergency black
    property var now: ({})
    property var next: ({})
    property real shiftX: 0
    property real shiftY: 0
    // the background sliders, applied by the graphics card
    property real bri: 1
    property real con: 1
    property real sat: 1
    property real soft: 0           // blur, in pixels of the full size screen
    property real dim: 1            // background opacity
    property color base: "black"
    property real ref: 0
    property url fxVert
    property url fxFrag
    readonly property real sigma: soft * (ref > 0 ? height / ref : 1)
    readonly property bool filtered: sigma > 0.01 || bri !== 1 || con !== 1 || sat !== 1

    onMsgChanged: {
        var s = JSON.parse(msg)
        win.black = !!s.black
        win.bri = s.bri; win.con = s.con; win.sat = s.sat
        win.soft = s.soft; win.dim = s.dim; win.base = s.base; win.ref = s.ref
        if (player.path !== s.path) { player.path = s.path; player.source = s.url; player.play() }
        player.playbackRate = s.speed
        if (now.text === undefined) { now = s; words.opacity = 0; change.stop(); appear.restart() }
        else if (now.text !== s.text) { next = s; change.restart() }
        else { now = s }
    }

    function kind(name) {
        if (name === "None") return "cut"
        if (/Fly|Slide/.test(name)) return "slide"
        if (/Zoom|Shrink|Pop/.test(name)) return "zoom"
        return "fade"
    }
    // where a sliding line starts from (coming in) or goes to (leaving)
    function away(s, axis) {
        if (kind(s.effect) !== "slide") return 0
        if (axis === "x") return s.direction === "Left" ? -width * 0.6 : s.direction === "Right" ? width * 0.6 : 0
        return s.direction === "Top" ? -height * 0.4 : s.direction === "Bottom" ? height * 0.4 : 0
    }

    SequentialAnimation {
        id: change
        ScriptAction { script: { var s = win.next; leave.dx = win.away({effect: s.out, direction: s.direction}, "x")
                                 leave.dy = win.away({effect: s.out, direction: s.direction}, "y") } }
        ParallelAnimation {
            id: leave
            property real dx: 0
            property real dy: 0
            NumberAnimation { target: words; property: "opacity"; to: 0
                              duration: win.kind(win.next.out || "") === "cut" ? 0 : win.next.outMs || 0 }
            NumberAnimation { target: win; property: "shiftX"; to: leave.dx; duration: win.next.outMs || 0 }
            NumberAnimation { target: win; property: "shiftY"; to: leave.dy; duration: win.next.outMs || 0 }
            NumberAnimation { target: words; property: "scale"; to: win.kind(win.next.out || "") === "zoom" ? 0.2 : 1
                              duration: win.next.outMs || 0 }
        }
        ScriptAction { script: { win.now = win.next; appear.restart() } }
    }
    SequentialAnimation {
        id: appear
        ScriptAction { script: {
            var s = { effect: win.now["in"], direction: win.now.direction }
            win.shiftX = win.away(s, "x"); win.shiftY = win.away(s, "y")
            words.scale = win.kind(win.now["in"]) === "zoom" ? 0.2 : 1
            words.opacity = win.kind(win.now["in"]) === "cut" ? 1 : 0 } }
        ParallelAnimation {
            NumberAnimation { target: words; property: "opacity"; to: 1; duration: win.now.inMs || 0 }
            NumberAnimation { target: win; property: "shiftX"; to: 0; duration: win.now.inMs || 0; easing.type: Easing.OutCubic }
            NumberAnimation { target: win; property: "shiftY"; to: 0; duration: win.now.inMs || 0; easing.type: Easing.OutCubic }
            NumberAnimation { target: words; property: "scale"; to: 1; duration: win.now.inMs || 0; easing.type: Easing.OutCubic }
        }
    }

    MediaPlayer {
        id: player
        property string path: ""
        videoOutput: screen
        loops: MediaPlayer.Infinite
        onErrorOccurred: (code, text) => win.error = text || "Could not play this video."
    }
    VideoOutput { id: screen; objectName: "screen"; anchors.fill: parent; fillMode: VideoOutput.PreserveAspectCrop }
    // With every slider at normal these are switched off and the video goes straight to the screen.
    ShaderEffectSource { id: raw; anchors.fill: parent; visible: false; live: win.filtered
                         sourceItem: win.filtered ? screen : null; hideSource: win.filtered }
    ShaderEffect {          // blur, left and right
        id: across
        anchors.fill: parent
        visible: win.sigma > 0.01
        property var source: raw
        property real bri: 1
        property real con: 1
        property real sat: 1
        property real sigma: win.sigma
        property real stepPx: Math.max(1, win.sigma / 4)
        property point dir: Qt.point(1 / Math.max(1, width), 0)
        vertexShader: win.fxVert
        fragmentShader: win.fxFrag
        onStatusChanged: if (status === ShaderEffect.Error) win.error = "The video filter could not load."
    }
    ShaderEffectSource { id: blurred; anchors.fill: parent; visible: false; live: across.visible
                         sourceItem: across.visible ? across : null; hideSource: across.visible }
    ShaderEffect {          // blur, up and down, then brightness, contrast and saturation
        anchors.fill: parent
        visible: win.filtered
        property var source: across.visible ? blurred : raw
        property real bri: win.bri
        property real con: win.con
        property real sat: win.sat
        property real sigma: win.sigma
        property real stepPx: Math.max(1, win.sigma / 4)
        property point dir: Qt.point(0, 1 / Math.max(1, height))
        vertexShader: win.fxVert
        fragmentShader: win.fxFrag
        onStatusChanged: if (status === ShaderEffect.Error) win.error = "The video filter could not load."
    }
    Rectangle { anchors.fill: parent; color: win.base; opacity: 1 - win.dim; visible: win.dim < 1 }
    Rectangle { x: parent.width * 0.06; y: parent.height * 0.22; width: parent.width * 0.88
                height: parent.height * 0.58; color: "#40000000" }
    Item {
        id: words
        width: parent.width; height: parent.height
        x: win.shiftX; y: win.shiftY
        Repeater {
            model: 2          // the shadow, then the words
            Text {
                width: win.width * 0.84
                x: (win.width - width) / 2 + (index === 0 ? 2 : 0)
                y: win.height * 0.51 - height / 2 + (index === 0 ? 2 : 0)
                text: win.now.text || ""
                color: index === 0 ? "#101522" : (win.now.color || "white")
                font.family: win.now.font || "Segoe UI"
                font.pixelSize: Math.max(1, Math.round((win.now.size || 42) * win.height / (win.now.ref || win.height)))
                font.bold: true
                textFormat: Text.PlainText
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
            }
        }
    }
    MouseArea { anchors.fill: parent; cursorShape: win.windowed ? Qt.ArrowCursor : Qt.BlankCursor
                acceptedButtons: Qt.NoButton }
    Rectangle { objectName: "blackout"; anchors.fill: parent; color: "black"; visible: win.black }
    // no close button drawn on the picture (the live stream copies it): use the title bar's X
}
"""


def wanted(app, mon, cfg):
    """A plain video file, with any slider settings."""
    path = cfg.get("bg_media", "")
    return bool(app.settings.get("gpu_video")) and path.lower().endswith(VIDEO_EXTS) and os.path.isfile(path)


def state_for(cfg, text, height):
    def number(key, default):
        try:
            return float(cfg.get(key, default))
        except (TypeError, ValueError):
            return float(default)
    path = os.path.abspath(cfg["bg_media"])
    base = str(cfg.get("background", "#000000"))
    if not (len(base) == 7 and base[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in base[1:])):
        base = "#000000"
    return {"bri": max(0.0, number("brightness", 100) / 100.0), "con": max(0.0, number("contrast", 100) / 100.0),
            "sat": max(0.0, number("saturation", 100) / 100.0), "soft": max(0.0, number("softness", 0) / 25.0),
            "dim": max(0.0, min(1.0, number("effect_opacity", 100) / 100.0)), "base": base,
            "path": path, "ref": height, "text": text, "color": cfg.get("text_color", "#ffffff"),
            "font": cfg.get("font", "Segoe UI"), "size": max(28, int(number("font_size", 42) * height / 720)),
            "speed": max(0.25, min(3.0, number("motion_speed", 100) / 100.0)),
            "in": cfg.get("lyrics_in_effect", "Fade In"), "out": cfg.get("lyrics_out_effect", "Fade Out"),
            "inMs": max(80, int(number("lyrics_in_duration", 650))),
            "outMs": max(80, int(number("lyrics_out_duration", 350))),
            "direction": cfg.get("lyrics_direction", "Left")}


class Player:
    """The app's side: starts the process and tells it what to show."""

    def __init__(self, mon, view=False):
        self.ready, self.error, self.sent = False, "", None
        self.hwnd = 0       # the picture window, for copying a test screen
        self.user_closed = False
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "display_control.py")
        command = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, script]
        command += ["--lyrics-gpu", str(mon.left), str(mon.top), str(mon.w), str(mon.h)]
        self.window = view      # False on a test screen: the window stays off the desktop
        if self.window:
            command.append("window")
        performance.state.gpu = "starting"
        self.started = time.monotonic()
        try:
            self.proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            self.proc = None
            self.fail(str(e))
            return
        threading.Thread(target=self._read, name="gpu-lyrics", daemon=True).start()

    @property
    def label(self):
        return "active (test screen window)" if self.window else "active"

    def fail(self, why):
        self.error, self.ready = why, False
        logging.getLogger("tanghaldeck").warning("Graphics card video off: %s", why)
        performance.state.gpu = f"off ({why}); using the normal drawing"

    def _read(self):
        for line in self.proc.stdout:
            word, _, rest = line.strip().partition(" ")
            if word == "hwnd":
                self.hwnd = int(rest)
            elif word == "ready":
                self.ready = True
                performance.state.stats = {}
                performance.state.gpu = self.label
                logging.getLogger("tanghaldeck").info("Graphics card video %s", self.label)
            elif word == "fps":
                performance.state.gpu = f"{self.label}, video at {rest} FPS"
            elif word == "error":
                self.fail(rest)
            elif word == "userclosed":
                self.user_closed = True
        if not self.error:
            self.fail("closed" if self.ready else "did not start")

    def update(self, state):
        """True once the graphics card picture covers the screen."""
        if self.proc is None or self.error:
            return False
        if not self.ready and time.monotonic() - self.started > 12:
            self.fail("no picture after 12 seconds")
            self.close()
            return False
        if state != self.sent:
            try:
                self.proc.stdin.write(json.dumps(state) + "\n")
                self.proc.stdin.flush()
                self.sent = state
            except (OSError, ValueError):
                self.fail("stopped")
                return False
        return self.ready

    def close(self):
        proc, self.proc = self.proc, None
        if proc is None:
            return
        if not self.error:
            self.error = "closed"
            performance.state.gpu = ""

        def end():
            try:
                proc.stdin.close()
                proc.wait(timeout=2)
            except Exception:
                proc.kill()
        threading.Thread(target=end, daemon=True).start()


def main(args):
    """The separate process: `display_control.py --lyrics-gpu left top width height`."""
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"      # the app gives real pixels
    left, top, width, height = map(int, args[:4])
    windowed = "window" in args[4:]

    def say(line):
        try:
            print(line, flush=True)
        except OSError:
            pass
    try:
        from PySide6.QtCore import QObject, QTimer, QUrl, Signal
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine
        from PySide6 import QtMultimedia, QtQuick          # noqa: F401  (the installer must include them)
    except ImportError as e:
        say(f"error PySide6 is not available: {e}")
        return
    qt = QGuiApplication(sys.argv[:1])
    engine = QQmlApplicationEngine()
    engine.loadData(QML.encode("utf-8"))
    if not engine.rootObjects():
        say("error the picture window could not be made")
        return
    win = engine.rootObjects()[0]
    try:                                # Qt loads shaders from files
        folder = tempfile.mkdtemp(prefix="tanghaldeck-fx-")
        for prop, name, data in (("fxVert", "fx.vert.qsb", FX_VERT), ("fxFrag", "fx.frag.qsb", FX_FRAG)):
            path = os.path.join(folder, name)
            with open(path, "wb") as out:
                out.write(base64.b64decode(data))
            win.setProperty(prop, QUrl.fromLocalFile(path))
        qt.aboutToQuit.connect(lambda: shutil.rmtree(folder, ignore_errors=True))
    except OSError as e:
        say(f"error could not write the video filter: {e}")
        return
    screen = win.findChild(QObject, "screen")
    if windowed:                       # test screen: a movable window, half the laptop screen wide
        from PySide6.QtCore import Qt
        area = qt.primaryScreen().availableGeometry()
        shown_width = max(480, area.width() // 2)
        shown_height = shown_width * height // width
        left, top = area.right() - shown_width - 16, area.bottom() - shown_height - 16
        width, height = shown_width, shown_height
        win.setTitle("Test screen (smooth view)")
        win.setFlags(Qt.Window | Qt.CustomizeWindowHint | Qt.WindowTitleHint | Qt.WindowCloseButtonHint
                     | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus)
        win.setProperty("windowed", True)
        qt.setQuitOnLastWindowClosed(False)      # tick() reports the X to the app first
    count = {"frames": 0, "since": time.monotonic(), "shown": False, "error": ""}

    def frame(_):
        count["frames"] += 1
        if not count["shown"]:
            count["shown"] = True
            win.setX(left), win.setY(top), win.setWidth(width), win.setHeight(height)
            win.show()
            win.raise_()
            say(f"hwnd {int(win.winId())}")
            say("ready")
    screen.property("videoSink").videoFrameChanged.connect(frame)

    class Input(QObject):
        line = Signal(str)
        closed = Signal()
    box = Input()

    def take(line):
        state = json.loads(line)
        state["url"] = QUrl.fromLocalFile(state["path"]).toString()
        win.setProperty("msg", json.dumps(state))
    box.line.connect(take)
    box.closed.connect(qt.quit)

    def read():
        for line in sys.stdin:
            box.line.emit(line)
        box.closed.emit()

    def tick():
        if win.property("error") and not count["error"]:
            count["error"] = win.property("error")
            say("error " + count["error"].replace("\n", " "))
            qt.quit()
        length = time.monotonic() - count["since"]
        if count["shown"]:
            if windowed and win.property("userClosed"):
                say("userclosed")
                qt.quit()
                return
            if not windowed:
                win.raise_()             # stays above the Tk window that is behind it
            if length >= 3:
                say(f"fps {count['frames'] / length:.0f}")
                count.update(frames=0, since=time.monotonic())
    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(200)
    threading.Thread(target=read, daemon=True).start()
    qt.exec()
