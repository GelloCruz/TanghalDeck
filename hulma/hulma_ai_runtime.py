"""Hulma local/cloud AI runtime and Ollama model manager.

No Qt dependency. Network calls are limited to the configured local Ollama
server or explicitly configured cloud-compatible endpoints.
"""
from __future__ import annotations
import json, os, shutil, subprocess, urllib.error, urllib.parse, urllib.request

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_TEXT_MODELS = ("qwen3.5:4b", "qwen3.5:1.5b", "qwen2.5:3b")
DEFAULT_VISION_MODELS = ("qwen2.5vl:3b", "qwen2.5vl:7b", "llava:7b")

class AIUnavailable(RuntimeError):
    pass


def base_url(value=None):
    return (value or os.environ.get("HULMA_OLLAMA_URL") or DEFAULT_OLLAMA_URL).rstrip("/")


def _request(url, payload=None, headers=None, timeout=60, method=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers or {}, method=method or ("GET" if payload is None else "POST"))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        raise AIUnavailable(f"Cannot reach AI service at {url}: {exc}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise AIUnavailable("AI provider returned invalid JSON.") from exc


def ollama_status(base=None):
    try:
        data = _request(base_url(base) + "/api/version", timeout=3)
        return {"available": True, "version": data.get("version", "unknown"), "url": base_url(base)}
    except Exception as exc:
        return {"available": False, "version": "", "url": base_url(base), "error": str(exc)}


def start_ollama():
    """Try to launch Ollama only when its CLI is installed; never block startup."""
    exe = shutil.which("ollama")
    if not exe:
        raise AIUnavailable("Ollama is not installed or 'ollama' is not on PATH.")
    try:
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as exc:
        raise AIUnavailable(f"Could not start Ollama: {exc}") from exc
    return True


def ollama_tags(base=None):
    result = _request(base_url(base) + "/api/tags", timeout=8)
    return [item.get("name", "") for item in result.get("models", []) if item.get("name")]


def ollama_model_details(model, base=None):
    return _request(base_url(base) + "/api/show", {"name": model}, timeout=15)


def pull_model(model, base=None, progress=None):
    """Pull model with streaming progress callback(dict); raises on daemon errors."""
    if not model or not str(model).strip():
        raise ValueError("Choose a model name first.")
    payload = json.dumps({"name": str(model).strip(), "stream": True}).encode()
    req = urllib.request.Request(base_url(base) + "/api/pull", data=payload,
                                 headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=3600) as response:
            for raw in response:
                if not raw.strip():
                    continue
                item = json.loads(raw.decode("utf-8"))
                if item.get("error"):
                    raise AIUnavailable(item["error"])
                if progress:
                    total, done = int(item.get("total") or 0), int(item.get("completed") or 0)
                    progress({"status": item.get("status", "Downloading"), "total": total,
                              "completed": done, "percent": int(done * 100 / total) if total else None})
    except (OSError, urllib.error.URLError, TimeoutError) as exc:
        raise AIUnavailable(f"Model download failed: {exc}") from exc
    return True


def delete_model(model, base=None):
    _request(base_url(base) + "/api/delete", {"name": model}, timeout=30)
    return True


def choose_text_model(installed=None):
    installed = installed if installed is not None else ollama_tags()
    normalized = {name.lower() for name in installed}
    configured = os.environ.get("HULMA_LOCAL_MODEL", "").strip()
    if configured and configured.lower() in normalized:
        return configured
    for candidate in DEFAULT_TEXT_MODELS:
        if candidate.lower() in normalized:
            return candidate
    text_models = [name for name in installed if not any(x in name.lower() for x in ("vl", "llava", "vision", "minicpm-v"))]
    if text_models:
        return text_models[0]
    raise AIUnavailable("No local text model is installed. Install Qwen 3.5 4B from the Local AI panel.")


def ollama_chat(prompt, system, model=None, base=None, timeout=180, inference=None, history=None):
    installed = None
    if not model:
        installed = ollama_tags(base)
        model = choose_text_model(installed)
    inference = inference or os.environ.get("HULMA_INFERENCE_MODE", "auto")
    options = {"temperature": 0.2}
    if inference == "cpu":
        options["num_gpu"] = 0
    elif inference == "gpu":
        options["num_gpu"] = 999
    result = _request(base_url(base) + "/api/chat", {
        "model": model, "stream": False, "think": False,
        "messages": [{"role": "system", "content": system}, *(history or []), {"role": "user", "content": prompt}],
        "options": options,
    }, timeout=timeout)
    content = result.get("message", {}).get("content", "")
    if not content:
        raise AIUnavailable("Local model returned an empty response.")
    return content, f"Ollama ({model})"


def openai_compatible_chat(prompt, system, *, base_url, api_key, model, timeout=60):
    if not base_url or not model:
        raise AIUnavailable("Cloud provider is not configured.")
    url = base_url.rstrip("/")
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    headers = {"content-type": "application/json"}
    if api_key:
        headers["authorization"] = f"Bearer {api_key}"
    result = _request(url, {"model": model, "temperature": 0.2,
                            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]},
                      headers=headers, timeout=timeout)
    try:
        return result["choices"][0]["message"]["content"], model
    except (KeyError, IndexError, TypeError) as exc:
        raise AIUnavailable("Cloud provider returned an unexpected response.") from exc
