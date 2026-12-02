"""
Agent 2: Chart Scanner
Computes price trend, RSI(14), MACD(12,26,9), 20/50/200 moving averages,
volume ratio, ATR(14), support and resistance levels, and breakout signals.
Scores Trend & Momentum out of 25 and ranks watchlists by setup quality.
"""

from typing import Any, Dict, List

import numpy as np
import pandas as pd


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Add SMA 20/50/200, RSI(14), MACD, ATR(14), and volume averages to OHLCV DataFrame."""
    data = df.copy()
    close = data["Close"].astype(float)
    high = data["High"].astype(float)
    low = data["Low"].astype(float)
    volume = data["Volume"].astype(float)

    data["SMA20"] = close.rolling(20).mean()
    data["SMA50"] = close.rolling(50).mean()
    data["SMA200"] = close.rolling(200).mean()

    # RSI(14) using Wilder smoothing
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    data["RSI14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    data["MACD"] = ema12 - ema26
    data["MACD_SIGNAL"] = data["MACD"].ewm(span=9, adjust=False).mean()
    data["MACD_HIST"] = data["MACD"] - data["MACD_SIGNAL"]

    # ATR(14)
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            (high - low),
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    data["ATR14"] = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()

    # Volume average
    data["VOL_SMA20"] = volume.rolling(20).mean()
    return data


def analyze_chart(df_inr: pd.DataFrame) -> Dict[str, Any]:
    """Run full technical analysis on INR-denominated OHLCV DataFrame and score out of 25."""
    ind = compute_indicators(df_inr)
    latest = ind.iloc[-1]
    prev = ind.iloc[-2] if len(ind) >= 2 else latest

    price = float(latest["Close"])
    sma20 = float(latest["SMA20"]) if pd.notna(latest["SMA20"]) else price
    sma50 = float(latest["SMA50"]) if pd.notna(latest["SMA50"]) else sma20
    sma200 = float(latest["SMA200"]) if pd.notna(latest["SMA200"]) else sma50
    rsi = float(latest["RSI14"])
    macd = float(latest["MACD"])
    macd_sig = float(latest["MACD_SIGNAL"])
    macd_hist = float(latest["MACD_HIST"])
    atr = float(latest["ATR14"]) if pd.notna(latest["ATR14"]) and latest["ATR14"] > 0 else price * 0.02

    vol_sma = float(latest["VOL_SMA20"]) if pd.notna(latest["VOL_SMA20"]) and latest["VOL_SMA20"] > 0 else 1.0
    vol_ratio = float(latest["Volume"]) / vol_sma if latest["Volume"] > 0 else 1.0

    # Support and resistance from last 20 and 60 trading sessions
    recent_20 = ind.tail(20)
    recent_60 = ind.tail(60)
    support_20 = float(recent_20["Low"].min())
    resistance_20 = float(recent_20["High"].max())
    support_60 = float(recent_60["Low"].min())
    resistance_60 = float(recent_60["High"].max())

    # Breakout detection (close above prior 20-day high)
    prior_20_high = float(ind["High"].iloc[-21:-1].max()) if len(ind) >= 21 else resistance_20
    is_breakout = price > prior_20_high

    # Trend classification
    if price > sma20 > sma50 and price > sma200:
        trend = "Strong Uptrend"
    elif price > sma50:
        trend = "Moderate Uptrend"
    elif price < sma20 < sma50 and price < sma200:
        trend = "Downtrend"
    else:
        trend = "Sideways / Mixed"

    # Score Trend & Momentum out of 25 (transparent additive breakdown)
    score = 0.0
    notes_pos: List[str] = []
    notes_neg: List[str] = []

    # 1) Moving average alignment (max 10)
    if price > sma20:
        score += 3.5
    else:
        notes_neg.append(f"Price (Rs. {price:,.2f}) is below 20-day average (Rs. {sma20:,.2f}).")
    if price > sma50:
        score += 3.5
        notes_pos.append("Price is trading above its 50-day moving average.")
    else:
        notes_neg.append("Price is below its 50-day moving average.")
    if price > sma200:
        score += 3.0
        notes_pos.append("Long-term trend is positive (above 200-day average).")
    else:
        notes_neg.append("Long-term trend is weak (below 200-day average).")

    # 2) RSI(14) momentum zone (max 6)
    if 45.0 <= rsi <= 65.0:
        score += 6.0
        notes_pos.append(f"Healthy RSI momentum ({rsi:.1f}, neither overbought nor weak).")
    elif 35.0 <= rsi < 45.0:
        score += 3.5
    elif 65.0 < rsi <= 72.0:
        score += 3.5
        notes_neg.append(f"RSI is getting warm ({rsi:.1f}); avoid chasing.")
    elif rsi > 72.0:
        score += 1.0
        notes_neg.append(f"RSI is overbought ({rsi:.1f}); pullback risk is high.")
    else:
        score += 1.5
        notes_neg.append(f"Weak momentum (RSI {rsi:.1f}).")

    # 3) MACD momentum (max 5)
    if macd > macd_sig and macd_hist > 0:
        score += 5.0
        notes_pos.append("MACD is bullish (above signal line).")
    elif macd > macd_sig:
        score += 3.0
    else:
        score += 1.0
        notes_neg.append("MACD is below its signal line (bearish momentum).")

    # 4) Volume & breakout confirmation (max 4)
    if is_breakout and vol_ratio >= 1.2:
        score += 4.0
        notes_pos.append(f"20-day breakout confirmed with {vol_ratio:.1f}x average volume.")
    elif vol_ratio >= 1.0 and price >= float(prev["Close"]):
        score += 2.5
    else:
        score += 1.0

    score = round(min(25.0, max(0.0, score)), 1)

    return {
        "df_indicators": ind,
        "price_inr": round(price, 2),
        "sma20": round(sma20, 2),
        "sma50": round(sma50, 2),
        "sma200": round(sma200, 2),
        "rsi14": round(rsi, 2),
        "macd": round(macd, 4),
        "macd_signal": round(macd_sig, 4),
        "macd_hist": round(macd_hist, 4),
        "atr14": round(atr, 2),
        "atr_pct": round((atr / max(price, 1e-9)) * 100.0, 2),
        "volume_ratio": round(vol_ratio, 2),
        "support_20": round(support_20, 2),
        "resistance_20": round(resistance_20, 2),
        "support_60": round(support_60, 2),
        "resistance_60": round(resistance_60, 2),
        "is_breakout": is_breakout,
        "trend": trend,
        "score_25": score,
        "notes_pos": notes_pos,
        "notes_neg": notes_neg,
    }


def rank_watchlist_setups(scan_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Sort scanned assets from highest setup score to lowest."""
    return sorted(scan_results, key=lambda x: (x.get("verdict") == "BUY", x.get("score", 0.0)), reverse=True)
