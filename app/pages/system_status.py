"""시스템 상태 페이지: 마지막 수집/분석 시각, 출처별 API 상태(가벼운 방식:
run_history의 마지막 성공 기록), 업데이트 상태, 최근 오류, 자동화 상태."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import streamlit as st

from config.settings import DB_PATH, PROJECT_ROOT
from data.storage.db import connect

WORKFLOWS_DIR = PROJECT_ROOT / ".github" / "workflows"
CRON_RE = re.compile(r'cron:\s*["\']([^"\']+)["\']')


def parse_workflow_schedules(workflows_dir: Path | None = None) -> list[dict]:
    """Pure helper: list workflow files with their cron schedules.

    The schedule line's preceding ``#`` comment lines are kept as the
    human-readable description (e.g. 'Every day at 07:00 UTC (16:00 KST)').
    Returns [] when the directory does not exist.
    """
    workflows_dir = Path(workflows_dir or WORKFLOWS_DIR)
    if not workflows_dir.exists():
        return []
    out = []
    for path in sorted(workflows_dir.glob("*.y*ml")):
        lines = path.read_text(encoding="utf-8").splitlines()
        schedules = []
        for i, line in enumerate(lines):
            m = CRON_RE.search(line)
            if not m:
                continue
            comment = ""
            j = i - 1
            notes = []
            while j >= 0 and lines[j].strip().startswith("#"):
                notes.append(lines[j].strip().lstrip("#").strip())
                j -= 1
            if notes:
                comment = " ".join(reversed(notes))
            schedules.append({"cron": m.group(1), "description": comment})
        name = ""
        for line in lines:
            if line.startswith("name:"):
                name = line.split(":", 1)[1].strip()
                break
        out.append({"file": path.name, "name": name or path.name,
                    "schedules": schedules})
    return out


def last_run_per_job(conn) -> list[dict]:
    """Pure helper: latest run_history row per job."""
    rows = conn.execute(
        "SELECT job, started_at, finished_at, status, detail FROM run_history "
        "ORDER BY id DESC").fetchall()
    seen: dict[str, dict] = {}
    for job, started, finished, status, detail in rows:
        if job not in seen:
            seen[job] = {"작업": job, "시작": started, "종료": finished,
                         "상태": status, "상세": detail}
    return list(seen.values())


def recent_errors(conn, limit: int = 10) -> list[dict]:
    rows = conn.execute(
        "SELECT job, started_at, finished_at, status, detail FROM run_history "
        "WHERE status != 'success' ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{"작업": r[0], "시작": r[1], "종료": r[2], "상태": r[3], "상세": r[4]}
            for r in rows]


def render() -> None:
    st.subheader("시스템 상태")
    conn = connect(DB_PATH)
    try:
        per_job = last_run_per_job(conn)
        st.subheader("마지막 수집·분석 시각 (작업별)")
        if per_job:
            st.dataframe(pd.DataFrame(per_job), use_container_width=True)
        else:
            st.write("실행 기록이 없습니다.")
        st.subheader("API 상태 (가벼운 확인: run_history의 마지막 성공 기록)")
        st.caption("실시간 API 호출을 하지 않고, 마지막 수집 실행 기록으로 "
                   "출처별 상태를 판단합니다. 'success'가 아니면 해당 출처의 "
                   "마지막 수집이 실패한 것입니다.")
        if per_job:
            for row in per_job:
                status = "정상" if row["상태"] == "success" else f"주의 ({row['상태']})"
                st.write(f"- {row['작업']}: **{status}** — 마지막 종료 {row['종료']}")
        else:
            st.write("확인할 실행 기록이 없습니다.")
        st.subheader("업데이트 상태")
        counts = conn.execute(
            "SELECT (SELECT COUNT(*) FROM prices), "
            "(SELECT COUNT(*) FROM indicators), (SELECT COUNT(*) FROM news)").fetchone()
        st.write(f"저장된 가격 행: {counts[0]:,} / 지표 행: {counts[1]:,} / 뉴스: {counts[2]:,}건")
        analysis_row = conn.execute(
            "SELECT kind, symbol, created_at FROM analysis_results "
            "ORDER BY id DESC LIMIT 1").fetchone()
        if analysis_row:
            st.write(f"마지막 분석 결과: {analysis_row[0]} {analysis_row[1] or ''} "
                     f"({analysis_row[2]})")
        else:
            st.write("저장된 분석 결과가 없습니다.")
        st.subheader("최근 오류 (실패한 실행 기록)")
        errors = recent_errors(conn)
        if errors:
            st.dataframe(pd.DataFrame(errors), use_container_width=True)
        else:
            st.write("최근 실패 기록이 없습니다.")
    finally:
        conn.close()
    st.subheader("자동화 상태 (GitHub Actions 워크플로)")
    workflows = parse_workflow_schedules()
    if not workflows:
        st.write("워크플로 파일이 없습니다 (.github/workflows).")
    for wf in workflows:
        st.write(f"- **{wf['name']}** ({wf['file']})")
        if wf["schedules"]:
            for s in wf["schedules"]:
                desc = f" — {s['description']}" if s["description"] else ""
                st.write(f"  - 스케줄: `{s['cron']}`{desc}")
        else:
            st.write("  - 예약 스케줄(cron)이 없습니다. 수동 실행(workflow_dispatch)만 가능합니다.")
    st.caption("데이터베이스: data/stock_agent.db (SQLite)")
