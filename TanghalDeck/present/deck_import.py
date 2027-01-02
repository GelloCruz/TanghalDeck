"""Open a PowerPoint (.pptx) as an editable Deck Studio deck."""
import hashlib, io
from pathlib import Path

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
EMU = 12700
PRESETS = {"rect": "rect", "roundRect": "round", "ellipse": "oval", "triangle": "triangle",
           "rightArrow": "arrow", "star5": "star", "line": "line"}


class Reader:
    def __init__(self, path, folder):
        from pptx import Presentation
        self.prs = Presentation(path)
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        wide, high = self.prs.slide_width / EMU, self.prs.slide_height / EMU
        self.k = min(960 / wide, 540 / high)
        self.dx, self.dy = (960 - wide * self.k) / 2, (540 - high * self.k) / 2

    # ----- colours -----
    def load_theme(self, master):
        from lxml import etree
        self.colors, self.fonts = {}, {}
        for rel in master.part.rels.values():
            if rel.reltype.endswith("/theme"):
                root = etree.fromstring(rel.target_part.blob)
                for node in root.find(f".//{A}clrScheme"):
                    value = node[0].get("val") if node[0].tag == A + "srgbClr" else node[0].get("lastClr")
                    self.colors[node.tag[len(A):]] = value or "000000"
                for key, tag in (("+mj-lt", "majorFont"), ("+mn-lt", "minorFont")):
                    face = root.find(f".//{A}{tag}/{A}latin")
                    if face is not None:
                        self.fonts[key] = face.get("typeface")
        mapping = master._element.find(P + "clrMap")
        self.mapping = dict(mapping.attrib) if mapping is not None else {}

    def color(self, holder):
        """'#rrggbb' from a node that holds srgbClr / schemeClr / sysClr / prstClr, or None."""
        if holder is None:
            return None
        for node in holder:
            tag = node.tag[len(A):]
            if tag == "srgbClr":
                value = node.get("val")
            elif tag == "schemeClr":
                name = node.get("val")
                name = self.mapping.get(name, name)
                value = self.colors.get(name)
            elif tag == "sysClr":
                value = node.get("lastClr")
            elif tag == "prstClr":
                value = {"black": "000000", "white": "ffffff", "red": "ff0000"}.get(node.get("val"), "808080")
            else:
                continue
            if not value:
                return None
            rgb = [int(value[n:n + 2], 16) for n in (0, 2, 4)]
            mods = {m.tag[len(A):]: int(m.get("val", 0)) / 100000 for m in node}
            rgb = [v * mods.get("lumMod", 1) + 255 * mods.get("lumOff", 0) for v in rgb]
            if "tint" in mods:
                rgb = [255 - (255 - v) * mods["tint"] for v in rgb]
            if "shade" in mods:
                rgb = [v * mods["shade"] for v in rgb]
            return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in rgb)
        return None

    def fill_of(self, props):
        if props is None:
            return None
        if props.find(A + "noFill") is not None:
            return ""
        solid = props.find(A + "solidFill")
        if solid is not None:
            return self.color(solid)
        stop = props.find(f"{A}gradFill/{A}gsLst/{A}gs")
        return self.color(stop) if stop is not None else None

    # ----- video -----
    def starts_itself(self, slide, shape_id):
        """True only when the slide's timeline plays this video without a click."""
        for command in slide._element.iter(P + "cmd"):
            target = command.find(f".//{P}spTgt")
            if command.get("cmd", "").startswith("playFrom") and target is not None \
                    and target.get("spid") == str(shape_id):
                return any(node.get("nodeType") in ("afterEffect", "withEffect")
                           for node in command.iterancestors(P + "cTn"))
        return False

    # ----- files -----
    def keep(self, blob, ext):
        path = self.folder / (hashlib.sha1(blob).hexdigest()[:16] + ext.lower())
        if not path.exists():
            path.write_bytes(blob)
        return str(path)

    def related(self, part, rid):
        target = part.related_part(rid)
        return self.keep(target.blob, Path(str(target.partname)).suffix)

    # ----- backgrounds -----
    def background(self, slide):
        for owner in (slide, slide.slide_layout, slide.slide_layout.slide_master):
            bg = owner._element.find(f"{P}cSld/{P}bg")
            if bg is None:
                continue
            props = bg.find(P + "bgPr")
            if props is None:
                return self.color(bg.find(P + "bgRef")) or "#ffffff", ""
            blip = props.find(f"{A}blipFill/{A}blip")
            if blip is not None:
                return "#ffffff", self.related(owner.part, blip.get(R + "embed"))
            return self.fill_of(props) or "#ffffff", ""
        return "#" + self.colors.get("lt1", "FFFFFF"), ""

    # ----- text styles, inherited as PowerPoint does -----
    def style_chain(self, shape, slide):
        """List styles, nearest first, that a paragraph in this shape inherits from."""
        chain = [shape._element.find(f"{P}txBody/{A}lstStyle")]
        master = slide.slide_layout.slide_master
        group = "otherStyle"
        if shape.is_placeholder:
            fmt = shape.placeholder_format
            kind = str(fmt.type).split()[0]
            group = "titleStyle" if "TITLE" in kind and "SUB" not in kind else "bodyStyle"
            for owner in (slide.slide_layout, master):
                for ph in owner.placeholders:
                    pf = ph.placeholder_format
                    same = pf.idx == fmt.idx or str(pf.type).split()[0].replace("CENTER_", "") == kind.replace("CENTER_", "")
                    if same:
                        chain.append(ph._element.find(f"{P}txBody/{A}lstStyle"))
                        break
        chain.append(master._element.find(f"{P}txStyles/{P}{group}"))
        return [c for c in chain if c is not None], group

    def text_of(self, shape, slide, k):
        """(item fields, spans) for the words in a shape, or None."""
        body = shape._element.find(P + "txBody")
        if body is None or not shape.text_frame.text.strip():
            return None
        chain, group = self.style_chain(shape, slide)
        auto = body.find(f"{A}bodyPr/{A}normAutofit")
        shrink = int(auto.get("fontScale", 100000)) / 100000 if auto is not None else 1
        lines, styles, align, numbers = [], [], None, {}
        for para in shape.text_frame.paragraphs:
            ppr = para._p.pPr
            level = para.level
            levels = [ppr] + [c.find(f"{A}lvl{level + 1}pPr") for c in chain]
            levels = [x for x in levels if x is not None]
            defaults = [x.find(A + "defRPr") for x in levels]

            def attr(run_pr, name):
                for node in [run_pr] + defaults:
                    if node is not None and node.get(name) is not None:
                        return node.get(name)

            def look(run_pr):
                color = face = None
                for node in [run_pr] + defaults:
                    if node is None:
                        continue
                    color = color or self.color(node.find(A + "solidFill"))
                    latin = node.find(A + "latin")
                    face = face or (latin.get("typeface") if latin is not None else None)
                face = face or ("+mj-lt" if group == "titleStyle" else "+mn-lt")
                return dict(size=max(6, round(int(attr(run_pr, "sz") or 1800) / 100 * shrink * k)),
                            bold=attr(run_pr, "b") in ("1", "true"), italic=attr(run_pr, "i") in ("1", "true"),
                            underline=attr(run_pr, "u") not in (None, "none"),
                            strike=attr(run_pr, "strike") not in (None, "noStrike"),
                            font=self.fonts.get(face, face) or "Calibri",
                            color=color or "#" + self.colors.get(self.mapping.get("tx1", "dk1"), "000000"))

            if align is None:
                align = next((x.get("algn") for x in levels if x.get("algn")), "l")
            bullet = ""
            for x in levels:
                if x.find(A + "buNone") is not None:
                    break
                if x.find(A + "buAutoNum") is not None:
                    numbers[level] = numbers.get(level, 0) + 1
                    bullet = f"{numbers[level]}. "
                    break
                if x.find(A + "buChar") is not None:
                    bullet = "• "
                    break
            text, marks = "", []
            for node in para._p:
                if node.tag in (A + "r", A + "fld"):
                    words = node.findtext(A + "t") or ""
                    marks += [look(node.find(A + "rPr"))] * len(words)
                    text += words
                elif node.tag == A + "br":
                    marks.append(marks[-1] if marks else look(None))
                    text += "\n"
            if text.strip():
                lead = "    " * level + bullet
                marks = [marks[0]] * len(lead) + marks
                text = lead + text
            lines.append(text)
            styles.append(marks or [look(para._p.find(A + "endParaRPr"))])
        full = "\n".join(lines)
        flat = []
        for n, (line, marks) in enumerate(zip(lines, styles)):
            flat += marks[:len(line)]
            if n + 1 < len(lines):
                flat.append(marks[-1])
        base = next((s for ch, s in zip(full, flat) if not ch.isspace() and ch != "•"), flat[0] if flat else None)
        anchor = None
        for owner in [shape] + ([slide.slide_layout, slide.slide_layout.slide_master] if shape.is_placeholder else []):
            if owner is shape:
                pr = body.find(A + "bodyPr")
            else:
                ph = next((p for p in owner.placeholders
                           if p.placeholder_format.type == shape.placeholder_format.type), None)
                pr = ph._element.find(f"{P}txBody/{A}bodyPr") if ph is not None else None
            if pr is not None and pr.get("anchor"):
                anchor = pr.get("anchor")
                break
        fields = dict(base, text=full, align={"ctr": "center", "r": "right", "just": "justify"}.get(align, "left"),
                      valign={"ctr": "middle", "b": "bottom"}.get(anchor, "top"))
        spans = [{k2: v for k2, v in s.items() if v != base[k2]} for s in flat]
        return fields, spans

    # ----- shapes -----
    def shapes(self, shapes, slide, place, group, out):
        """place(x, y, w, h) turns a shape's own numbers into slide points."""
        for shape in shapes:
            try:
                self.one(shape, slide, place, group, out)
            except Exception as exc:                    # one odd object must not stop the whole file
                print("PowerPoint import: skipped", getattr(shape, "name", "?"), exc)

    def one(self, shape, slide, place, group, out):
        import deck_runs
        node = shape._element
        tag = node.tag
        if tag == P + "grpSp":
            xfrm = node.find(f"{P}grpSpPr/{A}xfrm")
            off, ext, choff, chext = (xfrm.find(A + n) for n in ("off", "ext", "chOff", "chExt"))
            sx = int(ext.get("cx")) / max(1, int(chext.get("cx")))
            sy = int(ext.get("cy")) / max(1, int(chext.get("cy")))

            def inner(x, y, w, h):
                return place(int(off.get("x")) + (x - int(choff.get("x"))) * sx,
                             int(off.get("y")) + (y - int(choff.get("y"))) * sy, w * sx, h * sy)
            return self.shapes(shape.shapes, slide, inner, group or f"g{shape.shape_id}", out)
        if None in (shape.left, shape.top, shape.width, shape.height):
            return
        x, y, w, h = place(shape.left, shape.top, shape.width, shape.height)
        box = dict(x=x, y=y, w=max(w, 2), h=max(h, 2))
        if group:
            box["group"] = group
        angle = float(getattr(shape, "rotation", 0) or 0)
        if angle:
            box["angle"] = angle
        media = node.find(f".//{A}videoFile")
        sound = node.find(f".//{A}audioFile")
        if media is not None or sound is not None:
            link = (media if media is not None else sound).get(R + "link")
            rel = shape.part.rels[link]
            if not rel.is_external:
                out.append(dict(box, type="video" if media is not None else "audio", loop=False,
                                autoplay=True,
                                autostart=media is not None and self.starts_itself(slide, shape.shape_id),
                                volume=100, path=self.keep(rel.target_part.blob,
                                                           Path(str(rel.target_part.partname)).suffix)))
            return
        blip = node.find(f"{P}blipFill/{A}blip")
        if tag == P + "pic" and blip is not None:
            item = dict(box, type="image", path=self.related(shape.part, blip.get(R + "embed")))
            crop = [shape.crop_left, shape.crop_top, shape.crop_right, shape.crop_bottom]
            if any(c > 0 for c in crop):
                item["crop"] = [max(0, c) for c in crop]
            xfrm = node.find(f"{P}spPr/{A}xfrm")
            if xfrm is not None:
                for key, name in (("flip", "flipH"), ("flipv", "flipV")):
                    if xfrm.get(name) == "1":
                        item[key] = True
            out.append(item)
            return
        if getattr(shape, "has_table", False) and shape.has_table:
            table = shape.table
            cells = [[c.text for c in row.cells] for row in table.rows]
            size = next((r.font.size.pt for row in table.rows for c in row.cells
                         for p in c.text_frame.paragraphs for r in p.runs if r.font.size), 18)
            out.append(dict(box, type="table", cells=cells, header=bool(table.first_row), size=round(size * self.k),
                            font="Calibri", color="", bold=False, italic=False, fill="#4472c4", outline="#8a8f99"))
            return
        if tag == P + "graphicFrame":
            out.append(dict(box, type="rect", fill="", outline="#8a8f99", line_w=1))
            out.append(dict(box, type="text", text="[Chart / SmartArt: open in PowerPoint]", size=18, font="Calibri",
                            bold=False, italic=True, align="center", valign="middle", color="#8a8f99"))
            return
        props = node.find(P + "spPr")
        preset = props.find(A + "prstGeom") if props is not None else None
        kind = PRESETS.get(preset.get("prst"), "rect") if preset is not None else "rect"
        fill = self.fill_of(props)
        style = node.find(P + "style")
        if fill is None and style is not None:
            ref = style.find(A + "fillRef")
            fill = self.color(ref) if ref is not None and ref.get("idx") != "0" else ""
        line = props.find(A + "ln") if props is not None else None
        edge = self.fill_of(line)
        if tag == P + "cxnSp":
            kind, fill, edge = "line", edge or "#808080", ""
            box["h"], box["w"] = max(box["h"], 2), max(box["w"], 2)
        text = self.text_of(shape, slide, self.k) if tag == P + "sp" else None
        if fill or edge:
            item = dict(box, type=kind, fill=fill or "")
            if edge:
                item.update(outline=edge, line_w=max(1, int(line.get("w", EMU)) / EMU * self.k))
            out.append(item)
        if text:
            fields, spans = text
            item = dict(box, type="text", **fields)
            deck_runs.store(item, spans)
            out.append(item)

    # ----- the whole file -----
    def slides(self):
        deck, group = [], 0
        for slide in self.prs.slides:
            master = slide.slide_layout.slide_master
            self.load_theme(master)
            bg, picture = self.background(slide)
            items = []

            def place(x, y, w, h):
                s = self.k / EMU
                return x * s + self.dx, y * s + self.dy, w * s, h * s
            if slide._element.get("showMasterSp", "1") != "0":    # logos and bars from the design
                for owner in (master, slide.slide_layout):
                    self.shapes([s for s in owner.shapes if not s.is_placeholder], slide, place, "", items)
            self.shapes(slide.shapes, slide, place, "", items)
            notes = ""
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                notes = slide.notes_slide.notes_text_frame.text
            entry = {"theme": "Clean", "bg": bg, "bgimage": picture, "items": items, "notes": notes}
            if slide._element.get("show") == "0":
                entry["hidden"] = True
            deck.append(entry)
        if not deck:
            raise ValueError("This presentation has no slides.")
        return deck


def read(path, folder):
    return Reader(path, folder).slides()
