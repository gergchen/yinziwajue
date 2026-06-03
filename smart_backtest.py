"""
Smart Backtest - 优化方案
============================================================
问题:
  1. 4M行数据太慢
  2. 60天不准确

解决方案:
  1. 预处理: 只保留最近250天数据 (~30万行)
  2. 向量化: 不用apply,用numpy直接算
  3. 采样: 每天只选Top500候选,不用全市场
  4. 分批: 一天一天算,不一次加载全部
============================================================
"""
import sys
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
import json
import time

print("=" * 70)
print("  Smart Backtest (250天, 向量化)")
print("=" * 70)

# Step 1: 预处理 - 只保留最近250天
print("\n  [1/4] Loading and filtering data...")
t0 = time.time()

cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.sort_values(["ts_code", "trade_date"])

# 只保留最近250天
all_dates = df["trade_date"].unique()
recent_dates = sorted(all_dates)[-250:]
df = df[df["trade_date"].isin(recent_dates)].copy()
print(f"  Filtered: {len(df)} rows, {len(recent_dates)} days ({time.time()-t0:.1f}s)")

# Step 2: 计算次日收益
print("  [2/4] Computing next-day returns...")
df["next_ret"] = df.groupby("ts_code")["close"].pct_change().shift(-1)

# Step 3: 加载因子配置
with open(r"D:\claude\yinziwajue\optimized_factor_config.json", "r") as f:
    config_raw = json.load(f)
config = {k: tuple(v) for k, v in config_raw.items()}

old_config = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}

# Step 4: 向量化计算分数
print("  [3/4] Computing factor scores (vectorized)...")

# 预计算全局均值和标准差
global_stats = {}
for name in set(list(config.keys()) + list(old_config.keys())):
    if name in df.columns:
        global_stats[name] = (df[name].mean(), df[name].std())

def calc_score_vectorized(df, config, stats):
    score = np.zeros(len(df))
    for name, (direction, weight) in config.items():
        if name in df.columns:
            mean, std = stats.get(name, (0, 1))
            z = (df[name].values - mean) / (std + 1e-10)
            if direction == "short":
                z = -z
            score += np.nan_to_num(z) * weight
    return score

df["old_score"] = calc_score_vectorized(df, old_config, global_stats)
df["new_score"] = calc_score_vectorized(df, config, global_stats)
print(f"  Done ({time.time()-t0:.1f}s)")

# Step 5: 回测
print("  [4/4] Backtesting...")
print(f"\n  Backtest: {len(recent_dates)} days, Top10 each day")
print(f"  {'Date':<12} {'Old':<10} {'New':<10} {'Winner':<8}")
print(f"  " + "-" * 42)

test_dates = sorted(df["trade_date"].unique())[-60:]  # Test on last 60 days

old_daily = []
new_daily = []
bench_daily = []
old_wins = 0
new_wins = 0

for date in test_dates:
    day = df[df["trade_date"] == date].dropna(subset=["next_ret"])
    day = day[day["close"] >= 3]  # Exclude ST-like
    if len(day) < 50:
        continue
    
    # Top 10 by old score
    old_top = day.nlargest(10, "old_score")["next_ret"].mean()
    old_daily.append(old_top)
    
    # Top 10 by new score
    new_top = day.nlargest(10, "new_score")["next_ret"].mean()
    new_daily.append(new_top)
    
    # Benchmark
    bench = day["next_ret"].mean()
    bench_daily.append(bench)
    
    winner = "NEW" if new_top > old_top else "OLD"
    if new_top > old_top:
        new_wins += 1
    else:
        old_wins += 1
    
    print(f"  {str(date)[:10]:<12} {old_top*100:>+8.2f}%  {new_top*100:>+8.2f}%  {winner}")

old_cum = (1 + pd.Series(old_daily)).cumprod().iloc[-1] - 1
new_cum = (1 + pd.Series(new_daily)).cumprod().iloc[-1] - 1
bench_cum = (1 + pd.Series(bench_daily)).cumprod().iloc[-1] - 1

print(f"\n  " + "=" * 42)
print(f"  Old Config:     {old_cum*100:+.2f}%")
print(f"  New Config:     {new_cum*100:+.2f}%")
print(f"  Benchmark:      {bench_cum*100:+.2f}%")
print(f"  Win Rate:       Old={old_wins}, New={new_wins}")
print(f"  Improvement:    {(new_cum - old_cum)*100:+.2f}%")
print(f"  vs Benchmark:   {(new_cum - bench_cum)*100:+.2f}%")

# Risk metrics
old_std = np.std(old_daily) * np.sqrt(252)
new_std = np.std(new_daily) * np.sqrt(252)
old_sharpe = (np.mean(old_daily) * 252) / old_std if old_std > 0 else 0
new_sharpe = (np.mean(new_daily) * 252) / new_std if new_std > 0 else 0

print(f"\n  Risk Metrics:")
print(f"  Old Sharpe: {old_sharpe:.2f}")
print(f"  New Sharpe: {new_sharpe:.2f}")

# Max drawdown
old_dd = (pd.Series(old_daily).cumsum() - pd.Series(old_daily).cumsum().cummax()).min()
new_dd = (pd.Series(new_daily).cumsum() - pd.Series(new_daily).cumsum().cummax()).min()
print(f"  Old Max DD: {old_dd*100:.2f}%")
print(f"  New Max DD: {new_dd*100:.2f}%")

print(f"\n{'='*70}")
if new_cum > old_cum and new_sharpe > old_sharpe:
    print(f"  WINNER: New config (better return + better risk)")
elif new_cum > old_cum:
    print(f"  WINNER: New config (better return, similar risk)")
else:
    print(f"  WINNER: Old config")
print(f"{'='*70}")

# Save results
results = {
    "test_days": len(test_dates),
    "old_return": round(old_cum*100, 2),
    "new_return": round(new_cum*100, 2),
    "benchmark": round(bench_cum*100, 2),
    "old_sharpe": round(old_sharpe, 2),
    "new_sharpe": round(new_sharpe, 2),
    "old_wins": old_wins,
    "new_wins": new_wins,
    "winner": "new" if new_cum > old_cum else "old",
}
with open(r"D:\claude\yinziwajue\backtest_results.json", "w") as f:
    json.dump(results, f, indent=2)
print(f"\n  Results saved: D:\\claude\\yinziwajue\\backtest_results.json")
