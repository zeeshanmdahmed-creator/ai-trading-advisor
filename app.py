"""
app.py — AI Trading Advisor (Complete Phase 1 + Phase 2 Streamlit Web App)
Mobile-first, calm cream/dark UI, Rs. currency, 4 languages (EN/HI/TE/UR),
16 specialized agents, Paper Trading ONLY (Rs. 1,000 starter account).
Educational tool, not financial advice. Trading can lose money.
"""

import os
from datetime import datetime
from typing import Any, Dict, List

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from agents.agent_01_market_regime import analyze_market_regime
from agents.agent_02_chart_scanner import rank_watchlist_setups
from agents.agent_07_risk_manager import evaluate_risk, validate_trade_levels
from agents.agent_11_price_alerts import check_price_alerts, send_telegram_alert
from agents.agent_12_portfolio_tracker import get_portfolio_summary
from agents.agent_13_order_executor import check_and_execute_exits, place_paper_buy_order
from agents.agent_14_master_advisor import run_full_asset_analysis
from agents.agent_15_journal_coach import generate_weekly_coach_report
from ai_explainer import generate_ai_explanation
from charts import (
    build_backtest_equity_chart,
    build_candlestick_chart,
    build_equity_curve_chart,
    build_simulation_fan_chart,
    build_simulation_outcome_bars,
)
from config import APP_NAME, DISCLAIMER_TEXT, GLOSSARY, NIFTY50_TICKERS, PRESET_ASSETS
from data_sources import DataFetchError, fetch_market_data
from database import TradingDatabase
from i18n import SUPPORTED_LANGUAGES, is_rtl, t

load_dotenv()

