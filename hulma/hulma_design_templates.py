"""Ready-made designs on the home screen. Pick one, type your words, and it opens as an editable project."""
import json
import math
import os
import random
import re

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)

import hulma_engine as engine
import hulma_text
from hulma_text import T

# art: (headline height, subtitle height)
ARTS = {"rays": (.45, .62), "frame": (.45, .62), "band": (.40, .74), "split": (.36, .80), "orbs": (.46, .63),
        "confetti": (.46, .63), "neon": (.45, .61), "sunset": (.66, .81), "stripes": (.46, .63), "arch": (.50, .67)}
PALETTES = dict(
    gold="#17120a #3a2a10 #e0b65c #fff6dc", wine="#2a0a14 #6e1630 #f2c14e #ffffff",
    ocean="#041c32 #0a5c8a #5fe0ff #ffffff", forest="#08251a #1f5c3f #c9f27b #f4fff0",
    candy="#ff6fa5 #8a4dff #ffe45c #ffffff", sunny="#ff8a3d #ff3d6e #fff1a8 #ffffff",
    night="#0b0620 #2a1063 #ff3fb4 #ffffff", cyber="#02040f #0c1f4a #27f5d6 #ffffff",
    paper="#f6efe0 #e8d9bb #a3372b #2b1d12", mint="#e6fff6 #b6ecd9 #126b52 #0c2f26",
    blush="#fff0f1 #ffd3d9 #b8455f #4a1824", ink="#0c0c0e #26262c #ffd21f #ffffff",
    red="#7a0b12 #c4161f #ffd76a #ffffff", sky="#bfe9ff #6fc3ff #ffffff #07304f")
FONTS = dict(bold="Impact", serif="Georgia", script="Segoe Script", clean="Bahnschrift",
             black="Segoe UI Black", fun="Comic Sans MS")

# category|name|palette|art|font|headline|subtitle
ROWS = """
Church|Worship Night|gold|rays|serif|WORSHIP NIGHT|Friday, 7 PM
Church|Sunday Service|ocean|arch|script|Sunday Service|Join us this week
Church|Verse of the Day|paper|frame|serif|Juan 3:16|Verse of the day
Church|Youth Camp|forest|sunset|bold|YOUTH CAMP|Come and be refreshed
Church|Welcome Home|wine|arch|clean|WELCOME HOME|We saved you a seat
Church|Prayer Meeting|night|orbs|serif|PRAYER NIGHT|Every Wednesday
Birthday|Confetti Party|candy|confetti|fun|Happy Birthday!|Mia turns 7
Birthday|Golden Year|gold|frame|script|Happy 50th|A night to celebrate
Birthday|Debut|blush|arch|script|Eighteen|The debut of Andrea
Birthday|Little Star|sky|orbs|fun|1st Birthday|Our little star
Birthday|Party Invite|sunny|rays|black|LET'S PARTY|Saturday at 4 PM
Promo|Big Sale|red|rays|bold|BIG SALE|Up to 50% off
Promo|New Arrival|ink|split|clean|NEW ARRIVAL|Order today
Promo|Grand Opening|wine|confetti|bold|GRAND OPENING|See you there
Promo|Now Hiring|ocean|band|black|NOW HIRING|Send your resume
Promo|Online Shop|mint|frame|clean|SHOP ONLINE|Message us to order
Promo|Payday Deals|sunny|stripes|bold|PAYDAY DEALS|This weekend only
Food|Food Trip|sunny|band|bold|FOOD TRIP|Saan tayo kakain?
Food|Cafe Menu|paper|arch|serif|Kape Muna|Freshly brewed daily
Food|Today's Special|ink|frame|script|Today's Special|Limited servings only
Food|Sweet Treats|blush|confetti|fun|Sweet Treats|Cakes and pastries
Food|Ihaw Night|red|stripes|bold|IHAW-IHAW|Open until midnight
Vlog|Day One|ink|stripes|bold|DAY 1|Ang simula
Vlog|Travel Diary|sky|sunset|script|Tara, gala!|Travel diary
Vlog|Subscribe|red|split|black|SUBSCRIBE|New videos weekly
Vlog|Daily Life|mint|orbs|fun|a day with me|daily vlog
Vlog|Island Escape|ocean|sunset|bold|ISLAND ESCAPE|Summer 2027
Gaming|Live Stream|cyber|neon|black|LIVE NOW|Join the stream
Gaming|Tournament|night|split|bold|TOURNAMENT|Register your squad
Gaming|Highlights|ink|neon|bold|TOP PLAYS|Best moments
Gaming|Victory|cyber|rays|bold|VICTORY|Rank up night
Gaming|Patch Notes|night|stripes|clean|NEW UPDATE|What changed
Events|Fiesta|sunny|confetti|bold|MASAYANG FIESTA|Barangay celebration
Events|Concert Night|night|neon|bold|LIVE IN CONCERT|One night only
Events|Reunion|forest|frame|serif|Grand Reunion|Batch 2007
Events|Fun Run|sky|stripes|bold|FUN RUN|5K for a cause
Events|Dance Off|candy|orbs|black|DANCE OFF|Show your moves
Wedding|Save the Date|blush|frame|script|Save the Date|Ana and Marco
Wedding|Garden Vows|forest|arch|script|Ana & Marco|June 12, 2027
Wedding|Golden Vows|gold|orbs|serif|FOREVER BEGINS|Our wedding day
School|Graduation|wine|rays|serif|CONGRATS GRAD|Class of 2027
School|Recognition Day|paper|band|serif|Recognition Day|With highest honors
School|Enrollment|ocean|split|bold|ENROLL NOW|Slots are limited
School|Science Fair|mint|confetti|clean|SCIENCE FAIR|Discover and share
Holiday|Maligayang Pasko|red|confetti|script|Maligayang Pasko|Mula sa aming pamilya
Holiday|Christmas Party|forest|rays|serif|Christmas Party|Exchange gift at 6 PM
Holiday|Hello 2027|night|confetti|bold|HELLO 2027|Manigong Bagong Taon
Holiday|Countdown|ink|orbs|clean|3  2  1|Happy New Year
Holiday|Valentines|blush|orbs|script|Be Mine|Happy Valentine's Day
Holiday|Summer Outing|sky|sunset|fun|SUMMER OUTING|Team getaway"""
TEMPLATES = [dict(zip(("category", "name", "palette", "art", "font", "title", "sub"), r.split("|")))
             for r in ROWS.strip().splitlines()]
