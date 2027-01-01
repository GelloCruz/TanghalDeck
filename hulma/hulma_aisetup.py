"""Set up the AI that writes hooks and badges, from inside Hulma: paste a free key, or get a local model."""
import json
import os
import uuid

from PySide6.QtCore import QSettings, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
                               QMessageBox, QVBoxLayout, QWidget)

import hulma_agent as agent
import hulma_ai_runtime as runtime
from hulma_jobs import Job

KEYS = (("GEMINI_API_KEY", "Gemini (free)", "https://aistudio.google.com/apikey"),
        ("GROQ_API_KEY", "Groq (free)", "https://console.groq.com/keys"),
        ("ANTHROPIC_API_KEY", "Claude (paid)", "https://console.anthropic.com/settings/keys"))
MODEL = "qwen2.5:3b"
PRESETS = (("OpenAI", "https://api.openai.com/v1"), ("OpenRouter", "https://openrouter.ai/api/v1"),
           ("DeepSeek", "https://api.deepseek.com"), ("Mistral", "https://api.mistral.ai/v1"), ("Custom", ""))
_ours = {}                      # keys this module put in the environment


def store():
    return QSettings("Hulma", "Editor")


def load():
    """Put saved keys where the rest of Hulma looks for them. A key already set on the PC wins."""
    for variable in [k[0] for k in KEYS] + [m["variable"] for m in agent.custom_models()]:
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


def add_model(name, url, model, key):
    """Save one more OpenAI-compatible model. Returns why it cannot be added, or ""."""
    name, url, model, key = (x.strip() for x in (name, url, model, key))
    if not all((name, url, model, key)):
        return "Fill in all four fields."
    taken = ["gemini", "groq", "claude", "ollama", "auto"] + [m["name"].lower() for m in agent.custom_models()]
    if name.lower() in taken:
        return "That name is already used."
    if not url.startswith(("https://", "http://localhost", "http://127.0.0.1")):
        return "The address must start with https:// (http:// only for this PC)."
    url = url.rstrip("/")
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    variable = f"HULMA_KEY_{uuid.uuid4().hex.upper()}"
    models = agent.custom_models() + [dict(name=name, url=url, model=model, variable=variable)]
    store().setValue("ai/custom", json.dumps(models))
    save(variable, key)
    return ""


def remove_model(variable):
    store().setValue("ai/custom", json.dumps([m for m in agent.custom_models() if m["variable"] != variable]))
    save(variable, "")


def set_hidden(names):
    store().setValue("ai/hidden", ",".join(names))


def close_button(name):
    button = QPushButton("✕")
    button.setFixedWidth(32); button.setToolTip(f"Delete {name}"); button.setAccessibleName(f"Delete {name}")
    button.setAutoDefault(False)
    return button


