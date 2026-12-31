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

# 50 more, with new shapes
_A = "(atan2(v-.5,u-.5)/6.2832+.5)"                          # angle around the middle, 0..1
_R = "hypot(u-.5,v-.5)"
CUSTOM.update({
    "Square open": "max(abs(u-.5),abs(v-.5))*2", "Square close": "1-max(abs(u-.5),abs(v-.5))*2",
    "Circle from left": "hypot(u,v-.5)/1.12", "Circle from right": "hypot(1-u,v-.5)/1.12",
    "Circle from top": "hypot(u-.5,v)/1.12", "Circle from bottom": "hypot(u-.5,1-v)/1.12",
    "Corner circle top left": "hypot(u,v)/1.42", "Corner circle top right": "hypot(1-u,v)/1.42",
    "Corner circle bottom left": "hypot(u,1-v)/1.42", "Corner circle bottom right": "hypot(1-u,1-v)/1.42",
    "Arrow right": "(u+abs(v-.5))/1.5", "Arrow left": "(1-u+abs(v-.5))/1.5",
    "Arrow down": "(v+abs(u-.5))/1.5", "Arrow up": "(1-v+abs(u-.5))/1.5",
    "Arch": "(v+4*(u-.5)*(u-.5))/2", "Arch upside": "(1-v+4*(u-.5)*(u-.5))/2",
    "Hourglass": "(abs(v-.5)-abs(u-.5)+.5)", "Bow tie": "(abs(u-.5)-abs(v-.5)+.5)",
    "Twin circles": "min(hypot(u-.25,v-.5),hypot(u-.75,v-.5))/.57",
    "Triple bars": "mod(u*3+floor(v*3)/3,1)",
    "Barn blinds": "mod(min(u,1-u)*10,1)", "Sill blinds": "mod(min(v,1-v)*8,1)",
    "Diagonal stripes": "mod((u+v)*5,1)", "Reverse stripes": "mod((u-v+1)*5,1)",
    "Diamond grid": "abs(mod(u*8,1)-.5)+abs(mod(v*5,1)-.5)", "Square grid": "max(abs(mod(u*8,1)-.5),abs(mod(v*5,1)-.5))*2",
    "Cross grid": "min(abs(mod(u*6,1)-.5),abs(mod(v*4,1)-.5))*2",
    "Bricks": "mod(u*7+mod(floor(v*8),2)*.5,1)", "Honeycomb": "hypot(mod(u*9+mod(floor(v*7),2)*.5,1)-.5,mod(v*7,1)-.5)/.71",
    "Rain drip": "v*.7+mod(abs(sin(floor(u*40)*12.9))*437,1)*.3",
    "Side drip": "u*.7+mod(abs(sin(floor(v*24)*78.2))*437,1)*.3",
    "Big pixels": "mod(abs(sin(floor(u*8)*12.9+floor(v*5)*78.2))*437,1)",
    "Fine grain": "mod(abs(sin(floor(u*96)*12.9+floor(v*54)*78.2))*437,1)",
    "Random columns": "mod(abs(sin(floor(u*24)*91.7))*437,1)", "Random rows": "mod(abs(sin(floor(v*16)*47.3))*437,1)",
    "Heart open": "min(hypot(u-.5,(v-.55)*1.2-abs(u-.5)*.6)/.8,1)",
    "Flower": f"min({_R}*(1.5+.4*sin({_A}*37.699))/1.34,1)", "Starburst": f"min({_R}*(1.5+.6*sin({_A}*62.832))/1.5,1)",
    "Gear": f"({_R}/.71+mod(floor({_A}*16),2)*.3)/1.3", "Sun rays": f"mod({_A}*20,1)",
    "Clock double": f"mod({_A}*2+.5,1)*.5+{_R}*.7", "Galaxy": f"mod({_A}*3+{_R}*2,1)",
    "Vortex rings": f"({_R}/.71+mod({_A}+{_R}*3,1))/2", "Zigzag wide": "(u+abs(mod(v*4,1)-.5)*.4)/1.2",
    "Lightning": "(u+abs(mod(v*3,1)-.5)*.6+abs(mod(v*11,1)-.5)*.15)/1.375",
    "Ocean swell": "(v+.1*sin(u*12.566)+.05*sin(u*31.416)+.15)/1.3",
    "Ripple wipe": f"({_R}/.71+.12*sin({_R}*50)+.12)/1.24",
    "Checker diagonal": "(mod(floor(u*8)+floor(v*5),2)+(u+v)/2)/2",
    "Stripes swap": "mod(floor(u*12),2)*.5+v*.5", "Quad wipe": "(mod(u*2,1)+mod(v*2,1))/2",
})

# 21 more
CUSTOM.update({f"Vertical waves {n}": f"(v+.08*sin(u*{n * 6.2832:.3f})+.08)/1.17" for n in (1, 2, 3, 5, 7)})
CUSTOM.update({f"Diagonal stripes {n}": f"mod((u+v)*{n},1)" for n in (2, 3, 8, 12)})
CUSTOM.update({f"Square rings {n}": f"mod(max(abs(u-.5),abs(v-.5))*{n},1)" for n in (4, 6, 10, 14)})
CUSTOM.update({f"Diamond rings {n}": f"mod((abs(u-.5)+abs(v-.5))*{n},1)" for n in (3, 5, 8, 12)})
CUSTOM.update({f"Petal wipe {n}": f"min({_R}*(1.5+.5*sin({_A}*{n * 6.2832:.3f}))/1.45,1)" for n in (3, 4, 8, 12)})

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

# 50 more: 30 three-colour looks and 20 new tricks
def _tri(dark, middle, light):
    low, high = _duo(dark, middle), _duo(middle, light)
    return lambda a: np.where(_grey(a) < .5, low(np.repeat(_grey(a) * 2, 3, -1)), high(np.repeat(_grey(a) * 2 - 1, 3, -1)))


def _hue(degrees):
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    k = np.full((3, 3), (1 - c) / 3) + np.eye(3) * c + s / 3 ** .5 * np.array([[0, -1, 1], [1, 0, -1], [-1, 1, 0]])
    return lambda a: a @ k.T


EFFECTS.update({name: _tri(x, y, z) for name, x, y, z in (item.split(":") for item in (
    "Sunset trio:1a0533:e0506a:ffe29a;Ocean trio:020c24:1479a8:d9fff6;Forest trio:06170b:3f7d3a:f1f7c4;Fire trio:140000:d63a00:fff1a8;"
    "Ice trio:061230:4d8fd6:ffffff;Candy trio:3a0d5c:ff5fa2:fff0c9;Gold trio:140c00:a87518:fff4cf;Night trio:000010:2b2f77:b9a7ff;"
    "Retro trio:2b1055:ff6e48:ffe66d;Pastel trio:5b4b8a:f4a6c0:fdfbd4;Neon trio:0b0033:ff00a8:00ffe0;Earth trio:1c1108:8a5a32:f3e2b8;"
    "Rose trio:2a0712:c23b63:ffe4ea;Mint trio:04231f:2fae8b:f0fff8;Royal trio:0b0530:5b2bbf:ffd76a;Lagoon trio:012a36:00b3a4:fff6d6;"
    "Autumn trio:220b02:c2571a:ffe0a3;Spring trio:14361f:7fc25a:fff0f5;Steel trio:0b0f14:5f7388:eef3f8;Wine trio:12030a:7d1f3f:f6d3b3;"
    "Sakura trio:3d1b33:f08cb0:fffafc;Desert trio:2e1503:d98b3a:fff2d0;Aurora trio:03061c:1fbf8f:e2c6ff;Cocoa trio:100804:6b3f27:f0d9c0;"
    "Flag trio:0a1a5c:c8102e:fff2b0;Toxic trio:0a0f00:6fae00:f4ff8a;Twilight trio:0f0c29:5b3f86:ffb08a;Peach trio:40142b:ff8f6b:fff0dc;"
    "Sapphire trio:01051f:1446c8:bfe3ff;Emerald trio:00140c:0f8a5f:e4ffd9").split(";"))})
EFFECTS.update({
    **{f"Hue turn {d}": _hue(d) for d in (30, 60, 90, 150, 180, 210, 270, 330)},
    "Poster two": lambda a: np.round(a), "Poster eight": lambda a: np.round(a * 7) / 7,
    "Red channel art": lambda a: np.repeat(a[..., :1], 3, -1), "Green channel art": lambda a: np.repeat(a[..., 1:2], 3, -1),
    "Blue channel art": lambda a: np.repeat(a[..., 2:], 3, -1),
    "Keep warm": lambda a: np.where(a[..., :1] > a[..., 2:] + .12, a, np.repeat(_grey(a), 3, -1)),
    "Keep cool": lambda a: np.where(a[..., 2:] > a[..., :1] + .08, a, np.repeat(_grey(a), 3, -1)),
    "Contour bands": lambda a: a * (.55 + .45 * (np.floor(_grey(a) * 9) % 2)),
    "Mirror tones": lambda a: np.abs(a * 2 - 1), "Metallic": lambda a: .5 + .5 * np.sin(_grey(a) * 14) * np.array([1.0, .95, .85]),
    "Rainbow map": lambda a: .5 + .5 * np.cos(2 * np.pi * (_grey(a) + np.array([0, .33, .67]))),
    "Dream glow": lambda a: 1 - (1 - a) * (1 - a * .45),
})

