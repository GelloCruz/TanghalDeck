"""Switch between Light and Dark while the app is running.

Every widget still holding a colour of the old theme gets the matching colour of the new one.
The screens shown to the audience are left alone."""
import tkinter as tk

BACKS = ("BG", "CARD", "PANEL", "BTN", "ROW", "BTN_HOVER", "THUMB_LINE", "INPUT", "BORDER", "ROW_CUR",
         "ACCENT", "DANGER_HOVER")
INKS = ("FG", "MUTED", "ACCENT_TXT", "GOOD", "BAD", "ON_ACCENT")
TEXT_OPTIONS = ("fg", "activeforeground", "insertbackground", "selectforeground", "disabledforeground")
OPTIONS = TEXT_OPTIONS + ("bg", "activebackground", "highlightbackground", "highlightcolor", "selectcolor",
                          "selectbackground", "troughcolor", "readonlybackground", "buttonbackground")


def tables(old, new, mix):
    """(colours of surfaces, colours of text): old value -> new value."""
    backs, inks = {}, {}
    for keys, table in ((BACKS, backs), (INKS, inks)):
        for key in keys:                                    # the first name wins where two are alike
            table.setdefault(old[key].lower(), new[key])
    for theme, table in ((old, backs),):                    # hover shade of the accent buttons
        shade = lambda t: mix(t["ACCENT"], "#000000" if t["ON_ACCENT"] == "#ffffff" else "#ffffff", 0.2)
        table.setdefault(shade(theme), shade(new))
    return backs, inks


def paint(widget, backs, inks, skip):
    """Recolour one widget and everything inside it."""
    if str(widget) in skip:
        return
    text, surface = {**backs, **inks}, {**inks, **backs}
    try:
        known = widget.keys()
    except (tk.TclError, AttributeError):
        known = ()
    for option in OPTIONS:
        if option not in known:
            continue
        try:
            table = text if option in TEXT_OPTIONS else surface
            found = table.get(str(widget.cget(option)).lower())
            if found:
                widget.configure(**{option: found})
        except tk.TclError:
            pass
    if isinstance(widget, tk.Canvas):
        for item in widget.find_all():
            kind = widget.type(item)
            for option in ("fill", "outline"):
                try:
                    value = str(widget.itemcget(item, option)).lower()
                    found = (text if kind == "text" else surface).get(value)
                    if found and value != "#ffffff":        # plain white drawings stay white
                        widget.itemconfigure(item, **{option: found})
                except tk.TclError:
                    pass
    tones = getattr(widget, "tones", None)                  # a button's normal and hover colours
    if tones:
        widget.tones = tuple(surface.get(c.lower(), c) for c in tones)
    for child in widget.winfo_children():
        paint(child, backs, inks, skip)
    redraw = getattr(widget, "redraw", None)
    if callable(redraw):
        redraw()


def switch(app, ui, name):
    """Change the running dashboard to the theme 'name'."""
    new = ui.THEMES[name]
    old = {key: getattr(ui, key) for key in new}
    if old == new:
        return
    backs, inks = tables(old, new, ui.mix)
    screens = list(app.windows.values()) + list(app.stages.values())
    skip = {str(s.win) for s in screens if getattr(s, "win", None) is not None}
    ui.set_theme(name)
    ui.style_widgets(app.root)
    app._cfg_cache.clear()
    paint(app.root, backs, inks, skip)
