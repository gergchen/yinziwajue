"""pages/monitor.py — Real-time monitoring dashboard (v2 Editorial)."""

import streamlit as st
import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path
import numpy as np
from dashboard.theme import COLORS
from dashboard.components.kpi import render_card, render_footer

PROJECT_ROOT = Path(__file__).parent.parent.parent
C = COLORS


def _fetch_price(code):
    prefix = "sh" if code.startswith("6") else "sz"
    url = f"http://qt.gtimg.cn/q={prefix}{code}"
    try:
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "Mozilla/5.0")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = resp.read().decode("gbk", errors="replace")
        parts = data.split("~")
        if len(parts) > 33 and parts[3]:
            price = float(parts[3])
            if price > 0:
                return {
                    "name": parts[1], "price": price,
                    "prev_close": float(parts[4]) if parts[4] else price,
                    "open": float(parts[5]) if parts[5] else price,
                    "volume": float(parts[6]) if parts[6] else 0,
                    "amount": float(parts[37]) if len(parts) > 37 and parts[37] else 0,
                    "high": float(parts[33]) if parts[33] else price,
                    "low": float(parts[34]) if parts[34] else price,
                    "chg_pct": float(parts[32]) if parts[32] else 0,
                    "turnover": float(parts[38]) if len(parts) > 38 and parts[38] else 0,
                }
    except Exception:
        pass
    return None


def _fetch_5min_bars(code, count=48):
    prefix = "sh" if code.startswith("6") else "sz"
    url = f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={prefix}{code}&scale=5&ma=no&datalen={count}"
    try:
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "Mozilla/5.0")
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []


def _compute_rsi(closes, period=14):
    if len(closes) < period + 1:
        return 50.0
    deltas = np.diff(closes)
    gains = np.where(deltas > 0, deltas, 0)
    losses = np.where(deltas < 0, -deltas, 0)
    avg_gain = float(np.mean(gains[-period:]))
    avg_loss = float(np.mean(losses[-period:]))
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 1)


def _compute_vwap(bars):
    if not bars:
        return 0
    total_amount = sum(float(b.get("close", 0)) * float(b.get("volume", 0)) for b in bars)
    total_vol = sum(float(b.get("volume", 0)) for b in bars)
    return round(total_amount / total_vol, 3) if total_vol > 0 else 0


def _detect_t_signal(rsi, vwap_dev, vol_spike, held_qty):
    if held_qty <= 0:
        return None
    t_qty = max(int(held_qty * 0.25 / 100) * 100, 100)
    if t_qty > held_qty:
        t_qty = held_qty
    buy_score = (1 if rsi < 30 else 0) + (1 if vwap_dev < -2 else 0) + (1 if vol_spike else 0)
    if buy_score >= 2:
        return {"action": "T_BUY", "qty": t_qty, "score": buy_score, "rsi": rsi, "vwap_dev": vwap_dev}
    sell_score = (1 if rsi > 70 else 0) + (1 if vwap_dev > 2 else 0) + (1 if vol_spike else 0)
    if sell_score >= 2:
        return {"action": "T_SELL", "qty": t_qty, "score": sell_score, "rsi": rsi, "vwap_dev": vwap_dev}
    return None


def _load_account():
    path = PROJECT_ROOT / "paper_account.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"cash": 0, "positions": {}}


def _load_signal():
    path = PROJECT_ROOT / "reports" / "latest_signal.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _is_trading_hours():
    now = datetime.now()
    if now.weekday() >= 5:
        return False
    t = now.hour * 100 + now.minute
    return (925 <= t <= 1135) or (1255 <= t <= 1505)


