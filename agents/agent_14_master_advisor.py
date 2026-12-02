"""
Agent 14: Master Advisor
Combines ALL specialized agents into ONE transparent verdict (BUY, WAIT, or AVOID)
with an explicit 100-point score breakdown:
  - Trend & Momentum:      25
  - Simulation & Backtest: 20
  - Market Regime:         15
  - News & Events:         15
  - Reward:Risk:           15
  - Liquidity & Costs:     10
Enforces strict honesty rules:
  - BUY only when score >= 70 AND R:R >= 2:1 AND positive EV after fees AND no red flag AND Market Light != RED AND screen passed AND fees <= 10%
  - WAIT when score 45–69, or good setup not in buy zone yet (explains exactly what must happen first)
  - AVOID when score < 45 OR any red flag OR fees too high OR fails compliance/ethics screen
"""

from typing import Any, Dict, List, Optional

from agents.agent_01_market_regime import analyze_market_regime
from agents.agent_02_chart_scanner import analyze_chart
from agents.agent_03_news_monitor import analyze_news
from agents.agent_04_earnings_analyst import analyze_earnings
from agents.agent_05_entry_timer import plan_entry
from agents.agent_06_exit_planner import plan_exit
from agents.agent_07_risk_manager import evaluate_risk
from agents.agent_08_budget_manager import analyze_budget_and_costs
from agents.agent_09_trade_simulator import run_monte_carlo_simulation
from agents.agent_10_backtester import run_historical_backtest
from agents.agent_16_compliance_ethics import run_compliance_and_ethics_screen
from config import DISCLAIMER_TEXT
from database import TradingDatabase


def _score_sim_and_backtest(sim: Dict[str, Any], bt: Dict[str, Any]) -> Dict[str, Any]:
    """Score Simulation (10,000 runs) + Historical Backtest out of 20. Penalize weak evidence (<30 trades)."""
    # Simulation subscore (max 10)
    ev_sim = float(sim["ev_after_fees_per_1r"])
    if ev_sim >= 0.30:
        sim_pts = 10.0
    elif ev_sim >= 0.15:
        sim_pts = 8.0
    elif ev_sim > 0.0:
        sim_pts = 6.0
    elif ev_sim >= -0.10:
        sim_pts = 3.5
    else:
        sim_pts = 1.5

    # Backtest subscore (max 10)
    ev_bt = float(bt["ev_r"])
    if bt["num_trades"] == 0:
        bt_pts = 2.0
    elif ev_bt >= 0.35:
        bt_pts = 10.0
    elif ev_bt >= 0.15:
        bt_pts = 8.0
    elif ev_bt > 0.0:
        bt_pts = 6.0
    elif ev_bt >= -0.10:
        bt_pts = 3.0
    else:
        bt_pts = 1.0

    # Lower score explicitly if fewer than 30 past trades exist ("weak evidence")
    if bt.get("weak_evidence"):
        bt_pts = round(bt_pts * 0.65, 1)

    total_20 = round(min(20.0, sim_pts + bt_pts), 1)
    explanation = (
        f"Sim EV {ev_sim:+.2f}R ({sim_pts:.1f}/10) + Backtest EV {ev_bt:+.2f}R over {bt['num_trades']} trades "
        f"({bt_pts:.1f}/10{' — lowered for <30 trades' if bt.get('weak_evidence') else ''})."
    )
    return {"score_20": total_20, "explanation": explanation}


