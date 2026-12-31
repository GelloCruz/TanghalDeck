"""Footage grid, drag and drop onto the timeline or preview, and Hulma's own backdrops and overlays."""
import math, os, random
from PySide6.QtCore import Qt, QObject, QEvent, QSize, QRectF, QPointF
from PySide6.QtGui import *
from PySide6.QtWidgets import *
import hulma_engine as engine
import hulma_extras as extras
import hulma_text

TILE = QSize(116, 66)


def thumb(image, under=None):
    """Every thumbnail has the same size, cropped from the middle and with rounded corners."""
    out = QPixmap(TILE); out.fill(Qt.transparent)
    p = QPainter(out); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    shape = QPainterPath(); shape.addRoundedRect(QRectF(out.rect()), 8, 8); p.setClipPath(shape)
    for picture in (under, image):
        if picture is not None:
            big = picture.scaled(TILE, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            p.drawImage((TILE.width() - big.width()) // 2, (TILE.height() - big.height()) // 2, big)
    p.end()
    return QIcon(out)


def grid():
    w = QListWidget()
    w.setViewMode(QListWidget.IconMode); w.setMovement(QListWidget.Static); w.setResizeMode(QListWidget.Adjust)
    w.setIconSize(TILE); w.setGridSize(QSize(124, 94)); w.setUniformItemSizes(True); w.setTextElideMode(Qt.ElideMiddle)
    w.setWordWrap(False); w.setDragEnabled(True); w.setDragDropMode(QAbstractItemView.DragOnly)
    w.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    return w


def _media_key(path):
    """Canonical, case-insensitive identity for a local media file on Windows."""
    return os.path.normcase(os.path.realpath(os.path.abspath(os.fspath(path))))


def tile(ed, media, picture):
    """Add one source file to the footage grid, even if its path spelling differs."""
    source = media.get("source") or media["path"]
    key = _media_key(source)
    for i in range(ed.library.count()):
        existing = ed.library.item(i).media
        existing_source = existing.get("source") or existing["path"]
        if _media_key(existing_source) == key:
            return
    item = QListWidgetItem(thumb(picture), media["name"])
    item.media = media; item.setToolTip(media["name"]); item.setData(Qt.UserRole, ed.library.count())
    ed.library.addItem(item)


# ---------------------------------------------------------------- original artwork, drawn in code
def fade(p, W, H, *colors):
    g = QLinearGradient(0, 0, W * .3, H)
    for i, c in enumerate(colors):
        g.setColorAt(i / (len(colors) - 1), QColor(c))
    p.fillRect(0, 0, W, H, g)


def glow(p, x, y, r, color, alpha=200):
    g = QRadialGradient(x, y, r)
    c = QColor(color); c.setAlpha(alpha); g.setColorAt(0, c); c.setAlpha(0); g.setColorAt(1, c)
    p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QPointF(x, y), r, r)


def dot(p, x, y, r, color):
    p.setPen(Qt.NoPen); p.setBrush(QColor(color)); p.drawEllipse(QPointF(x, y), r, r)


def dusk(p, W, H, r):
    fade(p, W, H, "#2a1a4a", "#c8506a", "#f7b267"); glow(p, W * .72, H * .72, H * .45, "#ffe3a3")


def midnight(p, W, H, r):
    fade(p, W, H, "#050816", "#1b2550")
    for _ in range(260):
        dot(p, r.random() * W, r.random() * H, r.random() * H * .003 + 1, "#cfe0ff")


def weave(p, W, H, r):
    s = H // 12
    for i in range(W // s + 1):
        for j in range(H // s + 1):
            p.fillRect(i * s, j * s, s, s, QColor("#c89b5c" if (i + j) % 2 else "#a9773f"))
            for k in range(1, 4):
                a, b = (0, k * s // 4) if (i + j) % 2 else (k * s // 4, 0)
                p.fillRect(i * s + a, j * s + b, s if not a else 3, 3 if not a else s, QColor(60, 35, 10, 90))


def spotlight(p, W, H, r):
    fade(p, W, H, "#141210", "#0b0a09"); glow(p, W / 2, H * .35, H * .9, "#f2a93b", 130)


def mint(p, W, H, r):
    fade(p, W, H, "#e8f6ee", "#b9e0d2")
    for x in range(30, W, 60):
        for y in range(30, H, 60):
            dot(p, x, y, 4, "#86bfae")


def corners(p, W, H, r):
    m, n = H * .045, H * .18
    p.setPen(QPen(QColor("#f2c56b"), H * .009, Qt.SolidLine, Qt.RoundCap))
    for x, dx in ((m, 1), (W - m, -1)):
        for y, dy in ((m, 1), (H - m, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + n * dx, y)); p.drawLine(QPointF(x, y), QPointF(x, y + n * dy))
            dot(p, x + m * .7 * dx, y + m * .7 * dy, H * .009, "#f2c56b")


def parol(p, W, H, r):
    for cx in (W * .08, W * .92):
        cy, big = H * .16, H * .11
        glow(p, cx, cy, big * 2, "#ffd27a", 120)
        star = QPolygonF([QPointF(cx + math.sin(i * math.pi / 5) * (big if i % 2 == 0 else big * .45),
                                  cy - math.cos(i * math.pi / 5) * (big if i % 2 == 0 else big * .45)) for i in range(10)])
        p.setPen(QPen(QColor("#fff1c9"), H * .006)); p.setBrush(QColor(226, 80, 70, 230)); p.drawPolygon(star)
        dot(p, cx, cy, big * .22, "#ffd27a")


def confetti(p, W, H, r):
    for _ in range(170):
        x = r.random() * W
        y = r.random() * H
        if W * .22 < x < W * .78 and H * .15 < y < H * .85:
            continue                                  # leave the middle clear for faces
        p.save(); p.translate(x, y); p.rotate(r.random() * 360)
        p.fillRect(QRectF(-8, -4, H * .018, H * .008), QColor(r.choice(["#f2a93b", "#e2504a", "#4fb3a5", "#6b8cff", "#fff1c9"])))
        p.restore()


def bars(p, W, H, r):
    for y in (0, H * .88):
        p.fillRect(QRectF(0, y, W, H * .12), QColor("#000000"))


def bokeh(p, W, H, r):
    for _ in range(45):
        x = r.choice([r.random() * .3, 1 - r.random() * .3]) * W
        glow(p, x, r.random() * H, H * (.03 + r.random() * .08), r.choice(["#ffd27a", "#ff9d7a", "#fff1c9"]), 110)


def fireworks(p, W, H, r):
    for x, y, color in ((.16, .22, "#ffd27a"), (.83, .18, "#ff7a9a"), (.72, .42, "#7ad7ff")):
        cx, cy, big = x * W, y * H, H * .15
        glow(p, cx, cy, big, color, 70)
        for i in range(28):
            a = i / 28 * math.tau
            for d in (.45, .65, .85, 1):
                dot(p, cx + math.cos(a) * big * d, cy + math.sin(a) * big * d + d * d * H * .02, H * .006 * d, color)


LOOKS = {"Backdrops": (("Dusk", dusk), ("Midnight", midnight), ("Banig Weave", weave), ("Spotlight", spotlight), ("Paper Mint", mint)),
         "Overlays": (("Gold Corners", corners), ("Parol Glow", parol), ("Confetti", confetti), ("Cinema Bars", bars),
                      ("Bokeh", bokeh), ("Fireworks", fireworks))}


def gradient(*colors):
    return lambda p, W, H, r: fade(p, W, H, *colors)


def lights(top, bottom, color, count=30, size=.08):
    def draw(p, W, H, r):
        fade(p, W, H, top, bottom)
        for _ in range(count):
            glow(p, r.random() * W, r.random() * H, H * size * (.3 + r.random()), color, 120)
    return draw


def pattern(back, color, kind):
    def draw(p, W, H, r):
        p.fillRect(0, 0, W, H, QColor(back))
        step = H // 9
        p.setPen(QPen(QColor(color), H * .012)); p.setBrush(Qt.NoBrush)
        if kind == "stripes":
            for x in range(-H, W, step):
                p.drawLine(x, H, x + H, 0)
        elif kind == "grid":
            for x in range(0, W, step):
                p.drawLine(x, 0, x, H)
            for y in range(0, H, step):
                p.drawLine(0, y, W, y)
        elif kind == "rings":
            for i in range(1, 14):
                p.drawEllipse(QPointF(W / 2, H / 2), i * step, i * step)
        else:  # rays
            p.setPen(Qt.NoPen); p.setBrush(QColor(color))
            for i in range(0, 24, 2):
                a, b = i * math.tau / 24, (i + 1) * math.tau / 24
                p.drawPolygon(QPolygonF([QPointF(W / 2, H / 2)] + [QPointF(W / 2 + math.cos(v) * W,
                                                                       H / 2 + math.sin(v) * W) for v in (a, b)]))
    return draw


def scatter(kind, colors, count=70):
    """Small shapes around the edges; the middle stays clear for faces."""
    def draw(p, W, H, r):
        for _ in range(count):
            x, y, s = r.random() * W, r.random() * H, H * (.008 + r.random() * .022)
            if W * .2 < x < W * .8 and H * .18 < y < H * .82:
                continue
            color = QColor(r.choice(colors)); p.setPen(Qt.NoPen); p.setBrush(color)
            if kind == "heart":
                path = QPainterPath(QPointF(x, y + s))
                path.cubicTo(x - 2 * s, y - s * .4, x - s * .6, y - s * 1.6, x, y - s * .4)
                path.cubicTo(x + s * .6, y - s * 1.6, x + 2 * s, y - s * .4, x, y + s)
                p.drawPath(path)
            elif kind == "star":
                p.drawPolygon(QPolygonF([QPointF(x + math.sin(i * math.pi / 5) * s * (1.5 if i % 2 == 0 else .6),
                                                 y - math.cos(i * math.pi / 5) * s * (1.5 if i % 2 == 0 else .6))
                                         for i in range(10)]))
            elif kind == "balloon":
                p.drawEllipse(QPointF(x, y), s * 1.3, s * 1.7)
                p.setPen(QPen(color, 2)); p.drawLine(QPointF(x, y + s * 1.7), QPointF(x, y + s * 4))
            elif kind == "rain":
                p.setPen(QPen(color, 2)); p.drawLine(QPointF(x, y), QPointF(x - s, y + s * 3))
            elif kind == "petal":
                p.save(); p.translate(x, y); p.rotate(r.random() * 360); p.drawEllipse(QPointF(0, 0), s * 1.4, s * .7); p.restore()
            else:
                p.drawEllipse(QPointF(x, y), s * .5, s * .5)
    return draw


def frame(color, width, inset=.03, radius=0.0):
    def draw(p, W, H, r):
        m = H * inset + H * width / 2
        p.setPen(QPen(QColor(color), H * width)); p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(m, m, W - 2 * m, H - 2 * m), H * radius, H * radius)
    return draw


def band(color, top, high):
    def draw(p, W, H, r):
        c = QColor(color); c.setAlpha(215); p.fillRect(QRectF(0, H * top, W, H * high), c)
    return draw


def vignette(p, W, H, r):
    g = QRadialGradient(W / 2, H / 2, W * .65)
    g.setColorAt(.45, QColor(0, 0, 0, 0)); g.setColorAt(1, QColor(0, 0, 0, 210))
    p.fillRect(0, 0, W, H, g)


def leak(p, W, H, r):
    glow(p, 0, H * .2, H, "#ff7a3d", 150); glow(p, W, H * .9, H * .8, "#ff4f8b", 120)


MORE_BACKDROPS = (
    ("Sunrise", gradient("#ffd194", "#ff8a8a", "#7b5ea7")), ("Ocean Blue", gradient("#56ccf2", "#1b4f9c")),
    ("Emerald", gradient("#0f9b6c", "#043927")), ("Royal Purple", gradient("#7f4fd0", "#1d0f45")),
    ("Crimson", gradient("#c0263d", "#3a0610")), ("Peach", gradient("#ffe1c6", "#ffab91")),
    ("Charcoal", gradient("#3a3a3a", "#0c0c0c")), ("Clean White", gradient("#ffffff", "#e6e6e6")),
    ("City Lights", lights("#0a0f2c", "#1b1b3a", "#ffd27a", 70, .05)), ("Pink Glow", lights("#3a0d3f", "#8a1c5a", "#ff9ad5")),
    ("Underwater", lights("#0b6e8f", "#032b45", "#aef4ff", 40)), ("Golden Dust", lights("#2b1d05", "#0d0a03", "#ffd76a", 120, .025)),
    ("Stripes", pattern("#1d3557", "#2a4a75", "stripes")), ("Blueprint", pattern("#0d3b66", "#3d7ab5", "grid")),
    ("Rings", pattern("#261447", "#6b3fa0", "rings")), ("Sunburst", pattern("#f4a300", "#ffc233", "rays")),
    ("Retro Rays", pattern("#e4572e", "#f3a712", "rays")), ("Neon Grid", pattern("#08040f", "#ff2fa0", "grid")))

MORE_OVERLAYS = (
    ("Hearts", scatter("heart", ["#ff4d6d", "#ff8fa3", "#ffd1dc"])), ("Stars", scatter("star", ["#ffd166", "#fff3b0"])),
    ("Balloons", scatter("balloon", ["#ff595e", "#ffca3a", "#1982c4", "#8ac926"], 45)),
    ("Snow", scatter("dot", ["#ffffff", "#dbe9ff"], 260)), ("Rain", scatter("rain", ["#bcd8ff"], 260)),
    ("Petals", scatter("petal", ["#ffb7c5", "#ff8fab", "#fff0f3"], 90)), ("Fireflies", scatter("dot", ["#e9ff70", "#ffd670"], 90)),
    ("White Frame", frame("#ffffff", .025)), ("Gold Frame", frame("#e0b65c", .03)), ("Rounded Frame", frame("#ffffff", .02, .04, .08)),
    ("Neon Frame", frame("#22e0ff", .012, .05, .04)), ("Polaroid", frame("#f7f4ec", .07, 0)),
    ("Lower Band", band("#111111", .74, .17)), ("Red Lower Third", band("#c1121f", .76, .12)),
    ("Top Banner", band("#1d3557", .04, .13)), ("Vignette", vignette), ("Light Leak", leak))

LOOKS["Backdrops"] += MORE_BACKDROPS
LOOKS["Overlays"] += MORE_OVERLAYS


def _named(text):
    return [item.split(":") for item in text.split(";")]


LOOKS["Backdrops"] += tuple((n, gradient("#" + a, "#" + b)) for n, a, b in _named(
    "Aurora:00c9a7:2b1b5a;Lagoon:43e8d8:14557b;Berry:b83b8c:2d0b3a;Mocha:8d6748:2a1a10;Slate:64748b:131a26;"
    "Coral Reef:ff9a8b:c2416b;Lime Fresh:d4fc79:3b9d5a;Twilight:5b4b8a:0f0c29"))
LOOKS["Backdrops"] += tuple((n, lights("#" + a, "#" + b, "#" + c, 45, .07)) for n, a, b, c in _named(
    "Galaxy:05010f:1d0b3d:c9a7ff;Embers:1a0500:3d1002:ff8a3d;Sakura Glow:ffd9e4:f4a0b9:ffffff;"
    "Green Bokeh:04210f:0f4d2a:b7ff9a;Blue Bokeh:031633:0b3d75:9ad0ff;Stage Haze:12001f:000000:ff4fd8"))
LOOKS["Backdrops"] += tuple((n, pattern("#" + a, "#" + b, k)) for n, a, b, k in _named(
    "Candy Stripes:e8546f:f58aa0:stripes;Gold Stripes:2b2106:6b5312:stripes;Green Grid:06210f:1f7a45:grid;"
    "Paper Grid:f6f1e7:d8cdb8:grid;Water Rings:0b3a5b:2f86b5:rings;Target Rings:3a0b0b:a12a2a:rings;"
    "Blue Rays:1557b0:2f7fe0:rays;Pink Rays:d94f8a:f27bab:rays;Green Rays:1f8a4c:35ad68:rays;"
    "Dark Rays:141414:262626:rays;Purple Grid:160a2e:6f42c1:grid"))
LOOKS["Overlays"] += tuple((n, scatter(k, ["#" + c for c in cs.split(",")], int(m))) for n, k, cs, m in _named(
    "Red Hearts:heart:e11d48:60;Pink Hearts:heart:ff7ab8,ffc2dd:110;Silver Stars:star:e8ecf2,b9c2d0:80;"
    "Rainbow Stars:star:ff595e,ffca3a,8ac926,1982c4:90;Party Balloons:balloon:ff4fa3,7ad7ff,ffd166:30;"
    "Gold Dust:dot:ffd76a,fff0bd:220;Bubbles:dot:bfe9ff,ffffff:80;Autumn Leaves:petal:c2571a,e0902a,8a3b12:90;"
    "Green Leaves:petal:4caf50,8bc34a:90;Drizzle:rain:dfeaff:110"))
LOOKS["Overlays"] += tuple((n, frame("#" + c, float(w), float(i), float(r))) for n, c, w, i, r in _named(
    "Black Frame:000000:.04:0:0;Red Frame:d7263d:.025:.03:0;Blue Frame:2563eb:.025:.03:.05;"
    "Green Frame:16a34a:.025:.03:.05;Pink Neon Frame:ff2fa0:.012:.05:.05;Thin Line Frame:ffffff:.005:.06:0;"
    "Capsule Frame:ffd166:.015:.05:.2"))
LOOKS["Overlays"] += tuple((n, band("#" + c, float(t), float(h))) for n, c, t, h in _named(
    "Blue Lower Third:1d4ed8:.76:.12;Green Lower Third:15803d:.76:.12;Gold Lower Third:b7791f:.76:.12;"
    "White Caption Bar:ffffff:.82:.1;Purple Banner:6d28d9:.04:.13;Black Side Base:000000:.9:.1;"
    "Red Top Banner:b91c1c:0:.11;Teal Middle Band:0f766e:.42:.16"))


# 50 more elements: 25 backdrops and 25 overlays
LOOKS["Backdrops"] += tuple((n, gradient("#" + a, "#" + b)) for n, a, b in _named(
    "Mango:ffe259:ffa751;Sampaguita:fdfdf5:cfe8c4;Deep Space:0b0f2a:000000;Cotton Candy:ffc3e1:b8d8ff;Matcha:cfe6a8:5b8c4a;"
    "Terracotta:e08e6d:7a3320;Arctic:e6f7ff:8ec5e8;Wine:6d1a36:1c0510;Gold Hour:ffdd80:b3561d;Midnight Teal:0f4c5c:04151b"))
LOOKS["Backdrops"] += tuple((n, lights("#" + a, "#" + b, "#" + c, 55, .06)) for n, a, b, c in _named(
    "Fiesta Lights:2a0a3a:0d0414:ffcf4d;Worship Glow:1a1005:000000:ffc46b;Ice Bokeh:0a2236:123a5c:dff6ff;"
    "Rose Bokeh:3a0a1c:14030a:ff8fb0;Lantern Sky:0d1140:2a1a55:ffab5e"))
LOOKS["Backdrops"] += tuple((n, pattern("#" + a, "#" + b, k)) for n, a, b, k in _named(
    "Navy Stripes:0b1533:1c2f66:stripes;Mint Stripes:cdeee0:a8ddc8:stripes;Black Grid:0a0a0a:2c2c2c:grid;"
    "Red Grid:2b0505:7a1f1f:grid;Gold Rings:1c1503:8a6d1d:rings;Teal Rings:06292b:12797f:rings;"
    "Orange Rays:d9650b:f58a2a:rays;Red Rays:9e1b1b:c93535:rays;Teal Rays:0f6f73:1c9499:rays;Sky Grid:dcefff:9cc8ee:grid"))
LOOKS["Overlays"] += tuple((n, scatter(k, ["#" + c for c in cs.split(",")], int(m))) for n, k, cs, m in _named(
    "Blue Hearts:heart:3b82f6,93c5fd:60;Gold Hearts:heart:ffd166,ffb703:70;Twinkle:star:ffffff:140;"
    "Pink Stars:star:ff8fd0,ffd6ee:80;Blue Balloons:balloon:2563eb,60a5fa,ffffff:30;Red Balloons:balloon:e11d48,fb7185:30;"
    "Heavy Snow:dot:ffffff:600;Embers Float:dot:ff8a3d,ffd166:130;Sakura Fall:petal:ffc1d5,ffffff:140;"
    "Rose Petals:petal:c1121f,e5383b:80;Gold Leaves:petal:e0b65c,fff0bd:90;Storm Rain:rain:9fc4ff:500"))
LOOKS["Overlays"] += tuple((n, frame("#" + c, float(w), float(i), float(r))) for n, c, w, i, r in _named(
    "Gold Thin Frame:e0b65c:.006:.05:0;Silver Frame:c7ced8:.025:.03:.02;Purple Frame:7c3aed:.025:.03:.05;"
    "Orange Frame:f97316:.025:.03:.05;Cyan Glow Frame:22d3ee:.012:.04:.12;Thick White Frame:ffffff:.06:0:.03;"
    "Wood Frame:7a4a21:.05:0:0"))
LOOKS["Overlays"] += tuple((n, band("#" + c, float(t), float(h))) for n, c, t, h in _named(
    "Orange Lower Third:ea580c:.76:.12;Pink Lower Third:db2777:.76:.12;Slate Caption Bar:1e293b:.82:.11;"
    "Gold Top Banner:a16207:0:.11;Blue Middle Band:1e40af:.42:.16;Soft Black Footer:111111:.86:.14"))

# 50 more elements, with new shapes: 25 backdrops and 25 overlays
def waves(top, bottom, color):
    def draw(p, W, H, r):
        fade(p, W, H, top, bottom)
        c = QColor(color); c.setAlpha(70); p.setPen(Qt.NoPen); p.setBrush(c)
        for n in range(4):
            y = H * (.55 + n * .11)
            points = [QPointF(W * i / 60, y + math.sin(i / 60 * math.tau * 2 + n * 1.7) * H * .045) for i in range(61)]
            p.drawPolygon(QPolygonF(points + [QPointF(W, H), QPointF(0, H)]))
    return draw


def hills(top, bottom, far, near, sun):
    def draw(p, W, H, r):
        fade(p, W, H, top, bottom); glow(p, W * .5, H * .55, H * .35, sun)
        p.setPen(Qt.NoPen)
        for color, base, high, turns in ((far, .68, .1, 1.5), (near, .82, .07, 2.5)):
            p.setBrush(QColor(color))
            points = [QPointF(W * i / 60, H * (base + math.sin(i / 60 * math.pi * turns * 2 + turns) * high)) for i in range(61)]
            p.drawPolygon(QPolygonF(points + [QPointF(W, H), QPointF(0, H)]))
    return draw


def curtain(dark, light):
    def draw(p, W, H, r):
        fold = W / 14
        for i in range(14):
            g = QLinearGradient(i * fold, 0, (i + 1) * fold, 0)
            g.setColorAt(0, QColor(dark)); g.setColorAt(.5, QColor(light)); g.setColorAt(1, QColor(dark))
            p.fillRect(QRectF(i * fold, 0, fold + 1, H), g)
    return draw


def skyline(top, bottom, block, window):
    def draw(p, W, H, r):
        fade(p, W, H, top, bottom)
        x = 0.0
        while x < W:
            wide, high = W * (.05 + r.random() * .06), H * (.18 + r.random() * .3)
            p.fillRect(QRectF(x, H - high, wide, high), QColor(block))
            for col in range(int(wide / (H * .035))):
                for row in range(int(high / (H * .05))):
                    if r.random() < .35:
                        p.fillRect(QRectF(x + H * .012 + col * H * .035, H - high + H * .018 + row * H * .05,
                                          H * .012, H * .018), QColor(window))
            x += wide + 4
    return draw


def bunting(colors, low=.06):
    """Banderitas across the top."""
    def draw(p, W, H, r):
        for i in range(18):
            x = W * i / 18
            y = H * (low + math.sin((i + .5) / 18 * math.pi) * .05)
            p.setPen(Qt.NoPen); p.setBrush(QColor(colors[i % len(colors)]))
            p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x + W / 18, y), QPointF(x + W / 36, y + H * .09)]))
    return draw


