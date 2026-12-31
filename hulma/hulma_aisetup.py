"""Set up the AI that writes hooks and badges, from inside Hulma: paste a free key, or get a local model."""
import os

from PySide6.QtCore import QSettings, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
                               QVBoxLayout)

import hulma_agent as agent
import hulma_ai_runtime as runtime
from hulma_jobs import Job

KEYS = (("GEMINI_API_KEY", "Gemini (libre)", "https://aistudio.google.com/apikey"),
        ("GROQ_API_KEY", "Groq (libre)", "https://console.groq.com/keys"),
        ("ANTHROPIC_API_KEY", "Claude (may bayad)", "https://console.anthropic.com/settings/keys"))
MODEL = "qwen2.5:3b"
_ours = {}                      # keys this module put in the environment


def store():
    return QSettings("Hulma", "Editor")


def load():
    """Put saved keys where the rest of Hulma looks for them. A key already set on the PC wins."""
    for variable, _, _ in KEYS:
        saved = store().value(f"ai/{variable}", "")
        if saved and not os.environ.get(variable):
            os.environ[variable] = _ours[variable] = saved


def save(variable, key):
    key = key.strip()
    if key:
        store().setValue(f"ai/{variable}", key)
        os.environ[variable] = _ours[variable] = key
    else:
        store().remove(f"ai/{variable}")
        if _ours.pop(variable, None):
            os.environ.pop(variable, None)


def test():
    """Which of the set up services really answers: [(name, True, "")]."""
    results = []
    for service in agent.services():
        try:
            agent.ask("Say ok.", service, 'Reply only with the JSON array ["ok"].')
            results.append((service[0], True, ""))
        except Exception as error:
            results.append((service[0], False, str(error)[:120]))
    try:
        results.append((f"Ollama ({runtime.choose_text_model()})", True, ""))
    except Exception:
        pass
    return results


class Dialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("AI Setup")
        self.setMinimumWidth(520)
        box = QVBoxLayout(self)
        note = QLabel("Better hooks and badges need AI. Pick one:\n"
                      "• Free key: the text of what you said is sent to that service "
                      "(Groq also gets the audio for captions; chat also sends project details, such as file names).\n"
                      "• Ollama: free and stays on your PC, but the download is large.\n"
                      "The key is saved on this PC without encryption.")
        note.setWordWrap(True); box.addWidget(note)
        form = QFormLayout(); box.addLayout(form)
        self.fields = {}
        for variable, title, page in KEYS:
            row = QHBoxLayout()
            field = self.fields[variable] = QLineEdit(store().value(f"ai/{variable}", ""))
            field.setEchoMode(QLineEdit.Password)
            field.setPlaceholderText("already set on this PC" if os.environ.get(variable) else "paste your key here")
            get = QPushButton("Get a key")
            get.clicked.connect(lambda _=False, url=page: QDesktopServices.openUrl(QUrl(url)))
            row.addWidget(field, 1); row.addWidget(get)
            form.addRow(title, row)
        self.chat = QComboBox()
        for title, value in (("Auto (online muna, Ollama kung pumalya)", "auto"), ("Gemini", "Gemini"),
                             ("Groq", "Groq"), ("Claude", "Claude"), ("Ollama (sa PC mo)", "Ollama")):
            self.chat.addItem(title, value)
        self.chat.setCurrentIndex(max(0, self.chat.findData(store().value("ai/chat", "auto"))))
        self.chat.currentIndexChanged.connect(lambda _: store().setValue("ai/chat", self.chat.currentData()))
        form.addRow("Sasagot sa chat", self.chat)
        self.pull = QPushButton(f"Download the local model ({MODEL}, about 2 GB)")
        self.pull.clicked.connect(self.download); box.addWidget(self.pull)
        self.bar = QProgressBar(); self.bar.hide(); box.addWidget(self.bar)
        self.status = QLabel(); self.status.setWordWrap(True); self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.status)
        row = QHBoxLayout(); box.addLayout(row); row.addStretch()
        for title, action in (("Save and test", self.check), ("Close", self.accept)):
            b = QPushButton(title); b.clicked.connect(action); row.addWidget(b)
        self.stop = None

    def check(self):
        for variable, field in self.fields.items():
            save(variable, field.text())
        self.status.setText("Sinusubukan…")
        job = self.stop = Job()

        def work():
            found = test()
            job.post(self.status.setText, "\n".join(
                f"{'✓' if ok else '✗'} {name}{'' if ok else ': ' + why}" for name, ok, why in found)
                or "No AI yet. Add a key or download the local model.")
        job.start(work)

    def download(self):
        job = self.stop = Job()
        self.pull.setEnabled(False); self.bar.show()

        def moved(state):
            job.check()
            if state.get("percent") is not None:
                job.post(self.bar.setValue, state["percent"])

        def done(text):
            self.pull.setEnabled(True); self.bar.hide(); self.status.setText(text)

        def work():
            try:
                if not runtime.ollama_status()["available"]:
                    runtime.start_ollama()
                    for _ in range(20):
                        job.wait(.5); job.check()
                        if runtime.ollama_status()["available"]:
                            break
                runtime.pull_model(MODEL, progress=moved)
                job.post(done, "✓ The local model is ready.")
            except Exception as error:
                job.post(done, f"Download failed: {error}\nInstall Ollama first from https://ollama.com/download")
        job.start(work)

    def done(self, result):
        if self.stop:
            self.stop.set()
        super().done(result)
