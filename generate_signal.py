#!/usr/bin/env python3
"""
generate_signal.py - 每日买卖信号生成器 (含空仓机制)
============================================================
Regime 规则:
  bull     -> 100% 仓位, 正常选股
  sideways -> 70% 仓位, 正常选股
  high_vol -> 0% 仓位, 全部空仓
  bear     -> 0% 仓位, 全部空仓
============================================================
"""
import os, sys, json, argparse
from datetime import datetime
import pandas as pd, numpy as np

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import TOP_N, REPORT_DIR
from data.loader import load_data
from factors.factory import list_factors, get_factor
from evaluation.ic import calc_daily_ic_series, calc_ic_stats
from evaluation.factor_health import FactorHealth
from regime.regime_detector import RegimeDetector
from regime.factor_rotation import FactorRotation
from portfolio.optimizer import PortfolioEngine


REGIME_RULES = {
    "bull":     {"position": 1.0,  "action": "正常选股做多", "cn": "牛市"},
    "sideways": {"position": 0.7,  "action": "选股做多, 控制仓位", "cn": "震荡"},
    "high_vol": {"position": 0.0,  "action": "空仓, 全部持有现金", "cn": "高波动"},
    "bear":     {"position": 0.0,  "action": "空仓, 全部持有现金", "cn": "熊市"},
}


def get_category(name):
    if "momentum" in name or "trend" in name: return "momentum"
    if "volatility" in name or "reversal" in name: return "volatility"
    if "efficiency" in name or "mean_reversion" in name: return "efficiency"
    if "liquidity" in name or "turnover" in name or "volume" in name: return "liquidity"
    return "other"


