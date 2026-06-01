#!/usr/bin/env python3
"""
live_trader.py — 短线因子交易模拟台 (v2)
=============================================================
日频轮动策略实时可视化 + 一键导出同花顺模拟账户

用法:
  streamlit run live_trader.py

基于回测验证的因子方向 (2026-06):
  rev_1:        short (买昨天涨的 = 日频动量)     Sharpe 5.385
  overnight_ret: long  (买跳空高开的 = 隔夜动量)   Sharpe 5.048
  close_position: long  (买收盘在高位的 = 强者恒强) Sharpe 2.809
  intraday_mom:  long  (买日内走强的 = 日内动量)   Sharpe 1.719
  amihud_5:      long  (买流动性好的)             Sharpe 1.377
  volume_shock:  short (买缩量的 = 成交量反转)     Sharpe 0.420
=============================================================
"""
import sys, os, time
from pathlib import Path
from datetime import datetime

import pandas as pd
import numpy as np
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data.loader import load_data
from factors.factory import list_factors, get_factor
from config import HOLDING_COST

# ══════════════════════════════════════════════════════════
#  因子方向知识库 (基于回测验证)
# ══════════════════════════════════════════════════════════
#  long  = 买因子值最高的
#  short = 买因子值最低的 (因子取反)
FACTOR_DIRECTION = {
    # 短线因子 (验证过的)
    "rev_1":           "short",
    "rev_3":           "short",
    "rev_5":           "short",
    "overnight_ret":   "long",
    "intraday_mom":    "long",
    "close_position":  "long",
    "amihud_5":        "long",
    "volume_shock":    "short",
    "range_compress":  "short",
    "rsi_6":           "short",
    # 中线因子
    "momentum_20":     "long",
    "momentum_60":     "long",
    "momentum_120":    "long",
    "price_reversal_5":"short",
    "volatility_20":   "short",
    "volatility_60":   "short",
    "ATR_20":          "short",
    "volume_ratio":    "long",
    "amount_change":   "long",
    "turnover_rate":   "long",
    "efficiency_ratio":"long",
    "trend_strength":  "long",
    "rsi_14":          "short",
    "smart_money_flow":"long",
    "obv_trend":       "long",
    "volume_weighted_mom":  "long",
    "volume_confirmed_mom": "long",
    "bollinger_pos":   "short",
    "ma_gap_5_20":     "long",
    "ma_gap_20_60":    "long",
    "dist_52w_high":   "short",
    "return_consistency": "long",
    "rolling_sharpe_60":  "long",
    "volume_price_corr":  "long",
    "volume_trend":     "long",
    "mean_reversion_20":"short",
    "momentum_acceleration":"long",
    "momentum_quality": "long",
    "downside_deviation":"short",
    "relative_strength_60":"long",
    "return_skew_20":   "long",
    "high_low_ratio":   "short",
    "max_recovery_speed":"long",
    "up_efficiency":    "long",
    "down_efficiency":  "short",
    "price_above_ma60": "long",
}

# ══════════════════════════════════════════════════════════
#  策略预设 (12个短线 + 4个中线)
# ══════════════════════════════════════════════════════════

