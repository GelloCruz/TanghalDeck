"""Extra transitions and colour effects. Both work in the preview and in the exported video."""
import os

import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QImage

# Each mask says when a point changes to the new picture (0 = first, 1 = last).
# u, v = position across and down. The same text is used by the preview and by FFmpeg.
CUSTOM = {
    "Blinds flat": "mod(v*8,1)", "Blinds tall": "mod(u*10,1)",
    "Checkerboard": "(mod(floor(u*8)+floor(v*6),2)+mod(u*8,1))/2",
    "Diamond open": "abs(u-.5)+abs(v-.5)", "Diamond close": "1-abs(u-.5)-abs(v-.5)",
    "Plus": "min(abs(u-.5),abs(v-.5))*2", "Spiral": "mod(hypot(u-.5,v-.5)*4+atan2(v-.5,u-.5)/6.2832+.5,1)",
    "Wave": "(u+.08*sin(v*18.85)+.08)/1.17", "Zigzag": "(v+abs(mod(u*8,1)-.5)*.25)/1.13",
    "Dots": "hypot(mod(u*10,1)-.5,mod(v*6,1)-.5)/.71", "Stairs": "(floor(u*6)+floor(v*6))/11",
    "Pinwheel": "mod(atan2(v-.5,u-.5)*.955+3,1)", "Diagonal split": "abs(u-v)",
    "Four corners": "min(min(hypot(u,v),hypot(1-u,v)),min(hypot(u,1-v),hypot(1-u,1-v)))/.71",
    "Comb flat": "u+mod(floor(v*10),2)*(1-2*u)", "Comb tall": "v+mod(floor(u*12),2)*(1-2*v)",
    "Ripple rings": "mod(hypot(u-.5,v-.5)*6,1)", "Random blocks": "mod(abs(sin(floor(u*16)*12.9+floor(v*9)*78.2))*437,1)",
    "Curtain": "min(u,1-u)*2", "X wipe": "min(abs(u-v),abs(u+v-1))",
}
# 50 more masks, built from a few shapes
CUSTOM.update({f"Blinds flat {n}": f"mod(v*{n},1)" for n in (3, 5, 12, 16, 24)})
CUSTOM.update({f"Blinds tall {n}": f"mod(u*{n},1)" for n in (3, 5, 14, 20, 32)})
CUSTOM.update({f"Checker {a}x{b}": f"(mod(floor(u*{a})+floor(v*{b}),2)+mod(u*{a},1))/2"
               for a, b in ((4, 3), (6, 4), (12, 8), (16, 9), (24, 14))})
CUSTOM.update({f"Dot grid {a}": f"hypot(mod(u*{a},1)-.5,mod(v*{b},1)-.5)/.71"
               for a, b in ((4, 3), (6, 4), (16, 9), (24, 14), (32, 18))})
CUSTOM.update({f"Rings {n}": f"mod(hypot(u-.5,v-.5)*{n},1)" for n in (2, 3, 9, 12, 16)})
CUSTOM.update({f"Fan {n}": f"mod((atan2(v-.5,u-.5)/6.2832+.5)*{n},1)" for n in (2, 3, 6, 8, 12)})
CUSTOM.update({f"Swirl {n}": f"mod(hypot(u-.5,v-.5)*{n}+atan2(v-.5,u-.5)/6.2832+.5,1)" for n in (1, 2, 7, 10, 14)})
CUSTOM.update({f"Stair steps {n}": f"(floor(u*{n})+floor(v*{n}))/{2 * n - 2}" for n in (3, 4, 10, 14, 20)})
CUSTOM.update({f"Waves {n}": f"(u+.08*sin(v*{n * 6.2832:.3f})+.08)/1.17" for n in (1, 2, 5, 7, 10)})
CUSTOM.update({f"Saw {n}": f"(v+abs(mod(u*{n},1)-.5)*.25)/1.13" for n in (3, 5, 12, 16, 24)})

# FFmpeg's own transitions, with the closest mask for the live preview
NOISE = "mod(abs(sin(X*12.9+Y*78.2))*437,1)"
BUILT = [("Smooth left", "smoothleft", "1-u"), ("Smooth right", "smoothright", "u"), ("Smooth up", "smoothup", "1-v"),
         ("Smooth down", "smoothdown", "v"), ("Diagonal top left", "diagtl", "(u+v)/2"),
         ("Diagonal top right", "diagtr", "(1-u+v)/2"), ("Diagonal bottom left", "diagbl", "(u+1-v)/2"),
         ("Diagonal bottom right", "diagbr", "(2-u-v)/2"), ("Slices left", "hlslice", "(mod((1-u)*10,1)+1-u)/2"),
         ("Slices right", "hrslice", "(mod(u*10,1)+u)/2"), ("Slices up", "vuslice", "(mod((1-v)*8,1)+1-v)/2"),
         ("Slices down", "vdslice", "(mod(v*8,1)+v)/2"), ("Dissolve", "dissolve", NOISE),
         ("Wind left", "hlwind", "(1-u)*.8+mod(abs(sin(floor(v*54)*78.2))*437,1)*.2"),
         ("Wind right", "hrwind", "u*.8+mod(abs(sin(floor(v*54)*78.2))*437,1)*.2"),
         ("Wind up", "vuwind", "(1-v)*.8+mod(abs(sin(floor(u*96)*12.9))*437,1)*.2"),
         ("Wind down", "vdwind", "v*.8+mod(abs(sin(floor(u*96)*12.9))*437,1)*.2")]
