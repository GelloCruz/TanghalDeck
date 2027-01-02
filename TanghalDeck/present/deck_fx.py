"""Slide transitions and object animations: the catalogue, the PowerPoint XML, and the in-editor preview."""
import math, random
from PIL import Image, ImageChops, ImageDraw, ImageFont

# ---------- catalogue ----------
SIDES = (("l", "Left", -1, 0), ("r", "Right", 1, 0), ("u", "Up", 0, -1), ("d", "Down", 0, 1))
CORNERS = (("lu", "Left-Up", -1, -1), ("ru", "Right-Up", 1, -1), ("ld", "Left-Down", -1, 1), ("rd", "Right-Down", 1, 1))
HV = (("horz", "horizontal", "Horizontal"), ("vert", "vertical", "Vertical"))
WHEELS = (1, 2, 3, 4, 8)


def _transitions():
    t = {"None": None, "Cut": ("cut", {}), "Cut through black": ("cut", {"thruBlk": "1"}), "Fade": ("fade", {}),
         "Fade through black": ("fade", {"thruBlk": "1"}), "Dissolve": ("dissolve", {})}
    for d, name, *_ in SIDES:
        t[f"Push {name}"] = ("push", {"dir": d})
        t[f"Wipe {name}"] = ("wipe", {"dir": d})
    for d, name, *_ in SIDES + CORNERS:
        t[f"Cover {name}"] = ("cover", {"dir": d})
        t[f"Uncover {name}"] = ("pull", {"dir": d})
    for d, _, name in HV:
        for tag, label in (("blinds", "Blinds"), ("checker", "Checkerboard"), ("comb", "Comb"), ("randomBar", "Random bars")):
            t[f"{label} {name}"] = (tag, {"dir": d})
        for way in ("in", "out"):
            t[f"Split {name} {way.title()}"] = ("split", {"orient": d, "dir": way})
    for d, name, *_ in CORNERS:
        t[f"Strips {name}"] = ("strips", {"dir": d})
    for n in WHEELS:
        t[f"Wheel {n} spoke{'s' if n > 1 else ''}"] = ("wheel", {"spokes": str(n)})
    for tag, name in (("circle", "Circle"), ("diamond", "Diamond"), ("plus", "Plus"), ("wedge", "Wedge"),
                      ("newsflash", "Newsflash"), ("random", "Random")):
        t[name] = (tag, {})
    t["Zoom In"], t["Zoom Out"] = ("zoom", {"dir": "in"}), ("zoom", {"dir": "out"})
    return t


