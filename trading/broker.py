"""Order execution separated from strategy code.

PaperBroker is a persistent internal virtual account (fees/tax/slippage,
realised/unrealised P&L, duplicate-signal and risk guards). KIS brokers are
explicit stubs: they never place orders until credentials + implementation
are added later. Default mode is always paper; live requires
TRADING_MODE=live AND ALLOW_LIVE_TRADING=1, and still raises NotConnected.
"""
from __future__ import annotations
import json, os, uuid
from dataclasses import dataclass, asdict
from datetime import datetime, timezone, date
from pathlib import Path

@dataclass
class RiskLimits:
    max_position_pct: float = 20.0
    max_daily_orders: int = 10
    max_daily_amount: float = 5_000_000.0
    max_daily_loss_pct: float = 3.0

@dataclass
class Order:
    symbol: str; side: str; quantity: float; price: float; signal_id: str = ""

class TradingHalted(RuntimeError): pass
class NotConnected(RuntimeError): pass

class PaperBroker:
    def __init__(self, state_path, initial_cash=10_000_000.0, fee_pct=0.00015,
                 tax_pct=0.002, slippage_pct=0.0005, limits=None, kill_switch=None):
        self.path=Path(state_path); self.fee_pct=fee_pct; self.tax_pct=tax_pct
        self.slippage_pct=slippage_pct; self.limits=limits or RiskLimits()
        self.kill_switch=Path(kill_switch) if kill_switch else self.path.parent/"TRADING_HALT"
        if self.path.exists(): self.state=json.loads(self.path.read_text())
        else:
            self.state={"cash":initial_cash,"initial_cash":initial_cash,"positions":{},"fills":[],"realised_pnl":0.0,"seen_signals":[]}
            self._save()
    def _save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        tmp=self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self.state,ensure_ascii=False,indent=2)); tmp.replace(self.path)
    def equity(self, prices=None):
        prices=prices or {}
        return self.state["cash"]+sum(p["quantity"]*prices.get(s,p["avg_price"]) for s,p in self.state["positions"].items())
    def summary(self, prices=None):
        eq=self.equity(prices); init=self.state["initial_cash"]
        return {"cash":round(self.state["cash"],2),"equity":round(eq,2),
          "return_pct":round((eq/init-1)*100,3) if init else 0,
          "realised_pnl":round(self.state["realised_pnl"],2),
          "positions":self.state["positions"],"fills":len(self.state["fills"])}
    def place_order(self, order: Order):
        if self.kill_switch.exists(): raise TradingHalted("kill switch file present")
        if order.side not in ("BUY","SELL") or order.quantity<=0 or order.price<=0: raise ValueError("invalid order")
        if order.signal_id and order.signal_id in self.state["seen_signals"]: raise TradingHalted("duplicate signal")
        today=date.today().isoformat(); todays=[f for f in self.state["fills"] if f["date"]==today]
        amount=order.quantity*order.price
        if len(todays)>=self.limits.max_daily_orders: raise TradingHalted("daily order limit")
        if sum(f["amount"] for f in todays)+amount>self.limits.max_daily_amount: raise TradingHalted("daily amount limit")
        eq=self.equity({order.symbol:order.price})
        if eq and amount/eq*100>self.limits.max_position_pct and order.side=="BUY": raise TradingHalted("position size limit")
        # daily loss guard based on realised pnl vs initial
        if self.state["realised_pnl"] < -self.state["initial_cash"]*self.limits.max_daily_loss_pct/100: raise TradingHalted("daily loss limit")
        px=order.price*(1+self.slippage_pct if order.side=="BUY" else 1-self.slippage_pct)
        fee=amount*self.fee_pct; tax=amount*self.tax_pct if order.side=="SELL" else 0.0
        pos=self.state["positions"].get(order.symbol,{"quantity":0.0,"avg_price":0.0})
        if order.side=="BUY":
            cost=order.quantity*px+fee
            if cost>self.state["cash"]: raise TradingHalted("insufficient cash")
            newq=pos["quantity"]+order.quantity
            pos={"quantity":newq,"avg_price":(pos["quantity"]*pos["avg_price"]+order.quantity*px)/newq}
            self.state["cash"]-=cost
        else:
            if order.quantity>pos["quantity"]: raise TradingHalted("insufficient position")
            proceeds=order.quantity*px-fee-tax
            self.state["realised_pnl"]+=(px-pos["avg_price"])*order.quantity-fee-tax
            self.state["cash"]+=proceeds; pos["quantity"]-=order.quantity
            if pos["quantity"]<=1e-9: pos=None
        if pos: self.state["positions"][order.symbol]=pos
        else: self.state["positions"].pop(order.symbol,None)
        fill={"id":uuid.uuid4().hex[:12],"date":today,"ts":datetime.now(timezone.utc).isoformat(),**asdict(order),"fill_price":round(px,4),"amount":round(amount,2),"fee":round(fee,2),"tax":round(tax,2)}
        self.state["fills"].append(fill)
        if order.signal_id: self.state["seen_signals"].append(order.signal_id)
        self._save(); return fill

class _KisStub:
    mode="kis-paper"
    def place_order(self, order): raise NotConnected(f"{self.mode} not connected: API keys/implementation pending; no order placed")
    def summary(self, prices=None): return {"connected":False,"mode":self.mode}
class KisPaperBroker(_KisStub): mode="kis-paper"
class KisLiveBroker(_KisStub): mode="kis-live"

def get_broker(state_path):
    mode=os.environ.get("TRADING_MODE","paper").strip().lower()
    if mode=="paper": return PaperBroker(state_path)
    if mode=="kis-paper": return KisPaperBroker()
    if mode=="live":
        if os.environ.get("ALLOW_LIVE_TRADING")!="1": raise TradingHalted("live requires ALLOW_LIVE_TRADING=1")
        return KisLiveBroker()
    raise ValueError(f"unknown TRADING_MODE {mode}")
