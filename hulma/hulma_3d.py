"""3D presets for the round part of a picture: it is lifted out as a disc and moved, turned or bent.

p runs from 0 to 1 over one cycle and every preset ends where it started, so the video loops cleanly.
Angles are in degrees; tx, ty, tz are in radiuses (tz > 0 is farther away)."""
import numpy as np

sin = lambda p, n=1: np.sin(2 * np.pi * n * p)
cos = lambda p, n=1: np.cos(2 * np.pi * n * p)
ease = lambda x: (lambda c: c * c * (3 - 2 * c))(min(1.0, max(0.0, x)))


def flip(p):
    """Two half turns a cycle, with a rest after each."""
    return 180 * (ease(p * 4) + ease(p * 4 - 2))


def beat(p):
    return 1 - .22 * (np.exp(-((p * 3 % 1 - .15) / .06) ** 2) + .6 * np.exp(-((p * 3 % 1 - .4) / .06) ** 2))


# key: (title, pose) - pose(p) gives only what differs from lying flat
POSES = {
    "coin": ("Coin Spin", lambda p: dict(ry=360 * p, thick=.12, upright=True)),
    "flip_side": ("Flip Horizontal", lambda p: dict(ry=flip(p), upright=True)),
    "flip_up": ("Flip Vertical", lambda p: dict(rx=flip(p), upright=True)),
    "card": ("Card Swing", lambda p: dict(ry=38 * sin(p), thick=.08)),
    "nod": ("Nod 3D", lambda p: dict(rx=32 * sin(p), thick=.08)),
    "tilt": ("Tilt Orbit", lambda p: dict(rx=22 * sin(p), ry=22 * cos(p), thick=.08)),
    "pendulum": ("Pendulum", lambda p: dict(rz=22 * sin(p), tx=.25 * sin(p), ry=18 * sin(p))),
    "door": ("Door Swing", lambda p: dict(ry=55 * (.5 - .5 * cos(p)), hinge=-1.0)),
    "roll": ("Roll Spin", lambda p: dict(rz=360 * p)),
    "barrel": ("Barrel Roll", lambda p: dict(rx=360 * p, rz=12 * sin(p), thick=.1, upright=True)),
    "float": ("Floating 3D", lambda p: dict(ty=-.12 * sin(p), ry=14 * cos(p), rz=3 * sin(p))),
    "bounce": ("Bounce 3D", lambda p: dict(ty=-.28 * abs(sin(p)) + .04, rx=12 * sin(p, 2))),
    "pulse": ("Pulse Zoom", lambda p: dict(tz=-.55 * (.5 - .5 * cos(p, 2)))),
    "heart": ("Heartbeat", lambda p: dict(tz=3.2 * (beat(p) - 1))),
    "fly": ("Fly In", lambda p: dict(tz=14 * (1 - ease(p / .35)) + 14 * ease((p - .85) / .15),
                                     rz=-360 * (1 - ease(p / .35)))),
    "orbit": ("Orbit", lambda p: dict(tx=.3 * sin(p), tz=.6 * (1 - cos(p)), ry=-25 * sin(p))),
    "wobble": ("Wobble Coin", lambda p: dict(rx=24 * sin(p, 2), ry=24 * cos(p, 2), rz=6 * sin(p), thick=.12)),
}
# these bend the disc instead of turning it
WARPS = {"vortex": "Vortex Twist", "ripple": "Water Ripple"}
tau = 2 * np.pi
up = lambda p, n=1: .5 - .5 * cos(p, n)                      # 0 -> 1 -> 0, smoothly
spin = lambda p, rest=.6: 360 * ease(p / rest)               # one smooth turn, then a rest
hop = lambda p, n=1: abs(sin(p, n / 2))

