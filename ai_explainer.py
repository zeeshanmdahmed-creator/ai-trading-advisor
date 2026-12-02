"""
ai_explainer.py — Optional LLM helper (OpenAI, Gemini, or Claude) strictly limited to
writing plain-English explanations and news summaries.
NEVER calculates indicators, risk, simulation, or scores.
Works 100% without any API key using a clean deterministic plain-English builder.
"""

import os
from typing import Any, Dict, Optional

import requests


def deterministic_plain_english_summary(analysis: Dict[str, Any]) -> str:
    """Build a clear, honest, plain-English explanation without any external AI API."""
    verdict = analysis["verdict"]
    score = analysis["score"]
    asset = analysis["asset_name"]
    symbol = analysis["symbol"]
    price = analysis["latest_price_inr"]
    plan = analysis["trade_plan"]
    sim = analysis["simulation"]
    bt = analysis["backtest"]
    regime = analysis["market_regime"]

    lines = [
        f"**Plain-English Summary for {asset} ({symbol}) at Rs. {price:,.2f}:**",
        f"- **Verdict: {verdict}** (Score: {score:.0f}/100). Market Light is **{regime['light']}**.",
    ]
    if verdict == "BUY":
        lines.append(
            f"- The setup qualifies with a Reward:Risk of **{plan['reward_risk']:.2f}:1** and positive expected value "
            f"after fees (**Rs. {sim['ev_after_fees_per_1r']:+.2f}** per Rs. 1 risked). "
            f"Buy zone is Rs. {plan['buy_zone_low']:,.2f} – Rs. {plan['buy_zone_high']:,.2f}, "
            f"with Stop-Loss at Rs. {plan['stop_loss_inr']:,.2f} and Target 1 at Rs. {plan['target1_inr']:,.2f}."
        )
    elif verdict == "WAIT":
        lines.append(
            f"- Do not rush in yet. {analysis.get('wait_condition', 'Wait for price to enter the buy zone or momentum to improve.')}"
        )
    else:
        lines.append(
            f"- Stay out for now. {analysis.get('avoid_reason', 'The score, risk/cost profile, or a red flag makes this unfavourable.')}"
        )

    lines.append(
        f"- **Honest probabilities (Estimates):** In 10,000 simulated paths, price hit Target 1 first in "
        f"**{sim['target_hit_pct']:.1f}%** of runs and Stop-Loss first in **{sim['stop_hit_pct']:.1f}%** of runs. "
        f"In the historical backtest ({bt['num_trades']} past trades), win rate was **{bt['win_rate_pct']:.1f}%**."
    )
    if bt.get("weak_evidence"):
        lines.append(
            "- **Caution:** Fewer than 30 past trades were found in the backtest, so historical evidence is weak."
        )
    return "\n".join(lines)


def generate_ai_explanation(
    analysis: Dict[str, Any],
    provider: str = "none",
    api_key: Optional[str] = None,
) -> str:
    """
    Optionally ask OpenAI, Gemini, or Claude to explain the already-computed result
    in simple, calm beginner English. Falls back gracefully if no key or request fails.
    """
    fallback = deterministic_plain_english_summary(analysis)
    provider = (provider or "none").lower().strip()
    if provider == "none":
        return fallback

    key = (api_key or "").strip()
    if not key:
        env_map = {
            "openai": "OPENAI_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "claude": "ANTHROPIC_API_KEY",
        }
        key = os.getenv(env_map.get(provider, ""), "").strip()
    if not key:
        return fallback

    prompt = (
        "You are a calm, honest trading educator speaking to a beginner in India with Rs. 1,000 capital. "
        "Explain the ALREADY-COMPUTED analysis below in 5 short, plain-English bullet points. "
        "Do NOT invent any prices, news, or numbers. Never promise profit. Label win chance as an estimate.\n\n"
        f"Asset: {analysis['asset_name']} ({analysis['symbol']})\n"
        f"Current Price: Rs. {analysis['latest_price_inr']:,.2f}\n"
        f"Verdict: {analysis['verdict']} (Score {analysis['score']:.0f}/100)\n"
        f"Market Light: {analysis['market_regime']['light']}\n"
        f"Buy Zone: Rs. {analysis['trade_plan']['buy_zone_low']:,.2f} - Rs. {analysis['trade_plan']['buy_zone_high']:,.2f}\n"
        f"Stop-Loss: Rs. {analysis['trade_plan']['stop_loss_inr']:,.2f}, Target 1: Rs. {analysis['trade_plan']['target1_inr']:,.2f}\n"
        f"Reward:Risk: {analysis['trade_plan']['reward_risk']:.2f}:1\n"
        f"10,000-Run Sim Target Hit: {analysis['simulation']['target_hit_pct']:.1f}% (estimate), EV after fees: {analysis['simulation']['ev_after_fees_per_1r']:+.2f}R\n"
        f"Backtest: {analysis['backtest']['num_trades']} trades, Win Rate {analysis['backtest']['win_rate_pct']:.1f}%\n"
        f"Reasons For: {'; '.join(analysis['reasons_for'])}\n"
        f"Reasons Against: {'; '.join(analysis['reasons_against'])}\n"
    )

    try:
        if provider == "openai":
            r = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.2,
                    "max_tokens": 350,
                },
                timeout=15,
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"].strip()

        elif provider == "gemini":
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={key}",
                headers={"Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}]},
                timeout=15,
            )
            if r.status_code == 200:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

        elif provider == "claude":
            r = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": "claude-3-5-haiku-latest",
                    "max_tokens": 350,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=15,
            )
            if r.status_code == 200:
                return r.json()["content"][0]["text"].strip()
    except Exception:
        pass

    return fallback