def string_lights(colors):
    def draw(p, W, H, r):
        for i in range(22):
            x = W * (i + .5) / 22
            y = H * (.05 + abs(math.sin(i / 22 * math.pi * 4)) * .05)
            color = colors[i % len(colors)]
            glow(p, x, y, H * .045, color, 150); dot(p, x, y, H * .012, color)
    return draw


def beams(color):
    def draw(p, W, H, r):
        c = QColor(color); c.setAlpha(55); p.setPen(Qt.NoPen); p.setBrush(c)
        for start, end in ((.05, .28), (.3, .42), (.7, .58), (.95, .72)):
            p.drawPolygon(QPolygonF([QPointF(W * start, 0), QPointF(W * end - W * .09, H), QPointF(W * end + W * .09, H)]))
    return draw


def sides(dark, light, wide=.12):
    """Stage curtains on the left and right."""
    def draw(p, W, H, r):
        fold = W * wide / 4
        for left in (0, W * (1 - wide)):
            for i in range(4):
                x = left + i * fold
                g = QLinearGradient(x, 0, x + fold, 0)
                g.setColorAt(0, QColor(dark)); g.setColorAt(.5, QColor(light)); g.setColorAt(1, QColor(dark))
                p.fillRect(QRectF(x, 0, fold + 1, H), g)
    return draw