def render():
    trading = _is_trading_hours()
    account = _load_account()
    signal = _load_signal()
    regime = signal.get("regime_cn", "未知") if signal else "未知"
    regime_color = C["accent_up"] if regime in ["牛市", "强势"] else C["accent_dn"] if regime in ["熊市", "弱势"] else C["accent_neutral"]

    # ── Status Bar ────────────────────────────────────────────
    status = "  交易中" if trading else "  已收盘"
    status_color = C["accent_up"] if trading else C["text_muted"]
    st.markdown(f'<div style="text-align:center;padding:8px;color:{status_color};font-size:0.88em;font-weight:600">{status} | {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</div>', unsafe_allow_html=True)

    # ── Positions ─────────────────────────────────────────────
    positions = account.get("positions", {})
    if not positions:
        st.info("暂无持仓")
        return

    all_t_signals = []
    
    st.markdown(f"""
<div class="card-l2" style="margin-bottom:16px">
    <div style="margin-bottom:14px">
        <span style="font-size:0.95em;font-weight:600;color:{C["text_primary"]}">  持仓实时监控</span>
    </div>
""", unsafe_allow_html=True)

    for code, pos in positions.items():
        qty = pos.get("qty", 0)
        cost = pos.get("cost", 0)
        name = pos.get("name", code)

        price_data = _fetch_price(code)
        if not price_data:
            price_data = {"price": cost, "chg_pct": 0, "high": cost, "low": cost, "name": name}

        price = price_data["price"]
        chg_pct = price_data.get("chg_pct", 0)
        pnl = (price - cost) * qty
        pnl_pct = (price / cost - 1) * 100 if cost > 0 else 0
        is_profit = pnl >= 0
        pnl_color = C["accent_up"] if is_profit else C["accent_dn"]

        bars = _fetch_5min_bars(code)
        closes = [float(b.get("close", 0)) for b in bars] if bars else []
        rsi = _compute_rsi(closes)
        vwap = _compute_vwap(bars)
        vwap_dev = ((price - vwap) / vwap * 100) if vwap > 0 else 0

        rsi_color = C["accent_dn"] if rsi > 70 else (C["accent_up"] if rsi < 30 else C["text_muted"])

        t_sig = _detect_t_signal(rsi, vwap_dev, False, qty)
        if t_sig:
            t_sig["code"] = code
            t_sig["name"] = price_data.get("name", name)
            t_sig["price"] = price
            all_t_signals.append(t_sig)

        # Render holding row
        html = f'<div style="padding:12px 0;border-bottom:1px solid {C["border_light"]}">'
        html += f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">'
        html += f'<span style="font-weight:700;font-size:1.05em;color:{C["text_primary"]}">{code}</span>'
        html += f'<span style="color:{C["text_muted"]}>{price_data.get("name", name)}</span>'
        html += f'<span style="color:{C["text_muted"]};font-size:0.85em">{qty}股</span>'
        html += '</div>'
        html += f'<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:12px">'
        
        # Price/Cost
        html += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">现价 / 成本</div>'
        html += f'<div style="font-family:JetBrains Mono,monospace;font-weight:700">¥{price:.2f} <span style="color:{C["text_muted"]};font-weight:400">/ ¥{cost:.2f}</span></div></div>'
        
        # Change
        html += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">涨跌幅</div>'
        html += f'<div style="font-family:JetBrains Mono,monospace;font-weight:700;color:{pnl_color}">{chg_pct:+.2f}%</div></div>'
        
        # PnL
        html += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">盈亏</div>'
        html += f'<div style="font-family:JetBrains Mono,monospace;font-weight:700;color:{pnl_color}">¥{pnl:+,.0f} ({pnl_pct:+.2f}%)</div></div>'
        
        # RSI
        html += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">RSI(5m)</div>'
        html += f'<div style="font-family:JetBrains Mono,monospace;font-weight:700;color:{rsi_color}">{rsi:.1f}</div></div>'
        
        html += '</div>'
        
        # Second row
        html += f'<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:8px">'
        html += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">VWAP偏离</div>'
        html += f'<div style="font-family:JetBrains Mono,monospace;font-weight:600">{vwap_dev:+.2f}%</div></div>'
        html += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">日高 / 日低</div>'
        html += f'<div style="font-family:JetBrains Mono,monospace;font-size:0.85em">{price_data.get("high",0):.2f} / {price_data.get("low",0):.2f}</div></div>'
        html += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">成交额</div>'
        html += f'<div style="font-family:JetBrains Mono,monospace;font-size:0.85em">{price_data.get("amount",0)/10000:.0f}万</div></div>'
        html += '</div>'
        html += '</div>'
        
        st.markdown(html, unsafe_allow_html=True)

    st.markdown("</div>", unsafe_allow_html=True)

    # ── T-Signals ─────────────────────────────────────────────
    st.markdown("")
    
    sig_body = ""
    if all_t_signals:
        for sig in all_t_signals:
            is_buy = sig["action"] == "T_BUY"
            color = C["accent_up"] if is_buy else C["accent_dn"]
            label = "⬆ 低吸买入" if is_buy else "⬆ 高抛卖出"
            
            sig_body += f'<div style="background:{color}11;border:1px solid {color}44;border-radius:8px;padding:12px 16px;margin-bottom:8px">'
            sig_body += f'<div style="display:flex;justify-content:space-between;align-items:center">'
            sig_body += f'<div><span style="font-weight:800;font-size:1.05em;color:{color}">{label}</span>'
            sig_body += f'<span style="margin-left:12px;font-weight:700;color:{C["text_primary"]}">{sig["code"]} {sig["name"]}</span>'
            sig_body += f'<span style="margin-left:8px;color:{C["text_muted"]}">¥{sig["price"]:.2f}</span></div>'
            sig_body += f'<div style="display:flex;gap:16px;font-size:0.85em;color:{C["text_body"]}">'
            sig_body += f'<span>RSI: <b>{sig["rsi"]:.1f}</b></span>'
            sig_body += f'<span>VWAP: <b>{sig["vwap_dev"]:+.2f}%</b></span>'
            sig_body += f'<span>数量: <b>{sig["qty"]}股</b></span>'
            sig_body += f'<span>置信度: <b>{sig["score"]}/3</b></span>'
            sig_body += '</div></div></div>'
    else:
        sig_body = f'<div style="text-align:center;padding:20px;color:{C["text_muted"]}">暂无做T信号 — 等待 RSI 超买/超卖 + 量能突变条件触发</div>'
    
    render_card("  做T信号", sig_body)

    # ── Signal Summary + Risk ─────────────────────────────────
    st.markdown("")
    col1, col2 = st.columns(2)
    
    with col1:
        sig_summary_body = ""
        if signal:
            top5 = signal.get("top_stocks", [])[:5]
            if top5:
                for i, s in enumerate(top5):
                    score = s.get("score", 0)
                    badge = "up" if score >= 0.7 else ("gold" if score >= 0.5 else "neutral")
                    tier = "强势" if score >= 0.7 else ("中性" if score >= 0.5 else "弱势")
                    sig_summary_body += f'<div style="display:flex;justify-content:space-between;align-items:center;padding:6px 0;border-bottom:1px solid {C["border_light"]}">'
                    sig_summary_body += f'<span style="color:{C["text_primary"]}">#{i+1} <b>{s.get("code","")}</b> {s.get("name","")}</span>'
                    sig_summary_body += f'<span><span class="badge badge-{badge}">{tier}</span> <span style="font-family:JetBrains Mono,monospace;font-size:0.85em;color:{C["text_muted"]}">{score:.4f}</span></span></div>'
            else:
                sig_summary_body = f'<div style="text-align:center;padding:16px;color:{C["text_muted"]}">暂无信号</div>'
        else:
            sig_summary_body = f'<div style="text-align:center;padding:16px;color:{C["text_muted"]}">暂无信号</div>'
        
        render_card("  今日信号摘要", sig_summary_body)
    
    with col2:
        risk_body = f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">'
        risk_body += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">市场环境</div><div style="font-weight:700;color:{regime_color}">{regime}</div></div>'
        risk_body += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">建议最大仓位</div><div style="font-weight:700;color:{C["text_primary"]}">{signal.get("position_ratio",0.7)*100:.0f}%</div></div>'
        risk_body += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">持仓数量</div><div style="font-weight:700;color:{C["text_primary"]}">{len(positions)}只</div></div>'
        risk_body += f'<div><div style="font-size:0.68em;color:{C["text_muted"]}">今日信号</div><div style="font-weight:700;color:{C["text_primary"]}">{len(signal.get("top_stocks",[]))}只</div></div>'
        risk_body += '</div>'
        render_card("  风控状态", risk_body)

    # ── Auto-refresh ──────────────────────────────────────────
    if trading:
        time.sleep(10)
        st.rerun()

    render_footer(f'更新: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | 实时监控')

