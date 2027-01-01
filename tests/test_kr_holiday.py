"""Tests for Korean market holiday handling in instagram_report.run.

Option A (user decision): on a Korean market holiday, skip the KR set and
generate/validate only the US set. The KR skip is detected from KOSPI's
last close (as_of) falling 1..10 calendar days before the report date
(e.g. report date 2026-12-31, last close 2026-12-30 — the 2026 year-end
KRX holiday). Missing or very stale KOSPI data still fails loudly, and a
direct validate() call keeps the strict KR rule (as_of == report date).

All market data here is clearly-labelled MOCK data imported from
tests/test_instagram_report.py — test-only, never real market data.
"""
from __future__ import annotations

import copy
import json
import logging
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from instagram_report import run  # noqa: E402
from instagram_report.caption import build_caption  # noqa: E402
from instagram_report.cards import render_all  # noqa: E402
from instagram_report.validate import ValidationError, validate  # noqa: E402
from tests.test_instagram_report import MOCK_DATA, MOCK_US_DATA  # noqa: E402


def _kr_holiday_data(report_date: str = "2026-12-31",
                     as_of: str = "2026-12-30") -> dict:
    """MOCK KR data for a holiday report date (last KR close = as_of)."""
    data = copy.deepcopy(MOCK_DATA)
    data["date"] = report_date
    for idx in data["indices"].values():
        idx["as_of"] = as_of
    for item in data["watchlist"]:
        item["as_of"] = as_of
    data["macro"]["USD/KRW"]["as_of"] = as_of
    data["data_basis"]["indices"] = {k: as_of for k in data["data_basis"]["indices"]}
    data["data_basis"]["watchlist"] = {k: as_of for k in data["data_basis"]["watchlist"]}
    data["data_basis"]["macro"] = {k: as_of for k in data["data_basis"]["macro"]}
    return data


def _us_next_day_data(report_date: str = "2026-12-31",
                      as_of: str = "2026-12-30") -> dict:
    """MOCK US data for the same report date (previous US close = as_of)."""
    data = copy.deepcopy(MOCK_US_DATA)
    data["date"] = report_date
    for idx in data["indices"].values():
        idx["as_of"] = as_of
    for item in data["watchlist"]:
        item["as_of"] = as_of
    data["data_basis"]["indices"] = {k: as_of for k in data["data_basis"]["indices"]}
    data["data_basis"]["watchlist"] = {k: as_of for k in data["data_basis"]["watchlist"]}
    return data