OTHER = [("Cover left", "coverleft"), ("Cover right", "coverright"), ("Cover up", "coverup"), ("Cover down", "coverdown"),
         ("Reveal left", "revealleft"), ("Reveal right", "revealright"), ("Reveal up", "revealup"),
         ("Reveal down", "revealdown"), ("Blur across", "hblur"), ("Grey fade", "fadegrays"), ("Quick fade", "fadefast"),
         ("Slow fade", "fadeslow"), ("Colour melt", "distance")]
TRANSITIONS = ([(n, k) for n, k, _ in BUILT] + OTHER
               + [(n, "x_" + n.lower().replace(" ", "_")) for n in CUSTOM])
MASKS = {k: m for _, k, m in BUILT}
MASKS.update({"x_" + n.lower().replace(" ", "_"): m for n, m in CUSTOM.items()})
AS_SLIDE = {f"{a}{b}": f"slide{b}" for a in ("cover", "reveal") for b in ("left", "right", "up", "down")}


def _full(mask):
    return mask.replace("u", "(X/W)").replace("v", "(Y/H)") if mask != NOISE else mask


def xfade_name(kind):
    """What goes after transition= in the export."""
    if kind.startswith("x_"):
        return f"custom:expr='if(lt({_full(MASKS[kind])}*.999,1-P),B,A)'"
    return kind or "fade"


def draw_mask(p, kind, t, old, W, H):
    """Show what is left of the old picture."""
    w, h = 192, 108
    Y, X = np.mgrid[0:h, 0:w].astype(np.float64)
    names = dict(X=X, Y=Y, W=w, H=h, mod=np.fmod, floor=np.floor, sin=np.sin, abs=np.abs, hypot=np.hypot,
                 atan2=np.arctan2, min=np.minimum, max=np.maximum)
    m = eval(_full(MASKS[kind]), {"__builtins__": {}}, names)       # our own fixed text only
    small = old.scaled(w, h, Qt.IgnoreAspectRatio).convertToFormat(QImage.Format_ARGB32)
    a = np.frombuffer(small.constBits(), np.uint8, h * small.bytesPerLine()).reshape(h, w, 4).copy()
    a[..., 3] = np.where(m * .999 >= t, 255, 0)
    p.drawImage(QRectF(0, 0, W, H), QImage(a.data, w, h, w * 4, QImage.Format_ARGB32).copy())


# ---------------------------------------------------------------- colour effects (saved as LUT files)
def _grey(a):
    return (a @ np.array([.299, .587, .114]))[..., None]


def _duo(dark, light):
    d, l = (np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)]) / 255 for c in (dark, light))
    return lambda a: d + (l - d) * _grey(a)


def _keep(channel):
    def f(a):
        other = np.delete(a, channel, -1).max(-1)
        strength = np.clip((a[..., channel] - other) * 5, 0, 1)[..., None]
        return _grey(a) + (a - _grey(a)) * strength
    return f


EFFECTS = {
    "Invert": lambda a: 1 - a, "Solarize": lambda a: np.where(a > .5, 1 - a, a) * 1.6,
    "Posterize": lambda a: np.round(a * 3) / 3, "Comic colour": lambda a: np.round(np.clip((a - .5) * 1.4 + .5, 0, 1) * 4) / 4,
    "Stencil": lambda a: np.repeat((_grey(a) > .5) * 1.0, 3, -1),
    "Thermal": lambda a: np.concatenate((_grey(a) * 2, 1 - np.abs(_grey(a) - .5) * 2, 1 - _grey(a) * 2), -1),
    "Night vision": _duo("001a00", "7dff6a"), "X-ray": lambda a: 1 - _duo("000000", "d8f4ff")(a),
    "Swap red blue": lambda a: a[..., ::-1], "Swap red green": lambda a: a[..., [1, 0, 2]],
    "Colour rotate": lambda a: a[..., [2, 0, 1]], "Alien": lambda a: a[..., [1, 2, 0]],
    "Keep red": _keep(0), "Keep green": _keep(1), "Keep blue": _keep(2),
    "Blue and gold": _duo("0b1f4d", "ffd36b"), "Purple and pink": _duo("230b45", "ff8fc8"),
    "Teal and orange": _duo("023c40", "ffa45c"), "Red poster": _duo("2b0000", "ff5a4f"),
    "Mint duotone": _duo("06302b", "c9ffe5"), "Cyberpunk": _duo("14004d", "00f0ff"),
    "Vaporwave": _duo("3b1578", "7ffbe0"), "Blueprint": _duo("06245c", "cfe6ff"),
    "Gold foil": _duo("1c1002", "ffe08a"), "Rose tint": _duo("3a0f1f", "ffe1e8"),
    "Washed out": lambda a: a * .6 + .35, "Crushed dark": lambda a: a ** 1.9, "Overexposed": lambda a: a ** .45,
    "Acid": lambda a: .5 + .5 * np.sin(a * 7), "Cross process": lambda a: a ** np.array([.8, 1.0, 1.35]),
}


