"""One screen of choices before Auto Edit."""
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QSpinBox)
import hulma_engine as engine


class Setup(QDialog):
    def __init__(self, ed):
        super().__init__(ed)
        self.ed = ed
        self.setWindowTitle("Auto Edit")
        self.setMinimumWidth(360)
        form = QFormLayout(self)
        self.style = QComboBox(); self.style.addItems(list(engine.STYLES))
        self.style.setCurrentText(ed.style_box.currentText())
        self.seconds = QSpinBox(); self.seconds.setRange(0, 600); self.seconds.setSuffix(" s")
        self.seconds.setSpecialValueText("Automatic")          # 0 = leave it to the style
        self.aspect = QComboBox(); self.aspect.addItems([ed.aspect.itemText(i) for i in range(ed.aspect.count())])
        self.aspect.setCurrentIndex(ed.aspect.currentIndex())
        panel = ed.music_panel
        self.music = QComboBox(); self.music.addItems([panel.auto.itemText(i) for i in range(panel.auto.count())])
        self.music.setCurrentText(panel.auto.currentText())
        self.beat = QCheckBox("Isabay ang cuts sa beat"); self.beat.setChecked(panel.beat.isChecked())
        self.captions = QCheckBox("Lagyan ng captions")
        for label, widget in (("Style", self.style), ("Haba", self.seconds), ("Aspect ratio", self.aspect),
                              ("Music", self.music), ("", self.beat), ("", self.captions)):
            form.addRow(label, widget)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("✦  Auto Edit")
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def apply(self):
        """Put the choices into the editor and start."""
        ed = self.ed
        ed.style_box.setCurrentText(self.style.currentText())
        ed.aspect.setCurrentIndex(self.aspect.currentIndex())
        ed.music_panel.auto.setCurrentText(self.music.currentText())
        ed.music_panel.beat.setChecked(self.beat.isChecked())
        ed.captions_after = self.captions.isChecked()
        before = [c["uid"] for c in ed.clips]
        ed.auto_edit(self.style.currentText(), self.seconds.value() or None)
        if ed.director.running or ed.crew.running:
            return                                  # ai_done carries on when the edit ends
        # edits that are reviewed first are finished by now, or were cancelled
        wanted, ed.captions_after = ed.captions_after, False
        if wanted and [c["uid"] for c in ed.clips] != before:
            ed.extra.caption()


def run(ed):
    if ed.busy() or ed.pending or not (ed.clips or ed.library.count()):
        return ed.auto_edit()                       # it says what is missing
    dialog = Setup(ed)
    if dialog.exec() == QDialog.Accepted:
        dialog.apply()
