"""The Hulma pig: sits while idle, stands up and waves when hovered. Needs hulma_pig.png."""
import math
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap

SKIN, SHADE, HOOF, LINE = QColor("#fcd5da"), QColor("#f6b9c3"), QColor("#f6929e"), QColor("#6e2b3f")
WIDE, HIGH = 480, 520                      # drawing space
_art = None


def art():
    global _art
    if _art is None:
        _art = QPixmap(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hulma_pig.png"))
    return _art


def limb(p, start, bend, end, thick):
    """A rounded, outlined arm or leg with a pink hoof."""
    path = QPainterPath(QPointF(*start)); path.quadTo(QPointF(*bend), QPointF(*end))
    for color, width in ((LINE, thick + 18), (SKIN, thick)):
        p.strokePath(path, QPen(color, width, Qt.SolidLine, Qt.RoundCap))
    p.setPen(QPen(LINE, 9)); p.setBrush(HOOF)
    p.drawEllipse(QPointF(*end), thick * .55, thick * .48)
    p.drawLine(QPointF(end[0], end[1] + thick * .1), QPointF(end[0], end[1] + thick * .46))


def frame(level, clock, size):
    """level: 0 sitting, 1 standing. clock: seconds, drives the wave. size: pixels high."""
    canvas = QPixmap(WIDE, HIGH); canvas.fill(Qt.transparent)
    p = QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    picture = art()
    left, floor = (WIDE - 398) / 2, HIGH - 437
    if level < .2:                         # sitting: the original picture, crouching before the jump up
        squash = 1 - level * .25
        p.drawPixmap(QRectF(left, HIGH - 437 * squash, 398, 437 * squash), picture, QRectF(picture.rect()))
    else:
        up = (level - .2) / .8
        top = floor * (1 - up)             # the head rises to the top
        hip = top + 405 + 20 * up
        limb(p, (185, hip - 40), (175, hip), (170, HIGH - 34), 50)
        limb(p, (295, hip - 40), (305, hip), (310, HIGH - 34), 50)
        body = QPainterPath(); body.addRoundedRect(QRectF(132, top + 250, 216, hip - top - 245), 95, 95)
        p.setPen(QPen(LINE, 11)); p.setBrush(SKIN); p.drawPath(body)
        p.setPen(Qt.NoPen); p.setBrush(SHADE); p.drawEllipse(QRectF(178, top + 285, 124, 38))
        limb(p, (155, top + 320), (105, top + 345), (108, top + 395), 40)          # resting arm
        swing = math.sin(clock * 11) * 24 * up
        limb(p, (325, top + 320), (325 + 85 * up, top + 350),                     # waving arm
             (372 + 60 * up + swing * .6, top + 395 - 155 * up + abs(swing) * .3), 40)
        head = QPainterPath(QPointF(0, 0))
        head.lineTo(398, 0); head.lineTo(398, 215); head.lineTo(335, 258)
        head.quadTo(199, 340, 63, 258); head.lineTo(0, 215); head.closeSubpath()
        p.save(); p.translate(left, top); p.setClipPath(head); p.drawPixmap(0, 0, picture); p.restore()
        chin = QPainterPath(QPointF(left + 70, top + 262)); chin.quadTo(left + 199, top + 336, left + 328, top + 262)
        p.strokePath(chin, QPen(LINE, 9, Qt.SolidLine, Qt.RoundCap))
    p.end()
    return canvas.scaledToHeight(size, Qt.SmoothTransformation)
