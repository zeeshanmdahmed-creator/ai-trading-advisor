"""
Agent 7: Risk Manager
ENFORCES (not just displays) all beginner capital protection rules:
- Risk per trade max 2% (Rs. 20 on Rs. 1,000)
- Daily loss limit 5% (Rs. 50) -> locks new trades for the day
- Max 2 open trades at once
- Minimum 2:1 Reward:Risk
- Blocks leverage, margin, futures, options, and averaging down
- Validates stop < entry < target
- Computes position size (whole shares for Indian stocks with affordability warning;
  fractional units allowed for crypto and fractional US stocks)
- Checks sector correlation against open positions
"""

import math
from typing import Any, Dict, List

from config import SECTOR_CORRELATION_MAP


def validate_trade_levels(entry_inr: float, stop_inr: float, target_inr: float) -> Dict[str, Any]:
    """Strictly validate that stop < entry < target and all numbers are positive."""
    errors: List[str] = []
    if entry_inr <= 0 or stop_inr <= 0 or target_inr <= 0:
        errors.append("Entry, Stop-Loss, and Target must all be positive numbers.")
    if stop_inr >= entry_inr:
        errors.append(
            f"Invalid Stop-Loss (Rs. {stop_inr:,.2f}): Stop-Loss MUST be strictly below Entry (Rs. {entry_inr:,.2f})."
        )
    if target_inr <= entry_inr:
        errors.append(
            f"Invalid Target (Rs. {target_inr:,.2f}): Target MUST be strictly above Entry (Rs. {entry_inr:,.2f})."
        )
    return {"valid": len(errors) == 0, "errors": errors}


