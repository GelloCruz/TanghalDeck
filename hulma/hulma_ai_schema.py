"""Strict, versioned command contract for Hulma's AI Director.

AI output is treated as untrusted input. Only operations already implemented by
Hulma are accepted here; this module never executes editing operations.
"""
from __future__ import annotations

import json

import hulma_engine as engine

SCHEMA_VERSION = 1
ALLOWED = {
    "auto", "silence", "color", "voice", "stabilize", "vertical", "landscape",
    "shorts", "smartcut", "captions", "pro", "highlights", "title", "fade",
    "mute", "transition", "filter", "look", "smooth", "hook", "edit",
}
TRANSITIONS = {"fade", "dissolve", "wipe", "slide", "zoom", "none"}
# Transition codes that Pro Edit picks for "smooth".
SMOOTH = TRANSITIONS | {"zoomin", "slideleft", "wipeleft", "circleclose", "fadeblack", "fadewhite"}
MAX_STEPS = 40
MAX_TITLE = 180


class PlanError(ValueError):
    """Raised when a model returns an unsafe or unsupported editing plan."""


def validate_plan(value):
    """Return a normalized list of safe steps or raise PlanError."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError as exc:
            raise PlanError("AI response was not valid JSON.") from exc
    if isinstance(value, dict):
        if value.get("schema_version", SCHEMA_VERSION) != SCHEMA_VERSION:
            raise PlanError("Unsupported AI plan version.")
        value = value.get("steps")
    if not isinstance(value, list):
        raise PlanError("AI plan must be a list of editing steps.")
    if len(value) > MAX_STEPS:
        raise PlanError(f"AI plan is too long (maximum {MAX_STEPS} steps).")

    normalized = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise PlanError(f"Step {index + 1} is not an object.")
        action = str(item.get("do", "")).strip().lower()
        if action not in ALLOWED:
            raise PlanError(f"Unsupported operation in step {index + 1}: {action or '(empty)'}.")
        step = {"do": action}
        if "value" in item:
            val = item["value"]
            if action == "edit":                       # the value is an edit style, not a number
                val = str(val).strip()
                if val not in engine.STYLES:
                    raise PlanError(f"Step {index + 1} has an unknown edit style.")
            elif action == "highlights":
                try:
                    val = int(val)
                except (TypeError, ValueError):
                    raise PlanError(f"Step {index + 1} requires a whole-number duration.")
                if not 1 <= val <= 3600:
                    raise PlanError("Highlight duration must be between 1 and 3600 seconds.")
            elif action == "title":
                val = str(val).strip()
                if not val or len(val) > MAX_TITLE:
                    raise PlanError(f"Title must contain 1–{MAX_TITLE} characters.")
            elif action == "transition":
                val = str(val).strip().lower()
                if val not in TRANSITIONS:
                    raise PlanError("The requested transition is not supported.")
            elif action in {"filter", "look"}:
                val = str(val).strip()
                if len(val) > 80:
                    raise PlanError("Filter name is too long.")
            elif action == "smooth":
                val = str(val).strip().lower()
                if val not in SMOOTH:
                    raise PlanError("The requested transition is not supported.")
            else:
                # Do not allow nested data, paths, shell snippets, or executable payloads.
                if not isinstance(val, (str, int, float, bool)) and val is not None:
                    raise PlanError(f"Invalid value in step {index + 1}.")
                if isinstance(val, str) and len(val) > 180:
                    raise PlanError(f"Value in step {index + 1} is too long.")
            step["value"] = val
        normalized.append(step)
    return normalized


def to_json(steps):
    return json.dumps({"schema_version": SCHEMA_VERSION, "steps": validate_plan(steps)}, ensure_ascii=False)
