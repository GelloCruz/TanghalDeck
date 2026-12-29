"""Scene-aware editorial planning and final checks for Hulma.

All recommendations are advisory until the user approves them. No project schema
changes are required; generated titles/captions use existing editable layer records.
"""
from __future__ import annotations
import re


def _words(value):
    if isinstance(value, (list, tuple)):
        return " ".join(str(x) for x in value)
    return str(value or "")


def _scene_text(card):
    return " ".join(_words(card.get(k)) for k in
                    ("description", "actions", "objects", "setting", "visual_notes")).lower()


def _emotion(card):
    text = _scene_text(card)
    groups = {
        "Celebratory": ("celebrat", "cheer", "applaud", "smil", "laugh", "danc", "confetti", "joy"),
        "Reflective": ("prayer", "pray", "quiet", "reflect", "solemn", "closed eyes", "contemplat", "still"),
        "Worshipful": ("worship", "sing", "raised hands", "praise", "stage", "choir", "music", "instrument"),
        "Energetic": ("run", "jump", "dance", "fast movement", "crowd", "perform", "active"),
        "Warm": ("embrac", "hug", "family", "together", "handshake", "smil"),
    }
    scores = [(sum(1 for token in tokens if token in text), name) for name, tokens in groups.items()]
    score, label = max(scores, default=(0, "Neutral"))
    return label if score else "Neutral", min(1.0, score / 3.0)


def _title(card):
    """Suggest a short title from grounded visual concepts; avoid invented names."""
    actions = [str(x).strip() for x in card.get("actions", []) if str(x).strip()]
    objects = [str(x).strip() for x in card.get("objects", []) if str(x).strip()]
    setting = str(card.get("setting", "")).strip()
    desc = str(card.get("description", "")).strip()
    candidates = actions[:1] + objects[:1]
    if candidates:
        phrase = " · ".join(candidates)
    elif setting:
        phrase = setting
    elif desc and desc != "No scene description available":
        phrase = desc.split(".")[0]
    else:
        phrase = ""
    phrase = re.sub(r"\s+", " ", phrase).strip(" .,:;-")
    if len(phrase) > 48:
        phrase = phrase[:45].rsplit(" ", 1)[0]
    return phrase.title() if phrase else ""


def _transition(previous, current, index, total):
    if index == 0:
        return "", "Opening shot; let the scene establish itself."
    if index == total - 1:
        return "fade", "Gentle fade to close the story."
    a, b = _scene_text(previous), _scene_text(current)
    ea, _ = _emotion(previous); eb, _ = _emotion(current)
    # Strong change in subject/setting: a clean cut is usually clearer than an effect.
    pa = set(str(x).lower() for x in previous.get("objects", []))
    pb = set(str(x).lower() for x in current.get("objects", []))
    shared = len(pa & pb) / max(1, len(pa | pb))
    if ea == eb and (shared >= .25 or ea in ("Reflective", "Worshipful", "Neutral")):
        return "", "Similar scene tone; use a clean cut to preserve continuity."
    if ea != eb and {ea, eb} & {"Reflective", "Worshipful"}:
        return "fade", f"Soft transition supports the tonal shift ({ea} → {eb})."
    if {ea, eb} & {"Celebratory", "Energetic"}:
        return "slideleft", f"More energetic transition for the change in scene energy ({ea} → {eb})."
    return "fade", "Subtle transition between different scene contexts."