PRESETS = {
    # ── 短线日频轮动 (用户已验证) ──
    "隔夜动量": {
        "factors": ["overnight_ret"],
        "desc": "买跳空高开的股票。隔夜有资金抢筹 → 开盘涌入 → 趋势延续到收盘。最强单因子",
        "freq": "每日", "top_n": 30,
    },
    "1日反转动量": {
        "factors": ["rev_1"],
        "desc": "买昨天涨最多的股票 (short方向)。A股T+1让涨停板有买盘排队效应，今天继续涨",
        "freq": "每日", "top_n": 50,
    },
    "收盘强度": {
        "factors": ["close_position"],
        "desc": "买收盘在日内最高点的票。主力全天吸筹收在高位，次日继续拉升的概率高",
        "freq": "每日", "top_n": 30,
    },
    "日内动量": {
        "factors": ["intraday_mom"],
        "desc": "买开盘→收盘持续走强的票。日内趋势确认，次日延续",
        "freq": "每日", "top_n": 30,
    },
    "流动性精选": {
        "factors": ["amihud_5"],
        "desc": "买流动性最好的股票。非流动性因子做多 = 避开僵尸股",
        "freq": "每日", "top_n": 50,
    },
    "缩量反转": {
        "factors": ["rev_1", "volume_shock"],
        "desc": "昨天涨 + 今天缩量。主力锁仓不卖 → 继续涨",
        "freq": "每日", "top_n": 30,
    },
    "隔夜+日内双确认": {
        "factors": ["overnight_ret", "intraday_mom"],
        "desc": "跳空高开 + 日内持续走强。双重确认，减少假突破",
        "freq": "每日", "top_n": 30,
    },
    "短线三因子综合": {
        "factors": ["rev_1", "overnight_ret", "close_position"],
        "desc": "1日动量 + 隔夜动量 + 收盘强度。三个维度的强势信号叠加",
        "freq": "每日", "top_n": 30,
    },
    "3日反转动量": {
        "factors": ["rev_3"],
        "desc": "3日累计涨幅最大的股票。比1日更稳，过滤了单日噪音",
        "freq": "每日", "top_n": 30,
    },
    "量价背离": {
        "factors": ["rev_1", "volume_shock", "close_position"],
        "desc": "昨天涨 + 缩量 + 收盘强。量缩价涨是主力控盘特征",
        "freq": "每日", "top_n": 20,
    },
    # ── 中线 (原有预设) ──
    "低波防御": {
        "factors": ["volatility_20", "volatility_60", "ATR_20"],
        "desc": "全市场最稳的股票。20/60日波动率最低 + 真实波幅最小",
        "freq": "每月", "top_n": 50,
    },
    "自定义": {
        "factors": [],
        "desc": "所有因子任选，自由组合",
        "freq": "每日", "top_n": 30,
    },
}


# ══════════════════════════════════════════════════════════
#  数据层
# ══════════════════════════════════════════════════════════

@st.cache_data(show_spinner="加载全市场4136只股票数据 ...")
def load_all_data():
    df = load_data(use_cache=True)
    df = df.replace([np.inf, -np.inf], np.nan)
    for col in ["returns", "next_return"]:
        if col not in df.columns:
            df[col] = df.groupby("ts_code")["close"].pct_change()
            if col == "next_return":
                df[col] = df.groupby("ts_code")["returns"].shift(-1)
    return df

def precompute_factors(df):
    factor_data = {}
    for name in list_factors():
        try:
            factor_data[name] = get_factor(name).compute(df)
        except Exception:
            pass
    return factor_data

def get_trade_dates(df, freq):
    dates = sorted(df["trade_date"].unique())
    if freq == "D":
        return dates[1:]
    elif freq == "W":
        series = pd.Series(dates)
        return series.groupby(series.dt.isocalendar().week).last().tolist()[1:]
    elif freq == "2W":
        series = pd.Series(dates)
        week_groups = series.groupby(series.dt.isocalendar().week)
        weeks = sorted(week_groups.groups.keys())
        bi_weeks = [weeks[i] for i in range(0, len(weeks), 2)]
        result = [week_groups[w].tolist()[-1] for w in bi_weeks if w in week_groups.groups]
        return result[1:] if len(result) > 1 else []
    else:
        return series.groupby(series.dt.month).last().tolist()[1:]


# ══════════════════════════════════════════════════════════
#  交易引擎
# ══════════════════════════════════════════════════════════

