"""
tests/test_acceptance.py — Automated end-to-end acceptance test suite for AI Trading Advisor.
Verifies all 16 agents, strict risk-rule enforcement, invalid-input rejection,
SQLite paper-trading workflow, and runs full analysis on:
  NVDA, INTC, MSFT, TSLA, BTC-USD, and RELIANCE.NS.

Usage:
  python3 tests/test_acceptance.py          # Offline deterministic fixture test (no internet needed)
  python3 tests/test_acceptance.py --live   # Live internet test using yfinance + RSS
"""

import os
import sys
import tempfile

import numpy as np
import pandas as pd

# Ensure project root is on sys.path
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from agents.agent_01_market_regime import analyze_market_regime
from agents.agent_02_chart_scanner import rank_watchlist_setups
from agents.agent_07_risk_manager import evaluate_risk, validate_trade_levels
from agents.agent_11_price_alerts import check_price_alerts
from agents.agent_12_portfolio_tracker import get_portfolio_summary
from agents.agent_13_order_executor import check_and_execute_exits, place_paper_buy_order
from agents.agent_14_master_advisor import run_full_asset_analysis
from agents.agent_15_journal_coach import generate_weekly_coach_report
from agents.agent_16_compliance_ethics import run_compliance_and_ethics_screen
from ai_explainer import generate_ai_explanation
from database import TradingDatabase


