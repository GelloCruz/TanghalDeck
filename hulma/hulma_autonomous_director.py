"""Approval-based autonomous first-cut assembly for Hulma.

Plans are built only from decoded Media Bin assets. Applying a plan is explicit,
undoable, and preserves existing audio clips and project serialization.
"""
from __future__ import annotations
import os


def _title(card):
    name = os.path.splitext(os.path.basename(str(card.get("name") or "")))[0]
    name = name.replace("_", " ").replace("-", " ").strip()
    return name[:48].title() if name else ""


def build_plan(media_items, target_seconds=45, style="Cinematic"):
    import hulma_creative_director
    base = hulma_creative_director.build_plan(media_items, target_seconds, style)
    cards = []
    for index, source in enumerate(base.get("cards", [])):
        card = dict(source)
        card["director_title"] = _title(card)
        card["director_transition"] = "" if index == 0 else card.get("transition", "fade")
        card["scene_boundary"] = index == 0 or (index > 0 and card.get("role") != base["cards"][index-1].get("role"))
        cards.append(card)
    audio_cues = [
        "Opening: begin music gently, then build once the visual context is established.",
        "Development: keep music below any important live speech; retain meaningful natural sound.",
        "Peak: align the strongest musical lift with the most energetic approved shot.",
        "Closing: resolve the music with the final visual; avoid an abrupt audio cutoff.",
    ]
    return {"cards": cards, "asset_count": base.get("asset_count", 0),
            "estimated_seconds": base.get("estimated_seconds", 0),
            "target_seconds": base.get("target_seconds", target_seconds),
            "style": style, "audio_cues": audio_cues}


def review_plan(parent, plan, has_existing_timeline=False):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
        QListWidget, QListWidgetItem, QPushButton, QCheckBox, QTextEdit, QMessageBox)
    dialog = QDialog(parent)
    dialog.setWindowTitle("Hulma · AI Director Autonomous First Cut")
    dialog.resize(850, 650)
    layout = QVBoxLayout(dialog)
    intro = QLabel(
        f"Proposed {plan['estimated_seconds']:.1f}s first cut from {plan['asset_count']} unique Media Bin asset(s). "
        "Drag to reorder, uncheck shots to omit, and double-click a title to edit it."
    )
    intro.setWordWrap(True); layout.addWidget(intro)
    listing = QListWidget(); listing.setDragDropMode(QListWidget.InternalMove)
    listing.setDefaultDropAction(Qt.MoveAction); layout.addWidget(listing, 1)
    for card in plan["cards"]:
        role = str(card.get("role", "shot")).title()
        title = card.get("director_title") or "Untitled shot"
        label = f"{title}  |  {card.get('name','Media')}  |  {card['start']:.1f}–{card['end']:.1f}s  |  {role}"
        item = QListWidgetItem(label)
        item.setData(Qt.UserRole, dict(card))
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEditable | Qt.ItemIsDragEnabled)
        item.setCheckState(Qt.Checked); listing.addItem(item)
    cues = QTextEdit(); cues.setReadOnly(True); cues.setMaximumHeight(112)
    cues.setPlainText("AUDIO DIRECTOR CUES (suggestions only)\n" + "\n".join("• " + x for x in plan["audio_cues"]) +
        "\nExisting music, voiceover and SFX clips will be preserved. No audio files are generated.")
    layout.addWidget(cues)
    replace = QCheckBox("Replace my current video timeline with this approved first cut")
    replace.setChecked(not has_existing_timeline)
    replace.setEnabled(has_existing_timeline)
    if has_existing_timeline:
        layout.addWidget(replace)
    row = QHBoxLayout(); row.addStretch(); cancel = QPushButton("Cancel"); apply = QPushButton("Apply approved first cut")
    apply.setDefault(True); row.addWidget(cancel); row.addWidget(apply); layout.addLayout(row)
    cancel.clicked.connect(dialog.reject)
    def accept():
        if has_existing_timeline and not replace.isChecked():
            QMessageBox.information(dialog, "Timeline protected", "Check the replace option to confirm that the current video timeline may be replaced.")
            return
        if not any(listing.item(i).checkState() == Qt.Checked for i in range(listing.count())):
            QMessageBox.information(dialog, "No shots selected", "Keep at least one shot in the first cut.")
            return
        dialog.accept()
    apply.clicked.connect(accept)
    if dialog.exec() != QDialog.Accepted:
        return None
    approved = []
    for i in range(listing.count()):
        item = listing.item(i)
        if item.checkState() != Qt.Checked:
            continue
        card = dict(item.data(Qt.UserRole) or {})
        # Editable row title is the text before the first separator.
        card["director_title"] = item.text().split("|", 1)[0].strip()[:48]
        approved.append(card)
    return approved