class ShortTermTrader:
    """逐日推进的短线交易模拟."""

    def __init__(self, df, factor_data, top_n, factors, rebalance_freq,
                 initial_cash, holding_cost):
        self.df = df
        self.factor_data = factor_data
        self.top_n = top_n
        self.factors = factors
        self.rebalance_freq = rebalance_freq
        self.initial_cash = initial_cash
        self.holding_cost = holding_cost
        self.rebalance_dates = set(get_trade_dates(df, rebalance_freq))
        self.all_dates = sorted(df["trade_date"].unique())
        self.cash = initial_cash
        self.holdings = {}
        self.equity_curve = []
        self.trades = []
        self.current_idx = 0

    @property
    def current_date(self):
        return self.all_dates[self.current_idx] if self.current_idx < len(self.all_dates) else None

    def get_total_asset(self):
        if not self.current_date or not self.holdings:
            return self.cash
        market_value = 0
        for code, info in self.holdings.items():
            m = (self.df["ts_code"] == code) & (self.df["trade_date"] == self.current_date)
            r = self.df[m]
            if len(r) > 0:
                market_value += r["close"].values[0] * info["shares"]
        return self.cash + market_value

    def get_current_positions_df(self):
        rows = []
        for code, info in self.holdings.items():
            m = (self.df["ts_code"] == code) & (self.df["trade_date"] == self.current_date)
            r = self.df[m]
            cur = r["close"].values[0] if len(r) > 0 else info["cost"]
            pnl = (cur - info["cost"]) * info["shares"]
            rows.append({
                "代码": code.split(".")[0], "名称": code,
                "持股": info["shares"], "成本价": round(info["cost"], 2),
                "现价": round(float(cur), 2),
                "市值": round(cur * info["shares"], 2),
                "盈亏": round(pnl, 2),
                "盈亏%": round((cur/info["cost"]-1)*100, 1),
            })
        return pd.DataFrame(rows) if rows else pd.DataFrame()

    def step(self):
        if self.current_idx >= len(self.all_dates) - 1:
            return False
        self.current_idx += 1
        date = self.current_date
        is_rebal = date in self.rebalance_dates
        if is_rebal:
            self._liquidate_all(date)
            self._open_positions(date)
        total = self.get_total_asset()
        self.equity_curve.append({
            "date": date, "total_asset": total,
            "cash": self.cash, "market_value": total - self.cash,
            "action": "rebalance" if is_rebal else "hold",
        })
        return True

    def _liquidate_all(self, date):
        dd = self.df[self.df["trade_date"] == date]
        for code in list(self.holdings.keys()):
            info = self.holdings[code]
            r = dd[dd["ts_code"] == code]
            if len(r) > 0:
                p = r["close"].values[0]
                self.cash += p * info["shares"] * (1 - self.holding_cost)
                self.trades.append({
                    "date": date, "type": "SELL",
                    "code": code.split(".")[0], "name": code,
                    "shares": info["shares"], "price": round(p, 2),
                    "amount": round(p * info["shares"], 2),
                })
        self.holdings = {}

    def _open_positions(self, date):
        dd = self.df[self.df["trade_date"] == date].copy()
        if dd.empty:
            return

        composite = pd.Series(0.0, index=dd.index)
        valid = []
        for fname in self.factors:
            if fname not in self.factor_data:
                continue
            vals = self.factor_data[fname]
            mask = vals.index.isin(dd.index)
            fs = pd.Series(vals[mask].values, index=dd.index)
            z = (fs - fs.mean()) / (fs.std() + 1e-10)
            # 按方向处理: short = 取反 (买低的), long = 不变 (买高的)
            direction = FACTOR_DIRECTION.get(fname, "long")
            if direction == "short":
                z = -z
            composite += z.fillna(0)
            valid.append(fname)

        if not valid:
            return

        dd["score"] = composite.values
        dd = dd.dropna(subset=["score", "close"])
        dd = dd[dd["close"] >= 1.0]
        if dd.empty:
            return

        # 所有因子已统一方向, 直接取最高分
        selected = dd.sort_values("score", ascending=False).head(self.top_n)
        cash_per = self.cash / self.top_n
        for _, r in selected.iterrows():
            code = r["ts_code"]
            price = r["close"]
            if price <= 0:
                continue
            shares = int(cash_per / price / 100) * 100
            if shares < 100:
                continue
            cost = price * shares * (1 + self.holding_cost)
            if cost > self.cash:
                continue
            self.holdings[code] = {"shares": shares, "cost": price}
            self.cash -= cost
            self.trades.append({
                "date": date, "type": "BUY",
                "code": code.split(".")[0], "name": code,
                "shares": shares, "price": round(price, 2),
                "amount": round(cost, 2),
            })

    def get_equity_df(self):
        if not self.equity_curve:
            return pd.DataFrame()
        df = pd.DataFrame(self.equity_curve)
        df["cumulative_return"] = (df["total_asset"] / self.initial_cash - 1) * 100
        df["daily_return"] = df["total_asset"].pct_change() * 100
        return df

    def get_trades_df(self):
        return pd.DataFrame(self.trades) if self.trades else pd.DataFrame()


# ══════════════════════════════════════════════════════════
#  可视化
# ══════════════════════════════════════════════════════════

