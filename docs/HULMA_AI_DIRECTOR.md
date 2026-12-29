# Hulma AI Director foundation

This upgrade adds a provider/runtime boundary without replacing the existing
Hulma editor, editing engine, timeline, undo/redo, or `.hulma` project format.

## New modules

- `hulma_ai_schema.py`: versioned allowlist and validation for model-generated steps.
- `hulma_ai_runtime.py`: local Ollama adapter and reusable OpenAI-compatible adapter.
- `hulma_ai_director.py`: AI Director prompt and structured response parsing.
- `hulma_hardware.py`: optional NVIDIA/RAM discovery and conservative model suggestions.
- `hulma_ai_memory.py`: path-free summary of current project clips for prompt context.

## Provider order

1. Existing configured cloud providers (Gemini, Groq, Claude), preserving the
   project's current environment-variable configuration.
2. Local Ollama at `http://127.0.0.1:11434`.
3. Existing keyword parser as a compatibility fallback.

Set `HULMA_OLLAMA_URL` to override the local Ollama URL and
`HULMA_LOCAL_MODEL` to choose a local model. The model must already be installed
in Ollama. The app does not download models automatically in this milestone.

## Safety and compatibility

- Model output is validated against a strict allowlist before it reaches the editor.
- The user must approve the proposed steps before the existing execution queue runs.
- AI planning does not alter `.hulma` serialization or existing clip data.
- Hardware probing is best-effort; missing `nvidia-smi`, PyTorch, or `psutil`
  does not prevent normal editor startup.
- Project context excludes absolute file paths and media bytes.

## Current limitation

This is the AI Director foundation, not full semantic video understanding. The
context includes clip names, durations, audio presence and existing signal
measurements. Actual frame-level visual understanding and generated storyboard
thumbnails are a subsequent milestone.


## Local AI scene understanding

The **Understand scenes (Local AI)** command uses Ollama's multimodal `/api/chat` endpoint. It extracts one representative frame from each detected scene with the bundled FFmpeg executable, then asks a local vision model to describe visible people, objects, actions, setting, and visual notes. The command is read-only: it does not change the timeline.

The existing text model (for example `qwen3.5:4b`) is not necessarily a vision model. Install a supported vision model separately in PowerShell:

```powershell
ollama pull qwen2.5vl:3b
```

Then restart or reopen Hulma and choose **Understand scenes (Local AI)**. Ollama must be running at `http://127.0.0.1:11434`. To override the model, set `HULMA_VISION_MODEL` to an installed multimodal model name. To use a custom Ollama server, set `HULMA_OLLAMA_URL`.

For responsiveness, the first version analyzes at most 12 representative scenes per request, and at most five per source video. It uses a worker thread so the editor remains interactive. Descriptions are model interpretations of single frames, not verified facts or full-motion understanding; review them before making editorial decisions. No footage is uploaded to a cloud provider by this feature.


## AI Storyboard Generator

The **Generate AI Storyboard** action samples representative moments from each timeline video (normally about seven seconds per card, capped to keep analysis manageable), extracts thumbnails, and asks the configured local Ollama vision model to describe each moment. It adds a heuristic highlight score based on measured movement, detail, brightness, and visual spread; the score is a suggestion, not an objective judgement.

The preview dialog shows thumbnails, timestamps, descriptions, detected people/objects/actions, confidence, and highlight notes. Drag cards to reorder them and uncheck cards to omit them. The timeline is not changed until **Apply to timeline** is pressed. Applying creates source-time clip ranges and records an undo snapshot, so Ctrl+Z restores the previous timeline.

For a continuous recording, the generator samples evenly spaced moments even when there are no camera cuts. The suggested order uses conservative visual-role heuristics (context/establishing moments before action/detail moments); review and adjust the order before applying. It does not claim that the heuristic order is the only correct narrative.
