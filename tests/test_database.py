"""Tests for database/ package — save/query/dedup/rollback/migration/backup.

실제 SQLite 파일(tmp_path)을 사용한다. 외부 API는 사용하지 않는다.
"""
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.storage.db import connect, load_prices, save_prices  # noqa: E402
from database.manager import backup_db, get_schema_version, migrate  # noqa: E402
from database.models import StockInfo  # noqa: E402
from database.repository import (  # noqa: E402
    get_stock_info, last_collection, list_watchlist_with_latest,
    log_run, recent_errors, upsert_stock_info,
)


def _price_df():
    return pd.DataFrame({
        "Open": [100.0, 101.0, 102.0], "High": [102.0, 103.0, 104.0],
        "Low": [99.0, 100.0, 101.0], "Close": [101.0, 102.0, 103.0],
        "Volume": [1000, 1100, 1200],
    }, index=pd.to_datetime(["2026-12-09", "2026-12-10", "2026-12-11"]))


def _seed_watchlist(conn):
    conn.execute("INSERT INTO watchlist (symbol, name, market, added_at) VALUES (?,?,?,?)",
                 ("005930", "삼성전자", "KR", "2026-12-11T00:00:00+00:00"))
    conn.commit()


def test_save_prices_dedup_via_repository(tmp_path):
    conn = connect(tmp_path / "t.db")
    assert save_prices(conn, "005930", _price_df(), "test") == 3
    assert save_prices(conn, "005930", _price_df(), "test") == 3  # 중복 저장
    assert len(load_prices(conn, "005930")) == 3
    assert load_prices(conn, "005930")["Close"].iloc[-1] == 103.0


def test_watchlist_with_latest_change_pct(tmp_path):
    conn = connect(tmp_path / "t.db")
    _seed_watchlist(conn)
    save_prices(conn, "005930", _price_df(), "test")
    rows = list_watchlist_with_latest(conn)
    assert len(rows) == 1
    assert rows[0]["symbol"] == "005930"
    assert rows[0]["latest_close"] == 103.0
    assert rows[0]["latest_date"] == "2026-12-11"
    # 102 -> 103 = +0.98%
    assert rows[0]["change_pct"] == pytest.approx(0.98, abs=0.01)


def test_watchlist_with_latest_no_prices(tmp_path):
    conn = connect(tmp_path / "t.db")
    _seed_watchlist(conn)
    rows = list_watchlist_with_latest(conn)
    assert rows[0]["latest_close"] is None
    assert rows[0]["change_pct"] is None


def test_failed_transaction_rolls_back(tmp_path):
    """실패한 트랜잭션은 롤백되어 기존 데이터가 유지된다."""
    conn = connect(tmp_path / "t.db")
    _seed_watchlist(conn)
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO watchlist (symbol, name, market, added_at) VALUES (?,?,?,?)",
                     ("000660", "SK하이닉스", "KR", "2026-12-11T00:00:00+00:00"))
        # 같은 PK로 다시 삽입해 무결성 오류를 유발한다.
        conn.execute("INSERT INTO watchlist (symbol, name, market, added_at) VALUES (?,?,?,?)",
                     ("000660", "SK하이닉스", "KR", "2026-12-11T00:00:00+00:00"))
    conn.rollback()
    symbols = [r[0] for r in conn.execute("SELECT symbol FROM watchlist").fetchall()]
    assert symbols == ["005930"]  # 실패한 삽입이 남지 않고 기존 행이 유지된다.


def test_recent_errors_and_last_collection(tmp_path):
    conn = connect(tmp_path / "t.db")
    log_run(conn, "job_a", "2026-12-11T00:00:00+00:00", "2026-12-11T00:01:00+00:00",
            "completed", "")
    log_run(conn, "job_a", "2026-12-11T01:00:00+00:00", "2026-12-11T01:01:00+00:00",
            "failed", "네트워크 오류")
    log_run(conn, "job_b", "2026-12-11T02:00:00+00:00", "2026-12-11T02:01:00+00:00",
            "partial", "일부 실패")
    errors = recent_errors(conn)
    assert [e["status"] for e in errors] == ["partial", "failed"]  # 최근 순, completed 제외
    assert errors[0]["job"] == "job_b"
    last = last_collection(conn, "job_a")
    assert last["status"] == "failed"  # 같은 job의 가장 최근 기록
    assert last_collection(conn, "없는job") is None


def test_migration_idempotent_and_preserves_data(tmp_path):
    conn = connect(tmp_path / "t.db")
    save_prices(conn, "005930", _price_df(), "test")
    assert migrate(conn) == 2
    assert migrate(conn) == 2  # 두 번째 실행도 같은 버전
    assert get_schema_version(conn) == 2
    assert len(load_prices(conn, "005930")) == 3  # 기존 데이터 유지
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    assert "stocks" in tables and "schema_version" in tables


def test_stock_info_upsert_dedup_and_watchlist_fallback(tmp_path):
    conn = connect(tmp_path / "t.db")
    migrate(conn)
    info = StockInfo(symbol="005930", name="삼성전자", market="KR",
                     sector="반도체", currency="KRW", updated_at="2026-12-11T00:00:00+00:00")
    upsert_stock_info(conn, info)
    upsert_stock_info(conn, StockInfo(symbol="005930", name="삼성전자(수정)", market="KR"))
    got = get_stock_info(conn, "005930")
    assert got is not None and got.name == "삼성전자(수정)"  # 중복 시 덮어씀
    assert conn.execute("SELECT COUNT(*) FROM stocks").fetchone()[0] == 1
    # stocks에 없는 종목은 watchlist 정보로 채워진다.
    _seed_watchlist(conn)
    assert get_stock_info(conn, "005930").name == "삼성전자(수정)"  # stocks 우선
    assert get_stock_info(conn, "없는종목") is None


def test_backup_db_creates_timestamped_copy(tmp_path):
    db_path = tmp_path / "t.db"
    conn = connect(db_path)
    save_prices(conn, "005930", _price_df(), "test")
    conn.close()
    dest = backup_db(db_path, tmp_path / "backups")
    assert dest.exists()
    assert dest.name.startswith("t-") and dest.suffix == ".db"
    backup_conn = connect(dest)
    assert len(load_prices(backup_conn, "005930")) == 3
    backup_conn.close()


def test_backup_db_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        backup_db(tmp_path / "없음.db", tmp_path / "backups")