def _effects():
    """name: (PowerPoint preset number, parts). Parts describe where an entrance starts; an exit runs backwards."""
    e = {"Appear": (1, ()), "Fade": (10, (("filter", "fade"),)), "Dissolve": (9, (("filter", "dissolve"),))}
    for name, f in (("Left", "left"), ("Right", "right"), ("Top", "up"), ("Bottom", "down")):
        e[f"Wipe from {name}"] = (22, (("filter", f"wipe({f})"),))
    for _, f, name in HV:
        e[f"Blinds {name}"] = (3, (("filter", f"blinds({f})"),))
        e[f"Random bars {name}"] = (14, (("filter", f"randombar({f})"),))
        e[f"Stretch {name}"] = (17, (("w" if f == "horizontal" else "h", 0),))
    for way in ("in", "out"):
        for pid, tag, name in ((4, "box", "Box"), (6, "circle", "Circle"), (8, "diamond", "Diamond"), (13, "plus", "Plus")):
            e[f"{name} {way.title()}"] = (pid, (("filter", f"{tag}({way})"),))
        for _, _, name in HV:
            e[f"Split {name} {way.title()}"] = (16, (("filter", f"barn({way}{name})"),))
    e["Checkerboard Across"] = (5, (("filter", "checkerboard(across)"),))
    e["Checkerboard Down"] = (5, (("filter", "checkerboard(down)"),))
    for f, name in (("downLeft", "Left-Down"), ("upLeft", "Left-Up"), ("downRight", "Right-Down"), ("upRight", "Right-Up")):
        e[f"Strips {name}"] = (18, (("filter", f"strips({f})"),))
    for n in WHEELS:
        e[f"Wheel {n} spoke{'s' if n > 1 else ''}"] = (21, (("filter", f"wheel({n})"),))
    e["Wedge"] = (20, (("filter", "wedge"),))
    left, right, top, bottom = ("x", "0-#ppt_w/2"), ("x", "1+#ppt_w/2"), ("y", "0-#ppt_h/2"), ("y", "1+#ppt_h/2")
    for name, parts in (("Left", (left,)), ("Right", (right,)), ("Top", (top,)), ("Bottom", (bottom,)),
                        ("Top-Left", (left, top)), ("Top-Right", (right, top)),
                        ("Bottom-Left", (left, bottom)), ("Bottom-Right", (right, bottom))):
        e[f"Fly from {name}"] = (2, parts)
    fade = ("filter", "fade")
    for name, part in (("Up", ("y", "#ppt_y+.1")), ("Down", ("y", "#ppt_y-.1")),
                       ("Left", ("x", "#ppt_x+.1")), ("Right", ("x", "#ppt_x-.1"))):
        e[f"Float {name}"] = (42, (fade, part))
    e.update({"Zoom": (23, (("w", 0), ("h", 0))), "Zoom from large": (23, (("w", 2), ("h", 2), fade)),
              "Swivel": (45, (("w", 0), fade)), "Spin": (49, (("w", 0), ("h", 0), ("rot", 360), fade)),
              "Grow and turn": (31, (("w", 0), ("h", 0), ("rot", 90), fade)),
              "Rise up": (37, (("y", "#ppt_y+.35"), fade)), "Drop down": (47, (("y", "#ppt_y-.35"), fade))})
    return e


TRANSITIONS, EFFECTS = _transitions(), _effects()
SPEEDS = {"Fast": ("fast", .5), "Medium": ("med", .75), "Slow": ("slow", 1.0)}
STARTS = {"On click": "clickEffect", "With previous": "withEffect", "After previous": "afterEffect"}


# ---------- PowerPoint XML ----------
def transition_xml(page, spec):
    """spec: {"name", "speed", "after"} from the slide."""
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls, qn
    effect = TRANSITIONS.get(spec.get("name", "None"))
    after = spec.get("after")
    if not effect and not after:
        return
    timed = f' advTm="{int(after * 1000)}"' if after else ""
    inner = ""
    if effect:
        inner = f'<p:{effect[0]} ' + " ".join(f'{k}="{v}"' for k, v in effect[1].items()) + "/>"
    node = parse_xml(f'<p:transition {nsdecls("p")} spd="{SPEEDS[spec.get("speed", "Medium")][0]}"{timed}>'
                     f'{inner}</p:transition>')
    root = page._element
    timing = root.find(qn("p:timing"))
    if timing is not None:
        timing.addprevious(node)
    else:
        root.append(node)


def steps_of(items):
    """Every animation on the slide in playing order: (item index, "in"/"out", settings)."""
    found = [(a.get("order", 0), n, way, a) for n, i in enumerate(items) for way in ("in", "out")
             for a in [i.get(f"anim_{way}")] if a and a["name"] in EFFECTS]
    return [(n, way, a) for _, n, way, a in sorted(found, key=lambda f: f[:2])]


def starts_alone(item):
    """Sound starts by itself unless unticked; video only when "Play automatically" was ticked.
    Video has its own key, so the old "autoplay" kept in earlier decks no longer counts."""
    return item.get("autostart", False) if item["type"] == "video" else item.get("autoplay", True)


