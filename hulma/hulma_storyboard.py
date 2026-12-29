"""AI-assisted storyboard generation for Hulma. Analysis is read-only until Apply."""
from __future__ import annotations
import base64, math


def _metric(media, key, start, end):
    values = media.get(key, ())
    rate = float(media.get('rate', 1) or 1)
    a, b = max(0, int(start * rate)), min(len(values), max(1, int(end * rate)))
    chunk = values[a:b]
    try:
        return float(chunk.mean()) if len(chunk) else 0.0
    except Exception:
        return 0.0


def _highlight(scene, media):
    motion = _metric(media, 'motion', scene['start'], scene['end'])
    sharp = _metric(media, 'sharp', scene['start'], scene['end'])
    luma = _metric(media, 'luma', scene['start'], scene['end'])
    spread = _metric(media, 'spread', scene['start'], scene['end'])
    # Relative technical score only; the model's scene semantics add a small editorial signal.
    technical = min(1.0, motion / 24.0) * .35 + min(1.0, sharp / 18.0) * .30
    technical += (1.0 - min(1.0, abs(luma - 128) / 128)) * .20
    technical += min(1.0, spread / 70.0) * .15
    words = ' '.join(scene.get(k, '') if isinstance(scene.get(k), str) else ' '.join(scene.get(k, []))
                     for k in ('description', 'actions', 'visual_notes')).lower()
    semantic = .12 if any(w in words for w in ('smil', 'laugh', 'sing', 'dance', 'cheer', 'wave', 'perform', 'celebrat', 'embrac')) else 0
    score = max(0.0, min(1.0, technical + semantic))
    scene['highlight_score'] = round(score * 100)
    scene['highlight_reason'] = 'Higher visual activity/detail' if technical >= .45 else 'Useful contextual moment'
    return scene


def _story_role(scene):
    text = ' '.join([scene.get('description', ''), scene.get('setting', ''),
                     ' '.join(scene.get('actions', [])), ' '.join(scene.get('objects', []))]).lower()
    if any(x in text for x in ('wide shot', 'crowd', 'group', 'stage', 'venue', 'room', 'outdoor')):
        return 0
    if any(x in text for x in ('speaking', 'singing', 'playing', 'working', 'dancing', 'performing', 'walking')):
        return 1
    if any(x in text for x in ('close-up', 'close up', 'face', 'detail', 'hands', 'instrument')):
        return 2
    return 1


def build_storyboard(jobs, model=None, segment_seconds=7.0, max_segments=18, progress=None):
    """jobs: list of (clip_index, clip_dict); returns sampled, described storyboard cards."""
    from hulma_ai_vision import extract_frame, describe_frame
    cards = []
    total = 0                                   # how many moments will be looked at, for the percent
    for _, clip in jobs:
        span = float(clip.get('end', (clip.get('media') or {}).get('dur', 0))) - float(clip.get('start', 0))
        if span > 0:
            total += max(1, min(8, int(math.ceil(span / segment_seconds))))
    total = max(1, min(total, max_segments))
    for clip_index, clip in jobs:
        media = clip.get('media') or {}
        path = media.get('path') or clip.get('path')
        start, end = float(clip.get('start', 0)), float(clip.get('end', media.get('dur', 0)))
        if not path or end <= start:
            continue
        count = max(1, min(8, int(math.ceil((end - start) / segment_seconds))))
        # For long footage, cap total sampling while preserving coverage across the whole clip.
        if len(cards) + count > max_segments:
            count = max(1, max_segments - len(cards))
        if count <= 0:
            break
        width = (end - start) / count
        for n in range(count):
            a, b = start + n * width, start + (n + 1) * width
            t = (a + b) / 2
            if progress:
                progress(f'Analyzing {media.get("name", "video")}: moment {n+1}/{count} at {t:.1f}s… {min(99, len(cards) * 100 // total)}%')
            thumb = extract_frame(path, t, max_width=480)
            desc = describe_frame(thumb, model=model, timestamp=t)
            card = {
                'clip_index': clip_index, 'path': path, 'start': round(a, 3), 'end': round(b, 3),
                'representative_time': round(t, 3), 'thumbnail': thumb,
                'description': desc.get('description', ''), 'people': desc.get('people', []),
                'objects': desc.get('objects', []), 'actions': desc.get('actions', []),
                'setting': desc.get('setting', ''), 'visual_notes': desc.get('visual_notes', ''),
                'confidence': desc.get('confidence', 'low'), 'selected': True,
            }
            _highlight(card, media)
            card['story_role'] = _story_role(card)
            cards.append(card)
        if len(cards) >= max_segments:
            break
    # Suggest a narrative arc: establishing/context, action, then close/detail moments.
    # Stable ordering keeps the original chronology within each role.
    suggested = sorted(cards, key=lambda c: (c['story_role'], c['representative_time']))
    for index, card in enumerate(suggested, 1):
        card['suggested_position'] = index
    return {'cards': cards, 'suggested_order': suggested, 'model': model or 'local vision model'}


