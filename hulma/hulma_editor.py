"""Hulma AI Editor: the video editor opened from the dashboard. The analysis and export are in hulma_engine."""
import html
import itertools, os, re, shutil, sys, tempfile, threading, time
import numpy as np
from PySide6.QtCore import QPropertyAnimation, QEasingCurve, Qt, QUrl, QSize, QRectF, QPointF, QTimer, QElapsedTimer, QEvent, Signal, QObject
from PySide6.QtCore import QLoggingCategory
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QKeySequence, QShortcut)
from PySide6.QtWidgets import *
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
import hulma_studio as studio
import hulma_text
import hulma_headers
import hulma_ai_panel
import hulma_crew
import hulma_chat
import hulma_setup
import hulma_assistant
import hulma_dragdrop
import hulma_link
from hulma_uploads import TaskStack
from hulma_jobs import Job, Cancelled
import hulma_cards
import hulma_t2v
import hulma_voice
import hulma_deadair
import hulma_tidy
import hulma_gap
import hulma_cleanaudio
import hulma_volume
import hulma_autocaption
import hulma_textremove
import hulma_engine as engine
import hulma_extras as extras
import hulma_more as more_tools
import hulma_project as project
import hulma_effects as effects
import hulma_tracks as tracks
import hulma_plus as plus
import hulma_keys
import hulma_pip
import hulma_style
import hulma_adv
import hulma_layout
import hulma_agent
import hulma_target as target
import hulma_ai_analysis
import hulma_ai_vision
import hulma_storyboard
import hulma_intelligent_edit
import hulma_ai_polish
import hulma_ai_suite
import hulma_creative_library
import hulma_project_intelligence
import hulma_production_intelligence
import hulma_smart
import hulma_shorts
import hulma_pro
import hulma_creative_suite
import hulma_master_director
import hulma_creative_director
import hulma_autonomous_director
from hulma_engine import length, clock

BG, PANEL, RAISED, LINE = "#121110", "#1b1917", "#26231f", "#35302a"
TEXT, DIM, AMBER, TEAL, RED = "#f1ebe2", "#978d80", "#f2a93b", "#3fb8a6", "#e5604d"
# these two Qt notices are harmless (screen scaling was already set; which FFmpeg is used)
QLoggingCategory.setFilterRules("qt.qpa.window=false\nqt.multimedia.ffmpeg.info=false")

ACCENT_TEXT = "#171717"
ACCENT = AMBER
CHECKED = "#3a3128"


def app_theme():
    """Colours of the theme currently selected in Tanghal Deck (None if unavailable)."""
    try:
        app = sys.modules.get("__main__")
        if not hasattr(app, "THEMES"):
            import display_control as app
        return app.THEMES[app.theme_name(app.Settings(app.SETTINGS_FILE).get("theme"))]
    except Exception as error:
        print("Hulma theme:", error)
        return None


_theme = app_theme()
if _theme:
    BG, PANEL, RAISED, LINE = _theme["BG"], _theme["CARD"], _theme["BTN"], _theme["BORDER"]
    TEXT, DIM, CHECKED = _theme["FG"], _theme["MUTED"], _theme["ROW_CUR"]
    # AMBER = readable accent for lines and labels, ACCENT = accent fill for buttons
    AMBER, ACCENT, ACCENT_TEXT = _theme["ACCENT_TXT"], _theme["ACCENT"], _theme["ON_ACCENT"]

STYLE = f"""
QWidget{{background:{PANEL};color:{TEXT};font-size:12px}}
QMainWindow,QWidget#root{{background:{BG}}}
QFrame#panel{{background:{PANEL};border:1px solid {LINE};border-radius:10px}}
QFrame#panel QLabel{{border:0;background:transparent}}
QFrame#separator{{background:{LINE};border:0}}
QLabel#heading{{color:{DIM};font-size:11px;font-weight:700}}
QPushButton{{background:{RAISED};border:1px solid {LINE};border-radius:6px;padding:5px 12px}}
QPushButton:hover{{border-color:{AMBER}}}
QPushButton:checked{{background:{ACCENT};color:{ACCENT_TEXT};border-color:{ACCENT}}}
QPushButton:disabled{{color:{DIM}}}
QPushButton#section{{text-align:left;font-weight:700;background:{RAISED}}}
QPushButton#item{{text-align:left;background:transparent;border-color:transparent}}
QPushButton#item:hover{{background:{RAISED}}}
QPushButton#primary{{background:{ACCENT};color:{ACCENT_TEXT};font-weight:700;border-color:{AMBER}}}
QPushButton#primary:disabled{{background:{RAISED};color:{DIM};border-color:{LINE}}}
QLineEdit,QComboBox,QSpinBox,QListWidget{{background:{BG};border:1px solid {LINE};border-radius:8px;padding:5px}}
QListWidget::item{{border-radius:6px;padding:4px}}
QListWidget::item:selected{{background:{RAISED};color:{TEXT}}}
QTabWidget::pane{{border:0}}
QTabBar::tab{{background:transparent;color:{DIM};padding:8px 9px;border-bottom:2px solid transparent}}
QTabBar::tab:selected{{color:{TEXT};border-bottom:2px solid {AMBER}}}
QSlider::groove:horizontal{{height:4px;background:{LINE};border-radius:2px}}
QSlider::sub-page:horizontal{{background:{AMBER};border-radius:2px}}
QSlider::handle:horizontal{{width:12px;margin:-5px 0;border-radius:6px;background:{TEXT}}}
QScrollArea{{border:0}} QScrollBar:vertical{{width:10px;background:{BG}}} QScrollBar::handle:vertical{{background:{LINE};border-radius:5px;min-height:24px}} QScrollBar:horizontal{{height:10px;background:{BG}}}
QScrollBar::handle:horizontal{{background:{LINE};border-radius:5px;min-width:30px}}
QSplitter::handle{{background:{LINE};border-radius:3px}}
QSplitter::handle:hover{{background:{AMBER}}}
QTabWidget{{min-width:0;min-height:0}}
QPushButton{{min-height:28px}}
QComboBox,QSpinBox,QLineEdit{{min-height:26px}}
QListWidget{{outline:0}}
"""


def icon(name, color=TEXT):
    """Small line icons drawn here, so they look the same on every PC."""
    pix = QPixmap(40, 40)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(2, 2)
    p.setPen(QPen(QColor(color), 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

    def path(*points):
        p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))

    def solid(*points):
        p.setBrush(QColor(color))
        p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))

    if name == "play":
        solid((6, 4), (16, 10), (6, 16))
    elif name == "pause":
        p.fillRect(QRectF(5, 4, 3.5, 12), QColor(color)); p.fillRect(QRectF(11.5, 4, 3.5, 12), QColor(color))
    elif name in ("prev", "next"):
        if name == "prev":
            p.translate(20, 0); p.scale(-1, 1)
        solid((4, 5), (12, 10), (4, 15)); path((15, 5), (15, 15))
    elif name == "cut":
        p.drawEllipse(QPointF(5.5, 14.5), 2.5, 2.5); p.drawEllipse(QPointF(14.5, 14.5), 2.5, 2.5)
        path((7, 12.5), (14, 3)); path((13, 12.5), (6, 3))
    elif name == "trash":
        path((4, 6), (16, 6)); path((8, 6), (8, 3.5), (12, 3.5), (12, 6)); path((5.5, 6), (6.5, 17), (13.5, 17), (14.5, 6))
    elif name == "undo":
        path((8, 4), (4, 8), (8, 12)); path((4, 8), (13, 8), (16, 11), (16, 14), (13, 16), (9, 16))
    elif name == "redo":
        path((12, 4), (16, 8), (12, 12)); path((16, 8), (7, 8), (4, 11), (4, 14), (7, 16), (11, 16))
    elif name == "plus":
        path((10, 4), (10, 16)); path((4, 10), (16, 10))
    p.end()
    return QIcon(pix)


def qimage(array):
    h, w = array.shape[:2]
    return QImage(np.ascontiguousarray(array).data, w, h, w * 3, QImage.Format_RGB888).copy()