_MORE = """
Slow Majestic|ry=360*p, rx=10*sin(p), thick=.16, upright=True
Turbo Coin|ry=1080*ease(p), thick=.12, upright=True
Gold Medallion|ry=360*p, rz=8*sin(p), tz=-.3*up(p), thick=.22, upright=True
Spin and Rest|ry=spin(p), thick=.12, upright=True
Tumble Cube|rx=spin(p), ry=spin(p), thick=.14, upright=True
Gyro Scope|rx=360*p, ry=360*p, thick=.06, upright=True
Atom Wheel|rx=65*sin(p), ry=65*cos(p), thick=.08
Coin Toss|rx=1080*ease(p/.8), ty=-.4*sin(p,.5)**2, thick=.1, upright=True
Table Settle|rx=40*np.exp(-4*p)*sin(p,5)*(1-ease((p-.8)/.2)), ry=40*np.exp(-4*p)*cos(p,5)*ease(p*8)*(1-ease((p-.8)/.2)), thick=.14
Hero Entrance|tz=10*(1-ease(p/.3))+10*ease((p-.85)/.15), ry=spin(p,.3), thick=.12, upright=True
Slam Down|tz=9*(1-ease(p/.16)+ease((p-.85)/.15)), rz=16*np.exp(-9*abs(p-.2))*sin(p,8), ty=.08*np.exp(-30*abs(p-.2)), thick=.14
Rise Reveal|ty=.5*(1-ease(p/.4)+ease((p-.85)/.15)), rx=75*(1-ease(p/.4)+ease((p-.85)/.15)), tz=2*(1-ease(p/.4)+ease((p-.85)/.15))
Side Glide|tx=.42*sin(p), ry=-35*cos(p), thick=.08
Figure Eight|tx=.36*sin(p), ty=.2*sin(p,2), ry=28*cos(p), thick=.08
Planet Orbit|tx=.45*sin(p), tz=1.4*up(p), ry=360*p, thick=.1, upright=True
Halo Circle|tx=.22*cos(p), ty=.22*sin(p), rx=18*sin(p), ry=-18*cos(p), thick=.1
Zero Gravity|tx=.12*sin(p), ty=.14*sin(p,2), rx=18*sin(p), ry=24*cos(p), rz=10*sin(p), thick=.1
Feather Fall|tx=.3*sin(p,2), ty=-.3*cos(p), rz=24*sin(p,2), rx=25*cos(p,2)
Hover Drone|ty=-.08*sin(p,3), tx=.04*sin(p,5), rx=12+4*sin(p,3), rz=3*sin(p,2), thick=.14
Swing Sign|rz=30*sin(p), tx=-.2*sin(p), ry=12*sin(p,2), thick=.1
Metronome Beat|rz=32*np.sign(sin(p,2))*abs(sin(p,2))**.4, ty=-.05*hop(p,4)
Jelly Bounce|ty=-.34*hop(p,4), rx=26*sin(p,4), rz=5*sin(p,2), tz=.3*hop(p,4)
Ball Hop|tx=.34*sin(p), ty=.12-.36*hop(p,4), rz=40*sin(p)
Excited Shake|rz=12*sin(p,9)*up(p), tx=.08*sin(p,11)*up(p), tz=-.3*up(p)
Head Nod|rx=34*sin(p,3)*up(p), thick=.12
Say No|ry=44*sin(p,3)*up(p), thick=.12
Look Around|ry=45*sin(p), rx=20*sin(p,2), thick=.14
Book Page|ry=75*up(p), hinge=-1.0, tx=.0
Gate Swing|ry=-55*up(p), hinge=1.0
Saloon Doors|ry=45*sin(p,2), hinge=-1.0, thick=.06
Cube Turn|ry=spin(p,.5), tz=1.6*sin(p,1)**2, tx=.2*sin(p), thick=.3, upright=True
Carousel Ride|ry=360*p, tx=.3*sin(p), ty=-.1*sin(p,3), tz=.8*up(p), thick=.08, upright=True
Spiral Dive|rz=720*ease(p), tz=9*np.sin(np.pi*p)**4
Warp Arrival|tz=20*(1-ease(p/.4)+ease((p-.85)/.15)), rz=180*(1-ease(p/.4)+ease((p-.85)/.15)), ry=spin(p,.45), upright=True
Camera Punch|tz=-.55*np.exp(-((p*2%1-.2)/.08)**2), rz=4*sin(p,2)
Breathing Depth|tz=-.35*up(p), rx=9*sin(p), ry=13*sin(p,2), thick=.18
Showcase Turn|ry=55*sin(p), rx=14*cos(p), tz=-.25*up(p,2), thick=.2
Trophy Display|ry=360*p, rx=-22, ty=-.05*sin(p,2), thick=.2, upright=True
Royal Entrance|ty=-.45*(1-ease(p/.3)+ease((p-.85)/.15)), ry=spin(p,.4), thick=.2, upright=True
Comet Loop|tx=.42*sin(p), ty=.18*sin(p,2), tz=1.8*up(p), rz=360*p
Double Helix|ry=720*p, ty=.22*sin(p), thick=.1, upright=True
Infinity Glide|tx=.4*sin(p), ty=.16*sin(p,2), rz=18*cos(p), ry=30*sin(p), thick=.1
Pop Up|rx=80*(1-ease(p/.25)+ease((p-.85)/.15)), ty=.1*sin(p,6)*up(p), tz=-.3*up(p)
Proud Stand|rx=-18*up(p), ry=24*sin(p), tz=-.4*up(p), thick=.22
Rocking Chair|rz=20*sin(p,2), tx=.16*sin(p,2), rx=10*cos(p,2), thick=.12
Lazy Susan|rx=-48*up(p), rz=360*p, thick=.14
Flip Combo|ry=360*ease(p*2), rx=360*ease(p*2-1), thick=.12, upright=True
Wave Hello|rz=26*sin(p,4)*up(p), ry=20*sin(p), thick=.08
Drop Bounce|ty=-.45*abs(cos(p,2.5))*(1-ease(p/.8))-.45*ease((p-.85)/.15), rx=14*sin(p,5)*up(p)
Helicopter Spin|rx=62*up(p,2), rz=1080*ease(p), thick=.08
Quick Double Spin|ry=720*ease(p/.5), thick=.12, upright=True
Reverse Coin|ry=-360*p, thick=.14, upright=True
Quarter Steps|ry=90*(ease(p*6)+ease(p*4-1)+ease(p*4-2)+ease(p*4-3)), thick=.14, upright=True
Somersault|rx=spin(p,.5), ty=-.35*np.sin(np.pi*min(1,p/.5)), thick=.12, upright=True
Cartwheel|rz=360*p, tx=.35*sin(p), thick=.1
Corkscrew|rz=360*p, ry=360*p, thick=.08, upright=True
Seesaw|rz=18*sin(p,2), ty=.1*sin(p,2), thick=.14
Tidal Rock|rz=14*sin(p), rx=14*sin(p,2), tx=.2*sin(p), thick=.1
Orbit Reverse|tx=-.42*sin(p), tz=1.4*up(p), ry=25*sin(p), thick=.1
Square Dance|tx=.3*np.clip(1.6*sin(p),-1,1), ty=.22*np.clip(1.6*cos(p),-1,1), thick=.1
Clover Path|tx=.34*sin(p)*cos(p,2), ty=.34*cos(p)*sin(p,2), rz=20*sin(p), thick=.08
Ping Pong|tx=.42*(2/np.pi)*np.arcsin(sin(p,2)), ry=30*cos(p,2), thick=.12
Elevator|ty=.4*(2/np.pi)*np.arcsin(sin(p)), rx=14*cos(p), thick=.14
Deep Dive|tz=6*up(p), rx=35*sin(p), thick=.14
Close Up|tz=-.7*ease(p*3)*(1-ease(p*3-2)), ry=16*sin(p), thick=.16
Yo-Yo|ty=.45*up(p,2)-.2, rz=720*up(p), thick=.1
Spin Top|rz=1440*p, rx=14*sin(p,3), ry=14*cos(p,3), thick=.14
Tap Tap|tz=-.4*(np.exp(-((p-.3)/.05)**2)+np.exp(-((p-.55)/.05)**2)), thick=.14
Drum Beat|tz=-.3*abs(sin(p,4))**6, rz=4*sin(p,4), thick=.14
Victory Jump|ty=-.45*np.sin(np.pi*min(1,p/.45)), ry=spin(p,.45), thick=.14, upright=True
Sleepy Sway|rz=16*sin(p), ty=.08*up(p,2), rx=18*up(p), thick=.1
Shy Peek|tx=.4*(1-ease(p/.35)+ease((p-.8)/.2)), ry=-50*(1-ease(p/.35)+ease((p-.8)/.2)), thick=.12
Left Entrance|tx=-3*(1-ease(p/.3)+ease((p-.85)/.15)), rz=-360*(1-ease(p/.3)), thick=.12
Right Entrance|tx=3*(1-ease(p/.3)+ease((p-.85)/.15)), rz=360*(1-ease(p/.3)), thick=.12
Sky Drop|ty=-3*(1-ease(p/.25))-3*ease((p-.85)/.15), ry=spin(p,.45), thick=.14, upright=True
Ground Rise|ty=3*(1-ease(p/.3)+ease((p-.85)/.15)), rz=20*(1-ease(p/.3)+ease((p-.85)/.15)), thick=.14
Medal Swing|rz=24*sin(p,2), ry=40*sin(p), ty=-.06*up(p,4), thick=.2
Diamond Sparkle|ry=360*p, rz=45*sin(p,2), rx=20*sin(p), thick=.25, upright=True
Portal Exit|tz=14*ease((p-.4)/.3)*(1-ease((p-.8)/.2)), rz=720*ease((p-.4)/.3), thick=.12
Grand Finale|ry=360*ease(p*2), rz=360*ease(p*2-1), tz=-.5*up(p), thick=.2, upright=True
Triple Flip|rx=1080*ease(p), thick=.12, upright=True
Slow Reverse Roll|rz=-360*p, tz=.4*up(p)
Double Flip Side|ry=720*ease(p*1.25), thick=.1, upright=True
Lean Left Right|ry=30*sin(p), rz=-10*sin(p), tx=-.25*sin(p), thick=.14
Bow Down|rx=55*up(p), ty=.12*up(p), thick=.14
Lean Back|rx=-55*up(p), tz=.5*up(p), thick=.14
Side Step|tx=.4*sin(p)**3, rz=8*sin(p), thick=.12
High Jump|ty=-.5*abs(sin(p,1))**.6, rx=18*sin(p,2), thick=.12
Bunny Hop|ty=-.2*hop(p,6), tx=.35*sin(p), thick=.12
Zigzag Path|tx=.4*sin(p), ty=.15*(2/np.pi)*np.arcsin(sin(p,4)), thick=.1
Triangle Path|tx=.3*sin(p), ty=.25*(2/np.pi)*np.arcsin(sin(p,2))*cos(p), ry=20*sin(p,3), thick=.1
Wide Circle|tx=.45*cos(p), ty=.3*sin(p), thick=.14
Tight Circle|tx=.1*cos(p,4), ty=.1*sin(p,4), thick=.14
Spiral Path|tx=.45*up(p)*cos(p,3), ty=.45*up(p)*sin(p,3), thick=.1
Far and Near|tz=2.5*sin(p)**2-.5*sin(p,2)**2, thick=.18
Snap Zoom|tz=-.65*ease(p*6)*(1-ease(p*6-4)), thick=.16
Triple Pulse|tz=-.45*abs(sin(p,1.5))**8, thick=.18
Shiver|rz=4*sin(p,14), tx=.03*sin(p,19), thick=.12
Earthquake|tx=.09*sin(p,13)*up(p,2), ty=.09*sin(p,17)*up(p,2), rz=4*sin(p,11)
Windy Flag|ry=25*sin(p,3)+10*sin(p,5), rz=6*sin(p,4), thick=.08
Kite|tx=.32*sin(p,2), ty=-.2*sin(p,3), rz=20*sin(p,2), rx=20*sin(p)
Submarine|ty=.18*sin(p), tz=1.2*up(p), rz=7*sin(p,2), thick=.2
Butterfly|ry=50*abs(sin(p,4)), tx=.3*sin(p), ty=.2*sin(p,2)
Bee Buzz|tx=.25*sin(p,3)+.08*sin(p,13), ty=.2*cos(p,2)-.2, rz=8*sin(p,15)
Rocket Launch|ty=-3*ease((p-.3)/.3)*(1-ease((p-.75)/.25)), rz=5*sin(p,12)*up(p), thick=.14
Meteor Strike|tx=3*(1-ease(p/.25)+ease((p-.85)/.15)), ty=-3*(1-ease(p/.25)+ease((p-.85)/.15)), rz=spin(p,.25)
Boomerang|tx=.45*np.sin(np.pi*p)**2, rz=1080*p, thick=.08
Frisbee|tx=.42*sin(p), rx=65, rz=1440*p, thick=.08
Dice Roll|rx=spin(p,.45), ry=spin(p,.6), rz=spin(p,.75), thick=.25, upright=True
Clock Tick|rz=30*(np.floor(p*12)+ease((p*12%1)*3))
Robot Turn|ry=45*np.round(2*sin(p)), thick=.2
Stop Motion|ry=30*np.floor(p*12), thick=.14, upright=True
Peekaboo|ry=90*ease(up(p)*1.6-.3), thick=.12
Venetian|rx=90*ease(up(p,2)*1.4-.2), thick=.08
Hinge Left|ry=70*sin(p)**2, hinge=-1.0, thick=.14
Hinge Right|ry=-70*sin(p)**2, hinge=1.0, thick=.14
Waltz|tx=.28*sin(p), ry=spin(p), ty=-.06*up(p,3), thick=.1, upright=True
Tinikling Hop|tx=.3*np.clip(3*sin(p,2),-1,1), ty=-.18*hop(p,8), thick=.12
Jeepney Ride|ty=.04*sin(p,9)+.03*sin(p,14), rz=4*sin(p,3), tx=.2*sin(p), thick=.14
Confetti Spin|rz=360*p, ry=720*p, rx=25*sin(p,2), thick=.06, upright=True
"""
for n, line in enumerate(_MORE.strip().split("\n")):
    title, pose = line.split("|")
    POSES[f"more{n}"] = (title, eval(f"lambda p: dict({pose})"))


