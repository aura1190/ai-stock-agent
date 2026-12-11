"""CLI entry point for the AI Stock Investment Agent.

Usage:
    python -m app.main collect            # collect market data + news (Phase A)
    python -m app.main ask "질문"         # AI Q&A over collected data
    python -m app.main report             # generate daily report (Phase B)
    python -m app.main screen             # screening + signals (Phase C)
    python -m app.main backtest SYMBOL    # backtest a symbol (Phase C)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.analyst import Analyst  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="AI Stock Investment Agent")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("collect", help="Collect market data and news into SQLite")
    ask = sub.add_parser("ask", help="Ask the analyst a question")
    ask.add_argument("question", help="Question in Korean, e.g. '오늘 미국 증시 상황 분석해줘'")
    sub.add_parser("report", help="Generate the daily report")
    sub.add_parser("screen", help="Run screening and signals")
    bt = sub.add_parser("backtest", help="Backtest a symbol")
    bt.add_argument("symbol", help="e.g. AAPL or 005930")
    sub.add_parser("monitor", help="Check watchlist and record alerts")
    sub.add_parser("multiagent", help="Run the 7-agent integrated report")
    args = parser.parse_args()

    if args.cmd == "collect":
        from scripts.collect_phase_a import main as collect_main
        snap = collect_main()
        print(f"collection done, failures={snap['failures_count']}")
        return 0
    if args.cmd == "ask":
        ans = Analyst().answer(args.question)
        print(ans["answer"])
        print("\n[근거]")
        for e in ans["evidence"]:
            print(" -", e)
        print("\n" + ans["disclaimer"])
        return 0
    if args.cmd == "report":
        from reports.generator import generate_daily_report
        path = generate_daily_report()
        print(f"report written: {path}")
        return 0
    if args.cmd == "screen":
        from agents.screening import run_screening
        result = run_screening()
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.cmd == "backtest":
        from analysis.backtest import run_backtest
        result = run_backtest(args.symbol)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.cmd == "monitor":
        from agents.monitoring import check_watchlist
        alerts = check_watchlist()
        print(json.dumps(alerts, ensure_ascii=False, indent=2, default=str))
        return 0
    if args.cmd == "multiagent":
        from agents.multi_agent import run_multi_agent_report
        result = run_multi_agent_report()
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
