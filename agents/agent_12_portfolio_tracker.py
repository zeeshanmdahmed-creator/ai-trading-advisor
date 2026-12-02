"""
Agent 12: Portfolio Tracker
Tracks open and closed paper trades, unrealized & realized P&L in Rs., win rate
(shown honestly alongside the app's estimated win chance), average R-multiple,
maximum drawdown, and cash vs. invested exposure.
"""

from typing import Any, Dict, List

from database import TradingDatabase


def get_portfolio_summary(
    db: TradingDatabase,
    live_prices_inr: Dict[str, float],
) -> Dict[str, Any]:
    """Compute complete virtual portfolio metrics in INR."""
    account = db.get_account()
    starting_cap = float(account["starting_capital_inr"])
    cash_inr = float(account["cash_inr"])

    open_trades = db.get_trades(status="OPEN")
    closed_trades = db.get_trades(status="CLOSED")

    invested_cost_inr = 0.0
    market_value_inr = 0.0
    unrealized_pnl_inr = 0.0
    enriched_open: List[Dict[str, Any]] = []

    for t in open_trades:
        units = float(t["units"])
        entry = float(t["entry_price_inr"])
        cur_price = float(live_prices_inr.get(t["symbol"], entry))
        cost = units * entry
        val = units * cur_price
        unrl = round(val - cost, 2)
        unrl_pct = round(((cur_price - entry) / max(entry, 1e-9)) * 100.0, 2)
        invested_cost_inr += cost
        market_value_inr += val
        unrealized_pnl_inr += unrl
        enriched_open.append(
            {
                **t,
                "current_price_inr": round(cur_price, 2),
                "market_value_inr": round(val, 2),
                "unrealized_pnl_inr": unrl,
                "unrealized_pnl_pct": unrl_pct,
            }
        )

    total_equity_inr = round(cash_inr + market_value_inr, 2)
    realized_pnl_inr = round(sum(float(t["pnl_inr"]) for t in closed_trades), 2)
    total_pnl_inr = round(total_equity_inr - starting_cap, 2)
    total_return_pct = round((total_pnl_inr / max(starting_cap, 1e-9)) * 100.0, 2)

    # Closed trade performance metrics
    num_closed = len(closed_trades)
    wins = [t for t in closed_trades if float(t["pnl_inr"]) > 0]
    win_rate_pct = round((len(wins) / num_closed) * 100.0, 1) if num_closed > 0 else 0.0
    avg_est_win_pct = (
        round(sum(float(t.get("estimated_win_pct", 0.0)) for t in closed_trades) / num_closed, 1)
        if num_closed > 0
        else 0.0
    )
    avg_r = round(sum(float(t.get("r_multiple", 0.0)) for t in closed_trades) / num_closed, 2) if num_closed > 0 else 0.0

    # Equity curve & max drawdown across closed trades (chronological order)
    equity_curve = [starting_cap]
    peak = starting_cap
    max_dd_pct = 0.0
    running = starting_cap
    for t in reversed(closed_trades):
        running += float(t["pnl_inr"])
        equity_curve.append(round(running, 2))
        peak = max(peak, running)
        dd = ((peak - running) / max(peak, 1e-9)) * 100.0
        max_dd_pct = max(max_dd_pct, dd)

    exposure_pct = round((market_value_inr / max(total_equity_inr, 1e-9)) * 100.0, 1)
    cash_pct = round((cash_inr / max(total_equity_inr, 1e-9)) * 100.0, 1)

    return {
        "starting_capital_inr": round(starting_cap, 2),
        "cash_inr": round(cash_inr, 2),
        "market_value_inr": round(market_value_inr, 2),
        "total_equity_inr": total_equity_inr,
        "realized_pnl_inr": realized_pnl_inr,
        "unrealized_pnl_inr": round(unrealized_pnl_inr, 2),
        "total_pnl_inr": total_pnl_inr,
        "total_return_pct": total_return_pct,
        "open_count": len(open_trades),
        "closed_count": num_closed,
        "win_rate_pct": win_rate_pct,
        "avg_estimated_win_pct": avg_est_win_pct,
        "avg_r_multiple": avg_r,
        "max_drawdown_pct": round(max_dd_pct, 2),
        "exposure_pct": exposure_pct,
        "cash_pct": cash_pct,
        "open_trades": enriched_open,
        "closed_trades": closed_trades,
        "equity_curve": equity_curve,
    }
