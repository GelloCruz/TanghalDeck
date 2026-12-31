"""The Text tab: heading and body text, ready-made designs, and drag and drop onto the preview or timeline."""
import math, random
from PySide6.QtCore import Qt, QObject, QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import (QColor, QDrag, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import *

MIME = "application/x-hulma-text"


def T(name, text, font, color, color2="", outline="", bg="", glow="", deco="", tilt=0, scale=1.3, cy=.5,
      anim="fade", width=8, space=0, shadow="#000000"):
    return dict(name=name, text=text, font=font, color=color, outline=outline, bg=bg, anim=anim, scale=scale, cy=cy,
                fx=dict(color2=color2, glow=glow, deco=deco, tilt=tilt, width=width, space=space, shadow=shadow))


HEADING = T("Heading", "Add heading", "Segoe UI Black", "#ffffff", scale=1.8)
BODY = T("Body text", "Add body text", "Segoe UI", "#ffffff", scale=.9, cy=.8)

CATEGORIES = {
    "Trending": [
        T("Neon Night", "GAME ON", "Impact", "#ffffff", glow="#d63cff", scale=2.0, space=4),
        T("Cut-out", "PERFECTO", "Impact", "#151515", bg="#f6f1e7", deco="sparks", tilt=-4, shadow=""),
        T("Gold Luxe", "PREMIERE", "Georgia", "#fff3c4", "#c8922e", outline="#3a2606", width=5, scale=1.8, space=6),
        T("Sunburst", "Wow naman!", "Segoe Script", "#ffffff", "#ffd45c", outline="#8a4b00", deco="burst", tilt=-6),
        T("Retro Pop", "SUMMER", "Impact", "#ffe45c", "#ff5c8a", outline="#2b1055", width=12, scale=2.0),
        T("Clean Tag", "BAGONG VIDEO", "Bahnschrift", "#111111", bg="#f2a93b", shadow="", anim="right", cy=.82, space=3),
    ],
    "Christmas": [
        T("Merry Xmas", "MERRY XMAS", "Comic Sans MS", "#ff9db4", "#e23b5a", outline="#ffffff", deco="snow", anim="up"),
        T("Maligayang Pasko", "Maligayang Pasko", "Segoe Script", "#fff1c9", "#f2b84b", outline="#7a1010", deco="stars"),
        T("Red Ribbon", "Christmas Party", "Georgia", "#ffffff", bg="#a3121c", deco="snow", cy=.3),
        T("Evergreen", "Happy Holidays", "Georgia", "#eafff0", "#6fd08c", outline="#0b3a20", deco="stars"),
        T("Candy Cane", "HO HO HO!", "Impact", "#ffffff", "#ff4d4d", outline="#8b0f14", deco="confetti", scale=1.9, tilt=5),
        T("Noche Buena", "Noche Buena", "Segoe Script", "#ffffff", glow="#ff9d2e", deco="stars"),
    ],
    "New Year": [
        T("Hello 2027", "HELLO 2027", "Impact", "#fff6d0", "#f2a93b", glow="#ffb300", deco="confetti", scale=2.0),
        T("Disco", "HAPPY NEW YEAR", "Segoe UI Black", "#ffffff", "#7ad7ff", glow="#ff4fa3", deco="stars"),
        T("Countdown", "3 · 2 · 1", "Bahnschrift", "#ffffff", glow="#3fb8ff", scale=2.2, space=8),
        T("Manigo", "Manigong Bagong Taon", "Georgia", "#ffe9a8", outline="#40200a", deco="confetti", scale=1.1),
    ],
    "Vision Board": [
        T("Dream Big", "DREAM BIG", "Impact", "#ffffff", bg="#2457d6", deco="sparks", tilt=-5),
        T("Manifest", "what I want wants me", "Comic Sans MS", "#1a1a1a", bg="#ffd93d", tilt=3, shadow="", scale=1.1),
        T("Goals", "GOALS 2027", "Georgia", "#f6f1e7", bg="#7a2233", deco="stars", tilt=-3),
        T("Journal", "little wins", "Segoe Script", "#2b2b2b", bg="#e9f1fb", tilt=-2, shadow=""),
    ],
    "Party & Cute": [
        T("Birthday", "Happy Birthday!", "Comic Sans MS", "#fff36d", "#ff8a3d", outline="#7a1f5c", deco="confetti", anim="up"),
        T("You Did It", "YOU DID IT", "Impact", "#ffffff", outline="#111111", deco="burst", width=11),
        T("Let's Dance", "Let's Dance", "Segoe Script", "#ffc2f0", "#b07bff", outline="#2a0f55", deco="stars", tilt=-6),
        T("Chill Out", "CHILL OUT", "Segoe UI Black", "#c9fff1", "#43d9c2", outline="#063b35", scale=1.6, space=3),
    ],
}


def pack(*rows):
    """(name, words, font, colour, colour2, outline, background, glow, decoration)"""
    return [T(n, t, f, c, c2, outline=o, bg=b, glow=g, deco=d) for n, t, f, c, c2, o, b, g, d in rows]


CATEGORIES.update({
    "Church": pack(("Worship", "WORSHIP NIGHT", "Georgia", "#fff4d6", "#e0b65c", "#2b1b05", "", "", "stars"),
                   ("Verse Card", "Juan 3:16", "Georgia", "#2b2118", "", "", "#f3e9d2", "", ""),
                   ("Sunday", "Sunday Service", "Segoe Script", "#ffffff", "", "", "", "#ffd27a", ""),
                   ("Welcome", "WELCOME HOME", "Bahnschrift", "#ffffff", "", "", "#1f4d3a", "", ""),
                   ("Praise", "PRAISE HIM", "Impact", "#ffffff", "#ffd45c", "#5a3300", "", "", "burst")),
    "Vlog": pack(("Day One", "DAY 1", "Impact", "#ffffff", "", "#111111", "", "", "sparks"),
                 ("Travel", "Tara, gala!", "Segoe Script", "#ffffff", "#8fe3ff", "#0b3550", "", "", ""),
                 ("Food Trip", "FOOD TRIP", "Impact", "#ffe45c", "#ff8a3d", "#5a1a00", "", "", "burst"),
                 ("Subscribe", "SUBSCRIBE", "Segoe UI Black", "#ffffff", "", "", "#d32f2f", "", ""),
                 ("Part Two", "PART 2", "Bahnschrift", "#111111", "", "", "#ffffff", "", "")),
    "Neon": pack(("Pink Neon", "LIVE NOW", "Segoe UI Black", "#ffffff", "", "", "", "#ff2fa0", ""),
                 ("Blue Neon", "TONIGHT", "Bahnschrift", "#ffffff", "", "", "", "#22b8ff", ""),
                 ("Green Neon", "OPEN", "Impact", "#ffffff", "", "", "", "#2dff88", ""),
                 ("Violet Neon", "After Party", "Segoe Script", "#ffffff", "", "", "", "#9b5cff", "stars"),
                 ("Fire", "SOBRANG INIT", "Impact", "#fff2a8", "#ff5a1f", "#4a0d00", "", "#ff7a00", "")),
})


# 50 more designs: ten colour styles for each of five uses
_LOOKS50 = (("Snow", "#ffffff", "", "#111111", "", "", ""), ("Gold", "#fff3c4", "#c8922e", "#3a2606", "", "", "stars"),
            ("Candy", "#ffd1e8", "#ff5c9a", "#5a0a33", "", "", "confetti"), ("Aqua", "#e6fffb", "#35d0c0", "#063b35", "", "", ""),
            ("Ember", "#fff2a8", "#ff5a1f", "#4a0d00", "", "#ff7a00", ""), ("Violet glow", "#ffffff", "", "", "", "#9b5cff", ""),
            ("Red card", "#ffffff", "", "", "#b3261e", "", ""), ("Blue card", "#ffffff", "", "", "#1d4ed8", "", "sparks"),
            ("Paper", "#1f1a14", "", "", "#f6efdc", "", ""), ("Sunny", "#151515", "", "", "#ffd23b", "", "burst"))
for _use, _words, _font in (("Sale", "BIG SALE", "Impact"), ("Greeting", "Happy Fiesta!", "Segoe Script"),
                            ("Lyric", "Salamat Panginoon", "Georgia"), ("Event", "SAVE THE DATE", "Bahnschrift"),
                            ("Reaction", "GRABE!", "Segoe UI Black")):
    CATEGORIES[_use] = pack(*[(f"{n} {_use.lower()}", _words, _font, c, c2, o, b, g, d) for n, c, c2, o, b, g, d in _LOOKS50])


# 50 more designs: ten each for five occasions
def _set(sample, rows):
    return pack(*[(n, words or sample, font, "#" + c, c2 and "#" + c2, o and "#" + o, b and "#" + b, g and "#" + g, d)
                  for n, words, font, c, c2, o, b, g, d in (row.split(":") for row in rows.split(";"))])


CATEGORIES.update({
    "Fiesta": _set("FIESTA!", "Banderitas::Impact:ffffff:ffd45c:b3261e:::confetti;Pista sa Nayon:Pista sa Nayon:Georgia:fff3c4:e0902a:4a1d00:::stars;"
                   "Sayawan:SAYAWAN NA:Impact:ffe45c:ff4fa3:2b1055:::burst;Mabuhay:Mabuhay!:Segoe Script:ffffff::0f4d2a:::sparks;"
                   "Parada:PARADA:Bahnschrift:ffffff:::1d4ed8::confetti;Kainan:Kainan Na!:Comic Sans MS:fff36d:ff8a3d:5a1a00:::;"
                   "Perya Lights:PERYA NIGHT:Impact:ffffff::::ff7a00:stars;Santacruzan:Santacruzan:Georgia:ffe1ec:ff8fb0:5a0a33:::sparks;"
                   "Barangay:Barangay Night:Segoe UI Black:ffffff:7ad7ff:0b3550:::;Salo-salo:Salo-salo:Segoe Script:3a2606:::ffe9a8::"),
    "School": _set("CLASS OF 2027", "Graduation::Georgia:fff3c4:c8922e:3a2606:::stars;Honor Roll:WITH HONORS:Georgia:ffffff:::7a2233::sparks;"
                   "Lesson Title:Lesson 1:Segoe UI Black:ffffff:::2f5d3a::;Pop Quiz:POP QUIZ:Impact:151515:::ffd23b::burst;"
                   "Chalk:Math Time:Comic Sans MS:f4f4f4:::1f3d33::;Reminder:REMINDER:Bahnschrift:ffffff:::d97706::;"
                   "Recognition:Recognition Day:Segoe Script:ffffff:ffe9a8:1d2a5e:::stars;Sports Fest:SPORTS FEST:Impact:ffffff:ff595e:111111:::burst;"
                   "Science:SCIENCE FAIR:Bahnschrift:e6fffb:35d0c0:063b35:::;Thank You Teacher:Thank you, Teacher:Segoe Script:7a1f5c:::ffe1ec::"),
    "Business": _set("NEW ARRIVAL", "Fresh Stock::Bahnschrift:111111:::ffffff::;Half Off:50% OFF:Impact:ffffff:::d32f2f::burst;"
                     "Free Delivery:FREE DELIVERY:Segoe UI Black:ffffff:::15803d::;Order Now:ORDER NOW:Impact:111111:::f2a93b::sparks;"
                     "Now Open:NOW OPEN:Impact:ffffff::::2dff88:;Price Tag:P99 ONLY:Impact:ffe45c:ff8a3d:5a0000:::;"
                     "Limited:LIMITED TIME:Bahnschrift:ffffff:::111111::;Premium:Premium Quality:Georgia:f6e7c1:c8922e:2b1b05:::;"
                     "Hiring:WE ARE HIRING:Segoe UI Black:ffffff:::1d4ed8::;Contact:Message us today:Segoe UI:ffffff:::1e293b::"),
    "Gaming": _set("VICTORY", "Win Screen::Impact:fff3c4:f2a93b:3a0d00::ffb300:burst;Defeat:DEFEAT:Impact:ffd0d0:b91c1c:1a0000:::;"
                   "Player One:PLAYER 1:Bahnschrift:ffffff::::22b8ff:;Boss Fight:BOSS FIGHT:Impact:ffffff:ff3b30:2a0000::ff2a00:;"
                   "Level Up Text:LEVEL UP!:Segoe UI Black:d6ff57:39d353:062b12:::sparks;Combo:COMBO x10:Impact:ffe45c:ff5c8a:2b1055:::stars;"
                   "Respawn:RESPAWN:Bahnschrift:ffffff::::9b5cff:;Clutch:CLUTCH!:Impact:151515:::d6ff57::burst;"
                   "Stream Start:STARTING SOON:Segoe UI Black:ffffff:c9a7ff::1a0b3d::;GG:GG WP:Impact:ffffff:7ad7ff:0b1d3a:::confetti"),
    "Love": _set("I love you", "Sweetheart::Segoe Script:ffffff:ff8fab:8b0f3a:::sparks;Forever:Forever & Always:Georgia:ffe1e8::5a0a1f:::;"
                 "Anniversary:Happy Anniversary:Segoe Script:fff3c4:e0b65c:3a2606:::stars;Save Our Date:We're Getting Married:Georgia:2b2118:::f6efdc::;"
                 "Just Married:JUST MARRIED:Bahnschrift:ffffff:::b83b6b::confetti;Mahal Kita:Mahal Kita:Segoe Script:ffffff::::ff2fa0:;"
                 "Mothers Day:Happy Mother's Day:Comic Sans MS:ffffff:ffd1e8:7a1f5c:::;Fathers Day:Happy Father's Day:Georgia:e6f0ff:8fbaff:0b1d4d:::;"
                 "Miss You:Miss you:Segoe Print:dfeaff:::27324f::;Thank You Love:Thank you:Segoe Script:7a2233:::ffe1e8::"),
})



# 61 more: ten colour styles for each of six uses, and one extra
for _use, _words, _font in (("Food", "SARAP!", "Impact"), ("Travel", "Tara na!", "Segoe Script"),
                            ("Sports", "GAME DAY", "Impact"), ("Church event", "Youth Night", "Georgia"),
                            ("Announce", "PAUNAWA", "Bahnschrift"), ("Social", "FOLLOW US", "Segoe UI Black")):
    CATEGORIES[_use] = pack(*[(f"{n} {_use.lower()}", _words, _font, c, c2, o, b, g, d) for n, c, c2, o, b, g, d in _LOOKS50])
CATEGORIES["Social"] += pack(("Thanks for watching", "Thanks for watching!", "Segoe Script", "#ffffff", "#ffd45c",
                              "#3a2606", "", "", "stars"))

def lines_of(text, metrics, wide):
    out = []
    for part in text.split("\n"):
        line = ""
        for word in part.split(" "):
            trial = f"{line} {word}".strip()
            if line and metrics.horizontalAdvance(trial) > wide:
                out.append(line); line = word
            else:
                line = trial
        out.append(line)
    return out


def star(p, x, y, r, color, points=5, inner=.45):
    p.setPen(Qt.NoPen); p.setBrush(QColor(color))
    p.drawPolygon(QPolygonF([QPointF(x + math.sin(i * math.pi / points) * (r if i % 2 == 0 else r * inner),
                                     y - math.cos(i * math.pi / points) * (r if i % 2 == 0 else r * inner))
                             for i in range(points * 2)]))


def decorate(p, kind, box):
    """Small drawn ornaments around the words."""
    r, c = random.Random(11), box.center()
    if kind == "burst":
        p.setPen(QPen(QColor("#ffd45c"), 7, Qt.SolidLine, Qt.RoundCap))
        for i in range(16):
            a = i / 16 * math.tau
            dx, dy = math.cos(a) * box.width() * .58, math.sin(a) * box.height() * .95
            p.drawLine(QPointF(c.x() + dx, c.y() + dy), QPointF(c.x() + dx * 1.18, c.y() + dy * 1.25))
    elif kind == "sparks":
        for x, y, size in ((box.left() - 22, box.top() - 8, 24), (box.right() + 24, box.bottom() + 6, 20),
                           (box.right() + 8, box.top() - 20, 13)):
            star(p, x, y, size, "#fff1c9", 4, .28)
    elif kind in ("stars", "snow", "confetti"):
        around = box.adjusted(-60, -50, 60, 50)
        for i in range(34):
            x = around.left() + r.random() * around.width()
            y = around.top() + r.random() * around.height()
            if box.adjusted(10, 8, -10, -8).contains(x, y):
                continue
            if kind == "stars":
                star(p, x, y, 5 + r.random() * 9, r.choice(["#ffd45c", "#fff1c9", "#ffb23e"]))
            elif kind == "snow":
                p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 220)); p.drawEllipse(QPointF(x, y), 3 + r.random() * 5, 3 + r.random() * 5)
            else:
                p.save(); p.translate(x, y); p.rotate(r.random() * 360)
                p.fillRect(QRectF(-9, -4, 18, 8), QColor(r.choice(["#f2a93b", "#ff5c7a", "#4fd1c5", "#7b8cff", "#ffffff"])))
                p.restore()


