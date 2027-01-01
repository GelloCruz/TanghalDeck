"""The AI Assistant as a floating button at the side; press it to open the conversation."""
import os
import re
import time
import uuid

from PySide6.QtCore import QSettings, QUrl, QEvent, QObject, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, QEasingCurve, Signal
from PySide6.QtGui import (QLinearGradient, QGuiApplication, QIcon, QPen, QColor, QKeySequence, QPainter, QPainterPath, QPixmap, QShortcut,
                           QTextDocument, QTextOption, QPalette, QAbstractTextDocumentLayout)
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QLabel, QMenu, QWidget,
                               QListView, QPlainTextEdit, QPushButton, QTextEdit, QStyle, QStyledItemDelegate, QToolButton,
                               QVBoxLayout)
from PySide6.QtMultimedia import QAudioInput, QAudioOutput, QMediaPlayer, QMediaCaptureSession, QMediaDevices, QMediaFormat, QMediaRecorder

import hulma_engine as engine
import hulma_hear
import hulma_pig
import hulma_voice
from hulma_jobs import Job

SPIN = 220                            # orbit speed, degrees per second
VOICE = "fil-PH-BlessicaNeural"       # for a male voice: "fil-PH-AngeloNeural"
HERE = os.path.dirname(os.path.abspath(__file__))


# Words the speech recognizer should expect.
HINT = "Taglish na usapan tungkol sa video editing: kumusta, tanggalin ang silence, gawing vertical, lagyan ng captions."


# Whisper tends to "hear" these when there is only silence or noise.
PHANTOMS = {"thank you", "thank you very much", "thanks for watching", "thank you for watching",
            "salamat sa panonood", "you", "bye"}


def clean_recording(path, folder, mic_name):
    """A louder WAV copy of the recording; raises if the microphone picked up almost nothing."""
    level = engine.ffmpeg("-i", path, "-af", "volumedetect", "-f", "null", "-")
    found = re.search(rb"max_volume: (-?[\d.]+) dB", level.stderr)
    if not found:
        raise RuntimeError("The recording could not be read.")
    peak = float(found.group(1))
    if peak < -40:
        raise RuntimeError(f'Almost no sound from "{mic_name}" ({peak:.0f} dB). '
                           "Right-click the mic button to choose another microphone.")
    louder = os.path.join(folder, "voice-clean.wav")
    if engine.ffmpeg("-i", path, "-af", f"volume={-1 - peak}dB", "-ac", "1", "-ar", "16000", louder).returncode:
        raise RuntimeError("The recording could not be read.")
    return louder


def mic_icon(color):
    picture = QPixmap(64, 64); picture.fill(Qt.transparent)
    p = QPainter(picture); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen); p.setBrush(QColor(color))
    p.drawRoundedRect(QRectF(23, 6, 18, 34), 9, 9)
    p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(color), 5, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(14, 14, 36, 36), 180 * 16, 180 * 16)
    p.drawLine(32, 50, 32, 58); p.drawLine(22, 58, 42, 58)
    p.end()
    return QIcon(picture)


GRADIENT = ("#6366f1", "#8b5cf6")          # your messages and the send button
QSS_GRADIENT = f"qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 {GRADIENT[0]},stop:1 {GRADIENT[1]})"


def shade(color, amount):
    """The colour a step away from the background: lighter on dark themes, darker on light ones."""
    base = QColor(color)
    target = 255 if base.lightness() < 128 else 0
    return QColor(*(round(v + (target - v) * amount) for v in (base.red(), base.green(), base.blue()))).name()


def send_icon():
    picture = QPixmap(64, 64); picture.fill(Qt.transparent)
    p = QPainter(picture); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("white"), 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawLine(32, 52, 32, 14); p.drawLine(16, 30, 32, 14); p.drawLine(48, 30, 32, 14)
    p.end()
    return QIcon(picture)


