"""Milestones 27-30: export profiles, hardware guidance, version recovery and AI Director orchestration.
All operations are advisory or user-approved; project schema is not changed.
"""
import json, os, platform, shutil, time
from pathlib import Path


EXPORT_PROFILES = {
    "YouTube 16:9": {"aspect_index": 0, "ratio": "16:9", "target": "1920x1080"},
    "Shorts / Reels 9:16": {"aspect_index": 1, "ratio": "9:16", "target": "1080x1920"},
    "Square Social 1:1": {"aspect_index": 2, "ratio": "1:1", "target": "1080x1080"},
    "Portrait Social 4:5": {"aspect_index": 3, "ratio": "4:5", "target": "1080x1350"},
}


def hardware_report():
    report = {"platform": platform.platform(), "cpu_count": os.cpu_count() or 1,
              "ram_gb": None, "gpu": "Not detected", "ffmpeg": shutil.which("ffmpeg") or "Not found"}
    try:
        import psutil
        report["ram_gb"] = round(psutil.virtual_memory().total / (1024**3), 1)
    except Exception:
        pass
    try:
        import torch
        if torch.cuda.is_available():
            report["gpu"] = torch.cuda.get_device_name(0)
        else:
            report["gpu"] = "CUDA unavailable"
    except Exception:
        report["gpu"] = "GPU acceleration not confirmed (optional PyTorch check unavailable)"
    rec = []
    if report["ram_gb"] is not None and report["ram_gb"] < 8:
        rec.append("Use proxy media and close background applications; available RAM is limited.")
    elif report["ram_gb"] is not None and report["ram_gb"] < 16:
        rec.append("Prefer proxy media for 4K or multicamera projects.")
    else:
        rec.append("Use proxies for high-bitrate/4K footage when timeline playback drops frames.")
    if report["gpu"] in ("CUDA unavailable", "Not detected"):
        rec.append("Use CPU-safe rendering; GPU encoding will depend on the installed FFmpeg build.")
    else:
        rec.append("GPU detected; confirm the FFmpeg encoder is supported before relying on GPU export.")
    if report["ffmpeg"] == "Not found":
        rec.append("FFmpeg was not found on PATH; verify the application's bundled FFmpeg.")
    return report, rec


def project_report(clips, layers, sounds):
    issues, notes = [], []
    if not clips:
        issues.append("No video clips are on the timeline.")
    for i, c in enumerate(clips):
        path = c.get("path", "")
        if path and not os.path.exists(path):
            issues.append(f"Clip {i+1}: source media is missing ({os.path.basename(path)}).")
        try:
            if float(c.get("end", 0)) <= float(c.get("start", 0)):
                issues.append(f"Clip {i+1}: invalid clip duration.")
        except Exception:
            issues.append(f"Clip {i+1}: unreadable timing values.")
    for kind, items in (("layer", layers), ("audio asset", sounds)):
        for i, item in enumerate(items):
            path = item.get("path", "")
            if path and not os.path.exists(path):
                issues.append(f"{kind.title()} {i+1}: missing file ({os.path.basename(path)}).")
    if clips and not issues:
        notes.append("Timeline source paths and clip timing passed basic checks.")
    if len(clips) > 1:
        notes.append(f"{len(clips)} clips are present; review pacing and transitions in playback.")
    return {"issues": issues, "notes": notes, "clip_count": len(clips),
            "layer_count": len(layers), "sound_count": len(sounds)}


def master_director_report(editor):
    timeline = project_report(editor.clips, editor.layers, editor.sounds)
    hardware, performance = hardware_report()
    duration = 0.0
    try:
        duration = sum(max(0.0, float(c.get("end", 0))-float(c.get("start", 0))) for c in editor.clips)
    except Exception:
        pass
    recommendations = list(performance)
    if not editor.clips:
        recommendations.insert(0, "Import footage before asking the AI Director to build a production plan.")
    else:
        recommendations.insert(0, "Review the scene analysis/storyboard, then approve the first-cut or editorial suggestions.")
        if duration > 600:
            recommendations.append("Long source timeline: consider proxy media and split exports into review stages.")
    return {"timeline": timeline, "hardware": hardware, "recommendations": recommendations,
            "estimated_source_seconds": round(duration, 1),
            "status": "Needs attention" if timeline["issues"] else "Ready for editorial review"}


def save_version(project_path, max_versions=30):
    path = Path(project_path) if project_path else None
    if not path or not path.is_file():
        raise FileNotFoundError("Save the .hulma project first, then create a version snapshot.")
    folder = path.parent / (path.stem + "_versions")
    folder.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    target = folder / f"{path.stem}_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    files = sorted(folder.glob(f"*{path.suffix}"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[max_versions:]:
        try: old.unlink()
        except OSError: pass
    return target


