"""Lightweight Always-Free health checks (stdlib only, no network by default)."""
from __future__ import annotations
import json, shutil, socket, time
from pathlib import Path

def _meminfo():
    out={}
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            k,_,v=line.partition(":"); out[k]=int(v.strip().split()[0])*1024
    except Exception: pass
    return out
def _net_bytes():
    total=0
    try:
        for line in Path("/proc/net/dev").read_text().splitlines()[2:]:
            name,_,rest=line.partition(":")
            if name.strip()=="lo": continue
            f=rest.split(); total+=int(f[0])+int(f[8])
    except Exception: pass
    return total
def health_report(root="."):
    root=Path(root); du=shutil.disk_usage(root); mem=_meminfo()
    warnings=[]
    disk_pct=du.used/du.total*100
    if disk_pct>85: warnings.append(f"disk {disk_pct:.1f}%")
    mem_pct=None
    if mem.get("MemTotal"):
        mem_pct=(1-mem.get("MemAvailable",0)/mem["MemTotal"])*100
        if mem_pct>90: warnings.append(f"memory {mem_pct:.1f}%")
    swap_pct=None
    if mem.get("SwapTotal"):
        swap_pct=(1-mem.get("SwapFree",0)/mem["SwapTotal"])*100
        if swap_pct>80: warnings.append(f"swap {swap_pct:.1f}%")
    last=None
    db=root/"data"/"stock_agent.db"
    if db.exists(): last=db.stat().st_mtime
    return {"ok":not warnings,"warnings":warnings,"disk_used_pct":round(disk_pct,2),
      "disk_free_gb":round(du.free/1e9,2),"memory_used_pct":round(mem_pct,2) if mem_pct is not None else None,
      "swap_used_pct":round(swap_pct,2) if swap_pct is not None else None,
      "net_bytes_since_boot":_net_bytes(),"db_age_hours":round((time.time()-last)/3600,2) if last else None,
      "halt_file":(root/"data"/"TRADING_HALT").exists()}

def prune_old_files(directory, keep_days=30, max_total_mb=200):
    """Delete old logs/reports only; never .env/db. Returns removed count."""
    d=Path(directory); removed=0; cutoff=time.time()-keep_days*86400
    if not d.exists(): return 0
    files=sorted((p for p in d.rglob("*") if p.is_file() and p.suffix in {".log",".md",".json",".txt"}),key=lambda p:p.stat().st_mtime)
    for p in files:
        if p.stat().st_mtime<cutoff: p.unlink(); removed+=1
    total=sum(p.stat().st_size for p in d.rglob("*") if p.is_file())
    for p in files:
        if total<=max_total_mb*1024*1024: break
        if p.exists(): total-=p.stat().st_size; p.unlink(); removed+=1
    return removed

def should_alert(state_path, key, cooldown_hours=24):
    p=Path(state_path); state={}
    if p.exists():
        try: state=json.loads(p.read_text())
        except Exception: state={}
    now=time.time()
    if now-state.get(key,0)<cooldown_hours*3600: return False
    state[key]=now; p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(state)); return True