def _isolate_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "CARDS_DIR", tmp_path / "cards")
    monkeypatch.setattr(run, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr(run, "REELS_DIR", tmp_path / "reels")


def _run_cli(monkeypatch, *argv: str) -> int:
    monkeypatch.setattr(sys, "argv", ["instagram_report.run", *argv])
    return run.main()


def test_kr_holiday_skips_kr_and_still_runs_us(monkeypatch, tmp_path, caplog):
    _isolate_paths(monkeypatch, tmp_path)
    kr_data = _kr_holiday_data()
    us_data = _us_next_day_data()
    calls: list[tuple[str, str]] = []

    def fake_collect(date_str: str, basis: str = "kr"):
        calls.append((date_str, basis))
        return kr_data if basis == "kr" else us_data

    monkeypatch.setattr(run, "collect_daily", fake_collect)
    caplog.set_level(logging.INFO)

    rc = _run_cli(monkeypatch, "--date", "2026-12-31", "--set", "all", "--dry-run")

    assert rc == 0
    assert calls == [("2026-12-31", "kr"), ("2026-12-31", "us")]

    # KR: skipped gracefully — no cards, no snapshot, recorded as holiday.
    kr_log = json.loads(
        (tmp_path / "runs/2026-12-31/variant-a/kr/validation.json").read_text(encoding="utf-8"))
    assert kr_log["status"] == "SKIPPED_HOLIDAY"
    assert kr_log["kospi_last_close"] == "2026-12-30"
    assert "cards" not in kr_log
    assert not (tmp_path / "cards/2026-12-31/variant-a/kr").exists()
    assert not (tmp_path / "runs/2026-12-31/variant-a/kr"
                / "instagram-2026-12-31-kr.json").exists()

    # US: runs, validates, and renders normally.
    us_log = json.loads(
        (tmp_path / "runs/2026-12-31/variant-a/us/validation.json").read_text(encoding="utf-8"))
    assert us_log["status"] == "VALIDATED"
    assert len(us_log["cards"]) == 3
    for card in us_log["cards"]:
        assert Path(card).exists()

    summary = json.loads(
        (tmp_path / "runs/2026-12-31/variant-a/validation.json").read_text(encoding="utf-8"))
    assert summary["sets"]["kr"]["status"] == "SKIPPED_HOLIDAY"
    assert summary["sets"]["us"]["status"] == "VALIDATED"

    skip_records = [r for r in caplog.records
                    if "휴장일로 건너뜀" in r.getMessage()]
    assert len(skip_records) == 1
    assert skip_records[0].levelname == "INFO"
    assert skip_records[0].getMessage() == (
        "[한국 기준] 휴장일로 건너뜀 (보고일 2026-12-31, KOSPI 최근 종가 2026-12-30)")


def test_kr_holiday_skip_set_kr_only_exits_zero(monkeypatch, tmp_path, caplog):
    _isolate_paths(monkeypatch, tmp_path)
    monkeypatch.setattr(run, "collect_daily",
                        lambda date_str, basis="kr": _kr_holiday_data())
    caplog.set_level(logging.INFO)

    rc = _run_cli(monkeypatch, "--date", "2026-12-31", "--set", "kr", "--dry-run")

    assert rc == 0
    kr_log = json.loads(
        (tmp_path / "runs/2026-12-31/variant-a/kr/validation.json").read_text(encoding="utf-8"))
    assert kr_log["status"] == "SKIPPED_HOLIDAY"
    assert "휴장일로 건너뜀" in "\n".join(r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("case", ["missing_as_of", "kospi_failed", "very_old"])
def test_kr_missing_or_very_stale_kospi_fails_loudly(
        monkeypatch, tmp_path, caplog, case):
    _isolate_paths(monkeypatch, tmp_path)
    data = _kr_holiday_data()
    if case == "missing_as_of":
        data["indices"]["KOSPI"].pop("as_of")
    elif case == "kospi_failed":
        data["indices"]["KOSPI"]["success"] = False
        data["indices"]["KOSPI"].pop("as_of", None)
    else:  # 30 days before the report date — never a holiday skip
        data["indices"]["KOSPI"]["as_of"] = "2026-12-01"
    monkeypatch.setattr(run, "collect_daily", lambda date_str, basis="kr": data)
    caplog.set_level(logging.INFO)

    rc = _run_cli(monkeypatch, "--date", "2026-12-31", "--set", "kr", "--dry-run")

    assert rc == 2
    kr_log = json.loads(
        (tmp_path / "runs/2026-12-31/variant-a/kr/validation.json").read_text(encoding="utf-8"))
    assert kr_log["status"] == "FAILED"
    assert "KOSPI" in kr_log["error"]
    assert not (tmp_path / "cards").exists()  # nothing rendered or posted
    assert "VALIDATION FAILED [한국 기준]" in "\n".join(r.getMessage() for r in caplog.records)


@pytest.mark.parametrize("report_date, as_of, expected", [
    ("2026-12-31", "2026-12-31", "ok"),
    ("2026-12-31", "2026-12-30", "holiday"),
    ("2027-01-01", "2026-12-30", "holiday"),   # New Year holiday
    ("2026-12-31", "2026-12-21", "holiday"),   # 10 days: boundary included
    ("2026-12-31", "2026-12-20", "stale"),     # 11 days: too old, real error
    ("2026-12-31", "2027-01-02", "stale"),     # future date: real error
])
def test_kr_holiday_check_boundaries(report_date, as_of, expected):
    data = {"indices": {"KOSPI": {"success": True, "as_of": as_of}}}
    state, _detail = run.kr_holiday_check(data, report_date)
    assert state == expected


def test_direct_validate_still_requires_kr_as_of_on_report_date(tmp_path):
    """validate() keeps its strict KR rule even on holiday-shaped data."""
    data = _kr_holiday_data()  # report 2026-12-31, KOSPI as_of 2026-12-30
    _, lines = render_all(data, tmp_path / "kr-cards")
    caption = build_caption(data)
    with pytest.raises(ValidationError) as exc:
        validate(data, lines, caption, basis="kr", variant="a")
    assert "KOSPI 기준일 2026-12-30" in str(exc.value)
    assert "한국 종가 기준이 아님" in str(exc.value)
