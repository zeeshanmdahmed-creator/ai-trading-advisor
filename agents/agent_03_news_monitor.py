"""
Agent 3: News Monitor
Fetches the last 48 hours of headlines per asset via free RSS feeds.
Deduplicates, classifies (company, sector, macro, regulation, crypto), scores sentiment
(-1 to +1) and importance (1 to 5), decays older stories, labels rumours, and runs
the red-flag detector (fraud, investigation, lawsuit, delisting, halt, hack, outage,
downgrade, auditor resignation, promoter selling). Any red flag forces AVOID.
"""

import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bs4 import BeautifulSoup

from data_sources import fetch_rss_news

RED_FLAG_KEYWORDS = [
    "fraud",
    "investigation",
    "lawsuit",
    "delisting",
    "delisted",
    "trading halt",
    "halted",
    "hack",
    "hacked",
    "exploit",
    "exchange outage",
    "outage",
    "big downgrade",
    "downgraded",
    "auditor resignation",
    "auditor resign",
    "promoter selling",
    "sebi ban",
    "sec charges",
    "bankruptcy",
    "insolvency",
    "scam",
    "accounting scandal",
]

RUMOUR_KEYWORDS = ["rumour", "rumor", "unconfirmed", "reportedly", "speculation", "sources say", "allegedly"]

POSITIVE_WORDS = {
    "beat", "beats", "surge", "surges", "rally", "rallies", "record", "profit", "growth",
    "upgrade", "upgraded", "approval", "approved", "launch", "partnership", "deal",
    "dividend", "buyback", "strong", "outperform", "bullish", "expansion", "wins", "order",
}

NEGATIVE_WORDS = {
    "miss", "misses", "drop", "drops", "plunge", "falls", "loss", "weak", "cut", "cuts",
    "warning", "layoffs", "delay", "delayed", "fine", "penalty", "probe", "lawsuit",
    "downgrade", "bearish", "decline", "slump", "crash", "recall", "debt", "risk",
}


def _clean_html(raw: str) -> str:
    if not raw:
        return ""
    text = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def _classify_story(text_lower: str, asset_type: str) -> str:
    if any(k in text_lower for k in ["rbi", "fed ", "federal reserve", "inflation", "gdp", "interest rate", "cpi"]):
        return "macro"
    if any(k in text_lower for k in ["sebi", "sec ", "regulator", "tax", "ban", "policy", "tariff", "court"]):
        return "regulation"
    if asset_type == "crypto" or any(k in text_lower for k in ["bitcoin", "crypto", "etf", "binance", "coinbase", "token unlock"]):
        return "crypto"
    if any(k in text_lower for k in ["sector", "industry", "semiconductor", "ev market", "banking", "it stocks"]):
        return "sector"
    return "company"


def _score_story(title: str, summary: str, age_hours: float) -> Dict[str, Any]:
    combined = f"{title} {summary}".lower()
    words = set(re.findall(r"[a-z]+", combined))

    pos_hits = len(words & POSITIVE_WORDS)
    neg_hits = len(words & NEGATIVE_WORDS)
    raw_sent = (pos_hits - neg_hits) / max(1, pos_hits + neg_hits)

    # Red-flag check
    matched_flags = [kw for kw in RED_FLAG_KEYWORDS if kw in combined]
    has_red_flag = len(matched_flags) > 0
    if has_red_flag:
        raw_sent = min(raw_sent, -0.75)

    # Rumour label
    is_rumour = any(kw in combined for kw in RUMOUR_KEYWORDS)

    # Importance 1 to 5
    importance = 2
    if has_red_flag:
        importance = 5
    elif any(k in combined for k in ["earnings", "results", "guidance", "rbi", "fed", "sebi", "sec", "merger", "acquisition"]):
        importance = 4
    elif pos_hits + neg_hits >= 2:
        importance = 3
    if is_rumour and importance > 2:
        importance -= 1

    # Freshness decay: older than 48h counts for half weight
    freshness_weight = 1.0 if age_hours <= 48.0 else 0.45

    return {
        "sentiment": round(max(-1.0, min(1.0, raw_sent)), 2),
        "importance": int(max(1, min(5, importance))),
        "has_red_flag": has_red_flag,
        "red_flag_terms": matched_flags,
        "is_rumour": is_rumour,
        "freshness_weight": freshness_weight,
    }