# Ready-to-use video edits.
# name|colour look: bright,contrast,sat,warmth|transitions|transition secs|shot secs|zoom|speeds|palette|art|font|headline
COMBOS = """
Velocity Hype|0,1.15,1.3,0|distance hlslice|.25|2|punch|1 1.8 .5|night|stripes|bold|LET'S GO
Cinematic Film|-.03,1.14,.88,.03|fadeslow|.8|6|push|1|ink|frame|serif|THE STORY
TikTok Punch|.02,1.1,1.2,.01|hblur|.2|2.2|punch|1|candy|orbs|black|WAIT FOR IT
Travel Montage|.02,1.06,1.25,.02|smoothleft smoothup diagtl|.5|3|mix|1|ocean|sunset|script|Tara, gala!
Wedding Dream|.05,.95,.95,.035|fadefast dissolve|1|6|push|.8|blush|arch|script|Forever
Vintage 90s|.03,.92,.75,.09|dissolve fadeslow|.6|4|pull|1|paper|frame|serif|Throwback
Black and White|0,1.2,0,0|fadeslow|.6|4|push|1|ink|frame|serif|MEMORIES
Gaming Montage|0,1.2,1.4,-.03|vuslice hlslice|.25|2.5|punch|1 1.5|cyber|neon|bold|TOP PLAYS
Sports Highlights|0,1.16,1.18,0|revealleft coverleft|.3|3|punch|1 1 .5|red|split|bold|HIGHLIGHTS
Food Reel|.04,1.08,1.3,.05|diagtl fadefast|.4|2.5|push|1|sunny|confetti|fun|SARAP!
Church Recap|.02,1.04,1.02,.025|fadefast distance|.7|5|push|1|gold|rays|serif|SUNDAY RECAP
Birthday Blast|.05,1.05,1.25,.02|diagtl smoothup diagtl|.4|3|mix|1|candy|confetti|fun|Happy Birthday!
Christmas Warmth|.03,1.05,1.15,.06|dissolve hrwind|.7|4|push|1|red|confetti|script|Maligayang Pasko
Summer Pop|.06,1.08,1.35,.04|coverup coverleft|.35|3|punch|1|sunny|sunset|bold|SUMMER
Moody Teal|-.04,1.2,.85,-.04|fadeslow hblur|.6|5|pull|1|forest|frame|clean|after dark
Product Promo|.04,1.12,1.15,0|coverleft revealup|.3|2.5|mix|1|ink|split|clean|NEW ARRIVAL
Vlog Clean|.02,1.04,1.1,.01|fadefast|.3|5|punch|1|mint|orbs|fun|a day with me
Podcast Focus|.01,1.04,1.02,.01|fadefast|.2|7|punch|1|ocean|band|clean|LET'S TALK
Slow Motion Feels|.01,1.05,.95,.02|dissolve|1|5|push|.5|wine|orbs|script|moments
Fast Recap|0,1.1,1.15,0|coverleft coverright|.2|1.5|mix|1.5|night|split|bold|RECAP
Retro VHS|.02,.9,1.35,-.02|vuslice dissolve|.4|3.5|mix|1|night|stripes|clean|PLAY
Graduation Tribute|.03,1.05,1.05,.02|fadefast smoothleft|.8|5|push|.9|wine|rays|serif|WE MADE IT
Neon Night Out|-.02,1.2,1.45,-.05|hlslice hrwind|.3|2.5|punch|1 .7|cyber|neon|black|TONIGHT
Documentary|0,1.08,.92,.01|fadeslow fadefast|.6|8|push|1|paper|band|serif|Our Story"""
VIDEO = (".mp4", ".mov", ".mkv", ".webm")


