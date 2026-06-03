import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import networkx as nx
from pathlib import Path

st.set_page_config(
    page_title="A股 Alpha 引擎",
    page_icon="chart_with_upwards_trend",
    layout="wide"
)

# --- Bilingual Support ---
T = {
    "Dashboard": {"en": "Dashboard", "zh": "总览"},
    "Factor Research": {"en": "Factor Research", "zh": "因子研究"},
    "Regime Detection": {"en": "Regime Detection", "zh": "市场状态"},
    "Factor Graph": {"en": "Factor Graph", "zh": "因子关系图"},
    "Portfolio": {"en": "Portfolio", "zh": "组合管理"},
    "Execution": {"en": "Execution", "zh": "执行层"},
    "AStock Alpha Engine Dashboard": {"en": "AStock Alpha Engine Dashboard", "zh": "A股 Alpha 引擎总览"},
    "Market Regime": {"en": "Market Regime", "zh": "市场状态"},
    "Active Factors": {"en": "Active Factors", "zh": "有效因子"},
    "Total Stocks": {"en": "Total Stocks", "zh": "股票总数"},
    "Data Range": {"en": "Data Range", "zh": "数据范围"},
    "Factor Health Ranking": {"en": "Factor Health Ranking", "zh": "因子健康度排名"},
    "Regime Distribution": {"en": "Regime Distribution", "zh": "市场状态分布"},
    "Portfolio Factor Weights": {"en": "Portfolio Factor Weights", "zh": "组合因子权重"},
    "Factor Weights": {"en": "Factor Weights", "zh": "因子权重"},
    "Factor Research Center": {"en": "Factor Research Center", "zh": "因子研究中心"},
    "Total Factors": {"en": "Total Factors", "zh": "因子总数"},
    "Active (Health > 60)": {"en": "Active (Health > 60)", "zh": "有效 (健康度 > 60)"},
    "Inactive": {"en": "Inactive", "zh": "无效"},
    "Factor IC Comparison": {"en": "Factor IC Comparison", "zh": "因子 IC 对比"},
    "Factor Health Scores": {"en": "Factor Health Scores", "zh": "因子健康度评分"},
    "Market Regime Detection": {"en": "Market Regime Detection", "zh": "市场状态识别"},
    "Current Regime": {"en": "Current Regime", "zh": "当前状态"},
    "Regime Timeline": {"en": "Regime Timeline", "zh": "状态时间轴"},
    "Market Regime Over Time": {"en": "Market Regime Over Time", "zh": "历史市场状态"},
    "Best Factors by Regime": {"en": "Best Factors by Regime", "zh": "各状态最佳因子"},
    "Factor Relationship Graph": {"en": "Factor Relationship Graph", "zh": "因子关系网络图"},
    "Correlation Threshold": {"en": "Correlation Threshold", "zh": "相关性阈值"},
    "Correlation Heatmap": {"en": "Correlation Heatmap", "zh": "相关性热力图"},
    "Portfolio Construction": {"en": "Portfolio Construction", "zh": "组合构建"},
    "Weight Allocation": {"en": "Weight Allocation", "zh": "权重分配"},
    "Backtest Results": {"en": "Backtest Results", "zh": "回测结果"},
    "Portfolio Equity Curve": {"en": "Portfolio Equity Curve", "zh": "组合净值曲线"},
    "Sharpe Ratio": {"en": "Sharpe Ratio", "zh": "夏普比率"},
    "Annual Return": {"en": "Annual Return", "zh": "年化收益"},
    "Max Drawdown": {"en": "Max Drawdown", "zh": "最大回撤"},
    "Execution Layer": {"en": "Execution Layer", "zh": "执行层"},
    "Execution Summary": {"en": "Execution Summary", "zh": "执行摘要"},
    "Total Execution Cost": {"en": "Total Execution Cost", "zh": "总执行成本"},
    "Adjusted Weights (after Position Limits)": {"en": "Adjusted Weights (after Position Limits)", "zh": "调整后权重 (仓位限制后)"},
    "Cost Breakdown": {"en": "Cost Breakdown", "zh": "成本分解"},
    "Execution Cost per Factor": {"en": "Execution Cost per Factor", "zh": "各因子执行成本"},
    "Factor Matrix": {"en": "Factor Matrix", "zh": "因子矩阵"},
    "Factor Combination Ranking": {"en": "Factor Combination Ranking", "zh": "因子组合排名"},
    "Best Combo": {"en": "Best Combo", "zh": "最佳组合"},
    "Backtest Sharpe": {"en": "Backtest Sharpe", "zh": "回测夏普"},
    "Random Sharpe": {"en": "Random Sharpe", "zh": "随机夏普"},
    "Signal/Noise": {"en": "Signal/Noise", "zh": "信号/噪声"},
    "Annual Turnover": {"en": "Annual Turnover", "zh": "年化换手率"},
    "Annual Cost": {"en": "Annual Cost", "zh": "年化成本"},
    "Realistic Sharpe": {"en": "Realistic Sharpe", "zh": "真实夏普"},
    "Realistic Annual": {"en": "Realistic Annual", "zh": "真实年化"},
    "Verification Status": {"en": "Verification Status", "zh": "验证状态"},
    "Random Control": {"en": "Random Control", "zh": "随机对照"},
    "Manual Trace": {"en": "Manual Trace", "zh": "手动追踪"},
    "Cost Sensitivity": {"en": "Cost Sensitivity", "zh": "成本敏感度"},
    "PASS": {"en": "PASS", "zh": "通过"},
    "FAIL": {"en": "FAIL", "zh": "失败"},
    "Top 30 Factor Combinations": {"en": "Top 30 Factor Combinations", "zh": "Top 30 因子组合"},
    "Sharpe Comparison": {"en": "Sharpe Comparison", "zh": "夏普对比"},
    "Return Comparison": {"en": "Return Comparison", "zh": "收益对比"},
    "Loading data and computing factors...": {"en": "Loading data and computing factors...", "zh": "加载数据并计算因子中..."},
    "Factor": {"en": "Factor", "zh": "因子"},
    "HealthScore": {"en": "HealthScore", "zh": "健康度"},
    "IC": {"en": "IC", "zh": "IC"},
    "RankIC": {"en": "RankIC", "zh": "RankIC"},
    "Status": {"en": "Status", "zh": "状态"},
    "Category": {"en": "Category", "zh": "类别"},
    "Weight": {"en": "Weight", "zh": "权重"},
    "Exec Price": {"en": "Exec Price", "zh": "执行价"},
    "Cost": {"en": "Cost", "zh": "成本"},
    "Active": {"en": "Active", "zh": "有效"},
    "Bull": {"en": "Bull", "zh": "牛市"},
    "Bear": {"en": "Bear", "zh": "熊市"},
    "Sideways": {"en": "Sideways", "zh": "震荡"},
    "High Volatility": {"en": "High Volatility", "zh": "高波动"},
    "Navigation": {"en": "Navigation", "zh": "导航"},
    "Language": {"en": "Language", "zh": "语言"},
}