def plot_equity_curve(equity_df):
    if equity_df.empty:
        return go.Figure()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                        row_heights=[0.7, 0.3], vertical_spacing=0.05)
    fig.add_trace(go.Scatter(
        x=equity_df["date"], y=equity_df["cumulative_return"],
        mode="lines", name="策略收益 %",
        line=dict(color="#00c853", width=2),
        fill="tozeroy", fillcolor="rgba(0,200,83,0.1)",
    ), row=1, col=1)
    rd = equity_df[equity_df["action"]=="rebalance"]["date"]
    if len(rd) > 0:
        fig.add_trace(go.Scatter(
            x=rd, y=[0]*len(rd), mode="markers", name="调仓日",
            marker=dict(color="#ff9100", size=5, symbol="triangle-down"),
        ), row=1, col=1)
    colors = equity_df["daily_return"].apply(
        lambda x: "#ef5350" if pd.notna(x) and x < 0 else "#66bb6a")
    fig.add_trace(go.Bar(
        x=equity_df["date"], y=equity_df["daily_return"],
        name="日收益 %", marker_color=colors, opacity=0.7,
    ), row=2, col=1)
    fig.update_layout(height=500, margin=dict(l=20,r=20,t=30,b=20),
                      legend=dict(orientation="h",y=1.12),
                      hovermode="x unified", template="plotly_dark")
    fig.update_yaxes(title_text="累计收益 %", row=1, col=1)
    fig.update_yaxes(title_text="日收益 %", row=2, col=1)
    return fig

def plot_positions_pie(pos_df):
    if pos_df.empty:
        return go.Figure()
    fig = px.pie(pos_df, values="市值", names="代码", hole=0.4,
                 color_discrete_sequence=px.colors.qualitative.Set3)
    fig.update_layout(height=300, margin=dict(l=10,r=10,t=10,b=10),
                      template="plotly_dark", showlegend=True)
    return fig

def format_number(n):
    if abs(n) >= 1_0000_0000: return f"{n/1_0000_0000:.2f}亿"
    if abs(n) >= 1_0000: return f"{n/1_0000:.1f}万"
    return f"{n:.0f}"


# ══════════════════════════════════════════════════════════
#  UI
# ══════════════════════════════════════════════════════════