class Bubbles(QStyledItemDelegate):
    """You: gradient bubble on the right. Hulma: soft bubble with a picture. App notices: small centred text."""
    AVATAR, GAP, PAD = 28, 8, 12

    def __init__(self, view, accent, text):
        super().__init__(view)
        self.view, self.accent, self.text = view, QColor(accent), QColor(text)
        # Put hulma_avatar.png / me_avatar.png beside this file to use real pictures.
        self.pictures = {who: QPixmap(os.path.join(HERE, f"{who}_avatar.png")) for who in ("hulma", "me")}

    @staticmethod
    def notice(index):
        return not str(index.data() or "").startswith(("You:", "Hulma:", "AI:"))

    def parts(self, index):
        words = str(index.data() or "")
        mine = words.startswith("You:")
        for prefix in ("You:", "Hulma:", "AI:"):
            if words.startswith(prefix):
                words = words[len(prefix):].strip()
                break
        notice = self.notice(index)
        doc = QTextDocument()
        font = self.view.font()
        if notice:
            font.setPixelSize(11)
        doc.setDefaultFont(font); doc.setDocumentMargin(0)
        wrap = QTextOption(); wrap.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        if notice:
            wrap.setAlignment(Qt.AlignHCenter)
        doc.setDefaultTextOption(wrap)
        doc.setPlainText(words)
        room = self.view.viewport().width() - 12
        widest = max(120, int((room - self.AVATAR - self.GAP) * 0.88)) - 2 * self.PAD
        doc.setTextWidth(widest)
        if not notice:
            doc.setTextWidth(min(widest, int(doc.idealWidth()) + 1))
        return mine, doc

    def sizeHint(self, option, index):
        _, doc = self.parts(index)
        high = int(doc.size().height())
        high = high + 6 if self.notice(index) else max(high + 2 * self.PAD, self.AVATAR) + 6
        return QSize(self.view.viewport().width() - 12, high)

    def place_text(self, rect, mine, doc, index):
        """Top left corner of the words."""
        wide = int(doc.textWidth())
        if self.notice(index):
            return rect.left() + (rect.width() - wide) // 2, rect.top() + 3
        if mine:
            return rect.right() - wide - self.PAD, rect.top() + self.PAD
        return rect.left() + self.AVATAR + self.GAP + self.PAD, rect.top() + self.PAD

    # ----- the words sit in a read-only box so they can be highlighted -----
    def createEditor(self, parent, option, index):
        box = QTextEdit(parent)
        box.setReadOnly(True); box.setFrameShape(QFrame.NoFrame)
        box.setContextMenuPolicy(Qt.NoContextMenu)          # right-click reaches the chat's Copy menu
        box.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.document().setDocumentMargin(0)
        box.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        return box

    def setEditorData(self, box, index):
        mine, doc = self.parts(index)
        color = "#ffffff" if mine else self.text.name()
        font = doc.defaultFont()
        size = f"{font.pixelSize()}px" if font.pixelSize() > 0 else f"{font.pointSizeF()}pt"
        box.setStyleSheet(f"QTextEdit{{background:transparent;border:0;padding:0;color:{color};font-size:{size};"
                          "selection-background-color:#2563eb;selection-color:white}")
        box.setFont(font)
        box.setPlainText(doc.toPlainText())
        if self.notice(index):
            box.setAlignment(Qt.AlignHCenter)

    def setModelData(self, box, model, index):
        pass        # read-only: Qt would otherwise save the box as HTML over the message

    def updateEditorGeometry(self, box, option, index):
        mine, doc = self.parts(index)
        x, y = self.place_text(option.rect, mine, doc, index)
        box.setGeometry(x, y, int(doc.textWidth()) + 2, int(doc.size().height()) + 2)

    def paint(self, p, option, index):
        mine, doc = self.parts(index)
        r, notice = option.rect, self.notice(index)
        x, y = self.place_text(r, mine, doc, index)
        p.save()
        p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)

        if not notice:
            bubble = QRectF(x - self.PAD, r.top(), int(doc.textWidth()) + 2 * self.PAD,
                            int(doc.size().height()) + 2 * self.PAD)
            shape = QPainterPath(); shape.addRoundedRect(bubble, 16, 16)
            corner = QPainterPath()         # a tighter corner points at whoever is speaking
            corner.addRoundedRect(QRectF(bubble.right() - 20 if mine else bubble.left(),
                                         bubble.bottom() - 20, 20, 20), 5, 5)
            shape = shape.united(corner)
            if mine:
                fill = QLinearGradient(bubble.topLeft(), bubble.bottomRight())
                fill.setColorAt(0, QColor(GRADIENT[0])); fill.setColorAt(1, QColor(GRADIENT[1]))
                p.setPen(Qt.NoPen); p.setBrush(fill)
            else:
                p.setPen(QPen(QColor(128, 128, 128, 50), 1)); p.setBrush(QColor(128, 128, 128, 34))
            p.drawPath(shape)

        if not notice and not mine:
            face = QRect(r.left(), int(bubble.bottom()) - self.AVATAR, self.AVATAR, self.AVATAR)
            circle = QPainterPath(); circle.addEllipse(QRectF(face))
            picture = self.pictures["hulma"]
            if picture.isNull():
                fill = QLinearGradient(face.topLeft(), face.bottomRight())
                fill.setColorAt(0, QColor("#ec4899")); fill.setColorAt(1, QColor(GRADIENT[1]))
                p.fillPath(circle, fill)
                font = self.view.font(); font.setBold(True); p.setFont(font)
                p.setPen(Qt.white); p.drawText(face, Qt.AlignCenter, "H")
            else:
                p.save(); p.setClipPath(circle)
                p.drawPixmap(face, picture.scaled(face.size() * 3, Qt.KeepAspectRatioByExpanding,
                                                  Qt.SmoothTransformation))
                p.restore()

        if not (option.state & QStyle.State_Editing) and self.view.itemFromIndex(index) is not self.view.open_item:
            ink = QAbstractTextDocumentLayout.PaintContext()
            faded = QColor(self.text); faded.setAlpha(150)
            ink.palette.setColor(QPalette.Text, faded if notice else QColor("white") if mine else self.text)
            p.translate(x, y)
            doc.documentLayout().draw(p, ink)
        p.restore()


