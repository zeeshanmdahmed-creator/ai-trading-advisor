"""
Agent 13: Order Executor (PAPER TRADING ONLY)
Virtual Rs. 1,000 account (editable). NO real broker connection exists in this build.
Enforces Risk Manager checks before placing a paper buy, simulates realistic slippage
and fees, logs the trade and journal reason, and auto-checks stop-loss, targets,
trailing stops, and time stops against current prices.
"""

from datetime import datetime
from typing import Any, Dict, List

from agents.agent_07_risk_manager import evaluate_risk
from database import TradingDatabase


def place_paper_buy_order(
    db: TradingDatabase,
    symbol: str,
    asset_name: str,
    asset_type: str,
    sector: str,
    entry_inr: float,
    stop_inr: float,
    target1_inr: float,
    target2_inr: float,
    atr_pct: float,
    fees_inr: float,
    estimated_win_pct: float,
    verdict_score: float,
    market_light: str,
    entry_reason: str,
    time_stop_days: int = 20,
    emotion: str = "Calm",
) -> Dict[str, Any]:
    """Place a PAPER BUY order after enforcing all risk and budget rules."""
    if not entry_reason or len(entry_reason.strip()) < 5:
        return {"success": False, "error": "Please write a short reason (at least 5 characters) for your trade journal before entering."}

    settings = db.get_all_settings()
    account = db.get_account()
    open_trades = db.get_trades(status="OPEN")
    today_pnl = db.get_today_realized_pnl()

    # Estimate current equity conservatively using cash + open entry cost
    open_cost = sum(float(t["units"]) * float(t["entry_price_inr"]) for t in open_trades)
    equity_inr = float(account["cash_inr"]) + open_cost

    risk = evaluate_risk(
        symbol=symbol,
        asset_type=asset_type,
        sector=sector,
        entry_inr=entry_inr,
        stop_inr=stop_inr,
        target1_inr=target1_inr,
        atr_pct=atr_pct,
        account_equity_inr=equity_inr,
        cash_inr=float(account["cash_inr"]),
        open_trades=open_trades,
        today_realized_pnl_inr=today_pnl,
        settings=settings,
    )

    if not risk["allowed"]:
        reason_str = "; ".join(risk["blocks"] or risk["warnings"] or ["Position size is 0 units."])
        db.log_audit("PAPER_BUY_BLOCKED", symbol, reason_str)
        return {"success": False, "error": f"Order blocked by Risk Manager: {reason_str}"}

    # Simulate realistic 0.05% entry slippage
    fill_price_inr = round(entry_inr * 1.0005, 2)
    entry_fee_inr = round(fees_inr * 0.5, 2)
    total_debit = round(risk["units"] * fill_price_inr + entry_fee_inr, 2)

    if total_debit > float(account["cash_inr"]):
        return {"success": False, "error": f"Not enough virtual cash (need Rs. {total_debit:,.2f}, have Rs. {account['cash_inr']:,.2f})."}

    trade_id = db.add_trade(
        {
            "symbol": symbol.upper(),
            "asset_name": asset_name,
            "asset_type": asset_type,
            "sector": sector,
            "units": risk["units"],
            "entry_price_inr": fill_price_inr,
            "stop_loss_inr": stop_inr,
            "target1_inr": target1_inr,
            "target2_inr": target2_inr,
            "time_stop_days": time_stop_days,
            "fees_inr": entry_fee_inr,
            "risk_inr": risk["actual_max_loss_inr"],
            "estimated_win_pct": estimated_win_pct,
            "verdict_score": verdict_score,
            "market_light": market_light,
            "entry_reason": entry_reason.strip(),
        }
    )

    db.update_cash(float(account["cash_inr"]) - total_debit)
    db.add_journal_entry(
        symbol=symbol.upper(),
        entry_reason=entry_reason.strip(),
        emotion=emotion,
        followed_plan=True,
        notes=f"Paper BUY {risk['units']} units at Rs. {fill_price_inr:,.2f}. Stop: Rs. {stop_inr:,.2f}, T1: Rs. {target1_inr:,.2f}.",
        trade_id=trade_id,
    )
    db.log_audit(
        "PAPER_BUY_FILLED",
        symbol.upper(),
        f"Paper trade #{trade_id}: {risk['units']} units @ Rs. {fill_price_inr:,.2f} (Virtual Money Only)",
    )

    return {
        "success": True,
        "trade_id": trade_id,
        "fill_price_inr": fill_price_inr,
        "units": risk["units"],
        "cost_inr": total_debit,
        "message": f"Paper BUY filled for {risk['units']} unit(s) of {symbol} at Rs. {fill_price_inr:,.2f} (Virtual Money).",
    }


def check_and_execute_exits(
    db: TradingDatabase,
    live_prices_inr: Dict[str, float],
) -> List[Dict[str, Any]]:
    """
    Check all open paper trades against live INR prices:
    - Auto-trigger Stop-Loss if price <= stop_loss_inr
    - Auto-trigger Target 1 if price >= target1_inr
    - Auto-trigger Time Stop if holding days >= time_stop_days
    - Auto-advance trailing stop to breakeven once +1R is reached
    """
    events: List[Dict[str, Any]] = []
    open_trades = db.get_trades(status="OPEN")
    now = datetime.utcnow()

    for t in open_trades:
        sym = t["symbol"].upper()
        if sym not in live_prices_inr:
            continue
        cur_price = float(live_prices_inr[sym])
        entry = float(t["entry_price_inr"])
        stop = float(t["stop_loss_inr"])
        target1 = float(t["target1_inr"])
        risk_per_unit = max(0.01, entry - float(t["initial_stop_inr"]))

        # Check Stop-Loss hit
        if cur_price <= stop:
            closed = db.close_trade(t["id"], stop, "STOP_LOSS_TRIGGERED", exit_fees_inr=float(t["fees_inr"]))
            if closed:
                events.append({"event": "STOP_LOSS", "trade": closed})
            continue

        # Check Target 1 hit
        if cur_price >= target1:
            closed = db.close_trade(t["id"], target1, "TARGET1_HIT", exit_fees_inr=float(t["fees_inr"]))
            if closed:
                events.append({"event": "TARGET1_HIT", "trade": closed})
            continue

        # Check Time Stop
        try:
            opened_dt = datetime.fromisoformat(t["opened_at"])
            held_days = (now - opened_dt).days
            if held_days >= int(t.get("time_stop_days", 20)):
                closed = db.close_trade(t["id"], cur_price, "TIME_STOP_EXPIRED", exit_fees_inr=float(t["fees_inr"]))
                if closed:
                    events.append({"event": "TIME_STOP", "trade": closed})
                continue
        except Exception:
            pass

        # Move trailing stop to breakeven if price reached +1R
        if cur_price >= entry + risk_per_unit and stop < entry:
            db.update_trade_stop(t["id"], entry)
            db.log_audit("TRAILING_STOP_UPDATED", sym, f"Moved stop on trade #{t['id']} to breakeven (Rs. {entry:,.2f}).")
            events.append({"event": "BREAKEVEN_STOP", "symbol": sym, "new_stop_inr": entry})

    return events
