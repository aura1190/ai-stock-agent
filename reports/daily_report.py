"""일일 보고서 HTML 버전 생성.

generate_daily_report()로 만든 Markdown 보고서를 읽어
reports/templates/report.html 템플릿에 렌더링한다.
외부 의존성 없이 표준 라이브러리만으로 Markdown의 일부(제목, 목록,
굵은 글씨, 링크, 구분선, 문단)를 HTML로 변환한다.
"""
from __future__ import annotations

import html
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.settings import DISCLAIMER, REPORTS_DIR, TZ_KR, TZ_US  # noqa: E402
from reports.generator import generate_daily_report  # noqa: E402

TEMPLATE_PATH = Path(__file__).resolve().parent / "templates" / "report.html"


def _inline(text: str) -> str:
    """인라인 Markdown(**굵게**, [링크](url))을 HTML로 변환한다."""
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    return text


def markdown_to_html_body(md_text: str) -> str:
    """Markdown 본문을 HTML 조각으로 변환한다."""
    out: list[str] = []
    in_list = False

    def close_list():
        nonlocal in_list
        if in_list:
            out.append("</ul>")
            in_list = False

    for raw in md_text.splitlines():
        line = raw.strip()
        if not line:
            close_list()
            continue
        if line.startswith("## "):
            close_list()
            out.append(f"<h2>{_inline(line[3:].strip())}</h2>")
        elif line.startswith("# "):
            close_list()
            out.append(f"<h1>{_inline(line[2:].strip())}</h1>")
        elif line == "---":
            close_list()
            out.append("<hr>")
        elif line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_inline(line[2:].strip())}</li>")
        else:
            close_list()
            out.append(f"<p>{_inline(line)}</p>")
    close_list()
    return "\n".join(out)


def render_markdown_to_html(md_path: str | Path, out_dir: Path | None = None) -> Path:
    """Markdown 보고서 파일을 HTML 파일로 렌더링한다.

    출력: reports/output/daily-YYYY-MM-DD.html (Markdown 파일명 기준).
    """
    md_path = Path(md_path)
    md_text = md_path.read_text(encoding="utf-8")
    lines = [l for l in md_text.splitlines() if l.strip()]
    title = lines[0].lstrip("# ").strip() if lines else "일일 주식 시장 보고서"
    meta = ""
    if len(lines) > 1 and lines[1].startswith("생성 시각"):
        meta = lines[1]
    body = markdown_to_html_body(md_text)
    template = TEMPLATE_PATH.read_text(encoding="utf-8")
    rendered = (template
                .replace("{{TITLE}}", html.escape(title))
                .replace("{{META}}", html.escape(meta))
                .replace("{{CONTENT}}", body)
                .replace("{{DISCLAIMER}}", html.escape(DISCLAIMER))
                .replace("{{FOOTER}}", f"시간대: 한국 {TZ_KR}, 미국 {TZ_US}, 수집 시각 UTC 기준."))
    out = Path(out_dir or REPORTS_DIR)
    out.mkdir(parents=True, exist_ok=True)
    html_name = md_path.stem + ".html"  # daily-YYYY-MM-DD.md -> daily-YYYY-MM-DD.html
    html_path = out / html_name
    html_path.write_text(rendered, encoding="utf-8")
    return html_path


def generate_daily_report_html(md_path: str | Path | None = None,
                               out_dir: Path | None = None) -> Path:
    """일일 보고서의 HTML 버전을 생성한다.

    md_path가 없으면 generate_daily_report()로 Markdown을 먼저 만든 뒤
    같은 내용으로 HTML을 렌더링한다. HTML 경로를 반환한다.
    """
    if md_path is None:
        md_path = generate_daily_report(out_dir=out_dir)
    return render_markdown_to_html(md_path, out_dir=out_dir)


if __name__ == "__main__":
    print(f"HTML 보고서 생성: {generate_daily_report_html()}")
