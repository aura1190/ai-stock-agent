"""DART + SMTP integration tests. All network/SMTP is faked; the figures
below are SYNTHETIC test data, not real company financials."""
import io
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents import monitoring  # noqa: E402
from automation.email_alerts import (  # noqa: E402
    email_status, send_alerts_email, send_email_alert,
)
from config.settings import load_dotenv  # noqa: E402
from data.collectors import dart  # noqa: E402
from data.collectors.dart import (  # noqa: E402
    dart_status, enrich_kr_quote, fetch_dart_fundamentals,
    parse_corp_code_xml, parse_dart_accounts,
)
from data.storage.db import connect  # noqa: E402

FAKE_KEY = "fake-dart-key-for-tests"
SMTP_ENV = {"SMTP_HOST": "smtp.example.com", "SMTP_PORT": "587",
            "SMTP_USER": "sender@example.com",
            "SMTP_PASSWORD": "fake-app-password",
            "ALERT_EMAIL_TO": "a@example.com, b@example.com"}

# Synthetic DART rows: EPS 5,000 / equity 400조 / net income 30조.
SYNTHETIC_ROWS = [
    {"account_nm": "매출액", "thstrm_amount": "300,000,000,000,000"},
    {"account_nm": "영업이익", "thstrm_amount": "40,000,000,000,000"},
    {"account_nm": "당기순이익", "thstrm_amount": "30,000,000,000,000"},
    {"account_nm": "자본총계", "thstrm_amount": "400,000,000,000,000"},
    {"account_nm": "기본주당이익", "thstrm_amount": "5,000"},
    {"account_nm": "희석주당이익", "thstrm_amount": "4,900"},
]


# --- .env loader ---

def test_load_dotenv_no_override_and_quotes(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\nNEW_VAR="quoted"\nEXISTING=from_file\n\n',
                        encoding="utf-8")
    monkeypatch.setenv("EXISTING", "from_env")
    monkeypatch.delenv("NEW_VAR", raising=False)
    load_dotenv(env_file)
    import os
    assert os.environ["NEW_VAR"] == "quoted"
    assert os.environ["EXISTING"] == "from_env"  # real env wins
    load_dotenv(tmp_path / "missing.env")  # no file: no-op, no raise


# --- DART parsing / status ---

def test_parse_dart_accounts_derives_per_pbr():
    out = parse_dart_accounts(SYNTHETIC_ROWS, price=60_000,
                              market_cap=480_000_000_000_000,
                              shares_outstanding=8_000_000_000)
    assert out["trailing_eps"] == 5000
    assert out["trailing_pe"] == 12.0          # 60,000 / 5,000
    assert out["price_to_book"] == 1.2         # 480조 / 400조
    assert out["book_value_per_share"] == 50_000
    assert out["net_income"] == 30_000_000_000_000


def test_parse_dart_accounts_without_price_keeps_eps_only():
    out = parse_dart_accounts(SYNTHETIC_ROWS)
    assert out["trailing_eps"] == 5000
    assert out["trailing_pe"] is None and out["price_to_book"] is None


def test_parse_corp_code_xml_skips_unlisted():
    xml = (b"<result><list><corp_code>00126380</corp_code>"
           b"<stock_code>005930</stock_code></list>"
           b"<list><corp_code>99999999</corp_code>"
           b"<stock_code> </stock_code></list></result>")
    assert parse_corp_code_xml(xml) == {"005930": "00126380"}


def test_dart_without_key_is_noop_and_never_calls_network():
    class ExplodingSession:
        def get(self, *a, **k):
            raise AssertionError("network must not be called without a key")

    assert dart_status({})["configured"] is False
    out = fetch_dart_fundamentals("005930", env={}, session=ExplodingSession())
    assert out["success"] is False and out["configured"] is False
    quote = {"symbol": "005930", "trailing_pe": None,
             "price_to_book": None, "trailing_eps": None}
    enrich_kr_quote(quote, env={}, session=ExplodingSession())
    assert quote["trailing_eps"] is None
    assert quote["dart"]["configured"] is False


