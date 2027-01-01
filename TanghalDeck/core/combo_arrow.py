"""Dropdown and spin box arrows drawn in the theme's text colour, so dark themes never hide them."""
import os
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPolygonF


def _arrow(colour, up):
    name = QColor(colour).name()
    folder = os.path.join(tempfile.gettempdir(), "tanghaldeck_arrows")
    path = os.path.join(folder, f"{'up' if up else 'down'}_{name[1:]}.png")
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        image = QImage(10, 6, QImage.Format_ARGB32)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(name))
        points = ((0, 6), (10, 6), (5, 0)) if up else ((0, 0), (10, 0), (5, 6))
        painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
        painter.end()
        image.save(path)
    return path.replace(os.sep, "/")


def qss(colour):
    down, up = _arrow(colour, False), _arrow(colour, True)
    return (f'\nQComboBox::down-arrow {{ image:url("{down}"); width:10px; height:6px; margin-right:7px; }}'
            f'\nQSpinBox::down-arrow {{ image:url("{down}"); width:8px; height:5px; }}'
            f'\nQSpinBox::up-arrow {{ image:url("{up}"); width:8px; height:5px; }}')
