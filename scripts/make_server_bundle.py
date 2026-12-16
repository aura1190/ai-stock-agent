"""Build a small tar.gz for direct server upload (NOT GitHub).
Excludes .env, .git, caches, DB, instagram media/output, reports output."""
import hashlib, tarfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
EXCLUDE_DIRS={".git",".venv","__pycache__",".pytest_cache"}
EXCLUDE_PREFIX=("instagram_report/cards/","instagram_report/reels/","instagram_report/runs/","reports/output/","data/cache/")
EXCLUDE_FILES={".env","data/stock_agent.db","data/paper_portfolio.json"}
def include(p):
    rel=p.relative_to(ROOT).as_posix()
    if any(part in EXCLUDE_DIRS for part in p.relative_to(ROOT).parts): return False
    if rel in EXCLUDE_FILES or rel.startswith(EXCLUDE_PREFIX): return False
    if p.suffix in {".pyc",".mp4",".jpg",".png"} and rel.startswith("instagram_report/"): return False
    return True
if __name__=="__main__":
    out=ROOT.parent/f"ai-stock-agent-server-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    files=[p for p in ROOT.rglob("*") if p.is_file() and include(p)]
    with tarfile.open(out,"w:gz") as tf:
        for p in files: tf.add(p,arcname="ai-stock-agent/"+p.relative_to(ROOT).as_posix())
    sha=hashlib.sha256(out.read_bytes()).hexdigest()
    print(f"{out}\nfiles={len(files)} bytes={out.stat().st_size} sha256={sha}")