def text_picture(text, w, h, font="Arial", style=None):
    if style and style.get("fx"):                  # a design from the Text tab
        return hulma_text.render(text, w, h, font, style)
    img = QImage(w, h, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    k = min(w, h) / 1080
    p.scale(k, k)
    w, h = w / k, h / k
    f = QFont(font)
    f.setBold(True)
    f.setPixelSize(64)
    p.setFont(f)
    style = style or {}
    area, flags = QRectF(60, 0, w - 120, h - 80), Qt.AlignHCenter | Qt.AlignBottom | Qt.TextWordWrap
    outline, back = style.get("outline"), style.get("bg")
    if back:
        fill = QColor(back); fill.setAlpha(185)
        p.setPen(Qt.NoPen); p.setBrush(fill)
        words = QFontMetricsF(f, img).boundingRect(area, int(flags), text)
        p.drawRoundedRect(words.adjusted(-18, -8, 18, 8), 12, 12)
    if outline:
        edges = [(x, y, outline) for x in (-3, 0, 3) for y in (-3, 0, 3) if x or y]
    else:
        edges = [] if back else [(3, 3, "#000000")]
    for x, y, color in [*edges, (0, 0, style.get("color", "#ffffff"))]:
        p.setPen(QColor(color))
        p.drawText(area.translated(x, y), flags, text)
    p.end()
    return img


TAGS = (r"html|head|body|div|span|p|br|hr|b|i|u|s|em|strong|a|ul|ol|li|h[1-6]|table|thead|tbody|tr|td|th|"
        r"pre|code|font|center|img|meta|title|link|blockquote|section|article|header|footer|nav|button|input|form|label|sup|sub|small|big|mark|think")


def plain_reply(text):
    """The chat shows plain text, so HTML from an AI model or a server error page is turned into words."""
    text = re.sub(r"(?is)<(style|script|think)\b.*?</\1\s*>", "", text)
    if not re.search(rf"(?i)<!doctype|</?(?:{TAGS})(?=[\s/>])[^<>]*>", text):
        return text
    text = re.sub(r"(?i)<br\s*/?>|</(p|div|li|tr|h[1-6]|ul|ol|pre|title)\s*>", "\n", text)
    text = re.sub(r"(?i)<li(?=[\s>])[^<>]*>", "• ", text)
    text = re.sub(rf"(?i)<!doctype[^>]*>|<!--[\s\S]*?-->|</?(?:{TAGS})(?=[\s/>])[^<>]*>", "", text)
    text = re.sub(r"[ \t]+\n", "\n", html.unescape(text))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    if text.startswith("Hulma:") or not text:
        return text or "Hulma: (empty reply)"
    return text


class Stage(QWidget):
    """The preview. It draws each frame with the clip's colour, framing, title and fades."""

    def __init__(self, editor):
        super().__init__()
        self.ed, self.frame, self.cache = editor, None, None
        self.drag_ = more_tools.Drag(self)
        self.ghost = None               # (design, x, y) of a text being dragged over the picture

    def mousePressEvent(self, e):
        self.drag_.press(e)

    def mouseMoveEvent(self, e):
        self.drag_.move(e)

    def mouseReleaseEvent(self, e):
        clip_moved = self.drag_.state is not None and self.drag_.picked is self.ed.clip()
        self.drag_.release(e)
        if clip_moved:
            self.ed.fx.record()
        self.setMinimumSize(320, 180)

    def show_frame(self, video_frame):
        image = video_frame.toImage()
        if image.isNull():
            return
        if image.width() > 960:
            image = image.scaledToWidth(960, Qt.SmoothTransformation)
        self.frame = image.convertToFormat(QImage.Format_RGB888)
        self.refresh()

    def refresh(self):
        self.cache = None
        self.update()

    def graded(self, c):
        if (c["bright"], c["contrast"], c["sat"], c["warmth"]) == (0, 1, 1, 0):
            return effects.keyed(self.frame, c) if c["chroma"] else self.frame
        h, w, stride = self.frame.height(), self.frame.width(), self.frame.bytesPerLine()
        rgb = np.frombuffer(self.frame.constBits(), np.uint8, h * stride).reshape(h, stride)[:, :w * 3].reshape(h, w, 3)
        tables = engine.tone_table(c)
        out = np.stack([tables[i][rgb[..., i]] for i in range(3)], axis=-1).astype(np.float32)
        if c["sat"] != 1:
            out = np.clip(out @ engine.saturation_matrix(c["sat"]).T.astype(np.float32), 0, 255)
        image = qimage(out.astype(np.uint8))
        if not c["chroma"]:
            return image
        mask = effects.keyed(self.frame, c)             # key on the original colours, as the export does
        image = image.convertToFormat(QImage.Format_RGBA8888)
        image.setAlphaChannel(mask.convertToFormat(QImage.Format_Alpha8))
        return image

    def paintEvent(self, event):
        self.paint_picture(event)
        if self is not getattr(self.ed, "stage", None):
            return                                  # thumbnails stay clean
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        hulma_cards.paint_badges(p, self.ed)
        if self.ghost:
            t, x, y = self.ghost
            W, H = self.ed.canvas
            unit = min(self.width() / W, self.height() / H)
            p.translate((self.width() - W * unit) / 2, (self.height() - H * unit) / 2)
            p.scale(unit, unit)
            v = hulma_text.values(t, W, H, (x, y))
            p.translate(W / 2 + v["x"], H / 2 + v["y"]); p.scale(v["scale"], v["scale"])
            p.setOpacity(.75)
            p.drawImage(-W // 2, -H // 2, self.ed.text_picture(v["text"], W, H, v.get("font", "Arial"), v))

    def paint_picture(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(BG))
        W, H = self.ed.canvas
        unit = min(self.width() / W, self.height() / H)
        p.translate((self.width() - W * unit) / 2, (self.height() - H * unit) / 2)
        p.scale(unit, unit)
        p.fillRect(0, 0, W, H, QColor("#000000"))
        p.setClipRect(0, 0, W, H)
        c = self.ed.clip()
        if not c and not self.ed.layers:
            f = p.font(); f.setPixelSize(int(20 / max(unit, .01))); p.setFont(f)
            p.setPen(QColor(DIM))
            p.drawText(QRectF(0, 0, W, H), Qt.AlignCenter | Qt.TextWordWrap, 'Import a video to get started')
            return
        if not c or self.ed.tail is not None:     # no video on V1 here: layers on black
            self.ed.extra.draw(p, W, H, self.ed.position())
            self.drag_.paint(p, unit)
            return
        self.ed.fx.follow_keys(c)
        self.ed.fx.draw_background(p, c, W, H)
        if self.frame:
            if self.cache is None:
                self.cache = self.ed.style_tools.graded(c, self.graded(c)).mirrored(c["flip"], c["flipv"])
            fills = self.ed.vertical and not c["blurbg"]
            if c["blurbg"] and not c["chroma"]:
                soft = self.cache.scaledToWidth(32, Qt.SmoothTransformation)
                k = max(W / soft.width(), H / soft.height())
                p.drawImage(QRectF((W - soft.width() * k) / 2, (H - soft.height() * k) / 2, soft.width() * k, soft.height() * k), soft)
            fw, fh = self.cache.width(), self.cache.height()
            fills = self.ed.vertical and not c["blurbg"]
            fit = (max if fills else min)(W / fw, H / fh)
            p.save()
            p.translate(W / 2 + c["x"], H / 2 + c["y"])
            p.rotate(c["rot"])
            p.scale(fit * c["scale"], fit * c["scale"])
            p.setOpacity(c["opacity"])
            vw, vh = (min(fw, W / fit), min(fh, H / fit)) if fills else (fw, fh)
            p.drawImage(QRectF(-vw / 2 + vw * c["cl"], -vh / 2 + vh * c["ct"], vw * (1 - c["cl"] - c["cr"]), vh * (1 - c["ct"] - c["cb"])),
                        self.cache, QRectF((fw - vw) / 2 + vw * c["cl"], (fh - vh) / 2 + vh * c["ct"],
                                           vw * (1 - c["cl"] - c["cr"]), vh * (1 - c["ct"] - c["cb"])))
            p.restore()
        if c["trans"] and self.ed.current > 0 and self.ed.inside() < c["tdur"]:
            prev = self.ed.clips[self.ed.current - 1]
            m = prev["media"]
            old = QImage(W, H, QImage.Format_RGB888); old.fill(Qt.black)
            q = QPainter(old)
            f = qimage(m["frames"][min(int(prev["end"] * m["rate"]), len(m["frames"]) - 1)])
            fit = (max if self.ed.vertical else min)(W / f.width(), H / f.height()) * prev["scale"]
            q.drawImage(QRectF((W - f.width() * fit) / 2 + prev["x"], (H - f.height() * fit) / 2 + prev["y"],
                               f.width() * fit, f.height() * fit), f)
            q.end()
            extras.draw_transition(p, c, self.ed.inside(), old, W, H)
        if c["text"]:
            p.drawImage(0, 0, text_picture(c["text"], W, H))
        inside, dur = self.ed.inside(), length(c)
        dark = 0.0
        if c["fadein"] and inside < c["fadein"]:
            dark = 1 - inside / c["fadein"]
        if c["fadeout"] and dur - inside < c["fadeout"]:
            dark = max(dark, 1 - (dur - inside) / c["fadeout"])
        if dark > 0:
            p.fillRect(0, 0, W, H, QColor(0, 0, 0, int(255 * min(dark, 1))))
        self.ed.extra.draw(p, W, H, self.ed.position())
        self.drag_.paint(p, unit)


class Timeline(QWidget):
    RULER, VIDEO_TOP, VIDEO_H, AUDIO_H = 26, 32, 100, 30
    AUDIO_ROWS = (("Music", "music"), ("Voiceover", "voice"), ("Sound Effects", "sfx"), ("Custom Audio", "custom"))

    def __init__(self, editor):
        super().__init__()
        self.ed, self.zoom, self.drag, self.flash = editor, 1.0, None, None
        self.shown, self.easing, self.grip = {}, False, 0.0
        self.mouse_y, self.pressed = 0.0, (0.0, 0.0)
        self.holder = QTimer(self); self.holder.setSingleShot(True); self.holder.timeout.connect(self.held)
        self.mouse_x = 0.0
        self.thumbs = {}
        self.incoming = None          # (x, width, media) while dragging from the media list
        self.setMouseTracking(True)
        self.setMinimumHeight(self.VIDEO_TOP + self.VIDEO_H + len(self.AUDIO_ROWS) * (self.AUDIO_H + 6) + 8)

    # seconds <-> pixels
    def scale(self):
        lanes = getattr(self.ed, "lanes", None)
        if not (lanes and lanes.drag):
            video_end = self.ed.duration()
            audio_end = max((float(a.get("at", 0)) + float(a.get("dur", 0)) for a in self.ed.sounds), default=0.0)
            scene_end = max((float(x.get("at", 0)) for x in getattr(self.ed, "scenes", [])), default=0.0)
            self.span = max(video_end, audio_end, scene_end) + 15.0
        total = self.span
        visible = self.parentWidget().width() if self.parentWidget() else self.width()
        return (visible - 30) / max(total, 8) * self.zoom

    def x_of(self, t):
        return 10 + t * self.scale()

    def fit(self):
        video_end = self.ed.duration()
        audio_end = max((float(a.get("at", 0)) + float(a.get("dur", 0)) for a in self.ed.sounds), default=0.0)
        scene_end = max((float(x.get("at", 0)) for x in getattr(self.ed, "scenes", [])), default=0.0)
        total = max(video_end, audio_end, scene_end) + 15.0
        visible = self.parentWidget().width() if self.parentWidget() else 600
        self.setMinimumWidth(int(max(visible, total * self.scale() + 40)) if self.zoom > 1 else 0)
        self.update()

    def blocks(self):
        at = 0.0
        for n, c in enumerate(self.ed.clips):
            x = self.x_of(at)
            yield n, c, x, max(length(c) * self.scale(), 3), at
            at += length(c)

    def carried(self):
        """The clip being dragged, once the mouse has really moved."""
        if self.drag and self.drag[0] == "move" and abs(self.mouse_x - self.drag[2]) > 8:
            return self.drag[1]

    def arranged(self):
        """Blocks as drawn: the others slide aside to open a space, and everything glides into place."""
        rows, n = list(self.blocks()), self.carried()
        goals = {r[1]["uid"]: r[2] for r in rows}
        if n is None and self.incoming:                      # open a space for the clip being dragged in
            at = self.gap(self.incoming[0])
            for i, c, _left, _w, _at in rows[at:]:
                goals[c["uid"]] += self.incoming[1]
            self.easing = True
        moving, out = False, []
        for i, c, left, w, at in rows:
            uid = c["uid"]
            x = goals[uid]
            if self.easing:
                now = self.shown.get(uid, left)
                if abs(x - now) > .6:
                    x, moving = now + (x - now) * .25, True
            self.shown[uid] = x
            out.append((i, c, x, w, at))
        if n is not None:
            i, c, _, w, at = out.pop(n)
            x = self.mouse_x - self.grip
            self.shown[c["uid"]] = x
            out.append((i, c, x, w, at))                  # drawn last, so it is on top
        elif not moving:
            self.easing = False
        if moving:
            QTimer.singleShot(15, self.update)
        return out

    def drawn(self):
        """Blocks where they are on screen now (dragged or gliding), the carried one last."""
        rows = [(n, c, self.shown.get(c["uid"], x), w, at) for n, c, x, w, at in self.blocks()]
        n = self.carried()
        if n is not None:
            rows.append(rows.pop(n))
        return rows

    def thumb(self, media, t):
        key = (media["path"], min(int(t * media["rate"]), len(media["frames"]) - 1))
        if key not in self.thumbs:
            self.thumbs[key] = qimage(media["frames"][key[1]])
        return self.thumbs[key]

    def paintEvent(self, event):
        p, ed = QPainter(self), self.ed
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BG))
        scale = self.scale()
        step = next((s for s in (.5, 1, 2, 5, 10, 30, 60, 120, 300, 600) if s * scale >= 70), 1200)
        self.paint_tracks(p)
        view = event.rect()
        audio_top = self.VIDEO_TOP + self.VIDEO_H + 6
        for n, c, x, w, _ in self.arranged():
            if x > view.right() or x + w < view.left():
                continue
            box = QRectF(x + 1, self.VIDEO_TOP, max(w - 2, 2), self.VIDEO_H)
            if c.get("gap"):                    # empty space: just a faint outline
                p.setPen(QPen(QColor(AMBER if n == ed.current else LINE), 1, Qt.DashLine)); p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box, 6, 6)
                continue
            shape = QPainterPath(); shape.addRoundedRect(box, 6, 6)
            p.save(); p.setClipPath(shape)
            p.fillRect(box, QColor(RAISED))
            tw, tx = 96, box.left()
            while tx < box.right():
                if tx + tw >= view.left() and tx <= view.right():
                    t = c["start"] + (tx - box.left()) / scale * c["speed"]
                    p.drawImage(QRectF(tx, box.top() + 16, tw, 54), self.thumb(c["media"], t))
                tx += tw
            p.setPen(QColor(TEXT))
            tags = [t for on, t in ((c["scale"] != 1, "ZOOM"), ((c["bright"], c["contrast"], c["sat"]) != (0, 1, 1), "COLOR"),
                                    (c["voice"], "AUDIO"), (c["stab"], "STAB"), (c["text"], "TITLE")) if on]
            p.drawText(QPointF(box.left() + 6, box.top() + 12), "  ".join([str(sum(not x.get("gap") for x in ed.clips[:n + 1]))] + tags))
            for amount, left in ((c["fadein"], True), (c["fadeout"], False)):
                if amount:
                    fw = min(amount * scale, box.width())
                    edge = box.left() if left else box.right()
                    inner = edge + fw if left else edge - fw
                    p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 150))
                    p.drawPolygon(QPolygonF([QPointF(edge, box.top()), QPointF(inner, box.top()), QPointF(edge, box.bottom())]))
            if self.flash and self.flash == c["uid"]:
                p.fillRect(box, QColor(229, 96, 77, 165))
            p.restore()
            if n == ed.current:
                p.setPen(QPen(QColor(AMBER), 2)); p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box, 6, 6)
        audio_rows = self.AUDIO_ROWS
        for row, (name, kind) in enumerate(audio_rows):
            y = audio_top + row * (self.AUDIO_H + 6)
            lane = QRectF(10, y, self.width() - 20, self.AUDIO_H)
            p.setPen(Qt.NoPen); p.setBrush(QColor(PANEL)); p.drawRoundedRect(lane, 6, 6)
            if not any(a.get("kind") == kind for a in ed.sounds):
                p.setPen(QColor(DIM))
                p.drawText(lane.adjusted(10, 0, 0, 0), Qt.AlignVCenter, f"Click to add {name.lower()}")
        # Named scene dividers span the video and all audio tracks.
        for scene in getattr(ed, "scenes", []):
            sx = self.x_of(float(scene.get("at", 0)))
            p.setPen(QPen(QColor(AMBER), 1.5, Qt.DashLine))
            p.drawLine(QPointF(sx, self.RULER), QPointF(sx, self.height()))
            p.setPen(QColor(AMBER))
            p.drawText(QPointF(sx + 4, self.RULER + 12), str(scene.get("name", "Scene")))
        ed.audio.paint(p)
        ed.lanes.paint(p)
        ed.keys.paint(p)
        ed.pip.paint(p)
        ed.adv.paint(p)
        if getattr(ed, "volume_line", None):
            ed.volume_line.paint(p)
        hulma_cards.paint_keys(p, ed)
        if getattr(ed, "dnd", None):
            ed.dnd.paint(p)
        self.paint_move(p)
        top = self.scrolled()                   # the ruler stays in view while scrolling down
        p.setOpacity(1)
        p.fillRect(QRectF(0, top, self.width(), self.RULER), QColor(BG))
        p.setPen(QColor(DIM))
        for k in range(int((self.width() - 10) / (step * scale)) + 1):
            x = self.x_of(k * step)
            p.drawLine(QPointF(x, top + 17), QPointF(x, top + self.RULER))
            p.drawText(QPointF(x + 3, top + 14), clock(k * step))
        p.setPen(QPen(QColor(LINE), 1))
        p.drawLine(QPointF(0, top + self.RULER), QPointF(self.width(), top + self.RULER))
        for m in ed.markers:
            p.setPen(QPen(QColor(AMBER), 2))
            p.drawLine(QPointF(self.x_of(m), top + 16), QPointF(self.x_of(m), top + self.RULER))
        x = self.x_of(ed.position())
        p.setPen(QPen(QColor(AMBER), 2))
        p.drawLine(QPointF(x, top + 8), QPointF(x, self.height()))
        p.setPen(Qt.NoPen); p.setBrush(QColor(AMBER))
        p.drawPolygon(QPolygonF([QPointF(x - 6, top + 2), QPointF(x + 6, top + 2), QPointF(x, top + 12)]))

    def scrolled(self):
        area = getattr(self.ed, "scroller", None)
        return area.verticalScrollBar().value() if area else 0

    def paint_tracks(self, p):
        """A line above and below every track, so it is clear where each one begins and ends."""
        lanes = getattr(self.ed, "lanes", None)
        edges = []
        if lanes:
            edges += [lanes.top() + i * 40 - 2 for i in range(lanes.count() + 1)]
        edges += [self.VIDEO_TOP - 2, self.VIDEO_TOP + self.VIDEO_H + 3]
        edges += [self.VIDEO_TOP + self.VIDEO_H + 6 + i * (self.AUDIO_H + 6) + self.AUDIO_H + 3
                  for i in range(len(self.AUDIO_ROWS))]
        line = QColor(DIM); line.setAlpha(90)
        p.setPen(QPen(line, 1))
        for y in edges:
            p.drawLine(QPointF(0, y), QPointF(self.width(), y))

    def _clip_context_menu(self, index, global_pos):
        """Context actions for the exact clip under the pointer."""
        if not 0 <= index < len(self.ed.clips):
            return
        ed = self.ed
        clip = ed.clips[index]
        menu = QMenu(self)
        preview = menu.addAction("Select / Preview clip")
        split = menu.addAction("Split at playhead")
        script = menu.addAction("Add script / lyrics…")
        script.setEnabled(bool(clip["media"]["audio"]))
        auto = menu.addAction("Auto Caption")
        auto.setEnabled(script.isEnabled())
        menu.addSeparator()
        duplicate = menu.addAction("Duplicate clip")
        earlier = menu.addAction("Move earlier")
        later = menu.addAction("Move later")
        menu.addSeparator()
        separate = menu.addAction("Separate audio from video")
        separate.setEnabled(bool(clip["media"]["audio"]) and not clip["mute"])
        remove = menu.addAction("Delete clip")
        earlier.setEnabled(index > 0)
        later.setEnabled(index < len(ed.clips) - 1)
        chosen = menu.exec(global_pos)
        if chosen is None:
            return
        if chosen == script:
            import hulma_script
            hulma_script.clip(ed, index)
        elif chosen == auto:
            import hulma_script
            hulma_script.clip(ed, index, hulma_script.run)
        elif chosen == preview:
            ed.select(index)
        elif chosen == split:
            timeline_start = sum(length(c) for c in ed.clips[:index])
            local = ed.position() - timeline_start
            if .2 < local < length(clip) - .2:
                ed.select(index, local)
                ed.cut()
            else:
                ed.log("Move the playhead inside this clip before splitting.")
        elif chosen == duplicate:
            ed.remember()
            ed.clips.insert(index + 1, engine.copy_clip(clip))
            ed.select(index + 1)
        elif chosen == earlier and index > 0:
            ed.remember()
            ed.clips[index - 1], ed.clips[index] = ed.clips[index], ed.clips[index - 1]
            ed.select(index - 1)
        elif chosen == later and index < len(ed.clips) - 1:
            ed.remember()
            ed.clips[index + 1], ed.clips[index] = ed.clips[index], ed.clips[index + 1]
            ed.select(index + 1)
        elif chosen == separate:
            ed.select(index)
            ed.audio.detach()          # audio goes to A2 at the same time position; the clip is muted
        elif chosen == remove:
            ed.select(index)
            ed.delete()
        ed.timeline.update()

    def edge_at(self, x, y):
        if self.VIDEO_TOP <= y <= self.VIDEO_TOP + self.VIDEO_H:
            for n, c, left, w, _ in self.blocks():
                if w > 24 and abs(x - left) < 7:
                    return n, "start"
                if w > 24 and abs(x - left - w) < 7:
                    return n, "end"

    def mousePressEvent(self, e):
        if self.ed.busy():
            return
        x, y = e.position().x(), e.position().y()
        audio_top = self.VIDEO_TOP + self.VIDEO_H + 6
        if e.button() == Qt.RightButton and self.VIDEO_TOP <= y <= self.VIDEO_TOP + self.VIDEO_H:
            hit = next(((n, c) for n, c, left, width, _ in self.blocks() if left <= x <= left + width), None)
            if hit:
                self._clip_context_menu(hit[0], self.mapToGlobal(e.position().toPoint()))
                e.accept()
                return
        if self.ed.keys.click(x, y, e.modifiers(), e.button()):
            return
        if y >= self.VIDEO_TOP or y < self.ed.lanes.top():
            target.focus(self.ed, None)
        ruler = y < self.scrolled() + self.RULER
        if ruler and e.button() == Qt.RightButton:       # right-click a marker to remove it
            near_scene = [m for m in self.ed.scenes if abs(self.x_of(float(m.get("at", 0))) - x) < 7]
            if near_scene:
                self.ed.remember(); self.ed.scenes.remove(near_scene[0]); self.fit(); self.update()
            else:
                near = [m for m in self.ed.markers if abs(self.x_of(m) - x) < 7]
                if near:
                    self.ed.remember(); self.ed.markers.remove(near[0])
            return
        if ruler:                                   # the ruler only moves the playhead
            self.drag = ("seek",)
            return self.ed.go(max(0, x - 10) / self.scale())
        if self.ed.lanes.top() <= y < self.VIDEO_TOP:
            return self.ed.lanes.press(x, y, e.button())
        if y >= audio_top:
            if self.ed.audio.press(x, y, e.button()):
                return
            row = int((y - audio_top) // (self.AUDIO_H + 6))
            if 0 <= row < len(self.AUDIO_ROWS):
                kind = self.AUDIO_ROWS[row][1]
                return self.ed.audio.add(kind, max(0, x - 10) / self.scale())
            return
        edge = self.edge_at(x, y)
        if edge:
            self.ed.remember()
            c = self.ed.clips[edge[0]]
            self.playhead = self.ed.position()          # the playhead moves while trimming
            self.at = sum(map(length, self.ed.clips[:edge[0]]))
            self.old_start = c["start"]
            self.drag = ("trim", *edge, x, c[edge[1]], self.scale())
            return
        if y >= self.VIDEO_TOP:
            for n, c, left, w, _ in self.blocks():
                if left <= x <= left + w and not c.get("gap"):
                    self.drag, self.mouse_x, self.grip = ("move", n, x), x, x - left
                    self.mouse_y, self.pressed = y, (x, y)
                    self.holder.start(350)
        else:
            self.drag = ("seek",)
        self.ed.go((x - 10) / self.scale())

    def clip_under(self, x):
        return next((c["uid"] for _, c, left, w, _ in self.blocks() if left <= x <= left + w), None)

    def held(self):
        """Press and hold highlights a clip; keep holding and slide to highlight more."""
        if self.drag and self.drag[0] == "move":
            self.drag = ("pick",)
            self.ed.keys.uids.add(self.clip_under(self.pressed[0]))
            self.update()

    def mouseMoveEvent(self, e):
        x, y = e.position().x(), e.position().y()
        if self.drag and self.drag[0] == "move" and abs(x - self.pressed[0]) + abs(y - self.pressed[1]) > 8:
            self.holder.stop()                              # it is a drag, not a hold
        if self.drag and self.drag[0] == "pick":
            uid = self.clip_under(x)
            if uid is not None:
                self.ed.keys.uids.add(uid); self.update()
            return
        self.mouse_y = y
        if self.ed.lanes.move(x, y) or self.ed.audio.move(x):
            return
        if not self.drag:
            self.setCursor(Qt.SizeHorCursor if self.edge_at(x, y) else Qt.ArrowCursor)
            return
        if self.drag[0] == "move":
            self.mouse_x = x
            self.setCursor(Qt.ClosedHandCursor)
            self.ed.scroller.ensureVisible(int(x), 0, 40, 0)       # scroll along when zoomed in
            self.update()
            return
        if self.drag[0] == "seek":
            self.ed.go(max(0, x - 10) / self.scale())
        elif self.drag[0] == "trim":
            _, n, side, x0, before, scale = self.drag
            c = self.ed.clips[n]
            value = before + (x - x0) / scale * c["speed"]
            points = [self.playhead] + [t for s in self.ed.sounds for t in (s["at"], s["at"] + s["dur"])]
            if side == "end":
                points = [c["start"] + (t - self.at) * c["speed"] for t in points]
            else:                                        # start: trim up to where the playhead was
                points = [self.old_start + (self.playhead - self.at) * c["speed"]]
            if self.ed.snap_box.isChecked():
                near = min(points, key=lambda v: abs(v - value))
                if abs(near - value) / c["speed"] * scale <= 8:
                    value = near
            if side == "start":
                c["start"] = min(max(0, value), c["end"] - .2)
            else:
                c["end"] = max(min(c["media"]["dur"], value), c["start"] + .2)
            self.ed.select(n, 0 if side == "start" else length(c) - .05)

    def mouseReleaseEvent(self, e):
        self.holder.stop()
        self.ed.audio.drag = None
        self.ed.lanes.release()
        drag, self.drag = self.drag, None
        if drag and drag[0] == "move" and e.position().y() < self.VIDEO_TOP - 8:
            self.to_layer(drag[1], e.position().x(), e.position().y())
            drag = None
        if drag and drag[0] == "move" and abs(e.position().x() - drag[2]) > 8:
            self.ed.remember()
            start = (e.position().x() - self.grip - 10) / self.scale()
            self.ed.select(hulma_gap.place(self.ed, self.ed.clips[drag[1]], start))
            self.fit()
        self.setCursor(Qt.ArrowCursor)
        self.update()

    def to_layer(self, n, x, y):
        """A clip dragged upward becomes a layer on top of the video."""
        ed = self.ed
        if len(ed.clips) < 2:
            return ed.log("The main video needs at least one clip.")
        ed.remember()
        c = ed.clips.pop(n)
        project.follow(ed)                                  # move the other layers first
        kind = "image" if c["path"].lower().endswith(engine.IMAGES) else "video"
        start = max(0.0, (x - self.grip - 10) / self.scale())
        lane = max(0, ed.lanes.count() - 1 - int((y - ed.lanes.top()) // 40))
        sound = {k: c[k] for k in target.CARRIED if k in c}     # its sound, colour and speed go with it
        ed.layers.append(dict(sound, kind=kind, path=c["path"], text="", start=start, dur=length(c), src=c["start"],
                              x=0.0, y=0.0, scale=.5, lane=lane))
        ed.lanes.fit(); ed.extra.sync(); ed.keys.clear()
        ed.select(min(n, len(ed.clips) - 1)); ed.stage.refresh()

    def gap(self, x):
        """Which boundary between clips is meant: 0 is before the first one."""
        return sum(left + w / 2 < x for _, _c, left, w, _at in self.blocks())

    def paint_move(self, p):
        """A glowing outline around the carried clip."""
        n = self.carried()
        if n is None:
            return
        _, c, _left, w, _at = list(self.blocks())[n]
        if self.mouse_y < self.VIDEO_TOP - 8:            # about to become a layer
            p.drawImage(QRectF(self.shown[c["uid"]], self.mouse_y - 18, min(w, 120), 36), self.thumb(c["media"], c["start"]))
        p.setBrush(Qt.NoBrush)
        for grow, alpha in ((6, 40), (3, 90), (0, 255)):
            p.setPen(QPen(QColor(242, 169, 59, alpha), 2))
            p.drawRoundedRect(QRectF(self.shown[c["uid"]], self.VIDEO_TOP, w, self.VIDEO_H).adjusted(-grow, -grow, grow, grow), 8, 8)

    def wheelEvent(self, e):
        delta = e.angleDelta().y() or e.angleDelta().x()
        if not delta:
            e.ignore()
            return
        mods = e.modifiers()
        if not mods & Qt.ControlModifier:
            # Wheel scrolls up/down; Shift+wheel (or a sideways swipe) scrolls left/right.
            area = self.ed.scroller
            bar = area.verticalScrollBar()
            sideways = mods & Qt.ShiftModifier or not e.angleDelta().y() or not bar.maximum()
            if sideways:                    # also when there is nothing to scroll up or down
                bar = area.horizontalScrollBar()
            bar.setValue(bar.value() - delta)
            e.accept()
            return
        # Ctrl+wheel zooms around the pointer so long timelines remain navigable without
        # the playhead jumping away from the area being inspected.
        x = e.position().x()
        bar = self.ed.scroller.horizontalScrollBar()
        old_scale = max(self.scale(), .001)
        anchor_time = max(0.0, (bar.value() + x - 10) / old_scale)
        step = max(5, min(40, int(abs(delta) / 12)))
        direction = 1 if delta > 0 else -1
        self.ed.zoom_slider.setValue(self.ed.zoom_slider.value() + direction * step)
        def restore_anchor():
            new_scale = max(self.scale(), .001)
            bar.setValue(max(bar.minimum(), min(bar.maximum(), int(anchor_time * new_scale - (x - 10)))))
        QTimer.singleShot(0, restore_anchor)
        e.accept()


class AiCursor(QWidget):
    """Hulma's own pointer, drawn over the window. It never takes the user's mouse."""
    color, name = AMBER, "Hulma AI"

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background:transparent")
        self.pos_, self.label, self.ripple = QPointF(200, 200), "", 0.0
        self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x, y = self.pos_.x(), self.pos_.y()
        if self.ripple > 0:
            p.setPen(QPen(QColor(242, 169, 59, int(255 * self.ripple)), 3))
            p.drawEllipse(self.pos_, 30 * (1 - self.ripple) + 4, 30 * (1 - self.ripple) + 4)
        p.setPen(QPen(QColor(PANEL), 1.5)); p.setBrush(QColor(self.color))
        p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x, y + 21), QPointF(x + 5.5, y + 16),
                                 QPointF(x + 9.5, y + 24), QPointF(x + 13.5, y + 22), QPointF(x + 9.5, y + 14.5),
                                 QPointF(x + 16, y + 14)]))
        f = p.font(); f.setBold(True); f.setPixelSize(12); p.setFont(f)
        text = f"{self.name} · {self.label}" if self.label else self.name
        w = p.fontMetrics().horizontalAdvance(text) + 18
        bx = min(x + 16, self.width() - w - 4)
        by = y + 24 if y + 50 < self.height() else y - 28
        p.setPen(Qt.NoPen); p.setBrush(QColor(self.color))
        p.drawRoundedRect(QRectF(bx, by, w, 22), 11, 11)
        p.setPen(QColor(PANEL))
        p.drawText(QRectF(bx, by, w, 22), Qt.AlignCenter, text)


