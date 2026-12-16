import json
import pytest
from trading.broker import PaperBroker, Order, TradingHalted, KisLiveBroker, NotConnected
from automation.health import health_report, should_alert
from app.auth import password_ok
import hashlib
def test_paper_roundtrip(tmp_path):
    b=PaperBroker(tmp_path/"p.json",initial_cash=10_000_000)
    b.place_order(Order("005930","BUY",10,70000,"sig1"))
    with pytest.raises(TradingHalted): b.place_order(Order("005930","BUY",1,70000,"sig1"))
    b.place_order(Order("005930","SELL",10,77000,"sig2"))
    s=b.summary(); assert s["realised_pnl"]>60000 and s["positions"]=={}
    assert PaperBroker(tmp_path/"p.json").summary()["fills"]==2
def test_risk_and_kill(tmp_path):
    b=PaperBroker(tmp_path/"p.json",initial_cash=100000)
    with pytest.raises(TradingHalted): b.place_order(Order("X","BUY",100,1000))
    (tmp_path/"TRADING_HALT").write_text("x")
    with pytest.raises(TradingHalted): b.place_order(Order("X","BUY",1,100))
def test_kis_stub_never_orders():
    with pytest.raises(NotConnected): KisLiveBroker().place_order(Order("X","BUY",1,1))
def test_health_and_auth(tmp_path):
    r=health_report(tmp_path); assert "disk_used_pct" in r
    assert should_alert(tmp_path/"s.json","k") and not should_alert(tmp_path/"s.json","k")
    h=hashlib.sha256(b"pw").hexdigest(); assert password_ok("pw",h) and not password_ok("no",h)