def combo(row):
    name, look, trans, tdur, shot, zoom, speeds, palette, art, font, title = row.split("|")
    return dict(category="Video Edits", name=name, palette=palette, art=art, font=font, title=title, sub=name,
                look=[float(v) for v in look.split(",")], trans=trans.split(), tdur=float(tdur), shot=float(shot),
                zoom=zoom, speeds=[float(v) for v in speeds.split()])


TEMPLATES = [combo(r) for r in COMBOS.strip().splitlines()] + TEMPLATES


def seconds(path):
    info = engine.ffmpeg("-i", path).stderr.decode("utf-8", "replace")
    found = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    if not found:
        raise OSError(f"Could not read {os.path.basename(path)}")
    h, m, s = found.groups()
    return int(h) * 3600 + int(m) * 60 + float(s)


def edit(t, files):
    """Cut every file into shots and dress them in the combo. No footage is thrown away."""
    lengths = [seconds(f) if f.lower().endswith(VIDEO) else 0 for f in files]
    shot = max(t["shot"], sum(lengths) / 40)            # long videos get longer shots
    cuts = []
    for path, total in zip(files, lengths):
        if not total:
            cuts.append((path, 0.0, min(t["shot"], 5.0)))
            continue
        parts = max(1, round(total / shot))
        cuts += [(path, total * i / parts, total * (i + 1) / parts) for i in range(parts)]
    clips, used = [], 0
    bright, contrast, sat, warmth = t["look"]
    for n, (path, a, b) in enumerate(cuts):
        zoom = t["zoom"] if t["zoom"] != "mix" else ("push", "punch", "pull")[n % 3]
        c = dict(path=path, start=round(a, 3), end=round(b, 3), bright=bright, contrast=contrast, sat=sat,
                 warmth=warmth, speed=t["speeds"][n % len(t["speeds"])] if path.lower().endswith(VIDEO) else 1.0)
        if zoom == "punch":
            c["scale"] = 1.15 if n % 2 else 1.0
        else:
            low, high = (1.0, 1.12) if zoom == "push" else (1.12, 1.0)
            c["keys"] = [[c["start"], low, 0.0, 0.0], [c["end"], high, 0.0, 0.0]]
        # a transition between files, and now and then inside one long video
        if n and (path != cuts[n - 1][0] or n % 3 == 0):
            c.update(trans=t["trans"][used % len(t["trans"])], tdur=min(t["tdur"], (b - a) / 2))
            used += 1
        clips.append(c)
    clips[0]["fadein"] = .4
    clips[-1]["fadeout"] = .6
    return clips


