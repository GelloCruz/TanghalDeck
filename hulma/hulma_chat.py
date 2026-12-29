"""The AI Assistant as a floating button at the side; press it to open the conversation."""
import os
import re
import time
import uuid

from PySide6.QtCore import QSettings, QUrl, QEvent, QObject, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, QEasingCurve, Signal
from PySide6.QtGui import (QGuiApplication, QIcon, QPen, QColor, QKeySequence, QPainter, QPainterPath, QPixmap, QShortcut,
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


class Bubbles(QStyledItemDelegate):
    """Draws each journal line as a chat bubble with a profile picture."""
    AVATAR, GAP, PAD = 30, 8, 10

    def __init__(self, view, accent, text):
        super().__init__(view)
        self.view, self.accent, self.text = view, QColor(accent), QColor(text)
        # Put hulma_avatar.png / me_avatar.png beside this file to use real pictures.
        self.pictures = {who: QPixmap(os.path.join(HERE, f"{who}_avatar.png")) for who in ("hulma", "me")}

    def parts(self, index):
        words = str(index.data() or "")
        mine = words.startswith("You:")
        for prefix in ("You:", "Hulma:", "AI:"):
            if words.startswith(prefix):
                words = words[len(prefix):].strip()
                break
        doc = QTextDocument()
        doc.setDefaultFont(self.view.font()); doc.setDocumentMargin(0)
        wrap = QTextOption(); wrap.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(wrap)
        doc.setPlainText(words)
        widest = max(120, int((self.view.viewport().width() - self.AVATAR - self.GAP) * 0.82)) - 2 * self.PAD
        doc.setTextWidth(widest)
        doc.setTextWidth(min(widest, int(doc.idealWidth()) + 1))
        return mine, doc

    def sizeHint(self, option, index):
        _, doc = self.parts(index)
        high = int(doc.size().height()) + 2 * self.PAD
        return QSize(self.view.viewport().width() - 12, max(high, self.AVATAR) + 4)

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
        color = "#111111" if mine else self.text.name()
        font = self.view.font()
        size = f"{font.pixelSize()}px" if font.pixelSize() > 0 else f"{font.pointSizeF()}pt"
        box.setStyleSheet(f"QTextEdit{{background:transparent;border:0;padding:0;color:{color};font-size:{size};"
                          "selection-background-color:#2563eb;selection-color:white}")
        box.setFont(font)
        box.setPlainText(doc.toPlainText())

    def updateEditorGeometry(self, box, option, index):
        mine, doc = self.parts(index)
        r, wide = option.rect, int(doc.textWidth()) + 2 * self.PAD
        left = r.right() - self.AVATAR - self.GAP - wide if mine else r.left() + self.AVATAR + self.GAP
        box.setGeometry(left + self.PAD, r.top() + self.PAD, int(doc.textWidth()) + 2, int(doc.size().height()) + 2)

    def paint(self, p, option, index):
        mine, doc = self.parts(index)
        r, size = option.rect, self.AVATAR
        wide, high = int(doc.textWidth()) + 2 * self.PAD, int(doc.size().height()) + 2 * self.PAD
        face = QRect(r.right() - size if mine else r.left(), r.top() + max(high, size) - size, size, size)
        left = face.left() - self.GAP - wide if mine else face.right() + 1 + self.GAP
        bubble = QRectF(left, r.top(), wide, high)

        p.save()
        p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        p.setBrush(self.accent if mine else QColor(128, 128, 128, 55))
        p.drawRoundedRect(bubble, 16, 16)

        picture = self.pictures["me" if mine else "hulma"]
        circle = QPainterPath(); circle.addEllipse(QRectF(face))
        if picture.isNull():
            p.fillPath(circle, QColor("#5b6cff" if mine else "#d9468f"))
            font = self.view.font(); font.setBold(True); p.setFont(font)
            p.setPen(Qt.white); p.drawText(face, Qt.AlignCenter, "Ako" if mine else "H")
        else:
            p.save(); p.setClipPath(circle)
            p.drawPixmap(face, picture.scaled(face.size() * 3, Qt.KeepAspectRatioByExpanding,
                                              Qt.SmoothTransformation))
            p.restore()

        if not (option.state & QStyle.State_Editing) and self.view.itemFromIndex(index) is not self.view.open_item:
            ink = QAbstractTextDocumentLayout.PaintContext()
            ink.palette.setColor(QPalette.Text, QColor("#111111") if mine else self.text)
            p.translate(left + self.PAD, r.top() + self.PAD)
            doc.documentLayout().draw(p, ink)
        p.restore()


class ChatInput(QPlainTextEdit):
    """A message box that wraps and grows. Enter sends, Shift+Enter starts a new line."""
    returnPressed = Signal()

    def __init__(self, line, accent):
        super().__init__()
        self.setStyleSheet(f"QPlainTextEdit{{border:1px solid {line};border-radius:16px;padding:4px 8px}}"
                           f"QPlainTextEdit:focus{{border-color:{accent}}}")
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
        self.box.setStyleSheet(f"QFrame#chat{{background:{panel};border:1px solid {accent};border-radius:14px}}"
                               f"QListWidget{{border:1px solid {line};border-radius:8px}}")
        column = QVBoxLayout(self.box); column.setContentsMargins(12, 10, 12, 12); column.setSpacing(8)
        self.head = QWidget(); self.head.setCursor(Qt.OpenHandCursor)
        self.head.setToolTip("Drag to move. Double-click to put it back.")
        head = QHBoxLayout(self.head); head.setContentsMargins(0, 0, 0, 0); column.addWidget(self.head)
        title = QLabel("⠿  Hulma"); title.setStyleSheet(f"font-weight:700;color:{accent}")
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
        head.addWidget(title); head.addStretch(); head.addWidget(self.sound); head.addWidget(clear); head.addWidget(close)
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
        row.addWidget(ed.ask, 1); row.addWidget(self.mic_button, 0, Qt.AlignBottom)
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
        self.level = 0.0
        self.button.setFixedSize(96, 104); self.button.setIconSize(QSize(96, 104))
        self.animate(0.0)
        store = QSettings("Hulma", "Editor")
        self.spots = {key: store.value(f"chat/{key}_spot") for key in ("button",)}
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
        """0 is sitting, 1 is standing and waving."""
        self.level = level
        if level > 0 and not self.clock.isActive():
            self.clock.start(33)
        elif level == 0:
            self.clock.stop()
        self.draw_pig()

    def draw_pig(self):
        picture = hulma_pig.frame(self.level, time.monotonic(), 208)
        self.button.setIcon(QIcon(picture))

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
        wide, high = min(370, W - 40), min(480, H - 260)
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
                QSettings("Hulma", "Editor").setValue(f"chat/{key}_spot", widget.pos())
                self.spots[key] = widget.pos()
        elif kind == QEvent.MouseButtonDblClick and obj is self.head:
            self.spots[key] = None
            QSettings("Hulma", "Editor").remove(f"chat/{key}_spot")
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