def brackets(color, width=.012, size=.14):
    def draw(p, W, H, r):
        m, n = H * .05, H * size
        p.setPen(QPen(QColor(color), H * width, Qt.SolidLine, Qt.SquareCap))
        for x, dx in ((m, 1), (W - m, -1)):
            for y, dy in ((m, 1), (H - m, -1)):
                p.drawLine(QPointF(x, y), QPointF(x + n * dx, y)); p.drawLine(QPointF(x, y), QPointF(x, y + n * dy))
    return draw


LOOKS["Backdrops"] += tuple((n, waves("#" + a, "#" + b, "#" + c)) for n, a, b, c in _named(
    "Calm Waves:bfe9ff:2b6cb0:ffffff;Sunset Waves:ffb88c:8e3a7d:ffe2c4;Night Waves:0b1026:1c2a5e:5b7cfa;"
    "Mint Waves:e9fff4:4fbf9f:ffffff;Wine Waves:5a1230:1c0410:ff7a9c"))
LOOKS["Backdrops"] += tuple((n, hills("#" + a, "#" + b, "#" + c, "#" + d, "#" + e)) for n, a, b, c, d, e in _named(
    "Morning Hills:aee1ff:fff1c9:6bab7a:2f6b45:fff3b0;Dusk Hills:3b2a63:ff9a76:5a3565:2a1738:ffd27a;"
    "Moon Hills:050a1f:1b2a55:152347:080f24:dfe9ff;Desert Dunes:ffd9a0:ff9e5e:d9773d:a9501f:fff0c2;"
    "Snow Hills:9fc6e8:eef7ff:dceaf6:ffffff:ffffff"))
