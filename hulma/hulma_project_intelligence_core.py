"""Pure project diagnostics and workflow validation."""
from __future__ import annotations
import os

def inspect_project(clips, layers, sounds):
    issues=[]; recommendations=[]
    if not clips:
        issues.append(("error","No clips on the timeline","Import footage to begin."))
        return {"issues":issues,"recommendations":recommendations,"duration":0.0}
    duration=0.0
    for i,c in enumerate(clips,1):
        try: length=max(0.0,(float(c.get("end",0))-float(c.get("start",0)))/max(.01,float(c.get("speed",1) or 1)))
        except Exception: length=0.0
        duration+=length
        path=c.get("path","")
        if not path or not os.path.isfile(path): issues.append(("error",f"Clip {i}: media unavailable", "Relink or replace this source before export."))
        if length<=0: issues.append(("error",f"Clip {i}: invalid duration", "Set a valid source in/out range."))
        if i>1 and c.get("trans") and float(c.get("tdur",0) or 0)<=0:
            issues.append(("warning",f"Clip {i}: transition duration is zero", "Set a positive transition duration or use a cut."))
    if not any(c.get("text") for c in clips) and not any(x.get("kind")=="text" for x in layers):
        recommendations.append(("Add an opening title","A short opening title can help viewers understand the video."))
    if not any(s.get("kind")=="music" for s in sounds):
        recommendations.append(("Review background music","No separate music bed is attached. Add one only if it suits the content."))
    if duration>300:
        recommendations.append(("Consider chapter markers", "This project is over five minutes; markers can make longer edits easier to navigate."))
    if len(clips)>=8 and sum(1 for c in clips if c.get("trans"))==0:
        recommendations.append(("Review scene transitions","The timeline has many clips and no transitions. This may be intentional; review the pacing."))
    return {"issues":issues,"recommendations":recommendations,"duration":round(duration,2),"clip_count":len(clips),"layer_count":len(layers),"audio_count":len(sounds)}

