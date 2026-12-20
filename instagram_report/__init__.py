"""Instagram daily stock report automation.

Pipeline: collect (reuses existing collectors/analysis) -> render cards
(PIL, 1080x1350) -> validate (numbers/dates re-checked against source
data) -> caption -> dedup -> publish via Muse instagram-cli.

Two strictly market-separated sets per date (``--set kr|us|all``):
- kr (한국 주식 세트, 한국 기준): ONLY Korean content — KOSPI, KOSDAQ,
  Korean stocks, USD/KRW. Basis: the Korean close on the report date
  (15:30 KST).
- us (미국 주식 세트, 미국 기준): ONLY US content — S&P 500, NASDAQ,
  Dow Jones, US stocks, VIX, US 10Y Treasury Yield, US news.
  Basis: yesterday's US close — the last completed US session before
  the report date (16:00 EST). Generatable any time; it never waits
  for today's US close and never uses an intraday bar.
Card 1 title is "오늘의 시장요약" in both sets; cards carry no set label
at all (the small "한국 기준" / "미국 기준" header label was removed
2026-12-11 at the user's request). Validation rejects
any cross-market content in a set.

Posting limitation (honest): the Muse `instagram-cli` needs the user's
Muse-connected Instagram session, so it cannot run inside GitHub Actions.
The stock.sum account is a personal account, so Instagram Graph API
auto-posting from Actions is also not possible without converting it to a
professional account, linking a Facebook Page, and creating a Meta
developer app with a long-lived token. The Actions workflow therefore only
generates and commits the cards and validation log; posting is a separate
step run locally / via Muse. See README and
.github/workflows/instagram-daily.yml.
"""
from __future__ import annotations

ACCOUNT_USERNAME = "stock.sum"
ACCOUNT_FBID = "17841421771447525"

DISCLAIMER = (
    "본 콘텐츠는 개인적인 정보 공유 목적으로 작성되었습니다. "
    "유료 투자 자문이 아니며, 수익을 보장하지 않고, 실제 매매 주문을 실행하지 않습니다. "
    "투자 결정 전 공식 공시와 원문 기사를 직접 확인하세요."
)

BANNED_PHRASES = [
    "매수하세요", "매도하세요", "매수 추천", "매도 추천", "반드시 오릅니다",
    "보장합니다", "수익 보장", "확실한 수익", "지금 사세요", "지금 파세요",
    "buy now", "guaranteed return",
]

HASHTAGS = [
    "#주식", "#증시", "#코스피", "#코스닥", "#미국주식", "#SP500", "#나스닥",
    "#경제뉴스", "#투자정보", "#데일리리포트", "#stocksum",
]

# Per-set hashtags — strictly one market per set (no cross-market tags).
# Report-style sets approved 2026-12-11 and actually posted.
KR_HASHTAGS = [
    "#오늘의국장", "#국장", "#코스피", "#코스닥", "#주식",
    "#주식시황", "#장마감시황", "#주도주", "#특징주",
]
US_HASHTAGS = [
    "#오늘의미장", "#미장", "#나스닥", "#주식",
    "#주식시황", "#장마감시황", "#주도주", "#특징주",
]