LOOKS["Backdrops"] += tuple((n, curtain("#" + a, "#" + b)) for n, a, b in _named(
    "Red Curtain:4a0508:b3141c;Blue Curtain:06123a:1d4ed8;Green Curtain:042414:15803d;"
    "Purple Curtain:1c0838:7c3aed;Gold Curtain:5a3d06:e0b65c;Black Curtain:050505:2e2e2e;White Curtain:d5d5d5:ffffff"))
LOOKS["Backdrops"] += tuple((n, skyline("#" + a, "#" + b, "#" + c, "#" + d)) for n, a, b, c, d in _named(
    "Night City:070b24:2a2560:0b0d1c:ffd27a;Sunset City:ff9a5a:6b2a6e:1d1030:ffe3a3;Blue City:0b2a4a:2f7fb8:081a2e:bfe9ff;"
    "Pink City:2b0a2f:e0568f:170519:ffd1e8;Green City:02130c:146c4a:04180f:b7ff9a;Grey City:6b7280:d1d5db:1f2937:fff1c9;"
    "Neon City:05010f:3a0ca3:0a0618:22e0ff;Dawn City:2b3a67:ffc6a8:1a1f38:fff7d6"))
LOOKS["Overlays"] += tuple((n, bunting(["#" + c for c in cs.split(",")], float(low))) for n, cs, low in _named(
    "Fiesta Banderitas:e11d48,ffca3a,1982c4,8ac926:.04;Pasko Banderitas:b91c1c,15803d,f7f4ec:.04;"
    "Gold Banderitas:e0b65c,fff0bd:.04;Pastel Banderitas:ffc3e1,b8d8ff,d4fc79,ffe9a8:.04;Flag Banderitas:1d4ed8,d7263d,ffd166,ffffff:.04"))