SIZE_NAMES = ["YouTube 16:9", "TikTok / Reels 9:16", "Square 1:1", "Post 4:5"]


def background(t, W, H, photo=None, overlay=False):
    """The artwork behind the words. overlay=True leaves it see-through, to sit on a video."""
    c1, c2, accent, ink = (QColor(c) for c in PALETTES[t["palette"]].split())
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    fill = QLinearGradient(0, 0, W * .4, H)
    fill.setColorAt(0, c1); fill.setColorAt(1, c2)
    if photo is not None:
        big = photo.scaled(W, H, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawImage((W - big.width()) // 2, (H - big.height()) // 2, big)
    if photo is not None or overlay:
        p.setOpacity(.5); p.fillRect(img.rect(), fill); p.setOpacity(1)
    else:
        p.fillRect(img.rect(), fill)
    u, art, rnd = min(W, H), t["art"], random.Random(t["name"])

    def tint(alpha):
        c = QColor(accent); c.setAlpha(alpha)
        return c

    def pen(alpha, width):
        p.setPen(QPen(tint(alpha), u * width)); p.setBrush(Qt.NoBrush)

    def solid(color):
        p.setPen(Qt.NoPen); p.setBrush(color)

    if art == "rays":
        solid(tint(28))
        far, mid = W + H, QPointF(W / 2, H * .52)
        for i in range(0, 24, 2):
            a, b = i * math.pi / 12, (i + 1) * math.pi / 12
            p.drawPolygon([mid, mid + QPointF(math.cos(a), math.sin(a)) * far,
                           mid + QPointF(math.cos(b), math.sin(b)) * far])
    elif art == "frame":
        for gap, width in ((.05, .008), (.075, .002)):
            pen(235, width); p.drawRect(QRectF(u * gap, u * gap, W - 2 * u * gap, H - 2 * u * gap))
    elif art == "band":
        solid(accent); p.drawRect(QRectF(0, H * .66, W, H * .16))
        solid(tint(120)); p.drawRect(QRectF(0, H * .84, W, H * .012))
    elif art == "split":
        solid(tint(110)); p.drawPolygon([QPointF(0, H * .66), QPointF(W, H * .52), QPointF(W, H), QPointF(0, H)])
        solid(accent); p.drawPolygon([QPointF(0, H * .72), QPointF(W, H * .60), QPointF(W, H), QPointF(0, H)])
    elif art in ("orbs", "confetti"):
        for i in range(14 if art == "orbs" else 130):
            x, y = rnd.random() * W, rnd.random() * H
            if art == "orbs":
                r = u * rnd.uniform(.05, .2)
                glow = QRadialGradient(x, y, r)
                glow.setColorAt(0, tint(110)); glow.setColorAt(1, tint(0))
                solid(glow); p.drawEllipse(QPointF(x, y), r, r)
            elif not (.2 * W < x < .8 * W and .3 * H < y < .72 * H):      # keep the words clear
                p.save(); p.translate(x, y); p.rotate(rnd.uniform(0, 180))
                solid(rnd.choice([accent, ink, tint(150)]))
                p.drawRoundedRect(QRectF(0, 0, u * .022, u * .009), 3, 3); p.restore()
    elif art == "neon":
        box = QRectF(W * .07, H * .27, W * .86, H * .46)
        for width, alpha in ((.045, 35), (.024, 80), (.007, 255)):
            pen(alpha, width); p.drawRoundedRect(box, u * .04, u * .04)
    elif art == "sunset":
        solid(accent); p.drawEllipse(QPointF(W / 2, H * .32), u * .2, u * .2)
        for i in range(6):
            pen(200 - i * 28, .006); y = H * (.54 + i * .085); p.drawLine(QPointF(0, y), QPointF(W, y))
    elif art == "stripes":
        for i in range(4):
            pen(255 - i * 60, .025); d = u * (.1 + i * .065)
            p.drawLine(QPointF(-10, d), QPointF(d, -10))
            p.drawLine(QPointF(W + 10, H - d), QPointF(W - d, H + 10))
    elif art == "arch":
        for gap, alpha in ((0, 255), (.025, 110)):
            box = QRectF(W * .5 - u * (.44 - gap), H * .08 + u * gap, u * (.88 - 2 * gap), H * .84 - 2 * u * gap)
            r = box.width() / 2
            path = QPainterPath(box.bottomLeft())
            path.lineTo(box.left(), box.top() + r)
            path.arcTo(QRectF(box.left(), box.top(), 2 * r, 2 * r), 180, -180)
            path.lineTo(box.bottomRight()); path.closeSubpath()
            pen(alpha, .006); p.drawPath(path)
    p.end()
    return img


def layers(t, W, H, title, sub):
    """The two text layers, exactly as the Text tab makes them, so they stay editable."""
    c1, _, accent, ink = PALETTES[t["palette"]].split()
    art, font = t["art"], FONTS[t["font"]]
    head_at, sub_at = ARTS[art]
    head = T("Title", title, font, ink, outline="", glow=accent if art == "neon" else "",
             scale=1.7 if len(title) < 12 else 1.3, cy=head_at, anim="up", shadow="" if ink < "#8" else "#000000")
    on_accent = art in ("band", "split")
    under = T("Subtitle", sub, "Segoe UI", c1 if on_accent else ink, bg="" if on_accent else c1,
              scale=.8, cy=sub_at, shadow="")
    return [dict(hulma_text.values(d, W, H), kind="text", path="", start=0.0, dur=5.0) for d in (head, under) if d["text"]]


def preview(t, index, tall=200):
    W, H = engine.SIZES[index]
    f = tall / max(W, H) * 1.6
    w, h = int(W * f), int(H * f)
    img = background(t, w, h)
    p = QPainter(img); p.setRenderHint(QPainter.SmoothPixmapTransform)
    for l in layers(t, W, H, t["title"], t["sub"]):
        p.save()
        p.translate(w / 2 + l["x"] * f, h / 2 + l["y"] * f); p.scale(l["scale"], l["scale"])
        p.drawImage(-w // 2, -h // 2, hulma_text.render(l["text"], w, h, l["font"], l))
        p.restore()
    p.end()
    return QPixmap.fromImage(img)


def placeholder(folder, n, W, H, t):
    """A numbered "put your media here" picture."""
    picture = QImage(W, H, QImage.Format_RGB32)
    picture.fill(QColor(("#27303f", "#3a2f45", "#243b38", "#45342b")[(n - 1) % 4]))
    p = QPainter(picture)
    p.setPen(QColor("#ffffff"))
    font = p.font(); font.setPixelSize(H // 16); p.setFont(font)
    p.drawText(picture.rect().adjusted(0, H // 2, 0, 0), Qt.AlignCenter, f"Your media {n}")
    p.end()
    path = os.path.join(folder, f"Your media {n}.png")
    if not picture.save(path):
        raise OSError(f"Could not save {path}")
    return path


class Gallery(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.media, self.icons = [], {}
        self.setWindowTitle("Templates")
        self.resize(1040, 720)
        box = QVBoxLayout(self); box.setContentsMargins(20, 18, 20, 16); box.setSpacing(10)
        top = QHBoxLayout(); box.addLayout(top)
        top.addWidget(QLabel("Templates", objectName="heading"), 1)
        self.search = QLineEdit(placeholderText="Search templates", maximumWidth=240)
        self.category = QComboBox(); self.category.addItems(["All", *dict.fromkeys(t["category"] for t in TEMPLATES)])
        self.size_box = QComboBox(); self.size_box.addItems(SIZE_NAMES)
        for widget in (self.search, self.category, self.size_box):
            top.addWidget(widget)
        self.grid = QListWidget(viewMode=QListWidget.IconMode, resizeMode=QListWidget.Adjust,
                                movement=QListWidget.Static, spacing=10)
        self.grid.setIconSize(QSize(220, 200)); box.addWidget(self.grid, 1)
        words = QHBoxLayout(); box.addLayout(words)
        self.title = QLineEdit(placeholderText="Headline"); self.sub = QLineEdit(placeholderText="Subtitle")
        words.addWidget(self.title); words.addWidget(self.sub)
        bottom = QHBoxLayout(); box.addLayout(bottom)
        self.pick = QPushButton("Add my photos or videos"); self.pick.clicked.connect(self.choose)
        bottom.addWidget(self.pick); bottom.addStretch()
        self.use = QPushButton("Use template", objectName="primary"); self.use.clicked.connect(self.accept)
        bottom.addWidget(self.use)
        self.search.textChanged.connect(self.fill)
        self.category.currentIndexChanged.connect(self.fill)
        self.size_box.currentIndexChanged.connect(self.fill)
        self.grid.currentItemChanged.connect(self.picked)
        self.grid.itemDoubleClicked.connect(self.accept)
        self.fill()

    def fill(self, *_):
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.grid.clear()
        find, category, size = self.search.text().lower(), self.category.currentText(), self.size_box.currentIndex()
        for n, t in enumerate(TEMPLATES):
            if category not in ("All", t["category"]) or find not in f"{t['name']} {t['category']}".lower():
                continue
            if (n, size) not in self.icons:
                self.icons[n, size] = QIcon(preview(t, size))
            item = QListWidgetItem(self.icons[n, size], t["name"], self.grid)
            item.setData(Qt.UserRole, n)
        self.grid.setCurrentRow(0)
        self.use.setEnabled(self.grid.count() > 0)
        QApplication.restoreOverrideCursor()

    def picked(self, item, _=None):
        if item:
            t = TEMPLATES[item.data(Qt.UserRole)]
            self.title.setText(t["title"]); self.sub.setText(t["sub"])

    def choose(self):
        paths = QFileDialog.getOpenFileNames(self, "Your photos or videos", "",
                                             "Media (*.png *.jpg *.jpeg *.bmp *.webp *.mp4 *.mov *.mkv *.webm)")[0]
        if paths:
            self.media = paths
            self.pick.setText(os.path.basename(paths[0]) + (f" +{len(paths) - 1}" if len(paths) > 1 else ""))

    def accept(self, *_):
        item = self.grid.currentItem()
        if not item:
            return
        super().accept()

    def create(self, folder, pick=None):
        """Write the artwork and the project file. Returns the project's path."""
        if pick is None:
            pick = (TEMPLATES[self.grid.currentItem().data(Qt.UserRole)], self.size_box.currentIndex(),
                    self.title.text().strip(), self.sub.text().strip(), self.media)
        t, index, title, sub, media = pick
        W, H = engine.SIZES[index]
        name, number = t["name"].replace("'", ""), 2
        while os.path.exists(os.path.join(folder, name + ".hulma")):
            name, number = f"{t['name']} {number}".replace("'", ""), number + 1
        assets = os.path.join(folder, name + " assets")
        os.makedirs(assets, exist_ok=True)
        if "look" in t and not media:         # stand-ins, so the timeline is ready before any footage
            media = [placeholder(assets, n, W, H, t) for n in range(1, 5)]
        first = media[0] if media else ""
        video = "look" in t or first.lower().endswith(VIDEO)
        photo = None if video or not first else QImage(first)
        if photo is not None and photo.isNull():
            raise OSError("That picture could not be read.")
        art = os.path.join(assets, "design.png")
        if not background(t, W, H, photo, overlay=video).save(art):
            raise OSError(f"Could not save the design in {assets}")
        over = [dict(kind="image", path=art, text="", start=0.0, dur=5.0, x=0.0, y=0.0, scale=1.0)] if video else []
        data = dict(clips=[dict(path=first) if video else dict(path=art, start=0.0, end=5.0)],
                    layers=over + layers(t, W, H, title, sub),
                    sounds=[], music="", voiceover="", vertical=H > W, markers=[], scenes=[], duck=.75,
                    aspect=index, title=name)
        if "look" in t:                  # footage stays clean; only the words go on top
            data["clips"] = edit(t, media)
            data["layers"] = [dict(l, dur=3.0) for l in layers(t, W, H, title, "")]
        path = os.path.join(folder, name + ".hulma")
        with open(path, "w", encoding="utf-8") as file:
            json.dump(data, file)
        return path