def generate_signal(top_n=TOP_N):
    today = datetime.now().strftime("%Y-%m-%d")
    print(f"\n{'='*60}")
    print(f"  AStock Signal Generator  |  {today}")
    print(f"{'='*60}")

    # 1. Load data
    print("\n[1/6] Loading data ...")
    df = load_data(use_cache=False)
    df = df.replace([np.inf, -np.inf], np.nan)
    for col in ["returns", "next_return"]:
        if col not in df.columns:
            df[col] = df.groupby("ts_code")["close"].pct_change()
            if col == "next_return":
                df[col] = df.groupby("ts_code")["returns"].shift(-1)
    last_date = df["trade_date"].max()
    print(f"  {df['ts_code'].nunique()} stocks, data up to {last_date.date()}")

    # 2. Regime Detection
    print("\n[2/6] Detecting market regime ...")
    df = RegimeDetector().classify(df)
    current_regime = df.groupby("trade_date")["regime"].last().mode()[0]
    rule = REGIME_RULES[current_regime]
    print(f"  Regime: {rule['cn']} ({current_regime})")
    print(f"  Position: {rule['position'] * 100:.0f}%")
    print(f"  Action: {rule['action']}")

    # 3. 空仓判断
    if rule["position"] == 0:
        signal = {
            "date": str(last_date.date()),
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "regime": current_regime,
            "regime_cn": rule["cn"],
            "position_ratio": 0.0,
            "action": rule["action"],
            "selected_factors": [],
            "factor_weights": {},
            "top_stocks": [],
            "cash_position": 1.0,
            "warning": f"市场处于{rule['cn']}状态, 全部空仓, 持有现金或货币基金",
        }
        print(f"\n{'='*60}")
        print(f"  *** 空仓信号 ***")
        print(f"  市场状态: {rule['cn']}")
        print(f"  建议操作: {rule['action']}")
        print(f"  仓位: 0% (全部现金)")
        print(f"{'='*60}")
        _save_signal(signal)
        return signal

    # 4. Factor Calculation
    print("\n[3/6] Computing factors ...")
    for name in list_factors():
        try:
            df[name] = get_factor(name).compute(df)
        except:
            pass

    # 5. IC + Health
    print("\n[4/6] Evaluating factors ...")
    ic_results = {}
    for name in list_factors():
        if name not in df.columns:
            continue
        try:
            daily_ic = calc_daily_ic_series(df, name, "next_return")
            if len(daily_ic) >= 30:
                stats = calc_ic_stats(daily_ic)
                ic_results[name] = stats
        except:
            pass

    health_engine = FactorHealth()
    health_scores = {}
    for name in list_factors():
        if name not in df.columns:
            continue
        try:
            daily_ic = calc_daily_ic_series(df, name, "next_return")
            rolling_ic = daily_ic.rolling(20, min_periods=10).mean().dropna()
            health_scores[name] = health_engine.score(rolling_ic=rolling_ic, ic_series=rolling_ic, turnover=0.2)
        except:
            health_scores[name] = 0

    # 6. Factor Rotation
    print("\n[5/6] Factor rotation ...")
    health_df = pd.DataFrame([
        {"factor": k, "healthscore": v, "category": get_category(k)}
        for k, v in health_scores.items()
    ])
    ic_df = pd.DataFrame([
        {"factor": k, "ic": v.get("mean_ic", 0)}
        for k, v in ic_results.items()
    ])
    rotation_engine = FactorRotation(health_df, ic_df)
    rotated = rotation_engine.select_factors(current_regime)
    if not rotated.empty:
        selected = [f for f in rotated["factor"].tolist() if f in df.columns]
    else:
        selected = [k for k, v in health_scores.items() if v > 60]
    print(f"  Selected: {selected[:5]}")

    # 7. Portfolio + Signal
    print("\n[6/6] Building signal ...")
    factor_ic_dict = {k: ic_results[k]["mean_ic"] for k in selected if k in ic_results}
    factor_cols = [f for f in selected if f in df.columns]
    factor_returns_df = df[factor_cols].dropna()

    portfolio_engine = PortfolioEngine()
    factor_weights = portfolio_engine.build_portfolio(factor_ic_dict, factor_returns_df, current_regime)

    # 选股
    df_latest = df[df["trade_date"] == last_date].copy()
    composite = pd.Series(0.0, index=df_latest.index)
    for col in selected:
        if col not in df_latest.columns:
            continue
        z = (df_latest[col] - df_latest[col].mean()) / (df_latest[col].std() + 1e-10)
        w = factor_weights.get(col, 0)
        composite += z.fillna(0) * w
    df_latest["composite_score"] = composite.values

    df_sorted = df_latest.dropna(subset=["composite_score"]).sort_values("composite_score", ascending=False)
    buy_list = df_sorted.head(top_n)[["ts_code", "close", "composite_score"]].copy()
    buy_list["weight"] = rule["position"] / top_n
    buy_list["rank"] = range(1, len(buy_list) + 1)

    signal = {
        "date": str(last_date.date()),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "regime": current_regime,
        "regime_cn": rule["cn"],
        "position_ratio": rule["position"],
        "action": rule["action"],
        "selected_factors": selected[:5],
        "factor_weights": {k: round(float(v), 4) for k, v in factor_weights.items()},
        "top_stocks": [],
        "cash_position": 1.0 - rule["position"],
    }

    for _, row in buy_list.iterrows():
        code = str(row["ts_code"]).split(".")[0] if "." in str(row["ts_code"]) else str(row["ts_code"])
        signal["top_stocks"].append({
            "ts_code": str(row["ts_code"]),
            "code": code,
            "close": round(float(row["close"]), 2),
            "weight": round(float(row["weight"]), 4),
            "score": round(float(row["composite_score"]), 4),
            "rank": int(row["rank"]),
        })

    # 输出
    print(f"\n{'='*60}")
    print(f"  今日信号  |  {signal['date']}  |  {signal['regime_cn']}")
    print(f"{'='*60}")
    print(f"  仓位: {signal['position_ratio'] * 100:.0f}%")
    if signal["top_stocks"]:
        print(f"\n  {'Rank':<6}{'代码':<14}{'收盘价':<10}{'权重':<10}{'得分':<10}")
        print(f"  {'-'*50}")
        for s in signal["top_stocks"][:10]:
            print(f"  {s['rank']:<6}{s['ts_code']:<14}{s['close']:<10.2f}{s['weight']:<10.4f}{s['score']:<10.4f}")

    _save_signal(signal)
    return signal


def _save_signal(signal):
    output_path = REPORT_DIR / "latest_signal.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(signal, f, ensure_ascii=False, indent=2)
    csv_path = REPORT_DIR / "latest_signal.csv"
    if signal["top_stocks"]:
        pd.DataFrame(signal["top_stocks"]).to_csv(csv_path, index=False)
    print(f"\n  Saved: {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-n", type=int, default=TOP_N)
    args = parser.parse_args()
    generate_signal(top_n=args.top_n)
