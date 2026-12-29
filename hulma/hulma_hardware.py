"""Best-effort cross-vendor hardware discovery for adaptive local AI."""
from __future__ import annotations
import ctypes, os, platform, shutil, subprocess


def _int(value):
    try: return int(float(value))
    except (TypeError, ValueError): return 0


def _ram():
    try:
        import psutil
        m = psutil.virtual_memory()
        return int(m.total // 1048576), int(m.available // 1048576)
    except Exception:
        pass
    if os.name == "nt":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        try:
            m = MEMORYSTATUSEX(); m.dwLength = ctypes.sizeof(m); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return int(m.ullTotalPhys // 1048576), int(m.ullAvailPhys // 1048576)
        except Exception: pass
    return 0, 0


def _nvidia():
    exe = shutil.which("nvidia-smi")
    if not exe: return []
    try:
        r = subprocess.run([exe, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=4,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out=[]
        if r.returncode == 0:
            for line in r.stdout.splitlines():
                p=[x.strip() for x in line.split(",")]
                if len(p)>=3: out.append({"vendor":"NVIDIA","name":p[0],"vram_total_mb":_int(p[1]),"vram_free_mb":_int(p[2]),"backend":"CUDA"})
        return out
    except Exception: return []


def _windows_gpus():
    if os.name != "nt": return []
    ps = shutil.which("powershell") or shutil.which("pwsh")
    if not ps: return []
    script = "Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,DriverVersion | ConvertTo-Json -Compress"
    try:
        r=subprocess.run([ps,"-NoProfile","-NonInteractive","-Command",script],capture_output=True,text=True,timeout=8,
                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        if r.returncode or not r.stdout.strip(): return []
        import json
        data=json.loads(r.stdout); data=data if isinstance(data,list) else [data]
        result=[]
        for d in data:
            name=str(d.get("Name") or "Unknown GPU")
            vendor="AMD" if any(x in name.lower() for x in ("amd","radeon")) else "Intel" if "intel" in name.lower() else "Unknown"
            # Windows AdapterRAM is a 32-bit field and may be capped; mark it as reported capacity only.
            mb=int(d.get("AdapterRAM") or 0)//1048576
            result.append({"vendor":vendor,"name":name,"vram_total_mb":mb,"vram_free_mb":0,"backend":"DirectML/CPU","vram_estimated":True})
        return result
    except Exception: return []


def detect():
    ram_total, ram_available = _ram()
    # Merge the reliable NVIDIA query with Windows' adapter inventory so hybrid
    # laptops/desktops can report Intel/AMD integrated adapters as well.
    gpus = _nvidia()
    known = {g.get("name", "").lower() for g in gpus}
    for gpu in _windows_gpus():
        if gpu.get("name", "").lower() not in known:
            gpus.append(gpu)
    cpu = platform.processor() or platform.machine() or "Unknown CPU"
    vram = max((g.get("vram_total_mb",0) for g in gpus), default=0)
    if vram >= 16000 and ram_total >= 32768: tier="high"
    elif vram >= 6000 and ram_total >= 16384: tier="mid"
    elif ram_total >= 8192: tier="entry"
    else: tier="basic"
    return {"platform":platform.platform(),"cpu":cpu,"logical_cores":os.cpu_count() or 1,
            "ram_total_mb":ram_total,"ram_available_mb":ram_available,"gpus":gpus,
            "vram_total_mb":vram,"tier":tier,"ollama_available":bool(shutil.which("ollama"))}


def model_recommendations(info=None):
    info=info or detect(); ram=info.get("ram_total_mb",0); vram=info.get("vram_total_mb",0)
    if vram>=12000 and ram>=24576: return ["qwen3.5:9b","qwen3.5:4b"]
    if vram>=6000 and ram>=12288: return ["qwen3.5:4b","qwen3.5:1.5b"]
    if ram>=16000: return ["qwen3.5:4b","qwen3.5:1.5b"]
    return ["qwen3.5:1.5b"]


def vision_recommendations(info=None):
    info=info or detect()
    return ["qwen2.5vl:3b"] if info.get("vram_total_mb",0)>=6000 or info.get("ram_total_mb",0)>=16000 else ["qwen2.5vl:3b"]
