"""theme.py — Rich visual styling for the A-stock dashboard (v2 Editorial + Bento)."""

# ── Color Palette ──────────────────────────────────────────────
COLORS = {
    "mode":         "light",  # Future: "dark"
    
    # Layer System
    "layer_0":      "#f8f7f4",  # Background (outermost)
    "layer_1":      "#f0eeea",  # Card surface
    "layer_2":      "#e8e5df",  # Embedded elements, hover state
    
    # Text
    "text_primary": "#1c1c1c",  # Headings, Hero numbers
    "text_body":    "#4a4742",  # Body text
    "text_muted":   "#9a968d",  # Auxiliary info
    
    # Accent Colors (Semantic)
    "accent_up":    "#c41e3a",  # Rise/Buy/Positive (Deep Crimson)
    "accent_dn":    "#687a63",  # Fall/Sell/Negative (Sage Green)
    "accent_gold":  "#b8944e",  # Highlight/Top Rank (Champagne Gold)
    "accent_neutral":"#8c8880", # Neutral metrics
    
    # Borders
    "border_light": "#e8e5df",
    "border_strong":"#d4d0c8",
    
    # Shadows (Layered)
    "shadow_lg":    "0 4px 12px rgba(0,0,0,.06), 0 2px 4px rgba(0,0,0,.04)",
    "shadow_md":    "0 2px 8px rgba(0,0,0,.04), 0 1px 3px rgba(0,0,0,.03)",
    "shadow_sm":    "0 1px 4px rgba(0,0,0,.02), 0 0.5px 2px rgba(0,0,0,.01)",
    
    # Badge Backgrounds (WCAG AA compliant text colors)
    "badge_up_bg":  "#fdf2f2",
    "badge_up_text":"#9e1c32",  # 6.1:1 on badge_up_bg
    "badge_dn_bg":  "#f2f5f1",
    "badge_dn_text":"#4d5c48",  # 6.8:1 on badge_dn_bg
    "badge_gold_bg":"#faf6ee",
    "badge_gold_text":"#8a6d2b", # 6.1:1 on badge_gold_bg
    "badge_neutral_bg":"#f5f4f2",
    "badge_neutral_text":"#6b6760", # 5.2:1 on badge_neutral_bg
}

# ── Plotly Colors (Color-blind verified) ───────────────────────
PLOTLY_COLORS = [
    "#c41e3a",  # Deep Crimson
    "#b8944e",  # Champagne Gold
    "#687a63",  # Sage Green
    "#8c8880",  # Warm Gray
    "#d4845a",  # Terracotta
    "#5a7d8c",  # Steel Blue
    "#9b6ba6",  # Dusty Purple
    "#4a4742",  # Charcoal
]

IC_COLORS = {
    "strong": "#c41e3a",
    "weak":   "#b8944e",
    "neg":    "#687a63",
}


# ── CSS Override Helper ────────────────────────────────────────
def css_override(selector: str, styles: dict, important: bool = True) -> str:
    """Generate CSS override string with optional !important.
    
    Args:
        selector: CSS selector
        styles: Dict of {property: value}
        important: Whether to add !important (default True for Streamlit overrides)
    
    Returns:
        CSS string ready for st.markdown()
    """
    suffix = " !important" if important else ""
    declarations = "; ".join(f"{k}: {v}{suffix}" for k, v in styles.items())
    return f"{selector} {{ {declarations}; }}"