def analyze_news(
    symbol: str,
    asset_name: str,
    asset_type: str = "us_stock",
    raw_items: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Fetch and score last 48 hours of headlines for an asset.
    Accepts raw_items override for deterministic offline testing.
    Never invents headlines — returns clear empty state if none found.
    """
    if raw_items is None:
        query_name = asset_name.split(",")[0].split(".")[0].strip()
        base_sym = symbol.replace(".NS", "").replace(".BO", "").replace("-USD", "")
        query = f'"{query_name}" OR {base_sym} stock' if asset_type != "crypto" else f'"{query_name}" OR {base_sym} crypto'
        raw_items = fetch_rss_news(query, max_items=12)

    now = datetime.now(timezone.utc)
    processed: List[Dict[str, Any]] = []
    all_red_flags: List[str] = []

    for item in raw_items:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        clean_sum = _clean_html(item.get("summary_raw", ""))
        if not clean_sum or clean_sum.lower() == title.lower():
            two_line = f"{title}. Click the source link below to read the full report."
        else:
            # Keep strictly concise 2-line plain summary
            snippet = clean_sum[:210].rsplit(" ", 1)[0] + ("..." if len(clean_sum) > 210 else "")
            two_line = f"{title}\n{snippet}"

        age_hours = 12.0
        pub_str = item.get("published_at")
        if pub_str:
            try:
                pub_dt = datetime.fromisoformat(pub_str.replace("Z", "+00:00"))
                if pub_dt.tzinfo is None:
                    pub_dt = pub_dt.replace(tzinfo=timezone.utc)
                age_hours = max(0.0, (now - pub_dt).total_seconds() / 3600.0)
            except Exception:
                age_hours = 12.0

        scored = _score_story(title, clean_sum, age_hours)
        category = _classify_story(f"{title} {clean_sum}".lower(), asset_type)

        if scored["has_red_flag"]:
            for term in scored["red_flag_terms"]:
                all_red_flags.append(f"{term.title()} mentioned in '{title[:70]}'")

        processed.append(
            {
                "title": title,
                "summary": two_line,
                "link": item.get("link") or "",
                "source": item.get("source") or "RSS Feed",
                "published_at": pub_str,
                "age_hours": round(age_hours, 1),
                "category": category,
                **scored,
            }
        )

    # Sort by red flag, then importance, then freshness
    processed.sort(key=lambda x: (x["has_red_flag"], x["importance"], -x["age_hours"]), reverse=True)

    if not processed:
        return {
            "stories": [],
            "top_5": [],
            "avg_sentiment": 0.0,
            "red_flag": False,
            "red_flag_reasons": [],
            "score_15": 8.0,  # Neutral when no fresh news found
            "status_note": "No recent headlines found in the last 48 hours from free RSS feeds.",
        }

    # Weighted average sentiment
    total_w = sum(s["importance"] * s["freshness_weight"] for s in processed) or 1.0
    weighted_sent = sum(s["sentiment"] * s["importance"] * s["freshness_weight"] for s in processed) / total_w

    red_flag = len(all_red_flags) > 0
    if red_flag:
        score_15 = 0.0
    else:
        # Map sentiment [-1, +1] -> [2, 15]
        score_15 = round(max(2.0, min(15.0, 8.5 + weighted_sent * 6.5)), 1)

    return {
        "stories": processed,
        "top_5": processed[:5],
        "avg_sentiment": round(weighted_sent, 2),
        "red_flag": red_flag,
        "red_flag_reasons": list(dict.fromkeys(all_red_flags))[:5],
        "score_15": score_15,
        "status_note": f"Analyzed {len(processed)} recent headlines from free RSS sources.",
    }
