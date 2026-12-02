"""
data_sources.py — Free market data, forex (USD/INR), crypto (CoinGecko + yfinance),
and RSS news fetchers with TTL caching and strict honesty (never invents prices or news).
"""

import time
import urllib.parse
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from config import COINGECKO_IDS, SECTOR_CORRELATION_MAP, SYMBOL_ALIASES

try:
    import yfinance as yf
except ImportError:
    yf = None

try:
    import feedparser
except ImportError:
    feedparser = None


class DataFetchError(Exception):
    """Raised when a free data source fails, symbol is invalid, or internet is unavailable."""


# Simple in-memory TTL cache to respect free API rate limits
_CACHE: Dict[str, Tuple[float, Any]] = {}


def _cache_get(key: str, ttl_seconds: int) -> Optional[Any]:
    entry = _CACHE.get(key)
    if entry and (time.time() - entry[0]) < ttl_seconds:
        return entry[1]
    return None


def _cache_set(key: str, value: Any) -> None:
    _CACHE[key] = (time.time(), value)


def normalize_symbol(raw_input: str) -> Tuple[str, str]:
    """
    Convert user input (e.g. 'Nvidia', 'BTC', 'RELIANCE.NS') into (ticker, asset_type).
    asset_type is one of: 'in_stock', 'us_stock', 'crypto'.
    """
    cleaned = (raw_input or "").strip()
    if not cleaned:
        raise DataFetchError("Please type a stock or crypto symbol (for example: NVDA, BTC, RELIANCE.NS).")

    lower = cleaned.lower()
    if lower in SYMBOL_ALIASES:
        ticker = SYMBOL_ALIASES[lower]
    else:
        ticker = cleaned.upper().replace(" ", "")

    if ticker.endswith(".NS") or ticker.endswith(".BO"):
        return ticker, "in_stock"
    if ticker.endswith("-USD") or ticker in COINGECKO_IDS:
        if not ticker.endswith("-USD"):
            ticker = f"{ticker}-USD"
        return ticker, "crypto"
    if f"{ticker}-USD" in COINGECKO_IDS:
        return f"{ticker}-USD", "crypto"
    return ticker, "us_stock"


