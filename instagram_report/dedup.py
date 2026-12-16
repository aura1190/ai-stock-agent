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
                   set_name: str | None = None, kind: str | None = None) -> bool:
    """True when this date + content hash was already posted.

    ``kind`` scopes the check: "carousel" (default) or "reel". Entries
    written before kinds existed have no "kind" field and count as
    "carousel". A posted carousel never blocks its reel (and vice
    versa) — they are different posts with different content hashes
    anyway, but the kind scope makes the intent explicit.
    """
    # Identical content must never post twice, even when a later report
    # date re-collects the same market close (e.g. Monday's US run
    # re-collecting Friday's close). The report date therefore does not
    # scope the hash check; set + kind still do.
    return any(e.get("content_hash") == digest
               and (set_name is None or e.get("set", "kr") == set_name)
               and (kind is None or e.get("kind", "carousel") == kind)
               for e in load_log(path))


def _entry_basis_date(entry: dict) -> str | None:
    if entry.get("basis_date"):
        return entry["basis_date"]
    # Legacy entries: the caption's first line carries the basis date
    # as YY.MM.DD, e.g. "오늘의 미장 요약 | 26.12.11 (금)".
    import re
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{2})", entry.get("caption") or "")
    return f"20{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def already_posted_basis(basis_date: str | None, path: Path | None = None,
                         set_name: str | None = None,
                         kind: str | None = None) -> bool:
    """True when this market-close date was already posted for the set.

    Blocks a re-collected close (Monday run, Friday data) even if the
    rendered cards/caption differ slightly from the original post.
    """
    if not basis_date:
        return False
    return any(_entry_basis_date(e) == basis_date
               and (set_name is None or e.get("set", "kr") == set_name)
               and (kind is None or e.get("kind", "carousel") == kind)
               for e in load_log(path))


def record_post(date_str: str, digest: str, caption: str, post_url: str | None,
                card_paths: list[Path], path: Path | None = None,
                set_name: str | None = None, kind: str = "carousel",
                basis_date: str | None = None) -> dict:
    path = Path(path) if path else LOG_PATH
    entries = load_log(path)
    entry = {"date": date_str, "basis_date": basis_date,
             "set": set_name or "kr", "kind": kind,
             "content_hash": digest, "caption": caption,
             "post_url": post_url, "cards": [str(p) for p in card_paths]}
    entries.append(entry)
    path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry
