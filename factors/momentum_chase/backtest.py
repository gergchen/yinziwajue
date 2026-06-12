"""
factors/momentum_chase/backtest.py — 动量策略回测
====================================================
利用龙虎榜自带的"上榜后N日收益"进行回测
"""
import pandas as pd
import numpy as np
from pathlib import Path
import json

PROJECT_ROOT = Path(__file__).parent.parent.parent


def backtest_lhb_strategy(lhb_df, top_n=5, hold_days=1):
    """
    龙虎榜动量策略回测
    逻辑: 每天选净买入最大的 top_n 只，持有 hold_days 天
    
    龙虎榜自带 "上榜后1日/2日/5日/10日收益"，直接用
    """
    if lhb_df.empty:
        return None

    df = lhb_df.copy()
    
    # Return column mapping
    ret_col_map = {
        1: "上榜后1日",
        2: "上榜后2日",
        5: "上榜后5日",
        10: "上榜后10日",
    }
    ret_col = ret_col_map.get(hold_days, "上榜后1日")
    
    if ret_col not in df.columns:
        print(f"Column {ret_col} not found")
        return None

    # Drop rows without return data
    df = df.dropna(subset=[ret_col, "龙虎榜净买额"])
    
    # Strategy: top N by net buy each day
    results = []
    for date, group in df.groupby("上榜日"):
        if len(group) < 3:
            continue
        
        # Select top N by net buy
        top = group.nlargest(top_n, "龙虎榜净买额")
        avg_ret = top[ret_col].mean()
        
        results.append({
            "date": date,
            "n_stocks": len(top),
            "avg_return": avg_ret,
            "stocks": top["代码"].tolist(),
        })

    if not results:
        return None

    results_df = pd.DataFrame(results)
    results_df["date"] = pd.to_datetime(results_df["date"])
    results_df = results_df.sort_values("date")

    # Calculate metrics
    returns = results_df["avg_return"].dropna()
    total_return = (1 + returns / 100).prod() - 1
    win_rate = (returns > 0).mean() * 100
    avg_win = returns[returns > 0].mean() if (returns > 0).any() else 0
    avg_loss = returns[returns < 0].mean() if (returns < 0).any() else 0
    profit_factor = abs(returns[returns > 0].sum() / returns[returns < 0].sum()) if (returns < 0).any() else 999
    
    # Equity curve
    equity = [100000]
    for r in returns:
        equity.append(equity[-1] * (1 + r / 100))
    
    max_dd = 0
    peak = equity[0]
    for e in equity:
        peak = max(peak, e)
        dd = (peak - e) / peak * 100
        max_dd = max(max_dd, dd)

    summary = {
        "strategy": f"龙虎榜Top{top_n}_持{hold_days}天",
        "total_trades": len(results_df),
        "total_return_pct": round(total_return * 100, 2),
        "win_rate_pct": round(win_rate, 1),
        "avg_return_pct": round(returns.mean(), 2),
        "avg_win_pct": round(avg_win, 2),
        "avg_loss_pct": round(avg_loss, 2),
        "profit_factor": round(profit_factor, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "sharpe": round(returns.mean() / (returns.std() + 1e-10) * np.sqrt(252), 2),
        "dates": f"{results_df['date'].min().date()} ~ {results_df['date'].max().date()}",
    }
    
    return {
        "summary": summary,
        "equity": equity,
        "daily_results": results_df.to_dict("records"),
    }


def backtest_all_strategies(lhb_df):
    """测试多种参数组合"""
    configs = [
        (3, 1), (5, 1), (10, 1),  # Top N, hold 1 day
        (3, 2), (5, 2),           # Hold 2 days
        (3, 5), (5, 5),           # Hold 5 days
    ]
    
    results = []
    for top_n, hold_days in configs:
        r = backtest_lhb_strategy(lhb_df, top_n=top_n, hold_days=hold_days)
        if r:
            results.append(r["summary"])
    
    return pd.DataFrame(results)


if __name__ == "__main__":
    from data_downloader import load_lhb_cache
    
    lhb = load_lhb_cache()
    if lhb.empty:
        print("No LHB data. Run: python data_downloader.py")
    else:
        print(f"Loaded {len(lhb)} LHB records")
        df = backtest_all_strategies(lhb)
        print("\n=== Backtest Results ===")
        print(df.to_string(index=False))