def render(text, w, h, font, style):
    """A designed text on a clear canvas. The preview and the export both use this."""
    fx = style["fx"]
    img = QImage(w, h, QImage.Format_ARGB32); img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    k = min(w, h) / 1080
    p.scale(k, k); w, h = w / k, h / k
    f = QFont(font); f.setBold(True); f.setPixelSize(64)
    f.setLetterSpacing(QFont.AbsoluteSpacing, fx.get("space", 0))
    metrics = QFontMetricsF(f)
    lines = lines_of(text, metrics, (w - 160) / max(1.0, style.get("scale", 1.0)))
    tall = metrics.height() * len(lines)
    wide = max(metrics.horizontalAdvance(s) for s in lines)
    box = QRectF((w - wide) / 2, h - 80 - tall, wide, tall)
    path = QPainterPath()
    for i, line in enumerate(lines):
        path.addText((w - metrics.horizontalAdvance(line)) / 2, box.top() + i * metrics.height() + metrics.ascent(), f, line)
    p.translate(box.center()); p.rotate(fx.get("tilt", 0)); p.translate(-box.center())
    if style.get("bg"):
        card = box.adjusted(-26, -10, 26, 10)
        p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 80)); p.drawRoundedRect(card.translated(6, 8), 14, 14)
        p.setBrush(QColor(style["bg"])); p.drawRoundedRect(card, 14, 14)
    decorate(p, fx.get("deco"), box.adjusted(-26, -10, 26, 10) if style.get("bg") else box)
    p.setBrush(Qt.NoBrush)
    if fx.get("glow"):
        for size, alpha in ((28, 30), (18, 60), (10, 130)):
            color = QColor(fx["glow"]); color.setAlpha(alpha)
            p.strokePath(path, QPen(color, size, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    edge = fx.get("width", 8) if style.get("outline") else 0
    if fx.get("shadow") and not style.get("bg"):
        color = QColor(fx["shadow"]); color.setAlpha(130)
        p.fillPath(path.translated(5, 6), color)
        if edge:
            p.strokePath(path.translated(5, 6), QPen(color, edge, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if edge:
        p.strokePath(path, QPen(QColor(style["outline"]), edge, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    paint = QColor(style.get("color") or "#ffffff")
    if fx.get("color2"):
        paint = QLinearGradient(0, box.top(), 0, box.bottom())
        paint.setColorAt(.2, QColor(style.get("color") or "#ffffff")); paint.setColorAt(.85, QColor(fx["color2"]))
    p.fillPath(path, paint)
    p.end()
    return img


def values(t, W, H, drop=None):
    """Layer settings for a design. drop = where on the canvas the mouse let go."""
    k = min(W, H) / 1080
    home = H - 80 * k - 42 * k                  # the middle of the words before any move
    x, y = drop if drop else (W / 2, H * t["cy"])
    return dict(text=t["text"], font=t["font"], color=t["color"], outline=t["outline"], bg=t["bg"], anim=t["anim"],
                scale=t["scale"], fx=dict(t["fx"]), x=float(round(x - W / 2)), y=float(round(y - H / 2 - (home - H / 2) * t["scale"])))


_pictures = {}


def picture(t, wide, high):
    """The design cropped to its own size, for a card."""
    key = (t["name"], wide, high)
    if key not in _pictures:
        full = render(t["text"], 1920, 1080, t["font"], dict(t, scale=1.6))
        # find the painted area on a small copy, which is quick
        small = full.scaledToWidth(240, Qt.SmoothTransformation)
        spots = [(x, y) for y in range(small.height()) for x in range(small.width()) if small.pixelColor(x, y).alpha() > 40]
        xs, ys = [s[0] for s in spots] or [0], [s[1] for s in spots] or [0]
        cut = full.copy(QRect(min(xs) * 8, min(ys) * 8, (max(xs) - min(xs) + 1) * 8, (max(ys) - min(ys) + 1) * 8))
        _pictures[key] = QPixmap.fromImage(cut.scaled(wide, high, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    return _pictures[key]


class Card(QAbstractButton):
    """Click to add at the playhead, or drag it to where you want it."""

    def __init__(self, panel, t, wide=76, high=76, label=""):
        super().__init__()
        self.panel, self.t, self.label, self.start = panel, t, label, None
        self.setFixedHeight(high)
        if label:
            self.setMinimumWidth(wide)
        else:
            self.setFixedWidth(wide)
        self.setCursor(Qt.OpenHandCursor); self.setAttribute(Qt.WA_Hover); self.setFocusPolicy(Qt.NoFocus)
        self.setToolTip(f"{t['name']}: click to add, or drag to the preview or timeline")
        self.clicked.connect(lambda _=False: panel.add(t))

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QLinearGradient(box.topLeft(), box.bottomRight())
        g.setColorAt(0, QColor("#2b2723" if self.underMouse() else "#24211e")); g.setColorAt(1, QColor("#161412"))
        p.setBrush(g); p.setPen(QPen(QColor("#f2a93b" if self.underMouse() else "#35302a"), 1.4))
        p.drawRoundedRect(box, 10, 10)
        if self.label:
            f = p.font(); f.setPixelSize(17 if self.t is HEADING else 13); f.setBold(True); p.setFont(f)
            p.setPen(QColor("#f1ebe2")); p.drawText(box, Qt.AlignCenter, self.label)
        else:
            art = picture(self.t, self.width() - 12, self.height() - 12)
            p.drawPixmap((self.width() - art.width()) // 2, (self.height() - art.height()) // 2, art)

    def mousePressEvent(self, e):
        self.start = e.position().toPoint()
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self.start is None or (e.position().toPoint() - self.start).manhattanLength() < QApplication.startDragDistance():
            return super().mouseMoveEvent(e)
        self.start = None
        self.setDown(False)                     # a drag is not a click
        self.panel.dragging = self.t
        drag, data = QDrag(self), QMimeData()
        data.setData(MIME, self.t["name"].encode())
        drag.setMimeData(data)
        ghost = picture(self.t, 150, 80)
        drag.setPixmap(ghost); drag.setHotSpot(QPoint(ghost.width() // 2, ghost.height() // 2))
        drag.exec(Qt.CopyAction)
        self.panel.clear_ghost()


class Panel(QScrollArea):
    def __init__(self, ed):
        super().__init__()
        self.ed, self.dragging, self.chips = ed, None, {}
        self.setWidgetResizable(True); self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page = QWidget(); box = QVBoxLayout(page); box.setContentsMargins(2, 8, 4, 8); box.setSpacing(8)
        box.addWidget(Card(self, HEADING, 100, 48, "Add heading"))
        box.addWidget(Card(self, BODY, 100, 38, "Add body text"))
        picker = self.picker = QComboBox(); picker.addItems(["All", *CATEGORIES]); picker.setFocusPolicy(Qt.NoFocus)
        picker.currentTextChanged.connect(self.show_category)
        box.addWidget(picker)
        self.body = QVBoxLayout(); self.body.setSpacing(6); box.addLayout(self.body)
        box.addStretch()
        self.setWidget(page)
        self.line = QLabel(ed.timeline); self.line.hide()           # the block that will be added
        self.line.setStyleSheet("background:rgba(242,169,59,170);border:2px solid #ffd27a;border-radius:5px;color:#111")
        self.line.setAttribute(Qt.WA_TransparentForMouseEvents)
        for target in (ed.timeline, ed.stage):
            target.setAcceptDrops(True); target.installEventFilter(self)
        self.show_category("All")

    def heading(self, name, all_):
        row = QWidget(); box = QHBoxLayout(row); box.setContentsMargins(0, 6, 0, 0)
        label = QLabel(name); label.setStyleSheet("font-weight:700")
        link = QPushButton("‹ Back" if all_ else "View all"); link.setCursor(Qt.PointingHandCursor); link.setFocusPolicy(Qt.NoFocus)
        link.setStyleSheet("QPushButton{border:0;background:transparent;color:#f2a93b;padding:0}")
        link.clicked.connect(lambda: self.picker.setCurrentText("All" if all_ else name))
        box.addWidget(label); box.addStretch(); box.addWidget(link)
        self.body.addWidget(row)

    def show_category(self, chosen):
        while self.body.count():
            old = self.body.takeAt(0).widget()
            old.hide(); old.deleteLater()
        for name, designs in CATEGORIES.items():
            if chosen == "All":
                self.heading(name, False); self.body.addWidget(self.row(designs))
            elif chosen == name:
                self.heading(name, True)
                holder = QWidget(); grid = QGridLayout(holder); grid.setContentsMargins(0, 0, 0, 0); grid.setSpacing(6)
                for i, t in enumerate(designs):
                    grid.addWidget(Card(self, t, 110, 90), i // 2, i % 2)
                self.body.addWidget(holder)

    def row(self, designs):
        holder = QWidget(); box = QHBoxLayout(holder); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(4)
        area = QScrollArea(); area.setFrameShape(QFrame.NoFrame); area.setFixedHeight(78)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        strip = QWidget(); line = QHBoxLayout(strip); line.setContentsMargins(0, 0, 0, 0); line.setSpacing(6)
        for t in designs:
            line.addWidget(Card(self, t))
        strip.adjustSize(); area.setWidget(strip)
        glide = QPropertyAnimation(area.horizontalScrollBar(), b"value", area)
        glide.setDuration(380); glide.setEasingCurve(QEasingCurve.OutCubic)

        def step(way):
            side = area.horizontalScrollBar()
            end = side.value() + way * 164
            if way > 0 and side.value() >= side.maximum():
                end = 0                          # at the end: back to the first
            glide.stop(); glide.setStartValue(side.value()); glide.setEndValue(min(max(end, 0), side.maximum())); glide.start()
        more = QToolButton(); more.setText("›"); more.setFixedSize(18, 76); more.setCursor(Qt.PointingHandCursor)
        more.clicked.connect(lambda: step(1))
        box.addWidget(area, 1); box.addWidget(more)
        return holder

    def add(self, t, at=None, drop=None, lane=None):
        ed = self.ed
        if ed.busy():
            return
        if not ed.clips and not ed.layers:
            return ed.log("Import a video first.")
        W, H = ed.canvas
        start = round(ed.position() if at is None else at, 2)
        ed.extra.add("text", start=start, dur=3.0, **values(t, W, H, drop), **(lane or {}))
        row = next((i for i, l in enumerate(ed.layers) if l["start"] == start and l["text"] == t["text"]), len(ed.layers) - 1)
        ed.lanes.fit()
        ed.extra.list.setCurrentRow(row)
        ed.tabs.setCurrentIndex(4)               # Layers: type the words right away
        ed.extra.text.setFocus(); ed.extra.text.selectAll()
        ed.timeline.fit(); ed.stage.refresh()

    def clear_ghost(self):
        self.line.hide()
        self.ed.stage.ghost = None
        self.ed.stage.update()

    def eventFilter(self, target, e):
        kind = e.type()
        if kind == QEvent.DragLeave and self.dragging is not None:
            self.clear_ghost()
        if kind not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop) or not e.mimeData().hasFormat(MIME) \
                or self.dragging is None or self.ed.busy():
            return False
        e.acceptProposedAction()
        ed, tl, pos = self.ed, self.ed.timeline, e.position()
        onto = target is tl
        if kind == QEvent.Drop:
            self.clear_ghost()
        if onto:
            t = max(0, pos.x() - 10) / tl.scale()
            if kind == QEvent.Drop:
                self.add(self.dragging, at=t, lane=ed.studio.lane_at(pos.y(), t, 3.0))
            else:
                top = pos.y() - 18 if pos.y() < tl.VIDEO_TOP else tl.VIDEO_TOP - 40
                self.line.setText("  " + self.dragging["name"])
                self.line.setGeometry(int(pos.x()), int(max(tl.RULER, top)), max(40, int(3 * tl.scale())), 36)
                self.line.show(); self.line.raise_()
        else:                                           # on the preview: the words land under the mouse
            W, H = ed.canvas
            unit = min(target.width() / W, target.height() / H)
            x = min(max((pos.x() - (target.width() - W * unit) / 2) / unit, 0), W)
            y = min(max((pos.y() - (target.height() - H * unit) / 2) / unit, 0), H)
            if kind == QEvent.Drop:
                self.add(self.dragging, drop=(x, y))
            else:
                target.ghost = (self.dragging, x, y); target.update()
        return True
