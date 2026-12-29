"""Scene-aware, human-approved editorial suggestions for Hulma AI Director.

All creative recommendations are derived from analyzed scene descriptions and
metadata. This module is pure/read-only until the editor applies an approved plan.
"""
from __future__ import annotations
import re


_EMOTION_TERMS = {
    "celebratory": ("celebrat", "cheer", "applause", "clap", "smil", "laugh", "joy", "festiv"),
    "worshipful": ("pray", "prayer", "worship", "sing", "raise hands", "praise", "choir", "congregation"),
    "reflective": ("quiet", "still", "reflective", "contemplat", "listen", "close-up", "solemn", "serene", "slow"),
    "energetic": ("dance", "run", "jump", "perform", "movement", "crowd", "playing", "dynamic"),
}


def _words(card):
    fields = [card.get("description", ""), card.get("setting", ""), card.get("visual_notes", "")]
    for key in ("actions", "objects", "people"):
        value = card.get(key, [])
        fields.append(" ".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value or ""))
    return " ".join(str(x) for x in fields if x).lower()


def _emotion(text):
    scores = {name: sum(1 for term in terms if term in text) for name, terms in _EMOTION_TERMS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "neutral / unclear"


def _role(text, index, count):
    if any(x in text for x in ("sing", "pray", "worship", "danc", "perform", "speak", "play", "celebrat", "cheer", "applaus")):
        return "Key action"
    if any(x in text for x in ("close-up", "close up", "face", "hands", "detail", "instrument")):
        return "Emotional detail"
    if any(x in text for x in ("wide shot", "establishing", "venue", "stage", "building", "room", "outdoor", "crowd", "congregation")):
        return "Establishing scene"
    if index == 0:
        return "Opening context"
    if index == count - 1:
        return "Closing moment"
    return "Supporting moment"


def _title(card, role, emotion):
    """Create a restrained editable title from observed visual content, never filenames."""
    actions = card.get("actions", [])
    objects = card.get("objects", [])
    setting = str(card.get("setting", "")).strip()
    action = next((str(x).strip() for x in actions if str(x).strip()), "") if isinstance(actions, (list, tuple)) else str(actions or "").strip()
    subject = next((str(x).strip() for x in objects if str(x).strip()), "") if isinstance(objects, (list, tuple)) else str(objects or "").strip()
    desc = str(card.get("description", "")).strip()
    # Prefer concise, explicit scene facts. Avoid turning uncertain model output into a title.
    candidate = " — ".join(x for x in (action, subject or setting) if x)
    if not candidate and not any(term in desc.lower() for term in ("indistinct", "unclear", "unable", "limited visual", "not visible", "cannot identify")):
        candidate = desc.split(".")[0].strip()
    if not candidate:
        return ""
    candidate = re.sub(r"\s+", " ", candidate).strip(" .,:;-—")
    if len(candidate) > 52:
        candidate = candidate[:49].rsplit(" ", 1)[0] + "…"
    return candidate[:54]


def suggest_polish(scene_cards, pacing="Balanced"):
    """Recommend editorial treatment from scene semantics, not clip names/duration."""
    factors = {"Relaxed": 1.0, "Balanced": .96, "Fast": .82}
    pacing_factor = factors.get(pacing, .96)
    cards = [dict(c) for c in scene_cards if float(c.get("end", 0)) > float(c.get("start", 0))]
    plan = []
    previous_emotion = ""
    for index, card in enumerate(cards):
        text = _words(card)
        emotion = _emotion(text)
        role = _role(text, index, len(cards))
        score = int(card.get("highlight_score", 0) or 0)
        # Transitions follow narrative/emotional continuity, not raw duration.
        if index == 0:
            transition, transition_reason = "", "Opening shot starts cleanly"
        elif emotion == "reflective" or previous_emotion == "reflective":
            transition, transition_reason = "fade", "Soft transition protects a reflective moment"
        elif emotion == "energetic" and previous_emotion == "energetic":
            transition, transition_reason = "", "Direct cut keeps the action energetic"
        elif role == "Establishing scene" or emotion == "worshipful":
            transition, transition_reason = "fade", "Gentle transition introduces a new setting or worship moment"
        elif emotion == "celebratory":
            transition, transition_reason = "slideleft", "Movement supports the celebratory energy"
        else:
            transition, transition_reason = "fade", "Subtle transition maintains story continuity"
        duration = float(card["end"]) - float(card["start"])
        title = _title(card, role, emotion)
        # Semantic pacing: preserve reflective/worshipful context; tighten energetic
        # and high-interest action. The user's global pacing choice adjusts this gently.
        if emotion in ("reflective", "worshipful") or role == "Establishing scene":
            semantic_factor, pacing_reason = 1.0, "Preserve context and emotional breathing room"
        elif emotion in ("energetic", "celebratory") or score >= 80:
            semantic_factor, pacing_reason = .84, "Tighten high-energy or high-interest action"
        else:
            semantic_factor, pacing_reason = .94, "Keep supporting moments concise"
        target_duration = min(duration, max(min(duration, 1.0), duration * semantic_factor * pacing_factor))
        rationale = f"{role}; {emotion} tone; highlight {score}%" if score else f"{role}; {emotion} tone"
        item = dict(card)
        item.update({
            "index": index, "duration": round(duration, 2),
            "target_duration": round(target_duration, 2), "pacing_reason": pacing_reason,
            "transition": transition, "transition_reason": transition_reason,
            "role": role, "emotion": emotion, "title": title,
            "rationale": rationale, "use_title": bool(title),
        })
        plan.append(item)
        previous_emotion = emotion
    return {"pacing": pacing, "clips": plan,
            "note": "Recommendations use AI scene descriptions, actions, objects, setting and highlight metadata. Source timing is not changed automatically."}


def apply_pacing_range(card, enabled=True):
    """Return a copy with an optional centered trim to the scene-aware target duration."""
    item = dict(card)
    start, end = float(item.get("start", 0)), float(item.get("end", 0))
    duration = max(0.0, end - start)
    target = min(duration, max(0.0, float(item.get("target_duration", duration))))
    if enabled and duration > 0 and 0 < target < duration:
        center = float(item.get("representative_time", (start + end) / 2))
        new_start = max(start, min(center - target / 2, end - target))
        item["start"], item["end"] = round(new_start, 3), round(new_start + target, 3)
    return item


def review_dialog(parent, plan):
    """Return approved scene cards or None; timeline remains untouched on cancel."""
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
        QComboBox, QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView,
        QPushButton, QAbstractItemView)
    dialog = QDialog(parent)
    dialog.setWindowTitle("Hulma · Scene-Aware Editorial Intelligence")
    dialog.resize(1080, 650)
    layout = QVBoxLayout(dialog)
    intro = QLabel("Suggestions are based on analyzed scene content. Review the story role, emotional cues, transitions and editable titles before applying.")
    intro.setWordWrap(True); layout.addWidget(intro)
    top = QHBoxLayout(); layout.addLayout(top)
    pacing = QComboBox(); pacing.addItems(["Relaxed", "Balanced", "Fast"])
    pacing.setCurrentText(plan.get("pacing", "Balanced")); top.addWidget(QLabel("Pacing:")); top.addWidget(pacing); top.addStretch()
    apply_pacing = QCheckBox("Apply the scene-aware pacing trims when I approve")
    apply_pacing.setChecked(True)
    layout.addWidget(apply_pacing)
    table = QTableWidget(len(plan.get("clips", [])), 7)
    table.setHorizontalHeaderLabels(["Use", "Scene description", "Story role", "Emotional cue", "Transition", "Suggested title", "Pacing"])
    table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
    table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    for row, item in enumerate(plan.get("clips", [])):
        use = QCheckBox(); use.setChecked(True); table.setCellWidget(row, 0, use)
        desc = QTableWidgetItem(str(item.get("description", ""))[:260]); desc.setToolTip(str(item.get("description", ""))); table.setItem(row, 1, desc)
        table.setItem(row, 2, QTableWidgetItem(item["role"]))
        table.setItem(row, 3, QTableWidgetItem(item["emotion"]))
        combo = QComboBox()
        for label, value in (("Cut", ""), ("Fade", "fade"), ("Slide", "slideleft"), ("Wipe", "wipeleft"), ("Zoom", "zoomin")):
            combo.addItem(label, value)
        ix = combo.findData(item["transition"]); combo.setCurrentIndex(max(0, ix)); combo.setToolTip(item["transition_reason"])
        table.setCellWidget(row, 4, combo)
        title = QTableWidgetItem(item.get("title", "")); table.setItem(row, 5, title)
        table.setItem(row, 6, QTableWidgetItem(f"{item['duration']:.1f}s → {item['target_duration']:.1f}s"))
        table.item(row, 6).setToolTip(item.get("pacing_reason", ""))
    table.setMinimumHeight(330); layout.addWidget(table, 1)
    note = QLabel(plan.get("note", "")); note.setWordWrap(True); layout.addWidget(note)
    buttons = QHBoxLayout(); buttons.addStretch()
    cancel = QPushButton("Cancel"); apply = QPushButton("Apply approved edits")
    apply.setObjectName("primary"); buttons.addWidget(cancel); buttons.addWidget(apply); layout.addLayout(buttons)
    cancel.clicked.connect(dialog.reject); apply.clicked.connect(dialog.accept)
    if dialog.exec() != QDialog.Accepted:
        return None
    approved = []
    for row, original in enumerate(plan.get("clips", [])):
        if not table.cellWidget(row, 0).isChecked():
            continue
        item = apply_pacing_range(original, enabled=apply_pacing.isChecked())
        item["transition_in"] = table.cellWidget(row, 4).currentData()
        title_item = table.item(row, 5)
        item["title"] = title_item.text().strip() if title_item else ""
        item["use_title"] = bool(item["title"])
        approved.append(item)
    return approved