def evaluate_risk(
    symbol: str,
    asset_type: str,
    sector: str,
    entry_inr: float,
    stop_inr: float,
    target1_inr: float,
    atr_pct: float,
    account_equity_inr: float,
    cash_inr: float,
    open_trades: List[Dict[str, Any]],
    today_realized_pnl_inr: float,
    settings: Dict[str, Any],
    order_type: str = "SPOT",
) -> Dict[str, Any]:
    """Evaluate trade risk, position sizing, correlation, and hard blocks."""
    blocks: List[str] = []
    warnings: List[str] = []

    # 1) Block prohibited instruments (leverage, margin, futures, options)
    if order_type.upper() not in ("SPOT", "DELIVERY", "CASH"):
        blocks.append("Blocked: Leverage, margin, futures, and options are strictly disabled for beginners.")

    # 2) Validate price levels
    level_check = validate_trade_levels(entry_inr, stop_inr, target1_inr)
    if not level_check["valid"]:
        blocks.extend(level_check["errors"])

    # 3) Block averaging down on an existing losing open trade
    for t in open_trades:
        if t["symbol"].upper() == symbol.upper():
            blocks.append(
                f"Blocked: You already have an open trade in {symbol}. Averaging down or doubling up is disabled."
            )

    # 4) Daily loss lock (default 5% = Rs. 50)
    daily_limit_pct = float(settings.get("daily_loss_limit_pct", 5.0))
    daily_limit_inr = round(account_equity_inr * (daily_limit_pct / 100.0), 2)
    daily_locked = today_realized_pnl_inr <= -daily_limit_inr
    if daily_locked:
        blocks.append(
            f"Daily Loss Lock active: Today's loss (Rs. {abs(today_realized_pnl_inr):,.2f}) reached the "
            f"{daily_limit_pct:.0f}% limit (Rs. {daily_limit_inr:,.2f}). No new trades allowed today."
        )

    # 5) Max open trades (default 2)
    max_open = int(settings.get("max_open_trades", 2))
    if len(open_trades) >= max_open:
        blocks.append(f"Open trade limit reached ({len(open_trades)}/{max_open} open trades). Close one before opening another.")

    # 6) Reward:Risk check (minimum 2:1)
    risk_per_unit = max(1e-6, entry_inr - stop_inr)
    reward_per_unit = max(0.0, target1_inr - entry_inr)
    rr = round(reward_per_unit / risk_per_unit, 2) if entry_inr > stop_inr else 0.0
    min_rr = float(settings.get("min_reward_risk", 2.0))
    if rr < min_rr:
        blocks.append(f"Reward:Risk is {rr:.2f}:1, below the required minimum of {min_rr:.1f}:1.")

    # 7) Position sizing formula: (capital * risk%) / (entry - stop)
    risk_pct = min(2.0, float(settings.get("risk_per_trade_pct", 2.0)))  # Hard cap 2%
    max_risk_inr = round(account_equity_inr * (risk_pct / 100.0), 2)

    reserve_pct = float(settings.get("cash_reserve_pct", 30.0))
    min_reserve_inr = account_equity_inr * (reserve_pct / 100.0)
    deployable_cash_inr = max(0.0, cash_inr - min_reserve_inr)

    raw_units_by_risk = max_risk_inr / risk_per_unit if entry_inr > stop_inr else 0.0
    raw_units_by_cash = deployable_cash_inr / max(entry_inr, 1e-6)
    raw_units = min(raw_units_by_risk, raw_units_by_cash)

    share_too_expensive = False
    if asset_type == "in_stock":
        # Indian NSE/BSE stocks require whole shares
        units = float(math.floor(raw_units))
        if units < 1.0:
            share_too_expensive = True
            if entry_inr > deployable_cash_inr:
                warnings.append(
                    f"1 share of {symbol} costs Rs. {entry_inr:,.2f}, which exceeds your deployable cash "
                    f"(Rs. {deployable_cash_inr:,.2f} after the {reserve_pct:.0f}% cash reserve)."
                )
            else:
                warnings.append(
                    f"Buying 1 whole share of {symbol} would risk Rs. {risk_per_unit:,.2f}, exceeding your "
                    f"Rs. {max_risk_inr:,.2f} ({risk_pct:.1f}%) risk-per-trade limit."
                )
    else:
        # Crypto and fractional US shares support fractional units, rounded DOWN to 6 decimals
        units = math.floor(raw_units * 1_000_000) / 1_000_000.0

    position_value_inr = round(units * entry_inr, 2)
    actual_max_loss_inr = round(units * risk_per_unit, 2)

    # 8) Sector correlation warning (e.g., 3 chip stocks = 1 bet)
    asset_group = SECTOR_CORRELATION_MAP.get(symbol.upper(), sector)
    correlated_open = [
        t["symbol"]
        for t in open_trades
        if SECTOR_CORRELATION_MAP.get(t["symbol"].upper(), t.get("sector", "")) == asset_group
    ]
    if correlated_open:
        warnings.append(
            f"Correlation warning: You already hold {', '.join(correlated_open)} in '{asset_group}'. "
            "Two assets in the same sector often fall together."
        )

    # 9) Risk Level (Low / Moderate / High)
    if atr_pct >= 4.5 or asset_type == "crypto":
        risk_level = "High"
    elif atr_pct >= 2.2:
        risk_level = "Moderate"
    else:
        risk_level = "Low"

    # Score Reward:Risk out of 15
    if rr >= 3.0:
        rr_score_15 = 15.0
    elif rr >= 2.5:
        rr_score_15 = 13.0
    elif rr >= 2.0:
        rr_score_15 = 11.0
    elif rr >= 1.5:
        rr_score_15 = 6.0
    else:
        rr_score_15 = 2.0

    return {
        "allowed": len(blocks) == 0 and units > 0,
        "blocks": blocks,
        "warnings": warnings,
        "daily_locked": daily_locked,
        "daily_loss_limit_inr": daily_limit_inr,
        "risk_pct": risk_pct,
        "max_risk_inr": max_risk_inr,
        "units": units,
        "position_value_inr": position_value_inr,
        "actual_max_loss_inr": actual_max_loss_inr,
        "reward_risk": rr,
        "rr_score_15": rr_score_15,
        "risk_level": risk_level,
        "share_too_expensive": share_too_expensive,
        "deployable_cash_inr": round(deployable_cash_inr, 2),
        "correlated_open": correlated_open,
    }
