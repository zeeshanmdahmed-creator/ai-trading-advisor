"""
charts.py — Interactive Plotly charts styled for the calm cream/dark theme:
1) Candlestick chart with 20/50/200 SMAs, Buy Zone, Stop-Loss, Target 1 & 2 + RSI subplot
2) Monte Carlo 10,000-run simulation fan chart (~150 sample paths)
3) Simulation outcome bar chart (Hit Target / Hit Stop / Still Open)
4) Portfolio equity curve
"""

from typing import Any, Dict, List

import plotly.graph_objects as go
from plotly.subplots import make_subplots


def _theme_colors(theme: str) -> Dict[str, str]:
    if theme == "dark":
        return {
            "bg": "#181A1B",
            "paper": "#181A1B",
            "text": "#F2EFE9",
            "grid": "#2D3032",
            "accent": "#3AA6A3",
        }
    return {
        "bg": "#FAF7F2",
        "paper": "#FAF7F2",
        "text": "#1E1E1E",
        "grid": "#E6DFD3",
        "accent": "#1F6E6C",
    }


def build_candlestick_chart(analysis: Dict[str, Any], theme: str = "light") -> go.Figure:
    """Candlestick chart (last 120 sessions) with Buy Zone, Stop, Targets, SMAs, and RSI."""
    c = _theme_colors(theme)
    df = analysis["chart"]["df_indicators"].tail(120)
    plan = analysis["trade_plan"]

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.06,
        row_heights=[0.74, 0.26],
        subplot_titles=(f"{analysis['asset_name']} ({analysis['symbol']}) — Price in Rs.", "RSI (14)"),
    )

    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df["Open"],
            high=df["High"],
            low=df["Low"],
            close=df["Close"],
            name="Price (Rs.)",
            increasing_line_color="#2E7D32",
            decreasing_line_color="#C62828",
        ),
        row=1,
        col=1,
    )

    for col_name, color, label in [
        ("SMA20", "#1F6E6C", "SMA 20"),
        ("SMA50", "#D97706", "SMA 50"),
        ("SMA200", "#6B7280", "SMA 200"),
    ]:
        if col_name in df.columns and df[col_name].notna().any():
            fig.add_trace(
                go.Scatter(x=df.index, y=df[col_name], mode="lines", name=label, line=dict(width=1.4, color=color)),
                row=1,
                col=1,
            )

    # Buy zone shading + horizontal lines for Stop-Loss, Target 1, Target 2
    fig.add_hrect(
        y0=plan["buy_zone_low"],
        y1=plan["buy_zone_high"],
        fillcolor="rgba(31, 110, 108, 0.14)",
        line_width=0,
        annotation_text="Buy Zone",
        annotation_position="top left",
        row=1,
        col=1,
    )
    fig.add_hline(
        y=plan["stop_loss_inr"],
        line_dash="dash",
        line_color="#C62828",
        annotation_text=f"Stop Rs. {plan['stop_loss_inr']:,.2f}",
        row=1,
        col=1,
    )
    fig.add_hline(
        y=plan["target1_inr"],
        line_dash="dash",
        line_color="#2E7D32",
        annotation_text=f"Target 1 Rs. {plan['target1_inr']:,.2f}",
        row=1,
        col=1,
    )
    fig.add_hline(
        y=plan["target2_inr"],
        line_dash="dot",
        line_color="#1B5E20",
        annotation_text=f"Target 2 Rs. {plan['target2_inr']:,.2f}",
        row=1,
        col=1,
    )

    # RSI subplot
    fig.add_trace(
        go.Scatter(x=df.index, y=df["RSI14"], mode="lines", name="RSI(14)", line=dict(color=c["accent"], width=1.8)),
        row=2,
        col=1,
    )
    fig.add_hline(y=70, line_dash="dot", line_color="#C62828", row=2, col=1)
    fig.add_hline(y=30, line_dash="dot", line_color="#2E7D32", row=2, col=1)

    fig.update_layout(
        height=540,
        margin=dict(l=12, r=12, t=40, b=16),
        plot_bgcolor=c["bg"],
        paper_bgcolor=c["paper"],
        font=dict(color=c["text"], family="Georgia, serif"),
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
    )
    fig.update_xaxes(gridcolor=c["grid"])
    fig.update_yaxes(gridcolor=c["grid"])
    return fig