# Dialog is imported lazily so the analysis module remains usable in headless tests.
def show_storyboard_dialog(parent, storyboard):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPixmap, QIcon
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem,
        QLabel, QPushButton, QSplitter, QTextEdit, QAbstractItemView, QCheckBox)
    dialog = QDialog(parent)
    dialog.setWindowTitle('Hulma · AI Storyboard Preview')
    dialog.resize(940, 650)
    layout = QVBoxLayout(dialog)
    intro = QLabel('Review the suggested sequence. Drag cards to reorder, uncheck moments to omit them, then Apply to timeline.')
    intro.setWordWrap(True); layout.addWidget(intro)
    splitter = QSplitter(); layout.addWidget(splitter, 1)
    listing = QListWidget(); listing.setIconSize(__import__('PySide6.QtCore', fromlist=['QSize']).QSize(150, 84))
    listing.setDragDropMode(QAbstractItemView.InternalMove); listing.setDefaultDropAction(Qt.MoveAction)
    listing.setStyleSheet('QListWidget::item { padding:8px; min-height:94px; }')
    details = QTextEdit(); details.setReadOnly(True)
    splitter.addWidget(listing); splitter.addWidget(details); splitter.setSizes([490, 420])
    cards = storyboard['suggested_order']
    for card in cards:
        raw = base64.b64decode(card['thumbnail'])
        pix = QPixmap(); pix.loadFromData(raw, 'JPG')
        title = f"{card['start']:.1f}–{card['end']:.1f}s  ·  Highlight {card['highlight_score']}%"
        item = QListWidgetItem(QIcon(pix), title + '\n' + card['description'][:105])
        item.setData(Qt.UserRole, card)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
        item.setCheckState(Qt.Checked)
        listing.addItem(item)
    def selected_card(item):
        c = item.data(Qt.UserRole)
        details.setPlainText(
            f"{c['start']:.2f}s – {c['end']:.2f}s\n\n{c['description']}\n\n"
            f"People: {', '.join(c['people']) or 'Not clearly identified'}\n"
            f"Objects: {', '.join(c['objects']) or 'Not identified'}\n"
            f"Actions: {', '.join(c['actions']) or 'Not identified'}\n"
            f"Setting: {c['setting'] or 'Unclear'}\nConfidence: {c['confidence']}\n\n"
            f"Highlight score: {c['highlight_score']}%\n{c['highlight_reason']}\n\n"
            'Highlight scores are heuristic suggestions, not objective measures of importance.')
    listing.currentItemChanged.connect(lambda current, previous: selected_card(current) if current else None)
    if listing.count():
        listing.setCurrentRow(0)
    buttons = QHBoxLayout(); layout.addLayout(buttons)
    note = QLabel('No timeline changes are made until you click Apply.')
    buttons.addWidget(note); buttons.addStretch()
    cancel = QPushButton('Cancel'); apply = QPushButton('Apply to timeline')
    apply.setObjectName('primary')
    buttons.addWidget(cancel); buttons.addWidget(apply)
    cancel.clicked.connect(dialog.reject)
    apply.clicked.connect(dialog.accept)
    if dialog.exec() != QDialog.Accepted:
        return None
    result = []
    for i in range(listing.count()):
        item = listing.item(i)
        if item.checkState() == Qt.Checked:
            result.append(item.data(Qt.UserRole))
    return result
