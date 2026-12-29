"""ComfyUI API client for optional local image/video generation.

Uses ComfyUI's exported API-format workflow JSON. No fake generation or bundled
model assumptions: the user selects a compatible workflow installed in ComfyUI.
"""
from __future__ import annotations
import json, os, time, uuid, urllib.parse, urllib.request, urllib.error
from pathlib import Path

DEFAULT_COMFY_URL = "http://127.0.0.1:8188"

class GenerationError(RuntimeError): pass


def _url(base, path): return base.rstrip("/") + path


def _json_request(url, payload=None, timeout=30):
    data=None if payload is None else json.dumps(payload).encode("utf-8")
    req=urllib.request.Request(url,data=data,headers={"content-type":"application/json"} if data else {})
    try:
        with urllib.request.urlopen(req,timeout=timeout) as r: raw=r.read()
        return json.loads(raw.decode("utf-8")) if raw else {}
    except (OSError,urllib.error.URLError,TimeoutError) as e:
        raise GenerationError(f"Cannot communicate with ComfyUI: {e}") from e


def status(base=None):
    base=(base or os.environ.get("HULMA_COMFY_URL") or DEFAULT_COMFY_URL).rstrip("/")
    try:
        stats=_json_request(_url(base,"/system_stats"),timeout=4)
        return {"available":True,"system":stats,"url":base}
    except Exception as e: return {"available":False,"url":base,"error":str(e)}


def load_workflow(path):
    with open(path,"r",encoding="utf-8") as f: data=json.load(f)
    if not isinstance(data,dict) or not data:
        raise GenerationError("Workflow must be a non-empty ComfyUI API-format JSON object.")
    # ComfyUI API workflows are node-id -> {class_type, inputs}.
    if not all(isinstance(v,dict) and "class_type" in v and isinstance(v.get("inputs",{}),dict) for v in data.values()):
        raise GenerationError("This does not look like an API-format workflow. In ComfyUI use 'Save (API Format)'.")
    return data


def _multipart_upload(base, image_path):
    boundary="----Hulma"+uuid.uuid4().hex
    filename=os.path.basename(image_path)
    with open(image_path,"rb") as f: content=f.read()
    body=(f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{filename}\"\r\n"
          f"Content-Type: application/octet-stream\r\n\r\n").encode()+content+(f"\r\n--{boundary}--\r\n").encode()
    req=urllib.request.Request(_url(base,"/upload/image"),data=body,headers={"Content-Type":f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req,timeout=90) as r: result=json.loads(r.read().decode())
    except Exception as e: raise GenerationError(f"Could not upload source image to ComfyUI: {e}") from e
    name=result.get("name")
    if not name: raise GenerationError("ComfyUI did not return an uploaded image name.")
    return name


def prepare_workflow(workflow, prompt, image_name=None):
    """Clone workflow, fill positive text encoder(s), and optional LoadImage node."""
    graph=json.loads(json.dumps(workflow)); text_nodes=[]; image_nodes=[]
    for node_id,node in graph.items():
        cls=str(node.get("class_type","")); inputs=node.get("inputs",{}); title=str(node.get("_meta",{}).get("title", ""))
        if cls.startswith("CLIPTextEncode") or "TextEncode" in cls or "Prompt" in title:
            current=str(inputs.get("text", ""))
            if "negative" not in title.lower() and "negative" not in current.lower(): text_nodes.append((node_id,node))
        if cls in ("LoadImage","LoadImageMask") or "LoadImage" in cls: image_nodes.append((node_id,node))
    if not text_nodes: raise GenerationError("No positive text prompt node found. Add a CLIP Text Encode node to the ComfyUI workflow.")
    # Prefer explicitly named positive node; otherwise first eligible text encoder.
    text_nodes.sort(key=lambda pair: 0 if "positive" in str(pair[1].get("_meta",{}).get("title","" )).lower() else 1)
    text_nodes[0][1]["inputs"]["text"]=str(prompt).strip()
    if image_name:
        if not image_nodes: raise GenerationError("This workflow has no Load Image node for image-to-image/video input.")
        image_nodes[0][1]["inputs"]["image"]=image_name
    return graph


def _collect_files(history_item):
    found=[]
    for node in history_item.get("outputs",{}).values():
        for key in ("images","gifs","videos"):
            for item in node.get(key,[]) or []:
                if item.get("filename"):
                    found.append({"filename":item["filename"],"subfolder":item.get("subfolder",""),"type":item.get("type","output")})
    return found


def generate(workflow_path, prompt, output_dir, *, source_image=None, base=None, timeout=1800, progress=None):
    base=(base or os.environ.get("HULMA_COMFY_URL") or DEFAULT_COMFY_URL).rstrip("/")
    if not prompt.strip(): raise GenerationError("Write a generation prompt first.")
    workflow=load_workflow(workflow_path)
    uploaded=_multipart_upload(base,source_image) if source_image else None
    graph=prepare_workflow(workflow,prompt,uploaded)
    client_id=uuid.uuid4().hex
    result=_json_request(_url(base,"/prompt"),{"prompt":graph,"client_id":client_id},timeout=45)
    prompt_id=result.get("prompt_id")
    if not prompt_id: raise GenerationError("ComfyUI did not return a prompt ID: "+str(result)[:500])
    deadline=time.time()+max(60,int(timeout))
    while time.time()<deadline:
        history=_json_request(_url(base,"/history/"+urllib.parse.quote(prompt_id)),timeout=15)
        item=history.get(prompt_id,{}) if isinstance(history,dict) else {}
        files=_collect_files(item) if item else []
        if files:
            os.makedirs(output_dir,exist_ok=True); saved=[]
            for entry in files:
                query=urllib.parse.urlencode(entry)
                try:
                    with urllib.request.urlopen(_url(base,"/view?"+query),timeout=90) as r: content=r.read()
                except Exception as e: raise GenerationError(f"Could not retrieve generated output: {e}") from e
                name=os.path.basename(entry["filename"])
                target=os.path.join(output_dir,name)
                if os.path.exists(target):
                    stem,ext=os.path.splitext(name); target=os.path.join(output_dir,f"{stem}_{prompt_id[:8]}{ext}")
                with open(target,"wb") as f: f.write(content)
                saved.append(target)
            if progress: progress("Generation complete")
            return saved
        if item.get("status",{}).get("status_str")=="error":
            raise GenerationError("ComfyUI workflow failed. Check the ComfyUI console for node details.")
        if progress: progress("Waiting for ComfyUI…")
        time.sleep(2)
    raise GenerationError("Generation timed out. Check ComfyUI queue and GPU memory.")
