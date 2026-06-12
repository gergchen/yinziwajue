"""pages/backtest.py — Backtest Report page (v2 Editorial + Manual Backtest)."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import subprocess
import json
from pathlib import Path
from datetime import datetime
from dashboard.components.kpi import render_metric_row, render_card, render_footer
from dashboard.theme import COLORS, get_plotly_layout

REPORTS_DIR = Path(r"d:\claude\yinziwajue\reports")


def load_backtest_data():
    """Load latest backtest results."""
    bt_file = REPORTS_DIR / "backtest_latest.json"
    if bt_file.exists():
        with open(bt_file, "r", encoding="utf-8") as f:
            return json.load(f)
    
    # Try to load from paper account
    paper_file = Path(r"d:\claude\yinziwajue\paper_account.json")
    if paper_file.exists():
        with open(paper_file, "r", encoding="utf-8") as f:
            account = json.load(f)
            trades = account.get("trades", [])
            if trades:
                # Calculate basic stats from trades
                buy_trades = [t for t in trades if t.get("action") == "BUY"]
                sell_trades = [t for t in trades if t.get("action") == "SELL"]
                total_pnl = sum(t.get("pnl", 0) for t in sell_trades if t.get("pnl"))
                win_count = sum(1 for t in sell_trades if t.get("pnl", 0) > 0)
                
                return {
                    "total_trades": len(trades),
                    "buy_count": len(buy_trades),
                    "sell_count": len(sell_trades),
                    "total_pnl": total_pnl,
                    "win_rate": win_count / len(sell_trades) * 100 if sell_trades else 0,
                    "trades": trades[-20:],
                }
    
    return None


def run_backtest(start_date, end_date, factors, top_n):
    """Run a backtest with specified parameters."""
    st.info("正在运行回测...")
    
    # Build command
    cmd = [
        "python", "main.py", "scan",
        "--start", start_date,
        "--end", end_date,
    ]
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=r"D:\claude\yinziwajue",
            timeout=120,
            encoding="utf-8",
            errors="replace",
        )
        
        if result.returncode == 0:
            st.success("回测完成！")
            return True, result.stdout
        else:
            st.error(f"回测失败: {result.stderr[:500]}")
            return False, result.stderr
    except subprocess.TimeoutExpired:
        st.error("回测超时（120秒）")
        return False, "超时"
    except Exception as e:
        st.error(f"回测错误: {str(e)}")
        return False, str(e)


def render():
    C = COLORS
    
    # ── Manual Backtest Controls ──────────────────────────────
    st.markdown(f"""
<div class="card-l2" style="margin-bottom:16px">
    <div style="margin-bottom:14px">
        <span style="font-size:0.95em;font-weight:600;color:{C["text_primary"]}">  手动回测</span>
    </div>
""", unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns(3)
    with col1:
        start_date = st.date_input("开始日期", value=datetime(2025, 1, 1), key="bt_start")
    with col2:
        end_date = st.date_input("结束日期", value=datetime.now(), key="bt_end")
    with col3:
        top_n = st.slider("选股数量", 3, 10, 5, key="bt_top_n")
    
    # Factor selection
    factor_options = [
        "momentum_20", "momentum_60", "rsi_14", "bollinger_pos",
        "volatility_20", "efficiency_ratio", "volume_ratio", "turnover_rate",
        "mean_reversion_20", "close_position"
    ]
    selected_factors = st.multiselect("选择因子", factor_options, default=factor_options[:5], key="bt_factors")
    
    if st.button("▶ 运行回测", type="primary", key="run_bt"):
        if selected_factors:
            success, output = run_backtest(
                start_date.strftime("%Y%m%d"),
                end_date.strftime("%Y%m%d"),
                selected_factors,
                top_n
            )
            if success:
                st.code(output[:2000])
        else:
            st.warning("请选择至少一个因子")
    
    st.markdown("</div>", unsafe_allow_html=True)
    
    # ── Load and Display Results ──────────────────────────────
    bt = load_backtest_data()
    
    if bt:
        # Metrics
        if "annual_return" in bt:
            annual_ret = bt.get("annual_return", 0) * 100
            sharpe = bt.get("sharpe_ratio", 0)
            max_dd = bt.get("max_drawdown", 0) * 100
            win_rate = bt.get("win_rate", 0) * 100
            
            render_metric_row([
                {"label": "年化收益", "value": f"{annual_ret:+.2f}%", "color_key": "accent_up" if annual_ret >= 0 else "accent_dn"},
                {"label": "Sharpe比率", "value": f"{sharpe:.2f}", "color_key": "accent_up" if sharpe > 1 else "text_primary"},
                {"label": "最大回撤", "value": f"{max_dd:.2f}%", "color_key": "accent_dn"},
                {"label": "胜率", "value": f"{win_rate:.1f}%"},
            ])
        else:
            total_pnl = bt.get("total_pnl", 0)
            render_metric_row([
                {"label": "总交易", "value": f"{bt.get('total_trades', 0)}"},
                {"label": "买入", "value": f"{bt.get('buy_count', 0)}"},
                {"label": "卖出", "value": f"{bt.get('sell_count', 0)}"},
                {"label": "累计盈亏", "value": f"{total_pnl:+,.0f}", "color_key": "accent_up" if total_pnl >= 0 else "accent_dn"},
            ])
        
        st.markdown("")
        
        # Equity Curve
        if bt.get("equity_curve"):
            df = pd.DataFrame(bt["equity_curve"])
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["equity"], mode="lines", name="策略净值",
                line=dict(color=C["accent_up"], width=2),
                fill="tozeroy", fillcolor="rgba(196,30,58,0.1)"
            ))
            fig.update_layout(**get_plotly_layout())
            fig.update_layout(height=400, showlegend=False)
            st.plotly_chart(fig, use_container_width=True)
        
        st.markdown("")
        
        # Trade List
        if bt.get("trades"):
            trade_body = ""
            for t in bt["trades"][-15:]:
                pnl = t.get("pnl")
                is_buy = t.get("action") == "BUY"
                trade_body += f'<div class="card-l3" style="display:flex;align-items:center;gap:10px;margin-bottom:4px">'
                trade_body += f'<span style="font-size:1em">{" " if is_buy else " "}</span>'
                trade_body += f'<span style="flex:1;font-weight:500;color:{C["text_primary"]}">{t.get("code", t.get("name",""))}</span>'
                trade_body += f'<span style="font-size:0.78em;color:{C["text_muted"]};font-family:JetBrains Mono,monospace">{t.get("date", t.get("time",""))}</span>'
                trade_body += f'<span class="badge badge-{"up" if is_buy else "dn"}">{"买入" if is_buy else "卖出"}</span>'
                if pnl is not None:
                    color = C["accent_up"] if pnl >= 0 else C["accent_dn"]
                    trade_body += f'<span style="font-family:JetBrains Mono,monospace;font-weight:600;color:{color}">{pnl:+,.0f}</span>'
                trade_body += '</div>'
            render_card("  交易记录", trade_body)
    else:
        st.info("暂无回测数据，请运行回测或等待交易记录")
    
    # ── Quick Analysis ────────────────────────────────────────
    st.markdown("")
    
    st.markdown(f"""
<div class="card-l2" style="margin-bottom:16px">
    <div style="margin-bottom:14px">
        <span style="font-size:0.95em;font-weight:600;color:{C["text_primary"]}">  快速分析</span>
    </div>
""", unsafe_allow_html=True)
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("  运行因子分析", key="run_factor_analysis"):
            with st.spinner("正在分析因子..."):
                try:
                    result = subprocess.run(
                        ["python", "analyze_factors.py"],
                        capture_output=True, text=True,
                        cwd=r"D:\claude\yinziwajue",
                        timeout=60, encoding="utf-8", errors="replace"
                    )
                    if result.returncode == 0:
                        st.code(result.stdout[:3000])
                    else:
                        st.error(result.stderr[:500])
                except Exception as e:
                    st.error(f"分析失败: {str(e)}")
    
    with col2:
        if st.button("  查看因子归因", key="bt_run_attribution"):
            with st.spinner("正在加载归因数据..."):
                from dashboard.data.loader import load_factor_attribution
                attr = load_factor_attribution()
                if attr:
                    st.json(attr)
                else:
                    st.info("暂无归因数据")
    
    st.markdown("</div>", unsafe_allow_html=True)
    
    render_footer(f'更新: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")} | 回测报告')


