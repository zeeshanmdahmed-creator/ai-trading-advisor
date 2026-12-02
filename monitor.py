"""
monitor.py — Background step-alert monitor (runs free on GitHub Actions every 15 min).

For each symbol in monitor_config.json it remembers the last alerted price
("anchor") in monitor_state.json. When the live price moves UP or DOWN by at
least one full step (step_inr) from the anchor, it sends a Telegram message
and moves the anchor by the number of whole steps crossed. First run for a
symbol only sets the anchor (no message).

Prices come from the app's own data_sources.fetch_market_data (yfinance,
~15-min delayed, converted to Rs.). Telegram token/chat IDs come from
environment variables (GitHub Actions secrets) — never hard-coded.
chat_id may hold several comma-separated IDs (owner + friends).
"""

import json
import os
import sys

import requests

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

CONFIG_PATH = os.path.join(BASE_DIR, "monitor_config.json")
STATE_PATH = os.path.join(BASE_DIR, "monitor_state.json")


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)


def send_telegram(message):
    """Send to every chat ID in TELEGRAM_CHAT_ID (comma-separated). Returns True if any delivered."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_ids = [c.strip() for c in os.getenv("TELEGRAM_CHAT_ID", "").split(",") if c.strip()]
    if not token or not chat_ids:
        print("[monitor] Telegram not configured (secrets missing) — message not sent:")
        print("   ", message)
        return False
    sent = False
    for cid in chat_ids:
        try:
            resp = requests.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": cid, "text": message},
                timeout=10,
            )
            if resp.status_code == 200:
                sent = True
            else:
                print(f"[monitor] Telegram HTTP {resp.status_code} for chat {cid}")
        except Exception as exc:
            print(f"[monitor] Telegram send failed for chat {cid}: {exc}")
    return sent


def check_symbol(symbol, step_inr, price_inr, anchors):
    """Pure step logic. Returns (message_or_None, new_anchor)."""
    if step_inr <= 0:
        return None, anchors.get(symbol)
    anchor = anchors.get(symbol)
    if anchor is None:
        return None, price_inr  # first sighting: set anchor silently
    diff = price_inr - anchor
    steps = int(abs(diff) // step_inr)
    if steps == 0:
        return None, anchor
    if diff > 0:
        new_anchor = anchor + steps * step_inr
        msg = (
            f"📈 {symbol} UP: now Rs. {price_inr:,.2f} "
            f"(+Rs. {steps * step_inr:,.0f} from Rs. {anchor:,.2f}, step Rs. {step_inr:,.0f})"
        )
    else:
        new_anchor = anchor - steps * step_inr
        msg = (
            f"📉 {symbol} DOWN: now Rs. {price_inr:,.2f} "
            f"(-Rs. {steps * step_inr:,.0f} from Rs. {anchor:,.2f}, step Rs. {step_inr:,.0f})"
        )
    return msg, new_anchor


def main():
    from data_sources import fetch_market_data

    config = load_json(CONFIG_PATH, {"symbols": []})
    state = load_json(STATE_PATH, {"anchors": {}})
    anchors = state.setdefault("anchors", {})

    for entry in config.get("symbols", []):
        symbol = str(entry.get("symbol", "")).strip().upper()
        step = float(entry.get("step_inr", 0) or 0)
        if not symbol or step <= 0:
            continue
        try:
            market = fetch_market_data(symbol, period="1mo")
            price = float(market["latest_price_inr"])
        except Exception as exc:
            print(f"[monitor] {symbol}: price fetch failed ({exc}) — skipped, no guess made.")
            continue
        message, new_anchor = check_symbol(symbol, step, price, anchors)
        anchors[symbol] = new_anchor
        if message:
            print(f"[monitor] {message}")
            send_telegram(message + "\n(Educational tool, not financial advice.)")
        else:
            print(f"[monitor] {symbol}: Rs. {price:,.2f} (anchor Rs. {new_anchor:,.2f}) — no full step yet.")

    save_json(STATE_PATH, state)
    print("[monitor] Done. State saved.")


if __name__ == "__main__":
    main()