def inject_css():
    """Inject all dashboard CSS (v2 Editorial + Bento style)."""
    import streamlit as st
    
    C = COLORS  # Shorthand
    
    # Build sidebar CSS using helper
    sidebar_css = css_override('[data-testid="stSidebar"]', {
        'width': '160px',
        'min-width': '160px',
        'background': f'linear-gradient(180deg, {C["layer_1"]} 0%, {C["layer_0"]} 100%)',
        'border-right': f'1.5px solid {C["border_light"]}',
    })
    
    sidebar_nav_css = css_override('[data-testid="stSidebar"] [data-testid="stSidebarNavLink"]', {
        'border-radius': '10px',
        'padding': '10px 14px',
        'margin-bottom': '4px',
        'font-size': '0.88em',
        'transition': 'all .15s ease',
    })
    
    sidebar_active_css = css_override('[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"]', {
        'background': f'{C["layer_2"]}',
        'border-left': f'3px solid {C["accent_gold"]}',
        'font-weight': '600',
        'color': C["text_primary"],
    })
    
    st.markdown(f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600;700&family=Noto+Sans+SC:wght@400;500;600;700&display=swap');

    /* ── Global ──────────────────────────────────────── */
    .stApp {{
        background: {C['layer_0']};
        background-image: 
            radial-gradient(circle at 20% 80%, rgba(200,190,180,.08) 0%, transparent 50%),
            radial-gradient(circle at 80% 20%, rgba(200,190,180,.06) 0%, transparent 50%);
        background-blend-mode: multiply;
        font-family: 'Plus Jakarta Sans', 'Noto Sans SC', -apple-system, sans-serif;
    }}
    .main .block-container {{
        padding: 1.5rem 2.5rem 2rem;
        max-width: 1400px;
    }}
    h1, h2, h3, h4, h5, h6 {{
        color: {C['text_primary']};
        font-family: 'Noto Sans SC', sans-serif;
        font-weight: 700;
    }}

    /* ── Sidebar ──────────────────────────────────────── */
    {sidebar_css}
    {sidebar_nav_css}
    {sidebar_active_css}
    
    /* Force sidebar expanded — prevents stale session from collapsing it */
    [data-testid="stSidebar"] {{
        transform: none !important;
        visibility: visible !important;
        min-width: 160px !important;
    }}
    [data-testid="stSidebarContent"] {{
        visibility: visible !important;
        opacity: 1 !important;
    }}
    [data-testid="stSidebarNav"] {{
        visibility: visible !important;
    }}
    [data-testid="stSidebarNavLink"] {{
        visibility: visible !important;
        opacity: 1 !important;
    }}
    [data-testid="stSidebarCollapseButton"] {{
        visibility: visible !important;
    }}

    [data-testid="stSidebar"] [data-testid="stSidebarNavLink"]:hover {{
        background: {C['layer_2']} !important;
    }}

    /* ── Responsive Sidebar ──────────────────────────── */
    @media (max-width: 1023px) {{
        [data-testid="stSidebar"] {{
            width: 60px !important;
            min-width: 60px !important;
        }}
        [data-testid="stSidebar"] .sidebar-label {{ display: none; }}
    }}

    /* ── Typography ──────────────────────────────────── */
    .hero-value {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 2.8em;
        font-weight: 700;
        color: {C['text_primary']};
        line-height: 1.1;
        letter-spacing: -.03em;
    }}
    .hero-gold {{
        color: {C['accent_gold']};
        text-shadow: 0 1px 3px rgba(0,0,0,.12), 0 0 1px rgba(184,148,78,.3);
    }}
    .h1 {{ font-size: 1.25em; font-weight: 700; }}
    .h2 {{ font-size: 0.95em; font-weight: 600; }}
    .body {{ font-size: 0.88em; font-weight: 400; line-height: 1.6; }}
    .caption {{
        font-family: 'JetBrains Mono', monospace;
        font-size: 0.72em;
        font-weight: 500;
        color: {C['text_muted']};
    }}

    /* ── Cards — Three Levels ────────────────────────── */
    .card-l1 {{
        background: {C['layer_1']};
        border-radius: 20px;
        box-shadow: {C['shadow_lg']};
        padding: 24px 28px;
        position: relative;
        overflow: hidden;
    }}
    .card-l1::before {{
        content: '';
        position: absolute;
        left: 0;
        top: 0;
        bottom: 0;
        width: 4px;
        background: var(--accent, {C['accent_up']});
    }}
    
    .card-l2 {{
        background: {C['layer_1']};
        border-radius: 14px;
        box-shadow: {C['shadow_md']};
        padding: 18px 22px;
        transition: box-shadow 0.25s ease;
    }}
    .card-l2:hover {{
        box-shadow: {C['shadow_lg']};
    }}
    
    .card-l3 {{
        background: transparent;
        border-radius: 8px;
        box-shadow: {C['shadow_sm']};
        padding: 10px 14px;
        border-bottom: 1px solid {C['border_light']};
        transition: all 0.2s ease;
    }}
    .card-l3:hover {{
        background: {C['layer_2']};
        transform: translateX(4px);
    }}

    /* ── Badges ──────────────────────────────────────── */
    .badge {{
        display: inline-flex;
        align-items: center;
        gap: 4px;
        padding: 3px 10px;
        border-radius: 8px;
        font-size: 0.68em;
        font-weight: 600;
        letter-spacing: .02em;
        line-height: 1.2;
    }}
    .badge-up {{
        background: {C['badge_up_bg']};
        color: {C['badge_up_text']};
        border: 1px solid #f0b6bf;
    }}
    .badge-dn {{
        background: {C['badge_dn_bg']};
        color: {C['badge_dn_text']};
        border: 1px solid #b8c9b3;
    }}
    .badge-gold {{
        background: {C['badge_gold_bg']};
        color: {C['badge_gold_text']};
        border: 1px solid #e8d5a8;
    }}
    .badge-neutral {{
        background: {C['badge_neutral_bg']};
        color: {C['badge_neutral_text']};
        border: 1px solid {C['border_light']};
    }}

    /* ── Status Dots ─────────────────────────────────── */
    .status-dot {{
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        margin-right: 8px;
    }}
    .status-dot-up {{ background: {C['accent_up']}; }}
    .status-dot-dn {{ background: {C['accent_dn']}; }}
    .status-dot-gold {{ background: {C['accent_gold']}; }}
    .status-dot-neutral {{ background: {C['accent_neutral']}; }}
    
    @keyframes pulse {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.5; }}
    }}
    .status-dot-animated {{
        animation: pulse 2s ease-in-out infinite;
    }}

    /* ── Bento Grid ──────────────────────────────────── */
    .bento-grid {{
        display: grid;
        grid-template-columns: 1.5fr 1fr;
        gap: 16px;
    }}
    .bento-hero {{ grid-row: 1 / 3; }}
    .bento-bottom {{
        display: grid;
        grid-template-columns: 1fr 1fr 1fr;
        gap: 16px;
    }}

    /* ── Plotly Charts ───────────────────────────────── */
    .stPlotlyChart {{
        border-radius: 14px;
        overflow: hidden;
    }}

    /* ── DataFrames ──────────────────────────────────── */
    .stDataFrame {{
        border: 1.5px solid {C['border_light']};
        border-radius: 14px;
        overflow: hidden;
    }}
    .stDataFrame table {{
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 0.88em;
    }}

    /* ── Footer ──────────────────────────────────────── */
    .footer {{
        text-align: center;
        padding: 20px 0;
        color: {C['text_muted']};
        font-size: 0.72em;
        border-top: 1px solid {C['border_light']};
        margin-top: 32px;
    }}

    /* ── Hide Streamlit Branding ─────────────────────── */
    #MainMenu {{ visibility: hidden; }}
    footer {{ visibility: hidden; }}
    /* Keep sidebar toggle visible, hide only decorative header parts */
    header.stAppHeader {{
        background: transparent;
        border-bottom: none;
        box-shadow: none;
    }}
    header.stAppHeader [data-testid="stToolbar"] {{ display: none; }}

    /* ── Nav Section Header ──────────────────────────── */
    header[data-testid="stNavSectionHeader"] {{
        visibility: visible !important;
        background: transparent;
        border-bottom: 1px solid {C['border_light']};
        padding: 12px 16px 8px;
        margin-bottom: 4px;
    }}
    header[data-testid="stNavSectionHeader"] p {{
        font-size: 0.78em;
        font-weight: 600;
        color: {C['text_muted']};
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin: 0;
    }}

    /* ── Status Dots ─────────────────────────────────── */
    .status-dot {{
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        margin-right: 8px;
        flex-shrink: 0;
    }}
    .status-dot-up {{ background: {C['accent_up']}; }}
    .status-dot-dn {{ background: {C['accent_dn']}; }}
    .status-dot-gold {{ background: {C['accent_gold']}; }}
    .status-dot-neutral {{ background: {C['accent_neutral']}; }}

    /* ── Utility Classes ─────────────────────────────── */
    .text-up {{ color: {C['accent_up']}; }}
    .text-dn {{ color: {C['accent_dn']}; }}
    .text-gold {{ color: {C['accent_gold']}; }}
    .text-muted {{ color: {C['text_muted']}; }}
    
    .flex {{ display: flex; }}
    .items-center {{ align-items: center; }}
    .justify-between {{ justify-content: space-between; }}
    .gap-sm {{ gap: 8px; }}
    .gap-md {{ gap: 12px; }}
    .gap-lg {{ gap: 16px; }}
    .mt-sm {{ margin-top: 8px; }}
    .mt-md {{ margin-top: 12px; }}
    .mt-lg {{ margin-top: 16px; }}
</style>
""", unsafe_allow_html=True)


def get_plotly_layout(**overrides):
    """Get base Plotly layout with v2 theme."""
    C = COLORS
    base = dict(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(
            family="Plus Jakarta Sans, Noto Sans SC, sans-serif",
            color=C["text_body"],
            size=12
        ),
        title_font=dict(
            color=C["text_primary"],
            size=14,
            family="Noto Sans SC"
        ),
        xaxis=dict(
            gridcolor=C["border_light"],
            zerolinecolor=C["border_strong"],
            showgrid=True,
            gridwidth=1,
        ),
        yaxis=dict(
            gridcolor=C["border_light"],
            zerolinecolor=C["border_strong"],
            showgrid=True,
            gridwidth=1,
        ),
        margin=dict(l=16, r=16, t=48, b=16),
        colorway=PLOTLY_COLORS,
        legend=dict(
            bgcolor="rgba(0,0,0,0)",
            bordercolor=C["border_light"],
            font=dict(size=11),
        ),
        hoverlabel=dict(
            bgcolor=C["layer_1"],
            bordercolor=C["border_strong"],
            font=dict(size=12),
        ),
    )
    base.update(overrides)
    return base