# Language selector
lang = st.sidebar.selectbox("语言 / Language", ["zh", "en"], index=0, format_func=lambda x: "中文" if x == "zh" else "English")

def t(text):
    if text in T:
        return T[text].get(lang, text)
    return text

# --- Data Loading (with caching) ---
@st.cache_data
def load_data():
    import os
    cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
    if os.path.exists(cache):
        import pandas as pd
        return pd.read_parquet(cache)
    from data.loader import load_data as _load
    import pandas as pd
    df = _load()
    dates = sorted(df["trade_date"].unique())
    if len(dates) > 60:
        recent = dates[-60:]
        df = df[df["trade_date"].isin(recent)]
    return df.reset_index(drop=True)
@st.cache_data
def compute_factors(_df):
    import os
    from evaluation.ic import calc_ic, calc_rank_ic
    cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
    has_cache = os.path.exists(cache)
    if has_cache:
        from factors.factory import list_factors
        FACTORS = [f for f in list_factors() if f in _df.columns]
    else:
        FACTORS = ["overnight_ret","rev_1","close_position","intraday_mom","amihud_5","volume_shock","volatility_60","rev_3"]
    results = {}
    df = _df.copy()
    for name in FACTORS:
        try:
            if name not in df.columns:
                from factors.factory import get_factor
                df[name] = get_factor(name).compute(df)
            cross = df.dropna(subset=[name, "next_return"])
            if len(cross) > 100:
                ic = calc_ic(cross[name], cross["next_return"])
                ric = calc_rank_ic(cross[name], cross["next_return"])
                results[name] = {"IC": float(ic) if ic else 0, "RankIC": float(ric) if ric else 0}
            else:
                results[name] = {"IC": 0, "RankIC": 0}
        except:
            results[name] = {"IC": 0, "RankIC": 0}
    return results, df