def list_versions(project_path):
    path = Path(project_path) if project_path else None
    if not path:
        return []
    folder = path.parent / (path.stem + "_versions")
    if not folder.is_dir():
        return []
    return sorted(folder.glob(f"*{path.suffix}"), key=lambda p: p.stat().st_mtime, reverse=True)


def restore_version(version_path, project_path):
    source, target = Path(version_path), Path(project_path)
    if not source.is_file() or not target:
        raise FileNotFoundError("The selected version or current project path is unavailable.")
    # Keep a safety copy before replacing the current project file.
    if target.exists():
        safety = target.with_name(target.stem + "_before_restore_" + time.strftime("%Y%m%d_%H%M%S") + target.suffix)
        shutil.copy2(target, safety)
    shutil.copy2(source, target)
    return target


def build_director_blueprint(editor):
    """Build a non-destructive, project-wide editorial blueprint from real timeline data.

    The report distinguishes measured technical signals from semantic scene meaning.
    It never edits clips, audio, markers, or export settings.
    """
    clips = list(getattr(editor, "clips", []) or [])
    sounds = list(getattr(editor, "sounds", []) or [])
    layers = list(getattr(editor, "layers", []) or [])
    markers = list(getattr(editor, "scenes", []) or [])
    beats, cursor, motion_values = [], 0.0, []
    for index, clip in enumerate(clips):
        try:
            source_start = float(clip.get("start", 0))
            source_end = float(clip.get("end", 0))
            speed = max(.05, float(clip.get("speed", 1) or 1))
            duration = max(0.0, (source_end - source_start) / speed)
        except (TypeError, ValueError):
            source_start = source_end = duration = 0.0
            speed = 1.0
        media = clip.get("media") or {}
        rate = max(.01, float(media.get("rate", 1) or 1))
        motion = media.get("motion")
        luma = media.get("luma")
        def mean_signal(values):
            try:
                a = max(0, int(source_start * rate)); b = max(a + 1, int(source_end * rate))
                part = values[a:b]
                return float(part.mean()) if len(part) else None
            except Exception:
                return None
        motion_mean, luma_mean = mean_signal(motion), mean_signal(luma)
        if motion_mean is not None:
            motion_values.append(motion_mean)
        name = media.get("name") or os.path.basename(str(clip.get("path", ""))) or f"Clip {index+1}"
        if index == 0:
            role = "Opening / establish context"
        elif index == len(clips) - 1:
            role = "Closing / resolution"
        elif motion_mean is not None and motion_mean >= 18:
            role = "High-energy action / potential peak"
        elif motion_mean is not None and motion_mean <= 5:
            role = "Breathing room / reflective beat"
        else:
            role = "Development / supporting beat"
        if motion_mean is None:
            energy = "Not measured"
        elif motion_mean >= 18:
            energy = "High"
        elif motion_mean >= 7:
            energy = "Medium"
        else:
            energy = "Low"
        if index == 0:
            transition = "Start clean; establish the visual"
        elif energy == "High":
            transition = "Prefer a direct cut to retain momentum"
        elif role.startswith("Closing") or role.startswith("Breathing"):
            transition = "Consider a gentle fade"
        else:
            transition = "Use a clean cut; add a fade only for a clear tonal shift"
        beats.append({"index": index + 1, "name": name, "timeline_start": round(cursor, 2),
                      "timeline_end": round(cursor + duration, 2), "duration": round(duration, 2),
                      "role": role, "energy": energy, "motion": motion_mean,
                      "brightness": luma_mean, "transition": transition,
                      "source_start": source_start, "source_end": source_end})
        cursor += duration

    audio = []
    for sound in sounds:
        try:
            start = float(sound.get("at", 0)); duration = max(0.0, float(sound.get("dur", 0)) / max(.05, float(sound.get("speed", 1) or 1)))
        except (TypeError, ValueError):
            continue
        audio.append({"kind": str(sound.get("kind", "custom")).lower(), "start": start,
                      "end": start + duration, "path": sound.get("path", "")})
    audio_summary = {}
    for kind in ("music", "voice", "sfx", "custom"):
        items = [x for x in audio if x["kind"] == kind]
        audio_summary[kind] = {"count": len(items), "coverage_end": round(max((x["end"] for x in items), default=0), 2)}

    project_duration = max(cursor, max((float(x.get("start", 0)) + float(x.get("dur", 0)) for x in layers), default=0.0),
                           max((x["end"] for x in audio), default=0.0))
    recommendations = []
    if not clips:
        recommendations.append("Add video clips to the timeline before building a story arc.")
    else:
        if len(clips) == 1:
            recommendations.append("Only one timeline clip is present; consider adding a distinct establishing shot, detail, and closing shot if those moments exist in your footage.")
        if audio_summary["music"]["count"] == 0:
            recommendations.append("No Music-lane clip detected. If this is a montage or recap, consider a licensed music bed that supports the intended emotion.")
        if audio_summary["voice"]["count"] == 0 and audio_summary["sfx"]["count"] == 0:
            recommendations.append("No Voiceover or Sound Effects lane clips detected. Check whether natural dialogue, ambience, or key event sounds should remain audible.")
        if project_duration > cursor + 1.0:
            recommendations.append(f"Audio/visual layers extend about {project_duration-cursor:.1f}s beyond the video sequence; review the ending and fade-out.")
        if audio_summary["music"]["count"] and audio_summary["music"]["coverage_end"] < cursor - 1.0:
            recommendations.append("Music ends before the video sequence. Extend or fade the music intentionally, or let the ending breathe without music.")
        if len(markers) == 0 and len(clips) >= 4:
            recommendations.append("No named scene markers found. Add markers at story changes to make later revisions easier.")
        if motion_values and max(motion_values) - min(motion_values) < 2.0 and len(clips) >= 4:
            recommendations.append("Measured motion is relatively uniform across clips; review shot-size and energy variety manually.")
        if not recommendations:
            recommendations.append("The basic story and audio coverage look structurally balanced. Watch the full sequence and confirm emotional intent before export.")

    arc = " → ".join(dict.fromkeys(x["role"].split(" /")[0] for x in beats)) if beats else "No story arc yet"
    return {"beats": beats, "audio": audio_summary, "recommendations": recommendations,
            "scene_markers": len(markers), "timeline_seconds": round(cursor, 2),
            "project_seconds": round(project_duration, 2), "arc": arc,
            "measurement_note": "Energy labels use available motion measurements only. They do not identify people, actions, spoken meaning, or emotional intent.",
            "layer_count": len(layers)}