def build_simulation_fan_chart(sim: Dict[str, Any], plan: Dict[str, Any], theme: str = "light") -> go.Figure:
    """Plot ~150 sample Monte Carlo paths with median, Target 1, and Stop-Loss lines."""
    c = _theme_colors(theme)
    days = list(range(sim["horizon_days"] + 1))
    fig = go.Figure()

    for path in sim["sample_paths"]:
        fig.add_trace(
            go.Scatter(
                x=days,
                y=path,
                mode="lines",
                line=dict(color="rgba(31, 110, 108, 0.10)", width=1),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    fig.add_trace(
        go.Scatter(x=days, y=sim["median_path"], mode="lines", name="Median Path", line=dict(color=c["accent"], width=2.5))
    )
    fig.add_hline(
        y=plan["target1_inr"],
        line_dash="dash",
        line_color="#2E7D32",
        annotation_text=f"Target 1 (Rs. {plan['target1_inr']:,.2f})",
    )
    fig.add_hline(
        y=plan["stop_loss_inr"],
        line_dash="dash",
        line_color="#C62828",
        annotation_text=f"Stop-Loss (Rs. {plan['stop_loss_inr']:,.2f})",
    )

    fig.update_layout(
        title=f"Monte Carlo Simulation ({sim['n_runs']:,} Runs — 150 Sample Paths Shown)",
        xaxis_title="Trading Days Ahead",
        yaxis_title="Simulated Price (Rs.)",
        height=390,
        margin=dict(l=12, r=12, t=44, b=24),
        plot_bgcolor=c["bg"],
        paper_bgcolor=c["paper"],
        font=dict(color=c["text"], family="Georgia, serif"),
    )
    fig.update_xaxes(gridcolor=c["grid"])
    fig.update_yaxes(gridcolor=c["grid"])
    return fig


def build_simulation_outcome_bars(sim: Dict[str, Any], theme: str = "light") -> go.Figure:
    """Bar chart of % hitting Target first, % hitting Stop first, and % Still Open."""
    c = _theme_colors(theme)
    labels = ["Hit Target First", "Hit Stop-Loss First", "Still Open at Horizon"]
    values = [sim["target_hit_pct"], sim["stop_hit_pct"], sim["still_open_pct"]]
    colors = ["#2E7D32", "#C62828", "#D97706"]

    fig = go.Figure(
        data=[
            go.Bar(
                x=labels,
                y=values,
                marker_color=colors,
                text=[f"{v:.1f}%" for v in values],
                textposition="outside",
            )
        ]
    )
    fig.update_layout(
        title="Simulated Outcomes (Estimates Only)",
        yaxis_title="% of 10,000 Runs",
        yaxis=dict(range=[0, 100]),
        height=320,
        margin=dict(l=12, r=12, t=44, b=24),
        plot_bgcolor=c["bg"],
        paper_bgcolor=c["paper"],
        font=dict(color=c["text"], family="Georgia, serif"),
    )
    fig.update_yaxes(gridcolor=c["grid"])
    return fig


def build_backtest_equity_chart(bt: Dict[str, Any], theme: str = "light") -> go.Figure:
    """Two-panel chart: backtest equity curve (virtual Rs. 1,000 start) + drawdown %.

    Equity shows how a virtual Rs. 1,000 would have grown trade-by-trade if the
    exact setup rules had been followed in the past (2% risk per trade).
    Drawdown shows the % fall from the highest point reached so far — the
    "worst pain" a beginner would have felt. Past performance never
    guarantees future results; this is an educational visual only.
    """
    c = _theme_colors(theme)
    equity = bt.get("equity_curve") or [1000.0]
    drawdown = bt.get("drawdown_curve") or [0.0] * len(equity)
    x = list(range(len(equity)))

    fig = make_subplots(
        rows=2,
        cols=1,
        shared_xaxes=True,
        vertical_spacing=0.08,
        row_heights=[0.62, 0.38],
        subplot_titles=("Backtest Equity Curve (Virtual Rs. 1,000 Start)", "Drawdown From Peak (%)"),
    )
    fig.add_trace(
        go.Scatter(
            x=x,
            y=equity,
            mode="lines",
            name="Equity (Rs.)",
            line=dict(color=c["accent"], width=2.4),
            fill="tozeroy",
            fillcolor="rgba(31, 110, 108, 0.10)",
        ),
        row=1,
        col=1,
    )
    fig.add_hline(y=1000.0, line_dash="dot", line_color="#6B7280", row=1, col=1)
    fig.add_trace(
        go.Scatter(
            x=x,
            y=drawdown,
            mode="lines",
            name="Drawdown (%)",
            line=dict(color="#C62828", width=1.8),
            fill="tozeroy",
            fillcolor="rgba(198, 40, 40, 0.10)",
        ),
        row=2,
        col=1,
    )
    fig.update_layout(
        height=420,
        margin=dict(l=12, r=12, t=40, b=16),
        plot_bgcolor=c["bg"],
        paper_bgcolor=c["paper"],
        font=dict(color=c["text"], family="Georgia, serif"),
        showlegend=False,
    )
    fig.update_xaxes(title_text="Backtest Trade #", row=2, col=1)
    fig.update_yaxes(title_text="Rs.", row=1, col=1)
    fig.update_yaxes(title_text="%", row=2, col=1)
    fig.update_xaxes(gridcolor=c["grid"])
    fig.update_yaxes(gridcolor=c["grid"])
    return fig


def build_equity_curve_chart(equity_curve: List[float], theme: str = "light") -> go.Figure:
    """Line chart of virtual paper account equity over closed trades."""
    c = _theme_colors(theme)
    fig = go.Figure(
        data=[
            go.Scatter(
                x=list(range(len(equity_curve))),
                y=equity_curve,
                mode="lines+markers",
                line=dict(color=c["accent"], width=2.5),
                name="Equity (Rs.)",
            )
        ]
    )
    fig.update_layout(
        title="Paper Account Equity Curve (Rs.)",
        xaxis_title="Closed Trade #",
        yaxis_title="Account Balance (Rs.)",
        height=280,
        margin=dict(l=12, r=12, t=40, b=20),
        plot_bgcolor=c["bg"],
        paper_bgcolor=c["paper"],
        font=dict(color=c["text"], family="Georgia, serif"),
    )
    fig.update_xaxes(gridcolor=c["grid"])
    fig.update_yaxes(gridcolor=c["grid"])
    return fig
