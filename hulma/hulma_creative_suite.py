"""Creative Lab: local title-card generation, prompt planning, voiceover and motion/VFX helpers.

This module deliberately uses existing Hulma layers, keyframes and project state. It does
not claim to generate photorealistic video or perform automatic object tracking.
"""
import os, threading
from hulma_jobs import Job, Cancelled
from pathlib import Path
import hulma_ai_runtime as ai_runtime
import hulma_hardware
import hulma_generation
from PySide6.QtCore import Qt, QUrl, QThread, Signal, QSettings, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QImage
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QTextEdit, QComboBox, QPushButton, QFileDialog, QColorDialog, QFormLayout,
    QSpinBox, QMessageBox, QProgressBar, QListWidget)


class _TaskThread(QThread):
    done = Signal(object)
    progress = Signal(str)
    def __init__(self, fn, parent=None):
        super().__init__(parent); self.fn = fn
    def run(self):
        try:
            result = self.fn(lambda value: self.progress.emit(str(value)))
            self.done.emit((True, result))
        except Cancelled:
            pass
        except Exception as exc:
            self.done.emit((False, str(exc)))


class CreativeSuite:
    def __init__(self, ed):
        self.ed = ed
        tab = QWidget(); root = QVBoxLayout(tab)
        intro = QLabel("Create reusable visual assets, prepare generative prompts, and work with existing Hulma layers.")
        intro.setWordWrap(True); root.addWidget(intro)

        prompts = QFormLayout(); root.addLayout(prompts)
        self.kind = QComboBox(); self.kind.addItems(["Worship motion background", "Cinematic b-roll", "Church announcement", "Testimony", "Social reel", "Sermon highlight"])
        self.mood = QComboBox(); self.mood.addItems(["Warm and uplifting", "Reverent and peaceful", "Cinematic and emotional", "Energetic and joyful", "Minimal and elegant"])
        self.subject = QLineEdit(); self.subject.setPlaceholderText("e.g. sunrise over mountains, church anniversary")
        prompts.addRow("Asset type", self.kind); prompts.addRow("Mood", self.mood); prompts.addRow("Subject", self.subject)
        self.prompt = QTextEdit(); self.prompt.setReadOnly(True); self.prompt.setMinimumHeight(75); root.addWidget(self.prompt)
        row = QHBoxLayout(); root.addLayout(row)
        row.addWidget(ed.button("Build AI prompt", self.build_prompt))
        row.addWidget(ed.button("Copy prompt", self.copy_prompt))

        root.addWidget(QLabel("Generate a local title / announcement graphic (PNG)"))
        self.title = QLineEdit(); self.title.setPlaceholderText("Main title")
        self.subtitle = QLineEdit(); self.subtitle.setPlaceholderText("Subtitle or date (optional)")
        self.width = QComboBox(); self.width.addItems(["1920 × 1080", "1080 × 1920", "1080 × 1080"])
        row = QHBoxLayout(); row.addWidget(self.title, 2); row.addWidget(self.subtitle, 2); row.addWidget(self.width, 1); root.addLayout(row)
        root.addWidget(ed.button("Create PNG title graphic", self.create_graphic, primary=True))

        root.addWidget(QLabel("Voiceover and motion tools"))
        self.script = QTextEdit(); self.script.setPlaceholderText("Paste or write your narration here…"); self.script.setMaximumHeight(85); root.addWidget(self.script)
        row = QHBoxLayout(); root.addLayout(row)
        row.addWidget(ed.button("Create voiceover audio", self.make_voiceover))
        row.addWidget(ed.button("Record voiceover", lambda: ed.pip.record()))
        row.addWidget(ed.button("Add motion keyframe", lambda: ed.pip.add_key()))
        row.addWidget(ed.button("Add blur / censor layer", self.add_blur))
        row = QHBoxLayout(); root.addLayout(row)
        row.addWidget(ed.button("Add background media layer", self.add_background))
        row.addWidget(ed.button("Open green-screen controls", self.open_pip))
        note = QLabel("Tracking uses Hulma's existing manual keyframes. Green-screen removal and blur layers use existing effects; automatic AI object tracking and generative video rendering require a connected model/service and are not simulated here.")
        note.setWordWrap(True); note.setStyleSheet("color:#978d80"); root.addWidget(note)
        root.addStretch(1)
        ed.tabs.addTab(tab, "Creative Lab")
        self._build_ai_runtime_tab()

    def build_prompt(self):
        subject = self.subject.text().strip() or "a beautiful cinematic scene"
        self.prompt.setPlainText(
            f"Create a {self.kind.currentText().lower()} with a {self.mood.currentText().lower()} mood. "
            f"Subject: {subject}. Compose for church and social-video use, with clean visual hierarchy, "
            "natural motion, no logos, no watermarks, no unintended text, and safe negative space for editable titles. "
            "Deliver a seamless loop when the output is a motion background; preserve realistic lighting and avoid distracting camera shake."
        )

    def copy_prompt(self):
        if self.prompt.toPlainText().strip():
            from PySide6.QtWidgets import QApplication
            QApplication.clipboard().setText(self.prompt.toPlainText())
            self.ed.log("Creative prompt copied.")
        else:
            self.build_prompt()

    def create_graphic(self):
        title = self.title.text().strip()
        if not title:
            return self.ed.log("Enter a title first.")
        sizes = [(1920,1080),(1080,1920),(1080,1080)]
        w,h = sizes[self.width.currentIndex()]
        path, _ = QFileDialog.getSaveFileName(self.ed, "Save title graphic", "hulma_title.png", "PNG image (*.png)")
        if not path: return
        if not path.lower().endswith('.png'): path += '.png'
        img = QImage(w,h,QImage.Format_ARGB32)
        p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0,0,w,h); grad.setColorAt(0,QColor('#111b2b')); grad.setColorAt(.55,QColor('#342b38')); grad.setColorAt(1,QColor('#9a6337'))
        p.fillRect(0,0,w,h,grad)
        p.setPen(QPen(QColor(255,255,255,45), max(2,w//700)))
        for k in range(1,7): p.drawLine(w*k//7,0,w*k//7,h)
        f=QFont('Aptos Display'); f.setBold(True); f.setPixelSize(int(min(w,h)*.085)); p.setFont(f)
        rect=p.fontMetrics().boundingRect(80,0,w-160,h,title)
        y=int(h*.49)
        p.setPen(QColor('#ffffff')); p.drawText(80,y,w-160,int(h*.24),Qt.AlignHCenter|Qt.AlignVCenter|Qt.TextWordWrap,title)
        sub=self.subtitle.text().strip()
        if sub:
            sf=QFont('Aptos'); sf.setPixelSize(int(min(w,h)*.032)); p.setFont(sf); p.setPen(QColor('#f5d9ad'))
            p.drawText(80,int(h*.70),w-160,int(h*.12),Qt.AlignHCenter|Qt.AlignVCenter|Qt.TextWordWrap,sub)
        p.end()
        if not img.save(path,'PNG'): return self.ed.log("Could not save PNG graphic.")
        self.ed.extra.add("image", path=path, scale=.85, x=0, y=0)
        self.ed.log(f"Created title graphic and added it as a layer: {os.path.basename(path)}")

    def make_voiceover(self):
        text = self.script.toPlainText().strip()
        if not text: return self.ed.log("Write a narration script first.")
        try:
            import pyttsx3
        except Exception:
            return QMessageBox.information(self.ed, "Offline voice unavailable", "Offline text-to-speech is not installed. You can use Record voiceover here, or install the optional 'pyttsx3' package in the same Python environment as TanghalDeck.")
        path, _ = QFileDialog.getSaveFileName(self.ed, "Save voiceover", "hulma_voiceover.wav", "WAV audio (*.wav)")
        if not path: return
        if not path.lower().endswith('.wav'): path += '.wav'
        try:
            engine = pyttsx3.init(); engine.save_to_file(text, path); engine.runAndWait(); engine.stop()
            if not os.path.isfile(path) or os.path.getsize(path) < 1000: raise RuntimeError("The speech engine produced no audio file.")
            self.ed.remember(); self.ed.sounds.append(__import__("hulma_more").sound("voice", path, round(self.ed.position(),2), max(.2, __import__("hulma_more").file_length(path))))
            self.ed.log("Voiceover created. Check the audio track and adjust its timing before export.")
            self.ed.timeline.update()
        except Exception as exc:
            QMessageBox.warning(self.ed, "Voiceover failed", str(exc))

    def add_blur(self):
        self.ed.extra.add("blur", scale=.35, ratio=.55, x=0, y=0, dur=3.0)
        self.ed.log("Blur/censor layer added. Position and resize it over the area to obscure.")

    def open_pip(self):
        for i in range(self.ed.tabs.count()):
            if self.ed.tabs.tabText(i) == "PiP":
                self.ed.tabs.setCurrentIndex(i)
                return

    def add_background(self):
        path, _ = QFileDialog.getOpenFileName(self.ed,"Choose background media","","Media (*.mp4 *.mov *.mkv *.webm *.png *.jpg *.jpeg *.webp)")
        if not path: return
        kind = "image" if Path(path).suffix.lower() in ('.png','.jpg','.jpeg','.webp','.bmp') else "video"
        self.ed.extra.add(kind, path=path, scale=1.0, x=0, y=0, dur=max(1.0,self.ed.duration()))
        self.ed.log("Background layer added. Use PiP layer ordering to send it behind foreground footage and titles.")


    def _build_ai_runtime_tab(self):
        """Local model management and real ComfyUI API workflow integration."""
        tab = QWidget(); root = QVBoxLayout(tab); root.setContentsMargins(12, 10, 12, 10)
        root.addWidget(QLabel("LOCAL AI BRAIN · OLLAMA"))
        self.ai_status = QLabel("Checking Ollama…"); self.ai_status.setWordWrap(True); root.addWidget(self.ai_status)
        row = QHBoxLayout(); root.addLayout(row)
        self.model_box = QComboBox(); self.model_box.setMinimumWidth(180); row.addWidget(self.model_box, 2)
        self.inference_box = QComboBox(); self.inference_box.addItem("Auto (Ollama default)", "auto"); self.inference_box.addItem("CPU only", "cpu"); self.inference_box.addItem("GPU preferred", "gpu"); row.addWidget(self.inference_box, 1)
        row = QHBoxLayout(); root.addLayout(row)
        self.refresh_ai_button = self.ed.button("Refresh status / models", self.refresh_ai)
        self.start_ollama_button = self.ed.button("Start Ollama", self.start_ollama)
        row.addWidget(self.refresh_ai_button); row.addWidget(self.start_ollama_button)
        row = QHBoxLayout(); root.addLayout(row)
        self.pull_name = QLineEdit("qwen3.5:4b"); self.pull_name.setPlaceholderText("Model name, e.g. qwen3.5:4b")
        self.pull_button = self.ed.button("Download / Pull model", self.pull_model, primary=True)
        self.delete_model_button = self.ed.button("Delete selected model", self.delete_model)
        row.addWidget(self.pull_name, 2); row.addWidget(self.pull_button); row.addWidget(self.delete_model_button)
        self.ai_progress = QProgressBar(); self.ai_progress.setRange(0,100); self.ai_progress.setValue(0); self.ai_progress.setFormat("Ready")
        self.cancel_ai_button = self.ed.button("✕  Cancel", self.cancel_task)
        self.cancel_ai_button.hide()
        bar = QHBoxLayout(); root.addLayout(bar)
        bar.addWidget(self.ai_progress, 1); bar.addWidget(self.cancel_ai_button)
        self.hardware_info = QLabel(); self.hardware_info.setWordWrap(True); root.addWidget(self.hardware_info)
        row = QHBoxLayout(); root.addLayout(row)
        row.addWidget(self.ed.button("Test local Qwen", self.test_local_ai))
        root.addWidget(QLabel("COMFYUI · LOCAL GENERATION ENGINE"))
        self.comfy_url = QLineEdit(os.environ.get("HULMA_COMFY_URL", hulma_generation.DEFAULT_COMFY_URL)); self.comfy_url.setPlaceholderText("http://127.0.0.1:8188"); root.addWidget(self.comfy_url)
        row = QHBoxLayout(); root.addLayout(row)
        self.comfy_status = QLabel("ComfyUI not checked"); self.comfy_status.setWordWrap(True); row.addWidget(self.comfy_status, 1)
        row.addWidget(self.ed.button("Check ComfyUI", self.check_comfy))
        row = QHBoxLayout(); root.addLayout(row)
        self.workflow_path = QLineEdit(); self.workflow_path.setReadOnly(True); self.workflow_path.setPlaceholderText("Select ComfyUI workflow exported as API Format JSON")
        row.addWidget(self.workflow_path, 1); row.addWidget(self.ed.button("Choose workflow", self.choose_workflow))
        row = QHBoxLayout(); root.addLayout(row)
        self.source_image_path = QLineEdit(); self.source_image_path.setReadOnly(True); self.source_image_path.setPlaceholderText("Optional source image for image-to-video / image workflows")
        row.addWidget(self.source_image_path, 1); row.addWidget(self.ed.button("Choose image", self.choose_source_image))
        self.generation_prompt = QTextEdit(); self.generation_prompt.setPlaceholderText("Describe the image, scene, or B-roll you want to generate…"); self.generation_prompt.setMaximumHeight(105); root.addWidget(self.generation_prompt)
        row = QHBoxLayout(); root.addLayout(row)
        self.output_dir = QLineEdit(os.path.join(os.path.expanduser("~"), "Videos", "TanghalDeck_Generated")); self.output_dir.setPlaceholderText("Generated output folder"); row.addWidget(self.output_dir, 1); row.addWidget(self.ed.button("Browse", self.choose_output_dir))
        self.generate_button = self.ed.button("Generate with ComfyUI", self.generate_with_comfy, primary=True); row.addWidget(self.generate_button)
        self.generated_list = QListWidget(); self.generated_list.setMinimumHeight(90); root.addWidget(QLabel("Generated outputs")); root.addWidget(self.generated_list, 1)
        row = QHBoxLayout(); root.addLayout(row)
        row.addWidget(self.ed.button("Add selected output to timeline", self.insert_generated))
        row.addWidget(self.ed.button("Open output folder", self.open_output_folder))
        note = QLabel("ComfyUI is optional and must be installed separately. Use a ComfyUI workflow exported with 'Save (API Format)'. The workflow must contain a positive text encoder; image workflows also need a Load Image node. Models are managed by ComfyUI, not downloaded by TanghalDeck.")
        note.setWordWrap(True); note.setStyleSheet("color:#978d80"); root.addWidget(note)
        root.addStretch(1)
        self.ed.tabs.addTab(tab, "Local AI & Gen")
        self.settings = QSettings("Hulma", "Editor")
        saved_mode = self.settings.value("ai/inference_mode", "auto")
        index = self.inference_box.findData(saved_mode)
        if index >= 0: self.inference_box.setCurrentIndex(index)
        self.inference_box.currentIndexChanged.connect(self.save_ai_preferences)
        self.model_box.currentTextChanged.connect(self.save_ai_preferences)
        self.worker = None; self._generated_paths = []
        saved_workflow = self.settings.value("generation/workflow", "")
        if saved_workflow and os.path.isfile(saved_workflow): self.workflow_path.setText(saved_workflow)
        self.ai_status.setText("Not checked yet · Click Refresh status / models.")
        self.hardware_info.setText("Hardware profile will be detected when you refresh Local AI status.")
        self.comfy_status.setText("Not checked yet · Click Check ComfyUI.")

    def _run_task(self, fn, progress_text="Working…"):
        if self.worker and self.worker.isRunning():
            return self.ed.log("An AI task is already running. Wait for it to finish.")
        self.ai_progress.setRange(0,0); self.ai_progress.setFormat(progress_text)
        stop = self.job = Job()

        def guarded(progress):
            def report(message):
                stop.check()
                progress(message)
            result = fn(report)
            stop.check()
            return result
        self.worker = _TaskThread(guarded, self.ed)
        self.cancel_ai_button.show()
        self.worker.progress.connect(self._task_progress)
        self.worker.done.connect(self._task_done)
        self.worker.start()

    def cancel_task(self):
        if not self.worker:
            return
        self.job.set()
        self.worker.progress.disconnect(); self.worker.done.disconnect()
        self.worker = None
        self.cancel_ai_button.hide()
        self.ai_progress.setRange(0,100); self.ai_progress.setValue(0); self.ai_progress.setFormat("Cancelled")

    def _task_progress(self, message):
        self.ai_progress.setRange(0,0); self.ai_progress.setFormat(message[:120])

    def _task_done(self, result):
        self.cancel_ai_button.hide()
        self.ai_progress.setRange(0,100); self.ai_progress.setValue(100)
        ok, payload = result
        if not ok:
            self.ai_progress.setFormat("Task failed")
            QMessageBox.warning(self.ed, "Hulma AI", str(payload))
        else:
            self.ai_progress.setFormat("Complete")
            if isinstance(payload, dict) and payload.get("kind") == "runtime_status":
                self._apply_runtime_status(payload)
            elif isinstance(payload, dict) and payload.get("kind") == "comfy_status":
                result = payload["result"]
                self.comfy_status.setText("ComfyUI connected · local generation API ready" if result["available"] else "ComfyUI offline · " + result.get("error", ""))
            elif isinstance(payload, list):
                self._generated_paths = payload; self.generated_list.clear()
                for path in payload: self.generated_list.addItem(path)
                self.ed.log(f"ComfyUI generated {len(payload)} file(s).")
            else:
                self.ed.log(str(payload))
                if str(payload).startswith(("Model installed:", "Deleted model:")):
                    QTimer.singleShot(250, self.refresh_ai)

    def save_ai_preferences(self, *_):
        mode = self.inference_box.currentData() or "auto"
        os.environ["HULMA_INFERENCE_MODE"] = mode
        self.settings.setValue("ai/inference_mode", mode)
        model = self.model_box.currentText().strip()
        if model: os.environ["HULMA_LOCAL_MODEL"] = model
        self.settings.setValue("ai/local_model", model)

    def refresh_ai(self, silent=False):
        def inspect(progress):
            progress("Checking Ollama and hardware…")
            status = ai_runtime.ollama_status()
            models = ai_runtime.ollama_tags() if status["available"] else []
            info = hulma_hardware.detect()
            return {"kind":"runtime_status", "status":status, "models":models, "hardware":info}
        self._run_task(inspect, "Checking local AI…")

    def _apply_runtime_status(self, data):
        status, models, info = data["status"], data["models"], data["hardware"]
        if status["available"]:
            self.ai_status.setText(f"Ollama connected · v{status['version']} · {len(models)} model(s) installed")
            text_models = [name for name in models if not any(token in name.lower() for token in ("vl:", "llava", "minicpm-v", "vision"))]
            current = self.model_box.currentText() or self.settings.value("ai/local_model", "")
            self.model_box.blockSignals(True); self.model_box.clear(); self.model_box.addItems(text_models); self.model_box.blockSignals(False)
            idx = self.model_box.findText(current)
            if idx >= 0: self.model_box.setCurrentIndex(idx)
            elif text_models:
                preferred = ai_runtime.choose_text_model(text_models)
                self.model_box.setCurrentIndex(self.model_box.findText(preferred))
                os.environ["HULMA_LOCAL_MODEL"] = preferred
                self.settings.setValue("ai/local_model", preferred)
        else:
            self.ai_status.setText("Ollama offline · Start the Ollama app/service, then refresh. " + status.get("error", ""))
        rec = hulma_hardware.model_recommendations(info)
        gpu = ", ".join(f"{g['vendor']} {g['name']} ({g.get('vram_total_mb',0)} MB reported)" for g in info['gpus']) or "No discrete GPU detected"
        self.hardware_info.setText(f"Hardware: {info['cpu']} · {info['logical_cores']} threads · RAM {info['ram_total_mb']} MB (available {info['ram_available_mb']} MB) · {gpu} · Profile: {info['tier']} · Suggested text model: {', '.join(rec)}")
        if self.model_box.currentText(): self.save_ai_preferences()
        self.ed.log("Local AI runtime and hardware status refreshed.")

    def start_ollama(self):
        try:
            ai_runtime.start_ollama(); self.ai_status.setText("Starting Ollama… wait a few seconds, then refresh.")
        except Exception as exc: QMessageBox.warning(self.ed, "Ollama", str(exc))

    def pull_model(self):
        model = self.pull_name.text().strip()
        if not model: return self.ed.log("Enter a model name first.")
        def download(progress):
            def update(info):
                percent = info.get("percent")
                progress(f"{info.get('status', 'Downloading')} · {percent}%" if percent is not None else info.get("status", "Downloading model…"))
            ai_runtime.pull_model(model, progress=update)
            return f"Model installed: {model}"
        self._run_task(download, f"Downloading {model}…")

    def delete_model(self):
        model = self.model_box.currentText().strip()
        if not model: return self.ed.log("No installed model selected.")
        if QMessageBox.question(self.ed, "Delete model", f"Delete local model {model}? This frees disk space.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes: return
        self._run_task(lambda progress: (ai_runtime.delete_model(model), f"Deleted model: {model}")[1], "Deleting model…")

    def test_local_ai(self):
        model = self.model_box.currentText().strip() or None
        self._run_task(lambda progress: ai_runtime.ollama_chat("Reply with exactly: Hulma local AI is ready.", "You are a concise assistant.", model=model)[0], "Testing local model…")

    def check_comfy(self):
        base = self.comfy_url.text().strip() or hulma_generation.DEFAULT_COMFY_URL
        os.environ["HULMA_COMFY_URL"] = base
        self._run_task(lambda progress: {"kind":"comfy_status", "result":hulma_generation.status(base)}, "Checking ComfyUI…")

    def choose_workflow(self):
        path, _ = QFileDialog.getOpenFileName(self.ed, "Choose ComfyUI API workflow", "", "JSON workflow (*.json)")
        if not path: return
        try: hulma_generation.load_workflow(path)
        except Exception as exc: return QMessageBox.warning(self.ed, "Invalid workflow", str(exc))
        self.workflow_path.setText(path); self.settings.setValue("generation/workflow", path)

    def choose_source_image(self):
        path, _ = QFileDialog.getOpenFileName(self.ed, "Choose source image", "", "Images (*.png *.jpg *.jpeg *.webp *.bmp)")
        if path: self.source_image_path.setText(path)

    def choose_output_dir(self):
        path = QFileDialog.getExistingDirectory(self.ed, "Generated output folder", self.output_dir.text())
        if path: self.output_dir.setText(path)

    def generate_with_comfy(self):
        workflow = self.workflow_path.text().strip(); prompt = self.generation_prompt.toPlainText().strip()
        if not workflow or not os.path.isfile(workflow): return self.ed.log("Choose a valid ComfyUI API workflow first.")
        if not prompt: return self.ed.log("Enter a generation prompt first.")
        image = self.source_image_path.text().strip() or None
        base = self.comfy_url.text().strip() or hulma_generation.DEFAULT_COMFY_URL
        output = self.output_dir.text().strip() or os.path.join(os.path.expanduser("~"), "Videos", "TanghalDeck_Generated")
        os.environ["HULMA_COMFY_URL"] = base
        self._run_task(lambda progress: hulma_generation.generate(workflow, prompt, output, source_image=image, base=base, progress=progress), "Submitting generation workflow…")

    def insert_generated(self):
        item = self.generated_list.currentItem()
        if not item: return self.ed.log("Select a generated output first.")
        path = item.text()
        if not os.path.isfile(path): return self.ed.log("Generated output file no longer exists.")
        ext = Path(path).suffix.lower()
        kind = "image" if ext in (".png", ".jpg", ".jpeg", ".webp", ".bmp") else "video"
        self.ed.extra.add(kind, path=path, scale=.85 if kind == "image" else .5, x=0, y=0, dur=max(4.0, self.ed.duration()))
        self.ed.log("Generated media added as a layer. Review position, scale and duration before export.")

    def open_output_folder(self):
        path = self.output_dir.text().strip()
        os.makedirs(path, exist_ok=True)
        try: os.startfile(path)
        except Exception: QMessageBox.information(self.ed, "Output folder", path)
