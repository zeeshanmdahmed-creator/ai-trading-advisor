"""
Agent 8: Budget Manager
Manages Rs. 1,000 starter capital, enforces 30% cash reserve, estimates realistic
brokerage, taxes (STT/stamp/GST or crypto TDS/spread), and slippage in Rs.
Skips any trade where total round-trip costs exceed 10% of expected profit.
Outputs Liquidity & Costs score (0–10).
"""

from typing import Any, Dict

import pandas as pd


def analyze_budget_and_costs(
    asset_type: str,
    df_inr: pd.DataFrame,
    position_value_inr: float,
    units: float,
    entry_inr: float,
    target1_inr: float,
    account_equity_inr: float,
    cash_inr: float,
    settings: Dict[str, Any],
) -> Dict[str, Any]:
    """Calculate trading costs, liquidity, cash reserve compliance, and 0–10 score."""
    reserve_pct = float(settings.get("cash_reserve_pct", 30.0))
    max_cost_pct = float(settings.get("max_cost_pct_of_profit", 10.0))
    min_reserve_inr = round(account_equity_inr * (reserve_pct / 100.0), 2)
    cash_after_trade = round(cash_inr - position_value_inr, 2)
    reserve_ok = cash_after_trade >= min_reserve_inr - 0.01

    # Estimate round-trip brokerage, taxes, spread, and slippage realistically
    if position_value_inr <= 0:
        # Use a reference Rs. 500 trade to evaluate cost viability even if units == 0
        eval_val = min(500.0, account_equity_inr * 0.5)
        eval_units = eval_val / max(entry_inr, 1e-6)
    else:
        eval_val = position_value_inr
        eval_units = units

    if asset_type == "in_stock":
        # Typical Indian discount broker delivery: Rs. 0 brokerage + ~0.22% STT/exchange/GST + 0.10% spread/slippage
        brokerage_inr = 0.0
        taxes_inr = eval_val * 0.0022
        spread_slippage_inr = eval_val * 0.0010
        cost_note = "Indian equity delivery estimate (Rs. 0 discount brokerage + ~0.22% STT/taxes + 0.10% spread/slippage)."
    elif asset_type == "us_stock":
        # Fractional US stock via Indian LRS/US broker: ~0.25% FX/platform fee + 0.10% spread/slippage
        brokerage_inr = eval_val * 0.0025
        taxes_inr = eval_val * 0.0005
        spread_slippage_inr = eval_val * 0.0010
        cost_note = "US stock fractional estimate (~0.25% FX/commission + 0.05% regulatory + 0.10% spread/slippage)."
    elif asset_type == "etf":
        # ETFs trade like shares; use a simple blended estimate.
        brokerage_inr = eval_val * 0.0010
        taxes_inr = eval_val * 0.0010
        spread_slippage_inr = eval_val * 0.0010
        cost_note = "ETF estimate (~0.10% brokerage/platform + ~0.10% taxes + 0.10% spread/slippage)."
    elif asset_type in ("commodity", "forex"):
        # Paper-trading cost estimate for commodity futures / forex pairs:
        # tight spreads, small platform fee. (Live trading needs a licensed
        # broker and is NOT part of this educational paper tool.)
        brokerage_inr = eval_val * 0.0010
        taxes_inr = 0.0
        spread_slippage_inr = eval_val * 0.0005
        cost_note = "Commodity/Forex paper estimate (~0.10% platform fee + 0.05% spread/slippage)."
    else:
        # Crypto in India: ~0.40% round-trip exchange fee + 1% TDS note (tracked separately) + 0.25% spread/slippage
        brokerage_inr = eval_val * 0.0040
        taxes_inr = eval_val * 0.0010
        spread_slippage_inr = eval_val * 0.0025
        cost_note = "Crypto estimate (~0.40% exchange fee + 0.25% spread/slippage; note India 1% TDS & 30% VDA tax on live profits)."

    total_cost_inr = round(brokerage_inr + taxes_inr + spread_slippage_inr, 2)
    gross_expected_profit_inr = max(0.0, round(eval_units * max(0.0, target1_inr - entry_inr), 2))
    cost_pct_of_profit = round((total_cost_inr / max(gross_expected_profit_inr, 0.01)) * 100.0, 2)
    fees_too_high = cost_pct_of_profit > max_cost_pct

    # Liquidity check: 20-day average daily rupee turnover
    avg_vol = float(df_inr["Volume"].tail(20).mean()) if "Volume" in df_inr.columns else 0.0
    avg_turnover_inr = avg_vol * entry_inr

    if avg_turnover_inr >= 50_000_000:  # >= Rs. 5 Crore/day
        liquidity_label = "High"
        liq_score = 5.0
    elif avg_turnover_inr >= 5_000_000:  # >= Rs. 50 Lakh/day
        liquidity_label = "Good"
        liq_score = 4.0
    elif avg_turnover_inr >= 500_000:
        liquidity_label = "Moderate"
        liq_score = 2.5
    else:
        liquidity_label = "Low"
        liq_score = 1.0

    # Cost component of 10-point score
    if cost_pct_of_profit <= 3.0:
        cost_score = 5.0
    elif cost_pct_of_profit <= 6.0:
        cost_score = 4.0
    elif cost_pct_of_profit <= max_cost_pct:
        cost_score = 2.5
    else:
        cost_score = 0.5

    score_10 = round(min(10.0, liq_score + cost_score), 1)
    min_viable_trade_inr = round(max(100.0, total_cost_inr * 25.0), 2)

    return {
        "brokerage_inr": round(brokerage_inr, 2),
        "taxes_inr": round(taxes_inr, 2),
        "spread_slippage_inr": round(spread_slippage_inr, 2),
        "total_cost_inr": total_cost_inr,
        "gross_profit_at_t1_inr": gross_expected_profit_inr,
        "cost_pct_of_profit": cost_pct_of_profit,
        "fees_too_high": fees_too_high,
        "min_reserve_inr": min_reserve_inr,
        "cash_after_trade_inr": cash_after_trade,
        "reserve_ok": reserve_ok,
        "min_viable_trade_inr": min_viable_trade_inr,
        "liquidity_label": liquidity_label,
        "avg_daily_turnover_inr": round(avg_turnover_inr, 0),
        "score_10": score_10,
        "cost_note": cost_note,
    }