def timing_xml(page, shapes, items):
    """Animations and self-starting videos share one PowerPoint timeline. shapes[n] belongs to items[n]."""
    from pptx.oxml import parse_xml
    from pptx.oxml.ns import nsdecls, qn
    steps = steps_of(items)
    videos = [n for n, i in enumerate(items) if i["type"] in ("video", "audio")]     # both are media
    if not steps and not videos:
        return
    count = [2]

    def new():
        count[0] += 1
        return count[0]

    def target(n):
        return f'<p:tgtEl><p:spTgt spid="{shapes[n].shape_id}"/></p:tgtEl>'

    def behaviour(n, ms, attr="", delay=0, extra=""):
        names = f"<p:attrNameLst><p:attrName>{attr}</p:attrName></p:attrNameLst>" if attr else ""
        wait = f'<p:stCondLst><p:cond delay="{delay}"/></p:stCondLst>'
        return f'<p:cBhvr{extra}><p:cTn id="{new()}" dur="{ms}" fill="hold">{wait}</p:cTn>{target(n)}{names}</p:cBhvr>'

    def text(v):
        return f'<p:fltVal val="{v}"/>' if isinstance(v, (int, float)) else f'<p:strVal val="{v}"/>'

    def moving(n, ms, attr, a, b):
        return (f'<p:anim calcmode="lin" valueType="num">{behaviour(n, ms, attr, extra=" additive=" + chr(34) + "base" + chr(34))}'
                f'<p:tavLst><p:tav tm="0"><p:val>{text(a)}</p:val></p:tav>'
                f'<p:tav tm="100000"><p:val>{text(b)}</p:val></p:tav></p:tavLst></p:anim>')

    def visible(n, on, delay):
        return (f'<p:set>{behaviour(n, 1, "style.visibility", delay)}'
                f'<p:to><p:strVal val="{"visible" if on else "hidden"}"/></p:to></p:set>')

    def effect(n, way, a):
        preset, parts = EFFECTS[a["name"]]
        ms, entering = int(a.get("dur", .5) * 1000), way == "in"
        body = ""
        for kind, value in parts:
            if kind == "filter":
                body += f'<p:animEffect transition="{way}" filter="{value}">{behaviour(n, ms)}</p:animEffect>'
                continue
            attr = {"x": "ppt_x", "y": "ppt_y", "w": "ppt_w", "h": "ppt_h", "rot": "style.rotation"}[kind]
            final = 0 if kind == "rot" else f"#{attr}"
            start = (0 if value == 0 else f"#{attr}*{value}") if kind in "wh" else value
            body += moving(n, ms, attr, start, final) if entering else moving(n, ms, attr, final, start)
        body = visible(n, True, 0) + body if entering else body + visible(n, False, ms - 1 if parts else 0)
        bg = ' grpId="0"' if shapes[n]._element.tag == qn("p:sp") else ""
        return (f'<p:par><p:cTn id="{new()}" presetID="{preset}" presetClass="{"entr" if entering else "exit"}" '
                f'presetSubtype="0" fill="hold"{bg} nodeType="{STARTS[a.get("start", "On click")]}">'
                f'<p:stCondLst><p:cond delay="{int(a.get("delay", 0) * 1000)}"/></p:stCondLst>'
                f'<p:childTnLst>{body}</p:childTnLst></p:cTn></p:par>'), ms + int(a.get("delay", 0) * 1000)

    # groups[click][stage] = effects that start together; an "after previous" opens a new stage
    groups, auto, ends = [], [], 0
    for m, n in enumerate(v for v in videos if starts_alone(items[v])):
        auto.append(f'<p:par><p:cTn id="{new()}" presetID="1" presetClass="mediacall" presetSubtype="0" fill="hold" '
                    f'nodeType="{"withEffect" if m else "afterEffect"}"><p:stCondLst><p:cond delay="0"/></p:stCondLst>'
                    f'<p:childTnLst><p:cmd type="call" cmd="playFrom(0.0)">{behaviour(n, 1)}</p:cmd></p:childTnLst>'
                    '</p:cTn></p:par>')
    if auto:
        groups.append({"click": False, "stages": [[0, auto]]})
    for n, way, a in steps:
        start = a.get("start", "On click")
        if not groups or start == "On click":
            groups.append({"click": start == "On click", "stages": [[0, []]]})
            ends = 0
        elif start == "After previous":
            groups[-1]["stages"].append([ends, []])
        xml, length = effect(n, way, a)
        stage = groups[-1]["stages"][-1]
        stage[1].append(xml)
        ends = max(ends, stage[0] + length)
    outer = ""
    for g in groups:
        opening = '<p:cond delay="indefinite"/>' if g["click"] else \
            '<p:cond delay="indefinite"/><p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond>'
        group_id = new()
        stages = "".join(f'<p:par><p:cTn id="{new()}" fill="hold"><p:stCondLst><p:cond delay="{at}"/></p:stCondLst>'
                         f'<p:childTnLst>{"".join(parts)}</p:childTnLst></p:cTn></p:par>' for at, parts in g["stages"])
        outer += (f'<p:par><p:cTn id="{group_id}" fill="hold"><p:stCondLst>{opening}</p:stCondLst>'
                  f'<p:childTnLst>{stages}</p:childTnLst></p:cTn></p:par>')
    sequence = ""
    if outer:
        sequence = ('<p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq">'
                    f'<p:childTnLst>{outer}</p:childTnLst></p:cTn>'
                    '<p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
                    '<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst>'
                    '</p:seq>')
    media = ""
    for n in videos:
        repeat = ' repeatCount="indefinite"' if items[n].get("loop") else ""
        mute = ' mute="1"' if items[n].get("mute") else ""
        tag, volume, more = "video", 80000, ""
        if items[n]["type"] == "audio":
            tag, volume = "audio", int(items[n].get("volume", 100) * 1000)
            more = (' numSld="999"' if items[n].get("across") else "") + (
                ' showWhenStopped="0"' if items[n].get("hide") else "")
        media += (f'<p:{tag}><p:cMediaNode vol="{volume}"{mute}{more}><p:cTn id="{new()}" fill="hold" display="0"{repeat}>'
                  f'<p:stCondLst><p:cond delay="indefinite"/></p:stCondLst></p:cTn>{target(n)}</p:cMediaNode></p:{tag}>')
    built = "".join(f'<p:bldP spid="{shapes[n].shape_id}" grpId="0" animBg="1"/>'
                    for n in sorted({s[0] for s in steps}) if shapes[n]._element.tag == qn("p:sp"))
    built = f"<p:bldLst>{built}</p:bldLst>" if built else ""
    node = parse_xml(f'<p:timing {nsdecls("p")}><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" '
                     f'nodeType="tmRoot"><p:childTnLst>{sequence}{media}</p:childTnLst></p:cTn></p:par></p:tnLst>'
                     f'{built}</p:timing>')
    root = page._element
    old = root.find(qn("p:timing"))
    if old is not None:
        root.replace(old, node)
    else:
        root.append(node)