def run_full_asset_analysis(
    market_data: Dict[str, Any],
    db: TradingDatabase,
    market_regime: Optional[Dict[str, Any]] = None,
    raw_news_override: Optional[List[Dict[str, Any]]] = None,
    offline_mode: bool = False,
) -> Dict[str, Any]:
    """Run all analysis agents for one asset and produce the Master Advisor verdict card."""
    settings = db.get_all_settings()
    account = db.get_account()
    open_trades = db.get_trades(status="OPEN")
    today_pnl = db.get_today_realized_pnl()

    open_cost = sum(float(t["units"]) * float(t["entry_price_inr"]) for t in open_trades)
    equity_inr = float(account["cash_inr"]) + open_cost

    symbol = market_data["symbol"]
    asset_name = market_data["asset_name"]
    asset_type = market_data["asset_type"]
    sector = market_data["sector"]
    industry = market_data["industry"]
    df_inr = market_data["df_inr"]

    # 1) Market Regime
    regime = market_regime if market_regime is not None else analyze_market_regime()

    # 2) Chart Scanner
    chart = analyze_chart(df_inr)

    # 3) News Monitor
    news = analyze_news(symbol, asset_name, asset_type=asset_type, raw_items=raw_news_override)

    # 4) Earnings Analyst
    earnings = analyze_earnings(symbol, asset_type, info=market_data.get("info"), offline_mode=offline_mode)

    # 5) Entry Timer
    entry = plan_entry(chart)

    # 6) Exit Planner
    horizon = int(settings.get("sim_horizon_days", 20))
    exit_plan = plan_exit(chart, entry, horizon_days=horizon)

    # 7) Risk Manager
    risk = evaluate_risk(
        symbol=symbol,
        asset_type=asset_type,
        sector=sector,
        entry_inr=entry["entry_price_inr"],
        stop_inr=exit_plan["stop_loss_inr"],
        target1_inr=exit_plan["target1_inr"],
        atr_pct=chart["atr_pct"],
        account_equity_inr=equity_inr,
        cash_inr=float(account["cash_inr"]),
        open_trades=open_trades,
        today_realized_pnl_inr=today_pnl,
        settings=settings,
    )

    # 8) Budget Manager
    budget = analyze_budget_and_costs(
        asset_type=asset_type,
        df_inr=df_inr,
        position_value_inr=risk["position_value_inr"],
        units=risk["units"],
        entry_inr=entry["entry_price_inr"],
        target1_inr=exit_plan["target1_inr"],
        account_equity_inr=equity_inr,
        cash_inr=float(account["cash_inr"]),
        settings=settings,
    )

    # Fee ratio relative to 1R risked
    eval_risk = max(1.0, risk["actual_max_loss_inr"] if risk["actual_max_loss_inr"] > 0 else risk["max_risk_inr"])
    fee_ratio_1r = min(0.5, budget["total_cost_inr"] / eval_risk)

    # 9) Trade Simulator (10,000 Monte Carlo runs)
    sim = run_monte_carlo_simulation(
        df_inr=df_inr,
        entry_inr=entry["entry_price_inr"],
        stop_inr=exit_plan["stop_loss_inr"],
        target_inr=exit_plan["target1_inr"],
        asset_type=asset_type,
        horizon_days=horizon,
        drift_annual=float(settings.get("sim_drift", 0.0)),
        n_runs=int(settings.get("sim_runs", 10000)),
        fee_ratio_of_1r=fee_ratio_1r,
    )

    # 10) Backtester (3–5 years)
    bt = run_historical_backtest(
        df_inr=df_inr,
        horizon_days=horizon,
        rr_target=exit_plan["reward_risk"],
        risk_per_trade_pct=float(settings.get("risk_per_trade_pct", 2.0)),
    )

    # 16) Compliance & Ethics Screen
    compliance = run_compliance_and_ethics_screen(
        symbol=symbol,
        asset_type=asset_type,
        df_inr=df_inr,
        latest_price_native=market_data["latest_price_native"],
        latest_price_inr=market_data["latest_price_inr"],
        sector=sector,
        industry=industry,
        info=market_data.get("info"),
        penny_filter_enabled=bool(settings.get("penny_filter_enabled", True)),
        ethical_screen_enabled=bool(settings.get("ethical_screen_enabled", False)),
    )

    # Combine 100-point score breakdown
    sim_bt = _score_sim_and_backtest(sim, bt)
    news_score = news["score_15"]
    if earnings.get("event_warning"):
        news_score = max(0.0, round(news_score - 4.0, 1))

    breakdown = {
        "Trend & Momentum (25)": {
            "score": chart["score_25"],
            "max": 25,
            "how": f"Trend is {chart['trend']}, RSI(14)={chart['rsi14']}, MACD hist={chart['macd_hist']:+.3f}, Vol ratio={chart['volume_ratio']}x.",
        },
        "Simulation & Backtest (20)": {
            "score": sim_bt["score_20"],
            "max": 20,
            "how": sim_bt["explanation"],
        },
        "Market Regime (15)": {
            "score": regime["score_15"],
            "max": 15,
            "how": f"Market Light is {regime['light']}: {regime['summary']}",
        },
        "News & Events (15)": {
            "score": news_score,
            "max": 15,
            "how": (
                f"Avg sentiment {news['avg_sentiment']:+.2f} across {len(news['stories'])} stories"
                + (" (red flag detected!)" if news["red_flag"] else "")
                + (" (-4 pts for earnings within 7 days)" if earnings.get("event_warning") else "")
            ),
        },
        "Reward:Risk (15)": {
            "score": risk["rr_score_15"],
            "max": 15,
            "how": f"Target 1 Reward:Risk is {exit_plan['reward_risk']:.2f}:1 (min required 2.0:1).",
        },
        "Liquidity & Costs (10)": {
            "score": budget["score_10"],
            "max": 10,
            "how": f"Liquidity: {budget['liquidity_label']}; round-trip costs are {budget['cost_pct_of_profit']:.1f}% of expected profit.",
        },
    }

    total_score = round(sum(v["score"] for v in breakdown.values()), 1)

    # Honest blended estimated win chance (always labelled as an estimate)
    if bt["num_trades"] >= 10:
        est_win_pct = round(0.6 * sim["target_hit_pct"] + 0.4 * bt["win_rate_pct"], 1)
    else:
        est_win_pct = round(sim["target_hit_pct"], 1)

    # Combined Expected Value after fees (positive EV check)
    blended_ev = round(
        (0.6 * sim["ev_after_fees_per_1r"] + 0.4 * bt["ev_r"]) if bt["num_trades"] >= 10 else sim["ev_after_fees_per_1r"],
        3,
    )

    # Determine Verdict (BUY / WAIT / AVOID) strictly per Section 5 rules
    avoid_reasons: List[str] = []
    if news["red_flag"]:
        avoid_reasons.append(f"Red-flag news detected: {'; '.join(news['red_flag_reasons'][:2])}")
    if not compliance["passed"]:
        avoid_reasons.append(f"Failed safety/ethics screen: {'; '.join(compliance['failures'][:2])}")
    if budget["fees_too_high"]:
        avoid_reasons.append(
            f"Costs ({budget['cost_pct_of_profit']:.1f}% of expected profit) exceed the 10% limit."
        )
    if total_score < 45.0:
        avoid_reasons.append(f"Overall setup score ({total_score:.1f}/100) is below 45.")

    wait_condition = ""
    if avoid_reasons:
        verdict = "AVOID"
    elif (
        total_score >= 70.0
        and exit_plan["reward_risk"] >= float(settings.get("min_reward_risk", 2.0))
        and blended_ev > 0.0
        and not news["red_flag"]
        and regime["light"] != "RED"
        and entry["in_buy_zone"]
        and not earnings.get("event_warning")
    ):
        verdict = "BUY"
    else:
        verdict = "WAIT"
        wait_parts = []
        if regime["light"] == "RED":
            wait_parts.append("Market Light must turn from RED to AMBER or GREEN")
        if not entry["in_buy_zone"]:
            wait_parts.append(entry["trigger_note"])
        if blended_ev <= 0.0:
            wait_parts.append(
                f"Expected value after fees ({blended_ev:+.2f}R) must turn positive (better entry or lower volatility)"
            )
        if earnings.get("event_warning"):
            wait_parts.append("Wait until after upcoming earnings release")
        if total_score < 70.0:
            wait_parts.append(f"Score ({total_score:.1f}/100) needs to reach 70+ with stronger trend/momentum")
        wait_condition = " • ".join(wait_parts) if wait_parts else "Wait for a cleaner entry inside the buy zone."

    # Build exactly 3 reasons FOR and 3 reasons AGAINST (transparent, never hidden)
    reasons_for: List[str] = []
    reasons_for.extend(chart["notes_pos"])
    if exit_plan["reward_risk"] >= 2.0:
        reasons_for.append(f"Favourable Reward:Risk of {exit_plan['reward_risk']:.2f}:1 (Target 1 vs Stop-Loss).")
    if regime["light"] == "GREEN":
        reasons_for.append("Broader Market Light is GREEN (supportive market backdrop).")
    if sim["ev_after_fees_per_1r"] > 0:
        reasons_for.append(f"Positive simulated expected value (+{sim['ev_after_fees_per_1r']:.2f}R after fees).")
    if bt["num_trades"] >= 30 and bt["ev_r"] > 0:
        reasons_for.append(f"Historical backtest profitable ({bt['ev_r']:+.2f}R over {bt['num_trades']} trades).")
    if not budget["fees_too_high"]:
        reasons_for.append(f"Costs are manageable ({budget['cost_pct_of_profit']:.1f}% of expected profit).")
    while len(reasons_for) < 3:
        reasons_for.append(f"Liquidity is {budget['liquidity_label']} with clear ATR-based risk levels.")
    reasons_for = reasons_for[:3]

    reasons_against: List[str] = []
    reasons_against.extend(avoid_reasons)
    reasons_against.extend(chart["notes_neg"])
    if regime["light"] != "GREEN":
        reasons_against.append(f"Market Light is {regime['light']}: {regime['summary']}")
    if earnings.get("event_warning"):
        reasons_against.append(earnings["warning_text"])
    if bt.get("weak_evidence"):
        reasons_against.append(bt["evidence_note"])
    if risk["share_too_expensive"]:
        reasons_against.append(risk["warnings"][0])
    if blended_ev <= 0:
        reasons_against.append(f"Estimated expected value after fees is not positive ({blended_ev:+.2f}R).")
    if not entry["in_buy_zone"]:
        reasons_against.append(entry["trigger_note"])
    while len(reasons_against) < 3:
        reasons_against.append(
            f"Simulated stop-loss hit chance is {sim['stop_hit_pct']:.1f}% (estimate); losses are always possible."
        )
    reasons_against = reasons_against[:3]

    trade_plan = {
        "entry_price_inr": entry["entry_price_inr"],
        "buy_zone_low": entry["buy_zone_low"],
        "buy_zone_high": entry["buy_zone_high"],
        "do_not_chase_limit": entry["do_not_chase_limit"],
        "stop_loss_inr": exit_plan["stop_loss_inr"],
        "target1_inr": exit_plan["target1_inr"],
        "target2_inr": exit_plan["target2_inr"],
        "reward_risk": exit_plan["reward_risk"],
        "units": risk["units"],
        "position_value_inr": risk["position_value_inr"],
        "max_loss_inr": risk["actual_max_loss_inr"],
        "risk_level": risk["risk_level"],
        "trailing_stop_rule": exit_plan["trailing_stop_rule"],
        "time_stop_rule": exit_plan["time_stop_rule"],
        "time_stop_days": exit_plan["time_stop_days"],
    }

    return {
        "symbol": symbol,
        "asset_name": asset_name,
        "asset_type": asset_type,
        "sector": sector,
        "native_currency": market_data["native_currency"],
        "fx_rate": market_data["fx_rate"],
        "fx_source": market_data["fx_source"],
        "latest_price_native": market_data["latest_price_native"],
        "latest_price_inr": market_data["latest_price_inr"],
        "data_source": market_data["data_source"],
        "verdict": verdict,
        "score": total_score,
        "score_breakdown": breakdown,
        "estimated_win_chance_pct": est_win_pct,
        "blended_ev_after_fees": blended_ev,
        "reasons_for": reasons_for,
        "reasons_against": reasons_against,
        "wait_condition": wait_condition,
        "avoid_reason": "; ".join(avoid_reasons),
        "no_trade_today": verdict != "BUY",
        "trade_plan": trade_plan,
        "market_regime": regime,
        "chart": chart,
        "news": news,
        "earnings": earnings,
        "entry": entry,
        "exit": exit_plan,
        "risk": risk,
        "budget": budget,
        "simulation": sim,
        "backtest": bt,
        "compliance": compliance,
        "disclaimer": DISCLAIMER_TEXT,
    }
