"""VST3 scanning (each plugin in its own program), custom folders, enable/disable."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

import vst_host


def probe(path):
    try:
        from pedalboard import load_plugin
        plugin = vst_host.load_plugin_fast(path)
        kind = "instrument" if plugin.is_instrument else "effect"
        return {"kind": kind, "manufacturer": getattr(plugin, "manufacturer_name", ""), "error": ""}
    except Exception as exc:
        return {"kind": "", "manufacturer": "", "error": str(exc)}


def scan_one(path):
    """A crashing or hanging plugin only takes down this helper."""
    handle, out = tempfile.mkstemp(suffix=".json")
    os.close(handle)
    program = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, os.path.abspath(sys.argv[0])]
    try:
        try:
            subprocess.run(program + ["--instruments", str(Path(out).parent), "--scan", path, out], timeout=180)
        except subprocess.TimeoutExpired:
            pass                 # it may have written its result before it got stuck
        return json.loads(Path(out).read_text(encoding="utf-8"))
    except Exception:
        return {"kind": "", "manufacturer": "", "error": "Crashed or took too long while scanning"}
    finally:
        Path(out).unlink(missing_ok=True)


class Manager:
    def __init__(self, path):
        self.path, self.busy = path, ""
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        self.folders, self.plugins = data.get("folders", []), data.get("plugins", {})

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps({"folders": self.folders, "plugins": self.plugins}), encoding="utf-8")
        temp.replace(self.path)

    def scan(self, force=False, probe_one=scan_one):
        found = {}
        for item in vst_host.scan_vst3_plugins(self.folders):
            path, old = item["path"], self.plugins.get(item["path"])
            try:
                stamp = os.path.getmtime(path)
            except OSError:
                continue         # removed while scanning; do not stop the whole scan
            # a plugin that failed before is tried again: an app update may have fixed the loading
            if force or not old or old.get("stamp") != stamp or (old.get("error") and old.get("enabled", True)):
                self.busy = f"Scanning {item['name']}…"
                new = probe_one(path)
                old = dict(new, name=item["name"], stamp=stamp, enabled=(old or {}).get("enabled", True),
                           **{k: old[k] for k in ("favorite", "category") if old and k in old})
            found[path] = old
        # opened with Browse from outside the scanned folders: keep it while the file is there
        found.update({path: p for path, p in list(self.plugins.items())
                      if path not in found and p.get("browsed") and os.path.exists(path)})
        self.plugins, self.busy = found, ""
        self.save()

    def seed(self, found):
        """List what is in the VST3 folders when no scan has found an instrument yet.
        No "stamp" is stored, so the next scan still checks these files."""
        for item in found:
            old = self.plugins.get(item["path"], {})
            if not old.get("kind"):
                self.plugins[item["path"]] = {
                    "name": item["name"], "kind": "instrument", "manufacturer": "", "error": "",
                    "enabled": old.get("enabled", True),
                    **{k: old[k] for k in ("favorite", "category") if k in old}}

    def usable(self, path):
        return self.plugins.get(path, {}).get("enabled", True)

    def filtered(self, view):
        """Instruments in one view: All, Favorites or a category."""
        found = [i for i in self.instruments() if view == "All"
                 or (view == "Favorites" and self.plugins[i["path"]].get("favorite"))
                 or self.plugins[i["path"]].get("category") == view]
        if view == "All":        # a failed scan stays visible, so it can still be tried with Load
            found += [{"name": p["name"] + " (scan failed)", "path": path} for path, p in self.plugins.items()
                      if p.get("error") and not p.get("kind") and p.get("enabled", True)]
        return found

    def remember(self, path):
        """Add or repair the entry of an instrument that has just loaded."""
        old = self.plugins.get(path, {})
        if old.get("kind") == "instrument" and not old.get("error"):
            return
        self.plugins[path] = dict(old, browsed=True, name=old.get("name") or Path(path).stem, kind="instrument",
                                  manufacturer=old.get("manufacturer", ""), error="",
                                  enabled=old.get("enabled", True))
        self.save()

    def mark(self, path, **change):
        self.plugins[path].update(change)
        self.save()

    def instruments(self):
        return [{"name": p["name"], "path": path} for path, p in self.plugins.items()
                if p["kind"] == "instrument" and p["enabled"]]


def open_window(parent, manager, changed):
    top = tk.Toplevel(parent)
    top.title("Plugin Manager")
    columns = ("name", "maker", "type", "status")
    tree = ttk.Treeview(top, columns=columns, show="headings", height=14)
    for column, width in zip(columns, (200, 150, 90, 260)):
        tree.heading(column, text=column.title())
        tree.column(column, width=width)
    tree.pack(fill="both", expand=True, padx=6, pady=6)
    info = tk.StringVar()
    ttk.Label(top, textvariable=info).pack()
    worker = [None]

    def refresh():
        tree.delete(*tree.get_children())
        for path, p in list(manager.plugins.items()):
            status = p["error"] or ("Enabled" if p["enabled"] else "Disabled")
            tree.insert("", "end", iid=path, values=(p["name"], p["manufacturer"], p["kind"], status))

    def watch():
        if not top.winfo_exists():
            return
        if worker[0] and worker[0].is_alive():
            info.set(manager.busy)
            top.after(200, watch)
            return
        info.set(f"{len(manager.plugins)} plugins")
        refresh()
        changed()

    def scan(force=False):
        if not (worker[0] and worker[0].is_alive()):
            worker[0] = threading.Thread(target=manager.scan, args=(force,), daemon=True)
            worker[0].start()
            watch()

    def add_folder():
        folder = filedialog.askdirectory(parent=top)
        if folder and folder not in manager.folders:
            manager.folders.append(folder)
            scan()

    def toggle():
        for path in tree.selection():
            manager.plugins[path]["enabled"] = not manager.plugins[path]["enabled"]
        manager.save()
        refresh()
        changed()

    buttons = ttk.Frame(top, padding=6)
    buttons.pack()
    for text, command in (("Scan new", scan), ("Rescan all", lambda: scan(True)),
                          ("Add folder…", add_folder), ("Enable / Disable", toggle)):
        ttk.Button(buttons, text=text, command=command).pack(side="left", padx=2)
    refresh()
    scan()
