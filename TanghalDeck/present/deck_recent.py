"""Recent presentations: every deck made in Deck Studio, saved or not, shown as cards."""
import hashlib, json, os, re, time, uuid, tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox


def folder(data_dir):
    return Path(data_dir) / "deck_recent"


def title_of(path, name, slides):
    if path:
        return Path(path).stem
    if name:
        return name
    for item in slides[0].get("items", []):
        words = item.get("text", "").strip()
        if item.get("type") == "text" and words not in ("", "Title", "Click to add title"):
            return words.splitlines()[0][:60]
    return "Untitled presentation"


def plain(name):
    """The name without its (1), (2)…"""
    return re.sub(r" \(\d+\)$", "", name)


def taken_names(data_dir, skip=()):
    """Names already on a card, in small letters: "Lesson" and "lesson" count as the same."""
    names = set()
    for file in folder(data_dir).glob("*.json"):
        if file.stem not in skip:
            try:
                names.add(json.loads(file.read_text(encoding="utf-8"))["name"].casefold())
            except (OSError, ValueError, KeyError):
                pass
    return names


def free_name(name, taken):
    new, n = name, 0
    while new.casefold() in taken:
        n += 1
        new = f"{plain(name)} ({n})"
    return new


def unsaved_with(data_dir, slides):
    """The id of a never-saved deck with exactly these slides, if there is one."""
    for file in folder(data_dir).glob("u*.json"):
        try:
            record = json.loads(file.read_text(encoding="utf-8"))
            if not record["path"] and record["slides"] == slides:
                return record["id"]
        except (OSError, ValueError, KeyError):
            pass
    return None


def store(data_dir, deck_id, path, slides, saved, name=None):
    """Keep one record per deck and return its id."""
    if path:
        new = "f" + hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode()).hexdigest()[:16]
    elif deck_id and deck_id.startswith("u"):
        new = deck_id
    else:                   # the id was lost (closed too soon): take the card that has these very slides
        new = unsaved_with(data_dir, slides) or "u" + uuid.uuid4().hex[:16]
        deck_id = new
    target = folder(data_dir) / f"{new}.json"
    record = dict(id=new, path=path, name=title_of(path, name, slides), slides=slides, saved=saved)
    try:
        try:
            old = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        wanted, current = record["name"], old.get("name", "")
        if wanted in (current, plain(current)):
            record["name"] = current                # keeps the number it was given
        else:
            replaced = deck_id if deck_id and deck_id.startswith("u") else None
            record["name"] = free_name(wanted, taken_names(data_dir, (new, replaced)))
        same = all(old.get(k) == v for k, v in record.items())
        record["modified"] = old["modified"] if same and "modified" in old else time.time()
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".tmp")
        temp.write_text(json.dumps(record), encoding="utf-8")
        temp.replace(target)
        if deck_id and deck_id != new and deck_id.startswith("u"):   # an unsaved deck got a file
            (folder(data_dir) / f"{deck_id}.json").unlink(missing_ok=True)
    except OSError as exc:
        print("Recent presentations:", exc)
    return new


def records(data_dir):
    autosave = Path(data_dir) / "deck_autosave.json"
    try:                                        # the deck from before this list existed
        data = json.loads(autosave.read_text(encoding="utf-8"))
        if not data.get("id"):
            data["id"] = store(data_dir, None, data.get("path"), data["slides"], data.get("saved"))
            autosave.write_text(json.dumps(data), encoding="utf-8")
    except (OSError, ValueError, KeyError, IndexError):
        pass
    found = []
    for file in folder(data_dir).glob("*.json"):
        try:
            record = json.loads(file.read_text(encoding="utf-8"))
            assert record["slides"] and record["id"] == file.stem
            found.append(record)
        except Exception as exc:
            print("Recent presentations:", file.name, exc)
    return sorted(found, key=lambda r: r.get("modified", 0), reverse=True)


def status(record):
    if not record["path"]:
        return "Not saved", "#f2b632"
    if record.get("saved") != json.dumps(record["slides"]):
        return "Unsaved changes", "#f2b632"
    return "Saved", "#3ddc84"


