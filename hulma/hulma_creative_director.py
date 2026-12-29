"""Asset-aware creative edit planning for Hulma.

The planner uses the actual decoded media in the Media Bin and timeline. It
proposes a varied, reviewable sequence; it never changes the project itself.
"""
from __future__ import annotations

import os
import re


def _duration(media):
    return max(0.0, float(media.get("default", media.get("dur", 0)) or 0))


def _role(media):
    """Weak filename/context hints only; never claim visual understanding."""
    name = os.path.basename(str(media.get("source") or media.get("path") or media.get("name") or "")).lower()
    groups = {
        "establishing": ("wide", "venue", "church", "building", "stage", "crowd", "aerial", "outside"),
        "people": ("people", "family", "guest", "speaker", "pastor", "worship", "singer", "perform"),
        "detail": ("detail", "close", "hands", "food", "product", "decoration", "flower", "instrument"),
        "ending": ("final", "ending", "group", "thanks", "sunset", "closing"),
    }
    for role, words in groups.items():
        if any(word in name for word in words):
            return role
    return "general"


def _score(media, start, end):
    try:
        import hulma_engine as engine
        return float(engine.score(media, start, end))
    except Exception:
        return 0.0


def build_plan(media_items, target_seconds=30, style="Cinematic", max_shot=5.0):
    """Create a diverse sequence from loaded media-bin assets plus timeline ranges."""
    candidates = []
    seen = set()
    for media in media_items:
        if not isinstance(media, dict):
            continue
        path = str(media.get("source") or media.get("path") or "")
        identity = os.path.normcase(os.path.abspath(path)) if path else str(media.get("name", id(media)))
        if identity in seen:
            continue
        seen.add(identity)
        duration = _duration(media)
        if duration <= 0:
            continue
        # Split long sources into distinct candidate moments. A short still is
        # treated as a five-second asset and receives a subtle motion treatment.
        segment = max(2.0, min(float(max_shot), 6.0))
        count = max(1, min(8, int((duration + segment - 0.01) // segment)))
        if count == 1:
            windows = [(0.0, min(duration, segment if media.get("source") else duration))]
        else:
            width = duration / count
            windows = [(i * width, min(duration, (i + 1) * width)) for i in range(count)]
        for start, end in windows:
            if end - start < 0.7:
                continue
            candidates.append({
                "media": media, "path": path, "name": media.get("name") or os.path.basename(path),
                "start": round(start, 3), "end": round(end, 3),
                "score": _score(media, start, end), "role": _role(media),
                "still": bool(media.get("source")),
            })
    if not candidates:
        return {"cards": [], "target_seconds": int(target_seconds), "estimated_seconds": 0,
                "style": style, "asset_count": 0}

    target = max(5, int(target_seconds or 30))
    # Greedy selection balances technical quality, role variety, asset coverage,
    # and shot-length variation. The source order is not blindly repeated.
    remaining = list(candidates)
    chosen, used_assets, used = [], set(), 0.0
    desired = min(target, max(5, sum(c["end"] - c["start"] for c in candidates)))
    while remaining and used < desired:
        def utility(item):
            duration = item["end"] - item["start"]
            asset_bonus = 0.9 if item["path"] not in used_assets else 0.0
            role_bonus = 0.55 if not chosen or item["role"] != chosen[-1]["role"] else -0.65
            repeat_penalty = 0.45 if chosen and item["media"] is chosen[-1]["media"] else 0.0
            fit = min(duration, max(0.0, desired - used)) / max(duration, 0.1)
            return item["score"] + asset_bonus + role_bonus + fit - repeat_penalty
        pick = max(remaining, key=utility)
        remaining.remove(pick)
        duration = pick["end"] - pick["start"]
        if chosen and used + duration > desired + 1.0:
            continue
        chosen.append(pick)
        used += duration
        used_assets.add(pick["path"])
        # Limit each source to two moments unless very few assets exist.
        if sum(1 for x in chosen if x["path"] == pick["path"]) >= 2:
            remaining = [x for x in remaining if x["path"] != pick["path"]]
    if not chosen:
        chosen = [max(candidates, key=lambda x: x["score"])]

    # Arrange a readable arc: context -> people/action -> details -> closing.
    rank = {"establishing": 0, "general": 1, "people": 2, "detail": 3, "ending": 4}
    chosen.sort(key=lambda x: (rank.get(x["role"], 1), x["start"], -x["score"]))
    for index, item in enumerate(chosen):
        item["note"] = ("Opening context" if index == 0 else
                        "Closing beat" if index == len(chosen) - 1 else
                        f"{item['role'].title()} moment · visual score {item['score']:.2f}")
        item["transition"] = "fade" if index == 0 else ("zoomin" if index % 3 == 1 else "fade")
    return {"cards": chosen, "target_seconds": target,
            "estimated_seconds": round(sum(x["end"] - x["start"] for x in chosen), 1),
            "style": style, "asset_count": len(used_assets)}


def review_plan(parent, plan):
    """Small human approval dialog. Returns approved cards or None."""
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
        QListWidget, QListWidgetItem, QPushButton, QAbstractItemView)
    from PySide6.QtCore import Qt
    dialog = QDialog(parent)
    dialog.setWindowTitle("Hulma · Creative AI Director")
    dialog.resize(760, 520)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(
        f"Built a varied first cut from {plan['asset_count']} unique imported assets. "
        f"Estimated duration: {plan['estimated_seconds']}s. Review before applying."))
    listing = QListWidget(); listing.setDragDropMode(QAbstractItemView.InternalMove)
    layout.addWidget(listing, 1)
    for card in plan["cards"]:
        label = (f"{card['name']}  ·  {card['start']:.1f}–{card['end']:.1f}s\n"
                 f"{card['note']}  ·  {card['end'] - card['start']:.1f}s")
        item = QListWidgetItem(label); item.setData(Qt.UserRole, card)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
        item.setCheckState(Qt.Checked); listing.addItem(item)
    row = QHBoxLayout(); layout.addLayout(row)
    row.addWidget(QLabel("Drag to reorder · uncheck to omit · original project stays untouched until Apply."), 1)
    cancel = QPushButton("Cancel"); apply = QPushButton("Apply creative first cut")
    apply.setDefault(True); row.addWidget(cancel); row.addWidget(apply)
    cancel.clicked.connect(dialog.reject); apply.clicked.connect(dialog.accept)
    if dialog.exec() != QDialog.Accepted:
        return None
    return [listing.item(i).data(Qt.UserRole) for i in range(listing.count())
            if listing.item(i).checkState() == Qt.Checked]
