"""components/kpi.py — KPI card components (v2 Editorial + Bento)."""

import streamlit as st
from dashboard.theme import COLORS


def _c():
    """Get COLORS dict."""
    return COLORS


def render_hero_card(value, label, delta="", delta_color="up", details=None):
    """Render a Level 1 Hero card."""
    C = _c()
    accent = C["accent_up"] if delta_color == "up" else C["accent_dn"]
    
    delta_html = ""
    if delta:
        delta_html = '<div style="display:flex;align-items:center;gap:12px;margin-bottom:20px">'
        delta_html += f'<span style="font-family:JetBrains Mono,monospace;font-weight:600;font-size:1.1em;color:{accent}">{delta}</span>'
        delta_html += '</div>'
    
    details_html = ""
    if details:
        details_html = f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:16px;padding-top:16px;border-top:1px solid {C["border_light"]}">'
        for d in details:
            val_color = C.get(d.get("color_key", "text_primary"), C["text_primary"])
            details_html += f'<div><div style="font-size:0.72em;color:{C["text_muted"]};margin-bottom:4px">{d["label"]}</div>'
            details_html += f'<div style="font-family:JetBrains Mono,monospace;font-weight:600;color:{val_color}">{d["value"]}</div></div>'
        details_html += '</div>'
    
    html = f'<div class="card-l1" style="--accent:{accent}">'
    html += f'<div style="margin-bottom:16px"><span style="font-size:0.78em;font-weight:600;color:{C["text_muted"]};text-transform:uppercase;letter-spacing:0.05em">{label}</span></div>'
    html += f'<div class="hero-value" style="margin-bottom:12px">{value}</div>'
    html += delta_html
    html += details_html
    html += '</div>'
    
    st.markdown(html, unsafe_allow_html=True)


def render_card(title, body_html, action=""):
    """Render a Level 2 card."""
    C = _c()
    action_html = f'<span style="font-size:0.78em;color:{C["accent_gold"]};cursor:pointer">{action} &rarr;</span>' if action else ""
    
    html = f'<div class="card-l2">'
    html += f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px">'
    html += f'<span style="font-size:0.95em;font-weight:600;color:{C["text_primary"]}">{title}</span>'
    html += action_html
    html += '</div>'
    html += body_html
    html += '</div>'
    
    st.markdown(html, unsafe_allow_html=True)


def render_row(left, center="", right="", badge="", badge_type="neutral", dot_class=""):
    """Render a Level 3 row."""
    C = _c()
    
    dot_html = f'<span class="status-dot status-dot-{dot_class}"></span>' if dot_class else ""
    badge_html = f'<span class="badge badge-{badge_type}">{badge}</span>' if badge else ""
    center_html = f'<span style="font-size:0.85em;color:{C["text_body"]}">{center}</span>' if center else ""
    right_html = f'<span style="font-size:0.72em;color:{C["text_muted"]};font-family:JetBrains Mono,monospace">{right}</span>' if right else ""
    
    html = f'<div class="card-l3" style="display:flex;align-items:center;gap:10px">'
    html += dot_html
    html += f'<span style="flex:1;font-weight:500;color:{C["text_primary"]}">{left}</span>'
    html += center_html
    html += right_html
    html += badge_html
    html += '</div>'
    
    st.markdown(html, unsafe_allow_html=True)


def render_metric_row(items, cols=4):
    """Render a row of compact metrics."""
    C = _c()
    columns = st.columns(cols)
    
    for i, item in enumerate(items):
        if i < len(columns):
            with columns[i]:
                value = item.get("value", "N/A")
                label = item.get("label", "")
                delta = item.get("delta", "")
                color_key = item.get("color_key", "text_primary")
                color = C.get(color_key, C["text_primary"])
                
                delta_html = ""
                if delta:
                    delta_color = C["accent_up"] if "+" in delta or "\u25b2" in delta else C["accent_dn"]
                    delta_html = f'<div style="font-size:0.72em;color:{delta_color};margin-top:4px">{delta}</div>'
                
                html = f'<div style="padding:12px 16px;background:{C["layer_1"]};border-radius:12px;border:1px solid {C["border_light"]}">'
                html += f'<div style="font-size:0.68em;color:{C["text_muted"]};margin-bottom:4px">{label}</div>'
                html += f'<div style="font-family:JetBrains Mono,monospace;font-weight:700;font-size:1.2em;color:{color}">{value}</div>'
                html += delta_html
                html += '</div>'
                
                st.markdown(html, unsafe_allow_html=True)