def shine(x, at, width=.14):
    return np.exp(-((x - at) / width) ** 2)


# title: (x, y, distance from middle, 1 - distance, p) -> where to look (u, v) and how bright
BENDS = {
    "Flag Wave": lambda X, Y, a, i, p: (X, Y + .09 * np.sin(5 * X - tau * 2 * p) * (X + 1) / 2,
                                        1 + .25 * np.cos(5 * X - tau * 2 * p)),
    "Jelly Wobble": lambda X, Y, a, i, p: (X * (1 + .1 * sin(p, 3)), Y * (1 - .1 * sin(p, 3)), None),
    "Liquid Flow": lambda X, Y, a, i, p: (X + .06 * np.sin(7 * Y + tau * p) * i, Y + .06 * np.sin(7 * X - tau * p) * i, None),
    "Galaxy Swirl": lambda X, Y, a, i, p: (X * np.cos(5 * up(p) * i) - Y * np.sin(5 * up(p) * i),
                                           X * np.sin(5 * up(p) * i) + Y * np.cos(5 * up(p) * i), 1 + .5 * up(p) * i),
    "Crystal Bulge": lambda X, Y, a, i, p: (X * (1 - .45 * up(p) * i), Y * (1 - .45 * up(p) * i), 1 + .3 * up(p) * i),
    "Black Hole": lambda X, Y, a, i, p: (X * (1 + 1.2 * up(p) * i), Y * (1 + 1.2 * up(p) * i), 1 - .5 * up(p) * i),
    "Shock Wave": lambda X, Y, a, i, p: (X * (1 - .14 * shine(a, 1.4 * p - .2)), Y * (1 - .14 * shine(a, 1.4 * p - .2)),
                                         1 + .8 * shine(a, 1.4 * p - .2)),
    "Shine Sweep": lambda X, Y, a, i, p: (X, Y, 1 + .9 * shine(X + .5 * Y, 3.6 * p - 1.8, .22)),
    "Radar Glow": lambda X, Y, a, i, p: (X, Y, .75 + .8 * np.maximum(0, np.cos(np.arctan2(Y, X) - tau * p)) ** 8),
    "Neon Pulse": lambda X, Y, a, i, p: (X, Y, 1 + .35 * up(p, 3) + .5 * up(p, 3) * a),
    "Spotlight Roam": lambda X, Y, a, i, p: (X, Y, .45 + .95 * np.exp(-((X - .6 * sin(p)) ** 2 + (Y - .4 * sin(p, 2)) ** 2) / .25)),
    "Heat Haze": lambda X, Y, a, i, p: (X + .025 * np.sin(22 * Y - tau * 4 * p), Y, None),
    "Breeze Sway": lambda X, Y, a, i, p: (X - .14 * sin(p) * (1 - Y) / 2, Y, 1 + .12 * sin(p) * X),
    "Glitch Burst": lambda X, Y, a, i, p: (X + .12 * np.sign(np.sin(17 * Y + tau * 7 * p)) * shine(p, .5, .12), Y, None),
    "Mirror Ripple": lambda X, Y, a, i, p: (X + .04 * np.sin(18 * Y - tau * 3 * p), Y + .04 * np.sin(18 * X - tau * 3 * p),
                                            1 + .18 * np.sin(18 * a - tau * 3 * p)),
    "Heart Glow": lambda X, Y, a, i, p: (X * (1 - .08 * up(p, 4)), Y * (1 - .08 * up(p, 4)), 1 + .7 * up(p, 4) * i),
    "Double Shine": lambda X, Y, a, i, p: (X, Y, 1 + .8 * shine(X + .5 * Y, 3.6 * p - 1.8) + .8 * shine(X - .5 * Y, 1.8 - 3.6 * p)),
    "Scan Light": lambda X, Y, a, i, p: (X, Y, .8 + 1.0 * shine(Y, 1.3 * sin(p), .16)),
    "Elastic Stretch": lambda X, Y, a, i, p: (X * (1 - .18 * sin(p, 2) * (1 - Y * Y)), Y * (1 + .1 * sin(p, 2)), None),
    "Energy Rings": lambda X, Y, a, i, p: (X, Y, 1 + .6 * np.maximum(0, np.sin(15 * a - tau * 3 * p)) ** 3),
}
# 20 more bends, after the first ones so their numbers stay the same
def turn(X, Y, angle):
    return X * np.cos(angle) - Y * np.sin(angle), X * np.sin(angle) + Y * np.cos(angle)