# ---------- preview ----------
def font(name, px, bold, italic):
    base = {"calibri": "calibri", "arial": "arial", "segoe ui": "segoeui", "times new roman": "times",
            "verdana": "verdana", "georgia": "georgia"}.get(name.lower(), "calibri")
    tail = ("z" if bold and italic else "b" if bold else "i" if italic else "")
    for file in (base + tail + ".ttf", base + ".ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(file, px)
        except OSError:
            pass
    return ImageFont.load_default()


def mask(kind, w, h, t):
    """White where the new picture already shows, t from 0 to 1. kind is a PowerPoint filter name."""
    name, _, arg = kind.rstrip(")").partition("(")
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    if t >= 1:
        return Image.new("L", (w, h), 255)
    if t <= 0:
        return m

    def box(x0, y0, x1, y1, fill=255):
        if x1 - x0 >= 1 and y1 - y0 >= 1:
            d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=fill)

    def shaped(draw):
        """'in' closes towards the middle, 'out' grows from it."""
        inward = arg.startswith("in")
        draw(1 - t if inward else t)
        return ImageChops.invert(m) if inward else m

    if name == "fade":
        return Image.new("L", (w, h), int(255 * t))
    if name == "wipe":
        box(*{"left": (0, 0, w * t, h), "right": (w * (1 - t), 0, w, h),
              "up": (0, 0, w, h * t), "down": (0, h * (1 - t), w, h)}[arg])
    elif name in ("blinds", "randombar", "comb"):
        flat = arg in ("horizontal", "horz")
        size, count = (h if flat else w), (6 if name == "blinds" else 40)
        order = random.Random(1).sample(range(count), count)
        for n in range(count):
            a = size * n / count
            b = a + size / count * (t if name == "blinds" else (order[n] < t * count))
            box(*((0, a, w, b) if flat else (a, 0, b, h)))
    elif name == "checkerboard" or name == "checker":
        cw, ch = w / 10, h / 6
        for x in range(10):
            for y in range(6):
                part = min(1, max(0, t * 2 - (x + y) % 2))
                if arg in ("down", "vert"):
                    box(x * cw, y * ch, (x + 1) * cw + 1, (y + part) * ch + 1)
                else:
                    box(x * cw, y * ch, (x + part) * cw + 1, (y + 1) * ch + 1)
    elif name == "dissolve":
        small = (max(1, w // 8), max(1, h // 8))
        noise = Image.frombytes("L", small, random.Random(2).randbytes(small[0] * small[1]))
        return noise.point(lambda v: 255 if v < t * 256 else 0).resize((w, h), Image.NEAREST)
    elif name in ("box", "circle", "diamond", "plus", "barn"):
        cx, cy = w / 2, h / 2

        def draw(s):
            if name == "box":
                box(cx - cx * s, cy - cy * s, cx + cx * s, cy + cy * s)
            elif name == "circle":
                r = math.hypot(cx, cy) * s
                d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
            elif name == "diamond":
                d.polygon((cx - w * s, cy, cx, cy - h * s, cx + w * s, cy, cx, cy + h * s), fill=255)
            elif name == "plus":
                box(cx - cx * s, 0, cx + cx * s, h)
                box(0, cy - cy * s, w, cy + cy * s)
            elif "Vertical" in arg:
                box(cx - cx * s, 0, cx + cx * s, h)
            else:
                box(0, cy - cy * s, w, cy + cy * s)
        return shaped(draw)
    elif name == "strips":
        dx, dy = (-1 if "Left" in arg else 1), (-1 if arg.startswith("up") else 1)
        g = Image.linear_gradient("L")
        across = g.rotate(90).resize((w, h))
        down = g.resize((w, h))
        across = ImageChops.invert(across) if dx < 0 else across
        down = ImageChops.invert(down) if dy < 0 else down
        both = ImageChops.add(across, down, 2)
        return both.point(lambda v: 255 if v <= t * 256 else 0)
    elif name in ("wheel", "wedge"):
        cx, cy, r = w / 2, h / 2, math.hypot(w, h)
        around = (cx - r, cy - r, cx + r, cy + r)
        if name == "wedge":
            d.pieslice(around, -90 - 180 * t, -90 + 180 * t, fill=255)
        else:
            spokes = int(arg or 1)
            for n in range(spokes):
                a = -90 + 360 * n / spokes
                d.pieslice(around, a, a + 360 / spokes * t + .5, fill=255)
    return m


def transition_frame(old, new, name, t):
    """One frame of slide `old` changing to slide `new` (both RGB, same size)."""
    tag, opt = TRANSITIONS[name]
    if tag == "random":
        tag, opt = "dissolve", {}
    w, h = new.size
    out = old.copy()
    black = Image.new("RGB", (w, h), "black")
    if t >= 1:
        return new.copy()
    d = opt.get("dir", "l")
    dx = -1 if d.startswith("l") else 1 if d.startswith("r") else 0
    dy = -1 if d.endswith("u") else 1 if d.endswith("d") else 0
    if tag == "cut":
        return black if opt.get("thruBlk") and t > .3 and t < .7 else new.copy() if t >= .5 else out
    if tag == "fade" and opt.get("thruBlk"):
        return Image.blend(old, black, t * 2) if t < .5 else Image.blend(black, new, t * 2 - 1)
    if tag == "push":
        out.paste(old, (int(dx * w * t), int(dy * h * t)))
        out.paste(new, (int(dx * w * (t - 1)), int(dy * h * (t - 1))))
    elif tag == "cover":
        out.paste(new, (int(-dx * w * (1 - t)), int(-dy * h * (1 - t))))
    elif tag == "pull":
        out = new.copy()
        out.paste(old, (int(dx * w * t), int(dy * h * t)))
    elif tag in ("newsflash", "zoom"):
        if tag == "zoom" and d == "out":
            out, top, s = new.copy(), old, 1 - t
        else:
            top, s = new, t
        part = top.convert("RGBA").resize((max(1, int(w * s)), max(1, int(h * s))))
        if tag == "newsflash":
            part = part.rotate(720 * (1 - t), expand=True)
        out.paste(part, ((w - part.width) // 2, (h - part.height) // 2), part)
    elif tag == "comb":
        flat = d == "horz"
        for n in range(8):
            size = (h if flat else w) // 8 + 1
            a = n * ((h if flat else w) // 8)
            part = new.crop((0, a, w, a + size) if flat else (a, 0, a + size, h))
            slide = int((w if flat else h) * (1 - t)) * (1 if n % 2 else -1)
            out.paste(part, (slide, a) if flat else (a, slide))
    else:
        kind = {"wipe": "wipe(%s)" % {"l": "right", "r": "left", "u": "down", "d": "up"}.get(d, "left"),
                "blinds": f"blinds({d})", "checker": f"checkerboard({d})", "randomBar": f"randombar({d})",
                "split": "barn(%s%s)" % (opt.get("dir"), "Horizontal" if opt.get("orient") == "horz" else "Vertical"),
                "strips": "strips(%s%s)" % ("up" if d.endswith("u") else "down", "Left" if d.startswith("l") else "Right"),
                "wheel": f"wheel({opt.get('spokes', 4)})", "circle": "circle(out)", "diamond": "diamond(out)",
                "plus": "plus(out)"}.get(tag, tag)
        out.paste(new, (0, 0), mask(kind, w, h, t))
    return out


def effect_frame(base, layer, box, name, way, t):
    """base: the slide without the object; layer: the object alone, slide-sized; box: its x, y, w, h."""
    parts = EFFECTS[name][1]
    t = t if way == "in" else 1 - t
    frame = base.copy()
    x, y, w, h = box
    if not parts:
        if t >= 1 or (way == "out" and t > 0):
            frame.paste(layer, (0, 0), layer)
        return frame
    W, H = base.size
    piece = layer.crop((x, y, x + w, y + h))
    cx, cy, sw, sh, turn, masks = x + w / 2, y + h / 2, 1.0, 1.0, 0, []
    for kind, v in parts:
        if kind == "filter":
            masks.append(v)
        elif kind == "w":
            sw = v + (1 - v) * t
        elif kind == "h":
            sh = v + (1 - v) * t
        elif kind == "rot":
            turn = v * (1 - t)
        else:
            size, full, centre = (w, W, cx) if kind == "x" else (h, H, cy)
            start = eval(v.replace("#ppt_" + ("w" if kind == "x" else "h"), str(size / full))
                          .replace("#ppt_" + kind, str(centre / full)), {"__builtins__": {}}) * full
            now = start + (centre - start) * t
            cx, cy = (now, cy) if kind == "x" else (cx, now)
    if t <= 0:
        return frame
    for m in masks:
        alpha = ImageChops.multiply(piece.getchannel("A"), mask(m, piece.width, piece.height, t))
        piece.putalpha(alpha)
    if sw * w < 1 or sh * h < 1:
        return frame
    piece = piece.resize((int(w * sw), int(h * sh)), Image.BILINEAR)
    if turn:
        piece = piece.rotate(-turn, expand=True)
    frame.paste(piece, (int(cx - piece.width / 2), int(cy - piece.height / 2)), piece)
    return frame
