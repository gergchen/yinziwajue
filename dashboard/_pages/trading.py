"""pages/trading.py — Signal & Trading page (v2 Editorial)."""

import streamlit as st
from dashboard.components.kpi import render_metric_row, render_card, render_footer
from dashboard.data.loader import load_signal, load_account
from dashboard.theme import COLORS


def render():
    signal = load_signal()
    account = load_account()
    trades = account.get("trades", []) if account else []
    C = COLORS
    
    # ── Metrics Row ───────────────────────────────────────────
    buy_count = sum(1 for t in trades if t.get("action") == "BUY") if trades else 0
    sell_count = sum(1 for t in trades if t.get("action") == "SELL") if trades else 0
    total_pnl = sum(t.get("pnl", 0) for t in trades if t.get("pnl") is not None) if trades else 0
    win_count = sum(1 for t in trades if t.get("pnl", 0) > 0) if trades else 0
    win_rate = win_count / sell_count * 100 if sell_count > 0 else 0
    
    render_metric_row([
        {"label": "总交易次数", "value": f"{len(trades)}", "delta": f"买{buy_count} / 卖{sell_count}"},
        {"label": "累计盈亏", "value": f"{total_pnl:+,.0f}", "color_key": "accent_up" if total_pnl >= 0 else "accent_dn"},
        {"label": "胜率", "value": f"{win_rate:.1f}%"},
        {"label": "当前持仓", "value": f"{account.get('position_count', 0)}", "delta": "/ 5"},
    ])
    
    st.markdown("")
    
    # ── Signal Card ───────────────────────────────────────────
    if signal:
        regime = signal.get("regime_cn", "")
        regime_color = C["accent_up"] if regime in ["牛市", "强势"] else C["accent_dn"] if regime in ["熊市", "弱势"] else C["accent_neutral"]
        
        sig_body = f'<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:12px;margin-bottom:16px">'
        sig_body += f'<div style="padding:10px 12px;background:{C["layer_2"]};border-radius:8px"><div style="font-size:0.68em;color:{C["text_muted"]};margin-bottom:4px">信号日期</div><div style="font-family:JetBrains Mono,monospace;font-weight:600;color:{C["text_primary"]}">{signal.get("date","")}</div></div>'
        sig_body += f'<div style="padding:10px 12px;background:{C["layer_2"]};border-radius:8px"><div style="font-size:0.68em;color:{C["text_muted"]};margin-bottom:4px">市场状态</div><div style="font-weight:700;color:{regime_color}">{regime}</div></div>'
        sig_body += f'<div style="padding:10px 12px;background:{C["layer_2"]};border-radius:8px"><div style="font-size:0.68em;color:{C["text_muted"]};margin-bottom:4px">建议仓位</div><div style="font-family:JetBrains Mono,monospace;font-weight:700;color:{C["text_primary"]}">{signal.get("position_ratio",0)*100:.0f}%</div></div>'
        sig_body += '</div>'
        
        # Show signal generation timestamp
        generated_at = signal.get("generated_at", "")
        if generated_at:
            sig_body += f'<div style="font-size:0.68em;color:{C["text_muted"]};margin-bottom:12px">生成时间: {generated_at}</div>'
        
        if signal.get("top_stocks"):
            sig_body += f'<div style="font-size:0.72em;color:{C["text_muted"]};margin-bottom:8px">TOP 5 选股</div>'
            for i, s in enumerate(signal["top_stocks"][:5]):
                score = s.get("score", 0)
                badge = "up" if score > 0 else "dn"
                stock_display = f'{s.get("code","")} {s.get("name","")}'.strip()
                sig_body += f'<div class="card-l3" style="display:flex;align-items:center;gap:10px;margin-bottom:4px">'
                sig_body += f'<span style="font-size:0.72em;font-weight:700;color:{C["accent_gold"]};width:24px">#{i+1}</span>'
                sig_body += f'<span style="flex:1;font-weight:600;color:{C["text_primary"]};font-family:JetBrains Mono,monospace">{stock_display}</span>'
                sig_body += f'<span style="font-size:0.85em;color:{C["text_body"]}">{s.get("close",0):.2f}</span>'
                sig_body += f'<span class="badge badge-{badge}">{score:.4f}</span></div>'
        
        render_card("  最新选股信号", sig_body)
    else:
        st.info("暂无信号数据")
    
    st.markdown("")
    
    # ── Trade History ─────────────────────────────────────────
    trade_body = ""
    if trades:
        for t in trades[-15:]:
            is_buy = t.get("action") == "BUY"
            action = "买入" if is_buy else "卖出"
            icon = " " if is_buy else " "
            pnl = t.get("pnl")
            pnl_str = pnl if (pnl is not None and not is_buy) else None
            
            # Format time as MM-DD HH:MM
            raw_time = t.get("time", "")
            time_display = ""
            if raw_time and len(raw_time) >= 16:
                # "2026-06-12 11:45" -> "06-12 11:45"
                time_display = raw_time[5:16]
            elif raw_time:
                time_display = raw_time
            
            # Reason / score
            reason = t.get("reason", "")
            score_val = t.get("score")
            reason_text = reason if reason else ""
            if score_val is not None:
                score_str = f"评分{score_val:.1f}"
                reason_text = f"{reason_text}({score_str})" if reason_text else score_str
            
            trade_body += f'<div class="card-l3" style="display:flex;align-items:center;gap:10px;margin-bottom:4px">'
            trade_body += f'<span style="font-size:1em">{icon}</span>'
            # Time
            if time_display:
                trade_body += f'<span style="font-size:0.72em;color:{C["text_muted"]};font-family:JetBrains Mono,monospace;min-width:72px">{time_display}</span>'
            # Code + Name
            code = t.get("code", "")
            name = t.get("name", "")
            label = f"{code} {name}".strip() if name and name != code else code
            trade_body += f'<span style="font-weight:500;color:{C["text_primary"]};font-family:JetBrains Mono,monospace;min-width:100px">{label}</span>'
            # Action badge
            trade_body += f'<span class="badge badge-{"up" if is_buy else "dn"}">{action}</span>'
            # Price
            price = t.get("price", 0)
            trade_body += f'<span style="font-size:0.78em;color:{C["text_body"]};font-family:JetBrains Mono,monospace">{price:.2f}</span>'
            # Qty
            trade_body += f'<span style="font-size:0.78em;color:{C["text_muted"]};font-family:JetBrains Mono,monospace">{t.get("qty",0)}股</span>'
            # Reason / score
            if reason_text:
                trade_body += f'<span style="font-size:0.68em;color:{C["text_muted"]};max-width:140px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="{reason_text}">{reason_text}</span>'
            # PnL
            if pnl_str is not None:
                pnl_color = C["accent_up"] if pnl_str >= 0 else C["accent_dn"]
                trade_body += f'<span style="font-family:JetBrains Mono,monospace;font-weight:600;font-size:0.85em;color:{pnl_color}">{pnl_str:+,.0f}</span>'
            trade_body += '</div>'
        
        render_card("  交易记录", trade_body, action="查看全部")
    else:
        st.info("暂无交易记录")
    
    render_footer(f'更新: {__import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | 信号与交易')