@st.cache_data
def compute_health(_df, factor_results):
    from evaluation.factor_health import FactorHealth
    from backtest.walk_forward import WalkForwardEngine
    
    health = FactorHealth()
    wf = WalkForwardEngine(train_size=50, test_size=10)
    health_results = {}
    
    for name in factor_results:
        if name not in _df.columns:
            continue
        rolling_ic = _df[name].rolling(20).corr(_df["next_return"]).dropna()
        score = health.score(rolling_ic=rolling_ic, ic_series=rolling_ic, turnover=0.2)
        try:
            wf_res = wf.run(_df, factor_name=name)
            if not wf_res.empty:
                drift = abs(wf_res["ic_train"].mean() - wf_res["ic_test"].mean())
                stability = 1 - wf_res["ic_test"].std()
                score = score * 0.7 + stability * 100 * 0.3
                if drift > 0.05: score *= 0.8
        except:
            pass
        health_results[name] = score
    return health_results

@st.cache_data
def detect_regime(_df):
    from regime.regime_detector import RegimeDetector
    detector = RegimeDetector()
    return detector.classify(_df)

# --- Sidebar ---
st.sidebar.title("A股 Alpha 引擎")
page = st.sidebar.radio(t("Navigation"), [
    t("Dashboard"),
    t("Factor Research"),
    t("Regime Detection"),
    t("Factor Graph"),
    t("Portfolio"),
      t("Execution"),
      t("Factor Matrix")
  ])

# Reverse map for page routing
page_map = {t(k): k for k in ["Dashboard", "Factor Research", "Regime Detection", "Factor Graph", "Portfolio", "Execution", "Factor Matrix"]}
actual_page = page_map.get(page, page)

# --- Load Data ---
with st.spinner(t("Loading data and computing factors...")):
    df = load_data()
    factor_results, df = compute_factors(df)
    health_results = compute_health(df, factor_results)
    df = detect_regime(df)

# --- Helper ---
def get_category(name):
    if "momentum" in name or "trend" in name: return "momentum"
    if "volatility" in name or "reversal" in name: return "volatility"
    if "efficiency" in name or "mean_reversion" in name: return "efficiency"
    if "liquidity" in name or "turnover" in name or "volume" in name: return "liquidity"
    return "other"

# ===========================
# PAGE 1: Dashboard
# ===========================
if actual_page == "Dashboard":
    st.title(t("AStock Alpha Engine Dashboard"))
    
    current_regime = df["regime"].mode()[0]
    regime_labels = {"bull": t("Bull"), "bear": t("Bear"), "sideways": t("Sideways"), "high_vol": t("High Volatility")}
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(t("Market Regime"), regime_labels.get(current_regime, current_regime))
    with col2:
        selected = [k for k, v in health_results.items() if v > 60]
        st.metric(t("Active Factors"), len(selected))
    with col3:
        st.metric(t("Total Stocks"), df["ts_code"].nunique())
    with col4:
        st.metric(t("Data Range"), f"{df['trade_date'].min().date()} - {df['trade_date'].max().date()}")
    
    st.divider()
    
    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader(t("Factor Health Ranking"))
        health_df = pd.DataFrame([
            {t("Factor"): k, t("HealthScore"): round(v, 1), t("IC"): round(factor_results.get(k, {}).get("IC", 0), 4)}
            for k, v in sorted(health_results.items(), key=lambda x: -x[1])
        ])
        st.dataframe(health_df, use_container_width=True, hide_index=True)
    
    with col_right:
        st.subheader(t("Regime Distribution"))
        regime_counts = df.groupby("trade_date")["regime"].first().value_counts()
        regime_colors = {"bull": "green", "bear": "red", "sideways": "orange", "high_vol": "purple"}
        fig = px.pie(values=regime_counts.values, names=[regime_labels.get(r, r) for r in regime_counts.index],
                     color=regime_counts.index, color_discrete_map=regime_colors)
        fig.update_layout(height=350)
        st.plotly_chart(fig, use_container_width=True)
    
    st.subheader(t("Portfolio Factor Weights"))
    from portfolio.optimizer import PortfolioEngine
    from regime.factor_rotation import FactorRotation
    
    health_df_rot = pd.DataFrame([{"factor": k, "healthscore": v, "category": get_category(k)} for k, v in health_results.items()])
    ic_df_rot = pd.DataFrame([{"factor": k, "ic": v.get("IC", 0)} for k, v in factor_results.items()])
    rotation = FactorRotation(health_df_rot, ic_df_rot)
    rotated = rotation.select_factors(current_regime)
    
    if not rotated.empty:
        fig = px.bar(rotated.sort_values("weight", ascending=True), x="weight", y="factor", orientation="h",
                     title=f"{t('Factor Weights')} ({regime_labels.get(current_regime, current_regime)})")
        fig.update_layout(height=max(300, len(rotated) * 30))
        st.plotly_chart(fig, use_container_width=True)