class Director(QObject):
    """Performs a plan the way a person would: point, click, drag a slider, look at the result."""
    finished = Signal()

    def __init__(self, editor):
        super().__init__(editor)
        self.ed, self.steps, self.running, self.paused = editor, [], False, False
        self.queue = []                  # (milliseconds, on_progress or None)
        self.clock, self.elapsed = QElapsedTimer(), 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def start(self, steps):
        self.steps, self.queue, self.elapsed = list(steps), [], 0
        self.running, self.paused = True, False
        self.total = len(self.steps)
        self.ed.tasks.start("ai", "AI editing", cancel=self.cancel)
        self.ed.cursor_.show(); self.ed.cursor_.raise_()
        self.clock.start()
        self.timer.start(16)

    def speed(self):
        return self.ed.ai_speed.currentData()

    def tick(self):
        ms = self.clock.restart()
        if self.paused:
            return
        if not self.queue:
            if not self.steps:
                return self.stop()
            self.prepare(*self.steps.pop(0))
            self.ed.tasks.set("ai", (self.total - len(self.steps) - 1) * 100 // max(self.total, 1))
        duration, progress = self.queue[0]
        self.elapsed += ms * self.speed()
        t = min(1.0, self.elapsed / max(duration, 1))
        if progress:
            progress(t)
        if t >= 1 and self.queue:
            self.queue.pop(0)
            self.elapsed = 0
        self.ed.cursor_.ripple = max(0.0, self.ed.cursor_.ripple - ms / 350)
        self.ed.cursor_.update()

    # ----- building blocks -----
    def then(self, ms, progress=None):
        self.queue.append((ms, progress))

    def do(self, fn):
        self.queue.append((1, lambda t: t >= 1 and fn()))

    def move(self, target, ms=420):
        """Glide to a point. target() is asked when the move begins, because widgets shift."""
        state = {}

        def step(t):
            if not state:
                state["a"], state["b"] = QPointF(self.ed.cursor_.pos_), target()
            a, b = state["a"], state["b"]
            e = t * t * (3 - 2 * t)
            bow = 26 * (1 - (2 * t - 1) ** 2)                    # a slight curve, like a hand
            self.ed.cursor_.pos_ = QPointF(a.x() + (b.x() - a.x()) * e, a.y() + (b.y() - a.y()) * e - bow)
        self.then(ms, step)

    def click(self, action=lambda: None):
        def press():
            self.ed.cursor_.ripple = 1.0
            action()
        self.do(press)
        self.then(170)

    def on(self, widget, fx=.5, fy=.5):
        def point():
            spot = QPointF(widget.width() * fx, widget.height() * fy).toPoint()
            return QPointF(widget.mapTo(self.ed, spot))
        return point

    def on_timeline(self, uid, source_time=None):
        def point():
            tl = self.ed.timeline
            for _, c, x, w, _at in tl.blocks():
                if c["uid"] == uid:
                    px = x + w / 2 if source_time is None else x + (source_time - c["start"]) / c["speed"] * tl.scale()
                    self.ed.scroller.ensureVisible(int(px), 0, 120, 0)
                    return QPointF(tl.mapTo(self.ed, QPointF(px, tl.VIDEO_TOP + 45).toPoint()))
            return QPointF(self.ed.cursor_.pos_)
        return point

    # ----- one step of the plan -----
    def prepare(self, kind, data, message):
        ed, uid = self.ed, data.get("uid")
        ed.log(message)
        ed.cursor_.label = {"split": "cut", "remove": "delete", "scan": "nanonood"}.get(kind, "")
        index = lambda: next((i for i, c in enumerate(ed.clips) if c["uid"] == uid), -1)
        if kind == "note":
            return self.then(850)
        if kind == "scan":
            self.move(self.on_timeline(uid))

            seen = [-1]

            def sweep(t):
                i = index()
                if i >= 0:
                    c = ed.clips[i]
                    if int(t * 16) != seen[0]:                  # seeking every frame would stall playback
                        seen[0] = int(t * 16)
                        ed.select(i, length(c) * t * .98)
                    ed.cursor_.pos_ = self.on_timeline(uid, c["start"] + (c["end"] - c["start"]) * t * .98)()
            return self.then(1700, sweep)

        def apply():
            n = engine.apply_step(ed.clips, kind, data)
            ed.timeline.flash = None
            if n >= 0:
                inside = 0 if kind != "set" else min(length(ed.clips[n]) / 2, 1.0)
                ed.select(n, inside)
            elif not ed.clips:
                ed.refresh()

        if kind == "split":
            self.move(self.on_timeline(uid, data["at"]))
            self.click(lambda: index() >= 0 and ed.select(index(), (data["at"] - ed.clips[index()]["start"])
                                                          / ed.clips[index()]["speed"]))
            self.move(self.on(ed.cut_button), 300)
            self.click(apply)
        elif kind == "remove":
            self.move(self.on_timeline(uid), 340)
            self.click(lambda: index() >= 0 and (ed.select(index()), setattr(ed.timeline, "flash", uid)))
            self.move(self.on(ed.delete_button), 300)
            self.click(apply)
        else:
            self.move(self.on_timeline(uid), 260)
            self.click(lambda: index() >= 0 and ed.select(index(), min(1.0, length(ed.clips[index()]) / 2)))
            for key, value in data["values"].items():
                self.change(uid, key, value)
            self.do(apply)
            self.then(250)

    def change(self, uid, key, value):
        ed = self.ed
        find = lambda: next((c for c in ed.clips if c["uid"] == uid), None)
        if key in ed.sliders:
            slider, factor, tab = ed.sliders[key][:3]
            self.do(lambda: ed.tabs.setCurrentIndex(tab))
            state = {}
            knob = self.on(slider, .5)

            def at_knob(v):
                frac = (v * factor - slider.minimum()) / max(1, slider.maximum() - slider.minimum())
                return self.on(slider, .04 + .92 * min(max(frac, 0), 1))()

            def old():
                return find()[key] if find() else value
            self.move(lambda: at_knob(old()) if find() else knob(), 320)

            def drag(t):
                c = find()
                if c:
                    state.setdefault("from", c[key])
                    c[key] = state["from"] + (value - state["from"]) * t
                    ed.sync_inspector(); ed.stage.refresh()
                    ed.cursor_.pos_ = at_knob(c[key])
            self.click()
            self.then(420, drag)
        elif key == "text":
            self.do(lambda: ed.tabs.setCurrentIndex(3))
            self.move(self.on(ed.text_box, .2))
            self.click()

            def type_(t):
                c = find()
                if c:
                    c["text"] = value[:max(1, round(len(value) * t))]
                    ed.sync_inspector(); ed.stage.refresh()
            self.then(90 * len(value), type_)
        elif key in ed.checks:
            box, tab = ed.checks[key]
            self.do(lambda: ed.tabs.setCurrentIndex(tab))
            self.move(self.on(box, .1), 250)
            self.click()

    def finish_now(self):
        """Apply everything that is left at once."""
        if not self.running:
            return
        while self.queue:                                   # let the step in hand complete
            _, progress = self.queue.pop(0)
            if progress:
                progress(1.0)
        for kind, data, message in self.steps:
            engine.apply_step(self.ed.clips, kind, data)
            self.ed.log(message)
        self.steps = []
        self.stop()

    def cancel(self):
        """Stop and put the timeline back to how it was before the AI started."""
        if not self.running:
            return
        self.ed.stop_button.click()         # also drops any queued AI steps
        self.stop()
        self.ed.undo()
        self.ed.log("AI edit cancelled. Your timeline is as it was.")

    def stop(self):
        if not self.running:
            return
        self.ed.tasks.finish("ai", not (self.queue or self.steps), "Stopped")
        if self.queue or self.steps:            # stopped early: do not go on to captions
            self.ed.captions_after = False
            self.ed.music_style = None
            self.ed.crew.extras = None
        self.running, self.queue, self.steps = False, [], []
        self.timer.stop()
        self.ed.cursor_.hide()
        self.ed.timeline.flash = None
        self.finished.emit()


class TabStrip(QScrollArea):
    """The option tabs as one long strip: grab it with the hand and slide, and it glides."""

    def __init__(self, tabs):
        super().__init__()
        self.tabs, self.from_x, self.dragged = tabs, None, False
        bar = self.bar = QTabBar()
        bar.setUsesScrollButtons(False); bar.setExpanding(False); bar.setDrawBase(False)
        bar.setFocusPolicy(Qt.NoFocus); bar.setCursor(Qt.OpenHandCursor)
        for i in range(tabs.count()):
            bar.addTab(tabs.tabText(i))
        bar.setCurrentIndex(tabs.currentIndex())
        bar.adjustSize()
        self.setWidget(bar)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFixedHeight(bar.sizeHint().height())
        self.glide = QPropertyAnimation(self.horizontalScrollBar(), b"value", self)
        self.glide.setEasingCurve(QEasingCurve.OutCubic)
        bar.installEventFilter(self)
        tabs.tabBar().hide()
        tabs.currentChanged.connect(self.follow)

    def showEvent(self, e):
        super().showEvent(e)                    # the theme is applied by now, so measure again
        self.bar.ensurePolished(); self.bar.adjustSize()
        self.setFixedHeight(self.bar.sizeHint().height())

    def slide_to(self, value, ms=450):
        side = self.horizontalScrollBar()
        self.glide.stop(); self.glide.setDuration(ms)
        self.glide.setStartValue(side.value())
        self.glide.setEndValue(min(max(int(value), side.minimum()), side.maximum()))
        self.glide.start()

    def follow(self, n):
        """Bring the chosen tab into view."""
        self.bar.setCurrentIndex(n)
        r, side = self.bar.tabRect(n), self.horizontalScrollBar()
        left, wide = side.value(), self.viewport().width()
        if r.left() < left:
            self.slide_to(r.left() - 20)
        elif r.right() > left + wide:
            self.slide_to(r.right() - wide + 20)

    def wheelEvent(self, e):
        d = e.angleDelta()
        self.slide_to(self.horizontalScrollBar().value() - (d.y() or d.x()), 250)
        e.accept()

    def eventFilter(self, obj, e):
        if obj is not getattr(self, "bar", None):
            return super().eventFilter(obj, e)
        kind, side = e.type(), self.horizontalScrollBar()
        if kind in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and e.button() == Qt.LeftButton:
            self.glide.stop()
            x = e.globalPosition().x()
            self.from_x, self.from_value, self.dragged = x, side.value(), False
            self.last_x, self.speed = x, 0.0
            self.bar.setCursor(Qt.ClosedHandCursor)
            return True
        if kind == QEvent.MouseMove and self.from_x is not None:
            x = e.globalPosition().x()
            self.dragged = self.dragged or abs(x - self.from_x) > 6
            if self.dragged:
                side.setValue(int(self.from_value - (x - self.from_x)))
                self.speed, self.last_x = x - self.last_x, x
            return True
        if kind == QEvent.MouseButtonRelease and self.from_x is not None:
            self.from_x = None
            self.bar.setCursor(Qt.OpenHandCursor)
            if self.dragged:
                self.slide_to(side.value() - self.speed * 8, 500)       # keeps gliding a little
            else:
                n = self.bar.tabAt(e.position().toPoint())
                if n >= 0:
                    self.tabs.setCurrentIndex(n)
                    self.follow(n)
            return True
        return False


class Editor(QMainWindow):
    loaded = Signal(object, str)         # measured media (or None), error text
    exported = Signal(str, bool)
    progressed = Signal(int, int)
    scene_understood = Signal(object, str)
    scene_understanding_progress = Signal(str)
    storyboard_ready = Signal(object, str)
    storyboard_progress = Signal(str)
    editorial_ready = Signal(object, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Hulma AI Editor")
        self.resize(1440, 900)
        self.setMinimumSize(980, 620)
        QTimer.singleShot(0, lambda: setattr(self, "dnd", hulma_dragdrop.DragDrop(self, AMBER, LINE)))
        QTimer.singleShot(0, lambda: setattr(self, "volume_line", hulma_volume.VolumeLine(self, AMBER, LINE)))
        QTimer.singleShot(0, lambda: hulma_ai_panel.arrange(self))
        QTimer.singleShot(0, lambda: setattr(self, "chat", hulma_chat.Chat(self, AMBER, PANEL, LINE, TEXT)))
        QTimer.singleShot(0, lambda: hulma_voice.install(self))
        QTimer.singleShot(0, lambda: hulma_textremove.install(self))
        QTimer.singleShot(0, lambda: hulma_cleanaudio.install(self))
        QTimer.singleShot(0, lambda: setattr(self, "dead_air", hulma_deadair.DeadAir(self)))
        QTimer.singleShot(0, lambda: setattr(self, "t2v", hulma_t2v.TextToVideo(self)))
        QTimer.singleShot(0, lambda: setattr(self, "assistant", hulma_assistant.Assistant(self)))
        QTimer.singleShot(0, self.apply_theme_colors)  # after add-on panels are built
        self.setStyleSheet(STYLE)
        self.scene_understood.connect(self.scene_understanding_done)
        self.scene_understanding_progress.connect(self.log)
        self.scene_understanding_progress.connect(lambda m: self.task_percent("scenes", m))
        self.storyboard_ready.connect(self.storyboard_done)
        self.storyboard_progress.connect(self.log)
        self.storyboard_progress.connect(lambda m: self.task_percent("story", m))
        self.editorial_ready.connect(self.editorial_plan_ready)
        self.editorial_thread = None
        self.storyboard_thread = None
        self.scene_thread = None
        self.storyboard_mode = "storyboard"
        self.clips, self.current, self.vertical = [], -1, False
        self.canvas = engine.SIZES[0]
        self.music = self.voiceover = ""
        self.markers = []
        self.scenes = []
        self.duck = .75
        self.undo_stack, self.redo_stack, self.pending, self.exporting = [], [], 0, False
        self.rendering, self.cancel_export = False, None
        self.media_only = set()
        self.tmp = tempfile.mkdtemp(prefix="hulma_")

        self.player, self.sound = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.sound)
        self.stage = Stage(self)
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.stage.show_frame)
        self.player.setVideoOutput(self.sink)
        self.tracks = {}
        for key, volume in (("music", .25), ("voiceover", 1.0)):
            player, out = QMediaPlayer(self), QAudioOutput(self)
            out.setVolume(volume); player.setAudioOutput(out)
            self.tracks[key] = player

        root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        page = QVBoxLayout(root); page.setContentsMargins(8, 6, 8, 8); page.setSpacing(6)
        self.build_top(page)
        workspace = QSplitter(Qt.Vertical); workspace.setChildrenCollapsible(False)
        workspace.setHandleWidth(7)
        upper = QSplitter(Qt.Horizontal); upper.setChildrenCollapsible(False)
        upper.setHandleWidth(7)
        self.build_media(upper)
        self.build_stage(upper)
        self.build_side(upper)
        upper.setStretchFactor(0, 0); upper.setStretchFactor(1, 1); upper.setStretchFactor(2, 0)
        upper.setSizes([230, 900, 390])
        workspace.addWidget(upper)
        self.build_timeline(workspace)
        workspace.setStretchFactor(0, 1); workspace.setStretchFactor(1, 0)
        workspace.setSizes([650, 270])
        page.addWidget(workspace, 1)
        self.workspace_splitter = workspace
        self.upper_splitter = upper
        self.fx = None
        self.project_path, self.saved, self.layout_, self.progress = "", "", [], None
        self.import_ids = itertools.count()
        self.layers, self.text_picture = [], text_picture
        self.sounds, self.audio = [], more_tools.Sounds(self)
        self.lanes = tracks.Lanes(self)
        self.extra = extras.Layers(self)
        self.trans_box = QComboBox()
        for name, value in extras.TRANSITIONS:
            self.trans_box.addItem(name, value)
        self.trans_box.activated.connect(lambda _: self.clip() and not self.busy() and (
            self.remember(), self.set_value("trans", self.trans_box.currentData())))
        # Tabs are hosted inside QScrollArea pages. The layout belongs to the
        # scroll area's content widget, not to the QScrollArea itself.
        more_page = self.tabs.widget(3)
        more_content = more_page.widget() if isinstance(more_page, QScrollArea) else more_page
        more = more_content.layout() if more_content is not None else None
        if more is None and more_content is not None:
            more = QVBoxLayout(more_content)
        if more is not None:
            more.insertWidget(0, self.trans_box)
            more.insertWidget(0, QLabel('Transition into this clip'))

        self.fx = effects.Effects(self)
        plus.build_tab(self)
        self.pip = hulma_pip.Pip(self)
        self.keys = hulma_keys.Keys(self)
        self.keys.bind()
        self.style_tools = hulma_style.Style(self)
        self.adv = hulma_adv.Advanced(self)
        self.studio = studio.Studio(self)
        self.tabs.parentWidget().layout().insertWidget(0, TabStrip(self.tabs))     # after all tabs exist
        self.layout_tools = hulma_layout.Layout(self)
        self.director = Director(self)
        self.director.finished.connect(self.ai_done)
        self.agent = hulma_agent.Agent(self)
        self.pro = hulma_pro.Pro(self)
        self.smart = hulma_smart.Smart(self)
        self.shorts = hulma_shorts.Shorts(self)
        self.creative_suite = hulma_creative_suite.CreativeSuite(self)
        self.cursor_ = AiCursor(self)
        self.crew = hulma_crew.Crew(self, AiCursor)
        self.pending_seek = None
        self.player.mediaStatusChanged.connect(self.seek_loaded)
        self.player.mediaStatusChanged.connect(lambda s: s == QMediaPlayer.EndOfMedia and self.next_clip())
        self.tick_timer = QTimer(self); self.tick_timer.timeout.connect(self.tick); self.tick_timer.start(30)
        self.loaded.connect(self.media_ready)
        self.exported.connect(self.export_done)
        self.progressed.connect(lambda n, total: self.progress and not self.progress.wasCanceled() and self.progress.setValue(100 * n / total))
        for keys, fn in ((Qt.Key_Space, self.toggle_play), ("S", self.cut), (Qt.Key_Delete, self.delete), (Qt.Key_Backspace, self.delete),
                         (QKeySequence.Undo, self.undo), (QKeySequence.Redo, self.redo),
                         (Qt.Key_Escape, lambda: (self.director.stop(), self.crew.cancel(), self.keys.clear())),
                         (QKeySequence.Save, lambda: self.busy() or project.save(self)),
                         (QKeySequence.Open, lambda: project.open_project(self))):
            QShortcut(QKeySequence(keys), self, fn)
        self.log('Hi! Import a video, pick a style, and press Auto Edit.')
        self.set_locked(False)
        self.refresh()
        self.autosave = extras.Autosave(self)
        self.setAcceptDrops(True)
        self.library.setAcceptDrops(False)

    # ----- files dropped from File Explorer -----
    def dragEnterEvent(self, e):
        if not self.busy() and any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e):
        if self.busy():
            return
        e.acceptProposedAction()
        videos = []
        for path in [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]:
            kind = os.path.splitext(path)[1].lower()
            if kind in (".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".m4v", *engine.IMAGES):
                videos.append(path)
            elif kind in (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"):
                hulma_autocaption.to_bin(self, path)      # waits in Media until you drag it
            else:
                self.log(f"Not supported: {os.path.basename(path)}")
        if videos:
            self.import_media(videos)
        self.timeline.update()

    # ----- building the window -----
    def apply_theme_colors(self):
        """Recolour add-on widgets that still carry the old fixed palette."""
        colors = {"#f2a93b": AMBER, "#3a3128": CHECKED, "#a89880": DIM, "#978d80": DIM,
                  "#35302a": LINE, "#f1ebe2": TEXT, "#26231f": RAISED, "#1b1917": PANEL,
                  "#121110": BG, "#1a1204": PANEL}
        pattern = re.compile("|".join(colors), re.I)
        for widget in self.findChildren(QWidget):
            old = widget.styleSheet()
            new = pattern.sub(lambda m: colors[m.group(0).lower()], old)
            if new != old:
                widget.setStyleSheet(new)

    def separator(self, bar):
        line = QFrame(); line.setObjectName("separator"); line.setFixedSize(1, 22)
        bar.addSpacing(6); bar.addWidget(line); bar.addSpacing(6)

    def button(self, text, fn, glyph="", tip="", primary=False, edits=False):
        b = QPushButton(text)
        b.setFocusPolicy(Qt.NoFocus)
        if glyph:
            b.setIcon(icon(glyph, ACCENT_TEXT if primary else TEXT))
        if primary:
            b.setObjectName("primary")
        b.setToolTip(tip)
        b.clicked.connect(lambda _=False: None if edits and self.busy() else fn())
        return b

    def panel(self, layout, title="", stretch=0):
        frame = QFrame(); frame.setObjectName("panel")
        box = QVBoxLayout(frame); box.setContentsMargins(12, 10, 12, 12)
        if title:
            label = QLabel(title.upper()); label.setObjectName("heading"); box.addWidget(label)
        if isinstance(layout, QSplitter):
            layout.addWidget(frame)
        else:
            layout.addWidget(frame, stretch)
        return frame, box

    def build_top(self, page):
        bar = QHBoxLayout(); page.addLayout(bar)
        brand = QLabel(f"<span style='font-size:18px;font-weight:800;letter-spacing:3px'>HULMA</span>"
                       f"<span style='color:{AMBER};font-size:18px'> ●</span>")
        brand.setStyleSheet("background:transparent")
        bar.addWidget(brand)
        self.name_box = QLineEdit(); self.name_box.setPlaceholderText('Project title')
        self.name_box.setToolTip('Also used as the video title')
        self.name_box.setMinimumWidth(90); self.name_box.setMaximumWidth(280)
        bar.addSpacing(8); bar.addWidget(self.name_box, 1); self.separator(bar)
        self.aspect = QComboBox(); self.aspect.addItems(["16:9  Landscape", "9:16  Vertical", "1:1  Square", "4:5  Portrait"])
        self.aspect.currentIndexChanged.connect(self.set_aspect)
        self.open_button = self.button("Open", lambda: project.open_project(self), edits=True)
        self.save_button = self.button("Save", lambda: project.save(self), tip="Ctrl+S", edits=True)
        self.save_as_button = self.button("Save as", lambda: project.save(self, True), edits=True)
        for b in (self.open_button, self.save_button, self.save_as_button):
            bar.addWidget(b)
        self.separator(bar)
        self.undo_button = self.button("", self.undo, "undo", "Undo (Ctrl+Z)", edits=True)
        self.redo_button = self.button("", self.redo, "redo", "Redo (Ctrl+Y)", edits=True)
        bar.addWidget(self.undo_button); bar.addWidget(self.redo_button)
        bar.addStretch(); bar.addWidget(self.aspect)
        self.export_button = self.button("Export video", self.export, primary=True, edits=True)
        bar.addWidget(self.button("⌨", lambda: QMessageBox.information(self, 'Shortcuts', hulma_keys.HELP), tip='Shortcuts (F1)'))
        bar.addWidget(self.export_button)
        bar.setSpacing(4)
        for i in range(bar.count()):               # one height and tighter padding, so nothing overlaps
            w = bar.itemAt(i).widget()
            if isinstance(w, QPushButton):
                w.setStyleSheet("padding:4px 10px")
            if isinstance(w, (QPushButton, QComboBox, QLineEdit)):
                w.setFixedHeight(34)

    def build_media(self, row):
        frame, box = self.panel(row, "Footage")
        frame.setMinimumWidth(175); frame.setMaximumWidth(330)
        frame.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.import_button = self.button("Import", self.import_media, "plus", "Import video or picture", edits=True)
        box.addWidget(self.import_button)
        self.library = QListWidget()
        self.library.setViewMode(QListWidget.IconMode)
        self.library.setIconSize(QSize(160, 90))
        self.library.setResizeMode(QListWidget.Adjust)
        self.library.setMovement(QListWidget.Static)
        self.library.itemDoubleClicked.connect(self.add_again)
        box.addWidget(self.library, 1)
        hint = QLabel('Double-click to add it to the timeline again.'); hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{DIM}")
        box.addWidget(hint)

    def build_stage(self, row):
        stage_frame, box = self.panel(row, "", 1)
        stage_frame.setMinimumWidth(360)
        stage_frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        box.addWidget(self.stage, 1)
        bar = QHBoxLayout(); box.addLayout(bar)
        # timecode in the middle, transport buttons centred under it
        self.time = QLabel(); self.time.setFont(QFont("Consolas", 12))
        self.time.setAlignment(Qt.AlignCenter)
        box.addWidget(self.time)
        bar = QGridLayout(); box.addLayout(bar)
        bar.setColumnStretch(0, 1); bar.setColumnStretch(2, 1)
        bar.setColumnMinimumWidth(0, 72); bar.setColumnMinimumWidth(2, 72)
        transport = QHBoxLayout(); transport.setSpacing(8)
        previous = self.button("", lambda: self.skip(-1), "prev", "Previous clip", edits=True)
        self.play_button = self.button("", self.toggle_play, "play", "Play / pause (Space)", primary=True, edits=True)
        following = self.button("", lambda: self.skip(1), "next", "Next clip", edits=True)
        for b, width in ((previous, 44), (self.play_button, 72), (following, 44)):
            b.setFixedSize(width, 36); transport.addWidget(b)
        bar.addLayout(transport, 0, 1)
        self.info = QLabel(); self.info.setStyleSheet(f"color:{DIM}")
        self.info.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.info, 0, 0)
        self.meter = QProgressBar(); self.meter.setRange(-48, 0); self.meter.setMaximumWidth(110)
        self.meter.setMinimumWidth(60); self.meter.setFixedHeight(16)
        self.meter.setToolTip('Estimated loudness. Red = may distort.')
        right = QHBoxLayout(); right.addStretch(); right.addWidget(self.meter, 1)
        bar.addLayout(right, 0, 2)

    def build_side(self, row):
        frame, box = self.panel(row)
        frame.setMinimumWidth(285); frame.setMaximumWidth(470)
        frame.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        self.tasks = TaskStack(AMBER, LINE); box.addWidget(self.tasks)
        self.tabs = QTabWidget(); box.addWidget(self.tabs, 1)
        self.sliders, self.checks = {}, {}

        def page(title):
            content = QWidget()
            layout = QVBoxLayout(content); layout.setContentsMargins(4, 8, 4, 8); layout.setSpacing(7)
            scroll = QScrollArea(); scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            scroll.setWidget(content)
            self.tabs.addTab(scroll, title)
            return layout

        ai = page("AI Director")
        row1 = QHBoxLayout(); row1.setSpacing(6); ai.addLayout(row1)
        self.style_box = QComboBox(); self.style_box.addItems(list(engine.STYLES))
        self.length_box = QSpinBox(); self.length_box.setRange(10, 600); self.length_box.setValue(30)
        self.length_box.setSuffix(" s"); self.length_box.setEnabled(False)
        self.length_box.setToolTip("Target length for Highlights")
        self.style_box.currentTextChanged.connect(lambda s: self.length_box.setEnabled(s == "Highlights"))
        row1.addWidget(self.style_box, 1); row1.addWidget(self.length_box)
        self.auto_button = self.button("✦  Auto Edit", self.ai_setup, primary=True, edits=True)
        ai.addWidget(self.auto_button)
        self.analyze_button = self.button("◉  Analyze scenes", self.analyze_scenes, edits=True)
        ai.addWidget(self.analyze_button)
        self.understand_button = self.button("✧  Understand scenes (Local AI)", self.understand_scenes, edits=True)
        self.understand_button.setToolTip("Describe people, objects, actions and settings using an installed Ollama vision model.")
        ai.addWidget(self.understand_button)
        self.storyboard_button = self.button("▦  Generate AI Storyboard", self.generate_storyboard, primary=True, edits=True)
        self.storyboard_button.setToolTip("Create scene thumbnails, descriptions, highlight suggestions and an editable storyboard preview.")
        ai.addWidget(self.storyboard_button)
        self.intelligent_button = self.button("✦  Create Intelligent First Cut", self.create_intelligent_first_cut, primary=True, edits=True)
        self.intelligent_button.setToolTip("Analyze footage, select stronger moments, and propose a paced first cut. Nothing is applied without approval.")
        ai.addWidget(self.intelligent_button)
        self.autonomous_cut_button = self.button("✦  Build AI Director Cut", self.build_autonomous_director_cut, primary=True, edits=True)
        self.autonomous_cut_button.setToolTip("Build a complete proposed sequence from Media Bin assets. Review, reorder, edit titles and approve before applying.")
        ai.addWidget(self.autonomous_cut_button)
        self.polish_button = self.button("✧  AI Director · Full Editorial Suite", self.ai_editing_polish, primary=True, edits=True)
        self.polish_button.setToolTip("Review caption, dialogue cleanup, transition, title and pacing suggestions before applying.")
        ai.addWidget(self.polish_button)
        self.final_review_button = self.button("✓  AI Director Final Review", self.run_final_review, edits=True)
        ai.addWidget(self.final_review_button)
        self.creative_library_button = self.button("▧  AI Templates & Creative Assets", self.open_creative_library, edits=True)
        ai.addWidget(self.creative_library_button)
        self.project_intelligence_button = self.button("◈  Project Intelligence & Workflows", self.open_project_intelligence, edits=True)
        ai.addWidget(self.project_intelligence_button)
        self.multicam_button = self.button("▣  AI Multicam & Best-Take Review", self.review_best_takes, edits=True)
        ai.addWidget(self.multicam_button)
        self.audio_intelligence_button = self.button("♫  Advanced Audio Intelligence", self.review_audio_intelligence, edits=True)
        ai.addWidget(self.audio_intelligence_button)
        self.speech_intelligence_button = self.button("CC  Speech & Caption Intelligence", self.configure_smart_captions, edits=True)
        ai.addWidget(self.speech_intelligence_button)
        self.color_intelligence_button = self.button("◐  AI Color Grading & Matching", self.apply_intelligent_color, edits=True)
        ai.addWidget(self.color_intelligence_button)
        self.master_director_button = self.button("✦  AI Director Master Intelligence", self.run_master_director, primary=True, edits=True)
        self.master_director_button.setToolTip("Analyze the whole project, hardware readiness and production risks; recommendations require your approval.")
        ai.addWidget(self.master_director_button)
        self.export_profiles_button = self.button("⇧  Smart Export Profiles", self.choose_export_profile, edits=True)
        ai.addWidget(self.export_profiles_button)
        self.performance_button = self.button("⚙  Hardware & Render Optimization", self.show_performance_report, edits=True)
        ai.addWidget(self.performance_button)
        self.version_button = self.button("◷  Project Versions & Recovery", self.manage_project_versions, edits=True)
        ai.addWidget(self.version_button)
        row2 = QHBoxLayout(); ai.addLayout(row2)
        self.pause_button = self.button("Pause", self.pause_ai)
        self.skip_button = self.button("Finish now", lambda: (self.director.finish_now(), self.crew.finish_now()))
        self.stop_button = self.button("Stop", lambda: (self.director.stop(), self.crew.cancel()), tip="Stop (Esc)")
        self.ai_speed = QComboBox()
        for name, value in (("1×", 1.0), ("2×", 2.0), ("4×", 4.0)):
            self.ai_speed.addItem(name, value)
        for w in (self.pause_button, self.skip_button, self.stop_button, self.ai_speed):
            row2.addWidget(w)
        self.journal = QListWidget(); self.journal.setWordWrap(True)
        self.journal.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.journal.setMinimumHeight(90)
        ai.addWidget(self.journal, 1)
        self.ask = QLineEdit(); self.ask.setPlaceholderText('Command: “remove silence”, “30s highlights”…')
        self.ask.returnPressed.connect(self.command)
        ai.addWidget(self.ask)

        def slider(layout, tab, key, name, low, high, factor, show):
            head = QHBoxLayout(); layout.addLayout(head)
            value = QLabel(); value.setStyleSheet(f"color:{AMBER}")
            head.addWidget(QLabel(name)); head.addStretch(); head.addWidget(value)
            s = QSlider(Qt.Horizontal); s.setRange(int(low * factor), int(high * factor))
            s.setFocusPolicy(Qt.NoFocus)
            s.sliderPressed.connect(self.remember)
            s.valueChanged.connect(lambda v: self.set_value(key, v / factor))
            layout.addWidget(s)
            self.sliders[key] = (s, factor, tab, value, show)

        def check(layout, tab, key, name):
            box_ = QCheckBox(name); box_.setFocusPolicy(Qt.NoFocus)
            box_.clicked.connect(lambda on: (self.remember(), self.set_value(key, on)))
            layout.addWidget(box_)
            self.checks[key] = (box_, tab)

        plain = lambda v: f"{v:.2f}"
        frame_tab = page("Frame")
        slider(frame_tab, 1, "scale", "Zoom", .5, 3, 100, lambda v: f"{v * 100:.0f}%")
        slider(frame_tab, 1, "x", "Position X", -960, 960, 1, lambda v: f"{v:.0f}")
        slider(frame_tab, 1, "y", "Position Y", -960, 960, 1, lambda v: f"{v:.0f}")
        slider(frame_tab, 1, "rot", "Rotation", -180, 180, 1, lambda v: f"{v:.0f}°")
        slider(frame_tab, 1, "opacity", "Opacity", 0, 1, 100, lambda v: f"{v * 100:.0f}%")
        for key, name in (("cl", "Crop left"), ("cr", "Crop right"), ("ct", 'Crop top'), ("cb", "Crop baba")):
            slider(frame_tab, 1, key, name, 0, .45, 100, lambda v: f"{v * 100:.0f}%")
        slider(frame_tab, 1, "speed", "Speed", .25, 4, 100, lambda v: f"{v:.2f}×")
        check(frame_tab, 1, "stab", 'Stabilize (visible in export)')
        frame_tab.addWidget(self.button("Reset frame", lambda: self.reset_values(
            scale=1.0, x=0.0, y=0.0, rot=0.0, opacity=1.0, cl=0.0, cr=0.0, ct=0.0, cb=0.0, speed=1.0, keys=[]), edits=True))
        frame_tab.addStretch()
        color = page("Color")
        slider(color, 2, "bright", "Exposure", -.25, .25, 1000, plain)
        slider(color, 2, "contrast", "Contrast", .7, 1.4, 1000, plain)
        slider(color, 2, "sat", "Saturation", 0, 1.8, 1000, plain)
        slider(color, 2, "warmth", "Warmth", -.12, .12, 1000, plain)
        color.addWidget(self.button('Copy color to all', self.grade_all, edits=True))
        color.addWidget(self.button('Reset color', lambda: self.reset_values(
            bright=0.0, contrast=1.0, sat=1.0, warmth=0.0), edits=True))
        color.addStretch()
        more = page("Text && Audio")
        more.addWidget(QLabel('Title on this clip'))
        self.text_box = QLineEdit(); self.text_box.textEdited.connect(lambda v: self.set_value("text", v))
        more.addWidget(self.text_box)
        slider(more, 3, "vol", 'Clip volume', 0, 2, 100, lambda v: f"{v * 100:.0f}%")
        check(more, 3, "mute", 'Mute clip')
        slider(more, 3, "fadein", "Fade in", 0, 2, 100, lambda v: f"{v:.2f}s")
        slider(more, 3, "fadeout", "Fade out", 0, 2, 100, lambda v: f"{v:.2f}s")
        check(more, 3, "voice", 'Clean up voice (visible in export)')
        more.addStretch()

    def build_timeline(self, page):
        frame, box = self.panel(page)
        bar = QHBoxLayout(); box.addLayout(bar)
        label = QLabel("TIMELINE"); label.setObjectName("heading"); bar.addWidget(label); bar.addSpacing(12)
        self.cut_button = self.button("Cut", self.cut, "cut", "Cut at the playhead (S)", edits=True)
        self.delete_button = self.button("Delete", self.delete, "trash", "Delete clip (Del)", edits=True)
        bar.addWidget(self.cut_button); bar.addWidget(self.delete_button)
        self.separator(bar)
        bar.addWidget(self.button("◆ Marker", lambda: self.pip.marker(), tip='Marker at playhead (M)', edits=True))
        bar.addWidget(self.button("+ Scene", self.add_scene, tip="Create a named scene divider at the playhead", edits=True))
        self.separator(bar)
        record = self.button("● Voiceover", lambda: self.pip.record(), tip='Record from mic (R)', edits=True)
        bar.addWidget(record); bar.addStretch()
        self.record_button = record
        self.tidy = hulma_tidy.Tidy(self)
        bar.addWidget(self.button("Auto Tidy", self.tidy.start, edits=True,
                                  tip="Remove all silence and gaps and pack the layers (Ctrl+Z to undo)"))
        self.snap_box = QCheckBox("Snap"); self.snap_box.setChecked(True); self.snap_box.setFocusPolicy(Qt.NoFocus)
        bar.addWidget(self.snap_box)
        self.separator(bar)
        bar.addWidget(QLabel("Zoom"))
        self.zoom_slider = QSlider(Qt.Horizontal); self.zoom_slider.setRange(100, 800); self.zoom_slider.setFixedWidth(140)
        bar.addWidget(self.zoom_slider)
        self.scroller = QScrollArea(); self.scroller.setWidgetResizable(True)
        self.scroller.setFrameShape(QFrame.NoFrame)
        self.scroller.setMinimumHeight(185)
        self.timeline = Timeline(self)
        self.scroller.setWidget(self.timeline)
        self.scroller.verticalScrollBar().valueChanged.connect(lambda _: self.timeline.update())
        self.scroller.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        tracks_row = QHBoxLayout(); tracks_row.setSpacing(0); box.addLayout(tracks_row, 1)
        self.headers = hulma_headers.Headers(self, dict(panel=PANEL, line=LINE, text=TEXT, dim=DIM,
                                                       accent=ACCENT, on_accent=ACCENT_TEXT))
        tracks_row.addWidget(self.headers); tracks_row.addWidget(self.scroller, 1)
        self.zoom_slider.valueChanged.connect(lambda v: (setattr(self.timeline, "zoom", v / 100), self.timeline.fit()))

    def add_scene(self):
        """Create a named, persistent scene boundary at the current playhead."""
        if self.busy():
            return
        at = max(0.0, float(self.position()))
        default = f"Scene {len(self.scenes) + 1}"
        name, ok = QInputDialog.getText(self, "Add Scene", "Scene name:", text=default)
        if not ok:
            return
        name = name.strip() or default
        self.remember()
        self.scenes.append({"name": name[:80], "at": at})
        self.scenes.sort(key=lambda item: float(item.get("at", 0)))
        self.timeline.fit(); self.timeline.update()
        self.log(f"Scene added: {name} at {at:.2f}s")

    # ----- state -----
    def clip(self):
        return self.clips[self.current] if 0 <= self.current < len(self.clips) else None

    def task_percent(self, key, message):
        found = re.search(r"(\d+)%$", message)
        if found:
            self.tasks.set(key, int(found[1]))

    def busy(self):
        crew = getattr(self, "crew", None)
        working = crew is not None and crew.running and not crew.acting
        return self.director.running or working or self.exporting

    frozen = ()
    music_style = None
    captions_after = False

    def freeze(self, on):
        """Disable the window but keep the loading cards, so their X still works."""
        for widget in self.frozen:
            widget.setEnabled(True)
        self.frozen = []
        w = self.tasks
        while on and w is not self.centralWidget():
            parent = w.parentWidget()
            for other in parent.children():
                if isinstance(other, QWidget) and other is not w and not other.testAttribute(Qt.WA_ForceDisabled):
                    other.setEnabled(False); self.frozen.append(other)
            w = parent

    def log(self, message):
        if not str(message).startswith("You:"):          # what the user typed stays as it is
            message = plain_reply(str(message))
        self.journal.addItem(message)
        self.journal.scrollToBottom()

    def snapshot(self):
        return ([dict(c) for c in self.clips], self.current, self.music, self.voiceover, [dict(l) for l in self.layers], [dict(s) for s in self.sounds], list(self.markers), [dict(x) for x in self.scenes])

    def remember(self):
        project.follow(self)
        self.undo_stack = (self.undo_stack + [self.snapshot()])[-100:]
        self.redo_stack.clear()

    def restore(self, source, other):
        if self.busy() or not source:
            return
        other.append(self.snapshot())
        picked = next((i for i, l in enumerate(self.layers) if l is getattr(self, "focus", None)), None)
        clips, current, self.music, self.voiceover, layers, sounds, self.markers[:], self.scenes[:] = source.pop()
        self.sounds[:] = [dict(s) for s in sounds]
        self.layout_ = []
        self.layers[:] = [dict(l) for l in layers]
        self.extra.sync()
        self.clips = [dict(c) for c in clips]
        for key, player in self.tracks.items():
            player.setSource(QUrl.fromLocalFile(getattr(self, key)) if getattr(self, key) else QUrl())
        self.layout_ = project.layout(self)
        self.extra.sync()
        self.current = -1
        self.focus = self.layers[picked] if picked is not None and picked < len(self.layers) else None
        self.select(min(max(current, 0), len(self.clips) - 1)) if self.clips else self.refresh()

    def undo(self):
        self.restore(self.undo_stack, self.redo_stack)

    def redo(self):
        self.restore(self.redo_stack, self.undo_stack)

    # seconds past the last clip, where only layers are left (None = still on the clips)
    tail, tail_run = None, False

    def clips_length(self):
        return sum(map(length, self.clips))

    def duration(self):
        """Length of the whole project: a layer may go on after the last clip."""
        return engine.project_length(self.clips, self.layers)

    def run_tail(self, at=None):
        if at is not None:
            self.tail = at
        self.tail_run, self.tail_from = True, self.tail
        self.tail_clock = QElapsedTimer(); self.tail_clock.start()

    def playing(self):
        return self.tail_run or self.player.playbackState() == QMediaPlayer.PlayingState

    def inside(self):
        """Seconds into the current clip as shown."""
        c = self.clip()
        if not c:
            return 0.0
        return min(max(0.0, self.player.position() / 1000 - c["start"]) / c["speed"], length(c))

    def position(self):
        if self.tail is not None:
            return self.clips_length() + self.tail
        return sum(map(length, self.clips[:max(self.current, 0)])) + self.inside()

    def load_project(self, data, clips, media):
        for m in media:
            if hulma_gap.is_gap_file(m):
                continue
            studio.tile(self, m, qimage(m["frames"][len(m["frames"]) // 4]))
        self.clips, self.layers[:] = clips, data["layers"]
        self.sounds[:] = data.get("sounds", [])
        if data.get("music") and os.path.exists(data["music"]):
            self.sounds.append(more_tools.sound("music", data["music"], 0.0, sum(map(length, clips))))
        data["music"] = ""
        self.markers[:] = data.get("markers", [])
        self.scenes[:] = [dict(x) for x in data.get("scenes", []) if isinstance(x, dict)]
        self.style_tools.duck.setValue(round(data.get("duck", .75) * 100))
        self.name_box.setText(data["title"])
        self.aspect.setCurrentIndex(data.get("aspect", int(data["vertical"])))
        for key, player in self.tracks.items():
            path = data[key] if os.path.exists(data[key]) else ""
            setattr(self, key, path)
            player.setSource(QUrl.fromLocalFile(path) if path else QUrl())
        self.extra.sync()
        self.select(0) if clips else self.refresh()

    # ----- media -----
    def import_media(self, paths=None):
        paths = paths or QFileDialog.getOpenFileNames(self, "Import videos", "",
                                                      "Videos, pictures and audio (*.mp4 *.mov *.mkv *.avi *.webm *.wmv *.m4v *.png *.jpg *.jpeg *.bmp *.webp *.mp3 *.wav *.m4a *.aac *.ogg *.flac)")[0]
        # A drag/drop or file-picker selection can contain the same Windows file
        # more than once (different case, relative path, or slash direction).
        # Keep the first spelling and submit only one decode job per real file.
        unique, seen = [], set()
        for path in paths:
            key = os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(path))))
            if key not in seen:
                seen.add(key)
                unique.append(path)
        paths = unique
        audio = [p for p in paths if p.lower().endswith((".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"))]
        for path in audio:
            hulma_autocaption.to_bin(self, path)
        paths = [p for p in paths if p not in audio]
        self.timeline.update()
        import hulma_home
        hulma_home.add_media(paths + audio)       # listed on the Studio home page
        if not paths:
            return
        # Import is a library operation only. A separate, explicit drag or
        # double-click is required before media is inserted into the timeline.
        self.media_only.update(os.path.normcase(os.path.abspath(path)) for path in paths)
        self.pending += len(paths)
        # one loading card per file, stacked: later uploads go on top
        jobs = [next(self.import_ids) for _ in paths]
        stops = [Job() for _ in paths]

        def cancel(path, stop):
            stop.set()
            self.pending -= 1
            self.auto_button.setEnabled(not self.pending)
            self.media_only.discard(os.path.normcase(os.path.abspath(path)))
            self.log(f"Import cancelled: {os.path.basename(path)}")
        if getattr(self, "dnd", None):
            for job, path, stop in zip(jobs, paths, stops):
                self.dnd.uploads.add(job, os.path.basename(path), lambda p=path, s=stop: cancel(p, s))
        self.log(f"Reading {len(paths)} media item(s) into the Media Bin…")
        self.auto_button.setEnabled(False)

        def work(paths=list(paths), jobs=jobs):
            for job, path, stop in zip(jobs, paths, stops):
                def report(percent, job=job, stop=stop):
                    stop.check()
                    if getattr(self, "dnd", None):
                        self.dnd.progress.emit(job, int(percent))
                try:
                    try:
                        report(0)
                        media = engine.load_media(path, report)
                        report(100)
                        stop.post(self.loaded.emit, media, "")
                    except Exception as e:
                        report(-1)                  # -1 = failed
                        stop.post(self.loaded.emit, None, f"{os.path.basename(path)}: {e}")
                except Cancelled:
                    continue                        # on to the next file
        threading.Thread(target=work, daemon=True).start()

    def media_ready(self, media, error):
        self.pending -= 1
        self.auto_button.setEnabled(not self.pending)
        if not media:
            return self.log(f"Could not open. {error}")
        studio.tile(self, media, qimage(media["frames"][len(media["frames"]) // 4]))
        # Still images are decoded through a cached temporary MP4; use their
        # original source path when matching the Media Bin-only import request.
        source_path = media.get("source") or media["path"]
        key = os.path.normcase(os.path.abspath(source_path))
        if key in self.media_only:                        # imported to Media Bin; wait for explicit placement
            self.media_only.discard(key)
            return self.log(f"Added to Media: {media['name']}. Drag it to the timeline when ready.")
        self.remember()
        self.clips.append(engine.new_clip(media))
        self.log(f"Now on the timeline: {media['name']} ({media['dur']:.0f}s).")
        self.select(len(self.clips) - 1)

    def add_again(self, item):
        if not self.busy() and item.media.get("kind") == "audio":
            return hulma_autocaption.place_audio(self, item.media, self.position() if self.clips else 0.0)
        if not self.busy():
            self.remember()
            self.clips.append(engine.new_clip(item.media))
            self.select(len(self.clips) - 1)

    def set_track(self, key, clear=False):
        path = ""
        if not clear:
            path = QFileDialog.getOpenFileName(self, key.title(), "", "Audio (*.mp3 *.wav *.m4a *.aac *.ogg)")[0]
            if not path:
                return
        self.remember()
        setattr(self, key, path)
        self.tracks[key].setSource(QUrl.fromLocalFile(path) if path else QUrl())
        self.timeline.update()

    # ----- playback -----
    def skip(self, way):
        """Previous / next clip. At the first or last clip it goes to the start or end of the video."""
        if not self.clips:
            return
        playing, now = self.playing(), self.position()
        starts = [0.0]
        for c in self.clips:
            starts.append(starts[-1] + length(c))
        if way < 0:
            n = max((i for i in range(len(self.clips)) if starts[i] < now - .5), default=0)
            return self.select(n, 0.0, playing)
        n = next((i for i in range(len(self.clips)) if starts[i] > now + .05), None)
        if n is not None:
            return self.select(n, 0.0, playing)
        self.select(len(self.clips) - 1, max(0.0, length(self.clips[-1]) - .05))

    def seek_loaded(self, status):
        """A newly opened video ignores a jump until it has loaded, so jump again then."""
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self.pending_seek is not None:
            at, self.pending_seek = self.pending_seek, None
            self.player.setPosition(at)

    def select(self, n, at=0.0, play=False):
        if not 0 <= n < len(self.clips):
            return
        self.current, c = n, self.clips[n]
        self.tail, self.tail_run = None, False
        url = QUrl.fromLocalFile(plus.preview_path(c["path"]))
        if self.player.source() != url:
            self.player.setSource(url)
            self.pending_seek = int((c["start"] + at * c["speed"]) * 1000)
        else:
            self.pending_seek = None
        self.player.setPlaybackRate(c["speed"])
        self.player.setPosition(int((c["start"] + at * c["speed"]) * 1000))
        self.player.play() if play else self.player.pause()
        self.refresh()

    def go(self, t):
        t = max(0.0, t)
        end, clips_end = self.duration(), self.clips_length()
        if not self.clips:
            if end:
                self.tail = min(t, end)
                if self.tail_run:
                    self.run_tail()
                self.stage.refresh()
            return
        if self.clips and t > clips_end and end > clips_end:     # in the part with layers only
            playing = self.playing()
            self.select(len(self.clips) - 1, length(self.clips[-1]))
            self.tail = min(t, end) - clips_end
            if playing:
                self.run_tail()
            return self.stage.refresh()
        for n, c in enumerate(self.clips):
            if t <= length(c) or n == len(self.clips) - 1:
                return self.select(n, min(t, length(c)), self.playing())
            t -= length(c)

    def toggle_play(self):
        if self.busy():
            return
        if not self.clips and self.tail is not None:          # only layers (V2 and up)
            if self.tail_run:
                self.tail_run = False
            else:
                self.run_tail(0.0 if self.tail >= self.duration() - .1 else self.tail)
            return
        if not self.clip():
            return
        if self.playing():
            self.tail_run = False
            self.player.pause()
        elif self.current == len(self.clips) - 1 and self.position() >= self.duration() - .1:
            self.select(0, play=True)
        elif self.tail is not None:
            self.run_tail()
        elif self.current == len(self.clips) - 1 and self.inside() >= length(self.clip()) - .1 \
                and self.duration() > self.clips_length():
            self.run_tail(0.0)
        else:
            self.player.play()

    def next_clip(self):
        if self.tail is not None:
            return
        if not self.playing() and self.player.mediaStatus() != QMediaPlayer.EndOfMedia:
            return
        if self.current + 1 < len(self.clips):
            self.select(self.current + 1, play=True)
        else:
            self.player.pause()
            if self.duration() > self.clips_length() + .01:     # carry on with the layers
                self.run_tail(0.0)

    def tick(self):
        if not self.clips:                      # V1 is empty: layers can still play
            if not self.duration():
                self.tail, self.tail_run = None, False
            elif self.tail is None:
                self.tail = 0.0
                self.stage.refresh()
        if self.tail is not None:
            rest = self.duration() - self.clips_length()
            if self.tail_run:
                self.tail = self.tail_from + self.tail_clock.elapsed() / 1000
            if self.tail >= rest:
                self.tail = max(0.0, rest)
                if self.tail_run:
                    self.tail_run = False
                    self.stage.update()
        c = self.clip()
        if c and self.tail is None and self.playing() and self.player.position() >= c["end"] * 1000:
            self.next_clip()
        playing, position = self.playing(), self.position()
        self.extra.tick(position, playing)
        self.audio.tick(position, playing)
        c = self.clip()
        self.sound.setMuted(bool(c and c["mute"]) or self.pip.recording())
        self.pip.show()
        self.style_tools.tick(position, playing)
        self.adv.tick()
        self.sound.setVolume(min(1.0, c["vol"] * hulma_style.volume_at(c, self.fx.now(c))) if c else 1.0)
        project.follow(self)
        hulma_link.sync(self)
        self.lanes.fit()
        for player in self.tracks.values():
            if player.source().isEmpty():
                continue
            if not playing:
                player.pause()
            elif player.playbackState() != QMediaPlayer.PlayingState:
                player.setPosition(int(position * 1000)); player.play()
        self.play_button.setIcon(icon("pause" if playing else "play", ACCENT_TEXT))
        self.time.setText(f"{clock(position)}  /  {clock(self.duration())}")
        if playing:
            self.stage.update()
        self.timeline.update()

    # ----- panels -----
    def sync_inspector(self):
        item = target.current(self)
        c = target.view(item)
        layer = target.is_layer(item)
        for key, (slider, factor, _, label, show) in self.sliders.items():
            usable = target.supports(item, key)
            slider.blockSignals(True)
            if key == "scale":                    # a layer can be far smaller than the main video
                slider.setMinimum(5 if layer else 50)
            slider.setValue(round(c[key] * factor) if item else 0)
            slider.blockSignals(False)
            slider.setEnabled(usable)
            slider.setToolTip("" if usable or not item else target.why_not(item))
            label.setText(show(c[key]) if usable else "")
        for key, (box, _) in self.checks.items():
            usable = target.supports(item, key)
            box.setChecked(bool(usable and c[key]))
            box.setEnabled(usable)
            box.setToolTip("" if usable or not item else target.why_not(item))
        words = c["text"] if target.supports(item, "text") else ""
        if self.text_box.text() != words:
            self.text_box.setText(words)
        self.text_box.setEnabled(target.supports(item, "text"))
        if self.fx:
            self.fx.sim.blockSignals(True)
            self.fx.sim.setValue(round(c["sim"] * 100))
            self.fx.sim.blockSignals(False)
        clip = self.clip()
        self.trans_box.setCurrentIndex(max(0, self.trans_box.findData(clip["trans"] if clip else "")))
        if getattr(self, "info", None):
            self.info.setText(f"Editing: {target.name(self, item)}" if item else "")

    def refresh(self):
        c = self.clip()
        if not c:
            self.current = -1
            self.tail, self.tail_run = (0.0 if not self.clips and self.duration() else None), False
            self.player.setSource(QUrl())
            self.stage.frame = None
        self.sync_inspector()
        self.stage.refresh()
        self.timeline.fit()

    def set_value(self, key, value):
        item = target.current(self)
        if not target.supports(item, key) or self.director.running:
            return
        if key == "speed" and target.is_layer(item):
            target.set_speed(item, value)
        else:
            item[key] = value
        if target.is_layer(item):
            if key in ("scale", "x", "y"):
                self.pip.edited(item)
            if key == "text":
                self.extra.sync()
        else:
            if key in ("scale", "x", "y"):
                self.fx.record()
            if key == "speed":
                self.player.setPlaybackRate(value)
        self.sync_inspector()
        self.stage.refresh(); self.timeline.update()

    def set_aspect(self, index):
        self.vertical = index != 0          # every non-landscape size fills and crops
        self.canvas = engine.SIZES[index]
        self.stage.refresh()

    def reset_values(self, **values):
        item = target.current(self)
        values = {k: v for k, v in values.items() if target.supports(item, k)}
        if item and values:
            self.remember()
            if target.is_layer(item) and "speed" in values:
                target.set_speed(item, values.pop("speed"))
            item.update(values)
            if not target.is_layer(item):
                self.player.setPlaybackRate(item["speed"])
            self.refresh()

    def grade_all(self):
        item = target.current(self)
        if item:
            self.remember()
            values = {k: target.view(item)[k] for k in ("bright", "contrast", "sat", "warmth")}
            for c in self.clips + [l for l in self.layers if l["kind"] in target.VISUAL]:
                c.update(values)
            self.refresh()

    # ----- editing -----
    def cut(self):
        c = self.clip()
        if self.busy() or not c:
            return
        at = self.player.position() / 1000
        if c["start"] + .2 < at < c["end"] - .2:
            self.remember()
            self.clips.insert(self.current + 1, engine.copy_clip(c, start=at, text="", fadein=0.0))
            c["end"], c["fadeout"] = at, 0.0
            self.refresh()

    def delete(self):
        if self.busy() or self.keys.delete_selected() or not self.clip():
            return
        self.remember()
        del self.clips[self.current]
        self.current = min(self.current, len(self.clips) - 1)
        self.select(self.current) if self.clips else self.refresh()

    # ----- the AI -----
    def run_plan(self, steps):
        self.remember()
        self.player.pause()
        self.tabs.setCurrentIndex(0)
        self.set_locked(True)
        self.director.start(steps)

    def analyze_scenes(self):
        """Inspect already-decoded footage and show a read-only scene report."""
        if self.busy():
            return
        if not self.clips:
            return self.log("Import a video first.")
        self.analyze_button.setEnabled(False)
        try:
            reports = []
            for clip in self.clips[:20]:
                media = clip.get("media") or {}
                report = hulma_ai_analysis.analyze_media(
                    media, float(clip.get("start", 0)), float(clip.get("end", media.get("dur", 0)))
                )
                reports.extend(hulma_ai_analysis.format_report(report))
            self.log("HULMA VISUAL ANALYSIS")
            for line in reports:
                self.log(line)
        except Exception as exc:
            self.log(f"Visual analysis unavailable: {exc}")
        finally:
            self.analyze_button.setEnabled(True)

    def understand_scenes(self):
        """Run optional Ollama image understanding away from the Qt UI thread."""
        if self.busy() or (self.scene_thread and self.scene_thread.is_alive()):
            return
        if not self.clips:
            return self.log("Import a video first.")
        try:
            model = hulma_ai_vision.choose_model()
        except Exception as exc:
            self.log(str(exc))
            return
        # Keep references to decoded media alive while the worker reads the immutable frames.
        jobs = []
        seen = set()
        for clip in self.clips:
            media = clip.get("media") or {}
            path = media.get("path") or clip.get("path")
            if not path or path in seen or not os.path.isfile(path):
                continue
            seen.add(path)
            try:
                report = hulma_ai_analysis.analyze_media(
                    media, float(clip.get("start", 0)), float(clip.get("end", media.get("dur", 0))), max_scenes=5
                )
                jobs.append((path, report))
            except Exception as exc:
                self.log(f"Cannot analyze {media.get('name', path)}: {exc}")
        if not jobs:
            return self.log("No accessible video files were found in the timeline.")
        self.understand_button.setEnabled(False)
        self.analyze_button.setEnabled(False)
        self.log(f"Starting local scene understanding with {model}…")
        stop = Job()

        def cancel():
            stop.set()
            self.scene_thread = None
            self.understand_button.setEnabled(True); self.analyze_button.setEnabled(True)
            self.log("Scene understanding cancelled.")
        self.tasks.start("scenes", "Understanding scenes", cancel=cancel)
        total = max(1, min(12, sum(min(5, len(r.get("scenes", []))) for _, r in jobs)))
        def work():
            results = []
            try:
                remaining = 12
                for path, report in jobs:
                    if remaining <= 0:
                        break
                    def progress(index, count, timestamp, filename=report.get("file", "video"), before=12 - remaining):
                        stop.post(self.scene_understanding_progress.emit,
                            f"Understanding {filename}: scene {index}/{count} at {timestamp:.1f}s… {(before + index - 1) * 100 // total}%"
                        )
                    result = hulma_ai_vision.understand_scenes(
                        path, report, model=model, max_scenes=min(remaining, 5), progress=progress
                    )
                    results.append(result)
                    remaining -= len(result.get("scenes", []))
                stop.post(self.scene_understood.emit, results, "")
            except Exception as exc:
                stop.post(self.scene_understood.emit, results, str(exc))
        self.scene_thread = stop.start(work)

    def scene_understanding_done(self, reports, error):
        self.tasks.finish("scenes", not error)
        self.understand_button.setEnabled(True)
        self.analyze_button.setEnabled(True)
        if error:
            self.log(f"Scene understanding stopped: {error}")
        if not reports:
            return
        self.log("HULMA AI SCENE UNDERSTANDING")
        for report in reports:
            for line in hulma_ai_vision.format_understanding(report):
                self.log(line)
        self.log("Scene descriptions are suggestions. Review the actual footage before applying edits.")

    def create_intelligent_first_cut(self):
        """Run the same visual analysis, then present an editorial first-cut proposal."""
        self.generate_storyboard(mode="intelligent")

    def generate_storyboard(self, mode="storyboard"):
        """Analyze representative moments and open a reviewable storyboard; timeline remains untouched."""
        if self.busy() or (self.storyboard_thread and self.storyboard_thread.is_alive()):
            return
        if not self.clips:
            return self.log("Import a video first.")
        try:
            model = hulma_ai_vision.choose_model()
        except Exception as exc:
            return self.log(str(exc))
        jobs = [(i, dict(c)) for i, c in enumerate(self.clips) if (c.get("media") or {}).get("path") or c.get("path")]
        if not jobs:
            return self.log("No accessible video clips are available for the storyboard.")
        self.storyboard_mode = mode
        self.set_locked(True)
        self.storyboard_button.setEnabled(False)
        self.understand_button.setEnabled(False)
        self.analyze_button.setEnabled(False)
        self.log(f"Generating AI storyboard with {model}. This may take a few minutes…")
        stop = Job()

        def cancel():
            stop.set()
            self.storyboard_thread = None
            self.set_locked(False)
            for button in (self.storyboard_button, self.understand_button, self.analyze_button):
                button.setEnabled(True)
            self.storyboard_mode = "storyboard"
            self.log("Analysis cancelled. Your timeline was not changed.")
        self.tasks.start("story", "Analyzing your video", cancel=cancel)
        def work():
            try:
                result = hulma_storyboard.build_storyboard(
                    jobs, model=model, segment_seconds=7.0, max_segments=18,
                    progress=lambda message: stop.post(self.storyboard_progress.emit, message))
                stop.post(self.storyboard_ready.emit, result, "")
            except Exception as exc:
                stop.post(self.storyboard_ready.emit, None, str(exc))
        self.storyboard_thread = stop.start(work)

    def storyboard_done(self, storyboard, error):
        self.tasks.finish("story", not error)
        self.set_locked(False)
        self.storyboard_button.setEnabled(True)
        self.understand_button.setEnabled(True)
        self.analyze_button.setEnabled(True)
        if error:
            self.log(f"Storyboard generation failed: {error}")
            return
        if not storyboard or not storyboard.get("cards"):
            self.log("No storyboard moments could be generated from the selected footage.")
            return
        self.log(f"Storyboard ready: {len(storyboard['cards'])} moments. Review the thumbnails and proposed sequence.")
        if self.storyboard_mode == "intelligent":
            plan = hulma_intelligent_edit.recommend_first_cut(
                storyboard.get("suggested_order", storyboard["cards"]),
                target_seconds=self.length_box.value(), pacing="Balanced")
            self.log(f"Intelligent first cut proposes {len(plan['cards'])} moments ({plan['estimated_seconds']}s).")
            selected = hulma_intelligent_edit.show_first_cut_dialog(self, plan)
        else:
            selected = hulma_storyboard.show_storyboard_dialog(self, storyboard)
        intelligent = self.storyboard_mode == "intelligent"
        self.storyboard_mode = "storyboard"
        if not selected:
            self.log("Storyboard/first cut cancelled. Your timeline was not changed.")
            return
        self.apply_storyboard(selected, intelligent=intelligent)

    def apply_storyboard(self, cards, intelligent=False):
        """Apply only approved storyboard moments as source-time clip ranges; Ctrl+Z restores the prior edit."""
        if self.busy() or not cards:
            return
        old_clips = self.clips
        new_clips = []
        title_used = set()
        for card in cards:
            source_index = int(card.get("clip_index", -1))
            if not 0 <= source_index < len(old_clips):
                continue
            source = old_clips[source_index]
            start, end = float(card["start"]), float(card["end"])
            if end <= start:
                continue
            # Preserve source clip styling and media linkage while creating independent timeline ranges.
            transition = card.get("transition_in", "") if intelligent else ""
            clone = engine.copy_clip(source, start=start, end=end, fadein=0.0, fadeout=0.0,
                                     trans=transition if len(new_clips) else "", tdur=.45)
            if intelligent and not new_clips:
                clone["fadein"] = .65
            if source_index in title_used:
                clone["text"] = ""  # avoid duplicating an existing title across every storyboard segment
            else:
                title_used.add(source_index)
            new_clips.append(clone)
        if not new_clips:
            self.log("No valid storyboard moments were selected; timeline unchanged.")
            return
        if intelligent and new_clips:
            new_clips[-1]["fadeout"] = .8
        self.remember()
        self.clips = new_clips
        self.select(0)
        label = "intelligent first cut" if intelligent else "storyboard moments"
        self.log(f"Applied {len(new_clips)} approved {label} to the timeline. Press Ctrl+Z to restore the previous timeline.")

    def open_creative_library(self):
        if self.busy():
            return self.log("Finish the current operation before opening Creative Assets.")
        hulma_creative_library.library_dialog(self, self)

    def open_project_intelligence(self):
        if self.busy():
            return self.log("Finish the current operation before running Project Intelligence.")
        hulma_project_intelligence.intelligence_dialog(self, self)

    def ai_editing_polish(self):
        """Analyze footage first, then create a scene-grounded editorial review."""
        if self.busy() or not self.clips:
            return self.log("Import a video and finish any running operation first.")
        if self.editorial_thread and self.editorial_thread.is_alive():
            return self.log("Editorial analysis is already running.")
        jobs = [(i, c) for i, c in enumerate(self.clips)
                if c.get("path") and not c.get("path", "").lower().endswith(engine.IMAGES)]
        if not jobs:
            return self.log("No accessible video clips are available for scene-aware editing.")
        self.set_locked(True)
        self.polish_button.setEnabled(False)
        self.log("AI Director is analyzing scene descriptions before recommending titles, transitions and pacing…")
        stop = Job()

        def cancel():
            stop.set()
            self.editorial_thread = None
            self.set_locked(False)
            for button in (self.polish_button,):
                button.setEnabled(True)
            self.log("Analysis cancelled. Your timeline was not changed.")
        self.tasks.start("story", "Analyzing your video", cancel=cancel)
        def work():
            try:
                result = hulma_storyboard.build_storyboard(
                    jobs, segment_seconds=6.0, max_segments=30,
                    progress=lambda message: stop.post(self.storyboard_progress.emit, message))
                plan = hulma_ai_suite.build_editorial_plan(result.get("cards", []), self.clips)
                stop.post(self.editorial_ready.emit, plan, "")
            except Exception as exc:
                stop.post(self.editorial_ready.emit, None, str(exc))
        self.editorial_thread = stop.start(work)

    def editorial_plan_ready(self, plan, error):
        self.tasks.finish("story", bool(plan) and not error)
        self.set_locked(False)
        self.polish_button.setEnabled(True)
        if error or not plan:
            return self.log(f"Scene-aware editorial analysis failed: {error or 'No plan was produced.'}")
        reviewed = hulma_ai_suite.review_dialog(self, plan)
        if reviewed is None:
            return self.log("Editorial review cancelled. Your timeline was not changed.")
        self.remember()
        for suggestion in reviewed["clips"]:
            index = suggestion["index"]
            if not 0 <= index < len(self.clips):
                continue
            clip = self.clips[index]
            clip["trans"] = suggestion["transition"] if index else ""
            clip["tdur"] = .45 if suggestion["transition"] and index else 0.0
            if reviewed["audio_cleanup"] and clip.get("media", {}).get("audio"):
                # Existing renderer chain: high-pass, FFmpeg denoise and loudness normalization.
                clip["voice"] = True
            if reviewed["apply_pacing"]:
                speed = max(.1, float(clip.get("speed", 1)))
                source_duration = max(0.0, float(clip.get("end", 0)) - float(clip.get("start", 0)))
                target_source = suggestion["target_duration"] * speed
                if source_duration > target_source and target_source >= 1.0 * speed:
                    clip["end"] = float(clip["start"]) + target_source
            if reviewed["titles"] and suggestion.get("title"):
                at = sum(engine.length(c) for c in self.clips[:index])
                # Keep titles short and fully editable as ordinary text layers.
                self.layers.append(dict(kind="text", path="", text=suggestion["title"],
                    start=round(at + .15, 2), dur=min(3.5, max(1.0, engine.length(clip) - .2)),
                    x=0.0, y=-self.canvas[1] * .34, scale=1.08, font="Arial",
                    color="#ffffff", outline="#17120c", bg="#66000000", auto_title=True))
        self.extra.sync(); self.stage.refresh(); self.timeline.update()
        self.log("Applied approved scene-aware titles, transitions, audio enhancement and pacing. Ctrl+Z restores the previous edit.")
        if reviewed["captions"]:
            self.extra.caption()

    def run_master_director(self):
        report = hulma_master_director.master_director_report(self)
        blueprint = hulma_master_director.build_director_blueprint(self)
        # Keep project-integrity warnings alongside the broader editorial blueprint.
        if report["timeline"]["issues"]:
            blueprint["recommendations"] = list(report["timeline"]["issues"]) + blueprint["recommendations"]
        hulma_master_director.show_director_blueprint(self, blueprint, report["hardware"])
        self.log("AI Director Master Blueprint completed: story structure, pacing, audio coverage and production risks reviewed. No edits were applied.")

    def choose_export_profile(self):
        names = list(hulma_master_director.EXPORT_PROFILES)
        name, ok = QInputDialog.getItem(self, "Smart Export Profile", "Choose the target platform:", names, 0, False)
        if not ok:
            return
        profile = hulma_master_director.EXPORT_PROFILES[name]
        self.aspect.setCurrentIndex(profile["aspect_index"])
        self.log(f"Export profile selected: {name} ({profile['target']}). Confirm the output dimensions in the export workflow.")
        QMessageBox.information(self, "Export profile selected",
            f"{name}\\nAspect ratio: {profile['ratio']}\\nTarget: {profile['target']}\\n\\nThe project canvas has been switched to the matching aspect ratio. Review framing before export.")

    def show_performance_report(self):
        hardware, recommendations = hulma_master_director.hardware_report()
        body = [f"Platform: {hardware['platform']}", f"CPU threads: {hardware['cpu_count']}",
                f"RAM: {hardware['ram_gb'] if hardware['ram_gb'] is not None else 'Not available'} GB",
                f"GPU: {hardware['gpu']}", f"FFmpeg: {hardware['ffmpeg']}", "", "Recommendations:"]
        body.extend("• " + item for item in recommendations)
        body.append("\\nHardware detection is advisory. The actual encoder depends on the FFmpeg build and installed drivers.")
        QMessageBox.information(self, "Hardware & Render Optimization", "\\n".join(body))
        self.log("Hardware and render optimization report completed.")

    def manage_project_versions(self):
        if not self.project_path or not os.path.isfile(self.project_path):
            QMessageBox.information(self, "Project Versions", "Save this project as a .hulma file first. Then create a version snapshot.")
            return
        choice, ok = QInputDialog.getItem(self, "Project Versions", "Choose an action:",
                                          ["Create version snapshot", "Restore a previous version"], 0, False)
        if not ok:
            return
        if choice == "Create version snapshot":
            try:
                if not project.save(self):
                    return
                target = hulma_master_director.save_version(self.project_path)
                QMessageBox.information(self, "Version saved", f"Recovery snapshot created:\\n{target}")
                self.log("Project version snapshot created.")
            except Exception as exc:
                QMessageBox.warning(self, "Version snapshot failed", str(exc))
            return
        versions = hulma_master_director.list_versions(self.project_path)
        if not versions:
            return QMessageBox.information(self, "Project Versions", "No saved version snapshots were found.")
        labels = [f"{v.name} — {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(v.stat().st_mtime))}" for v in versions]
        selected, ok = QInputDialog.getItem(self, "Restore Project Version", "Select a snapshot:", labels, 0, False)
        if not ok:
            return
        if QMessageBox.question(self, "Confirm restore",
                "The current project file will be backed up, then replaced by the selected snapshot. Close and reopen the project to load it. Continue?") != QMessageBox.Yes:
            return
        try:
            target = hulma_master_director.restore_version(versions[labels.index(selected)], self.project_path)
            QMessageBox.information(self, "Version restored", f"Restored file:\\n{target}\\n\\nClose and reopen this project to load the restored version.")
            self.log("A project snapshot was restored; reopen the project to load it.")
        except Exception as exc:
            QMessageBox.warning(self, "Restore failed", str(exc))

    def run_final_review(self):
        report = hulma_ai_suite.final_review(self.clips, self.layers, self.sounds)
        hulma_ai_suite.show_final_review(self, report)
        self.log("Final review completed: timeline integrity checks shown. Watch and listen to the rendered result before publishing.")

    def build_autonomous_director_cut(self):
        """Create and apply an explicitly approved first cut from Media Bin assets."""
        if self.busy() or self.pending:
            return
        assets = []
        for index in range(self.library.count()):
            media = hulma_autocaption.picture_media(self.library.item(index))
            if media:
                assets.append(media)
        for clip in self.clips:
            media = clip.get("media")
            if media and all(media is not existing for existing in assets):
                assets.append(media)
        if not assets:
            return self.log("Import video or picture assets into the Media Bin before building an AI Director Cut.")
        style = self.style_box.currentText()
        target = self.length_box.value() if style == "Highlights" else 45
        plan = hulma_autonomous_director.build_plan(assets, target, style)
        if not plan.get("cards"):
            return self.log("AI Director could not find usable shots in the imported media.")
        approved = hulma_autonomous_director.review_plan(self, plan, bool(self.clips))
        if approved is None:
            return self.log("AI Director Cut cancelled. The current project was not changed.")
        if self.busy():
            return
        self.remember()
        rebuilt = []
        style_data = engine.STYLES.get(style, engine.STYLES.get("Cinematic", {}))
        new_scenes = []
        cursor = 0.0
        previous_role = None
        for index, card in enumerate(approved):
            media = card.get("media")
            if not isinstance(media, dict) or not media.get("path"):
                continue
            start, end = float(card.get("start", 0)), float(card.get("end", 0))
            if end <= start:
                continue
            clip = engine.new_clip(media, start, end)
            try:
                clip.update(engine.grade(clip, style_data))
            except Exception:
                pass
            transition = str(card.get("director_transition", "") or "")
            if transition not in ("", "fade", "slideleft", "wipeleft", "zoomin"):
                transition = "fade"
            clip["trans"] = "" if not rebuilt else transition
            clip["tdur"] = .45 if clip["trans"] else 0.0
            if not rebuilt:
                clip["fadein"] = float(style_data.get("fade", .4))
            rebuilt.append(clip)
            role = str(card.get("role", "Scene"))
            if not rebuilt[:-1] or role != previous_role:
                new_scenes.append({"name": role.title()[:80], "at": round(cursor, 2)})
            title = str(card.get("director_title", "")).strip()
            if title:
                self.layers.append(dict(kind="text", path="", text=title, start=round(cursor + .15, 2),
                    dur=min(3.5, max(1.0, engine.length(clip) - .2)), x=0.0,
                    y=-self.canvas[1] * .34, scale=1.08, font="Arial", color="#ffffff",
                    outline="#17120c", bg="#66000000", auto_title=True))
            cursor += engine.length(clip)
            previous_role = role
        if not rebuilt:
            # Restore the just-created undo snapshot if the proposed assets became invalid.
            self.undo_stack.pop()
            return self.log("No valid shots remained in the approved plan; timeline was not changed.")
        self.clips = rebuilt
        self.scenes = new_scenes
        self.current = -1
        self.extra.sync(); self.stage.refresh(); self.timeline.fit(); self.timeline.update()
        self.select(0)
        self.log(f"AI Director Cut applied: {len(rebuilt)} shots from {plan['asset_count']} unique assets, {len(new_scenes)} scene markers. Existing audio was preserved. Ctrl+Z restores the previous edit.")

    def ai_setup(self):
        hulma_setup.run(self)

    def auto_edit(self, style=None, target=None):
        if self.busy() or self.pending:
            return
        if not self.clips and not self.library.count():
            return self.log('Import videos or pictures first.')
        style = style or self.style_box.currentText()
        if target is None and style == "Highlights":
            target = self.length_box.value()
        # Build from every decoded Media Bin asset, not only the clips already
        # placed on the timeline. Keep the legacy measurement edit as a safe
        # fallback for a single source or incomplete analysis data.
        assets = []
        for index in range(self.library.count()):
            item = self.library.item(index)
            media = hulma_autocaption.picture_media(item)
            if media:
                assets.append(media)
        for clip in self.clips:
            media = clip.get("media")
            if media and all(media is not x for x in assets):
                assets.append(media)
        if not assets:
            return self.log('Import videos or pictures first.')
        if len(assets) >= 2:
            return self.creative_director_edit(style=style, target=target)
        title = self.name_box.text().strip()
        if any(c["text"] for c in self.clips):
            title = ""
        self.music_style = style          # ai_done adds the music when the edit ends
        self.run_plan(engine.plan_auto_edit(self.clips, style, title, target))

    def creative_director_edit(self, style=None, target=None, look=None, caption_style=None,
                               transition=None, aspect=None):
        """Create a varied, asset-aware first cut and apply only after user approval."""
        if self.busy() or self.pending:
            return
        style = style or self.style_box.currentText()
        assets = []
        for index in range(self.library.count()):
            media = hulma_autocaption.picture_media(self.library.item(index))
            if media:
                assets.append(media)
        for clip in self.clips:
            media = clip.get("media")
            if media and all(media is not x for x in assets):
                assets.append(media)
        if not assets:
            return self.log("Import at least one video or picture into the Media Bin first.")
        if target is None:
            target = self.length_box.value() if style == "Highlights" else 45
        max_shot = float(engine.STYLES.get(style, {}).get("shot", 5.0))
        plan = hulma_creative_director.build_plan(assets, target, style, max_shot)
        if not plan.get("cards"):
            return self.log("Creative Director could not find usable moments in the imported assets.")
        self.log(f"Creative Director prepared {len(plan['cards'])} moments from {plan['asset_count']} unique assets.")
        approved = hulma_creative_director.review_plan(self, plan)
        if approved is None:
            self.crew.extras = None; self.agent.queue.clear()
            return self.log("Creative first cut cancelled. Your timeline was not changed.")
        if not approved:
            self.crew.extras = None; self.agent.queue.clear()
            return self.log("No moments were approved. Your timeline was not changed.")
        style_data = engine.STYLES.get(style, engine.STYLES["Cinematic"])
        rebuilt = []
        for index, card in enumerate(approved):
            media = card["media"]
            clip = engine.new_clip(media, float(card["start"]), float(card["end"]))
            try:
                clip.update(engine.grade(clip, style_data))
            except Exception:
                pass
            clip["scale"] = float(style_data.get("zoom", 1.0)) if index % 2 else 1.0
            clip["trans"] = transition or (card.get("transition") if index else "")
            clip["tdur"] = .45 if clip["trans"] else 0.0
            if index == 0:
                clip["fadein"] = float(style_data.get("fade", .4))
            if index == len(approved) - 1:
                clip["fadeout"] = max(.45, float(style_data.get("fade", .4)))
            rebuilt.append(clip)
        if not rebuilt:
            return self.log("No valid clips were produced; timeline unchanged.")
        if aspect is not None:
            self.aspect.setCurrentIndex(int(aspect))
        if look or transition or caption_style:
            self.crew.extras = dict(look=look, trans=transition, captions=bool(caption_style))
        if caption_style:
            self.pro.styles.setCurrentText(caption_style)
        self.log(f"{len(self.layout_tools.rail)} AI mouse: arranging {len(rebuilt)} shots from {plan['asset_count']} assets.")
        self.crew.start(rebuilt, style, build=True)

    def set_locked(self, locked):
        for i in range(1, self.tabs.count()):
            self.tabs.widget(i).setEnabled(not locked)
        for w in (self.auto_button, self.analyze_button, self.understand_button, self.storyboard_button, self.intelligent_button, self.autonomous_cut_button, self.polish_button, self.final_review_button, self.creative_library_button, self.project_intelligence_button, self.master_director_button, self.export_profiles_button, self.performance_button, self.version_button, self.ask, self.style_box, self.import_button, self.export_button,
                  self.aspect, self.open_button, self.save_button, self.save_as_button, self.undo_button, self.redo_button, self.name_box, self.library):
            w.setEnabled(not locked)
        for w in (self.pause_button, self.skip_button, self.stop_button):
            w.setEnabled(locked)
        self.pause_button.setText("Pause")

    def pause_ai(self):
        self.director.paused = not self.director.paused
        self.crew.paused = self.director.paused
        self.pause_button.setText("Resume" if self.director.paused else "Pause")

    def ai_done(self):
        self.set_locked(False)
        self.tabs.setCurrentIndex(0)
        self.select(0) if self.clips else self.refresh()
        style, self.music_style = self.music_style, None
        if style and self.clips:
            # the cuts are done; the AI mice finish with the tools
            return self.crew.start(self.clips, style, add_undo=False)
        wanted, self.captions_after = self.captions_after, False
        if wanted and self.clips:
            self.extra.caption()

    def review_best_takes(self):
        if not self.clips:
            return self.log("Import footage first to compare takes.")
        rows = hulma_production_intelligence.rank_takes(self.clips)
        body = "\n".join(f"{r['index']+1}. {r['name']} — {r['score']}/100 ({r['duration']:.1f}s)" for r in rows[:20])
        QMessageBox.information(self, "AI Multicam · Best-Take Review",
            "Ranks the current timeline clips using measured sharpness, exposure, motion and available audio. "
            "This is a review aid, not face/speaker synchronization; no clips are changed.\n\n" + body)
        self.log("Best-take comparison completed. Review the ranked clips before making multicam cuts.")

    def review_audio_intelligence(self):
        if not self.clips:
            return self.log("Import footage first to analyze audio.")
        rows = hulma_production_intelligence.audio_report(self.clips)
        if not rows:
            return self.log("No analyzed clip audio is available. Check that the source footage contains an audio stream.")
        report = "\n".join(f"{r['index']+1}. {r['name']} — level {r['rms']:.3f}, peak {r['peak']:.3f}, quiet {r['quiet']:.0%}" for r in rows[:20])
        candidates = [r for r in rows if r['needs_cleanup']]
        answer = QMessageBox.question(self, "Advanced Audio Intelligence",
            "Measured audio report (quiet sections may be intentional):\n\n" + report +
            "\n\nEnable Hulma's existing voice cleanup chain (high-pass, noise reduction and loudness leveling) "
            f"for {len(candidates)} clip(s) flagged for review? This is reversible with Ctrl+Z.",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if answer == QMessageBox.Yes and candidates:
            self.remember()
            for row in candidates:
                self.clips[row['index']]['voice'] = True
            self.refresh()
            self.log(f"Enabled existing audio cleanup on {len(candidates)} clip(s). Review the result before export.")

    def configure_smart_captions(self):
        if not self.clips:
            return self.log("Import a video with speech first.")
        scale, ok = QInputDialog.getDouble(self, "Caption styling", "Caption size", 1.0, .5, 2.0, 2)
        if not ok:
            return
        y, ok = QInputDialog.getDouble(self, "Caption styling", "Vertical position (0 = center; positive = lower)", 330.0, -900, 900, 0)
        if not ok:
            return
        self.caption_style_pending = (scale, y)
        self.extra.caption()
        self.log("Speech transcription started. Captions will remain editable text layers; transcription language is detected by the configured speech model.")

    def apply_intelligent_color(self):
        if not self.clips:
            return self.log("Import footage first to analyze color.")
        style, ok = QInputDialog.getItem(self, "AI Color Grading", "Choose a look to adapt per clip", ["Cinematic", "Vlog", "Wedding", "Tutorial"], 0, False)
        if not ok:
            return
        rows = hulma_production_intelligence.color_recommendations(self.clips, style)
        if not rows:
            return self.log("Color measurements are not available for the current clips.")
        if QMessageBox.question(self, "Apply AI Color Grade",
            f"Apply measured exposure, contrast, saturation and warmth adjustments to {len(rows)} clip(s) using the {style} look?\n\n"
            "You can undo this change with Ctrl+Z.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.remember()
        for row in rows:
            self.clips[row['index']].update(row['values'])
        self.refresh()
        self.log(f"Applied adaptive {style} grading to {len(rows)} clip(s). Review skin tones and mixed lighting before export.")

    def command(self):
        words = self.ask.text().lower().strip()
        self.ask.clear()
        if not words or self.busy():
            return
        self.log(f"You: {words}")
        if "vertical" in words or "tiktok" in words or "reels" in words or "9:16" in words:
            self.aspect.setCurrentIndex(1)
            return self.log('I set the project to 9:16.')
        if "landscape" in words or "16:9" in words:
            self.aspect.setCurrentIndex(0)
            return self.log('I set the project to 16:9.')
        if not self.clips:
            return self.log('Import a video first.')
        seconds = re.search(r"(\d+)\s*(?:s\b|sec|segundo)", words)
        if "highlight" in words or seconds:
            return self.auto_edit("Highlights", int(seconds.group(1)) if seconds else self.length_box.value())
        for found, style in (("cinematic", "Cinematic"), ("vlog", "Vlog"), ("talking", "Talking head")):
            if found in words and ("edit" in words or words == found):
                return self.auto_edit(style)
        if any(w in words for w in ("tahimik", "silence", "patlang")):
            plan = engine.plan_auto_edit(self.clips, self.style_box.currentText(), target=0)
            return self.run_plan([s for s in plan if s[0] in ("scan", "remove") or
                                  (s[0] == "split" and not s[1].get("carry"))])
        if any(w in words for w in ("kulay", "color", "cinematic")):
            style = engine.STYLES["Cinematic" if "cinematic" in words else self.style_box.currentText()]
            return self.run_plan([("set", dict(uid=c["uid"], values=engine.grade(c, style)), 'Adjusting the color.')
                                  for c in self.clips])
        if any(w in words for w in ("audio", "boses", "tunog", "stab", "alog")):
            key, message = (("stab", 'Stabilize is on. You will see it in the export.') if "stab" in words or "alog" in words
                            else ("voice", 'Voice cleanup is on. You will see it in the export.'))
            return self.run_plan([("set", dict(uid=c["uid"], values={key: True}), message) for c in self.clips])
        if "auto" in words or "edit" in words or "ayusin" in words:
            return self.auto_edit()
        self.log('I can do: auto edit, highlights (e.g. “30s”), remove silence, color/cinematic, voice, stabilize, vertical.')

    # ----- export -----
    def export(self):
        if self.rendering:
            return self.log("An export is already running.")
        if not self.clips and not self.layers:
            return self.log('Import a video first.')
        report = hulma_ai_suite.final_review(self.clips, self.layers, self.sounds)
        hulma_ai_suite.show_final_review(self, report)
        if report["issues"] and QMessageBox.question(self, "Export with issues?",
                "The final review found missing media or invalid timeline data. Export anyway?") != QMessageBox.Yes:
            return self.log("Export paused. Fix the reported issues and try again.")
        out = QFileDialog.getSaveFileName(self, "Export video", "hulma.mp4", "MP4 (*.mp4);;MP3 only (*.mp3);;GIF (*.gif)")[0]
        if not out:
            return
        sources = [c["path"] for c in self.clips] + [self.voiceover] + [x["path"] for x in self.sounds + self.layers] + [c["bgimg"] for c in self.clips]
        if os.path.normcase(os.path.abspath(out)) in {os.path.normcase(os.path.abspath(p)) for p in sources if p}:
            return self.log('Choose a new name so the original file is not replaced.')
        project.export(self, out, text_picture)

    def export_done(self, message, ok):
        self.rendering = False
        if self.progress:
            self.progress.finish(message, ok)
        self.log("Export finished." if ok else "Export did not finish.")

    # ----- window -----
    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "cursor_"):
            self.cursor_.setGeometry(self.rect())
            if self.progress:
                self.progress.place()
            if hasattr(self, "upper_splitter") and self.width() < 1180:
                self.upper_splitter.setSizes([190, max(420, self.width() - 510), 300])
            self.timeline.fit()

    def closeEvent(self, e):
        if (self.exporting or self.rendering) and QMessageBox.question(self, "Export", 'An export is still running. Close anyway?') != QMessageBox.Yes:
            return e.ignore()
        if not project.may_discard(self):
            return e.ignore()
        if self.pip.recording():
            self.pip.recorder.stop()
        if self.cancel_export:
            self.cancel_export.set()
        self.director.stop()
        self.tick_timer.stop()
        self.autosave.clear()
        for holder in self.extra.players.values():
            holder["player"].stop()
        for player, _ in self.audio.players.values():
            player.stop()
        for player in (self.player, *self.tracks.values()):
            player.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)
        e.accept()


def main():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    from pathlib import Path
    from PySide6.QtGui import QIcon
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent
    app.setWindowIcon(QIcon(str(base / "assets" / "icon.ico")))
    app.setStyle("Fusion")
    import hulma_home
    window = hulma_home.Home()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