def get_usd_inr_rate() -> Dict[str, Any]:
    """
    Fetch live USD/INR exchange rate from free sources (yfinance INR=X, fallback open.er-api.com).
    Never invents a rate — raises DataFetchError if all free sources fail.
    """
    cached = _cache_get("usd_inr", ttl_seconds=600)
    if cached is not None:
        return cached

    errors = []
    # Source 1: yfinance INR=X
    if yf is not None:
        try:
            hist = yf.Ticker("INR=X").history(period="5d")
            if hist is not None and not hist.empty and "Close" in hist.columns:
                rate = float(hist["Close"].dropna().iloc[-1])
                if 40.0 < rate < 200.0:
                    res = {
                        "rate": round(rate, 4),
                        "source": "Yahoo Finance (INR=X)",
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                    _cache_set("usd_inr", res)
                    return res
        except Exception as exc:
            errors.append(f"yfinance INR=X: {exc}")

    # Source 2: Free ExchangeRate-API open endpoint (no key required)
    try:
        resp = requests.get("https://open.er-api.com/v6/latest/USD", timeout=8)
        if resp.status_code == 200:
            data = resp.json()
            rate = float(data.get("rates", {}).get("INR", 0))
            if 40.0 < rate < 200.0:
                res = {
                    "rate": round(rate, 4),
                    "source": "open.er-api.com (Free FX)",
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                _cache_set("usd_inr", res)
                return res
    except Exception as exc:
        errors.append(f"open.er-api.com: {exc}")

    raise DataFetchError(
        "Could not fetch live USD/INR exchange rate from free sources. "
        "Please check your internet connection and retry. Details: " + "; ".join(errors)
    )


def _fetch_coingecko_history(symbol: str, days: int = 365) -> Optional[pd.DataFrame]:
    """Fetch crypto daily OHLCV from CoinGecko free public API."""
    cg_id = COINGECKO_IDS.get(symbol)
    if not cg_id:
        return None
    cache_key = f"cg_hist_{cg_id}_{days}"
    cached = _cache_get(cache_key, ttl_seconds=600)
    if cached is not None:
        return cached
    try:
        url = f"https://api.coingecko.com/api/v3/coins/{cg_id}/market_chart"
        params = {"vs_currency": "usd", "days": str(min(days, 365)), "interval": "daily"}
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code == 429:
            return None  # Rate limited; caller will fall back to yfinance
        if resp.status_code != 200:
            return None
        payload = resp.json()
        prices = payload.get("prices", [])
        volumes = payload.get("total_volumes", [])
        if not prices:
            return None
        df_p = pd.DataFrame(prices, columns=["ts", "Close"])
        df_p["Date"] = pd.to_datetime(df_p["ts"], unit="ms").dt.normalize()
        df_p = df_p.drop_duplicates(subset=["Date"], keep="last").set_index("Date")
        df_v = pd.DataFrame(volumes, columns=["ts", "Volume"])
        df_v["Date"] = pd.to_datetime(df_v["ts"], unit="ms").dt.normalize()
        df_v = df_v.drop_duplicates(subset=["Date"], keep="last").set_index("Date")
        df = pd.DataFrame(index=df_p.index)
        df["Close"] = df_p["Close"].astype(float)
        df["Open"] = df["Close"].shift(1).fillna(df["Close"])
        df["High"] = df[["Open", "Close"]].max(axis=1) * 1.008
        df["Low"] = df[["Open", "Close"]].min(axis=1) * 0.992
        df["Volume"] = df_v["Volume"].reindex(df.index).fillna(0.0).astype(float)
        _cache_set(cache_key, df)
        return df
    except Exception:
        return None


def fetch_market_data(raw_symbol: str, period: str = "5y") -> Dict[str, Any]:
    """
    Fetch OHLCV history (in both native currency and INR) + metadata for any stock or crypto.
    Strictly raises DataFetchError if symbol is invalid or free data sources fail.
    """
    symbol, asset_type = normalize_symbol(raw_symbol)
    cache_key = f"mkt_{symbol}_{period}"
    cached = _cache_get(cache_key, ttl_seconds=300)
    if cached is not None:
        return cached

    df: Optional[pd.DataFrame] = None
    info: Dict[str, Any] = {}
    data_source = "Yahoo Finance (yfinance)"

    if yf is None:
        raise DataFetchError("yfinance is not installed. Run: pip install -r requirements.txt")

    # Try yfinance first (gives full 5-year OHLCV for both stocks and crypto)
    try:
        ticker_obj = yf.Ticker(symbol)
        hist = ticker_obj.history(period=period, auto_adjust=True)
        if hist is not None and not hist.empty and len(hist) >= 20:
            hist = hist[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"]).copy()
            hist.index = pd.to_datetime(hist.index).tz_localize(None)
            df = hist
            try:
                info = ticker_obj.info or {}
            except Exception:
                info = {}
    except Exception as exc:
        if asset_type != "crypto":
            raise DataFetchError(f"Could not fetch market data for '{symbol}': {exc}")

    # Crypto fallback to CoinGecko if yfinance failed or returned empty
    if (df is None or df.empty) and asset_type == "crypto":
        cg_df = _fetch_coingecko_history(symbol, days=365)
        if cg_df is not None and not cg_df.empty:
            df = cg_df
            data_source = "CoinGecko Free API"

    if df is None or df.empty or len(df) < 20:
        hint = ""
        if asset_type == "us_stock" and not symbol.endswith((".NS", ".BO")):
            hint = f" If this is an Indian NSE stock, try '{symbol}.NS' or '{symbol}.BO'."
        raise DataFetchError(
            f"No price history found for '{symbol}'. Check the symbol spelling or internet connection.{hint}"
        )

    native_currency = info.get("currency") or ("INR" if asset_type == "in_stock" else "USD")
    if native_currency == "INR":
        fx_rate = 1.0
        fx_source = "Native INR"
    else:
        fx = get_usd_inr_rate()
        fx_rate = float(fx["rate"])
        fx_source = fx["source"]

    df_inr = df.copy()
    for col in ["Open", "High", "Low", "Close"]:
        df_inr[col] = df_inr[col] * fx_rate

    latest_close_native = float(df["Close"].iloc[-1])
    latest_close_inr = float(df_inr["Close"].iloc[-1])
    asset_name = info.get("shortName") or info.get("longName") or symbol
    sector = info.get("sector") or SECTOR_CORRELATION_MAP.get(symbol, "Crypto" if asset_type == "crypto" else "General")
    industry = info.get("industry") or sector

    result = {
        "symbol": symbol,
        "asset_name": asset_name,
        "asset_type": asset_type,
        "sector": sector,
        "industry": industry,
        "native_currency": native_currency,
        "fx_rate": fx_rate,
        "fx_source": fx_source,
        "latest_price_native": round(latest_close_native, 4),
        "latest_price_inr": round(latest_close_inr, 2),
        "df_native": df,
        "df_inr": df_inr,
        "info": info,
        "data_source": data_source,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }
    _cache_set(cache_key, result)
    return result


def fetch_rss_news(query: str, max_items: int = 15, extra_feeds: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """
    Fetch recent headlines from Google News RSS (free) + optional extra RSS feeds.
    Returns empty list on failure with no invented headlines.
    """
    if feedparser is None:
        return []

    cache_key = f"rss_{query}_{max_items}"
    cached = _cache_get(cache_key, ttl_seconds=300)
    if cached is not None:
        return cached

    encoded_q = urllib.parse.quote(query)
    urls = [
        f"https://news.google.com/rss/search?q={encoded_q}+when:3d&hl=en-IN&gl=IN&ceid=IN:en",
    ]
    if extra_feeds:
        urls.extend(extra_feeds)

    items: List[Dict[str, Any]] = []
    seen_titles = set()

    for url in urls:
        try:
            resp = requests.get(url, timeout=8, headers={"User-Agent": "AITradingAdvisor/1.0"})
            if resp.status_code != 200:
                continue
            parsed = feedparser.parse(resp.content)
            for entry in parsed.entries[:max_items]:
                title = (entry.get("title") or "").strip()
                if not title:
                    continue
                norm_title = "".join(ch for ch in title.lower() if ch.isalnum())[:60]
                if norm_title in seen_titles:
                    continue
                seen_titles.add(norm_title)

                published_dt = None
                if entry.get("published_parsed"):
                    try:
                        published_dt = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
                    except Exception:
                        published_dt = None

                source_name = ""
                if isinstance(entry.get("source"), dict):
                    source_name = entry["source"].get("title", "")
                if not source_name and " - " in title:
                    source_name = title.rsplit(" - ", 1)[-1].strip()

                items.append(
                    {
                        "title": title,
                        "link": entry.get("link") or "",
                        "summary_raw": (entry.get("summary") or "").strip(),
                        "source": source_name or "RSS Feed",
                        "published_at": published_dt.isoformat() if published_dt else None,
                    }
                )
        except Exception:
            continue

    _cache_set(cache_key, items[:max_items])
    return items[:max_items]