class _FakeResponse:
    def __init__(self, payload=None, content=b""):
        self._payload, self.content = payload, content

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class _FakeDartSession:
    """Serves corpCode.zip, one annual report, and share count."""

    def __init__(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("CORPCODE.xml",
                        "<result><list><corp_code>00126380</corp_code>"
                        "<stock_code>005930</stock_code></list></result>")
        self._zip = buf.getvalue()
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append(url)
        assert params["crtfc_key"] == FAKE_KEY
        if url.endswith("corpCode.xml"):
            return _FakeResponse(content=self._zip)
        if url.endswith("fnlttSinglAcntAll.json"):
            # 2025 (year-1 from 2026) has no data yet; 2024 CFS succeeds.
            if params["bsns_year"] == "2025":
                return _FakeResponse({"status": "013", "list": []})
            return _FakeResponse({"status": "000", "list": SYNTHETIC_ROWS})
        if url.endswith("stockTotqySttus.json"):
            return _FakeResponse({"status": "000", "list": [
                {"se": "보통주", "istc_totqy": "8,000,000,000"}]})
        raise AssertionError(url)


def test_fetch_dart_fundamentals_with_fake_session(tmp_path):
    out = fetch_dart_fundamentals(
        "005930", price=60_000, market_cap=480_000_000_000_000,
        session=_FakeDartSession(), env={"DART_API_KEY": FAKE_KEY},
        cache_path=tmp_path / "corp.json",
        today=datetime(2026, 12, 16, tzinfo=timezone.utc))
    assert out["success"] is True
    assert out["bsns_year"] == 2024 and out["fs_div"] == "CFS"
    assert out["trailing_eps"] == 5000
    assert out["trailing_pe"] == 12.0 and out["price_to_book"] == 1.2
    assert FAKE_KEY not in str(out)  # key never leaks into results


def test_enrich_kr_quote_fills_only_missing(monkeypatch):
    monkeypatch.setattr(dart, "fetch_dart_fundamentals", lambda code, **kw: {
        "success": True, "trailing_pe": 12.0, "price_to_book": 1.2,
        "trailing_eps": 5000})
    quote = {"symbol": "005930", "current_price": 60_000, "market_cap": None,
             "trailing_pe": 99.0, "price_to_book": None, "trailing_eps": None}
    enrich_kr_quote(quote, env={"DART_API_KEY": FAKE_KEY})
    assert quote["trailing_pe"] == 99.0      # existing value kept
    assert quote["price_to_book"] == 1.2     # missing filled
    assert quote["trailing_eps"] == 5000


# --- SMTP ---

class _FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port
        self.started_tls = self.logged_in = False
        self.sent = []
        _FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        self.started_tls = True

    def login(self, user, password):
        self.logged_in = (user, password)

    def send_message(self, message, to_addrs=None):
        self.sent.append((message, to_addrs))


def test_email_without_config_is_disabled_noop():
    assert email_status({})["configured"] is False
    assert email_status({})["missing"]  # names only
    out = send_email_alert("제목", "본문", env={},
                           smtp_factory=lambda *a, **k: (_ for _ in ()).throw(
                               AssertionError("must not connect")))
    assert out["sent"] is False and out["configured"] is False


def test_email_sends_via_fake_smtp():
    _FakeSMTP.instances.clear()
    out = send_email_alert("주가 알림", "본문", env=SMTP_ENV,
                           smtp_factory=_FakeSMTP)
    assert out["sent"] is True and out["recipients"] == 2
    server = _FakeSMTP.instances[0]
    assert (server.host, server.port) == ("smtp.example.com", 587)
    assert server.started_tls is True
    assert server.logged_in == ("sender@example.com", "fake-app-password")
    message, to_addrs = server.sent[0]
    assert message["Subject"] == "주가 알림"
    assert to_addrs == ["a@example.com", "b@example.com"]
    assert "fake-app-password" not in str(out)


def test_email_failure_is_reported_not_raised():
    def boom(*a, **k):
        raise OSError("connection refused (fake)")

    out = send_email_alert("제목", "본문", env=SMTP_ENV, smtp_factory=boom)
    assert out["sent"] is False and "OSError" in out["error"]


def test_send_alerts_email_empty_batch_sends_nothing():
    out = send_alerts_email([], env=SMTP_ENV,
                            smtp_factory=lambda *a, **k: (_ for _ in ()).throw(
                                AssertionError("must not connect")))
    assert out["sent"] is False


# --- monitoring wiring ---

def test_monitoring_emails_new_alerts_once(tmp_path, monkeypatch):
    import numpy as np
    import pandas as pd

    close = np.concatenate([np.full(39, 100.0), [110.0]])
    vol = np.concatenate([np.full(39, 10000.0), [30000.0]])
    idx = pd.date_range("2026-10-01", periods=len(close), freq="B")
    df = pd.DataFrame({"Open": close, "High": close + 0.5, "Low": close - 0.5,
                       "Close": close, "Volume": vol}, index=idx)
    monkeypatch.setattr(monitoring, "fetch_kr_history",
                        lambda s, start: {"success": True, "data": df})
    sent = []
    import automation.email_alerts as email_alerts
    monkeypatch.setattr(email_alerts, "send_alerts_email",
                        lambda alerts, **kw: sent.append(alerts)
                        or {"sent": True, "configured": True})
    conn = connect(tmp_path / "alerts.db")
    conn.execute("INSERT INTO watchlist (symbol, name, market, added_at) "
                 "VALUES (?,?,?,?)", ("TEST01", "테스트종목", "KR", "2026-12-11"))
    conn.commit()
    first = monitoring.check_watchlist(conn)
    assert len(first) >= 1 and len(sent) == 1 and len(sent[0]) == len(first)
    second = monitoring.check_watchlist(conn)  # deduped: no new email
    assert second == [] and len(sent) == 1
    conn.close()
