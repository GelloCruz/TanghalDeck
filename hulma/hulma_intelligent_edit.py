"""Human-approved intelligent first-cut planning for Hulma.

This module only proposes clip ranges and editorial treatments. It never mutates
an editor timeline; the caller applies the returned plan after explicit approval.
"""
from __future__ import annotations


def recommend_first_cut(cards, target_seconds=30, pacing="Balanced"):
    """Rank moments by technical/semantic highlight score, then restore story order."""
    cards = [dict(c) for c in cards if float(c.get("end", 0)) > float(c.get("start", 0))]
    if not cards:
        return {"cards": [], "target_seconds": int(target_seconds), "estimated_seconds": 0, "pacing": pacing}
    target = max(5, int(target_seconds))
    factors = {"Relaxed": 1.35, "Balanced": 1.0, "Fast": .72}
    factor = factors.get(pacing, 1.0)
    ranked = sorted(cards, key=lambda c: (float(c.get("highlight_score", 0)),
                                          float(c.get("confidence") == "high")), reverse=True)
    chosen, used = [], 0.0
    # Preserve an establishing moment and an ending/context moment when possible.
    anchors = []
    if cards:
        anchors.append(cards[0])
    if len(cards) > 2 and cards[-1] is not cards[0]:
        anchors.append(cards[-1])
    for card in anchors:
        duration = float(card["end"]) - float(card["start"])
        if card not in chosen and used + duration <= target * 1.25:
            chosen.append(card); used += duration
    for card in ranked:
        if card in chosen:
            continue
        duration = float(card["end"]) - float(card["start"])
        if used + duration <= target * 1.15:
            chosen.append(card); used += duration
    if not chosen:
        chosen = [ranked[0]]
    chosen.sort(key=lambda c: (int(c.get("suggested_position", 10**6)),
                               float(c.get("representative_time", c.get("start", 0)))))
    planned = []
    for i, card in enumerate(chosen):
        item = dict(card)
        item["edit_note"] = ("Opening/context shot" if i == 0 else
                             "Closing/context shot" if i == len(chosen)-1 else
                             "High-interest moment" if int(card.get("highlight_score", 0)) >= 65 else
                             "Supporting moment")
        item["transition_in"] = "fade"
        item["recommended_duration"] = round((float(item["end"])-float(item["start"])) * factor, 2)
        planned.append(item)
    return {"cards": planned, "target_seconds": target,
            "estimated_seconds": round(sum(float(c["end"])-float(c["start"]) for c in planned), 1),
            "pacing": pacing}


def show_first_cut_dialog(parent, plan):
    """Return the user's reordered, checked cards, or None when cancelled."""
    import base64
    from PySide6.QtCore import Qt, QSize
    from PySide6.QtGui import QPixmap, QIcon
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QListWidget,
        QListWidgetItem, QLabel, QPushButton, QSplitter, QTextEdit, QAbstractItemView,
        QCheckBox, QComboBox)
    dialog = QDialog(parent); dialog.setWindowTitle("Hulma · Intelligent First Cut"); dialog.resize(980, 680)
    root = QVBoxLayout(dialog)
    root.addWidget(QLabel("Review the AI's proposed first cut. Drag to reorder or uncheck moments. Nothing changes until Apply."))
    controls = QHBoxLayout(); root.addLayout(controls)
    pacing = QComboBox(); pacing.addItems(["Relaxed", "Balanced", "Fast"]); pacing.setCurrentText(plan.get("pacing", "Balanced"))
    controls.addWidget(QLabel("Pacing:")); controls.addWidget(pacing); controls.addStretch()
    splitter = QSplitter(); root.addWidget(splitter, 1)
    listing = QListWidget(); listing.setIconSize(QSize(160, 90)); listing.setDragDropMode(QAbstractItemView.InternalMove)
    listing.setDefaultDropAction(Qt.MoveAction); listing.setStyleSheet("QListWidget::item{padding:8px;min-height:96px}")
    details = QTextEdit(); details.setReadOnly(True); splitter.addWidget(listing); splitter.addWidget(details)
    splitter.setSizes([520, 440])
    for card in plan.get("cards", []):
        pix = QPixmap()
        try: pix.loadFromData(base64.b64decode(card.get("thumbnail", "")), "JPG")
        except Exception: pass
        label = f"{card.get('start',0):.1f}–{card.get('end',0):.1f}s · {card.get('highlight_score',0)}% highlight\n{card.get('edit_note','Suggested moment')} · {card.get('description','')[:100]}"
        item = QListWidgetItem(QIcon(pix), label); item.setData(Qt.UserRole, card)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled); item.setCheckState(Qt.Checked)
        listing.addItem(item)
    def show_details(current, previous=None):
        if not current: return
        c = current.data(Qt.UserRole)
        details.setPlainText(f"{c.get('start',0):.2f}s – {c.get('end',0):.2f}s\n\n{c.get('description','')}\n\n"
            f"Actions: {', '.join(c.get('actions', []))}\nObjects: {', '.join(c.get('objects', []))}\n"
            f"Confidence: {c.get('confidence','unknown')}\nHighlight score: {c.get('highlight_score',0)}%\n"
            f"Editorial note: {c.get('edit_note','')}\nSuggested transition: {'Opening fade' if c.get('transition_in') == 'fade' else 'Cross-dissolve'}")
    listing.currentItemChanged.connect(show_details)
    if listing.count(): listing.setCurrentRow(0)
    buttons = QHBoxLayout(); root.addLayout(buttons)
    buttons.addWidget(QLabel(f"Estimated source duration: {plan.get('estimated_seconds',0)}s")); buttons.addStretch()
    cancel = QPushButton("Cancel"); apply = QPushButton("Apply approved first cut"); apply.setObjectName("primary")
    buttons.addWidget(cancel); buttons.addWidget(apply); cancel.clicked.connect(dialog.reject); apply.clicked.connect(dialog.accept)
    if dialog.exec() != QDialog.Accepted: return None
    selected = []
    for i in range(listing.count()):
        item = listing.item(i)
        if item.checkState() == Qt.Checked: selected.append(item.data(Qt.UserRole))
    return selected
