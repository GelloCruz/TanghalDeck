"""Lightweight, offline visual analysis for Hulma AI Director.

Uses the low-resolution frames already decoded by hulma_engine.load_media. It
never changes the timeline and does not require a GPU or extra ML packages.
The output is deliberately explicit about what is measured versus inferred.
"""
from __future__ import annotations

import math


def _mean(values, start, end, rate):
    a = max(0, int(start * rate))
    b = min(len(values), max(a + 1, int(end * rate)))
    chunk = values[a:b]
    try:
        return float(chunk.mean()) if len(chunk) else 0.0
    except Exception:
        return 0.0


def _scene_boundaries(media, start, end, max_scenes=12):
    rate = float(media.get("rate", 1) or 1)
    frames = media.get("frames")
    if frames is None or len(frames) < 2:
        return [start, end]
    # Histogram distance is more robust than raw pixel differences to small camera motion.
    import numpy as np
    step = max(1, int(rate * 0.45))
    first, last = max(1, int(start * rate)), min(len(frames), int(end * rate))
    candidates = []
    previous = None
    for idx in range(first, last, step):
        frame = frames[idx]
        hist = np.concatenate([np.histogram(frame[:, :, channel], bins=16, range=(0, 256))[0].astype(float) / frame.shape[0] / frame.shape[1]
                               for channel in range(3)])
        if previous is not None:
            distance = float(np.abs(hist - previous).sum() / 2)
            if distance >= 0.48:
                candidates.append((idx / rate, distance))
        previous = hist
    # Keep strongest candidates and enforce a minimum scene length.
    chosen = []
    for point, strength in sorted(candidates, key=lambda item: item[1], reverse=True):
        if point - start < 1.0 or end - point < 1.0:
            continue
        if all(abs(point - old) >= 1.5 for old in chosen):
            chosen.append(point)
        if len(chosen) >= max_scenes - 1:
            break
    return [start, *sorted(chosen), end]


def analyze_media(media, start=0.0, end=None, max_scenes=12):
    """Return scene-level measurements and conservative editorial suggestions."""
    import numpy as np
    duration = float(media.get("dur", 0) or 0)
    start = max(0.0, float(start))
    end = min(duration, float(end if end is not None else duration))
    if end <= start:
        raise ValueError("The selected clip has no analyzable duration.")
    rate = float(media.get("rate", 1) or 1)
    boundaries = _scene_boundaries(media, start, end, max_scenes=max_scenes)
    scenes = []
    for number, (a, b) in enumerate(zip(boundaries, boundaries[1:]), 1):
        motion = _mean(media.get("motion", ()), a, b, rate)
        luma = _mean(media.get("luma", ()), a, b, rate)
        sharp = _mean(media.get("sharp", ()), a, b, rate)
        spread = _mean(media.get("spread", ()), a, b, rate)
        # Scores are relative technical indicators, not semantic quality judgements.
        brightness = "dark" if luma < 45 else "bright" if luma > 205 else "balanced"
        movement = "high movement" if motion > 18 else "moderate movement" if motion > 7 else "low movement"
        detail = "soft/low detail" if sharp < 5 else "clearer detail"
        scenes.append({
            "scene": number, "start": round(a, 2), "end": round(b, 2),
            "duration": round(b - a, 2), "brightness": brightness,
            "movement": movement, "detail": detail,
            "motion_score": round(motion, 2), "brightness_score": round(luma, 1),
            "detail_score": round(sharp, 2), "contrast_score": round(spread, 2),
        })
    return {
        "file": str(media.get("name", "Video")),
        "duration": round(end - start, 2),
        "scene_count": len(scenes),
        "scenes": scenes,
        "analysis_type": "offline visual measurements",
        "limitations": "This analysis detects visual changes and technical signals. It does not identify people, objects, actions, or spoken meaning.",
    }


def format_report(report):
    lines = [f"Visual scan: {report['file']} — {report['scene_count']} likely scenes ({report['duration']:.1f}s)"]
    for scene in report["scenes"]:
        lines.append(
            f"Scene {scene['scene']} · {scene['start']:.1f}–{scene['end']:.1f}s · "
            f"{scene['brightness']}, {scene['movement']}, {scene['detail']}"
        )
    lines.append("Note: technical visual measurements only; no object/person recognition.")
    return lines
