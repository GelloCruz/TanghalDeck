"""Text to video: describe a scene, Ollama writes the prompt, local ComfyUI renders it."""
import json
import os
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtWidgets import QInputDialog

import hulma_ai_runtime as runtime
import hulma_engine as engine
from hulma_jobs import Job
import hulma_generation as generation

WORKFLOW = Path(__file__).with_name("wan22_t2v.json")
OUTPUT = Path.home() / "Videos" / "Hulma AI"
SIZES = {"Quick test (832x480, 2 sec)": (832, 480, 49),
         "Longer (832x480, 5 sec)": (832, 480, 121),
         "Full quality (1280x704, 5 sec, slow)": (1280, 704, 121)}
SYSTEM = ("Rewrite the request (English, Tagalog or Taglish) as one English text-to-video prompt: "
          "subject, action, setting, lighting, camera movement. Keep the user's intent. Reply with the prompt only.")


def improve(words):
    """Return an English prompt, then free the GPU memory Ollama was using."""
    try:
        model = runtime.choose_text_model(runtime.ollama_tags())
        text, _ = runtime.ollama_chat(words, SYSTEM, model=model, timeout=180)
        runtime._request(runtime.base_url(None) + "/api/generate", {"model": model, "keep_alive": 0}, timeout=30)
        return text.strip()
    except Exception:
        return words


def server():
    for url in (os.environ.get("HULMA_COMFY_URL"), "http://127.0.0.1:8000", "http://127.0.0.1:8188"):
        if url and generation.status(url)["available"]:
            return url
    raise generation.GenerationError("Local ComfyUI was not found. Open it first.")


class TextToVideo(QObject):
    said = Signal(str)
    done = Signal(list)

    def __init__(self, ed):
        super().__init__(ed)
        self.ed, self.running, self.wanted = ed, False, None
        self.button = ed.button("Text to video", self.ask)
        layout = ed.auto_button.parentWidget().layout()
        layout.insertWidget(layout.indexOf(ed.auto_button) + 1, self.button)
        self.said.connect(ed.log)
        self.done.connect(self.finished)
        self.timer = QTimer(self); self.timer.timeout.connect(self.place)

    def ask(self):
        words, ok = QInputDialog.getMultiLineText(self.ed, "Text to video", "Describe the video you want:")
        if not ok or not words.strip() or self.running:
            return
        size, ok = QInputDialog.getItem(self.ed, "Text to video", "Size and length:", list(SIZES), 0, False)
        if not ok:
            return
        self.running = True
        self.button.setEnabled(False); self.button.setText("Generating video…")
        self.ed.log("Text to video: this can take many minutes.")
        stop = Job()

        def cancel():
            stop.set()
            self.running = False
            self.button.setEnabled(True); self.button.setText("Text to video")
            self.ed.log("Text to video cancelled.")
        self.ed.tasks.start("t2v", "Generating video", None, cancel)
        stop.start(lambda: self.work(words.strip(), SIZES[size], stop))

    def work(self, words, size, stop):
        temp = None
        try:
            url = server()
            prompt = improve(words)
            stop.post(self.said.emit, f"Prompt: {prompt}")
            graph = json.loads(WORKFLOW.read_text(encoding="utf-8"))
            graph["55"]["inputs"].update(width=size[0], height=size[1], length=size[2])
            graph["3"]["inputs"]["seed"] = int.from_bytes(os.urandom(6), "big")   # new result every time
            handle, temp = tempfile.mkstemp(suffix=".json")
            with os.fdopen(handle, "w", encoding="utf-8") as f:
                json.dump(graph, f)
            stop.post(self.done.emit, generation.generate(temp, prompt, str(OUTPUT), base=url, timeout=3600, progress=stop.check))
        except Exception as error:
            stop.post(self.said.emit, f"Video generation failed: {error}")
            stop.post(self.done.emit, [])
        finally:
            if temp and os.path.exists(temp):
                os.remove(temp)

    def finished(self, files):
        self.running = False
        self.button.setEnabled(True); self.button.setText("Text to video")
        videos = [f for f in files if f.lower().endswith((".mp4", ".webm", ".mov", ".mkv"))]
        self.ed.tasks.finish("t2v", bool(videos))
        if videos:
            self.ed.log(f"Saved: {videos[0]}")
            self.wanted = os.path.normcase(os.path.abspath(videos[0]))
            self.ed.import_media([videos[0]])
            self.timer.start(500)

    def place(self):
        """Once the import has finished decoding, add the new video to the timeline."""
        ed = self.ed
        if ed.busy() or ed.pending:
            return
        self.timer.stop()
        for i in range(ed.library.count()):
            media = ed.library.item(i).media
            if os.path.normcase(os.path.abspath(media["path"])) == self.wanted:
                ed.remember()
                ed.clips.append(engine.new_clip(media))
                ed.select(len(ed.clips) - 1)
                ed.timeline.fit()
                return