def build_editorial_plan(cards, clips, pacing="Balanced"):
    """Map scene cards to source clips and return a reviewable editorial plan."""
    by_clip = {}
    for card in cards or []:
        try:
            idx = int(card.get("clip_index", -1))
        except (TypeError, ValueError):
            continue
        if 0 <= idx < len(clips):
            by_clip.setdefault(idx, []).append(dict(card))
    plan = []
    for idx, clip in enumerate(clips):
        scenes = sorted(by_clip.get(idx, []), key=lambda c: float(c.get("representative_time", c.get("start", 0))))
        if scenes:
            # Select the most representative/highlighted card, not filename metadata.
            scene = max(scenes, key=lambda c: (float(c.get("highlight_score", 0)), float(c.get("confidence") == "high")))
            source = "scene analysis"
        else:
            scene = {"description": "No scene description available", "actions": [], "objects": [], "setting": ""}
            source = "fallback"
        emotion, confidence = _emotion(scene)
        title = _title(scene)
        duration = max(.1, (float(clip.get("end", 0)) - float(clip.get("start", 0))) / max(.1, float(clip.get("speed", 1))))
        factor = {"Relaxed": 1.18, "Balanced": 1.0, "Fast": .86}.get(pacing, 1.0)
        # Emotional and semantic signals influence the suggested hold time.
        highlight = float(scene.get("highlight_score", 0) or 0)
        if emotion == "Reflective":
            factor *= 1.12
        elif emotion == "Worshipful":
            factor *= 1.06
        elif emotion in ("Energetic", "Celebratory"):
            factor *= .90
        if highlight >= 80:
            factor *= 1.04
        target = max(1.0, duration * factor)
        if idx:
            trans, rationale = _transition(plan[-1]["scene"], scene, idx, len(clips))
        else:
            trans, rationale = _transition({}, scene, idx, len(clips))
        role = str(scene.get("story_role") or ("Opening" if idx == 0 else "Closing" if idx == len(clips)-1 else "Supporting scene"))
        plan.append({"index": idx, "duration": round(duration, 2), "target_duration": round(target, 2),
                     "transition": trans, "transition_reason": rationale, "role": role,
                     "emotion": emotion, "emotion_confidence": confidence,
                     "title": title, "use_title": bool(title), "scene": scene, "source": source,
                     "description": str(scene.get("description", ""))})
    return {"pacing": pacing, "clips": plan, "captions": False, "audio_cleanup": True,
            "titles": True, "apply_pacing": False,
            "summary": f"Scene descriptions available for {sum(x['source']=='scene analysis' for x in plan)} of {len(plan)} clips."}


def review_dialog(parent, plan):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
        QCheckBox, QTableWidget, QTableWidgetItem, QHeaderView, QPushButton, QAbstractItemView)
    d = QDialog(parent); d.setWindowTitle("Hulma · AI Director Editorial Pass"); d.resize(1080, 650)
    root = QVBoxLayout(d)
    intro = QLabel("Review scene-grounded editorial suggestions. Nothing changes until you approve.")
    intro.setWordWrap(True); root.addWidget(intro)
    top = QHBoxLayout(); root.addLayout(top)
    pacing = QComboBox(); pacing.addItems(["Relaxed", "Balanced", "Fast"]); pacing.setCurrentText(plan.get("pacing", "Balanced"))
    top.addWidget(QLabel("Pacing:")); top.addWidget(pacing); top.addStretch()
    audio = QCheckBox("Enhance clip dialogue (high-pass, denoise and loudness normalization)"); audio.setChecked(True); root.addWidget(audio)
    captions = QCheckBox("Generate timed speech captions (existing Whisper transcription workflow)"); root.addWidget(captions)
    titles = QCheckBox("Add suggested editable scene titles / lower thirds"); titles.setChecked(True); root.addWidget(titles)
    trims = QCheckBox("Apply pacing trims (may shorten clip source ranges)"); root.addWidget(trims)
    table = QTableWidget(len(plan["clips"]), 6); table.setHorizontalHeaderLabels(["Clip", "Scene / description", "Emotion", "Transition", "Title suggestion", "Timing"])
    table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch); table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    for row, item in enumerate(plan["clips"]):
        table.setItem(row, 0, QTableWidgetItem(str(row+1)))
        table.setItem(row, 1, QTableWidgetItem((item["description"] or "No scene description")[:180]))
        table.setItem(row, 2, QTableWidgetItem(item["emotion"]))
        combo = QComboBox()
        for label, value in (("Cut", ""), ("Fade", "fade"), ("Slide", "slideleft"), ("Wipe", "wipeleft"), ("Zoom", "zoomin")):
            combo.addItem(label, value)
        combo.setCurrentIndex(max(0, combo.findData(item["transition"])))
        table.setCellWidget(row, 3, combo)
        table.setItem(row, 4, QTableWidgetItem(item["title"]))
        table.setItem(row, 5, QTableWidgetItem(f"{item['duration']:.1f}s → {item['target_duration']:.1f}s"))
    table.setMinimumHeight(300); root.addWidget(table, 1)
    reason = QLabel(plan.get("summary", "")); reason.setWordWrap(True); root.addWidget(reason)
    buttons = QHBoxLayout(); buttons.addStretch(); cancel = QPushButton("Cancel"); apply = QPushButton("Apply approved edits"); apply.setObjectName("primary")
    buttons.addWidget(cancel); buttons.addWidget(apply); root.addLayout(buttons)
    cancel.clicked.connect(d.reject); apply.clicked.connect(d.accept)
    if d.exec() != QDialog.Accepted: return None
    rows = []
    for row, original in enumerate(plan["clips"]):
        item = dict(original); item["transition"] = table.cellWidget(row, 3).currentData()
        title = table.item(row, 4); item["title"] = title.text().strip() if title else ""
        rows.append(item)
    return {"clips": rows, "audio_cleanup": audio.isChecked(), "captions": captions.isChecked(),
            "titles": titles.isChecked(), "apply_pacing": trims.isChecked(), "pacing": pacing.currentText()}


