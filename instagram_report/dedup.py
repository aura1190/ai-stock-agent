"""Duplicate prevention: posted date + content hash log (JSON)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

LOG_PATH = Path(__file__).resolve().parent / "posted_log.json"


def content_hash(caption: str, card_paths: list[Path]) -> str:
    h = hashlib.sha256()
    h.update(caption.encode("utf-8"))
    for p in card_paths:
        h.update(Path(p).read_bytes())
    return h.hexdigest()


def load_log(path: Path | None = None) -> list[dict]:
    path = Path(path) if path else LOG_PATH
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (ValueError, OSError):
        return []


def already_posted(date_str: str, digest: str, path: Path | None = None,
                   set_name: str | None = None) -> bool:
    return any(e.get("date") == date_str and e.get("content_hash") == digest
               and (set_name is None or e.get("set", "kr") == set_name)
               for e in load_log(path))


def record_post(date_str: str, digest: str, caption: str, post_url: str | None,
                card_paths: list[Path], path: Path | None = None,
                set_name: str | None = None) -> dict:
    path = Path(path) if path else LOG_PATH
    entries = load_log(path)
    entry = {"date": date_str, "set": set_name or "kr",
             "content_hash": digest, "caption": caption,
             "post_url": post_url, "cards": [str(p) for p in card_paths]}
    entries.append(entry)
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry
