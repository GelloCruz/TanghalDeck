"""Small, privacy-conscious project context for AI Director prompts.

Only editor-visible clip facts are included. Absolute file paths and media bytes
are deliberately excluded; project state remains stored in the existing .hulma file.
"""
from __future__ import annotations


def summarize_editor(ed, max_clips=40):
    clips = []
    for index, clip in enumerate(getattr(ed, "clips", [])[:max_clips], 1):
        media = clip.get("media", {})
        start, end = float(clip.get("start", 0)), float(clip.get("end", 0))
        item = {
            "index": index,
            "name": str(media.get("name", f"Clip {index}"))[:100],
            "duration_seconds": round(max(0.0, (end - start) / max(float(clip.get("speed", 1) or 1), .01)), 2),
            "has_audio": bool(media.get("audio", False)),
            "muted": bool(clip.get("mute", False)),
            "has_title": bool(clip.get("text")),
        }
        # The existing engine already measures these signals when media is loaded.
        for key in ("motion", "luma", "sharp"):
            values = media.get(key)
            try:
                item[key + "_average"] = round(float(values.mean()), 3) if len(values) else None
            except Exception:
                item[key + "_average"] = None
        clips.append(item)
    try:
        aspect = "9:16" if ed.aspect.currentIndex() == 1 else "16:9"
    except Exception:
        aspect = "unknown"
    return {
        "clip_count": len(getattr(ed, "clips", [])),
        "clips": clips,
        "aspect_ratio": aspect,
        "style": getattr(getattr(ed, "style_box", None), "currentText", lambda: "")(),
        "note": "These are metadata and basic signal measurements, not semantic visual recognition.",
    }


def prompt_context(ed):
    import json
    return json.dumps(summarize_editor(ed), ensure_ascii=False)
