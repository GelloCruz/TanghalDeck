"""Saved instrument sounds with categories and favorites."""
import json
import tkinter as tk
from tkinter import simpledialog, ttk

CATEGORIES = ("Piano", "Keys", "Organ", "Synth", "Pads", "Strings", "Bass", "Drums", "Effects")


class Library:
    def __init__(self, path):
        self.path = path
        try:
            self.items = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.items = []
        except Exception:
            path.replace(path.with_suffix(".damaged"))   # keep it; never overwrite
            self.items = []

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.items), encoding="utf-8")
        temp.replace(self.path)

    def find(self, view):
        return sorted((i for i in self.items if view == "All" or i["category"] == view
                       or (view == "Favorites" and i.get("favorite"))), key=lambda i: i["name"].casefold())

    def step(self, last, delta):
        """Next or previous sound: favorites if there are any, otherwise all."""
        items = self.find("Favorites") or self.find("All")
        if not items:
            return None
        if last not in items:
            return items[0 if delta > 0 else -1]
        return items[(items.index(last) + delta) % len(items)]


def open_window(parent, library, current, apply):
    """current() returns (plugin path, state) or None; apply(item) loads a saved sound."""
    top = tk.Toplevel(parent)
    top.title("Preset Library")
    view = ttk.Combobox(top, values=("All", "Favorites", *CATEGORIES), state="readonly")
    view.set("All")
    view.pack(fill="x", padx=6, pady=4)
    box = tk.Listbox(top, width=46, height=14)
    box.pack(fill="both", expand=True, padx=6)
    shown = []

    def refresh(*_):
        shown[:] = library.find(view.get())
        box.delete(0, "end")
        for item in shown:
            box.insert("end", f"{'★ ' if item.get('favorite') else ''}{item['name']}  [{item['category']}]")

    def chosen():
        return shown[box.curselection()[0]] if box.curselection() else None

    def change(action):
        item = chosen()
        if item is None:
            return
        if action == "favorite":
            item["favorite"] = not item.get("favorite")
        elif action == "rename":
            name = simpledialog.askstring("Rename", "New name", initialvalue=item["name"], parent=top)
            item["name"] = name or item["name"]
        else:
            library.items.remove(item)
        library.save()
        refresh()

    def add():
        sound = current()
        category = view.get() if view.get() in CATEGORIES else "Keys"
        name = sound and simpledialog.askstring("Save sound", f"Name (category: {category})", parent=top)
        if name:
            library.items.append({"name": name, "category": category, "path": sound[0], "state": sound[1]})
            library.save()
            refresh()

    buttons = ttk.Frame(top, padding=6)
    buttons.pack()
    for text, command in (("Load", lambda: chosen() and apply(chosen())), ("Save current", add),
                          ("★ Favorite", lambda: change("favorite")), ("Rename", lambda: change("rename")),
                          ("Delete", lambda: change("delete"))):
        ttk.Button(buttons, text=text, command=command).pack(side="left", padx=2)
    view.bind("<<ComboboxSelected>>", refresh)
    box.bind("<Double-Button-1>", lambda e: chosen() and apply(chosen()))
    refresh()