class ChatInput(QPlainTextEdit):
    """A message box that wraps and grows. Enter sends, Shift+Enter starts a new line."""
    returnPressed = Signal()

    def __init__(self, line, accent):
        super().__init__()
        self.setStyleSheet(f"QPlainTextEdit{{border:1px solid {line};border-radius:17px;padding:6px 12px}}"
                           f"QPlainTextEdit:focus{{border-color:{GRADIENT[1]}}}")
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.textChanged.connect(self.grow)
        self.grow()

    def text(self):
        return self.toPlainText()

    def setText(self, words):
        self.setPlainText(words)
        self.moveCursor(self.textCursor().MoveOperation.End)

    def grow(self):
        lines = max(1, min(5, int(self.document().size().height())))
        self.setFixedHeight(lines * self.fontMetrics().lineSpacing() + 22)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded if lines == 5 else Qt.ScrollBarAlwaysOff)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.grow()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not e.modifiers() & Qt.ShiftModifier:
            self.returnPressed.emit()
        else:
            super().keyPressEvent(e)


class Chat(QObject):
    heard = Signal(str, str)                  # words from a voice message, error
    spoken = Signal(int, str, str)            # reply number, audio file, error

    def __init__(self, ed, accent, panel, line, text):
        super().__init__(ed)
        self.ed, self.accent, self.unread = ed, accent, 0
        self.box = QFrame(ed); self.box.setObjectName("chat"); self.box.hide()
        raised = shade(panel, 0.06)
        self.box.setStyleSheet(
            f"QFrame#chat{{background:{panel};border:1px solid {shade(panel, 0.16)};border-radius:18px}}"
            "QFrame#chat QLabel{background:transparent;border:0}"
            "QFrame#chat QWidget#head{background:transparent}"
            f"QFrame#chat QFrame#rule{{background:{shade(panel, 0.10)};border:0}}"
            "QFrame#chat QListWidget{background:transparent;border:0;padding:0}"
            "QFrame#chat QListWidget::item,QFrame#chat QListWidget::item:selected{background:transparent}"
            f"QFrame#chat QToolButton#pill{{background:{raised};border:1px solid {shade(panel, 0.12)};"
            "border-radius:13px;padding:0 10px;min-height:26px;font-size:11px}"
            f"QFrame#chat QToolButton#pill:hover{{border-color:{GRADIENT[1]}}}"
            f"QFrame#chat QToolButton#pill:checked{{color:{text};border-color:{GRADIENT[0]}}}"
            f"QFrame#chat QPlainTextEdit{{background:{raised}}}")
        column = QVBoxLayout(self.box); column.setContentsMargins(14, 12, 14, 14); column.setSpacing(10)
        self.head = QWidget(); self.head.setObjectName("head"); self.head.setCursor(Qt.OpenHandCursor)
        self.head.setToolTip("Drag to move. Double-click to put it back.")
        head = QHBoxLayout(self.head); head.setContentsMargins(0, 0, 0, 0); column.addWidget(self.head)
        logo = QLabel("H"); logo.setFixedSize(34, 34); logo.setAlignment(Qt.AlignCenter)
        logo.setStyleSheet(f"QLabel{{background:{QSS_GRADIENT};color:white;border-radius:17px;"
                           "font-weight:700;font-size:15px}")
        names = QVBoxLayout(); names.setSpacing(0)
        title = QLabel("Hulma"); title.setStyleSheet("font-weight:700;font-size:14px")
        subtitle = QLabel("AI video editor"); subtitle.setStyleSheet(f"font-size:10px;color:{accent}")
        names.addWidget(title); names.addWidget(subtitle)
        close = QToolButton(); close.setText("✕"); close.setToolTip("Close"); close.clicked.connect(self.toggle)
        clear = QToolButton(); clear.setText("Clear")
        clear.setToolTip("Clear the screen. Hulma still remembers the conversation.")
        clear.clicked.connect(self.clear)
        self.player, self.output, self.turn = QMediaPlayer(self), QAudioOutput(self), 0
        self.player.setAudioOutput(self.output)
        self.spoken.connect(self.play)
        self.sound = QToolButton(); self.sound.setCheckable(True)
        self.sound.setToolTip("On: Hulma also reads replies aloud (needs internet). Off: text only.")
        self.sound.setChecked(QSettings("Hulma", "Editor").value("chat/voice", "on") == "on")
        self.sound.setText("Voice on" if self.sound.isChecked() else "Voice off")
        self.sound.toggled.connect(self.set_sound)
        for button in (self.sound, clear, close):
            button.setObjectName("pill"); button.setCursor(Qt.PointingHandCursor)
        head.addWidget(logo); head.addLayout(names); head.addStretch(); head.addWidget(self.sound); head.addWidget(clear); head.addWidget(close)
        rule = QFrame(); rule.setObjectName("rule"); rule.setFixedHeight(1); column.addWidget(rule)
        column.addWidget(ed.journal, 1)             # the same widgets, moved out of the AI Director tab
        old, ed.ask = ed.ask, ChatInput(line, accent)
        old.hide()
        ed.ask.returnPressed.connect(ed.command)
        self.mic_button = QToolButton()
        self.mic_button.setToolTip("Hold to talk, release to send. Right-click to choose the microphone.")
        self.mic_button.setContextMenuPolicy(Qt.CustomContextMenu)
        self.mic_button.customContextMenuRequested.connect(self.choose_mic)
        self.mic_button.setFixedSize(40, 40); self.mic_button.setIconSize(QSize(22, 22))
        self.mic_button.setCursor(Qt.PointingHandCursor)
        self.mic_button.setStyleSheet(f"QToolButton{{border:1px solid {line};border-radius:20px;padding:0}}"
                                      "QToolButton:pressed{background:#e5484d;border-color:#e5484d}")
        self.mic_button.setIcon(mic_icon(text))
        self.mic_button.pressed.connect(self.talk)
        self.mic_button.released.connect(self.release)
        self.mic_colors = (text, "#ffffff")
        self.started = self.held = 0.0
        self.recorder = None
        self.heard.connect(self.send_voice)
        row = QHBoxLayout(); column.addLayout(row)
        self.send_button = QToolButton(); self.send_button.setToolTip("Send (Enter)")
        self.send_button.setFixedSize(40, 40); self.send_button.setIconSize(QSize(20, 20))
        self.send_button.setIcon(send_icon()); self.send_button.setCursor(Qt.PointingHandCursor)
        self.send_button.setStyleSheet(f"QToolButton{{background:{QSS_GRADIENT};border:0;border-radius:20px;padding:0}}")
        self.send_button.clicked.connect(ed.ask.returnPressed.emit)
        row.setSpacing(8); row.addWidget(ed.ask, 1)
        row.addWidget(self.mic_button, 0, Qt.AlignBottom); row.addWidget(self.send_button, 0, Qt.AlignBottom)
        ed.journal.setSpacing(4)
        ed.journal.setSelectionMode(QAbstractItemView.NoSelection)
        ed.journal.setResizeMode(QListView.Adjust)
        ed.journal.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        ed.journal.open_item = None               # the one message opened for highlighting
        ed.journal.setEditTriggers(QAbstractItemView.NoEditTriggers)
        ed.journal.setItemDelegate(Bubbles(ed.journal, accent, text))
        ed.journal.itemDoubleClicked.connect(self.select_text)
        self.layout_soon = QTimer(self); self.layout_soon.setSingleShot(True)
        self.layout_soon.timeout.connect(self.relayout)
        ed.journal.model().dataChanged.connect(lambda *_: self.layout_soon.start(0))
        ed.journal.setContextMenuPolicy(Qt.CustomContextMenu)
        ed.journal.customContextMenuRequested.connect(self.message_menu)

        self.button = QPushButton(ed); self.button.setFocusPolicy(Qt.NoFocus)
        self.button.setCursor(Qt.PointingHandCursor)
        self.button.setStyleSheet("QPushButton{background:transparent;border:0;padding:0;min-width:0;min-height:0}")
        self.badge = QLabel(self.button); self.badge.hide()           # unread count
        self.badge.setAlignment(Qt.AlignCenter); self.badge.setFixedSize(22, 22)
        self.badge.setStyleSheet("background:#e5484d;color:white;border-radius:11px;font-weight:700")
        self.clock = QTimer(self); self.clock.timeout.connect(self.draw_pig)
        self.hover = QVariantAnimation(self); self.hover.setDuration(350)
        self.hover.setEasingCurve(QEasingCurve.OutCubic)
        self.hover.valueChanged.connect(self.animate)
        self.level = self.angle = self.last = self.intro_end = 0.0
        self.button.setFixedSize(96, 96); self.button.setIconSize(QSize(96, 96))
        self.show_logo()
        store = QSettings("Hulma", "Editor")
        self.spots = {key: store.value(f"chat/{key}_logo") for key in ("button",)}
        self.grab, self.dragged = None, False
        self.button.installEventFilter(self); self.head.installEventFilter(self)
        self.button.setToolTip("Hulma (Ctrl+J). Drag to move.")
        self.button.clicked.connect(lambda: None if self.dragged else self.toggle())
        QShortcut(QKeySequence("Ctrl+J"), ed, self.toggle)

        self.peek = QLabel(ed); self.peek.setWordWrap(True); self.peek.hide()   # newest message while closed
        self.peek.setStyleSheet(f"background:{panel};color:{text};border:1px solid {line};border-radius:10px;padding:8px")
        self.peek.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.fade = QTimer(self); self.fade.setSingleShot(True); self.fade.timeout.connect(self.peek.hide)

        ed.journal.model().rowsInserted.connect(self.added)
        ed.installEventFilter(self)
        self.button.show(); self.place()
        QTimer.singleShot(400, self.spin_on_open)
        self.guard = QTimer(self); self.guard.timeout.connect(self.keep_visible); self.guard.start(1000)

    # ----- spoken replies -----
    def hush(self):
        self.turn += 1                        # also drops a reply that is still being prepared
        self.player.stop()

    def set_sound(self, on):
        self.sound.setText("Voice on" if on else "Voice off")
        QSettings("Hulma", "Editor").setValue("chat/voice", "on" if on else "off")
        if not on:
            self.hush()

    # ----- layout -----
    def relayout(self):
        """Bubble heights depend on the words and the width; work them out again."""
        journal = self.ed.journal
        journal.doItemsLayout()
        journal.scrollToBottom()

    def select_text(self, item):
        """Double-click a message to highlight part of it."""
        journal = self.ed.journal
        if journal.open_item is not None:
            journal.closePersistentEditor(journal.open_item)
        journal.open_item = item
        journal.openPersistentEditor(item)

    # ----- copy -----
    def copy(self, item):
        words = re.sub(r"^(You|Hulma|AI):\s*", "", item.text())
        QGuiApplication.clipboard().setText(words)

    def copy_all(self):
        journal = self.ed.journal
        lines = (journal.item(i).text() for i in range(journal.count()))
        QGuiApplication.clipboard().setText("\n".join(
            x if x.startswith(("You:", "Hulma:")) else f"Hulma: {x}" for x in lines))

    def message_menu(self, at):
        item = self.ed.journal.itemAt(at)
        if not item:
            return
        menu = QMenu(self.ed.journal)
        menu.addAction("Copy message", lambda: self.copy(item))
        menu.addAction("Copy whole conversation", self.copy_all)
        menu.exec(self.ed.journal.viewport().mapToGlobal(at))

    def speak(self, words):
        if not words or not self.sound.isChecked():
            return
        self.hush()
        turn, job = self.turn, Job()
        path = os.path.join(self.ed.tmp, f"reply-{uuid.uuid4().hex}.mp3")

        def work():
            try:
                hulma_voice.say(words, VOICE, "+0%", "+0Hz", path)
                job.post(self.spoken.emit, turn, path, "")
            except Exception as error:
                job.post(self.spoken.emit, turn, "", str(error))
        job.start(work)

    def play(self, turn, path, error):
        if turn != self.turn:
            return
        if error:
            return self.ed.log(f"I could not speak the reply: {error}")
        self.player.setSource(QUrl.fromLocalFile(path))
        self.player.play()

    def clear(self):
        self.hush()
        self.ed.journal.open_item = None
        self.ed.journal.clear()               # only the screen; the assistant keeps its own history
        self.unread = 0
        self.badge.hide()
        self.peek.hide()

    # ----- voice message -----
    def microphone(self):
        wanted = QSettings("Hulma", "Editor").value("chat/microphone", "")
        return next((d for d in QMediaDevices.audioInputs() if d.description() == wanted),
                    QMediaDevices.defaultAudioInput())

    def choose_mic(self, at):
        menu, current = QMenu(self.mic_button), self.microphone().description()
        for device in QMediaDevices.audioInputs():
            name = device.description()
            action = menu.addAction(name)
            action.setCheckable(True); action.setChecked(name == current)
            action.triggered.connect(lambda _=False, n=name: QSettings("Hulma", "Editor").setValue("chat/microphone", n))
        menu.exec(self.mic_button.mapToGlobal(at))

    def talk(self):
        ed = self.ed
        if QMediaDevices.defaultAudioInput().isNull():
            return ed.log("No microphone found.")
        if not self.recorder:
            self.session, self.mic = QMediaCaptureSession(self), QAudioInput(self)
            self.recorder = QMediaRecorder(self)
            self.session.setAudioInput(self.mic); self.session.setRecorder(self.recorder)
            kind = QMediaFormat(QMediaFormat.Mpeg4Audio); kind.setAudioCodec(QMediaFormat.AudioCodec.AAC)
            self.recorder.setMediaFormat(kind)
            self.recorder.setQuality(QMediaRecorder.HighQuality)
            self.recorder.recorderStateChanged.connect(self.recorded)
            self.recorder.errorOccurred.connect(lambda _, why: ed.log(f"Could not record: {why}"))
        self.hush()                           # do not record Hulma's own voice
        ed.player.pause()                     # so the video's sound is not recorded
        device = self.microphone()
        self.mic_name = device.description()
        self.mic.setDevice(device)
        self.recorder.setOutputLocation(QUrl.fromLocalFile(os.path.join(ed.tmp, f"voice-{uuid.uuid4().hex}.m4a")))
        self.started = time.monotonic()
        self.recorder.record()
        self.mic_button.setIcon(mic_icon(self.mic_colors[1]))

    def release(self):
        self.mic_button.setIcon(mic_icon(self.mic_colors[0]))
        if self.recorder and self.started:
            self.held, self.started = time.monotonic() - self.started, 0.0
            self.recorder.stop()

    def recorded(self, state):
        if state != QMediaRecorder.StoppedState:
            return
        path = self.recorder.actualLocation().toLocalFile()
        if not os.path.isfile(path):
            return
        if self.held < 0.6:                   # a click, not a message: silence gets misheard
            os.remove(path)
            return self.ed.log("Hold the mic while you talk, then release.")
        self.mic_button.setEnabled(False)
        folder, job, mic_name = self.ed.tmp, Job(), self.mic_name

        def work():
            try:
                sound = clean_recording(path, folder, mic_name)
                found = hulma_hear.words(sound, 0, 120, folder, HINT)     # up to 2 minutes
                words = " ".join(w for _, _, w in found)
                if re.sub(r"[^a-z ]", "", words.lower()).strip() in PHANTOMS:
                    words = ""
                job.post(self.heard.emit, words, "")
            except Exception as error:
                job.post(self.heard.emit, "", str(error))
            finally:
                if os.path.exists(path):
                    os.remove(path)
        job.start(work)

    def send_voice(self, words, error):
        self.mic_button.setEnabled(True)
        if error or not words:
            return self.ed.log(f"I could not understand the voice message. {error or 'No speech was heard.'}")
        typed = self.ed.ask.text().strip()
        self.ed.ask.setText(f"{typed} {words}".strip())
        self.ed.ask.returnPressed.emit()      # send it right away

    def animate(self, level):
        """Hover starts the orbit; only the clock below moves it, so the speed never changes."""
        self.level = level
        if level > 0:
            self.turn_orbit()

    def turn_orbit(self):
        if not self.clock.isActive():
            self.last = time.monotonic()
            self.clock.start(16)

    def draw_pig(self):
        now = time.monotonic()
        angle = self.angle + SPIN * min(now - self.last, .05)     # degrees by real time passed
        self.last = now
        if angle >= 360 and now >= self.intro_end and not self.button.underMouse():
            angle = 0                                             # finish the turn, then rest
            self.clock.stop()
        self.angle = angle % 360
        self.show_logo()

    def show_logo(self):
        self.button.setIcon(QIcon(hulma_pig.frame(self.angle, 208)))

    def spin_on_open(self):
        self.intro_end = time.monotonic() + 2.5
        self.turn_orbit()

    def keep_visible(self):
        """Panels built or moved later must not bury the button."""
        self.button.show()
        for widget in (self.box, self.peek, self.button):
            widget.raise_()

    def added(self, _parent, first, last):
        items = [self.ed.journal.item(i) for i in range(first, last + 1)]
        for item in items:
            if item.text().startswith("Hulma:"):
                self.speak(item.text()[len("Hulma:"):].strip())
        self.layout_soon.start(0)
        if self.box.isVisible():
            return
        self.unread += len(items)
        self.badge.setText(str(min(self.unread, 99))); self.badge.show()
        words = items[-1].text()
        self.peek.setText(words if len(words) < 140 else words[:137] + "…")
        self.peek.show(); self.place(); self.fade.start(4000)

    def toggle(self):
        opening = not self.box.isVisible()
        self.box.setVisible(opening)
        if opening:
            self.unread = 0
            self.badge.hide()
            self.peek.hide(); self.place()
            self.relayout(); self.ed.ask.setFocus()

    def place(self):
        W, H = self.ed.width(), self.ed.height()
        self.put(self.button, "button", W - self.button.width() - 8, H - self.button.height() - 78)
        wide, high = min(400, W - 40), min(560, H - 200)
        self.box.resize(wide, high)
        self.follow()
        self.peek.setFixedWidth(260); self.peek.adjustSize()
        left = self.button.x() - 264                      # the newest message stays beside the pig
        self.peek.move(left if left >= 0 else self.button.x() + self.button.width() + 4,
                       self.button.y() + 56 - self.peek.height() // 2)
        for widget in (self.box, self.peek, self.button):
            widget.raise_()

    def follow(self):
        """The conversation goes wherever the pig is: above it, or beside it when there is no room."""
        pig, box = self.button.geometry(), self.box
        W, H = self.ed.width(), self.ed.height()
        x, y = pig.x() + pig.width() - box.width(), pig.y() - box.height() - 6
        if y < 0:
            y = pig.y() + pig.height() - box.height()
            x = pig.x() - box.width() - 6
            if x < 0:
                x = pig.x() + pig.width() + 6
        box.move(max(0, min(x, W - box.width())), max(0, min(y, H - box.height())))

    def put(self, widget, key, x, y):
        """Where it was dragged to, else its usual corner; always inside the window."""
        if self.spots[key] is not None:
            x, y = self.spots[key].x(), self.spots[key].y()
        widget.move(max(0, min(x, self.ed.width() - widget.width())),
                    max(0, min(y, self.ed.height() - widget.height())))

    def drag(self, obj, e):
        key, widget = "button", self.button          # dragging the title bar moves the pig too
        kind = e.type()
        if kind == QEvent.MouseButtonPress and e.button() == Qt.LeftButton:
            start = e.globalPosition().toPoint()
            self.grab, self.dragged = (start, widget.pos()), False
        elif kind == QEvent.MouseMove and self.grab and e.buttons() & Qt.LeftButton:
            moved = e.globalPosition().toPoint() - self.grab[0]
            if self.dragged or moved.manhattanLength() > 6:
                self.dragged = True
                self.spots[key] = self.grab[1] + moved
                self.place()
        elif kind == QEvent.MouseButtonRelease and self.grab:
            self.grab = None
            if self.dragged:
                QSettings("Hulma", "Editor").setValue(f"chat/{key}_logo", widget.pos())
                self.spots[key] = widget.pos()
        elif kind == QEvent.MouseButtonDblClick and obj is self.head:
            self.spots[key] = None
            QSettings("Hulma", "Editor").remove(f"chat/{key}_logo")
            self.place()

    def eventFilter(self, obj, e):
        if obj is self.button or obj is self.head:
            self.drag(obj, e)
        if obj is self.head:
            return False
        if obj is self.button:
            if e.type() in (QEvent.Enter, QEvent.Leave):
                self.hover.stop()
                self.hover.setStartValue(self.level)
                self.hover.setEndValue(1.0 if e.type() == QEvent.Enter else 0.0)
                self.hover.start()
            return False
        if e.type() in (QEvent.Resize, QEvent.Show):
            self.place()
        return False
