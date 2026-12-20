"""Publish via Muse instagram-cli and verify the post exists afterwards."""
from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

from instagram_report import ACCOUNT_FBID

logger = logging.getLogger(__name__)
CLI = "/opt/hatch/bin/instagram-cli"


def publish_carousel(card_paths: list[Path], caption: str,
                     account_id: str = ACCOUNT_FBID) -> dict:
    """Post the carousel. Returns the CLI result dict (stdout parsed if JSON)."""
    cmd = [CLI, "post-feed", "--account-id", account_id]
    for p in card_paths:
        cmd += ["--file", str(p)]
    cmd += ["--caption", caption]
    logger.info("publishing %d cards to %s", len(card_paths), account_id)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    out = (proc.stdout or "") + (proc.stderr or "")
    result: dict = {"returncode": proc.returncode, "raw": out[:2000]}
    try:
        parsed = json.loads(proc.stdout)
        if isinstance(parsed, dict):
            result.update(parsed)
    except (ValueError, TypeError):
        pass
    if proc.returncode != 0:
        raise RuntimeError(f"instagram-cli post-feed failed (rc={proc.returncode}): {out[:1000]}")
    return result


def publish_reel(video_path: Path, cover_path: Path, caption: str,
                 account_id: str = ACCOUNT_FBID) -> dict:
    """Post a reel (video + cover image) with the same CLI result shape as
    :func:`publish_carousel`. Used by ``run.py --reel --post``."""
    cmd = [CLI, "post-reel", "--account-id", account_id,
           "--video", str(video_path), "--cover", str(cover_path),
           "--caption", caption]
    logger.info("publishing reel %s to %s", video_path, account_id)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    out = (proc.stdout or "") + (proc.stderr or "")
    result: dict = {"returncode": proc.returncode, "raw": out[:2000]}
    try:
        parsed = json.loads(proc.stdout)
        if isinstance(parsed, dict):
            result.update(parsed)
    except (ValueError, TypeError):
        pass
    if proc.returncode != 0:
        raise RuntimeError(f"instagram-cli post-reel failed (rc={proc.returncode}): {out[:1000]}")
    return result


def extract_post_url(result: dict) -> str | None:
    """Find a post URL in the publish result (several possible shapes)."""
    for key in ("post_url", "url", "permalink", "link"):
        if result.get(key):
            return str(result[key])
    for key in ("post", "data", "result"):
        v = result.get(key)
        if isinstance(v, dict):
            for k in ("post_url", "url", "permalink", "link", "id"):
                if v.get(k):
                    return str(v[k])
    import re
    m = re.search(r"https?://[^\s\"']*instagram\.com/[^\s\"']*", result.get("raw", ""))
    return m.group(0) if m else None


def verify_posted(account_id: str = ACCOUNT_FBID) -> dict:
    """List the account's posts via the CLI (fresh account had 0 before)."""
    proc = subprocess.run([CLI, "posts", "--account-id", account_id],
                          capture_output=True, text=True, timeout=300)
    out = proc.stdout or ""
    try:
        return json.loads(out)
    except ValueError:
        return {"returncode": proc.returncode, "raw": out[:2000]}