# 70 more colour looks
EFFECTS.update({f"{n} duo": _duo(x, y) for n, x, y in (i.split(":") for i in (
    "Plum gold:240a34:ffd97a;Ocean peach:052a44:ffc4a3;Wine cream:3a0718:fbeecb;Pine blush:0b2e1f:ffd9e0;Navy tangerine:081440:ff9f43;Cocoa sky:2a160c:c9e8ff;Violet lemon:2b0a57:fbff9e;Black ruby:0a0000:ff2d55;Black emerald:00100a:2ee59d;Black sapphire:00040f:3d8bff;Black amethyst:0a0014:b26bff;Black copper:0d0500:e8935a;Deep sea foam:002b36:b5f5e0;Maroon sand:3b0a0a:f1ddb0;Graphite ice:1c1f24:dff3ff;Mulberry pink:3a0f33:ffc1ec;Moss lime:16240a:dcff7a;Denim cream:13294b:fff4d9;Brick butter:4a140a:ffedaa;Aubergine aqua:22092c:8ffff0;Forest gold:082012:f7c948;Indigo rose:14123f:ffb0c4;Ash coral:262626:ff8a75;Teal vanilla:003c3c:fff6dc;Burgundy powder:35001a:d6e4ff;Midnight mango:070a24:ffc233;Plum apricot:2d0b2e:ffbe86;Ink turquoise:080c1e:40e0d0;Olive ivory:2c2f12:fffbe8;Cobalt white:0b2a8a:ffffff").split(";"))})
EFFECTS.update({f"{n} tones": _tri(x, y, z) for n, x, y, z in (i.split(":") for i in (
    "Dawn:1b1240:e8767a:fff0c2;Noon:0d3b66:f4d35e:fffdf0;Dusk:120a2a:a23e72:ffb86b;Midnight:000005:1a2a6c:8fb8ff;Coral:2b0a14:ff6f61:ffe8d6;Lime:0f1f05:7cb518:fbffc9;Berry:1c0221:a4036f:ffd6e8;Sky:06223f:3fa7ff:eefaff;Sand:2a1a0a:c19a6b:fff6e5;Plum:14041f:6a2c91:f1d4ff;Ember:0a0000:c1121f:ffd166;Glacier:02121f:6ec6d9:f8ffff;Jungle:011a0e:12875a:d8ff9e;Flamingo:35061f:ff4f8b:fff1f5;Honey:1f0f00:e09f00:fff7d1;Denim:0a1128:3a6ea5:e8f1fb;Orchid:1f0933:c86bd8:fff0fb;Copper:120703:b5651d:ffe2c2;Seafoam:05261f:5ccfb0:f4fff9;Cherry:200006:d0103a:ffdfe4;Lavender:1d1638:8e7dbe:f7f0ff;Marigold:2b0f00:ff8c00:fff3a0;Storm:0b0d12:47525e:cfd8e3;Cotton:3c2a66:ff9ed2:e3f6ff;Volcano:050000:8c1c13:ff9f1c;Reef:042a4a:00a896:ffcad4;Vineyard:160a22:5e2750:d9e8a0;Sunflower:1a1400:d9a404:fffbe0;Mocha:120a06:7f5539:ede0d4;Electric:05002b:3a00ff:00fff0;Bamboo:13210c:8a9a2b:f5f2c8;Ruby:14000a:9b111e:ffc9c9;Frost:10243c:89a9c9:ffffff;Papaya:2c0a02:ff7033:ffefc7;Galaxy:03001c:5b0888:e5b8f4;Teal:001b1f:0f766e:ccfbf1;Bronze:100a02:8c6a2f:f3e3b5;Raspberry:22000f:c9184a:fff0f3;Cloud:2b3440:9fb3c8:fffefa;Lagoon:00202e:008585:fbf2c4").split(";"))})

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