st.set_page_config(page_title="短线交易模拟台", page_icon="📈",
                   layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
.block-container { padding-top:1rem; padding-bottom:0; }
.stButton>button { width:100%; }
.kpi-card { background:#1a1a2e; border-radius:8px; padding:16px;
    text-align:center; border:1px solid #2d2d5e; }
.kpi-value { font-size:28px; font-weight:700; }
.kpi-label { font-size:12px; color:#90a4ae; }
</style>
""", unsafe_allow_html=True)

DEFAULT_CASH = 100_000

def main():
    st.title("📈 短线因子交易模拟台")
    st.caption("日频轮动策略 · 实时可视化 · 一键导出同花顺模拟账户")

    with st.sidebar:
        st.header("① 选策略")

        preset_names = [n for n in PRESETS if n != "自定义"] + ["自定义"]
        selected_preset = st.session_state.get("last_preset", "隔夜动量")

        # 分两列显示预设按钮
        col_a, col_b = st.columns(2)
        for i, name in enumerate(preset_names):
            target = col_a if i % 2 == 0 else col_b
            is_active = name == selected_preset
            with target:
                if st.button(
                    f"{'▸ ' if is_active else ''}{name}",
                    key=f"p_{name}",
                    use_container_width=True,
                    type="primary" if is_active else "secondary",
                    help=PRESETS[name]["desc"],
                ):
                    selected_preset = name
                    st.session_state.last_preset = name

        # 显示策略说明
        info = PRESETS[selected_preset]
        st.info(f"**{selected_preset}**  {info['desc']}")

        # 因子选择
        st.divider()
        st.header("② 调参数")

        if selected_preset == "自定义":
            st.subheader("选股因子")
            selected_factors = []
            for fname in list_factors():
                try:
                    cls = get_factor(fname).__class__
                    desc = getattr(cls, "description", "")
                    label = f"{fname} ({desc})" if desc else fname
                    checked = st.checkbox(
                        label, value=False, key=f"cf_{fname}",
                    )
                    if checked:
                        selected_factors.append(fname)
                except:
                    pass
            if not selected_factors:
                st.warning("请至少选一个因子")
        else:
            selected_factors = info["factors"]
            st.caption(f"**因子**: {' + '.join(selected_factors)}")
            with st.expander("微调 (加减因子)", expanded=False):
                selected_factors = []
                for fname in list_factors():
                    in_preset = fname in info["factors"]
                    try:
                        _desc = get_factor(fname).__class__.description
                    except:
                        _desc = ""
                    _label = f"{fname} ({_desc})" if _desc else fname
                    checked = st.checkbox(_label, value=in_preset, key=f"t_{fname}")
                    if checked:
                        selected_factors.append(fname)

        if not selected_factors:
            st.stop()

        # 参数
        col1, col2 = st.columns(2)
        with col1:
            top_n = st.number_input("选股数量", 5, 200, info.get("top_n", 30))
            init_cash = st.number_input("本金(元)", 10000, 10_000_000,
                                         DEFAULT_CASH, step=10000, format="%d")
        with col2:
            freq_map = {"每日":"D","每周":"W","双周":"2W","每月":"M"}
            freq_labels = list(freq_map.keys())
            default_freq = info.get("freq", "每日")
            fidx = freq_labels.index(default_freq) if default_freq in freq_labels else 0
            rebalance_label = st.selectbox("调仓频率", freq_labels, index=fidx)

        # 控制
        st.divider()
        st.header("③ 控制")
        speed = st.select_slider(
            "播放速度", options=["极慢","慢速","正常","快速","极速","瞬间"],
            value="快速",
        )
        delay_map = {"极慢":0.6,"慢速":0.3,"正常":0.1,"快速":0.02,"极速":0.003,"瞬间":0}

        c1, c2, c3, c4 = st.columns(4)
        with c1:
            play = st.button("▶ 播放", use_container_width=True)
        with c2:
            pause = st.button("⏸ 暂停", use_container_width=True)
        with c3:
            step_once = st.button("⏭ 步进", use_container_width=True)
        with c4:
            reset = st.button("⟳ 重置", use_container_width=True)

    # ── 主面板 ──
    if "trader" not in st.session_state or reset:
        with st.spinner("加载4136只股票 + 计算45个因子 ..."):
            df = load_all_data()
            fd = precompute_factors(df)
            st.session_state.df = df
            st.session_state.fd = fd
            tr = ShortTermTrader(df, fd, top_n, selected_factors,
                                 freq_map[rebalance_label], init_cash, HOLDING_COST)
            st.session_state.trader = tr
            st.session_state.step_count = 0
            st.session_state.max_steps = len(tr.all_dates) - 1
            st.session_state.finished = False
            st.session_state.auto_play = False
            st.rerun()

    trader = st.session_state.trader

    pc = (trader.top_n != top_n or trader.initial_cash != init_cash
          or trader.rebalance_freq != freq_map[rebalance_label]
          or trader.factors != selected_factors)
    if pc and not reset:
        tr = ShortTermTrader(st.session_state.df, st.session_state.fd,
                             top_n, selected_factors, freq_map[rebalance_label],
                             init_cash, HOLDING_COST)
        st.session_state.trader = tr
        st.session_state.step_count = 0
        st.session_state.finished = False
        st.rerun()

    if play:
        st.session_state.auto_play = True
    if pause:
        st.session_state.auto_play = False
    if step_once:
        if trader.step():
            st.session_state.step_count += 1
        st.rerun()

    delay = delay_map[speed]
    if st.session_state.auto_play and not st.session_state.finished:
        for _ in range(5):  # 每次跑5天
            if trader.step():
                st.session_state.step_count += 1
            else:
                st.session_state.finished = True
                st.session_state.auto_play = False
                break
        if delay > 0:
            time.sleep(delay)
        st.rerun()

    # 进度
    total_days = st.session_state.max_steps
    prog = min(st.session_state.step_count / total_days, 1.0) if total_days > 0 else 0
    st.progress(prog, text=f"交易日 {st.session_state.step_count}/{total_days}")
    cd = trader.current_date
    if cd:
        st.caption(f"📅 {cd.date()}  |  {selected_preset}  |  "
                   f"{' + '.join(selected_factors[:4])}{'...' if len(selected_factors)>4 else ''}")
    if st.session_state.finished:
        st.success("✅ 模拟完成！")

    # KPI
    ta = trader.get_total_asset()
    tr_ret = (ta / init_cash - 1) * 100 if init_cash > 0 else 0
    mv = ta - trader.cash
    kc = st.columns(5)
    kc[0].metric("总资产", format_number(ta))
    kc[1].metric("累计收益", f"{tr_ret:+.1f}%")
    kc[2].metric("持仓市值", format_number(mv))
    kc[3].metric("持仓数", len(trader.holdings))
    kc[4].metric("现金", format_number(trader.cash))

    # 标签页
    t_eq, t_pos, t_tr, t_exp = st.tabs(
        ["📊 净值曲线", "📋 当前持仓", "📝 交易流水", "📤 同花顺导出"])

    with t_eq:
        eq = trader.get_equity_df()
        if not eq.empty:
            st.plotly_chart(plot_equity_curve(eq), use_container_width=True)
            if len(eq) > 1:
                rets = eq["daily_return"].dropna() / 100
                sharpe = np.sqrt(252) * rets.mean() / (rets.std() + 1e-10)
                ann = (ta / init_cash) ** (252 / max(len(rets),1)) - 1
                peak = init_cash
                mdd = 0
                for _, r in eq.iterrows():
                    v = r["total_asset"]
                    if v > peak:
                        peak = v
                    mdd = min(mdd, (v - peak) / peak)
                mc = st.columns(4)
                mc[0].metric("夏普", f"{sharpe:.2f}")
                mc[1].metric("年化", f"{ann*100:.1f}%")
                mc[2].metric("最大回撤", f"{mdd*100:.1f}%")
                mc[3].metric("交易次数", len(trader.trades))
        else:
            st.info("还没有数据")

    with t_pos:
        pos = trader.get_current_positions_df()
        if not pos.empty:
            c1, c2 = st.columns([3,2])
            with c1:
                st.dataframe(pos.style.applymap(
                    lambda x: "color:#ef5350" if isinstance(x,(int,float)) and x<0
                    else "color:#66bb6a" if isinstance(x,(int,float)) and x>0
                    else "", subset=["盈亏","盈亏%"],
                ), use_container_width=True, height=400)
            with c2:
                st.plotly_chart(plot_positions_pie(pos), use_container_width=True)
        else:
            st.info("当前没有持仓")

    with t_tr:
        td = trader.get_trades_df()
        if not td.empty:
            d2 = td.copy()
            d2["date"] = d2["date"].apply(lambda x: x.date() if hasattr(x,"date") else x)
            st.dataframe(d2.sort_values("date", ascending=False),
                        use_container_width=True, height=400)
            nb = len(td[td["type"]=="BUY"])
            ns = len(td[td["type"]=="SELL"])
            tb = td[td["type"]=="BUY"]["amount"].sum()
            ts = td[td["type"]=="SELL"]["amount"].sum()
            sc = st.columns(4)
            sc[0].metric("买入", nb); sc[1].metric("卖出", ns)
            sc[2].metric("买入额", f"{tb:,.0f}"); sc[3].metric("卖出额", f"{ts:,.0f}")
        else:
            st.info("还没有交易记录")

    with t_exp:
        st.subheader("📤 导出到同花顺模拟账户")
        st.markdown("打开同花顺 → 模拟账户 → 批量下单，粘贴下面的清单")
        if trader.holdings:
            lines = [f"{c.split('.')[0]}\t{v['shares']}" for c, v in trader.holdings.items()]
            txt = "\n".join(lines)
            st.code(txt, language="text")
            st.download_button("📥 下载交易清单.txt", data=txt,
                file_name=f"ths_{datetime.now():%Y%m%d_%H%M}.txt",
                mime="text/plain", use_container_width=True)
            st.success(f"共 {len(trader.holdings)} 只")
        else:
            st.info("先运行模拟产生持仓")

    # 调试
    with st.expander("ℹ️ 调试"):
        st.json({"step": st.session_state.step_count,
                 "total_days": total_days, "factors": selected_factors,
                 "holdings": len(trader.holdings), "trades": len(trader.trades),
                 "finished": st.session_state.finished,
                 "auto_play": st.session_state.auto_play,
                 "preset": selected_preset})


if __name__ == "__main__":
    main()
