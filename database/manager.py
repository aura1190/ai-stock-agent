"""스키마 버전 마이그레이션과 DB 백업.

- migrate(conn): 멱등. v1 = data.storage.db.connect가 만드는 기존 스키마,
  v2 = stocks 정보 테이블 + schema_version 테이블 추가.
  이미 적용된 버전은 다시 적용하지 않는다.
- backup_db(db_path, backup_dir): SQLite 백업 API로 타임스탬프 이름의
  복사본을 만든다(WAL 파일이 있어도 안전).
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from data.storage.db import SCHEMA

CURRENT_SCHEMA_VERSION = 2

_STOCKS_SCHEMA = """
CREATE TABLE IF NOT EXISTS stocks (
    symbol TEXT PRIMARY KEY,
    name TEXT,
    market TEXT,
    sector TEXT,
    currency TEXT,
    updated_at TEXT
);
"""

_SCHEMA_VERSION_TABLE = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL
);
"""


def get_schema_version(conn: sqlite3.Connection) -> int:
    """현재 스키마 버전. schema_version 테이블이 없으면 0."""
    has_table = conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='schema_version'"
    ).fetchone()[0] > 0
    if not has_table:
        return 0
    row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
    return int(row[0]) if row and row[0] is not None else 0


def _set_version(conn: sqlite3.Connection, version: int) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO schema_version (version, applied_at) VALUES (?, ?)",
        (version, datetime.now(timezone.utc).isoformat()),
    )


def migrate(conn: sqlite3.Connection) -> int:
    """스키마를 최신 버전까지 마이그레이션한다(멱등). 적용된 버전을 반환한다."""
    # v1: 기존 스키마 (이미 있으면 CREATE TABLE IF NOT EXISTS라서 안전)
    conn.executescript(SCHEMA)
    conn.execute(_SCHEMA_VERSION_TABLE)
    version = get_schema_version(conn)
    if version < 1:
        _set_version(conn, 1)
        version = 1
    # v2: stocks 정보 테이블 추가
    if version < 2:
        conn.execute(_STOCKS_SCHEMA)
        _set_version(conn, 2)
        version = 2
    conn.commit()
    return version


def backup_db(db_path: str | Path, backup_dir: str | Path) -> Path:
    """DB 파일을 타임스탬프 이름으로 백업한다. 백업 파일 경로를 반환한다."""
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"데이터베이스 파일이 없습니다: {db_path}")
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = backup_dir / f"{db_path.stem}-{stamp}.db"
    # SQLite 온라인 백업 API: WAL이 있어도 일관된 복사본을 만든다.
    src = sqlite3.connect(str(db_path))
    try:
        dst = sqlite3.connect(str(dest))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    return dest
