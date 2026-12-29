"""Pure template and creative-title asset logic; no Qt or project-schema changes."""
from __future__ import annotations

TEMPLATES = [
    {"id":"worship_recap","name":"Worship Recap","category":"Church / Worship","aspect":"landscape","title":"A Moment of Worship","subtitle":"Together in His presence","transition":"fade","description":"Gentle opening, readable title and calm transitions."},
    {"id":"sermon_highlights","name":"Sermon Highlights","category":"Church / Ministry","aspect":"landscape","title":"Message Highlights","subtitle":"A word to remember","transition":"fade","description":"Clean title treatment for teaching and message excerpts."},
    {"id":"church_announcement","name":"Church Announcement","category":"Church / Ministry","aspect":"landscape","title":"Church Announcement","subtitle":"You are welcome","transition":"wipeleft","description":"Bold, clear announcement title and readable lower third."},
    {"id":"testimony","name":"Testimony Story","category":"Story / Interview","aspect":"landscape","title":"A Story of Grace","subtitle":"A testimony of faith","transition":"fade","description":"Reflective pacing with a simple speaker-friendly title."},
    {"id":"social_reel","name":"Social Media Reel","category":"Social Media","aspect":"vertical","title":"A Moment to Remember","subtitle":"Watch and share","transition":"zoomin","description":"Vertical-first social clip with concise opening title."},
    {"id":"event_highlight","name":"Event Highlights","category":"Events","aspect":"landscape","title":"Event Highlights","subtitle":"Moments worth sharing","transition":"slideleft","description":"Energetic event recap with a clear opening title."},
]


def title_layer(text, start, duration, canvas, *, lower=False):
    return {"kind":"text", "path":"", "text":str(text), "start":round(max(0.0,start),2),
        "dur":round(max(1.0,min(5.0,duration)),2), "x":0.0,
        "y":-canvas[1]*(.08 if lower else .34), "scale":.92 if lower else 1.18,
        "font":"Arial", "color":"#ffffff", "outline":"#17120c",
        "bg":"#88000000" if lower else "#44000000", "template_asset":True}


def validate_asset(name, text, style="Title"):
    name, text = str(name).strip()[:60], str(text).strip()[:180]
    if not name or not text:
        raise ValueError("Asset name and text are required.")
    if style not in ("Title", "Lower third", "Subtitle", "Bible verse"):
        raise ValueError("Unsupported creative asset style.")
    return {"name":name,"text":text,"style":style}
