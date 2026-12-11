"""관심 종목 페이지: 추가/삭제, 최신가·전일 대비·지표, 최근 뉴스, 등록 시각."""
from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from agents.monitoring import list_alerts
from analysis.technical import latest_indicators
from app.pages._common import NAME_TO_CODE, get_history, stock_news
from config.settings import DB_PATH
from data.storage.db import connect


def list_watchlist(conn) -> list[dict]:
    rows = conn.execute(
        "SELECT symbol, name, market, added_at FROM watchlist ORDER BY added_at"
    ).fetchall()
    return [{"symbol": r[0], "name": r[1], "market": r[2], "added_at": r[3]}
            for r in rows]


def add_watchlist(conn, symbol: str, name: str, market: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO watchlist (symbol,name,market,added_at) VALUES (?,?,?,?)",
        (symbol, name, market, datetime.now(timezone.utc).isoformat()))
    conn.commit()


def remove_watchlist(conn, symbol: str) -> None:
    conn.execute("DELETE FROM watchlist WHERE symbol=?", (symbol,))
    conn.commit()


def render() -> None:
    st.subheader("관심 종목")
    conn = connect(DB_PATH)
    try:
        rows = list_watchlist(conn)

        if rows:
            st.dataframe(pd.DataFrame(rows, columns=["symbol", "name", "market", "added_at"])
                         .rename(columns={"symbol": "코드", "name": "이름",
                                          "market": "시장", "added_at": "등록일"}),
                         use_container_width=True)
            st.subheader("종목별 현황")
            for r in rows:
                with st.expander(f"{r['name']}({r['symbol']}) — 등록 {str(r['added_at'])[:19]}"):
                    res = get_history(r["symbol"], r["market"])
                    if not res.get("success") or res.get("data") is None or len(res["data"]) < 2:
                        st.write("가격 데이터를 가져오지 못했습니다.")
                    else:
                        df = res["data"]
                        ind = latest_indicators(df)
                        chg = (float(df["Close"].iloc[-1]) / float(df["Close"].iloc[-2]) - 1) * 100
                        c1, c2, c3 = st.columns(3)
                        c1.metric("최신 종가", f"{ind['close']:,.2f}")
                        c2.metric("전일 대비", f"{chg:+.2f}%")
                        c3.metric("RSI14", f"{ind['RSI14']:.1f}" if ind["RSI14"] is not None else "—")
                        st.write(f"기준일: {ind['as_of']} / 출처: {res.get('source')} / "
                                 f"수집 시각(UTC): {res.get('collected_at')}")
                        if ind["interpretation"]:
                            for k, v in ind["interpretation"].items():
                                st.write(f"- **{k}**: {v}")
                    news = stock_news(conn, r["name"], r["symbol"], limit=3)
                    if news:
                        st.write("최근 관련 뉴스:")
                        for n in news:
                            st.markdown(f"  - [{n['title']}]({n['url']}) — {n['source']}, "
                                        f"{str(n.get('published_at', ''))[:10]}")
                    if st.button("삭제", key=f"del_{r['symbol']}"):
                        remove_watchlist(conn, r["symbol"])
                        st.success(f"{r['name']}을(를) 관심 종목에서 삭제했습니다.")
                        st.rerun()
        else:
            st.write("등록된 관심 종목이 없습니다.")

        st.subheader("관심 종목 추가")
        new_name = st.selectbox("추가할 종목", list(NAME_TO_CODE.keys()), key="watch")
        if st.button("관심 종목에 추가"):
            code, market = NAME_TO_CODE[new_name]
            add_watchlist(conn, code, new_name, market)
            st.success(f"{new_name}을(를) 관심 종목에 추가했습니다.")
            st.rerun()

        st.subheader("알림")
        alerts = list_alerts(conn, 20)
        if alerts:
            for a in alerts:
                st.write(f"- [{a['type']}] {a['message']} ({str(a['created_at'])[:19]})")
        else:
            st.write("알림이 없습니다. `python -m app.main monitor`로 관심 종목을 점검합니다.")
    finally:
        conn.close()
