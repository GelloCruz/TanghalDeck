"""AI Director planning: prompt construction, provider fallback and validation."""
from __future__ import annotations

import json
import re

import hulma_ai_runtime as runtime
import hulma_ai_schema as schema

SYSTEM_PROMPT = """You are Hulma AI Director, an assistant for a desktop video editor.
Convert the user's request into a JSON object with schema_version=1 and a steps array.
Return JSON only. Do not invent operations. Supported step names:
auto, silence, color, voice, stabilize, vertical, landscape, shorts, smartcut,
captions, pro, highlights, title, fade, mute, transition, filter, look, smooth, hook, edit.
Use value only when required: highlights uses duration in seconds; title uses text;
transition/smooth use fade, dissolve, wipe, slide, zoom or none; filter/look use a
short visual preset name. If the request cannot be performed by these tools, return
an empty steps array. Never return shell commands, file paths, code, URLs or API keys.
"""


def _extract_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return json.loads(text[start:end + 1])
    # Backward compatibility with older providers returning a bare array.
    start, end = text.find("["), text.rfind("]")
    if start >= 0 and end > start:
        return json.loads(text[start:end + 1])
    raise schema.PlanError("AI did not return a structured editing plan.")


def plan(prompt, cloud_steps=None, local=True):
    """Prefer a supplied existing cloud plan; fall back to local Ollama."""
    errors = []
    if cloud_steps is not None:
        try:
            return schema.validate_plan(cloud_steps), "Cloud AI"
        except schema.PlanError as exc:
            errors.append(f"Cloud plan rejected: {exc}")
    if local:
        try:
            text, provider = runtime.ollama_chat(prompt, SYSTEM_PROMPT)
            return schema.validate_plan(_extract_json(text)), provider
        except Exception as exc:
            errors.append(f"Local AI unavailable: {exc}")
    raise runtime.AIUnavailable(" ".join(errors) or "No AI provider is available.")
