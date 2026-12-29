"""Non-destructive production analysis helpers for Hulma milestones 17-20."""
from __future__ import annotations
import os
import numpy as np


def _clip_name(clip):
    media = clip.get('media') or {}
    return media.get('name') or os.path.basename(clip.get('path', '')) or 'Unknown media'


def take_score(clip):
    """Rank a take using available picture clarity, exposure, motion and audio readings."""
    media = clip.get('media') or {}
    a, b = float(clip.get('start', 0)), float(clip.get('end', 0))
    rate = max(.01, float(media.get('rate', 1) or 1))
    def mean(key, default=0.0):
        values = media.get(key)
        if values is None or len(values) == 0:
            return default
        part = np.asarray(values)[max(0, int(a*rate)):max(1, int(b*rate))]
        return float(np.mean(part)) if part.size else default
    sharp, motion, luma = mean('sharp'), mean('motion'), mean('luma', 120)
    audio = np.asarray(media.get('env', []), dtype=float)
    audio_score = 0.0
    if audio.size:
        rms = float(np.mean(audio))
        audio_score = min(rms * 5, 1.0)
    # Normalize the measurements to a conservative 0-100 heuristic score.
    clarity = min(sharp / 14.0, 1.0)
    exposure = max(0.0, 1.0 - abs(luma - 120.0) / 120.0)
    motion_score = min(motion / 18.0, 1.0)
    return round(100 * (.42*clarity + .28*exposure + .18*motion_score + .12*audio_score), 1)


def rank_takes(clips):
    rows = []
    for index, clip in enumerate(clips):
        rows.append({'index': index, 'name': _clip_name(clip), 'score': take_score(clip),
                     'duration': max(0.0, float(clip.get('end', 0))-float(clip.get('start', 0)))})
    return sorted(rows, key=lambda row: row['score'], reverse=True)


def audio_report(clips):
    rows = []
    for index, clip in enumerate(clips):
        media = clip.get('media') or {}
        env = np.asarray(media.get('env', []), dtype=float)
        if not media.get('audio') or not env.size:
            continue
        a, b = float(clip.get('start', 0)), float(clip.get('end', 0))
        rate = 20.0  # engine.ENV_RATE: audio envelope samples per second
        part = env[max(0, int(a*rate)):max(1, int(b*rate))]
        if not part.size:
            continue
        rms = float(np.sqrt(np.mean(part**2)))
        peak = float(np.max(part))
        quiet = float(np.mean(part < .012))
        rows.append({'index': index, 'name': _clip_name(clip), 'rms': rms,
                     'peak': peak, 'quiet': quiet,
                     'needs_cleanup': rms < .035 or peak > .96 or quiet > .45})
    return rows


def color_recommendations(clips, style):
    """Return per-clip grading values from the editor's existing measured-media engine."""
    import hulma_engine as engine
    # engine.grade expects the numeric look profile, not its display label.
    # Passing "Cinematic" (etc.) raised TypeError, which the old broad except
    # silently swallowed and made every clip appear unmeasurable.
    profile = engine.STYLES.get(style, style) if isinstance(style, str) else style
    if not isinstance(profile, dict):
        return []
    result = []
    for index, clip in enumerate(clips):
        try:
            values = engine.grade(clip, profile)
            result.append({'index': index, 'name': _clip_name(clip), 'values': values})
        except Exception:
            continue
    return result


def format_caption_layers(layers, scale=1.0, y=330.0):
    """Apply consistent, editable formatting only to auto-generated caption layers."""
    changed = 0
    for layer in layers:
        if layer.get('kind') == 'text' and layer.get('auto'):
            layer['scale'] = float(scale)
            layer['y'] = float(y)
            changed += 1
    return changed