# ===========================
# PAGE 2: Factor Research
# ===========================
elif actual_page == "Factor Research":
    st.title(t("Factor Research Center"))
    
    research_data = []
    for name in factor_results:
        research_data.append({
            t("Factor"): name,
            t("Category"): get_category(name),
            t("IC"): round(factor_results[name]["IC"], 4),
            t("RankIC"): round(factor_results[name]["RankIC"], 4),
            t("HealthScore"): round(health_results.get(name, 0), 1),
            t("Status"): t("Active") if health_results.get(name, 0) > 60 else t("Inactive")
        })
    
    research_df = pd.DataFrame(research_data).sort_values(t("HealthScore"), ascending=False)
    
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric(t("Total Factors"), len(research_df))
    with col2:
        st.metric(t("Active (Health > 60)"), len(research_df[research_df[t("Status")] == t("Active")]))
    with col3:
        st.metric(t("Inactive"), len(research_df[research_df[t("Status")] == t("Inactive")]))
    
    st.dataframe(research_df, use_container_width=True, hide_index=True)
    
    st.subheader(t("Factor IC Comparison"))
    fig = px.bar(research_df.sort_values(t("IC")), x=t("IC"), y=t("Factor"), orientation="h",
                 color=t("Category"), title=t("Factor IC Comparison"))
    fig.update_layout(height=max(400, len(research_df) * 25))
    st.plotly_chart(fig, use_container_width=True)
    
    st.subheader(t("Factor Health Scores"))
    fig = px.bar(research_df.sort_values(t("HealthScore")), x=t("HealthScore"), y=t("Factor"), orientation="h",
                 color=t("Status"), color_discrete_map={t("Active"): "green", t("Inactive"): "gray"})
    fig.update_layout(height=max(400, len(research_df) * 25))
    st.plotly_chart(fig, use_container_width=True)

# ===========================
# PAGE 3: Regime Detection
# ===========================
elif actual_page == "Regime Detection":
    st.title(t("Market Regime Detection"))
    
    current_regime = df["regime"].mode()[0]
    regime_labels = {"bull": t("Bull"), "bear": t("Bear"), "sideways": t("Sideways"), "high_vol": t("High Volatility")}
    st.info(f"{t('Current Regime')}: **{regime_labels.get(current_regime, current_regime).upper()}**")
    
    st.subheader(t("Regime Timeline"))
    regime_daily = df.groupby("trade_date")["regime"].first().reset_index()
    regime_map = {"bull": 3, "sideways": 2, "high_vol": 1, "bear": 0}
    regime_daily["value"] = regime_daily["regime"].map(regime_map)
    
    fig = px.line(regime_daily, x="trade_date", y="value", title=t("Market Regime Over Time"))
    fig.update_layout(yaxis=dict(tickvals=[0, 1, 2, 3], ticktext=[t("Bear"), t("High Volatility"), t("Sideways"), t("Bull")]), height=400)
    st.plotly_chart(fig, use_container_width=True)
    
    st.subheader(t("Best Factors by Regime"))
    for regime in ["bull", "bear", "sideways", "high_vol"]:
        regime_subset = df[df["regime"] == regime]
        if len(regime_subset) < 50:
            continue
        regime_ics = {}
        for name in factor_results:
            if name in regime_subset.columns:
                valid = regime_subset.dropna(subset=[name, "next_return"])
                if len(valid) > 30:
                    ic = valid[name].corr(valid["next_return"])
                    regime_ics[name] = abs(ic)
        if regime_ics:
            best = sorted(regime_ics.items(), key=lambda x: -x[1])[:3]
            st.write(f"**{regime_labels.get(regime, regime)}**")
            for name, ic in best:
                st.write(f"  - {name}: |IC| = {ic:.4f}")

