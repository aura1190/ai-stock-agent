"""일일 보고서 페이지: reports/output/*.md (및 *.html) 목록과 뷰어."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from config.settings import REPORTS_DIR


def list_reports(out_dir: Path | None = None) -> list[Path]:
    """Pure helper: .md/.html reports, newest first."""
    out_dir = Path(out_dir or REPORTS_DIR)
    if not out_dir.exists():
        return []
    files = [p for p in out_dir.iterdir()
             if p.is_file() and p.suffix.lower() in (".md", ".html")]
    return sorted(files, key=lambda p: p.name, reverse=True)


def read_report(path: Path) -> str:
    return Path(path).read_text(encoding="utf-8")


def render() -> None:
    st.subheader("일일 보고서")
    files = list_reports()
    if not files:
        st.info("생성된 보고서가 없습니다. `python -m app.main report`로 보고서를 생성합니다.")
        return
    names = [p.name for p in files]
    selected = st.selectbox("보고서를 선택하세요", names)
    path = next(p for p in files if p.name == selected)
    st.caption(f"파일: {path} / 크기: {path.stat().st_size:,}바이트")
    text = read_report(path)
    if path.suffix.lower() == ".html":
        st.components.v1.html(text, height=800, scrolling=True)
    else:
        st.markdown(text)