LOOKS["Overlays"] += tuple((n, string_lights(["#" + c for c in cs.split(",")])) for n, cs in _named(
    "Warm String Lights:ffd27a;Color String Lights:ff595e,ffca3a,8ac926,4ea8ff;Cool String Lights:bfe9ff,ffffff;"
    "Pink String Lights:ff7ab8,ffc2dd;Parol String Lights:ff4d4d,3ddc84,ffd166"))
LOOKS["Overlays"] += tuple((n, beams("#" + c)) for n, c in _named(
    "White Beams:ffffff;Gold Beams:ffd76a;Blue Beams:4ea8ff;Magenta Beams:ff4fd8;Green Beams:4dff9a"))
LOOKS["Overlays"] += tuple((n, sides("#" + a, "#" + b)) for n, a, b in _named(
    "Red Side Curtains:4a0508:b3141c;Blue Side Curtains:06123a:1d4ed8;Gold Side Curtains:5a3d06:e0b65c;"
    "Purple Side Curtains:1c0838:7c3aed;Black Side Curtains:000000:262626"))
LOOKS["Overlays"] += tuple((n, brackets("#" + c, float(w), float(s))) for n, c, w, s in _named(
    "White Brackets:ffffff:.008:.14;Gold Brackets:e0b65c:.012:.16;Camera Brackets:ffffff:.005:.09;"
    "Red Brackets:e11d48:.012:.14;Cyan Brackets:22d3ee:.01:.2"))