# ===========================
# PAGE 4: Factor Graph
# ===========================
elif actual_page == "Factor Graph":
    st.title(t("Factor Relationship Graph"))
    
    factor_cols = [f for f in factor_results if f in df.columns]
    if len(factor_cols) > 1:
        corr = df[factor_cols].corr()
        threshold = st.slider(t("Correlation Threshold"), 0.0, 1.0, 0.3, 0.05)
        
        G = nx.Graph()
        ic_dict = {k: abs(v.get("IC", 0)) for k, v in factor_results.items()}
        for f in factor_cols:
            G.add_node(f, size=ic_dict.get(f, 0))
        for i, f1 in enumerate(factor_cols):
            for j, f2 in enumerate(factor_cols):
                if j <= i: continue
                c = corr.loc[f1, f2]
                if abs(c) >= threshold:
                    G.add_edge(f1, f2, weight=abs(c))
        
        pos = nx.spring_layout(G, k=2, seed=42)
        edge_x, edge_y = [], []
        for edge in G.edges():
            x0, y0 = pos[edge[0]]
            x1, y1 = pos[edge[1]]
            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])
        
        node_x = [pos[n][0] for n in G.nodes()]
        node_y = [pos[n][1] for n in G.nodes()]
        node_size = [max(10, ic_dict.get(n, 0) * 500) for n in G.nodes()]
        node_text = [f"{n}<br>IC: {factor_results[n]['IC']:.4f}<br>Health: {health_results.get(n, 0):.1f}" for n in G.nodes()]
        
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=edge_x, y=edge_y, mode="lines", line=dict(width=0.5, color="gray"), hoverinfo="none"))
        fig.add_trace(go.Scatter(x=node_x, y=node_y, mode="markers+text",
                                  marker=dict(size=node_size, color=node_size, colorscale="Viridis", showscale=True),
                                  text=[n for n in G.nodes()], textposition="top center", hovertext=node_text, hoverinfo="text"))
        fig.update_layout(title=f"{t('Factor Relationship Graph')} ({t('Correlation Threshold')}={threshold})", height=600, showlegend=False, xaxis=dict(visible=False), yaxis=dict(visible=False))
        st.plotly_chart(fig, use_container_width=True)
        
        st.subheader(t("Correlation Heatmap"))
        fig = px.imshow(corr, color_continuous_scale="RdBu_r", zmin=-1, zmax=1)
        fig.update_layout(height=500)
        st.plotly_chart(fig, use_container_width=True)

