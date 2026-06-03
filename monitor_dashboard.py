#!/usr/bin/env python3
"""
monitor_dashboard.py - 实时监控仪表板 (v3 - 通达信数据源)
"""
import streamlit as st
import pandas as pd
import json
from datetime import datetime
from pathlib import Path
import plotly.express as px
import sys

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tdx_data import get_realtime_quotes, get_name, STOCK_NAMES

st.set_page_config(page_title="A股实时监控", page_icon="📊", layout="wide")
st.title("📊 A股实时监控仪表板")

# 侧边栏
with st.sidebar:
    st.header("⚙️ 监控设置")
    
    # 加载关注列表
    watchlist_file = PROJECT_ROOT / "watchlist.json"
    if watchlist_file.exists():
        with open(watchlist_file, encoding="utf-8") as f:
            watchlist = json.load(f)
    else:
        watchlist = {"stocks": []}
    
    st.subheader("📋 监控股票")
    for code in watchlist["stocks"]:
        name = STOCK_NAMES.get(code, "")
        st.text(f"{code} {name}")
    
    # 添加新股票
    new_code = st.text_input("添加股票代码")
    if st.button("➕ 添加") and new_code:
        if new_code not in watchlist["stocks"]:
            watchlist["stocks"].append(new_code)
            with open(watchlist_file, "w", encoding="utf-8") as f:
                json.dump(watchlist, f, ensure_ascii=False, indent=2)
            st.success(f"已添加 {new_code}")
            st.rerun()
    
    st.divider()
    if st.button("🔄 刷新数据"):
        st.rerun()

# 主界面
col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("📈 实时行情 (通达信数据源)")
    
    now = datetime.now()
    hour, minute = now.hour, now.minute
    
    # 判断是否在交易时段
    is_trading = False
    if (hour == 9 and minute >= 30) or (hour == 10) or (hour == 11 and minute <= 30):
        is_trading = True
    elif hour >= 13 and hour < 15:
        is_trading = True
    
    if not is_trading:
        st.info(f"⏰ 当前为盘后时段 ({now.strftime('%H:%M')}), 显示最近收盘数据")
    
    # 获取数据
    if watchlist["stocks"]:
        with st.spinner("正在获取行情数据..."):
            quotes = get_realtime_quotes(watchlist["stocks"])
        
        if quotes:
            # 构建DataFrame
            df_data = []
            for q in quotes:
                df_data.append({
                    "代码": q["code"],
                    "名称": get_name(q["code"]),
                    "最新价": q["price"],
                    "涨跌幅(%)": q["change"],
                    "开盘": q["open"],
                    "最高": q["high"],
                    "最低": q["low"],
                    "成交量": q["volume"],
                    "成交额": q["amount"],
                })
            
            df = pd.DataFrame(df_data)
            
            # 显示表格
            st.dataframe(
                df.style.format({
                    "最新价": "{:.2f}",
                    "涨跌幅(%)": "{:+.2f}",
                    "开盘": "{:.2f}",
                    "最高": "{:.2f}",
                    "最低": "{:.2f}",
                    "成交量": "{:,.0f}",
                    "成交额": "{:,.0f}"
                }).map(
                    lambda x: 'color: red' if isinstance(x, (int, float)) and x > 0 else ('color: green' if isinstance(x, (int, float)) and x < 0 else ''),
                    subset=["涨跌幅(%)"]
                ),
                use_container_width=True
            )
            
            # 涨跌幅图
            fig = px.bar(df, x="名称", y="涨跌幅(%)", 
                        title="涨跌幅分布",
                        color="涨跌幅(%)",
                        color_continuous_scale=["green", "gray", "red"])
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.error("❌ 获取行情数据失败")
    else:
        st.warning("请先添加监控股票")

with col2:
    st.subheader("💰 持仓分析")
    
    position_file = PROJECT_ROOT / "paper_account.json"
    if position_file.exists():
        with open(position_file, encoding="utf-8") as f:
            account = json.load(f)
        
        total_cash = account.get("cash", 170000)
        positions = account.get("positions", {})
        
        if positions:
            total_position = sum(p.get("shares", 0) * p.get("cost", 0) for p in positions.values())
        else:
            total_position = 0
        
        total_assets = total_cash + total_position
        
        st.metric("💵 总资产", f"¥{total_assets:,.2f}")
        st.metric("💰 现金", f"¥{total_cash:,.2f}")
        st.metric("📦 持仓市值", f"¥{total_position:,.2f}")
        
        if positions:
            st.subheader("📋 持仓明细")
            for code, pos in positions.items():
                with st.expander(f"{code} - {pos.get('name', get_name(code))}"):
                    st.text(f"成本价: ¥{pos.get('cost', 0):.2f}")
                    st.text(f"持仓: {pos.get('shares', 0)}股")
        else:
            st.info("暂无持仓 (默认资金 ¥170,000)")
    else:
        st.info("暂无持仓数据")
        st.metric("💵 可用资金", "¥170,000")

# 底部信息
st.divider()
st.text(f"数据源: 通达信 | 当前时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