# 4 more, to make 100 backdrops and 100 overlays
LOOKS["Backdrops"] += (("Ocean Dawn", waves("#ffe3c2", "#3b82b8", "#ffffff")),
                       ("Forest Hills", hills("#cdeccb", "#f6ffe8", "#3f7d4a", "#1f4d2b", "#fff8c4")))
LOOKS["Overlays"] += (("Violet Banderitas", bunting(["#7c3aed", "#c4b5fd", "#ffd166"], .04)),
                      ("White String Lights", string_lights(["#ffffff"])))

def art(draw, W, H):
    image = QImage(W, H, QImage.Format_ARGB32); image.fill(Qt.transparent)
    p = QPainter(image); p.setRenderHint(QPainter.Antialiasing)
    draw(p, W, H, random.Random(7))
    p.end()
    return image


class Studio(QObject):
    def __init__(self, ed):
        super().__init__(ed)
        self.ed = ed
        frame = ed.library.parentWidget(); frame.setFixedWidth(284)
        box = frame.layout(); at = box.indexOf(ed.library)
        tabs = QTabWidget(); box.insertWidget(at, tabs, 1)
        ed.library.setViewMode(QListWidget.IconMode); ed.library.setIconSize(TILE); ed.library.setGridSize(QSize(124, 94))
        ed.library.setUniformItemSizes(True); ed.library.setTextElideMode(Qt.ElideMiddle); ed.library.setWordWrap(False)
        ed.library.setDragEnabled(True); ed.library.setDragDropMode(QAbstractItemView.DragOnly)
        tabs.addTab(ed.library, "Media")
        # The footage/media list is handled by hulma_dragdrop.DragDrop, which
        # owns its placement rules (video row, overlay lanes, audio and auto-scroll).
        # Do not register it here as well: two event filters were both processing
        # the same Qt Drop event and inserting the same media twice.
        self.lists = []
        under = art(dusk, 232, 132)
        for title, looks in LOOKS.items():
            w = grid(); tabs.addTab(w, title); self.lists.append(w)
            for name, draw in looks:
                item = QListWidgetItem(thumb(art(draw, 640, 360), under if title == "Overlays" else None), name)
                item.look = (title, name, draw)
                w.addItem(item)
            w.itemDoubleClicked.connect(lambda item: self.use(item, ed.position()))
        self.text_panel = hulma_text.Panel(ed); tabs.addTab(self.text_panel, "Text")
        for label in frame.findChildren(QLabel):
            if label.text().startswith("Double-click"):
                label.setText("Drag to the timeline or preview, or double-click to add.")
        self.line = QFrame(ed.timeline); self.line.setStyleSheet("background:#ffd27a"); self.line.hide()
        self.line.setAttribute(Qt.WA_TransparentForMouseEvents)
        for target in (ed.timeline, ed.stage):
            target.setAcceptDrops(True); target.installEventFilter(self)
        self.footage = frame                                  # files from File Explorer can land here
        frame.setAcceptDrops(True); frame.installEventFilter(self)

    def eventFilter(self, target, e):
        kind = e.type()
        if target is self.footage:
            return self.from_explorer(e)
        if kind == QEvent.DragLeave:
            self.line.hide()
        if kind not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop) or e.source() not in self.lists or self.ed.busy():
            return False
        e.acceptProposedAction()
        tl, pos = self.ed.timeline, e.position()
        onto = target is tl
        t = max(0, pos.x() - 10) / tl.scale() if onto else self.ed.position()
        if kind == QEvent.Drop:
            self.line.hide()
            item = e.source().currentItem()
            if item:
                self.use(item, t, pos.x() if onto else None, pos.y() if onto else None)
        elif onto:
            self.line.setGeometry(int(pos.x()), tl.VIDEO_TOP - 6, 3, tl.height() - tl.VIDEO_TOP); self.line.show(); self.line.raise_()
        return True

    def from_explorer(self, e):
        """Dropped on the Footage panel: keep the files in Media only, not on the timeline."""
        if e.type() not in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            return False
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if not files or self.ed.busy():
            return False
        e.acceptProposedAction()
        if e.type() == QEvent.Drop:
            sounds = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")
            kinds = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".wmv", ".m4v", *engine.IMAGES)
            good = [f for f in files if f.lower().endswith(kinds + sounds)]
            if len(good) < len(files):
                self.ed.log("Some files were skipped. Media takes videos, pictures and audio.")
            if good:
                self.ed.media_only.update(os.path.normcase(os.path.abspath(f)) for f in good
                                          if not f.lower().endswith(sounds))
                self.ed.import_media(good)
        return True

    def clip_at(self, t):
        end = 0.0
        for n, c in enumerate(self.ed.clips):
            end += engine.length(c)
            if t < end:
                return n
        return len(self.ed.clips) - 1

    def lane_at(self, y, start, dur):
        """The lane under the mouse, if nothing is already there."""
        lanes = self.ed.lanes
        if y is None or y >= self.ed.timeline.VIDEO_TOP:
            return {}
        lane = max(0, lanes.count() - 1 - int((y - lanes.top()) // 40))
        taken = any(l.get("lane") == lane and l["start"] < start + dur and start < l["start"] + l["dur"] for l in self.ed.layers)
        return {} if taken else {"lane": lane}

    def use(self, item, t, x=None, y=None):
        ed = self.ed
        if ed.busy():
            return
        look = getattr(item, "look", None)
        if look and not ed.clips:
            return ed.log("Import a video first.")
        if look:
            title, name, draw = look
            folder = extras.SAVE.parent / "library"; folder.mkdir(parents=True, exist_ok=True)
            W, H = ed.canvas
            path = str(folder / f"{name} {W}x{H}.png")
            art(draw, W, H).save(path)
            n = self.clip_at(t)
            if title == "Backdrops":
                ed.remember()
                c = ed.clips[n]
                c["bgimg"], c["blurbg"] = path, False
                c["scale"] = min(c["scale"], .82)            # shrink the video so the backdrop shows
                ed.select(n)
                return ed.log(f"{name} backdrop added to clip {n + 1}. Ctrl+Z to undo.")
            ed.extra.add("image", path=path, start=round(t, 2), dur=4.0, **self.lane_at(y, t, 4.0))
        else:
            media = item.media
            if y is None or y >= ed.timeline.VIDEO_TOP:
                gap = ed.timeline.gap(x) if x is not None else len(ed.clips)
                ed.remember(); ed.clips.insert(gap, engine.new_clip(media)); ed.select(gap)
            else:                                            # dropped above the video: a layer on top
                picture = "source" in media or media["path"].lower().endswith(extras.IMAGES)
                dur = 4.0 if picture else media["dur"]
                ed.extra.add("image" if picture else "video", path=media.get("source", media["path"]), start=round(t, 2), dur=dur,
                             scale=.35, **self.lane_at(y, t, dur))
        ed.lanes.fit(); ed.timeline.update(); ed.stage.refresh()
