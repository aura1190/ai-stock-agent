"""Central configuration for the AI Stock Investment Agent.

All dates/times recorded by the system carry an explicit timezone.
Market data timestamps are stored in UTC plus the market-local timezone.
"""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_dotenv(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from the project .env into os.environ.

    Stdlib-only (no python-dotenv dependency). Existing environment
    variables win (e.g. GitHub Actions secrets are never overridden),
    comments/blank lines are ignored, and surrounding quotes are stripped.
    Values are never logged.
    """
    env_path = Path(path) if path is not None else PROJECT_ROOT / ".env"
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return  # no .env is a normal, supported state
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv()

DATA_DIR = Path(os.environ.get("DATA_DIR", PROJECT_ROOT / "data"))
DB_PATH = DATA_DIR / "stock_agent.db"
CACHE_DIR = DATA_DIR / "cache"
REPORTS_DIR = PROJECT_ROOT / "reports" / "output"

# Timezones used for display and for stamping collected data.
TZ_KR = "Asia/Seoul"
TZ_US = "America/New_York"
TZ_UTC = "UTC"

# Default universe. Indices first, then representative stocks.
KR_INDICES = {"KOSPI": "^KS11", "KOSDAQ": "^KQ11"}
US_INDICES = {"S&P 500": "^GSPC", "NASDAQ": "^IXIC", "Dow Jones": "^DJI"}

# (symbol, name, market, fdr_code, yahoo_symbol)
KR_STOCKS = [
    ("005930", "삼성전자", "KOSPI", "005930", "005930.KS"),
    ("000660", "SK하이닉스", "KOSPI", "000660", "000660.KS"),
    ("373220", "LG에너지솔루션", "KOSPI", "373220", "373220.KS"),
    ("005380", "현대차", "KOSPI", "005380", "005380.KS"),
    ("051910", "LG화학", "KOSPI", "051910", "051910.KS"),
    ("035420", "NAVER", "KOSPI", "035420", "035420.KS"),
    ("035720", "카카오", "KOSPI", "035720", "035720.KS"),
    ("247540", "에코프로비엠", "KOSDAQ", "247540", "247540.KQ"),
    ("086520", "에코프로", "KOSDAQ", "086520", "086520.KQ"),
    ("028300", "HLB", "KOSDAQ", "028300", "028300.KQ"),
]

US_STOCKS = [
    ("AAPL", "Apple", "NASDAQ", "AAPL", "AAPL"),
    ("MSFT", "Microsoft", "NASDAQ", "MSFT", "MSFT"),
    ("NVDA", "NVIDIA", "NASDAQ", "NVDA", "NVDA"),
    ("GOOGL", "Alphabet", "NASDAQ", "GOOGL", "GOOGL"),
    ("AMZN", "Amazon", "NASDAQ", "AMZN", "AMZN"),
    ("META", "Meta", "NASDAQ", "META", "META"),
    ("TSLA", "Tesla", "NASDAQ", "TSLA", "TSLA"),
    ("AMD", "AMD", "NASDAQ", "AMD", "AMD"),
    ("JPM", "JPMorgan", "NYSE", "JPM", "JPM"),
    ("JNJ", "Johnson & Johnson", "NYSE", "JNJ", "JNJ"),
]

MACRO_SYMBOLS = [
    ("KRW=X", "USD/KRW", "FX"),
    ("^VIX", "VIX", "Volatility"),
    ("^TNX", "US 10Y Treasury Yield", "Rates"),
    ("^TYX", "US 30Y Treasury Yield", "Rates"),
    ("GC=F", "Gold", "Commodity"),
    ("CL=F", "WTI Crude Oil", "Commodity"),
]

# News RSS feeds (keyless). Google News RSS needs no key.
NEWS_RSS_FEEDS = [
    ("Google News - Markets", "https://news.google.com/rss/search?q=stock%20market&hl=en-US&gl=US&ceid=US:en"),
    ("Google News - Economy", "https://news.google.com/rss/search?q=economy%20interest%20rates&hl=en-US&gl=US&ceid=US:en"),
    ("Google News - Korea Market", "https://news.google.com/rss/search?q=KOSPI%20Korea%20stock&hl=ko&gl=KR&ceid=KR:ko"),
    ("Google News - Earnings", "https://news.google.com/rss/search?q=earnings%20results&hl=en-US&gl=US&ceid=US:en"),
    ("Google News - Geopolitics", "https://news.google.com/rss/search?q=geopolitical%20risk%20markets&hl=en-US&gl=US&ceid=US:en"),
]

# Network behaviour
REQUEST_TIMEOUT = 20
MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2.0
YF_RATE_LIMIT_DELAY = 1.0  # seconds between yfinance calls

DISCLAIMER = (
    "투자 참고 정보입니다. 매수·매도 판단의 근거가 될 수 있으나 수익률을 보장하지 않으며, "
    "실제 매매 주문은 실행하지 않습니다. 투자 결정 전 공식 공시와 원문 기사를 직접 확인하세요."
)
