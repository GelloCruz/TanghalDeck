"""Project health insights and opt-in workflow automation for Hulma."""
from __future__ import annotations

import json, os
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QListWidget,
    QListWidgetItem,QPushButton,QMessageBox,QInputDialog,QCheckBox,QPlainTextEdit)


from hulma_project_intelligence_core import inspect_project


def workflow_store(): return QSettings("Hulma","Editor")


def saved_workflows():
    try:
        raw=workflow_store().value("workflows","[]")
        data=json.loads(raw) if isinstance(raw,str) else raw
        return [x for x in data if isinstance(x,dict) and x.get("name") and isinstance(x.get("steps"),list)]
    except Exception: return []


def save_workflow(name, steps):
    name=str(name).strip()[:60]
    if not name: raise ValueError("Workflow name is required.")
    rows=[x for x in saved_workflows() if x["name"].casefold()!=name.casefold()]
    rows.append({"name":name,"steps":steps})
    workflow_store().setValue("workflows",json.dumps(rows,ensure_ascii=False))
    workflow_store().setValue("workflow/" + name.lower().replace("/","-"), json.dumps(steps,ensure_ascii=False))
    return rows



def delete_workflow(name):
    name=str(name).strip()
    rows=[x for x in saved_workflows() if x["name"].casefold()!=name.casefold()]
    workflow_store().setValue("workflows",json.dumps(rows,ensure_ascii=False))
    workflow_store().remove("workflow/" + name.lower().replace("/","-"))
    return rows


def saved_workflows_dialog(parent, ed):
    """Show reusable workflows as an inspectable step sequence and allow a reviewed run."""
    d=QDialog(parent); d.setWindowTitle("Hulma · Saved Workflows"); d.resize(760,500)
    root=QVBoxLayout(d)
    root.addWidget(QLabel("Saved workflows are stored locally in Hulma settings. Select one to inspect its exact steps."))
    body=QHBoxLayout(); root.addLayout(body,1)
    names=QListWidget(); names.setMinimumWidth(210); body.addWidget(names)
    detail=QPlainTextEdit(); detail.setReadOnly(True); detail.setPlaceholderText("Choose a workflow to see its steps."); body.addWidget(detail,1)
    rows=saved_workflows()
    for row in rows: names.addItem(row["name"])
    def show(row):
        if row is None: detail.clear(); return
        steps=row.get("steps",[])
        lines=[f"WORKFLOW: {row['name']}", "", f"{len(steps)} step(s)", ""]
        for i,step in enumerate(steps,1):
            action=str(step.get("do","unknown")).replace("_"," ").title()
            value=step.get("value")
            lines.append(f"{i:02d}. {action}" + (f" — {value}" if value not in (None,"") else ""))
        detail.setPlainText("\n".join(lines))
    names.currentRowChanged.connect(lambda i: show(rows[i] if 0<=i<len(rows) else None))
    if rows: names.setCurrentRow(0)
    else: detail.setPlainText("No saved workflows yet. Use Save workflow… in Project Intelligence to create one.")
    actions=QHBoxLayout(); root.addLayout(actions)
    run=QPushButton("Run selected workflow"); remove=QPushButton("Delete workflow"); close=QPushButton("Close")
    actions.addWidget(run); actions.addWidget(remove); actions.addStretch(); actions.addWidget(close)
    run.setEnabled(bool(rows)); remove.setEnabled(bool(rows))
    def run_selected():
        i=names.currentRow()
        if not 0<=i<len(rows): return
        if ed.busy() or ed.agent.queue or ed.agent.waiting:
            return QMessageBox.information(d,"Hulma is busy","Finish the current operation before running a workflow.")
        row=rows[i]
        # Agent.start validates the plan and asks for explicit approval before applying it.
        ed.agent.start("run " + row["name"], row["steps"], "Loaded saved workflow: " + row["name"])
        d.accept()
    def remove_selected():
        i=names.currentRow()
        if not 0<=i<len(rows): return
        name=rows[i]["name"]
        if QMessageBox.question(d,"Delete workflow",f"Delete the saved workflow '{name}'?",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes: return
        delete_workflow(name); rows.pop(i); names.takeItem(i)
        if rows: names.setCurrentRow(min(i,len(rows)-1))
        else: detail.setPlainText("No saved workflows yet.")
        run.setEnabled(bool(rows)); remove.setEnabled(bool(rows))
    run.clicked.connect(run_selected); remove.clicked.connect(remove_selected); close.clicked.connect(d.accept)
    d.exec()

def intelligence_dialog(parent, ed):
    report=inspect_project(ed.clips,ed.layers,ed.sounds)
    d=QDialog(parent); d.setWindowTitle("Hulma · Project Intelligence"); d.resize(650,520)
    root=QVBoxLayout(d)
    root.addWidget(QLabel(f"Project snapshot · {report.get('clip_count',0)} clips · {report['duration']:.1f}s · {report.get('layer_count',0)} layers · {report.get('audio_count',0)} audio assets"))
    listing=QListWidget(); root.addWidget(listing,1)
    for level,title,detail in report["issues"]:
        item=QListWidgetItem(f"{level.upper()} · {title}\n{detail}"); listing.addItem(item)
    for title,detail in report["recommendations"]:
        listing.addItem(QListWidgetItem(f"SUGGESTION · {title}\n{detail}"))
    if not listing.count(): listing.addItem("No structural issues found. Review creative choices before export.")
    root.addWidget(QLabel("Checks cover project structure and file availability, not rendered black frames, audio clipping, subtitle collisions or lip-sync."))
    row=QHBoxLayout(); root.addLayout(row)
    save=QPushButton("Save workflow…"); browse=QPushButton("View saved workflows…"); close=QPushButton("Close")
    row.addStretch(); row.addWidget(browse); row.addWidget(save); row.addWidget(close)
    browse.clicked.connect(lambda: saved_workflows_dialog(d,ed))
    close.clicked.connect(d.accept)
    def save_current():
        name,ok=QInputDialog.getText(d,"Save workflow","Name this reusable workflow:")
        if not ok or not name.strip(): return
        chooser=QDialog(d); chooser.setWindowTitle("Choose workflow steps")
        layout=QVBoxLayout(chooser); layout.addWidget(QLabel("Select the repeatable operations to save. No media paths or project content will be stored."))
        choices=[("fade","Add opening and closing fades"),("voice","Enhance clip dialogue"),("captions","Generate speech captions"),("silence","Remove silence"),("color","Apply color improvement"),("stabilize","Stabilize footage")]
        boxes=[]
        for key,label in choices:
            box=QCheckBox(label); box.setChecked(key in ("fade","captions")); box.setProperty("step",key); layout.addWidget(box); boxes.append(box)
        actions=QHBoxLayout(); layout.addLayout(actions); actions.addStretch()
        no=QPushButton("Cancel"); yes=QPushButton("Save workflow"); actions.addWidget(no); actions.addWidget(yes)
        no.clicked.connect(chooser.reject); yes.clicked.connect(chooser.accept)
        if chooser.exec()!=QDialog.Accepted: return
        steps=[{"do":box.property("step")} for box in boxes if box.isChecked()]
        if not steps: return QMessageBox.information(d,"Workflow","Select at least one step.")
        save_workflow(name,steps)
        QMessageBox.information(d,"Workflow saved",f"Saved '{name.strip()}'. Run it later by typing: run {name.strip()} in the AI assistant.")
    save.clicked.connect(save_current)
    d.exec()
    return report