def _make_synthetic_ohlcv(start_price: float, drift_daily: float, vol_daily: float, days: int = 800, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(end="2026-12-01", periods=days)
    rets = rng.normal(drift_daily, vol_daily, size=days)
    closes = start_price * np.exp(np.cumsum(rets))
    highs = closes * (1.0 + np.abs(rng.normal(0.008, 0.004, size=days)))
    lows = closes * (1.0 - np.abs(rng.normal(0.008, 0.004, size=days)))
    opens = np.roll(closes, 1)
    opens[0] = closes[0]
    vols = rng.integers(800_000, 6_000_000, size=days).astype(float)
    return pd.DataFrame({"Open": opens, "High": highs, "Low": lows, "Close": closes, "Volume": vols}, index=dates)


def _build_offline_fixture(symbol: str, name: str, asset_type: str, sector: str, start_native: float, fx: float, drift: float, vol: float, seed: int):
    df_nat = _make_synthetic_ohlcv(start_native, drift, vol, days=900, seed=seed)
    df_inr = df_nat.copy()
    for c in ["Open", "High", "Low", "Close"]:
        df_inr[c] = df_inr[c] * fx
    return {
        "symbol": symbol,
        "asset_name": name,
        "asset_type": asset_type,
        "sector": sector,
        "industry": sector,
        "native_currency": "INR" if asset_type == "in_stock" else "USD",
        "fx_rate": fx,
        "fx_source": "Offline Test FX",
        "latest_price_native": round(float(df_nat["Close"].iloc[-1]), 2),
        "latest_price_inr": round(float(df_inr["Close"].iloc[-1]), 2),
        "df_native": df_nat,
        "df_inr": df_inr,
        "info": {"dividendYield": 0.005, "trailingEps": 2.95, "marketCap": 1_000_000_000_000, "totalDebt": 10_000_000_000},
        "data_source": "Offline Deterministic Fixture",
    }


def run_tests(live: bool = False) -> None:
    tmp_dir = tempfile.mkdtemp(prefix="ai_trader_test_")
    db = TradingDatabase(db_path=os.path.join(tmp_dir, "test.db"))

    # 1) Test Market Regime (Agent 1)
    if live:
        regime = analyze_market_regime()
    else:
        custom_bench = {
            "^NSEI": _make_synthetic_ohlcv(23000, 0.0005, 0.008, 150, seed=10)["Close"],
            "^BSESN": _make_synthetic_ohlcv(76000, 0.0005, 0.008, 150, seed=11)["Close"],
            "^GSPC": _make_synthetic_ohlcv(5600, 0.0006, 0.009, 150, seed=12)["Close"],
            "^IXIC": _make_synthetic_ohlcv(18000, 0.0007, 0.011, 150, seed=13)["Close"],
            "^INDIAVIX": pd.Series(np.linspace(14.0, 13.5, 60)),
            "^VIX": pd.Series(np.linspace(15.0, 14.2, 60)),
            "INR=X": pd.Series(np.linspace(84.0, 84.3, 60)),
            "BTC-USD": _make_synthetic_ohlcv(80000, 0.001, 0.025, 150, seed=14)["Close"],
        }
        regime = analyze_market_regime(custom_series=custom_bench)
    assert regime["light"] in ("GREEN", "AMBER", "RED"), "Invalid Market Light"
    print(f"[PASS] Agent 1 Market Regime -> {regime['light']} ({regime['score_15']}/15)")

    # 2) Test all 6 acceptance assets: NVDA, INTC, MSFT, TSLA, BTC-USD, RELIANCE.NS
    assets = [
        ("NVDA", "Nvidia", "us_stock", "Semiconductors", 95.0, 84.5, 0.0011, 0.022, 101),
        ("INTC", "Intel", "us_stock", "Semiconductors", 32.0, 84.5, -0.0004, 0.024, 102),
        ("MSFT", "Microsoft", "us_stock", "Software", 390.0, 84.5, 0.0006, 0.014, 103),
        ("TSLA", "Tesla", "us_stock", "Auto & EV", 220.0, 84.5, 0.0008, 0.032, 104),
        ("BTC-USD", "Bitcoin", "crypto", "Crypto", 62000.0, 84.5, 0.0010, 0.028, 105),
        ("RELIANCE.NS", "Reliance Industries", "in_stock", "Energy", 1250.0, 1.0, 0.0004, 0.015, 106),
    ]

    sample_news = [
        {
            "title": "Company reports strong quarterly data center demand and partnership growth",
            "link": "https://example.com/news/1",
            "summary_raw": "Quarterly revenue beat analyst expectations on strong AI demand.",
            "source": "Market Wire",
            "published_at": "2026-12-01T10:00:00+00:00",
        }
    ]

    scan_rows = []
    nvda_analysis = None
    for sym, name, atype, sec, p0, fx, dr, vol, seed in assets:
        if live:
            from data_sources import fetch_market_data
            mkt = fetch_market_data(sym)
            ana = run_full_asset_analysis(mkt, db, market_regime=regime, offline_mode=False)
        else:
            mkt = _build_offline_fixture(sym, name, atype, sec, p0, fx, dr, vol, seed)
            ana = run_full_asset_analysis(mkt, db, market_regime=regime, raw_news_override=sample_news, offline_mode=True)

        assert ana["verdict"] in ("BUY", "WAIT", "AVOID")
        assert 0.0 <= ana["score"] <= 100.0
        assert len(ana["reasons_for"]) == 3
        assert len(ana["reasons_against"]) == 3
        assert ana["trade_plan"]["stop_loss_inr"] < ana["trade_plan"]["entry_price_inr"] < ana["trade_plan"]["target1_inr"]
        assert ana["simulation"]["n_runs"] == 10000
        assert "Educational tool" in ana["disclaimer"]

        # Verify plain-English explainer works without API key
        expl = generate_ai_explanation(ana, provider="none")
        assert len(expl) > 50

        if sym == "NVDA":
            nvda_analysis = ana
        scan_rows.append({"symbol": sym, "verdict": ana["verdict"], "score": ana["score"]})
        print(
            f"[PASS] {sym:12s} | Price Rs. {ana['latest_price_inr']:10,.2f} | "
            f"Verdict: {ana['verdict']:5s} | Score: {ana['score']:5.1f}/100 | "
            f"EstWin: {ana['estimated_win_chance_pct']:4.1f}% | R:R {ana['trade_plan']['reward_risk']:.2f}:1"
        )

    ranked = rank_watchlist_setups(scan_rows)
    assert len(ranked) == 6

    # 3) Test Red-Flag News -> MUST force AVOID
    red_news = [
        {
            "title": "Regulator opens fraud investigation and trading halt on company",
            "link": "https://example.com/redflag",
            "summary_raw": "Trading halted amid accounting fraud investigation.",
            "source": "Exchange Filing",
            "published_at": "2026-12-01T12:00:00+00:00",
        }
    ]
    nvda_mkt = _build_offline_fixture("NVDA", "Nvidia", "us_stock", "Semiconductors", 95.0, 84.5, 0.0011, 0.022, 101)
    red_ana = run_full_asset_analysis(nvda_mkt, db, market_regime=regime, raw_news_override=red_news, offline_mode=True)
    assert red_ana["news"]["red_flag"] is True
    assert red_ana["verdict"] == "AVOID", "Red flag MUST force AVOID!"
    print("[PASS] Agent 3 Red-Flag Detector forced AVOID correctly")

    # 4) Test Risk Manager hard blocks: bad stop > entry, leverage blocked, daily loss lock
    bad_levels = validate_trade_levels(entry_inr=100.0, stop_inr=110.0, target_inr=120.0)
    assert bad_levels["valid"] is False
    lev_check = evaluate_risk(
        "NVDA", "us_stock", "Semiconductors", 1000.0, 950.0, 1150.0, 2.0,
        1000.0, 1000.0, [], 0.0, db.get_all_settings(), order_type="FUTURES"
    )
    assert lev_check["allowed"] is False
    lock_check = evaluate_risk(
        "NVDA", "us_stock", "Semiconductors", 1000.0, 950.0, 1150.0, 2.0,
        1000.0, 1000.0, [], -55.0, db.get_all_settings(), order_type="SPOT"
    )
    assert lock_check["daily_locked"] is True and lock_check["allowed"] is False
    print("[PASS] Agent 7 Risk Manager enforced invalid levels, no-leverage, and 5% daily loss lock")

    # 5) Test Compliance & Shariah Screen (Agent 16)
    shariah_fail = run_compliance_and_ethics_screen(
        "HDFCBANK.NS", "in_stock", nvda_mkt["df_inr"], 1600.0, 1600.0,
        "Financial Services", "Banks - Regional", {}, penny_filter_enabled=True, ethical_screen_enabled=True
    )
    assert shariah_fail["passed"] is False
    print("[PASS] Agent 16 Compliance & Shariah Screen excluded conventional bank")

    # 6) Test Paper Order Execution + Alerts + Portfolio + Journal Coach (Agents 11, 12, 13, 15)
    plan = nvda_analysis["trade_plan"]
    order = place_paper_buy_order(
        db=db,
        symbol="NVDA",
        asset_name="Nvidia",
        asset_type="us_stock",
        sector="Semiconductors",
        entry_inr=plan["entry_price_inr"],
        stop_inr=plan["stop_loss_inr"],
        target1_inr=plan["target1_inr"],
        target2_inr=plan["target2_inr"],
        atr_pct=nvda_analysis["chart"]["atr_pct"],
        fees_inr=nvda_analysis["budget"]["total_cost_inr"],
        estimated_win_pct=nvda_analysis["estimated_win_chance_pct"],
        verdict_score=nvda_analysis["score"],
        market_light=regime["light"],
        entry_reason="Acceptance test paper buy following trend & positive EV",
    )
    assert order["success"] is True, f"Paper buy failed: {order}"

    # Price alert trigger test
    db.add_alert("NVDA", "PRICE", target_price_inr=plan["target1_inr"], condition="ABOVE", note="T1 reached")
    hits = check_price_alerts(db, {"NVDA": plan["target1_inr"] + 10.0})
    assert len(hits) == 1

    # Auto-close on Target 1 hit
    exits = check_and_execute_exits(db, {"NVDA": plan["target1_inr"] + 10.0})
    assert len(exits) == 1 and exits[0]["event"] == "TARGET1_HIT"

    port = get_portfolio_summary(db, {})
    assert port["closed_count"] == 1 and port["realized_pnl_inr"] > 0

    coach = generate_weekly_coach_report(db)
    assert coach["rule_follow_score"] == 100
    print(f"[PASS] Agents 11/12/13/15 Paper Trade -> Target 1 Hit -> P&L Rs. {port['realized_pnl_inr']:+.2f} | Coach Score {coach['rule_follow_score']}/100")
    print("\nALL ACCEPTANCE TESTS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    run_tests(live="--live" in sys.argv)
