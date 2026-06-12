"""pages/overview.py — Bento Grid home overview (v3 Compact + Detail)."""

import streamlit as st
from datetime import datetime
from dashboard.components.kpi import (
    render_hero_card, render_card, render_metric_row,
    render_footer,
)
from dashboard.data.loader import (
    load_account, load_signal, load_factor_scan,
    load_data_freshness, cn_factor,
)
from dashboard.theme import COLORS


def _fmt_time(t):
    """Format time string to short date+time."""
    if not t:
        return ""
    s = str(t)
    # "2026-06-12 11:45" -> "06-12 11:45"
    parts = s.split(" ")
    if len(parts) >= 2:
        date_part = parts[0]  # 2026-06-12
        time_part = parts[1]  # 11:45
        md = date_part[5:]    # 06-12
        hm = time_part[:5]    # 11:45
        return f"{md} {hm}"
    return s


def render():
    account = load_account()
    signal = load_signal()
    scan = load_factor_scan()
    C = COLORS

    # ── Data ──────────────────────────────────────────────────
    tv = account.get("total_value", 0) if account else 0
    tp = account.get("total_pnl", 0) if account else 0
    rp = account.get("realized_pnl", 0) if account else 0
    up = account.get("unrealized_pnl", 0) if account else 0
    cash = account.get("cash", 0) if account else 0
    pc = account.get("position_count", 0) if account else 0
    regime = signal.get("regime_cn", "加载中") if signal else "加载中"
    pos = signal.get("position_ratio", 0) if signal else 0
    strong = scan.get("strong_factors", 0) if scan else 0
    total_f = scan.get("scanned_factors", 0) if scan else 0

    delta_pct = (tp / tv * 100) if tv > 0 else 0
    pnl_icon = "\u25b2" if tp >= 0 else "\u25bc"

    # ── Page CSS ──────────────────────────────────────────────
    st.markdown(f"""
<style>
    .overview-grid {{
        display: grid;
        grid-template-columns: 1fr 1fr;
        gap: 16px;
        margin-bottom: 20px;
    }}
    .overview-full {{ grid-column: 1 / -1; }}
    .stock-table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 0.82em;
    }}
    .stock-table th {{
        text-align: left;
        padding: 6px 8px;
        font-size: 0.72em;
        font-weight: 600;
        color: {C['text_muted']};
        text-transform: uppercase;
        letter-spacing: 0.04em;
        border-bottom: 1px solid {C['border_light']};
    }}
    .stock-table td {{
        padding: 5px 8px;
        border-bottom: 1px solid {C['border_light']};
        color: {C['text_body']};
    }}
    .stock-table tr:last-child td {{ border-bottom: none; }}
    .stock-table .mono {{
        font-family: 'JetBrains Mono', monospace;
        font-weight: 500;
    }}
    .stock-table .name {{ color: {C['text_primary']}; font-weight: 500; }}
    .stock-table .reason {{
        font-size: 0.78em;
        color: {C['text_muted']};
        max-width: 180px;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
    }}
    .stock-table .score {{
        font-family: 'JetBrains Mono', monospace;
        font-weight: 600;
        font-size: 0.85em;
    }}
    .score-bar {{
        display: inline-block;
        height: 3px;
        border-radius: 2px;
        background: {C['accent_up']};
        margin-left: 6px;
        vertical-align: middle;
    }}
    @media (max-width: 1200px) {{
        .overview-grid {{ grid-template-columns: 1fr; }}
    }}
</style>
""", unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════════
    # Row 1: Hero (full width)
    # ══════════════════════════════════════════════════════════
    hero_details = [
        {"label": "已实现盈亏", "value": f"{rp:+,.0f}", "color_key": "accent_up" if rp >= 0 else "accent_dn"},
        {"label": "未实现盈亏", "value": f"{up:+,.0f}", "color_key": "accent_up" if up >= 0 else "accent_dn"},
        {"label": "可用现金", "value": f"{cash:,.0f}", "color_key": "text_primary"},
        {"label": "持仓数量", "value": f"{pc} / 5", "color_key": "text_primary"},
    ]
    hero_html = f'<div class="card-l1" style="--accent:{C["accent_up"] if tp >= 0 else C["accent_dn"]}">'
    hero_html += f'<div style="margin-bottom:14px"><span style="font-size:0.78em;font-weight:600;color:{C["text_muted"]};text-transform:uppercase;letter-spacing:0.05em">\u603b\u8d44\u4ea7</span></div>'
    hero_html += f'<div style="display:flex;align-items:flex-end;gap:20px;flex-wrap:wrap">'
    hero_html += f'<div class="hero-value">\u00a5{tv:,.0f}</div>'
    hero_html += f'<div style="display:flex;align-items:center;gap:10px;padding-bottom:6px">'
    hero_html += f'<span style="font-family:JetBrains Mono,monospace;font-weight:600;font-size:1.1em;color:{C["accent_up"] if tp >= 0 else C["accent_dn"]}">{pnl_icon} {tp:+,.0f}</span>'
    hero_html += f'<span class="badge badge-{"up" if tp >= 0 else "dn"}">{"+" if tp >= 0 else ""}{delta_pct:.2f}%</span>'
    hero_html += '</div></div>'
    hero_html += f'<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;padding-top:14px;margin-top:14px;border-top:1px solid {C["border_light"]}">'
    for d in hero_details:
        val_color = C.get(d["color_key"], C["text_primary"])
        hero_html += f'<div><div style="font-size:0.72em;color:{C["text_muted"]};margin-bottom:3px">{d["label"]}</div>'
        hero_html += f'<div style="font-family:JetBrains Mono,monospace;font-weight:600;color:{val_color}">{d["value"]}</div></div>'
    hero_html += '</div></div>'
    st.markdown(hero_html, unsafe_allow_html=True)

    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════════
    # Row 2: Top选股 (left) + 持仓概览 (right)
    # ══════════════════════════════════════════════════════════
    col_left, col_right = st.columns([3, 2])

    # ── Top 选股 (left) ──────────────────────────────────────
    with col_left:
        top_stocks = signal.get("top_stocks", []) if signal else []

        # Top N selector + sort
        ctrl_cols = st.columns([2, 2, 1])
        with ctrl_cols[0]:
            top_n = st.selectbox("显示数量", [5, 10, 20], index=0, key="top_n_select", label_visibility="collapsed")
        with ctrl_cols[1]:
            sort_by = st.selectbox("排序", ["评分↓", "评分↑", "价格↓", "价格↑"], index=0, key="top_sort", label_visibility="collapsed")
        with ctrl_cols[2]:
            regime_color = C["accent_up"] if regime in ["牛市", "强势"] else C["accent_dn"] if regime in ["熊市", "弱势"] else C["accent_neutral"]
            st.markdown(f'<div style="text-align:right;padding-top:6px"><span class="badge badge-{"up" if regime in ["牛市", "强势"] else "dn" if regime in ["熊市", "弱势"] else "neutral"}">{regime}</span></div>', unsafe_allow_html=True)

        # Sort stocks
        stocks = list(top_stocks[:top_n]) if top_stocks else []
        if sort_by == "评分↓":
            stocks.sort(key=lambda x: x.get("score", 0), reverse=True)
        elif sort_by == "评分↑":
            stocks.sort(key=lambda x: x.get("score", 0))
        elif sort_by == "价格↓":
            stocks.sort(key=lambda x: x.get("close", 0), reverse=True)
        elif sort_by == "价格↑":
            stocks.sort(key=lambda x: x.get("close", 0))

        max_score = max((s.get("score", 0) for s in stocks), default=1) or 1

        table_html = '<table class="stock-table">'
        table_html += '<tr><th>#</th><th>代码</th><th>名称</th><th style="text-align:right">价格</th><th style="text-align:right">评分</th><th style="text-align:right">权重</th></tr>'
        for i, s in enumerate(stocks):
            rank = s.get("rank", i + 1)
            code = s.get("code", "")
            name = s.get("name", code)
            close = s.get("close", 0)
            score = s.get("score", 0)
            weight = s.get("weight", 0)
            bar_w = int(score / max_score * 40)
            # Highlight if held
            held_codes = [p["code"] for p in (account.get("positions", []) if account else [])]
            held_mark = "  " if code in held_codes else ""

            table_html += f'<tr>'
            table_html += f'<td style="font-weight:700;color:{C["accent_gold"]};width:28px">{rank}</td>'
            table_html += f'<td class="mono">{code}</td>'
            table_html += f'<td class="name">{held_mark}{name}</td>'
            table_html += f'<td class="mono" style="text-align:right">{close:.2f}</td>'
            table_html += f'<td style="text-align:right"><span class="score" style="color:{C["accent_up"]}">{score:.4f}</span><span class="score-bar" style="width:{bar_w}px"></span></td>'
            table_html += f'<td class="mono" style="text-align:right;color:{C["text_muted"]}">{weight:.1%}</td>'
            table_html += f'</tr>'
        table_html += '</table>'

        if not stocks:
            table_html = f'<div style="text-align:center;padding:24px;color:{C["text_muted"]}">暂无选股数据</div>'

        render_card(f'  Top {top_n} 选股 <span style="font-size:0.72em;color:{C["text_muted"]}">{signal.get("date", "")}</span>', table_html)

    # ── 持仓概览 (right) ─────────────────────────────────────
    with col_right:
        positions = account.get("positions", []) if account else []
        pos_body = ""
        if positions:
            pos_body = '<table class="stock-table">'
            pos_body += '<tr><th>代码</th><th>名称</th><th style="text-align:right">盈亏</th><th style="text-align:right">收益率</th></tr>'
            for p in positions:
                code = p.get("code", "")
                name = p.get("name", code)
                pnl = p.get("pnl", 0)
                pnl_pct = p.get("pnl_pct", 0)
                color = C["accent_up"] if pnl >= 0 else C["accent_dn"]
                icon = "\u25b2" if pnl >= 0 else "\u25bc"

                pos_body += f'<tr>'
                pos_body += f'<td class="mono">{code}</td>'
                pos_body += f'<td class="name">{name}</td>'
                pos_body += f'<td class="mono" style="text-align:right;color:{color}">{pnl:+,.0f}</td>'
                pos_body += f'<td class="mono" style="text-align:right;color:{color}">{icon} {pnl_pct:+.2f}%</td>'
                pos_body += f'</tr>'
            pos_body += '</table>'
        else:
            pos_body = f'<div style="text-align:center;padding:24px;color:{C["text_muted"]}">暂无持仓</div>'

        # Market value summary at top
        mv = account.get("total_market_value", 0) if account else 0
        pos_summary = f'<div style="display:flex;gap:16px;margin-bottom:10px;padding-bottom:8px;border-bottom:1px solid {C["border_light"]}">'
        pos_summary += f'<div><span style="font-size:0.72em;color:{C["text_muted"]}">市值</span> <span class="mono" style="font-weight:600">{mv:,.0f}</span></div>'
        pos_summary += f'<div><span style="font-size:0.72em;color:{C["text_muted"]}">现金</span> <span class="mono" style="font-weight:600">{cash:,.0f}</span></div>'
        pos_summary += '</div>'

        render_card(f'  持仓概览 <span style="font-size:0.72em;color:{C["text_muted"]}">{pc}只</span>', pos_summary + pos_body)

    st.markdown('<div style="height:16px"></div>', unsafe_allow_html=True)

    # ══════════════════════════════════════════════════════════
    # Row 3: 最近交易 (left) + 系统状态 (right)
    # ══════════════════════════════════════════════════════════
    col_trade, col_sys = st.columns([3, 2])

    # ── 最近交易 (left) ──────────────────────────────────────
    with col_trade:
        trades = account.get("trades", []) if account else []
        trade_body = ""
        if trades:
            # Show last 15 trades, newest first
            recent = trades[-15:]
            recent.reverse()

            trade_body = '<table class="stock-table">'
            trade_body += '<tr><th>时间</th><th>代码</th><th>名称</th><th>操作</th><th style="text-align:right">价格</th><th style="text-align:right">数量</th><th>原因 / 评分</th><th style="text-align:right">盈亏</th></tr>'
            for t in recent:
                is_buy = t.get("action") == "BUY"
                action_text = "买入" if is_buy else "卖出"
                action_color = C["accent_up"] if is_buy else C["accent_dn"]
                pnl = t.get("pnl")
                pnl_pct = t.get("pnl_pct")
                reason = t.get("reason", "")
                score = t.get("score")
                time_str = _fmt_time(t.get("time", ""))
                code = t.get("code", "")
                name = t.get("name", code)
                price = t.get("price", 0)
                qty = t.get("qty", 0)

                # Format reason + score
                reason_html = ""
                if reason:
                    reason_html = f'<span class="reason" title="{reason}">{reason}</span>'
                if score is not None:
                    reason_html += f' <span class="score" style="color:{C["accent_gold"]};font-size:0.78em">{score:.1f}</span>'

                # Format PnL
                pnl_html = ""
                if pnl is not None and not is_buy:
                    pnl_color = C["accent_up"] if pnl >= 0 else C["accent_dn"]
                    pnl_html = f'<span class="mono" style="color:{pnl_color};font-size:0.82em">{pnl:+,.0f}</span>'
                    if pnl_pct is not None:
                        pnl_html += f' <span style="color:{pnl_color};font-size:0.72em">({pnl_pct:+.1f}%)</span>'

                trade_body += f'<tr>'
                trade_body += f'<td style="font-size:0.78em;color:{C["text_muted"]};white-space:nowrap">{time_str}</td>'
                trade_body += f'<td class="mono">{code}</td>'
                trade_body += f'<td class="name">{name}</td>'
                trade_body += f'<td><span class="badge badge-{"up" if is_buy else "dn"}" style="font-size:0.75em">{action_text}</span></td>'
                trade_body += f'<td class="mono" style="text-align:right">{price:.2f}</td>'
                trade_body += f'<td class="mono" style="text-align:right">{qty:,}</td>'
                trade_body += f'<td>{reason_html}</td>'
                trade_body += f'<td style="text-align:right">{pnl_html}</td>'
                trade_body += f'</tr>'
            trade_body += '</table>'
        else:
            trade_body = f'<div style="text-align:center;padding:24px;color:{C["text_muted"]}">暂无交易记录</div>'

        render_card(f'  最近交易 <span style="font-size:0.72em;color:{C["text_muted"]}">{len(trades)}笔</span>', trade_body)

    # ── 系统状态 (right) ─────────────────────────────────────
    with col_sys:
        # Factor + System Health combined
        factor_pct = (strong / total_f * 100) if total_f > 0 else 0
        factor_body = f'<div style="display:flex;align-items:baseline;gap:8px;margin-bottom:8px">'
        factor_body += f'<span style="font-family:JetBrains Mono,monospace;font-size:1.6em;font-weight:700;color:{C["text_primary"]}">{strong}</span>'
        factor_body += f'<span style="font-size:0.82em;color:{C["text_muted"]}>/{total_f} 有效因子</span></div>'
        factor_body += f'<div style="height:3px;background:{C["layer_2"]};border-radius:2px;overflow:hidden;margin-bottom:12px">'
        factor_body += f'<div style="width:{factor_pct}%;height:100%;background:{C["accent_up"]};border-radius:2px"></div></div>'

        # Selected factors
        sel_factors = signal.get("selected_factors", []) if signal else []
        if sel_factors:
            factor_body += f'<div style="font-size:0.72em;color:{C["text_muted"]};margin-bottom:6px">当前选用因子</div>'
            factor_body += '<div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:12px">'
            for f_name in sel_factors:
                factor_body += f'<span class="badge badge-gold" style="font-size:0.72em">{cn_factor(f_name)}</span>'
            factor_body += '</div>'

        # System health
        factor_body += f'<div style="font-size:0.72em;color:{C["text_muted"]};margin-bottom:6px;padding-top:8px;border-top:1px solid {C["border_light"]}">数据状态</div>'
        freshness = load_data_freshness()
        for f in freshness[:4]:
            if f["status"] == "fresh":
                dot, status, badge = "up", "正常", "up"
            elif f["status"] == "stale":
                dot, status, badge = "gold", f'{f.get("age_hours", 0):.0f}h前', "gold"
            else:
                dot, status, badge = "dn", "缺失", "dn"
            factor_body += f'<div style="display:flex;align-items:center;gap:6px;padding:3px 0">'
            factor_body += f'<span class="status-dot status-dot-{dot}"></span>'
            factor_body += f'<span style="flex:1;font-size:0.82em;color:{C["text_body"]}">{f["desc"]}</span>'
            factor_body += f'<span class="badge badge-{badge}" style="font-size:0.7em">{status}</span></div>'

        render_card('  系统状态', factor_body)

    # ── Footer ────────────────────────────────────────────────
    render_footer(f'更新: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | A股因子交易系统 v3')
