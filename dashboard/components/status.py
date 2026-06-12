"""components/status.py — Status indicators (A-stock red=gain, rich design)."""

import streamlit as st
from dashboard.theme import COLORS


def badge(text: str, variant: str = "primary"):
    st.markdown(f'<span class="badge badge-{variant}">{text}</span>', unsafe_allow_html=True)


def status_dot(ok: bool) -> str:
    color = COLORS["primary"] if ok else COLORS["danger"]
    return f'<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{color};margin-right:6px"></span>'


def health_row(icon: str, name: str, status: str, variant: str = "success", extra: str = ""):
    """Render a single health/status row.

    Args:
        icon: Emoji icon
        name: Display name
        status: Status text
        variant: Badge variant (success/warning/danger/primary) WITHOUT badge- prefix
        extra: Optional extra info (right-aligned)
    """
    extra_html = f'<span style="color:{COLORS["text_muted"]};font-size:.78em;margin-left:auto">{extra}</span>' if extra else ""

    # Status dot color
    dot_colors = {
        "success": COLORS["success"],
        "warning": COLORS["warning"],
        "danger": COLORS["danger"],
        "primary": COLORS["primary"],
    }
    dot_color = dot_colors.get(variant, COLORS["text_muted"])
    dot = f'<span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:{dot_color};margin-right:6px"></span>'

    st.markdown(f"""
<div class="health-row">
    {dot}
    <span style="flex:1;font-weight:500;color:{COLORS['text_title']}">{name}</span>
    {extra_html}
    <span class="badge badge-{variant}">{status}</span>
</div>
""", unsafe_allow_html=True)


def info_card(title: str, content_html: str):
    st.markdown(f"""
<div class="info-card">
    <div style="font-weight:600;color:{COLORS['text_title']};margin-bottom:8px;font-size:.95em">{title}</div>
    {content_html}
</div>
""", unsafe_allow_html=True)


def section_title(text: str, icon: str = ""):
    prefix = f"{icon} " if icon else ""
    st.markdown(f'<div class="section-title">{prefix}{text}</div>', unsafe_allow_html=True)


def footer():
    from datetime import datetime
    st.markdown(f"""
<div class="footer">
    更新: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | 刷新间隔: 30秒 | A股因子交易系统 v4
</div>
""", unsafe_allow_html=True)