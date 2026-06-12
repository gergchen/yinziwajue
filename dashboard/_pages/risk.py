"""pages/risk.py — Risk Monitoring page (v2 Editorial)."""

import streamlit as st
import plotly.graph_objects as go
from dashboard.components.kpi import render_metric_row, render_card, render_footer
from dashboard.data.loader import load_account
from dashboard.theme import COLORS, get_plotly_layout


def load_risk_data():
    from pathlib import Path
    import json
    risk_file = Path(r"d:\claude\yinziwajue\reports\risk_latest.json")
    if risk_file.exists():
        with open(risk_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"var_95": -0.032, "cvar": -0.045, "beta": 0.85, "volatility": 0.18,
            "alerts": [{"level": "warning", "message": "单只股票仓位超过30%", "time": "10:15"}, {"level": "info", "message": "今日波动率低于均值", "time": "09:30"}]}


def render():
    risk = load_risk_data()
    account = load_account()
    C = COLORS
    
    var_95 = risk.get("var_95", 0) * 100
    cvar = risk.get("cvar", 0) * 100
    beta = risk.get("beta", 1)
    volatility = risk.get("volatility", 0) * 100
    
    render_metric_row([
        {"label": "VaR (95%)", "value": f"{var_95:.2f}%", "color_key": "accent_dn"},
        {"label": "CVaR", "value": f"{cvar:.2f}%", "color_key": "accent_dn"},
        {"label": "β系数", "value": f"{beta:.2f}"},
        {"label": "波动率", "value": f"{volatility:.2f}%"},
    ])
    
    st.markdown("")
    col1, col2 = st.columns(2)
    
    with col1:
        # Pie chart
        positions = account.get("positions", []) if account else []
        if positions:
            labels = [p.get("code", "") for p in positions]
            values = [p.get("market_value", 0) for p in positions]
            fig = go.Figure(data=[go.Pie(labels=labels, values=values, hole=0.5,
                marker=dict(colors=[C["accent_up"], C["accent_gold"], C["accent_dn"], C["accent_neutral"], C["text_muted"]]))])
            fig.update_layout(**get_plotly_layout())
            fig.update_layout(height=300, showlegend=True, legend=dict(orientation="h", yanchor="bottom", y=-0.2))
            st.plotly_chart(fig, use_container_width=True)
    
    with col2:
        # Risk gauges
        for name, value, threshold, unit in [("VaR水平", abs(var_95), 5, "%"), ("波动率", volatility, 20, "%"), ("β系数", abs(beta), 1.5, "")]:
            ratio = min(value / threshold, 1.0)
            if ratio < 0.5: color, status, badge = C["accent_dn"], "低", "dn"
            elif ratio < 0.8: color, status, badge = C["accent_gold"], "中", "gold"
            else: color, status, badge = C["accent_up"], "高", "up"
            
            gauge = f'<div style="margin-bottom:16px">'
            gauge += f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px"><span style="font-size:0.85em;color:{C["text_body"]}">{name}</span><span class="badge badge-{badge}">{status}风险</span></div>'
            gauge += f'<div style="display:flex;align-items:baseline;gap:4px;margin-bottom:6px"><span style="font-family:JetBrains Mono,monospace;font-weight:700;font-size:1.5em;color:{color}">{value:.2f}</span><span style="font-size:0.78em;color:{C["text_muted"]}">{unit}</span></div>'
            gauge += f'<div style="height:4px;background:{C["layer_2"]};border-radius:2px;overflow:hidden"><div style="width:{ratio*100}%;height:100%;background:{color};border-radius:2px"></div></div></div>'
            st.markdown(gauge, unsafe_allow_html=True)
    
    st.markdown("")
    
    # Alerts
    alert_body = ""
    if risk.get("alerts"):
        for alert in risk["alerts"]:
            level = alert.get("level", "info")
            if level == "critical": dot, badge = "dn", "dn"
            elif level == "warning": dot, badge = "gold", "gold"
            else: dot, badge = "neutral", "neutral"
            alert_body += f'<div class="card-l3" style="display:flex;align-items:center;gap:10px;margin-bottom:4px">'
            alert_body += f'<span class="status-dot status-dot-{dot}"></span>'
            alert_body += f'<span style="flex:1;font-weight:500;color:{C["text_primary"]}">{alert.get("message","")}</span>'
            alert_body += f'<span style="font-size:0.72em;color:{C["text_muted"]};font-family:JetBrains Mono,monospace">{alert.get("time","")}</span>'
            alert_body += f'<span class="badge badge-{badge}">{level.upper()}</span></div>'
    else:
        alert_body = f'<div style="text-align:center;padding:20px 0;color:{C["text_muted"]}">暂无风险警报</div>'
    
    render_card("  风险警报", alert_body)
    render_footer(f'更新: {__import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | 风险监控')

