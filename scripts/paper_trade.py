"""CLI: status | buy SYMBOL QTY PRICE [signal] | sell ... (paper only by default)"""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config.settings import DATA_DIR
from trading.broker import Order,get_broker
if __name__=="__main__":
    b=get_broker(DATA_DIR/"paper_portfolio.json"); a=sys.argv[1:]
    if not a or a[0]=="status": print(json.dumps(b.summary(),ensure_ascii=False,indent=2))
    elif a[0] in ("buy","sell") and len(a)>=4:
        print(b.place_order(Order(a[1],a[0].upper(),float(a[2]),float(a[3]),a[4] if len(a)>4 else "")))
    else: print(__doc__); raise SystemExit(2)