st.set_page_config(
    page_title=APP_NAME,
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_resource
def get_db() -> TradingDatabase:
    return TradingDatabase()


def inject_custom_css(theme: str, rtl: bool) -> None:
    """Apply calm cream (light) or charcoal (dark) mobile-first styling with serif headings."""
    if theme == "dark":
        bg, card_bg, text, border, accent = "#181A1B", "#222527", "#F2EFE9", "#34393C", "#3AA6A3"
    else:
        bg, card_bg, text, border, accent = "#FAF7F2", "#FFFFFF", "#1E1E1E", "#E6DFD3", "#1F6E6C"

    direction = "rtl" if rtl else "ltr"
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {bg};
            color: {text};
            direction: {direction};
        }}
        h1, h2, h3, h4 {{
            font-family: Georgia, "Times New Roman", serif !important;
            color: {text};
            letter-spacing: 0.2px;
        }}
        /* Roomier, mobile-first spacing */
        .block-container {{
            padding-top: 1.2rem;
            padding-bottom: 2.5rem;
            max-width: 1100px;
        }}
        /* Card-style verdict + market light panels */
        .verdict-card {{
            background: {card_bg};
            border: 1px solid {border};
            border-radius: 16px;
            padding: 20px 22px;
            margin-bottom: 16px;
            box-shadow: 0 4px 16px rgba(0,0,0,0.06);
        }}
        .verdict-card.buy {{ border-top: 6px solid #2E7D32; }}
        .verdict-card.wait {{ border-top: 6px solid #D97706; }}
        .verdict-card.avoid {{ border-top: 6px solid #C62828; }}
        /* Big colour-coded verdict badges (BUY green / WAIT amber / AVOID red) */
        .badge-buy {{
            background: #2E7D32; color: #FFFFFF; padding: 8px 22px;
            border-radius: 999px; font-weight: 800; font-size: 1.35rem;
            display: inline-block; letter-spacing: 0.5px;
            box-shadow: 0 2px 8px rgba(46,125,50,0.35);
        }}
        .badge-wait {{
            background: #D97706; color: #FFFFFF; padding: 8px 22px;
            border-radius: 999px; font-weight: 800; font-size: 1.35rem;
            display: inline-block; letter-spacing: 0.5px;
            box-shadow: 0 2px 8px rgba(217,119,6,0.35);
        }}
        .badge-avoid {{
            background: #C62828; color: #FFFFFF; padding: 8px 22px;
            border-radius: 999px; font-weight: 800; font-size: 1.35rem;
            display: inline-block; letter-spacing: 0.5px;
            box-shadow: 0 2px 8px rgba(198,40,40,0.35);
        }}
        .disclaimer-banner {{
            background: rgba(31, 110, 108, 0.09);
            border-left: 4px solid {accent};
            padding: 10px 14px;
            border-radius: 6px;
            font-size: 0.9rem;
            margin: 8px 0 14px 0;
        }}
        .big-num {{
            font-size: 1.6rem;
            font-weight: 700;
            font-family: Georgia, serif;
        }}
        /* Large, easy-to-read metric numbers */
        [data-testid="stMetricValue"] {{
            font-size: 1.45rem !important;
            font-weight: 700;
        }}
        [data-testid="stMetricLabel"] {{
            font-size: 0.92rem !important;
            opacity: 0.85;
        }}
        /* Friendlier buttons + inputs on phones */
        .stButton > button, .stDownloadButton > button {{
            border-radius: 10px;
            font-weight: 600;
            min-height: 2.6rem;
        }}
        @media (max-width: 640px) {{
            .verdict-card {{ padding: 14px 14px; }}
            .badge-buy, .badge-wait, .badge-avoid {{ font-size: 1.1rem; padding: 6px 16px; }}
            [data-testid="stMetricValue"] {{ font-size: 1.15rem !important; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def show_disclaimer(lang: str) -> None:
    st.markdown(
        f'<div class="disclaimer-banner"><strong>Disclaimer:</strong> {t("disclaimer", lang, DISCLAIMER_TEXT)}</div>',
        unsafe_allow_html=True,
    )


def get_secret_or_session(key_name: str) -> str:
    """Read optional API key safely from session state, Streamlit secrets, or .env."""
    if key_name in st.session_state and st.session_state[key_name]:
        return str(st.session_state[key_name]).strip()
    try:
        if key_name in st.secrets and st.secrets[key_name]:
            return str(st.secrets[key_name]).strip()
    except Exception:
        pass
    return os.getenv(key_name, "").strip()


@st.cache_data(ttl=600, show_spinner=False)
def cached_market_regime() -> Dict[str, Any]:
    return analyze_market_regime()


@st.cache_data(ttl=1800, show_spinner=False)
def run_morning_scan(symbols_key: str) -> Dict[str, Any]:
    """Morning auto-scan: run the Master Advisor over watchlist + Nifty 50.

    Results are cached for 30 minutes so the Home page stays fast.
    Every symbol is wrapped in its own try/except — one failed fetch
    (bad symbol, rate limit, no internet) never crashes the scan and
    never produces invented numbers; it is shown as an ERROR row.
    Only assets the Master Advisor marks BUY (score >= 70, R:R >= 2,
    positive EV after fees, no red flag, Market Light not RED) count
    as qualified setups. If none qualify, Home says NO TRADE TODAY.
    """
    db = get_db()
    regime = cached_market_regime()
    rows: List[Dict[str, Any]] = []
    for sym in [s for s in symbols_key.split(",") if s]:
        try:
            mkt = fetch_market_data(sym, period="2y")
            ana = run_full_asset_analysis(mkt, db, market_regime=regime)
            rows.append(
                {
                    "Symbol": ana["symbol"],
                    "Name": ana["asset_name"],
                    "Price (Rs.)": ana["latest_price_inr"],
                    "Verdict": ana["verdict"],
                    "Score": ana["score"],
                    "Est. Win % (Estimate)": ana["estimated_win_chance_pct"],
                    "R:R": ana["trade_plan"]["reward_risk"],
                    "Risk": ana["trade_plan"]["risk_level"],
                    "verdict": ana["verdict"],
                    "score": ana["score"],
                }
            )
        except Exception as exc:  # keep scanning the rest; show the failure honestly
            rows.append(
                {
                    "Symbol": sym,
                    "Name": sym,
                    "Price (Rs.)": None,
                    "Verdict": "ERROR",
                    "Score": 0,
                    "Est. Win % (Estimate)": 0,
                    "R:R": 0,
                    "Risk": f"Data unavailable: {str(exc)[:50]}",
                    "verdict": "ERROR",
                    "score": 0,
                }
            )
    ranked = rank_watchlist_setups(rows)
    return {"rows": ranked, "scanned_at": datetime.now().strftime("%d %b %Y, %I:%M %p")}


def render_market_light_banner(regime: Dict[str, Any], lang: str) -> None:
    light = regime["light"]
    badge_cls = "badge-buy" if light == "GREEN" else ("badge-wait" if light == "AMBER" else "badge-avoid")
    st.markdown(
        f"""
        <div class="verdict-card">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
                <div>
                    <span style="font-size:0.85rem; opacity:0.8;">{t("market_light", lang)}</span><br/>
                    <span class="{badge_cls}">● {light}</span>
                </div>
                <div style="flex:1; min-width:220px; padding-left:12px;">
                    <strong>{regime["summary"]}</strong><br/>
                    <span style="font-size:0.88rem; opacity:0.85;">Score: {regime["score_15"]}/15</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.expander("See Market Benchmarks (Nifty, Sensex, S&P 500, Nasdaq, VIX, USD/INR, Bitcoin)"):
        df_m = pd.DataFrame(regime["metrics"])
        if not df_m.empty:
            st.dataframe(df_m, use_container_width=True, hide_index=True)
        for r in regime.get("reasons", []):
            st.write(f"- {r}")


def render_onboarding(db: TradingDatabase, settings: Dict[str, Any], lang: str) -> None:
    st.title(f"Welcome to {APP_NAME}")
    show_disclaimer(lang)
    st.write(
        "This app helps beginners in India learn disciplined trading with **virtual (paper) money only**. "
        "Complete this 30-second setup to activate your strict Rs. 1,000 starter safety rules."
    )

    with st.form("onboarding_form"):
        chosen_lang = st.selectbox(
            "Preferred Language",
            options=list(SUPPORTED_LANGUAGES.keys()),
            format_func=lambda k: SUPPORTED_LANGUAGES[k],
            index=list(SUPPORTED_LANGUAGES.keys()).index(lang),
        )
        capital = st.number_input(
            "Starting Virtual Capital (Rs.)",
            min_value=500.0,
            max_value=10_000_000.0,
            value=float(settings.get("starting_capital_inr", 1000.0)),
            step=500.0,
        )
        q1 = st.radio(
            "1) If a paper trade hits your stop-loss and loses Rs. 20 (2%), what should you do?",
            [
                "Accept the planned Rs. 20 loss and log it in my journal",
                "Remove the stop-loss and buy more to average down",
            ],
        )
        q2 = st.radio(
            "2) Can any AI or app guarantee an 80% win rate or guaranteed profits?",
            [
                "No — trading always carries risk; only positive expected value over time matters",
                "Yes — good AI always wins 80% of trades",
            ],
        )
        q3 = st.checkbox(
            "I understand this is an educational paper-trading tool, not financial advice, and trading can lose money."
        )
        submitted = st.form_submit_button("Start Learning (Paper Mode)", type="primary")

        if submitted:
            if not q3:
                st.error("Please tick the educational disclaimer box to continue.")
                return
            db.set_setting("language", chosen_lang)
            db.reset_account(capital)
            profile = "Disciplined Beginner" if (q1.startswith("Accept") and q2.startswith("No")) else "Needs Extra Caution"
            db.set_setting("risk_profile", profile)
            db.set_setting("onboarding_completed", True)
            st.success(f"Setup complete! Risk profile: {profile}. Virtual balance: Rs. {capital:,.2f}.")
            st.rerun()


def render_verdict_card(analysis: Dict[str, Any], lang: str) -> None:
    """Display the primary Verdict Card (BUY / WAIT / AVOID) with full transparency."""
    verdict = analysis["verdict"]
    badge_cls = "badge-buy" if verdict == "BUY" else ("badge-wait" if verdict == "WAIT" else "badge-avoid")
    card_cls = "verdict-card buy" if verdict == "BUY" else ("verdict-card wait" if verdict == "WAIT" else "verdict-card avoid")
    plan = analysis["trade_plan"]

    st.markdown(
        f"""
        <div class="{card_cls}">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
                <div>
                    <h2 style="margin:0;">{analysis['asset_name']} ({analysis['symbol']})</h2>
                    <div style="font-size:0.9rem; opacity:0.8;">
                        Price: <strong>Rs. {analysis['latest_price_inr']:,.2f}</strong>
                        ({analysis['native_currency']} {analysis['latest_price_native']:,.2f} | FX: {analysis['fx_rate']:.2f} via {analysis['fx_source']})
                    </div>
                </div>
                <div style="text-align:right;">
                    <span class="{badge_cls}">{verdict}</span>
                    <div style="font-size:0.95rem; margin-top:4px;"><strong>Score: {analysis['score']:.1f} / 100</strong></div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if analysis["no_trade_today"]:
        if verdict == "WAIT":
            st.warning(f"**{t('no_trade_today', lang)} (WAIT):** {analysis['wait_condition']}")
        else:
            st.error(f"**{t('no_trade_today', lang)} (AVOID):** {analysis['avoid_reason']}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Est. Win Chance (Estimate)",
        f"{analysis['estimated_win_chance_pct']:.1f}%",
        f"EV: {analysis['blended_ev_after_fees']:+.2f}R",
    )
    c2.metric("Buy Zone (Rs.)", f"Rs. {plan['buy_zone_low']:,.2f} – {plan['buy_zone_high']:,.2f}")
    c3.metric("Stop-Loss (Rs.)", f"Rs. {plan['stop_loss_inr']:,.2f}", f"Risk: {plan['risk_level']}")
    c4.metric("Targets (Rs.)", f"T1: Rs. {plan['target1_inr']:,.2f}", f"T2: Rs. {plan['target2_inr']:,.2f}")

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Reward:Risk", f"{plan['reward_risk']:.2f} : 1")
    c6.metric("Position Size (Units)", f"{plan['units']:g}")
    c7.metric("Position Value (Rs.)", f"Rs. {plan['position_value_inr']:,.2f}")
    c8.metric("Max Loss (Rs.)", f"Rs. {plan['max_loss_inr']:,.2f}")

    for w in analysis["risk"]["warnings"]:
        st.warning(w)
    for b in analysis["risk"]["blocks"]:
        st.error(b)

    col_for, col_against = st.columns(2)
    with col_for:
        st.markdown(f"**{t('reasons_for', lang)}**")
        for item in analysis["reasons_for"]:
            st.write(f"✅ {item}")
    with col_against:
        st.markdown(f"**{t('reasons_against', lang)}**")
        for item in analysis["reasons_against"]:
            st.write(f"⚠️ {item}")

    with st.expander("Score Breakdown out of 100 (How Every Point Was Calculated)"):
        rows = [
            {"Component": k, "Score": f"{v['score']} / {v['max']}", "Calculation": v["how"]}
            for k, v in analysis["score_breakdown"].items()
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_asset_page(db: TradingDatabase, settings: Dict[str, Any], regime: Dict[str, Any], lang: str) -> None:
    st.header(t("nav_search", lang))
    show_disclaimer(lang)

    # Quick preset buttons for one-tap mobile testing
    st.caption("Quick Test Assets:")
    pcols = st.columns(6)
    quick_list = [("Nvidia", "NVDA"), ("Intel", "INTC"), ("Microsoft", "MSFT"), ("Tesla", "TSLA"), ("Bitcoin", "BTC"), ("Reliance", "RELIANCE.NS")]
    for col, (label, sym) in zip(pcols, quick_list):
        if col.button(label, use_container_width=True):
            st.session_state["selected_symbol"] = sym

    default_sym = st.session_state.get("selected_symbol", "NVDA")
    scol1, scol2 = st.columns([3, 1])
    raw_symbol = scol1.text_input(
        "Stock or Crypto Symbol / Name",
        value=default_sym,
        placeholder=t("search_placeholder", lang),
    )
    run_btn = scol2.button(t("analyze_btn", lang), type="primary", use_container_width=True)

    if run_btn or st.session_state.get("last_analyzed_symbol") != raw_symbol:
        if raw_symbol.strip():
            with st.spinner(f"Running all 16 agents on {raw_symbol}..."):
                try:
                    mkt = fetch_market_data(raw_symbol)
                    analysis = run_full_asset_analysis(mkt, db, market_regime=regime)
                    st.session_state["current_analysis"] = analysis
                    st.session_state["last_analyzed_symbol"] = raw_symbol
                except DataFetchError as exc:
                    st.error(str(exc))
                    return
                except Exception as exc:
                    st.error(f"Unexpected error while analyzing {raw_symbol}: {exc}")
                    return

    analysis = st.session_state.get("current_analysis")
    if not analysis:
        return

    render_verdict_card(analysis, lang)

    # Plain-English Explanation (Deterministic or Optional AI API Key)
    provider = settings.get("ai_provider", "none")
    api_key = ""
    if provider == "openai":
        api_key = get_secret_or_session("OPENAI_API_KEY")
    elif provider == "gemini":
        api_key = get_secret_or_session("GEMINI_API_KEY")
    elif provider == "claude":
        api_key = get_secret_or_session("ANTHROPIC_API_KEY")

    with st.expander("Plain-English Explanation", expanded=True):
        st.markdown(generate_ai_explanation(analysis, provider=provider, api_key=api_key))

    # 6 Asset Page Tabs
    tab_chart, tab_news, tab_earn, tab_plan, tab_sim, tab_bt = st.tabs(
        [
            t("tab_chart", lang),
            t("tab_news", lang),
            t("tab_earnings", lang),
            t("tab_trade_plan", lang),
            t("tab_simulation", lang),
            t("tab_backtest", lang),
        ]
    )

    theme = settings.get("theme", "light")

    with tab_chart:
        st.plotly_chart(build_candlestick_chart(analysis, theme=theme), use_container_width=True)
        ch = analysis["chart"]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Trend", ch["trend"])
        m2.metric("RSI (14)", f"{ch['rsi14']}")
        m3.metric("ATR (14)", f"Rs. {ch['atr14']:,.2f} ({ch['atr_pct']}%)")
        m4.metric("Volume vs 20d Avg", f"{ch['volume_ratio']}x")
        st.caption(
            f"20-Day Support: Rs. {ch['support_20']:,.2f} | 20-Day Resistance: Rs. {ch['resistance_20']:,.2f} | "
            f"SMA20: Rs. {ch['sma20']:,.2f} | SMA50: Rs. {ch['sma50']:,.2f} | SMA200: Rs. {ch['sma200']:,.2f}"
        )

    with tab_news:
        news = analysis["news"]
        st.write(f"**{news['status_note']}** | Weighted Sentiment: **{news['avg_sentiment']:+.2f}** | Score: **{news['score_15']}/15**")
        if news["red_flag"]:
            st.error("RED FLAG DETECTED — Forced AVOID: " + "; ".join(news["red_flag_reasons"]))
        for story in news["stories"]:
            sent_emoji = "🟢" if story["sentiment"] > 0.15 else ("🔴" if story["sentiment"] < -0.15 else "🟡")
            rumour_tag = " **[RUMOUR]**" if story["is_rumour"] else ""
            flag_tag = " **[RED FLAG]**" if story["has_red_flag"] else ""
            st.markdown(
                f"{sent_emoji} **{story['title']}**{flag_tag}{rumour_tag}  \n"
                f"Category: `{story['category']}` | Importance: `{story['importance']}/5` | "
                f"Sentiment: `{story['sentiment']:+.2f}` | Age: `{story['age_hours']}h` | Source: {story['source']}  \n"
                f"{story['summary'].splitlines()[-1]}  \n"
                f"[Read Original Source]({story['link']})"
            )

    with tab_earn:
        earn = analysis["earnings"]
        if earn["event_warning"]:
            st.warning(earn["warning_text"])
        else:
            st.info(earn["warning_text"])
        if earn["applicable"]:
            e1, e2, e3, e4 = st.columns(4)
            e1.metric("Next Earnings", earn["next_earnings_date"] or "Not Available")
            e2.metric("Trailing EPS", str(earn["last_eps_actual"]) if earn["last_eps_actual"] is not None else "N/A")
            e3.metric("Dividend Yield", f"{earn['dividend_yield_pct']}%" if earn["dividend_yield_pct"] is not None else "N/A")
            e4.metric("Last Split", str(earn["last_split"] or "N/A"))

    with tab_plan:
        plan = analysis["trade_plan"]
        bud = analysis["budget"]
        st.subheader("Complete Trade Plan & Risk Calculator")
        st.write(f"- **Buy Zone:** Rs. {plan['buy_zone_low']:,.2f} – Rs. {plan['buy_zone_high']:,.2f} (Do Not Chase above Rs. {plan['do_not_chase_limit']:,.2f})")
        st.write(f"- **Stop-Loss:** Rs. {plan['stop_loss_inr']:,.2f} ({analysis['exit']['stop_method']})")
        st.write(f"- **Target 1 (2.2R):** Rs. {plan['target1_inr']:,.2f} | **Target 2 (3.5R):** Rs. {plan['target2_inr']:,.2f}")
        st.write(f"- **Trailing Stop Rule:** {plan['trailing_stop_rule']}")
        st.write(f"- **Time Stop Rule:** {plan['time_stop_rule']}")
        st.write(
            f"- **Estimated Costs:** Rs. {bud['total_cost_inr']:,.2f} "
            f"(Brokerage Rs. {bud['brokerage_inr']:.2f} + Taxes Rs. {bud['taxes_inr']:.2f} + Spread/Slippage Rs. {bud['spread_slippage_inr']:.2f} "
            f"= **{bud['cost_pct_of_profit']:.1f}%** of expected profit). {bud['cost_note']}"
        )
        st.write(f"- **Compliance & Ethics Screen:** {'Passed' if analysis['compliance']['passed'] else 'FAILED'} | Shariah Status: {analysis['compliance']['shariah_status']}")

        st.subheader("Custom Trade Validator & Paper Trade Execution (Virtual Money Only)")
        with st.form("paper_trade_form"):
            fc1, fc2, fc3 = st.columns(3)
            custom_entry = fc1.number_input("Entry Price (Rs.)", min_value=0.01, value=float(plan["entry_price_inr"]), step=1.0)
            custom_stop = fc2.number_input("Stop-Loss (Rs.)", min_value=0.01, value=float(plan["stop_loss_inr"]), step=1.0)
            custom_t1 = fc3.number_input("Target 1 (Rs.)", min_value=0.01, value=float(plan["target1_inr"]), step=1.0)
            entry_reason = st.text_input("Why are you taking this paper trade? (Required for Journal)", placeholder="e.g., Uptrend above 50-SMA, positive EV after fees, clean 2.2:1 R:R")
            emotion = st.selectbox("Current Mindset", ["Calm", "Confident", "Cautious", "Anxious / FOMO"])
            submit_paper = st.form_submit_button(t("place_paper_trade", lang), type="primary")

            if submit_paper:
                vcheck = validate_trade_levels(custom_entry, custom_stop, custom_t1)
                if not vcheck["valid"]:
                    for err in vcheck["errors"]:
                        st.error(err)
                else:
                    res = place_paper_buy_order(
                        db=db,
                        symbol=analysis["symbol"],
                        asset_name=analysis["asset_name"],
                        asset_type=analysis["asset_type"],
                        sector=analysis["sector"],
                        entry_inr=custom_entry,
                        stop_inr=custom_stop,
                        target1_inr=custom_t1,
                        target2_inr=plan["target2_inr"],
                        atr_pct=analysis["chart"]["atr_pct"],
                        fees_inr=bud["total_cost_inr"],
                        estimated_win_pct=analysis["estimated_win_chance_pct"],
                        verdict_score=analysis["score"],
                        market_light=regime["light"],
                        entry_reason=entry_reason,
                        time_stop_days=plan["time_stop_days"],
                        emotion=emotion,
                    )
                    if res["success"]:
                        st.success(res["message"])
                    else:
                        st.error(res["error"])

    with tab_sim:
        sim = analysis["simulation"]
        st.caption(sim["estimate_label"])
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Hit Target First (Est.)", f"{sim['target_hit_pct']:.1f}%")
        s2.metric("Hit Stop First (Est.)", f"{sim['stop_hit_pct']:.1f}%")
        s3.metric("Still Open", f"{sim['still_open_pct']:.1f}%")
        s4.metric("EV / Rs. 1 Risked (After Fees)", f"Rs. {sim['ev_after_fees_per_1r']:+.2f}")
        st.caption(
            f"Daily Volatility (60d log returns): {sim['daily_vol_pct']}% | Annualized ({sim['trading_days_per_year']}d): {sim['annual_vol_pct']}% | "
            f"Drift: {sim['drift_annual']} | Horizon: {sim['horizon_days']} days"
        )
        st.plotly_chart(build_simulation_fan_chart(sim, analysis["trade_plan"], theme=theme), use_container_width=True)
        st.plotly_chart(build_simulation_outcome_bars(sim, theme=theme), use_container_width=True)

    with tab_bt:
        bt = analysis["backtest"]
        if bt["weak_evidence"]:
            st.warning(bt["evidence_note"])
        else:
            st.success(bt["evidence_note"])
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Past Trades Tested", str(bt["num_trades"]))
        b2.metric("Historical Win Rate", f"{bt['win_rate_pct']:.1f}%")
        b3.metric("Expected Value (R)", f"{bt['ev_r']:+.2f}R")
        b4.metric("Max Drawdown / Losing Streak", f"{bt['max_drawdown_pct']:.1f}% / {bt['longest_losing_streak']}")
        st.write(f"Average Win: **+{bt['avg_win_r']:.2f}R** | Average Loss: **{bt['avg_loss_r']:.2f}R**")
        if bt.get("equity_curve") and len(bt["equity_curve"]) > 1:
            st.plotly_chart(build_backtest_equity_chart(bt, theme=theme), use_container_width=True)
            st.caption(
                "Equity curve = how a virtual Rs. 1,000 would have grown trade-by-trade in the past "
                "at 2% risk per trade. Drawdown = worst fall from a peak. Past results never guarantee future results."
            )
        if bt["trades_sample"]:
            st.dataframe(pd.DataFrame(bt["trades_sample"]), use_container_width=True, hide_index=True)


def render_home(db: TradingDatabase, settings: Dict[str, Any], regime: Dict[str, Any], lang: str) -> None:
    st.title(t("app_title", lang))
    show_disclaimer(lang)
    render_market_light_banner(regime, lang)

    port = get_portfolio_summary(db, {})
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Virtual Equity", f"Rs. {port['total_equity_inr']:,.2f}", f"{port['total_return_pct']:+.2f}%")
    k2.metric("Cash Available", f"Rs. {port['cash_inr']:,.2f}", f"{port['cash_pct']:.0f}% cash")
    k3.metric("Open Paper Trades", f"{port['open_count']} / {settings.get('max_open_trades', 2)}")
    k4.metric("Active Alerts", str(len(db.get_alerts(active_only=True))))

    st.subheader("Quick Action")
    st.write("Go to **Search & Analyze** to inspect Nvidia, Intel, Microsoft, Tesla, Bitcoin, or any NSE/BSE stock, or run the **Scanner** to rank your watchlist.")
    if port["open_trades"]:
        st.subheader("Open Paper Positions")
        st.dataframe(
            pd.DataFrame(port["open_trades"])[["symbol", "units", "entry_price_inr", "stop_loss_inr", "target1_inr", "opened_at"]],
            use_container_width=True,
            hide_index=True,
        )

    # ---- Morning Auto-Scan (watchlist + Nifty 50, cached 30 minutes) ----
    st.subheader("🌅 Morning Auto-Scan — Today's Top Setups")
    st.caption(
        "Automatically scores your watchlist + Nifty 50 with all 16 agents. "
        "Only BUY verdicts (score ≥ 70, R:R ≥ 2:1, positive expected value after fees, "
        "no red-flag news, Market Light not RED) count as qualified. "
        "Estimates only — paper trading, not financial advice."
    )
    wl_symbols = [w["symbol"] for w in db.get_watchlist()]
    scan_symbols = list(dict.fromkeys(wl_symbols + NIFTY50_TICKERS))  # de-duplicated, watchlist first
    scan_col1, scan_col2 = st.columns([3, 1])
    scan_col1.caption(f"Scanning {len(scan_symbols)} assets (your watchlist + Nifty 50). First scan can take a few minutes on free data; results are then cached for 30 minutes.")
    if scan_col2.button("Refresh Scan", use_container_width=True):
        run_morning_scan.clear()
        st.rerun()
    with st.spinner("Running morning auto-scan (16 agents per asset)..."):
        scan = run_morning_scan(",".join(scan_symbols))
    st.caption(f"Last scanned: {scan['scanned_at']}")
    scan_rows = scan["rows"]
    qualified = [r for r in scan_rows if r["verdict"] == "BUY"]
    if not qualified:
        st.warning(
            f"**{t('no_trade_today', lang)}:** No asset in the scan meets all BUY criteria right now. "
            "Patience protects capital — doing nothing is a valid decision."
        )
    else:
        st.success(f"**{len(qualified)} qualified BUY setup(s) found** (paper trading only — review the full analysis before any paper trade):")
    show_rows = qualified if qualified else scan_rows[:5]
    if show_rows:
        st.dataframe(
            pd.DataFrame(show_rows)[["Symbol", "Name", "Price (Rs.)", "Verdict", "Score", "Est. Win % (Estimate)", "R:R", "Risk"]],
            use_container_width=True,
            hide_index=True,
        )
    if not qualified and scan_rows:
        st.caption("Showing the top 5 closest setups for learning only — none of them is a BUY today.")
    with st.expander("See full scan ranking (all assets)"):
        st.dataframe(
            pd.DataFrame(scan_rows)[["Symbol", "Name", "Price (Rs.)", "Verdict", "Score", "Est. Win % (Estimate)", "R:R", "Risk"]],
            use_container_width=True,
            hide_index=True,
        )


def render_scanner(db: TradingDatabase, settings: Dict[str, Any], regime: Dict[str, Any], lang: str) -> None:
    st.header(t("nav_scanner", lang))
    show_disclaimer(lang)

    wl = db.get_watchlist()
    col_a, col_b = st.columns([3, 1])
    new_sym = col_a.text_input("Add Symbol to Watchlist (e.g. AAPL, ETH-USD, HDFCBANK.NS)")
    if col_b.button("Add to Watchlist", use_container_width=True) and new_sym.strip():
        try:
            mkt = fetch_market_data(new_sym)
            db.add_to_watchlist(mkt["symbol"], mkt["asset_name"], mkt["asset_type"], mkt["sector"])
            st.success(f"Added {mkt['symbol']} to watchlist.")
            st.rerun()
        except DataFetchError as exc:
            st.error(str(exc))

    filter_type = st.selectbox("Filter Asset Type", ["All", "us_stock", "in_stock", "crypto", "commodity", "etf", "forex"])
    if st.button("Scan Watchlist Now", type="primary"):
        results = []
        progress = st.progress(0)
        targets = [w for w in wl if filter_type == "All" or w["asset_type"] == filter_type]
        for idx, item in enumerate(targets):
            try:
                mkt = fetch_market_data(item["symbol"])
                ana = run_full_asset_analysis(mkt, db, market_regime=regime)
                results.append(
                    {
                        "Symbol": ana["symbol"],
                        "Name": ana["asset_name"],
                        "Price (Rs.)": ana["latest_price_inr"],
                        "Verdict": ana["verdict"],
                        "Score": ana["score"],
                        "Est. Win %": ana["estimated_win_chance_pct"],
                        "R:R": ana["trade_plan"]["reward_risk"],
                        "Risk": ana["trade_plan"]["risk_level"],
                        "verdict": ana["verdict"],
                        "score": ana["score"],
                    }
                )
            except Exception as exc:
                results.append({"Symbol": item["symbol"], "Name": item["name"], "Price (Rs.)": None, "Verdict": "ERROR", "Score": 0, "Est. Win %": 0, "R:R": 0, "Risk": str(exc)[:40], "verdict": "ERROR", "score": 0})
            progress.progress((idx + 1) / max(1, len(targets)))

        ranked = rank_watchlist_setups(results)
        st.session_state["scan_results"] = ranked

    ranked = st.session_state.get("scan_results")
    if ranked:
        buy_count = sum(1 for r in ranked if r["verdict"] == "BUY")
        if buy_count == 0:
            st.warning(f"**{t('no_trade_today', lang)}:** None of your scanned watchlist assets meet all BUY criteria right now. Patience protects capital.")
        df_show = pd.DataFrame(ranked)[["Symbol", "Name", "Price (Rs.)", "Verdict", "Score", "Est. Win %", "R:R", "Risk"]]
        st.dataframe(df_show, use_container_width=True, hide_index=True)


def render_news_feed(db: TradingDatabase, lang: str) -> None:
    st.header(t("nav_news", lang))
    show_disclaimer(lang)
    wl = db.get_watchlist()
    selected = st.selectbox("Select Watchlist Asset", [w["symbol"] for w in wl])
    if st.button("Refresh Latest 48h Headlines", type="primary"):
        from agents.agent_03_news_monitor import analyze_news
        item = next((w for w in wl if w["symbol"] == selected), {"name": selected, "asset_type": "us_stock"})
        res = analyze_news(selected, item["name"], asset_type=item["asset_type"])
        st.session_state["news_feed_result"] = res

    res = st.session_state.get("news_feed_result")
    if res:
        if res["red_flag"]:
            st.error("RED FLAG DETECTED: " + "; ".join(res["red_flag_reasons"]))
        st.write(res["status_note"])
        for s in res["stories"]:
            st.markdown(
                f"**{s['title']}** (`{s['category']}`, Importance `{s['importance']}/5`, Sentiment `{s['sentiment']:+.2f}`)  \n"
                f"[Source: {s['source']}]({s['link']})"
            )


def render_portfolio(db: TradingDatabase, settings: Dict[str, Any], lang: str) -> None:
    st.header(t("nav_portfolio", lang))
    show_disclaimer(lang)

    open_trades = db.get_trades(status="OPEN")
    live_prices: Dict[str, float] = {}

    if st.button("Refresh Live Prices & Auto-Check Stops/Targets", type="primary") and open_trades:
        for tr in open_trades:
            try:
                mkt = fetch_market_data(tr["symbol"], period="1mo")
                live_prices[tr["symbol"]] = mkt["latest_price_inr"]
            except Exception:
                pass
        events = check_and_execute_exits(db, live_prices)
        for ev in events:
            st.info(f"Auto-Execution Event: {ev['event']}")
        st.rerun()

    port = get_portfolio_summary(db, live_prices)
    p1, p2, p3, p4 = st.columns(4)
    p1.metric("Virtual Equity", f"Rs. {port['total_equity_inr']:,.2f}", f"P&L: Rs. {port['total_pnl_inr']:+,.2f}")
    p2.metric("Cash Balance", f"Rs. {port['cash_inr']:,.2f}", f"{port['cash_pct']:.1f}% cash")
    p3.metric("Actual Win Rate vs Est.", f"{port['win_rate_pct']:.1f}%", f"App Est: {port['avg_estimated_win_pct']:.1f}%")
    p4.metric("Avg R / Max Drawdown", f"{port['avg_r_multiple']:+.2f}R", f"DD: {port['max_drawdown_pct']:.1f}%")

    if len(port["equity_curve"]) > 1:
        st.plotly_chart(build_equity_curve_chart(port["equity_curve"], theme=settings.get("theme", "light")), use_container_width=True)

    st.subheader("Open Paper Trades")
    if not port["open_trades"]:
        st.info("No open paper trades.")
    else:
        for tr in port["open_trades"]:
            with st.container():
                c1, c2, c3, c4 = st.columns([2, 2, 2, 1])
                c1.write(f"**{tr['symbol']}** ({tr['units']:g} units)")
                c2.write(f"Entry: Rs. {tr['entry_price_inr']:,.2f} | Stop: Rs. {tr['stop_loss_inr']:,.2f}")
                c3.write(f"T1: Rs. {tr['target1_inr']:,.2f} | Unrealized: Rs. {tr['unrealized_pnl_inr']:+,.2f}")
                if c4.button("Close Now", key=f"close_{tr['id']}"):
                    db.close_trade(tr["id"], tr["current_price_inr"], "MANUAL_CLOSE", exit_fees_inr=float(tr["fees_inr"]))
                    st.rerun()

    st.subheader("Closed Paper Trades")
    if port["closed_trades"]:
        st.dataframe(
            pd.DataFrame(port["closed_trades"])[
                ["symbol", "units", "entry_price_inr", "exit_price_inr", "pnl_inr", "r_multiple", "exit_reason", "closed_at"]
            ],
            use_container_width=True,
            hide_index=True,
        )

    # ---- Export: download paper-trade history as CSV (free, works offline) ----
    st.subheader("Export Trade History (CSV)")
    all_trades = db.get_trades()
    if all_trades:
        trades_csv = pd.DataFrame(all_trades).to_csv(index=False).encode("utf-8")
        st.download_button(
            label="⬇️ Download All Paper Trades (CSV)",
            data=trades_csv,
            file_name="paper_trades_export.csv",
            mime="text/csv",
            use_container_width=True,
        )
    else:
        st.caption("No paper trades yet — your CSV export will appear here after your first paper trade.")


def render_alerts(db: TradingDatabase, lang: str) -> None:
    st.header(t("nav_alerts", lang))
    show_disclaimer(lang)

    with st.form("add_alert_form"):
        c1, c2, c3 = st.columns(3)
        sym = c1.text_input("Symbol", value="NVDA")
        cond = c2.selectbox("Condition", ["BELOW", "ABOVE"])
        price = c3.number_input("Target Price (Rs.)", min_value=0.01, value=1000.0, step=10.0)
        note = st.text_input("Note", placeholder="e.g., Buy zone reached")
        if st.form_submit_button("Create Price Alert", type="primary"):
            db.add_alert(sym, "PRICE", target_price_inr=price, condition=cond, note=note)
            st.success(f"Alert created for {sym.upper()} {cond} Rs. {price:,.2f}")
            st.rerun()

    if st.button("Check Active Alerts Now"):
        active = db.get_alerts(active_only=True)
        prices = {}
        for a in active:
            try:
                mkt = fetch_market_data(a["symbol"], period="1mo")
                prices[a["symbol"]] = mkt["latest_price_inr"]
            except Exception:
                pass
        hits = check_price_alerts(
            db,
            prices,
            bot_token=get_secret_or_session("TELEGRAM_BOT_TOKEN"),
            chat_id=get_secret_or_session("TELEGRAM_CHAT_ID"),
        )
        if hits:
            for h in hits:
                st.warning(h["message"])
        else:
            st.info("No active alerts triggered right now.")

    alerts = db.get_alerts()
    if alerts:
        st.dataframe(pd.DataFrame(alerts)[["id", "symbol", "condition", "target_price_inr", "note", "active", "triggered"]], use_container_width=True, hide_index=True)


def render_journal_and_coach(db: TradingDatabase, lang: str) -> None:
    st.header(t("nav_journal", lang))
    show_disclaimer(lang)

    report = generate_weekly_coach_report(db)
    c1, c2, c3 = st.columns(3)
    c1.metric("Rule-Follow Score", f"{report['rule_follow_score']} / 100")
    c2.metric("Trades Reviewed", str(report["total_trades_reviewed"]))
    c3.metric("Journal Entries", str(report["journal_count"]))

    if report["mistakes"]:
        st.subheader("Mistakes Spotted by Coach")
        for m in report["mistakes"]:
            st.error(f"• {m}")
    st.subheader("Coach Lessons")
    for lesson in report["lessons"]:
        st.success(f"💡 {lesson}")

    with st.form("manual_journal"):
        st.subheader("Add Journal Reflection")
        sym = st.text_input("Asset Symbol", value="NVDA")
        reason = st.text_input("Lesson or Note")
        emotion = st.selectbox("Emotion", ["Calm", "Patient", "FOMO", "Frustrated"])
        followed = st.checkbox("Followed my trading rules", value=True)
        if st.form_submit_button("Save Journal Entry"):
            if reason.strip():
                db.add_journal_entry(sym.upper(), reason.strip(), emotion=emotion, followed_plan=followed)
                st.success("Journal entry saved.")
                st.rerun()

    entries = db.get_journal_entries()
    if entries:
        st.dataframe(pd.DataFrame(entries)[["created_at", "symbol", "entry_reason", "emotion", "followed_plan", "notes"]], use_container_width=True, hide_index=True)

    # ---- Export: download journal + trade history as CSV files ----
    st.subheader("Export Journal & Trades (CSV)")
    exp_col1, exp_col2 = st.columns(2)
    if entries:
        journal_csv = pd.DataFrame(entries).to_csv(index=False).encode("utf-8")
        exp_col1.download_button(
            label="⬇️ Download Journal (CSV)",
            data=journal_csv,
            file_name="trading_journal_export.csv",
            mime="text/csv",
            use_container_width=True,
        )
    else:
        exp_col1.caption("No journal entries yet.")
    all_trades = db.get_trades()
    if all_trades:
        trades_csv = pd.DataFrame(all_trades).to_csv(index=False).encode("utf-8")
        exp_col2.download_button(
            label="⬇️ Download Paper Trades (CSV)",
            data=trades_csv,
            file_name="paper_trades_export.csv",
            mime="text/csv",
            use_container_width=True,
        )
    else:
        exp_col2.caption("No paper trades yet.")


def render_settings(db: TradingDatabase, settings: Dict[str, Any], lang: str) -> None:
    st.header(t("nav_settings", lang))
    show_disclaimer(lang)

    with st.form("settings_form"):
        new_lang = st.selectbox(
            "Language",
            options=list(SUPPORTED_LANGUAGES.keys()),
            format_func=lambda k: SUPPORTED_LANGUAGES[k],
            index=list(SUPPORTED_LANGUAGES.keys()).index(lang),
        )
        new_theme = st.selectbox("Theme", ["light", "dark"], index=0 if settings.get("theme", "light") == "light" else 1)
        risk_pct = st.slider("Max Risk Per Trade (% — capped at 2%)", 0.5, 2.0, float(settings.get("risk_per_trade_pct", 2.0)), 0.25)
        horizon = st.slider("Simulation & Time-Stop Horizon (Days)", 5, 60, int(settings.get("sim_horizon_days", 20)))
        drift = st.number_input("Simulation Annual Drift (0.0 = neutral default)", -0.5, 0.5, float(settings.get("sim_drift", 0.0)), 0.05)
        penny_on = st.checkbox("Block Penny, Illiquid & Pump-and-Dump Assets", value=bool(settings.get("penny_filter_enabled", True)))
        ethical_on = st.checkbox("Enable Shariah / Halal Ethical Screen (Exclude banking, alcohol, gambling, tobacco)", value=bool(settings.get("ethical_screen_enabled", False)))

        st.subheader("Optional AI Plain-English Explainer (Works 100% Without Any Key)")
        ai_prov = st.selectbox("AI Provider", ["none", "openai", "gemini", "claude"], index=["none", "openai", "gemini", "claude"].index(settings.get("ai_provider", "none")))
        ai_key_input = st.text_input("Paste AI API Key (stored in current session only, never saved to code)", type="password")

        st.subheader("Optional Telegram Alerts")
        tg_token = st.text_input("Telegram Bot Token (session only)", type="password")
        tg_chat = st.text_input("Telegram Chat ID (session only)")

        if st.form_submit_button("Save Settings", type="primary"):
            db.set_setting("language", new_lang)
            db.set_setting("theme", new_theme)
            db.set_setting("risk_per_trade_pct", risk_pct)
            db.set_setting("sim_horizon_days", horizon)
            db.set_setting("sim_drift", drift)
            db.set_setting("penny_filter_enabled", penny_on)
            db.set_setting("ethical_screen_enabled", ethical_on)
            db.set_setting("ai_provider", ai_prov)
            if ai_key_input.strip():
                key_map = {"openai": "OPENAI_API_KEY", "gemini": "GEMINI_API_KEY", "claude": "ANTHROPIC_API_KEY"}
                if ai_prov in key_map:
                    st.session_state[key_map[ai_prov]] = ai_key_input.strip()
            if tg_token.strip():
                st.session_state["TELEGRAM_BOT_TOKEN"] = tg_token.strip()
            if tg_chat.strip():
                st.session_state["TELEGRAM_CHAT_ID"] = tg_chat.strip()
            st.success("Settings saved!")
            st.rerun()

    st.subheader("Reset Virtual Paper Account")
    reset_cap = st.number_input("New Virtual Balance (Rs.)", min_value=500.0, max_value=10_000_000.0, value=1000.0, step=500.0)
    if st.button("Reset Paper Account & Clear Trades"):
        db.reset_account(reset_cap)
        st.success(f"Paper account reset to Rs. {reset_cap:,.2f}.")
        st.rerun()


def render_glossary(lang: str) -> None:
    st.header(t("nav_glossary", lang))
    show_disclaimer(lang)
    st.write("Tap any trading term below for a plain-English beginner explanation:")
    for term, desc in GLOSSARY.items():
        with st.expander(term):
            st.write(desc)


def main() -> None:
    db = get_db()
    settings = db.get_all_settings()
    lang = settings.get("language", "en")
    theme = settings.get("theme", "light")
    inject_custom_css(theme, is_rtl(lang))

    if not settings.get("onboarding_completed", False):
        render_onboarding(db, settings, lang)
        return

    nav_items = [
        ("home", t("nav_home", lang)),
        ("search", t("nav_search", lang)),
        ("scanner", t("nav_scanner", lang)),
        ("news", t("nav_news", lang)),
        ("portfolio", t("nav_portfolio", lang)),
        ("alerts", t("nav_alerts", lang)),
        ("journal", t("nav_journal", lang)),
        ("settings", t("nav_settings", lang)),
        ("glossary", t("nav_glossary", lang)),
    ]

    with st.sidebar:
        st.title(t("app_title", lang))
        st.caption("Paper Trading Mode (Virtual Money Only)")
        choice = st.radio("Navigate", options=[k for k, _ in nav_items], format_func=lambda k: dict(nav_items)[k])

    regime = cached_market_regime()

    if choice == "home":
        render_home(db, settings, regime, lang)
    elif choice == "search":
        render_asset_page(db, settings, regime, lang)
    elif choice == "scanner":
        render_scanner(db, settings, regime, lang)
    elif choice == "news":
        render_news_feed(db, lang)
    elif choice == "portfolio":
        render_portfolio(db, settings, lang)
    elif choice == "alerts":
        render_alerts(db, lang)
    elif choice == "journal":
        render_journal_and_coach(db, lang)
    elif choice == "settings":
        render_settings(db, settings, lang)
    elif choice == "glossary":
        render_glossary(lang)


if __name__ == "__main__":
    main()
