#!/usr/bin/env python3
import matplotlib
matplotlib.use("Agg")
"""
run_all.py - AStock Alpha Lab V6 - Execution Layer
=============================================================
"""
import os
import sys
import time
import logging
import argparse
from datetime import datetime

import pandas as pd
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import TOP_N, REPORT_DIR
from data.storage import check_data_exists, get_data_info
from db.factor_db import FactorDB
from visualization.plots import (
    plot_factor_ic_bar, plot_rolling_ic_simple,
    plot_equity_curve_simple, plot_decay_simple,
)
from evaluation.factor_health import FactorHealth
from visualization.factor_graph import FactorGraph
from backtest.walk_forward import WalkForwardEngine
from regime.regime_detector import RegimeDetector
from regime.factor_rotation import FactorRotation
from portfolio.optimizer import PortfolioEngine
from execution.executor import Executor

SEP = "=" * 60

def main():
    parser = argparse.ArgumentParser(description="AStock Alpha Lab V6")
    parser.add_argument("--skip-download", action="store_true", help="Skip download")
    parser.add_argument("--factor", type=str, default=None, help="Single factor mode")
    parser.add_argument("--db-only", action="store_true", help="Show DB summary")
    parser.add_argument("--top-n", type=int, default=TOP_N, help="Top N stocks")
    args = parser.parse_args()

    if args.db_only:
        _show_db_summary()
        return

    start_time = time.time()
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

    print(SEP)
    print(f"  AStock Alpha Lab V6  RUN [{run_id}]")
    print(SEP)

    # 1. Load Data
    print("\n[1/8] Loading Data ...")
    df = _load_data(args.skip_download)
    print(f"  -> {len(df):,} rows | {df['ts_code'].nunique()} stocks | {df['trade_date'].nunique()} days")

    # 1.5 Regime Detection
    print("\n[1.5/8] Regime Detection ...")
    regime_detector = RegimeDetector()
    df = regime_detector.classify(df)
    print(f"  -> Regimes: {df['regime'].value_counts().to_dict()}")

    # 2. Factor Calculation
    print("\n[2/8] Factor Calculation ...")
    from factors.factory import list_factors, get_factor
    from evaluation.ic import calc_ic, calc_rank_ic

    factor_names = [args.factor] if args.factor else list_factors()
    factor_results = {}

    for name in factor_names:
        try:
            factor = get_factor(name)
            df[name] = factor.compute(df)
            cross = df.dropna(subset=[name, "next_return"])
            ic_val = calc_ic(cross[name], cross["next_return"])
            rank_ic_val = calc_rank_ic(cross[name], cross["next_return"])
            factor_results[name] = {
                "IC": float(ic_val) if ic_val is not None else 0.0,
                "RankIC": float(rank_ic_val) if rank_ic_val is not None else 0.0,
            }
            print(f"  [OK] {name:25s} IC={factor_results[name]['IC']:.4f}")
        except Exception as e:
            print(f"  [ERR] {name}: {e}")

    # 3. Factor Health & Walk-Forward
    print("\n[3/8] Health & Walk-Forward ...")
    health = FactorHealth()
    health_results = {}
    wf_engine = WalkForwardEngine(train_size=50, test_size=10)
    
    for name in factor_results:
        if name not in df.columns:
            continue
        rolling_ic = df[name].rolling(20).corr(df["next_return"]).dropna()
        score = health.score(rolling_ic=rolling_ic, ic_series=rolling_ic, turnover=0.2)
        
        try:
            wf_res = wf_engine.run(df, factor_name=name)
            if not wf_res.empty:
                drift = abs(wf_res["ic_train"].mean() - wf_res["ic_test"].mean())
                stability = 1 - wf_res["ic_test"].std()
                score = score * 0.7 + stability * 100 * 0.3
                if drift > 0.05: score *= 0.8
        except: pass
        
        health_results[name] = score

    selected = [k for k, v in health_results.items() if v > 60]
    print(f"  -> Selected: {len(selected)} factors")

    # 3.8 Factor Rotation
    print("\n[3.8/8] Factor Rotation ...")
    def get_category(name):
        if "momentum" in name or "trend" in name: return "momentum"
        if "volatility" in name or "reversal" in name: return "volatility"
        if "efficiency" in name or "mean_reversion" in name: return "efficiency"
        if "liquidity" in name or "turnover" in name or "volume" in name: return "liquidity"
        return "other"

    health_df = pd.DataFrame([{"factor": k, "healthscore": v, "category": get_category(k)} for k, v in health_results.items()])
    ic_df = pd.DataFrame([{"factor": k, "ic": v.get("IC", 0)} for k, v in factor_results.items()])
    
    rotation_engine = FactorRotation(health_df, ic_df)
    current_regime = df["regime"].mode()[0]
    print(f"  -> Current Regime: {current_regime}")
    
    rotated_selection = rotation_engine.select_factors(current_regime)
    if not rotated_selection.empty:
        final_rotated = [f for f in rotated_selection['factor'].tolist() if f in df.columns]
        if final_rotated:
            selected = final_rotated
            print(f"  -> Rotated Factors: {selected}")

    # 4. Portfolio Optimization
    print("\n[4/8] Portfolio Optimization ...")
    if not selected:
        selected = list(factor_results.keys())[:3]
    
    active_factor_results = {k: v for k, v in factor_results.items() if k in selected}
    factor_ic_dict = {k: v.get("IC", 0) for k, v in active_factor_results.items()}
    
    factor_cols = [f for f in selected if f in df.columns]
    factor_returns_df = df[factor_cols].dropna()
    
    engine = PortfolioEngine()
    weights = engine.build_portfolio(factor_ic_dict, factor_returns_df, current_regime)
    
    print("  -> Portfolio Weights:")
    print(weights.sort_values(ascending=False).to_string())

    # 5. Execution Simulation
    print("\n[5/8] Execution Simulation ...")
    executor = Executor()
    
    # Simulate last prices (use the last available value for each factor as a proxy)
    last_prices = {f: df[f].iloc[-1] for f in weights.index if f in df.columns}
    
    exec_result = executor.execute(weights, last_prices)
    
    print(f"  -> Total Execution Cost: {exec_result['total_cost']:.6f}")
    print(f"  -> Adjusted Weights (after limits):")
    print(exec_result['weights'].sort_values(ascending=False).to_string())

    # 6. Backtest (using primary factor for now)
    print("\n[6/8] Backtest ...")
    from backtest.engine import run_backtest
    bt = run_backtest(df, selected[0], top_n=args.top_n)
    if bt:
        s = bt.get("summary", {})
        print(f"  -> Base Sharpe (Top Factor): {s.get('sharpe', 0):.3f}")

    # 7. Visualization
    print("\n[7/8] Visualization ...")
    os.makedirs('reports', exist_ok=True)
    factor_cols = [f for f in selected if f in df.columns]
    if factor_cols:
        fg = FactorGraph(df[factor_cols].dropna())
        fg.build_graph(ic_dict={k: v.get('IC',0) for k,v in factor_results.items()}, corr_threshold=0.5)
        fg.plot_graph(save_path='reports/factor_graph.png')
        print(f"  -> Graph saved: reports/factor_graph.png")

    print(f"\n{SEP}\n  COMPLETED\n{SEP}")

def _load_data(skip_download):
    if not check_data_exists() and not skip_download:
        from data.download import download_all
        download_all()
    from data.loader import load_data
    df = load_data()
    for col in ["returns", "next_return"]:
        if col not in df.columns:
            df[col] = df.groupby("ts_code")["close"].pct_change()
            if col == "next_return":
                df[col] = df.groupby("ts_code")["returns"].shift(-1)
    return df.replace([np.inf, -np.inf], np.nan)

def _show_db_summary():
    db = FactorDB()
    stats = db.get_table_stats()
    print("\nDB Summary:")
    for tbl, cnt in stats.items():
        print(f"  {tbl}: {cnt}")
    db.close()

if __name__ == "__main__":
    main()