BENDS.update({
    "Twist Waist": lambda X, Y, a, i, p: (*turn(X, Y, 1.4 * sin(p) * Y * i), None),
    "Double Swirl": lambda X, Y, a, i, p: (*turn(X, Y, 3 * sin(p) * np.sin(2 * np.pi * a) * i), None),
    "Fisheye Pulse": lambda X, Y, a, i, p: (X * (1 - .6 * up(p, 2) * i * i), Y * (1 - .6 * up(p, 2) * i * i), None),
    "Pinch Pulse": lambda X, Y, a, i, p: (X * (1 + .7 * up(p, 2) * i), Y * (1 + .7 * up(p, 2) * i), None),
    "Vertical Wave": lambda X, Y, a, i, p: (X + .09 * np.sin(5 * Y - tau * 2 * p) * i, Y, 1 + .2 * np.cos(5 * Y - tau * 2 * p)),
    "Bubble Lens": lambda X, Y, a, i, p: (X - .35 * np.clip(.4 - np.hypot(X - .45 * cos(p), Y - .45 * sin(p)), 0, 1) * (X - .45 * cos(p)) * 2.5,
                                         Y - .35 * np.clip(.4 - np.hypot(X - .45 * cos(p), Y - .45 * sin(p)), 0, 1) * (Y - .45 * sin(p)) * 2.5, None),
    "Slice Shift": lambda X, Y, a, i, p: (X + .16 * sin(p, 2) * np.sign(np.sin(12 * Y)) * i, Y, None),
    "Column Shift": lambda X, Y, a, i, p: (X, Y + .16 * sin(p, 2) * np.sign(np.sin(12 * X)) * i, None),
    "Diagonal Shine": lambda X, Y, a, i, p: (X, Y, 1 + .9 * shine(X - Y, 5 * p - 2.5, .25)),
    "Ring Flash": lambda X, Y, a, i, p: (X, Y, 1 + 1.1 * shine(a, 1.5 * p - .25, .09)),
    "Sunray Spin": lambda X, Y, a, i, p: (X, Y, 1 + .45 * np.maximum(0, np.sin(10 * np.arctan2(Y, X) + tau * 2 * p)) * a),
    "Twinkle Dots": lambda X, Y, a, i, p: (X, Y, 1 + 1.2 * np.maximum(0, np.sin(17 * X + tau * p) * np.sin(19 * Y - tau * 2 * p)) ** 6),
    "Aurora Light": lambda X, Y, a, i, p: (X, Y, 1 + .45 * np.sin(3 * X + 2 * Y + tau * p)),
    "Candle Flicker": lambda X, Y, a, i, p: (X, Y, .9 + .15 * sin(p, 7) + .12 * sin(p, 13) * i),
    "Lighthouse": lambda X, Y, a, i, p: (X, Y, .6 + 1.1 * np.maximum(0, np.cos(np.arctan2(Y, X) - tau * 2 * p)) ** 20),
    "Fade Breathe": lambda X, Y, a, i, p: (X, Y, 1 - .65 * up(p) * a),
    "Color Wipe Light": lambda X, Y, a, i, p: (X, Y, .65 + .7 * np.clip(.5 + 4 * (np.sin(tau * p) - X), 0, 1)),
    "Gravity Melt": lambda X, Y, a, i, p: (X, Y - .22 * up(p) * i * (1 + np.sin(9 * X)), None),
    "Octopus Curl": lambda X, Y, a, i, p: (*turn(X, Y, .35 * sin(p) * np.sin(6 * np.arctan2(Y, X)) * i), None),
    "Zoom Ripple": lambda X, Y, a, i, p: (X * (1 + .12 * np.sin(12 * a - tau * 2 * p) * i), Y * (1 + .12 * np.sin(12 * a - tau * 2 * p) * i), None),
})
# 20 more
def _lit(glow):
    return lambda X, Y, a, i, p: (X, Y, glow(X, Y, a, i, p))


def _moved(dx, dy):
    return lambda X, Y, a, i, p: (X + dx(X, Y, a, i, p), Y + dy(X, Y, a, i, p), None)


_still = lambda X, Y, a, i, p: 0
BENDS.update({name: _lit(f) for name, f in (
    ("Top Light Sweep", lambda X, Y, a, i, p: 1 + .9 * shine(Y, 3.4 * p - 1.7, .22)),
    ("Side Light Sweep", lambda X, Y, a, i, p: 1 + .9 * shine(X, 3.4 * p - 1.7, .22)),
    ("Cross Beam", lambda X, Y, a, i, p: 1 + .8 * shine(X, sin(p), .12) + .8 * shine(Y, cos(p), .12)),
    ("Halo Glow", lambda X, Y, a, i, p: 1 + 1.0 * up(p, 2) * shine(a, .9, .18)),
    ("Center Flash", lambda X, Y, a, i, p: 1 + 1.3 * up(p, 3) ** 3 * i),
    ("Spiral Light", lambda X, Y, a, i, p: 1 + .55 * np.sin(3 * np.arctan2(Y, X) + 9 * a - tau * 2 * p)),
    ("Checker Lights", lambda X, Y, a, i, p: 1 + .45 * np.sign(np.sin(8 * X) * np.sin(8 * Y)) * sin(p, 2)),
    ("Stripe Flow", lambda X, Y, a, i, p: 1 + .4 * np.sin(12 * (X + Y) - tau * 3 * p)),
    ("Orbit Light", lambda X, Y, a, i, p: .75 + .9 * np.exp(-((X - .65 * cos(p)) ** 2 + (Y - .65 * sin(p)) ** 2) / .08)),
    ("Night Fade", lambda X, Y, a, i, p: 1 - .7 * up(p) * i))})
BENDS.update({name: _moved(dx, dy) for name, dx, dy in (
    ("Side Ripple", lambda X, Y, a, i, p: .08 * np.sin(9 * Y - tau * 2 * p) * i, _still),
    ("Up Ripple", _still, lambda X, Y, a, i, p: .08 * np.sin(9 * X - tau * 2 * p) * i),
    ("Sway Top", lambda X, Y, a, i, p: .2 * sin(p, 2) * i * (1 - Y) / 2, _still),
    ("Nod Bend", _still, lambda X, Y, a, i, p: .2 * sin(p, 2) * i * (1 - X * X)),
    ("Water Drop", lambda X, Y, a, i, p: .1 * X * np.sin(16 * a - tau * 3 * p) * i,
     lambda X, Y, a, i, p: .1 * Y * np.sin(16 * a - tau * 3 * p) * i),
    ("Underwater Sway", lambda X, Y, a, i, p: .06 * np.sin(4 * Y + tau * p) * i + .03 * np.sin(9 * X - tau * 2 * p) * i,
     lambda X, Y, a, i, p: .06 * np.cos(4 * X + tau * p) * i),
    ("Squash Wave", _still, lambda X, Y, a, i, p: Y * .25 * sin(p, 2) * i),
    ("Stretch Wave", lambda X, Y, a, i, p: X * .25 * sin(p, 2) * i, _still),
    ("Quake Bend", lambda X, Y, a, i, p: .05 * sin(p, 11) * np.sin(20 * Y) * i,
     lambda X, Y, a, i, p: .05 * sin(p, 13) * np.sin(20 * X) * i),
    ("Corner Pull", lambda X, Y, a, i, p: .35 * sin(p) * X * Y * i, lambda X, Y, a, i, p: -.35 * sin(p) * X * Y * i))})
