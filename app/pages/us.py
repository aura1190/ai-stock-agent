"""미국 주식 페이지."""
from __future__ import annotations

from app.pages._common import US_LIST
from app.pages._stock_list import render_stock_list


def render() -> None:
    render_stock_list(US_LIST, "US", "미국 주식", "us")