# 50 more: 30 two-colour looks and 20 tone changes
EFFECTS.update({name: _duo(dark, light) for name, dark, light in (
    item.split(":") for item in (
        "Sunset duo:2d0a4e:ffb347;Ocean duo:021b3a:7fdcff;Forest duo:04210f:c6f7a1;Lava duo:200000:ff7b00;"
        "Ice duo:0a1f3c:e8fbff;Coffee duo:1f120a:f3d9b1;Berry duo:2a0033:ff7ac8;Lemon duo:2b2600:fff98a;"
        "Sepia classic:21150a:f5e3c0;Navy cream:0a1238:fff3d6;Wine rose:2b0614:ffc2cf;Emerald gold:013220:ffd966;"
        "Slate peach:1e2a36:ffcba4;Plum mint:2e0f3a:b8ffdc;Ink paper:101018:f7f3e8;Crimson cyan:3a0010:9ffcff;"
        "Indigo coral:150f4a:ff8f7a;Olive sand:232a0c:ecdfa8;Magenta lime:3d003d:d6ff57;Teal blush:00323a:ffd5dc;"
        "Charcoal amber:151515:ffbf00;Royal silver:12006b:e6e8ef;Rust sky:3b1203:bfe3ff;Grape soda:1a0046:c59bff;"
        "Sea glass:06343a:d9fff4;Bubblegum:4a0d52:ffb3e6;Sodium lamp:120a00:ffae2b;Moon blue:050a1f:aebfe8;"
        "Cherry pop:25000a:ff6b81;Jungle neon:001b14:39ffb0").split(";"))})
EFFECTS.update({
    "Silver grey": lambda a: np.repeat(_grey(a), 3, -1), "Hard grey": lambda a: np.repeat((_grey(a) - .5) * 1.7 + .5, 3, -1),
    "Soft grey": lambda a: np.repeat(_grey(a) * .7 + .18, 3, -1), "Negative grey": lambda a: np.repeat(1 - _grey(a), 3, -1),
    "Warm boost": lambda a: a * np.array([1.15, 1.03, .85]), "Cool boost": lambda a: a * np.array([.85, 1.02, 1.18]),
    "Green lift": lambda a: a * np.array([.92, 1.15, .92]), "Magenta lift": lambda a: a * np.array([1.12, .88, 1.12]),
    "Color pop": lambda a: _grey(a) + (a - _grey(a)) * 1.8, "Color fade": lambda a: _grey(a) + (a - _grey(a)) * .45,
    "Deep contrast": lambda a: a * a * (3 - 2 * a), "Matte film": lambda a: a * .8 + .1,
    "Bright lift": lambda a: a ** .75, "Deep shadows": lambda a: a ** 1.35,
    "Teal shadows": lambda a: a + (1 - a) ** 2 * np.array([-.08, .06, .1]),
    "Orange highlights": lambda a: a + a ** 2 * np.array([.12, .03, -.12]),
    "Purple shadows": lambda a: a + (1 - a) ** 2 * np.array([.1, -.04, .14]),
    "Duo split": lambda a: np.where(_grey(a) > .5, a * np.array([1.1, 1.0, .85]), a * np.array([.85, .97, 1.15])),
    "Poster six": lambda a: np.round(a * 5) / 5, "Half negative": lambda a: np.where(_grey(a) > .6, 1 - a, a),
})

def lut(name):
    path = os.path.join(os.path.expanduser("~"), "TanghalDeck Effects", f"{name}.cube")
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        n = 33
        v = np.linspace(0, 1, n)
        b, g, r = np.meshgrid(v, v, v, indexing="ij")                  # red changes fastest
        out = np.clip(EFFECTS[name](np.stack((r, g, b), -1)), 0, 1).reshape(-1, 3)
        with open(path, "w") as f:
            f.write(f"LUT_3D_SIZE {n}\n" + "".join("%.5f %.5f %.5f\n" % tuple(x) for x in out))
    return path


def sample(name):
    """Picture for the effect's card."""
    y, x = np.mgrid[0:63, 0:112] / np.array([62, 111]).reshape(2, 1, 1)
    a = np.stack((x, 1 - y * .7, .3 + .7 * (1 - x) * y), -1)
    a[((x - .5) * 1.78) ** 2 + (y - .5) ** 2 < .1] = (.88, .67, .52)
    b = np.ascontiguousarray((np.clip(EFFECTS[name](a), 0, 1) * 255).astype(np.uint8))
    image = QImage(b.data, 112, 63, 336, QImage.Format_RGB888).copy()
    return lambda t: image