WARPS.update({f"bend{n}": title for n, title in enumerate(BENDS)})
SPHERES = {"nodglobe": "Globe Nod"}
TITLES = {**{k: v[0] for k, v in POSES.items()}, **WARPS, **SPHERES}


def turned(rx=0, ry=0, rz=0):
    a, b, c = np.radians((rx, ry, rz))
    x = np.array([[1, 0, 0], [0, np.cos(a), -np.sin(a)], [0, np.sin(a), np.cos(a)]])
    y = np.array([[np.cos(b), 0, np.sin(b)], [0, 1, 0], [-np.sin(b), 0, np.cos(b)]])
    z = np.array([[np.cos(c), -np.sin(c), 0], [np.sin(c), np.cos(c), 0], [0, 0, 1]])
    return z @ y @ x


def bilinear(image, x, y):
    x = np.clip(x, 0, image.shape[1] - 1.001)
    y = np.clip(y, 0, image.shape[0] - 1.001)
    i, j = x.astype(int), y.astype(int)
    fx, fy = (x - i)[..., None], (y - j)[..., None]
    top = image[j, i] * (1 - fx) + image[j, i + 1] * fx
    low = image[j + 1, i] * (1 - fx) + image[j + 1, i + 1] * fx
    return top * (1 - fy) + low * fy


