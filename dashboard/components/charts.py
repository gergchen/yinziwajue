"""components/charts.py — Plotly chart factory (A-stock red=gain)."""

import plotly.graph_objects as go
import pandas as pd
from dashboard.theme import COLORS, PLOTLY_COLORS, get_plotly_layout


def bar_chart(
    df: pd.DataFrame,
    x: str = None,
    y: str = None,
    orientation: str = "v",
    color_col: str = None,
    color_map: dict = None,
    title: str = "",
    height: int = 350,
    show_values: bool = True,
) -> go.Figure:
    """Create a styled bar chart."""
    layout = get_plotly_layout(title_text=title, height=height)
    fig = go.Figure()

    if color_col and color_col in df.columns:
        for i, (name, group) in enumerate(df.groupby(color_col)):
            color = color_map.get(name, PLOTLY_COLORS[i % len(PLOTLY_COLORS)]) if color_map else PLOTLY_COLORS[i % len(PLOTLY_COLORS)]
            vals = group[x] if orientation == "h" else group[y]
            cats = group[y] if orientation == "h" else group[x]
            fig.add_trace(go.Bar(
                x=vals if orientation == "h" else cats,
                y=cats if orientation == "h" else vals,
                orientation=orientation,
                marker_color=color,
                name=str(name),
                text=[f"{v:+.4f}" for v in vals] if show_values else None,
                textposition="auto",
                textfont=dict(size=10, color=COLORS["text_body"]),
            ))
    else:
        vals = df[x] if orientation == "h" else df[y]
        cats = df[y] if orientation == "h" else df[x]
        fig.add_trace(go.Bar(
            x=vals if orientation == "h" else cats,
            y=cats if orientation == "h" else vals,
            orientation=orientation,
            marker_color=PLOTLY_COLORS[0],
            text=[f"{v:+.4f}" for v in vals] if show_values else None,
            textposition="auto",
            textfont=dict(size=10, color=COLORS["text_body"]),
        ))

    fig.update_layout(**layout)
    if orientation == "h":
        fig.update_layout(yaxis=dict(autorange="reversed"))
    return fig


def line_chart(
    df: pd.DataFrame = None,
    x=None, y=None,
    title: str = "",
    height: int = 300,
    fill: bool = False,
    hline_y: float = None,
    hline_label: str = "",
    multi_traces: list = None,
) -> go.Figure:
    """Create a styled line chart."""
    layout = get_plotly_layout(title_text=title, height=height)
    fig = go.Figure()

    if multi_traces:
        for i, trace in enumerate(multi_traces):
            fig.add_trace(go.Scatter(
                x=trace["x"], y=trace["y"],
                mode="lines+markers",
                name=trace.get("name", ""),
                line=dict(color=trace.get("color", PLOTLY_COLORS[i]), width=2),
                fill="tozeroy" if fill else None,
                fillcolor="rgba(220,38,38,0.09)" if fill else None,
            ))
    elif df is not None and x and y:
        fig.add_trace(go.Scatter(
            x=df[x], y=df[y],
            mode="lines+markers",
            line=dict(color=PLOTLY_COLORS[0], width=2),
            fill="tozeroy" if fill else None,
            fillcolor="rgba(220,38,38,0.09)" if fill else None,
        ))

    if hline_y is not None:
        fig.add_hline(
            y=hline_y, line_dash="dash",
            line_color=COLORS["text_muted"], opacity=.4,
            annotation_text=hline_label,
        )

    fig.update_layout(**layout)
    return fig


def pie_chart(
    df: pd.DataFrame,
    names: str,
    values: str,
    title: str = "",
    height: int = 300,
    hole: float = 0.45,
) -> go.Figure:
    """Create a styled donut/pie chart."""
    layout = get_plotly_layout(title_text=title, height=height)
    fig = go.Figure(go.Pie(
        labels=df[names],
        values=df[values],
        hole=hole,
        marker=dict(colors=PLOTLY_COLORS),
        textfont=dict(size=11, color=COLORS["text_body"]),
    ))
    fig.update_layout(**layout)
    return fig


def pnl_bar(
    values: list,
    title: str = "",
    height: int = 280,
    x_label: str = "",
    y_label: str = "",
) -> go.Figure:
    """Create a PnL bar chart with red(=gain)/green(=loss) coloring."""
    layout = get_plotly_layout(title_text=title, height=height)
    # A-stock: red = gain, green = loss
    colors = [COLORS["success"] if v >= 0 else COLORS["danger"] for v in values]
    fig = go.Figure(go.Bar(
        x=list(range(1, len(values) + 1)),
        y=values,
        marker_color=colors,
        text=[f"{v:+,.0f}" for v in values],
        textposition="auto",
        textfont=dict(size=9, color=COLORS["text_body"]),
    ))
    fig.update_layout(**layout)
    fig.update_xaxes(title_text=x_label)
    fig.update_yaxes(title_text=y_label)
    return fig


def equity_curve(
    equity_values: list,
    initial_value: float,
    title: str = "",
    height: int = 280,
) -> go.Figure:
    """Create an equity curve chart with baseline."""
    layout = get_plotly_layout(title_text=title, height=height)
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=list(range(len(equity_values))),
        y=equity_values,
        mode="lines+markers",
        line=dict(color=COLORS["primary"], width=2),
        fill="tozeroy",
        fillcolor="rgba(220,38,38,0.06)",
    ))
    fig.add_hline(
        y=initial_value, line_dash="dash",
        line_color=COLORS["text_muted"], opacity=.3,
        annotation_text=f"初始资金 {initial_value:,.0f}",
    )
    fig.update_layout(**layout)
    fig.update_yaxes(title_text="资金(元)")
    return fig


def ic_bar(
    df: pd.DataFrame,
    factor_col: str = "因子",
    ic_col: str = "IC值",
    status_col: str = "状态",
    title: str = "",
    height: int = None,
) -> go.Figure:
    """Create a horizontal IC bar chart (red=positive, green=negative)."""
    from dashboard.theme import IC_COLORS
    if height is None:
        height = max(350, len(df) * 20)

    layout = get_plotly_layout(title_text=title, height=height)
    colors = []
    for s in df[status_col]:
        if "强" in str(s):
            colors.append(IC_COLORS["strong"])
        elif "弱" in str(s):
            colors.append(IC_COLORS["weak"])
        else:
            colors.append(IC_COLORS["neg"])

    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=df[factor_col], x=df[ic_col],
        orientation="h",
        marker_color=colors,
        text=[f"{v:+.4f}" for v in df[ic_col]],
        textposition="auto",
        textfont=dict(size=10, color=COLORS["text_body"]),
    ))
    fig.add_vline(x=0, line_dash="dash", line_color=COLORS["text_muted"], opacity=.3)
    fig.add_vline(
        x=0.02, line_dash="dot", line_color=COLORS["success"], opacity=.4,
        annotation_text="强因子阈值",
    )
    fig.update_layout(**layout)
    fig.update_yaxes(autorange="reversed")
    fig.update_xaxes(title_text="IC (信息系数)")
    return fig