"""한국 주식 페이지."""
from __future__ import annotations

from app.pages._common import KR_LIST
from app.pages._stock_list import render_stock_list


def render() -> None:
    render_stock_list(KR_LIST, "KR", "한국 주식", "kr")