class Disc:
    """The cut-out circle of one picture, and the patch of picture around it that it may move over."""

    def __init__(self, image, cx, cy, r):
        self.image, self.cx, self.cy, self.r = image, cx, cy, r
        high, wide = image.shape[:2]
        reach = 1.65 * r
        self.x0, self.y0 = max(0, int(cx - reach)), max(0, int(cy - reach))
        x1, y1 = min(wide, int(cx + reach) + 1), min(high, int(cy + reach) + 1)
        ys, xs = np.mgrid[self.y0:y1, self.x0:x1].astype(np.float32)
        self.X, self.Y = (xs - cx) / r, (ys - cy) / r          # screen, in radiuses
        away = np.sqrt(self.X ** 2 + self.Y ** 2)
        patch = image[self.y0:y1, self.x0:x1]
        around = patch[(away > 1.04) & (away < 1.14)]
        fill = np.median(around, axis=0) if len(around) else np.zeros(3)
        hole = np.clip((1.02 - away) * r / 2 + 1, 0, 1)[..., None]
        self.under = patch * (1 - hole) + fill * hole          # the picture with the disc taken out

    def sample(self, u, v):
        return bilinear(self.image, self.cx + self.r * u, self.cy + self.r * v)

    def cover(self, u, v):
        """How solid the lifted piece is at (u, v): here, a circle."""
        return np.clip((1 - np.sqrt(u * u + v * v)) * self.r / 2 + .5, 0, 1)

    def project(self, rot, shift, hinge, depth=0.0):
        """For each screen point, the spot on the disc seen there (and how opaque it is)."""
        D = 4.0                                                  # camera distance, in radiuses
        a, b = rot[:, 0], rot[:, 1]
        origin = shift + np.array([hinge, 0, 0]) - rot @ np.array([hinge, 0, 0]) + rot[:, 2] * depth
        H = np.array([[D * a[0], D * b[0], D * origin[0]],
                      [D * a[1], D * b[1], D * origin[1]],
                      [a[2], b[2], D + origin[2]]])
        if abs(np.linalg.det(H)) < 1e-4:                         # seen exactly edge on
            return None
        m = np.linalg.inv(H).astype(np.float32)
        w = m[2, 0] * self.X + m[2, 1] * self.Y + m[2, 2]
        w = np.where(np.abs(w) < 1e-6, 1e-6, w)
        u = (m[0, 0] * self.X + m[0, 1] * self.Y + m[0, 2]) / w
        v = (m[1, 0] * self.X + m[1, 1] * self.Y + m[1, 2]) / w
        front = a[2] * u + b[2] * v + D + origin[2] > 0
        solid = self.cover(u, v) * front
        return u, v, solid[..., None]

    def bend(self, kind, p):
        """Vortex and ripple: every screen point looks up a moved spot of the piece."""
        import cv2
        color, alpha, under, px, py = self.piece()
        if getattr(self, "_grid", None) is None:
            X, Y = self.X.astype(np.float32), self.Y.astype(np.float32)
            away = cv2.magnitude(X, Y)
            self._grid = X, Y, away, np.clip(1 - away, 0, 1)
        X, Y, away, inside = self._grid
        light = None
        if kind == "vortex":
            cosine, sine = cv2.polarToCart(np.ones_like(X), np.float32(3.0 * sin(p)) * inside * inside)
            u, v = X * cosine - Y * sine, X * sine + Y * cosine
        elif kind == "ripple":
            wave = cv2.polarToCart(inside, 14 * away - np.float32(2 * np.pi * 3 * p))[1]
            u, v = X * (1 + .09 * wave), Y * (1 + .09 * wave)
            light = self.load(cv2.merge([1 + .22 * wave] * 3))
        else:
            u, v, glow = BENDS[WARPS[kind]](X, Y, away, inside, p)
            u, v = np.float32(u), np.float32(v)
            if glow is not None:
                light = self.load(cv2.merge([np.float32(glow)] * 3))
        mx = self.load(u * np.float32(self.r) + np.float32(self.cx - px))
        my = self.load(v * np.float32(self.r) + np.float32(self.cy - py))
        seen = cv2.remap(alpha, mx, my, cv2.INTER_LINEAR)
        paint = cv2.remap(color, mx, my, cv2.INTER_LINEAR)
        if light is not None:
            paint = cv2.multiply(paint, light, dtype=cv2.CV_8U)
        out = cv2.add(cv2.multiply(under, cv2.bitwise_not(seen), scale=1 / 255), paint)
        return out.get() if isinstance(out, cv2.UMat) else out

    def piece(self):
        """The lifted part as (colour already cut out, how solid), and where its top left corner is."""
        if getattr(self, "_piece", None) is None:
            import cv2
            high, wide = self.image.shape[:2]
            x0, y0 = max(0, int(self.cx - self.r) - 2), max(0, int(self.cy - self.r) - 2)
            x1, y1 = min(wide, int(self.cx + self.r) + 3), min(high, int(self.cy + self.r) + 3)
            gy, gx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
            solid = self.cover((gx - self.cx) / self.r, (gy - self.cy) / self.r)[..., None]
            color = (self.image[y0:y1, x0:x1] * solid).astype(np.uint8)
            alpha = np.repeat((solid * 255).astype(np.uint8), 3, axis=2)
            back = np.clip(self.under, 0, 255).astype(np.uint8)
            # Sending a small picture to the graphics card and back costs more than it saves,
            # so only big (full size) pictures go there.
            self.load = cv2.UMat if self.under.shape[0] * self.under.shape[1] > 900_000 else (lambda a: a)
            self._piece = self.load(color), self.load(alpha), self.load(back), x0, y0
            self.rgba = self.load(np.dstack((color, alpha[..., 0])))
        return self._piece

    def posed(self, pose):
        import cv2
        color, alpha, out, px, py = self.piece()
        size = (self.under.shape[1], self.under.shape[0])
        rot = turned(pose.get("rx", 0), pose.get("ry", 0), pose.get("rz", 0))
        shift = np.array([pose.get("tx", 0), pose.get("ty", 0), pose.get("tz", 0)], float)
        hinge, thick = pose.get("hinge", 0.0), pose.get("thick", 0)
        facing = 1 if rot[2, 2] >= 0 else -1
        r, D = self.r, 4.0
        to_disc = np.array([[1 / r, 0, (px - self.cx) / r], [0, 1 / r, (py - self.cy) / r], [0, 0, 1]])
        to_screen = np.array([[r, 0, self.cx - self.x0], [0, r, self.cy - self.y0], [0, 0, 1]])
        layers = [(facing * thick * n / 4, .45) for n in range(4 if thick else 0, 0, -1)]   # coin edge
        for depth, shade in layers + [(0.0, .55 + .45 * abs(rot[2, 2]))]:
            a, b = rot[:, 0], rot[:, 1]
            origin = shift + np.array([hinge, 0, 0]) - rot @ np.array([hinge, 0, 0]) + rot[:, 2] * depth
            H = np.array([[D * a[0], D * b[0], D * origin[0]], [D * a[1], D * b[1], D * origin[1]],
                          [a[2], b[2], D + origin[2]]])
            if abs(np.linalg.det(H)) < 1e-4:                     # seen exactly edge on
                continue
            if depth == 0 and pose.get("upright") and facing < 0:    # the back shows the face, readable
                sideways = abs(rot[0, 0]) < .999 or rot[1, 1] > 0
                H = H @ np.diag([-1.0, 1, 1] if sideways else [1.0, -1, 1])
            M = to_screen @ H @ to_disc
            turned_piece = cv2.warpPerspective(self.rgba, M, size, flags=cv2.INTER_LINEAR)   # one pass
            seen = cv2.cvtColor(cv2.extractChannel(turned_piece, 3), cv2.COLOR_GRAY2RGB)
            paint = cv2.cvtColor(turned_piece, cv2.COLOR_RGBA2RGB)
            rest = cv2.multiply(out, cv2.bitwise_not(seen), scale=1 / 255)
            out = cv2.add(rest, cv2.multiply(paint, (shade, shade, shade, 0)))
        return out.get() if isinstance(out, cv2.UMat) else out

    def frame(self, p, kind):  # also used by Cutout
        out = self.bend(kind, p) if kind in WARPS else self.posed(POSES[kind][1](p))
        picture = self.image.copy()
        picture[self.y0:self.y0 + out.shape[0], self.x0:self.x0 + out.shape[1]] = out
        return picture


def device():
    """Switch the graphics card on for OpenCV and say which one does the work."""
    try:
        import cv2
        cv2.ocl.setUseOpenCL(True)
        if cv2.ocl.useOpenCL():
            return "GPU: " + cv2.ocl.Device_getDefault().name()
    except Exception:
        pass
    return "CPU (no usable GPU found)"