# ===========================
# PAGE 5: Portfolio
# ===========================
elif actual_page == "Portfolio":
    st.title(t("Portfolio Construction"))
    
    from portfolio.optimizer import PortfolioEngine
    from regime.factor_rotation import FactorRotation
    
    current_regime = df["regime"].mode()[0]
    regime_labels = {"bull": t("Bull"), "bear": t("Bear"), "sideways": t("Sideways"), "high_vol": t("High Volatility")}
    st.subheader(f"{t('Current Regime')}: {regime_labels.get(current_regime, current_regime)}")
    
    health_df_rot = pd.DataFrame([{"factor": k, "healthscore": v, "category": get_category(k)} for k, v in health_results.items()])
    ic_df_rot = pd.DataFrame([{"factor": k, "ic": v.get("IC", 0)} for k, v in factor_results.items()])
    rotation = FactorRotation(health_df_rot, ic_df_rot)
    rotated = rotation.select_factors(current_regime)
    
    if not rotated.empty:
        selected = [f for f in rotated["factor"].tolist() if f in df.columns]
        factor_ic_dict = {k: factor_results[k]["IC"] for k in selected if k in factor_results}
        factor_returns_df = df[selected].dropna()
        
        engine = PortfolioEngine()
        weights = engine.build_portfolio(factor_ic_dict, factor_returns_df, current_regime)
        
        col1, col2 = st.columns(2)
        with col1:
            st.subheader(t("Factor Weights"))
            weights_df = pd.DataFrame({t("Factor"): weights.index, t("Weight"): weights.values}).sort_values(t("Weight"), ascending=False)
            st.dataframe(weights_df, use_container_width=True, hide_index=True)
        
        with col2:
            st.subheader(t("Weight Allocation"))
            fig = px.pie(weights_df, values=t("Weight"), names=t("Factor"), title=t("Weight Allocation"))
            st.plotly_chart(fig, use_container_width=True)
        
        st.subheader(t("Backtest Results"))
        from backtest.engine import run_backtest
        bt = run_backtest(df, selected[0], top_n=30)
        if bt and "equity" in bt:
            equity = bt["equity"]
            if not equity.empty:
                fig = px.line(x=equity.index, y=equity.values, title=t("Portfolio Equity Curve"))
                fig.update_layout(xaxis_title="日期", yaxis_title="累积收益")
                st.plotly_chart(fig, use_container_width=True)
                
                s = bt.get("summary", {})
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric(t("Sharpe Ratio"), f"{s.get('sharpe', 0):.3f}")
                with col2:
                    st.metric(t("Annual Return"), f"{s.get('annual_return', 0):.2%}")
                with col3:
                    st.metric(t("Max Drawdown"), f"{s.get('max_drawdown', 0):.2%}")

# ===========================
# PAGE 6: Execution
# ===========================
elif actual_page == "Execution":
    st.title(t("Execution Layer"))
    
    from portfolio.optimizer import PortfolioEngine
    from regime.factor_rotation import FactorRotation
    from execution.executor import Executor
    
    current_regime = df["regime"].mode()[0]
    regime_labels = {"bull": t("Bull"), "bear": t("Bear"), "sideways": t("Sideways"), "high_vol": t("High Volatility")}
    
    health_df_rot = pd.DataFrame([{"factor": k, "healthscore": v, "category": get_category(k)} for k, v in health_results.items()])
    ic_df_rot = pd.DataFrame([{"factor": k, "ic": v.get("IC", 0)} for k, v in factor_results.items()])
    rotation = FactorRotation(health_df_rot, ic_df_rot)
    rotated = rotation.select_factors(current_regime)
    
    if not rotated.empty:
        selected = [f for f in rotated["factor"].tolist() if f in df.columns]
        factor_ic_dict = {k: factor_results[k]["IC"] for k in selected if k in factor_results}
        factor_returns_df = df[selected].dropna()
        
        engine = PortfolioEngine()
        weights = engine.build_portfolio(factor_ic_dict, factor_returns_df, current_regime)
        
        executor = Executor()
        last_prices = {f: df[f].iloc[-1] for f in weights.index if f in df.columns}
        result = executor.execute(weights, last_prices)
        
        st.subheader(t("Execution Summary"))
        col1, col2 = st.columns(2)
        with col1:
            st.metric(t("Total Execution Cost"), f"{result['total_cost']:.6f}")
        with col2:
            st.metric(t("Market Regime"), regime_labels.get(current_regime, current_regime))
        
        st.subheader(t("Adjusted Weights (after Position Limits)"))
        adj_df = pd.DataFrame({
            t("Factor"): result["weights"].index,
            t("Weight"): result["weights"].values,
            t("Exec Price"): [result["exec_prices"].get(f, 0) for f in result["weights"].index],
            t("Cost"): [result["costs"].get(f, 0) for f in result["weights"].index]
        }).sort_values(t("Weight"), ascending=False)
        st.dataframe(adj_df, use_container_width=True, hide_index=True)
        
        st.subheader(t("Cost Breakdown"))
        fig = px.bar(adj_df, x=t("Factor"), y=t("Cost"), title=t("Execution Cost per Factor"))
        st.plotly_chart(fig, use_container_width=True)