def render_stock_row(rank, code, price, score):
    """Render a stock ranking row."""
    C = _c()
    badge = "up" if score > 0 else "dn"
    
    html = f'<div class="card-l3" style="display:flex;align-items:center;gap:10px;margin-bottom:4px">'
    html += f'<span style="font-size:0.72em;font-weight:700;color:{C["accent_gold"]};width:24px">#{rank}</span>'
    html += f'<span style="flex:1;font-weight:600;color:{C["text_primary"]};font-family:JetBrains Mono,monospace">{code}</span>'
    html += f'<span style="font-size:0.85em;color:{C["text_body"]}">{price:.2f}</span>'
    html += f'<span class="badge badge-{badge}">{score:.3f}</span>'
    html += '</div>'
    
    st.markdown(html, unsafe_allow_html=True)


def render_holding_row(code, name, pnl, pnl_pct):
    """Render a holding row."""
    C = _c()
    is_profit = pnl >= 0
    color = C["accent_up"] if is_profit else C["accent_dn"]
    
    html = f'<div class="card-l3" style="display:flex;align-items:center;gap:10px;margin-bottom:6px">'
    html += f'<span style="font-weight:600;color:{C["text_primary"]};flex:1;font-family:JetBrains Mono,monospace">{code}</span>'
    html += f'<span style="font-size:0.85em;color:{C["text_body"]}">{name}</span>'
    html += f'<span style="font-family:JetBrains Mono,monospace;font-weight:600;color:{color}">{pnl:+,.0f} ({pnl_pct:+.2f}%)</span>'
    html += '</div>'
    
    st.markdown(html, unsafe_allow_html=True)


def render_health_row(name, status, badge_type, dot_class, time_str=""):
    """Render a health/status row."""
    C = _c()
    time_html = f'<span style="font-size:0.72em;color:{C["text_muted"]};font-family:JetBrains Mono,monospace">{time_str}</span>' if time_str else ""
    
    html = f'<div style="display:flex;align-items:center;gap:8px;padding:6px 0;border-bottom:1px solid {C["border_light"]}">'
    html += f'<span class="status-dot status-dot-{dot_class}"></span>'
    html += f'<span style="flex:1;font-size:0.85em;color:{C["text_body"]}">{name}</span>'
    html += time_html
    html += f'<span class="badge badge-{badge_type}">{status}</span>'
    html += '</div>'
    
    st.markdown(html, unsafe_allow_html=True)


def render_trade_row(icon, name, action, qty, pnl=None):
    """Render a trade row."""
    C = _c()
    is_buy = action == "买入"
    badge = "up" if is_buy else "dn"
    
    pnl_html = ""
    if pnl is not None:
        pnl_color = C["accent_up"] if pnl >= 0 else C["accent_dn"]
        pnl_html = f'<span style="font-family:JetBrains Mono,monospace;font-weight:600;font-size:0.85em;color:{pnl_color}">{pnl:+,.0f}</span>'
    
    html = f'<div class="card-l3" style="display:flex;align-items:center;gap:10px;margin-bottom:4px">'
    html += f'<span style="font-size:1em">{icon}</span>'
    html += f'<span style="flex:1;font-weight:500;color:{C["text_primary"]}">{name}</span>'
    html += f'<span class="badge badge-{badge}">{action}</span>'
    html += f'<span style="font-size:0.78em;color:{C["text_muted"]};font-family:JetBrains Mono,monospace">{qty}股</span>'
    html += pnl_html
    html += '</div>'
    
    st.markdown(html, unsafe_allow_html=True)


def render_footer(text):
    """Render a footer."""
    C = _c()
    html = f'<div style="text-align:center;padding:20px 0;color:{C["text_muted"]};font-size:0.72em;border-top:1px solid {C["border_light"]};margin-top:32px">{text}</div>'
    st.markdown(html, unsafe_allow_html=True)