def final_review(clips, layers, sounds):
    """Static timeline integrity checks; does not claim to detect visual/audio defects."""
    issues, notes = [], []
    if not clips and not layers: issues.append("No video clips are on the timeline.")
    for i, c in enumerate(clips):
        try:
            start, end = float(c.get("start", 0)), float(c.get("end", 0))
            if end <= start: issues.append(f"Clip {i+1}: source end is not after source start.")
            if not c.get("path") or not __import__("os").path.isfile(c.get("path", "")):
                issues.append(f"Clip {i+1}: media file is missing or unavailable.")
            if i and c.get("trans") and float(c.get("tdur", 0)) <= 0:
                notes.append(f"Clip {i+1}: transition has no positive duration; renderer may use a cut.")
        except (TypeError, ValueError):
            issues.append(f"Clip {i+1}: invalid timing values.")
    for i, layer in enumerate(layers):
        if float(layer.get("dur", 0) or 0) <= 0:
            notes.append(f"Layer {i+1}: zero or negative duration.")
    missing_audio = [s for s in sounds if s.get("path") and not __import__("os").path.isfile(s["path"])]
    if missing_audio: issues.append(f"{len(missing_audio)} audio asset(s) are missing.")
    return {"ok": not issues, "issues": issues, "notes": notes,
            "checks": ["timeline timing", "media file availability", "transition settings", "layer durations", "audio asset availability"],
            "limitations": ["This review does not replace listening to the mix or watching the exported video.",
                            "Black-frame, clipping, subtitle collision and synchronization analysis require a rendered-media scan."]}


def show_final_review(parent, report):
    from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QHBoxLayout
    d = QDialog(parent); d.setWindowTitle("Hulma · AI Director Final Review"); d.resize(620, 480)
    box = QVBoxLayout(d)
    box.addWidget(QLabel("Timeline integrity review"))
    status = "Ready for export checks" if report["ok"] else "Issues found — review before export"
    box.addWidget(QLabel(status))
    for heading, values in (("Issues", report["issues"]), ("Notes", report["notes"]), ("Checks", report["checks"]), ("Limitations", report["limitations"])):
        box.addWidget(QLabel(heading))
        label = QLabel("\n".join("• " + x for x in values) if values else "None")
        label.setWordWrap(True); box.addWidget(label)
    row = QHBoxLayout(); row.addStretch(); close = QPushButton("Close"); row.addWidget(close); box.addLayout(row); close.clicked.connect(d.accept)
    d.exec()
