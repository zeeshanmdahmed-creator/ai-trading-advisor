"""
Agent 1: Market Regime
Reads Nifty 50, Sensex, S&P 500, Nasdaq, India VIX / US VIX, USD/INR, and Bitcoin trend.
Outputs a single Market Light (GREEN, AMBER, or RED) with score (0–15) and clear reasons.
RED means reduce size or no trade today.
"""

from typing import Any, Dict, List, Optional

import pandas as pd

try:
    import yfinance as yf
except ImportError:
    yf = None

BENCHMARKS = [
    ("^NSEI", "Nifty 50"),
    ("^BSESN", "Sensex"),
    ("^GSPC", "S&P 500"),
    ("^IXIC", "Nasdaq"),
    ("^INDIAVIX", "India VIX"),
    ("^VIX", "US VIX"),
    ("INR=X", "USD/INR"),
    ("BTC-USD", "Bitcoin"),
]


def _fetch_benchmark_series(ticker: str) -> Optional[pd.Series]:
    if yf is None:
        return None
    try:
        hist = yf.Ticker(ticker).history(period="6mo")
        if hist is not None and not hist.empty and "Close" in hist.columns:
            return hist["Close"].dropna()
    except Exception:
        return None
    return None


def analyze_market_regime(custom_series: Optional[Dict[str, pd.Series]] = None) -> Dict[str, Any]:
    """
    Evaluate global and Indian market conditions.
    Accepts optional custom_series dict (ticker -> Close Series) for offline unit testing.
    """
    metrics: List[Dict[str, Any]] = []
    reasons: List[str] = []
    bullish_indices = 0
    total_indices = 0
    vix_alert = False
    vix_caution = False
    fx_stress = False

    for ticker, label in BENCHMARKS:
        s = custom_series.get(ticker) if custom_series is not None else _fetch_benchmark_series(ticker)
        if s is None or len(s) < 20:
            metrics.append({"ticker": ticker, "name": label, "status": "UNAVAILABLE", "price": None, "change_5d_pct": None})
            continue

        latest = float(s.iloc[-1])
        prev_5d = float(s.iloc[-6]) if len(s) >= 6 else float(s.iloc[0])
        sma20 = float(s.rolling(20).mean().iloc[-1])
        sma50 = float(s.rolling(50).mean().iloc[-1]) if len(s) >= 50 else sma20
        chg_5d = ((latest - prev_5d) / max(prev_5d, 1e-9)) * 100.0

        if ticker in ("^INDIAVIX", "^VIX"):
            if latest >= 24.0:
                status = "HIGH FEAR"
                vix_alert = True
                reasons.append(f"{label} is elevated at {latest:.1f} (high market volatility).")
            elif latest >= 18.0:
                status = "ELEVATED"
                vix_caution = True
                reasons.append(f"{label} is moderately elevated at {latest:.1f}.")
            else:
                status = "CALM"
        elif ticker == "INR=X":
            if chg_5d > 1.2:
                status = "INR WEAKENING"
                fx_stress = True
                reasons.append(f"USD/INR rose {chg_5d:+.2f}% in 5 days (rupee pressure).")
            else:
                status = "STABLE"
        else:
            total_indices += 1
            if latest >= sma20 and latest >= sma50:
                status = "UPTREND"
                bullish_indices += 1
            elif latest < sma20 and latest < sma50:
                status = "DOWNTREND"
                reasons.append(f"{label} is below both its 20-day and 50-day averages.")
            else:
                status = "MIXED"

        metrics.append(
            {
                "ticker": ticker,
                "name": label,
                "price": round(latest, 2),
                "change_5d_pct": round(chg_5d, 2),
                "sma20": round(sma20, 2),
                "status": status,
            }
        )

    if total_indices == 0:
        return {
            "light": "AMBER",
            "score_15": 7.5,
            "summary": "Market benchmark data unavailable; defaulting to caution (AMBER).",
            "reasons": ["Could not fetch live index benchmarks. Verify internet connection."],
            "metrics": metrics,
            "data_available": False,
        }

    bull_ratio = bullish_indices / total_indices

    # Determine Market Light (GREEN / AMBER / RED) and 0–15 score
    if vix_alert or bull_ratio < 0.35:
        light = "RED"
        score_15 = 3.0 if bull_ratio < 0.25 else 5.0
        summary = "Broad market is stressed or in a downtrend. Avoid new buys or stay in cash."
        if not reasons:
            reasons.append(f"Only {bullish_indices} of {total_indices} major benchmarks are in an uptrend.")
    elif vix_caution or fx_stress or bull_ratio < 0.65:
        light = "AMBER"
        score_15 = 9.5
        summary = "Mixed market conditions. Be selective and strictly follow risk rules."
        reasons.insert(0, f"{bullish_indices} of {total_indices} benchmarks are in an uptrend.")
    else:
        light = "GREEN"
        score_15 = 14.0 if not vix_caution else 12.0
        summary = "Broad market trend is healthy and volatility is calm."
        reasons.insert(0, f"{bullish_indices} of {total_indices} major benchmarks are above key moving averages.")

    return {
        "light": light,
        "score_15": round(score_15, 1),
        "summary": summary,
        "reasons": reasons[:5],
        "metrics": metrics,
        "data_available": True,
    }