def ago(then):
    seconds = time.time() - then
    if seconds < 60:
        return "Just now"
    if seconds < 3600:
        return f"{int(seconds // 60)} min ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)} hr ago"
    return time.strftime("%b %d, %Y", time.localtime(then))


def open_deck(space, record):
    import deck_maker
    deck_maker.open_studio(space.app, space.mon())
    space.pages["powerpoint:deck"].studio.open_recent(record)


def show_page(space):
    import deck_maker, deck_show
    app, ui = space.app, space.ui
    page = space.new_page("powerpoint")
    px = max(1.0, page.winfo_fpixels("1i") / 96)
    head = tk.Frame(page, bg=ui.BG)
    head.pack(fill="x", padx=24, pady=(22, 0))
    tk.Label(head, text="PowerPoint", bg=ui.BG, fg=ui.FG, font=(ui.UI_FONT, 18, "bold")).pack(anchor="w")
    tk.Label(head, text="Slides are controlled from the PowerPoint remote window.", bg=ui.BG,
             fg=ui.MUTED).pack(anchor="w")
    row = tk.Frame(page, bg=ui.BG)
    row.pack(anchor="w", padx=24, pady=14)
    for n, (label, command) in enumerate((
            ("+  Create presentation", lambda: create(space)),
            ("Open presentation…", lambda: app.show_powerpoint(space.mon())),
            ("Import deck…", lambda: import_deck(space)),
            ("Show current presentation", app.show_current_powerpoint))):
        button = app.btn(row, label, command, primary=n == 0)
        button.grid(row=0, column=n, sticky="nsew", padx=(0, 8))
        row.grid_columnconfigure(n, uniform="actions")     # all as wide as the longest one

    tk.Label(page, text="Recent presentations", bg=ui.BG, fg=ui.FG,
             font=(ui.UI_FONT, 12, "bold")).pack(anchor="w", padx=24, pady=(4, 6))
    cv = tk.Canvas(page, bg=ui.BG, highlightthickness=0, yscrollincrement=int(20 * px))
    bar = tk.Scrollbar(page, command=cv.yview)
    bar.pack(side="right", fill="y")
    cv.pack(fill="both", expand=True, padx=(12, 0), pady=(0, 10))
    cv.configure(yscrollcommand=bar.set)

    renderer, thumbs = deck_show.Renderer(), app.__dict__.setdefault("recent_thumbs", {})
    view = {"round": 0, "cols": 0, "height": 0, "decks": records(ui.DATA_DIR)}
    w = int(232 * px)
    h, pad, gap = w * 9 // 16, int(10 * px), int(16 * px)
    cw, ch = w + 2 * pad, h + int(66 * px)

    def wheel(e):
        if view["height"] > cv.winfo_height():
            cv.yview_scroll(-2 if e.delta > 0 else 2, "units")
    cv.bind("<MouseWheel>", wheel)

    def remove(record):
        note = ("This presentation was never saved, so it will be gone for good."
                if not record["path"] else "The saved file stays on your computer.")
        if messagebox.askyesno("Remove from recent", f"Remove “{record['name']}”?\n\n{note}", parent=space.win):
            (folder(ui.DATA_DIR) / f"{record['id']}.json").unlink(missing_ok=True)
            view["decks"].remove(record)
            draw()

    def menu(e, record):
        m = tk.Menu(cv, tearoff=0)
        m.add_command(label="Open", command=lambda: open_deck(space, record))
        m.add_command(label="Remove from recent", command=lambda: remove(record))
        m.tk_popup(e.x_root, e.y_root)

    def rounded(x0, y0, x1, y1, r, **options):
        points = (x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1, x1 - r, y1,
                  x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0)
        return cv.create_polygon(points, smooth=True, **options)

    def short(text, limit=30):
        return text if len(text) <= limit else text[:limit - 1] + "…"

    def card(n, record):
        x = gap // 2 + n % view["cols"] * (cw + gap)
        y = 4 + n // view["cols"] * (ch + gap)
        tag = f"c{n}"
        box = rounded(x, y, x + cw, y + ch, int(12 * px), fill=ui.CARD, outline=ui.BORDER, width=1, tags=tag)
        cv.create_rectangle(x + pad, y + pad, x + pad + w, y + pad + h, fill="#000000", outline="", tags=tag)
        cv.create_text(x + pad, y + h + pad + int(18 * px), text=short(record["name"]), anchor="w",
                       fill=ui.FG, font=(ui.UI_FONT, 10, "bold"), tags=tag)
        label, colour = status(record)
        foot = y + h + pad + int(40 * px)
        cv.create_text(x + pad, foot, text="● " + label, anchor="w", fill=colour, font=(ui.UI_FONT, 8), tags=tag)
        count = len(record["slides"])
        cv.create_text(x + pad + w, foot, anchor="e", fill=ui.MUTED, font=(ui.UI_FONT, 8), tags=tag,
                       text=f"{count} slide{'s' * (count != 1)}  ·  {ago(record.get('modified', 0))}")
        cv.tag_bind(tag, "<Enter>", lambda e: (cv.itemconfig(box, outline=ui.ACCENT, width=2),
                                               cv.config(cursor="hand2")))
        cv.tag_bind(tag, "<Leave>", lambda e: (cv.itemconfig(box, outline=ui.BORDER, width=1),
                                               cv.config(cursor="")))
        cv.tag_bind(tag, "<Button-1>", lambda e: open_deck(space, record))
        cv.tag_bind(tag, "<Button-3>", lambda e: menu(e, record))
        return x + pad, y + pad, tag

    def paint(turn, places, n=0):
        """One preview at a time, so the window never freezes."""
        if turn != view["round"] or not cv.winfo_exists() or n >= len(places):
            return
        from PIL import ImageTk
        record, x, y, tag = places[n]
        key = (record["id"], record.get("modified"), w)
        try:
            if key not in thumbs:
                thumbs[key] = renderer.picture_of(record["slides"][0], w * 2).resize((w, h), 1).convert("RGB")
            photo = ImageTk.PhotoImage(thumbs[key], master=cv)
            cv.photos.append(photo)
            cv.create_image(x, y, image=photo, anchor="nw", tags=tag)
        except Exception as exc:
            print("Preview:", exc)
        cv.after(15, paint, turn, places, n + 1)

    def draw():
        view["round"] += 1
        cv.delete("all")
        cv.photos = []
        view["cols"] = max(1, cv.winfo_width() // (cw + gap))
        places = []
        for n, record in enumerate(view["decks"]):
            x, y, tag = card(n, record)
            places.append((record, x, y, tag))
        if not places:
            cv.create_text(gap // 2, 10, anchor="nw", fill=ui.MUTED, font=(ui.UI_FONT, 10),
                           text="No presentations yet. Create one and it will appear here.")
        rows = (len(places) + view["cols"] - 1) // view["cols"]
        view["height"] = rows * (ch + gap) + 8
        cv.configure(scrollregion=(0, 0, view["cols"] * (cw + gap), view["height"]))
        paint(view["round"], places)

    def resized(e):
        if max(1, e.width // (cw + gap)) != view["cols"]:
            draw()
    cv.bind("<Configure>", resized)


def import_deck(space):
    import deck_maker, deck_package
    path = filedialog.askopenfilename(parent=space.win, title="Import a deck",
                                      filetypes=[("TanghalDeck deck", "*.tdeck")])
    if not path:
        return
    try:
        copy = deck_package.import_copy(path, space.ui.DATA_DIR, taken_names(space.ui.DATA_DIR))
    except OSError as exc:
        return messagebox.showerror("Import", str(exc), parent=space.win)
    deck_maker.open_studio(space.app, space.mon())
    space.pages["powerpoint:deck"].studio.open_file(copy)


def create(space):
    """A fresh deck; the one that was open stays in the list."""
    import deck_maker
    deck_maker.open_studio(space.app, space.mon())
    space.pages["powerpoint:deck"].studio.fresh_deck()
