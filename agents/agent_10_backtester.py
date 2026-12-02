"""
Agent 10: Backtester
Applies the same trend + pullback/breakout entry, ATR stop-loss, 2.2R target,
and 20-day time-stop rules over 3 to 5 years of historical price data.
Reports: number of trades, win rate, average win (R), average loss (R),
expected value in R, max drawdown %, and longest losing streak.
If fewer than 30 past trades exist, flags 'weak_evidence = True' and lowers the score.
"""

from typing import Any, Dict, List

import numpy as np
import pandas as pd

from agents.agent_02_chart_scanner import compute_indicators


def run_historical_backtest(
    df_inr: pd.DataFrame,
    horizon_days: int = 20,
    rr_target: float = 2.2,
    risk_per_trade_pct: float = 2.0,
) -> Dict[str, Any]:
    """Backtest the exact setup rules on 3–5 years of historical OHLCV data."""
    ind = compute_indicators(df_inr)
    if len(ind) < 80:
        return {
            "num_trades": 0,
            "win_rate_pct": 0.0,
            "avg_win_r": 0.0,
            "avg_loss_r": 0.0,
            "ev_r": 0.0,
            "max_drawdown_pct": 0.0,
            "longest_losing_streak": 0,
            "weak_evidence": True,
            "evidence_note": "Weak evidence: Not enough price history (< 80 trading days) to backtest.",
            "trades_sample": [],
            "equity_curve": [1000.0],
            "drawdown_curve": [0.0],
        }

    closes = ind["Close"].values
    highs = ind["High"].values
    lows = ind["Low"].values
    sma20 = ind["SMA20"].values
    sma50 = ind["SMA50"].values
    rsi14 = ind["RSI14"].values
    macd = ind["MACD"].values
    macd_sig = ind["MACD_SIGNAL"].values
    atr14 = ind["ATR14"].values
    dates = ind.index

    trades_r: List[float] = []
    trades_sample: List[Dict[str, Any]] = []
    i = 55
    n = len(ind)

    while i < n - 2:
        # Entry condition matching Chart Scanner + Entry Timer rules:
        # Uptrend (close > SMA50), healthy RSI (42–68), bullish MACD, price near SMA20
        if (
            np.isfinite(sma50[i])
            and np.isfinite(atr14[i])
            and atr14[i] > 0
            and closes[i] > sma50[i]
            and 42.0 <= rsi14[i] <= 68.0
            and macd[i] > macd_sig[i]
            and closes[i] <= sma20[i] * 1.04
        ):
            entry = float(closes[i])
            stop = entry - 1.5 * float(atr14[i])
            risk = max(1e-6, entry - stop)
            target = entry + rr_target * risk

            exit_r = 0.0
            exit_reason = "TIME_STOP"
            exit_idx = min(n - 1, i + horizon_days)

            for j in range(i + 1, min(n, i + horizon_days + 1)):
                # Conservative ordering: check stop-loss first on same-bar ambiguity
                if lows[j] <= stop:
                    exit_r = -1.0
                    exit_reason = "STOP"
                    exit_idx = j
                    break
                if highs[j] >= target:
                    exit_r = rr_target
                    exit_reason = "TARGET"
                    exit_idx = j
                    break
            else:
                exit_r = (float(closes[exit_idx]) - entry) / risk

            # Deduct 0.05R realistic slippage/fees
            net_r = round(exit_r - 0.05, 3)
            trades_r.append(net_r)
            trades_sample.append(
                {
                    "entry_date": str(dates[i])[:10],
                    "exit_date": str(dates[exit_idx])[:10],
                    "entry_inr": round(entry, 2),
                    "outcome": exit_reason,
                    "r_multiple": net_r,
                }
            )
            i = exit_idx + 1  # Move past exit bar (no overlapping trades)
        else:
            i += 1

    num_trades = len(trades_r)
    if num_trades == 0:
        return {
            "num_trades": 0,
            "win_rate_pct": 0.0,
            "avg_win_r": 0.0,
            "avg_loss_r": 0.0,
            "ev_r": 0.0,
            "max_drawdown_pct": 0.0,
            "longest_losing_streak": 0,
            "weak_evidence": True,
            "evidence_note": "Weak evidence: 0 historical setups matched these exact rules.",
            "trades_sample": [],
            "equity_curve": [1000.0],
            "drawdown_curve": [0.0],
        }

    arr = np.array(trades_r, dtype=np.float64)
    wins = arr[arr > 0]
    losses = arr[arr <= 0]

    win_rate_pct = round(float(len(wins) / num_trades) * 100.0, 2)
    avg_win_r = round(float(wins.mean()), 2) if len(wins) > 0 else 0.0
    avg_loss_r = round(float(losses.mean()), 2) if len(losses) > 0 else 0.0
    ev_r = round(float(arr.mean()), 3)

    # Equity curve & max drawdown using fixed % risk per trade.
    # equity_curve starts at a virtual Rs. 1,000 and compounds trade by trade;
    # drawdown_curve is the % drop from the running peak after each trade.
    equity = 1000.0
    peak = 1000.0
    max_dd = 0.0
    cur_streak = 0
    max_streak = 0
    equity_curve: List[float] = [1000.0]
    drawdown_curve: List[float] = [0.0]
    for r_val in trades_r:
        equity *= 1.0 + (r_val * (risk_per_trade_pct / 100.0))
        peak = max(peak, equity)
        dd = ((peak - equity) / max(peak, 1e-9)) * 100.0
        max_dd = max(max_dd, dd)
        equity_curve.append(round(equity, 2))
        drawdown_curve.append(round(dd, 2))
        if r_val <= 0:
            cur_streak += 1
            max_streak = max(max_streak, cur_streak)
        else:
            cur_streak = 0

    weak_evidence = num_trades < 30
    evidence_note = (
        f"Weak evidence: Only {num_trades} past trades found (fewer than 30). Treat historical stats with caution."
        if weak_evidence
        else f"Solid historical sample: {num_trades} past setups tested over {len(ind)} trading sessions."
    )

    return {
        "num_trades": num_trades,
        "win_rate_pct": win_rate_pct,
        "avg_win_r": avg_win_r,
        "avg_loss_r": avg_loss_r,
        "ev_r": ev_r,
        "max_drawdown_pct": round(max_dd, 2),
        "longest_losing_streak": int(max_streak),
        "weak_evidence": weak_evidence,
        "evidence_note": evidence_note,
        "trades_sample": trades_sample[-15:],
        "equity_curve": equity_curve,
        "drawdown_curve": drawdown_curve,
    }