class AddModel(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Add Model")
        self.setMinimumWidth(440)
        box = QVBoxLayout(self)
        form = QFormLayout(); box.addLayout(form)
        provider = QComboBox()
        for title, url in PRESETS:
            provider.addItem(title, url)
        self.name, self.url, self.model, self.key = (QLineEdit() for _ in range(4))
        self.model.setPlaceholderText("model ID from the provider")
        self.key.setEchoMode(QLineEdit.Password)
        for title, field in (("Provider", provider), ("Name", self.name), ("API address", self.url),
                             ("Model", self.model), ("API key", self.key)):
            form.addRow(title, field)

        def picked(_=None):
            custom = provider.currentText() == "Custom"
            self.name.setText("" if custom else provider.currentText())
            self.url.setText(provider.currentData())
        provider.currentIndexChanged.connect(picked); picked()
        row = QHBoxLayout(); box.addLayout(row); row.addStretch()
        for title, action in (("Add", self.add), ("Cancel", self.reject)):
            b = QPushButton(title); b.clicked.connect(action); row.addWidget(b)

    def add(self):
        why = add_model(self.name.text(), self.url.text(), self.model.text(), self.key.text())
        if why:
            QMessageBox.warning(self, "Add Model", why)
        else:
            self.accept()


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
        form = self.form = QFormLayout(); box.addLayout(form)
        self.fields = {}
        for variable, title, page in KEYS:
            row = QHBoxLayout()
            field = self.fields[variable] = QLineEdit(store().value(f"ai/{variable}", ""))
            field.setEchoMode(QLineEdit.Password)
            field.setPlaceholderText("already set on this PC" if os.environ.get(variable) else "paste your key here")
            get = QPushButton("Get a key")
            get.clicked.connect(lambda _=False, url=page: QDesktopServices.openUrl(QUrl(url)))
            row.addWidget(field, 1); row.addWidget(get)
            name = title.split()[0]
            drop = close_button(name)
            drop.clicked.connect(lambda _=False, n=name, v=variable: self.delete_builtin(n, v))
            row.addWidget(drop)
            form.addRow(title, row)
        self.added = QVBoxLayout(); box.addLayout(self.added)
        buttons = QHBoxLayout(); box.addLayout(buttons)
        add = QPushButton("+  Add Model"); add.clicked.connect(self.add_model); buttons.addWidget(add)
        self.restore = QPushButton("Restore deleted defaults"); self.restore.clicked.connect(self.restore_defaults)
        buttons.addWidget(self.restore); buttons.addStretch()
        pick = QFormLayout(); box.addLayout(pick)
        self.chat = QComboBox()
        self.chat.currentIndexChanged.connect(lambda _: store().setValue("ai/chat", self.chat.currentData()))
        pick.addRow("Chat replies from", self.chat)
        self.show_models()
        self.pull = QPushButton(f"Download the local model ({MODEL}, about 2 GB)")
        self.pull.clicked.connect(self.download); box.addWidget(self.pull)
        self.bar = QProgressBar(); self.bar.hide(); box.addWidget(self.bar)
        self.status = QLabel(); self.status.setWordWrap(True); self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(self.status)
        row = QHBoxLayout(); box.addLayout(row); row.addStretch()
        for title, action in (("Save and test", self.check), ("Close", self.accept)):
            b = QPushButton(title); b.clicked.connect(action); row.addWidget(b)
        self.stop = None

    def show_models(self):
        """List the added models and offer them in the chat picker."""
        while self.added.count():
            old = self.added.takeAt(0).widget()
            old.hide(); old.deleteLater()
        models = agent.custom_models()
        for m in models:
            line = QWidget(); row = QHBoxLayout(line); row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(QLabel(f"{m['name']}  ({m['model']})"), 1)
            drop = close_button(m["name"])
            drop.clicked.connect(lambda _=False, n=m["name"], v=m["variable"]: self.delete_added(n, v))
            row.addWidget(drop); self.added.addWidget(line)
        hidden = agent.hidden_models()
        for i, (_, title, _) in enumerate(KEYS):
            self.form.setRowVisible(i, title.split()[0] not in hidden)
        self.restore.setVisible(bool(hidden))
        picked = store().value("ai/chat", "auto")
        self.chat.blockSignals(True); self.chat.clear()
        for title, value in (("Auto (online first, Ollama if that fails)", "auto"), ("Gemini", "Gemini"),
                             ("Groq", "Groq"), ("Claude", "Claude"), *((m["name"], m["name"]) for m in models),
                             ("Ollama (on your PC)", "Ollama")):
            if value not in hidden:
                self.chat.addItem(title, value)
        self.chat.setCurrentIndex(max(0, self.chat.findData(picked)))
        self.chat.blockSignals(False)
        store().setValue("ai/chat", self.chat.currentData())

    def confirm_delete(self, name):
        return QMessageBox.question(self, "Delete model", f"Delete {name} and its saved key?") == QMessageBox.Yes

    def delete_added(self, name, variable):
        if self.confirm_delete(name):
            remove_model(variable)
            self.show_models()

    def delete_builtin(self, name, variable):
        if self.confirm_delete(name):
            self.fields[variable].clear()
            save(variable, "")
            set_hidden(agent.hidden_models() + [name])
            self.show_models()

    def restore_defaults(self):
        set_hidden([])
        self.show_models()

    def add_model(self):
        if AddModel(self).exec() == QDialog.Accepted:
            self.show_models()

    def check(self):
        for variable, field in self.fields.items():
            save(variable, field.text())
        self.status.setText("Testing…")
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
