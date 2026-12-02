"""
Agent 6: Exit Planner
Plans stop-loss (ATR or support-based, strictly below entry), Target 1 (at least 2R),
Target 2 (3R), trailing-stop rule, time stop (default 20 days), and news-based exit rule.
"""

from typing import Any, Dict


def plan_exit(chart: Dict[str, Any], entry: Dict[str, Any], horizon_days: int = 20) -> Dict[str, Any]:
    """Build complete exit rules BEFORE entering a trade."""
    entry_price = float(entry["entry_price_inr"])
    atr = float(chart["atr14"])
    support_20 = float(chart["support_20"])

    # Candidate stops: ATR-based (1.5x ATR) and 20-day support with small buffer
    atr_stop = entry_price - (1.5 * atr)
    support_stop = support_20 - (0.25 * atr)

    # Pick the tighter sensible stop that still sits at least 1.0x ATR below entry
    if support_stop < entry_price - (0.8 * atr) and support_stop > entry_price - (3.0 * atr):
        stop_loss = support_stop
        stop_method = "20-day Support minus 0.25x ATR buffer"
    else:
        stop_loss = atr_stop
        stop_method = "1.5x ATR(14) volatility stop"

    # Guard: stop must ALWAYS be strictly positive and below entry
    if stop_loss >= entry_price or stop_loss <= 0:
        stop_loss = entry_price * 0.96
        stop_method = "Fallback 4% protective stop"

    stop_loss = round(stop_loss, 2)
    risk_per_unit = max(0.01, round(entry_price - stop_loss, 2))

    # Targets: minimum 2:1 for Target 1 and 3:1 for Target 2
    target1 = round(entry_price + 2.2 * risk_per_unit, 2)
    target2 = round(entry_price + 3.5 * risk_per_unit, 2)
    reward_risk_t1 = round((target1 - entry_price) / risk_per_unit, 2)
    reward_risk_t2 = round((target2 - entry_price) / risk_per_unit, 2)

    breakeven_trigger = round(entry_price + risk_per_unit, 2)
    trailing_rule = (
        f"Move Stop-Loss to breakeven (Rs. {entry_price:,.2f}) once price reaches Rs. {breakeven_trigger:,.2f} (+1R). "
        f"After Target 1 (Rs. {target1:,.2f}), trail stop 1.5x ATR (Rs. {1.5 * atr:,.2f}) below recent highs."
    )
    time_stop_rule = (
        f"Exit at market if neither Target 1 nor Stop-Loss is hit within {int(horizon_days)} trading days."
    )
    news_exit_rule = (
        "Exit immediately if a verified Red-Flag news event occurs (fraud, halt, hack, regulator ban, auditor resignation)."
    )

    return {
        "stop_loss_inr": stop_loss,
        "stop_method": stop_method,
        "risk_per_unit_inr": risk_per_unit,
        "stop_distance_pct": round((risk_per_unit / max(entry_price, 1e-9)) * 100.0, 2),
        "target1_inr": target1,
        "target2_inr": target2,
        "reward_risk": reward_risk_t1,
        "reward_risk_t2": reward_risk_t2,
        "breakeven_trigger_inr": breakeven_trigger,
        "trailing_stop_rule": trailing_rule,
        "time_stop_days": int(horizon_days),
        "time_stop_rule": time_stop_rule,
        "news_exit_rule": news_exit_rule,
    }