def show_director_blueprint(parent, report, hardware=None):
    """Display the project-wide plan as a review-only dialog."""
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
        QTabWidget, QWidget, QTableWidget, QTableWidgetItem, QHeaderView,
        QTextEdit, QPushButton)
    dialog = QDialog(parent)
    dialog.setWindowTitle("Hulma · AI Director Master Blueprint")
    dialog.resize(1040, 700)
    root = QVBoxLayout(dialog)
    summary = QLabel(f"Story arc: {report['arc']}\nVideo sequence: {report['timeline_seconds']:.1f}s · Full project: {report['project_seconds']:.1f}s · Scene markers: {report['scene_markers']}")
    summary.setWordWrap(True); root.addWidget(summary)
    tabs = QTabWidget(); root.addWidget(tabs, 1)
    story = QWidget(); story_layout = QVBoxLayout(story)
    table = QTableWidget(len(report["beats"]), 6)
    table.setHorizontalHeaderLabels(["# / Clip", "Timeline", "Duration", "Story role", "Energy", "Editorial direction"])
    table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
    table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
    for row, beat in enumerate(report["beats"]):
        values = [f"{beat['index']}. {beat['name']}", f"{beat['timeline_start']:.1f}–{beat['timeline_end']:.1f}s",
                  f"{beat['duration']:.1f}s", beat["role"], beat["energy"], beat["transition"]]
        for col, value in enumerate(values): table.setItem(row, col, QTableWidgetItem(str(value)))
    story_layout.addWidget(table); tabs.addTab(story, "Story & Pacing")
    audio = QWidget(); audio_layout = QVBoxLayout(audio)
    audio_text = QTextEdit(); audio_text.setReadOnly(True)
    audio_lines = [f"{kind.title()}: {value['count']} clip(s), coverage to {value['coverage_end']:.1f}s" for kind, value in report["audio"].items()]
    audio_text.setPlainText("\n".join(audio_lines) + "\n\nAudio review checklist:\n• Listen for dialogue clarity and consistent loudness.\n• Check music level under speech.\n• Confirm sound effects support the action rather than distract.\n• Check the final fade and any audio extending beyond the picture.")
    audio_layout.addWidget(audio_text); tabs.addTab(audio, "Audio Direction")
    review = QWidget(); review_layout = QVBoxLayout(review)
    review_text = QTextEdit(); review_text.setReadOnly(True)
    hardware = hardware or {}
    review_text.setPlainText("DIRECTOR RECOMMENDATIONS\n\n" + "\n".join("• " + x for x in report["recommendations"]) +
        "\n\nHARDWARE / EXPORT\n" + f"• CPU threads: {hardware.get('cpu_count', 'Unknown')}\n• RAM: {hardware.get('ram_gb', 'Unknown')} GB\n• GPU: {hardware.get('gpu', 'Unknown')}\n• FFmpeg: {hardware.get('ffmpeg', 'Unknown')}\n\nLIMITATIONS\n" + report["measurement_note"] + "\nThis is an advisory blueprint. No timeline edits, media changes, or export settings were applied.")
    review_layout.addWidget(review_text); tabs.addTab(review, "Review & Risks")
    buttons = QHBoxLayout(); buttons.addStretch(); close = QPushButton("Close"); close.clicked.connect(dialog.accept); buttons.addWidget(close); root.addLayout(buttons)
    dialog.exec()
