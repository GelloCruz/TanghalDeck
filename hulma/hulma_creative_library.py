"""Local, reusable creative templates and editable title assets for Hulma."""
from __future__ import annotations

import json
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QPushButton, QMessageBox, QLineEdit, QComboBox, QInputDialog)

from hulma_creative_library_core import TEMPLATES, title_layer, validate_asset


def apply_template(ed, template, *, add_subtitle=True):
    """Apply only to in-memory timeline; caller must snapshot first."""
    if not ed.clips:
        raise ValueError("Import at least one clip before applying a template.")
    first = ed.clips[0]
    first["fadein"] = max(float(first.get("fadein",0) or 0), .5)
    for clip in ed.clips[1:]:
        clip["trans"] = template["transition"]
        clip["tdur"] = .4
    total = sum(__import__("hulma_engine").length(c) for c in ed.clips)
    ed.layers.append(title_layer(template["title"], 0.15, min(4.0,total), ed.canvas))
    if add_subtitle and template.get("subtitle"):
        ed.layers.append(title_layer(template["subtitle"], .45, min(3.5,total), ed.canvas, lower=True))
    ed.extra.sync(); ed.stage.refresh(); ed.timeline.update()


def asset_store():
    return QSettings("Hulma", "CreativeAssets")


def saved_assets():
    raw = asset_store().value("title_assets", "[]")
    try:
        value = json.loads(raw) if isinstance(raw,str) else raw
        return [x for x in value if isinstance(x,dict) and x.get("name") and x.get("text")]
    except Exception:
        return []


def save_asset(name, text, style="Title"):
    asset = validate_asset(name, text, style)
    name, text = asset["name"], asset["text"]
    rows = [x for x in saved_assets() if x.get("name"," ").casefold()!=name.casefold()]
    rows.append(asset)
    asset_store().setValue("title_assets", json.dumps(rows,ensure_ascii=False))
    return rows


def library_dialog(parent, ed):
    d=QDialog(parent); d.setWindowTitle("Hulma · AI Templates & Creative Asset Library"); d.resize(620,520)
    root=QVBoxLayout(d)
    root.addWidget(QLabel("Choose a reusable edit template or insert a saved editable title asset. Templates never overwrite source media."))
    listing=QListWidget(); root.addWidget(listing,1)
    for item in TEMPLATES:
        row=QListWidgetItem(f"{item['name']}  ·  {item['category']}  ·  Recommended: {'9:16 Vertical' if item.get('aspect') == 'vertical' else '16:9 Landscape'}\n{item['description']}")
        row.setData(256,item); listing.addItem(row)
    controls=QHBoxLayout(); root.addLayout(controls)
    assets=QComboBox(); assets.addItem("Saved title assets…",None)
    for asset in saved_assets(): assets.addItem(asset["name"],asset)
    controls.addWidget(assets,1)
    save=QPushButton("Save selected clip title as asset"); controls.addWidget(save)
    def save_current():
        clip=ed.clip()
        if not clip or not clip.get("text"):
            QMessageBox.information(d,"Creative Assets","Select a clip with a title first."); return
        name,ok=QInputDialog.getText(d,"Save title asset","Asset name:")
        if ok and name.strip():
            save_asset(name,clip["text"]); assets.addItem(name.strip(),{"name":name.strip(),"text":clip["text"]})
    save.clicked.connect(save_current)
    buttons=QHBoxLayout(); root.addLayout(buttons); buttons.addStretch()
    cancel=QPushButton("Close"); apply=QPushButton("Apply selected template"); apply.setObjectName("primary")
    insert=QPushButton("Insert saved title")
    buttons.addWidget(cancel); buttons.addWidget(insert); buttons.addWidget(apply)
    cancel.clicked.connect(d.reject)
    def insert_asset():
        asset=assets.currentData()
        if not asset: return
        if not ed.clips: return QMessageBox.information(d,"Creative Assets","Import a clip first.")
        ed.remember(); ed.layers.append(title_layer(asset["text"],ed.position(),3.0,ed.canvas,lower=asset.get("style")=="Lower third"))
        ed.extra.sync(); ed.stage.refresh(); ed.timeline.update(); ed.log(f"Inserted creative asset: {asset['name']}")
    insert.clicked.connect(insert_asset)
    def apply_selected():
        item=listing.currentItem()
        if not item: return QMessageBox.information(d,"Templates","Choose a template first.")
        if not ed.clips: return QMessageBox.information(d,"Templates","Import clips first.")
        ed.remember(); apply_template(ed,item.data(256)); ed.log(f"Applied template: {item.data(256)['name']}. Ctrl+Z restores the previous edit."); d.accept()
    apply.clicked.connect(apply_selected)
    d.exec()