class Cutout(Disc):
    """Any highlighted shape of a picture, lifted out and moved like the disc. mask: 0..255, same size."""

    def __init__(self, image, mask):
        import cv2
        high, wide = image.shape[:2]
        if not mask.any():                                      # nothing highlighted: the whole picture
            mask = np.full((high, wide), 255, np.uint8)
        ys, xs = np.nonzero(mask > 127) if (mask > 127).any() else np.nonzero(mask)
        self.image = image
        self.alpha = mask.astype(np.float32)[..., None] / 255
        self.cx, self.cy = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
        self.r = max(4.0, float(np.hypot(xs.max() - xs.min(), ys.max() - ys.min())) / 2 + 1)
        reach = 1.8 * self.r
        self.x0, self.y0 = max(0, int(self.cx - reach)), max(0, int(self.cy - reach))
        x1, y1 = min(wide, int(self.cx + reach) + 1), min(high, int(self.cy + reach) + 1)
        gy, gx = np.mgrid[self.y0:y1, self.x0:x1].astype(np.float32)
        self.X, self.Y = (gx - self.cx) / self.r, (gy - self.cy) / self.r
        hole = cv2.dilate((mask > 20).astype(np.uint8) * 255, np.ones((7, 7), np.uint8))
        if hole.mean() > 150:                                   # too big to fill in: leave it black
            filled = np.zeros_like(image)
        else:
            k = min(1.0, 640 / max(wide, high))
            small = cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
            gap = cv2.resize(hole, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
            filled = cv2.resize(cv2.inpaint(small, gap, 5, cv2.INPAINT_TELEA), (wide, high))
        under = np.where(hole[..., None] > 0, filled, image)
        self.under = under[self.y0:y1, self.x0:x1].astype(np.float32)

    def cover(self, u, v):
        x, y = self.cx + self.r * u, self.cy + self.r * v
        high, wide = self.image.shape[:2]
        inside = (x > -.5) & (x < wide - .5) & (y > -.5) & (y < high - .5)
        return bilinear(self.alpha, x, y)[..., 0] * inside


def background(image):
    """Where the backdrop is: the colour around the picture's edges (every green, for a green screen)."""
    import cv2
    lab = cv2.cvtColor(image, cv2.COLOR_RGB2LAB).astype(np.float32)
    edge = np.concatenate((image[0], image[-1], image[:, 0], image[:, -1]))
    r, g, b = np.median(edge, axis=0)
    if g > 60 and g > r * 1.25 and g > b * 1.25:
        hsv = cv2.cvtColor(image, cv2.COLOR_RGB2HSV)
        return cv2.inRange(hsv, (35, 70, 40), (90, 255, 255)) > 0
    middle = cv2.cvtColor(np.uint8([[(r, g, b)]]), cv2.COLOR_RGB2LAB)[0, 0].astype(np.float32)
    near = (np.linalg.norm(lab - middle, axis=2) < 22).astype(np.uint8)
    _, parts = cv2.connectedComponents(near)
    touching = np.unique(np.concatenate((parts[0], parts[-1], parts[:, 0], parts[:, -1])))
    return np.isin(parts, touching[touching > 0])


def without_background(image, mask):
    """The picture with its backdrop painted black, and the highlight with the backdrop taken out."""
    import cv2
    keep = cv2.erode((~background(image)).astype(np.uint8) * 255, np.ones((3, 3), np.uint8))
    keep = cv2.GaussianBlur(keep, (3, 3), 0)
    clean = (image * (keep[..., None] / 255.0)).astype(np.uint8)
    if not mask.any():
        mask = np.full(keep.shape, 255, np.uint8)
    return clean, np.minimum(mask, keep)


def detect(image, box):
    """The text or object inside a dragged box: whatever differs from the colours along the box's edge."""
    import cv2
    high, wide = image.shape[:2]
    x0, y0, x1, y1 = box
    x0, y0, x1, y1 = max(0, x0), max(0, y0), min(wide, x1), min(high, y1)
    mask = np.zeros((high, wide), np.uint8)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return mask
    part = np.ascontiguousarray(image[y0:y1, x0:x1])
    lab = cv2.cvtColor(part, cv2.COLOR_RGB2LAB).astype(np.float32)
    edge = np.concatenate((lab[:2].reshape(-1, 3), lab[-2:].reshape(-1, 3),
                           lab[:, :2].reshape(-1, 3), lab[:, -2:].reshape(-1, 3)))
    cv2.setRNGSeed(1)
    _, _, colours = cv2.kmeans(edge, 5, None, (cv2.TERM_CRITERIA_MAX_ITER, 10, 1.0), 3, cv2.KMEANS_PP_CENTERS)
    far = np.min([np.linalg.norm(lab - c, axis=2) for c in colours], axis=0)
    cut, _ = cv2.threshold(np.clip(far, 0, 255).astype(np.uint8), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    differs = far > max(14.0, float(cut) * .8)
    if not differs.any():
        return mask
    found = differs
    guess = np.where(differs, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    guess[:2] = guess[-2:] = cv2.GC_BGD
    guess[:, :2] = guess[:, -2:] = cv2.GC_BGD
    try:
        cv2.grabCut(cv2.cvtColor(part, cv2.COLOR_RGB2BGR), guess, None, np.zeros((1, 65)), np.zeros((1, 65)),
                    4, cv2.GC_INIT_WITH_MASK)
        fitted = np.isin(guess, (cv2.GC_FGD, cv2.GC_PR_FGD))
        if fitted.sum() > .5 * differs.sum():          # keep thin letters when GrabCut eats too much
            found = fitted
    except cv2.error:
        pass
    count, labels, stats, _ = cv2.connectedComponentsWithStats(found.astype(np.uint8))
    keep = [n for n in range(1, count) if stats[n, cv2.CC_STAT_AREA] >= 6]        # drop specks
    mask[y0:y1, x0:x1] = np.isin(labels, keep) * np.uint8(255)
    return mask


def snap(image, mask):
    """Fit a rough highlight to the edges of the object (GrabCut)."""
    import cv2
    painted = (mask > 127).astype(np.uint8)
    if not painted.any() or painted.all():
        return mask
    around = cv2.dilate(painted, np.ones((31, 31), np.uint8))
    guess = np.where(painted, cv2.GC_PR_FGD, np.where(around, cv2.GC_PR_BGD, cv2.GC_BGD)).astype(np.uint8)
    cv2.grabCut(cv2.cvtColor(image, cv2.COLOR_RGB2BGR), guess, None, np.zeros((1, 65)), np.zeros((1, 65)),
                5, cv2.GC_INIT_WITH_MASK)
    found = np.isin(guess, (cv2.GC_FGD, cv2.GC_PR_FGD)) & (painted > 0)
    return found.astype(np.uint8) * 255 if found.any() else mask
