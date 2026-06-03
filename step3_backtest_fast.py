import sys
sys.path.insert(0, r"D:\claude\yinziwajue")
import pandas as pd
import numpy as np
import json

print("=" * 70)
print("  Step 3: Fast Backtest (Sampling)")
print("=" * 70)

cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.sort_values(["ts_code", "trade_date"])
df["next_ret"] = df.groupby("ts_code")["close"].pct_change().shift(-1)

# Load new config
with open(r"D:\claude\yinziwajue\optimized_factor_config.json", "r") as f:
    new_cfg_raw = json.load(f)
new_config = {k: tuple(v) for k, v in new_cfg_raw.items()}

old_config = {
    'overnight_ret': ('long', 1.0), 'rev_1': ('short', 1.0),
    'close_position': ('long', 0.8), 'intraday_mom': ('long', 0.8),
    'amihud_5': ('long', 0.5), 'volume_shock': ('short', 0.5),
    'volatility_60': ('short', 0.6), 'rev_3': ('short', 0.6),
}

recent_dates = df["trade_date"].sort_values().unique()[-20:]

def calc_score_vectorized(df_day, config, global_means, global_stds):
    score = pd.Series(0.0, index=df_day.index)
    for name, (direction, weight) in config.items():
        if name in df_day.columns:
            z = (df_day[name] - global_means.get(name, 0)) / (global_stds.get(name, 1) + 1e-10)
            if direction == "short":
                z = -z
            score += z.fillna(0) * weight
    return score

# Pre-compute global stats
all_factors = set(list(old_config.keys()) + list(new_config.keys()))
global_means = {}
global_stds = {}
for f in all_factors:
    if f in df.columns:
        global_means[f] = df[f].mean()
        global_stds[f] = df[f].std()

print(f"\n  Backtesting {len(recent_dates)} days...")
print(f"  {'Date':<15} {'Old Top10':<12} {'New Top10':<12} {'Winner':<10}")
print(f"  " + "-" * 50)

old_daily = []
new_daily = []
old_wins = 0
new_wins = 0

for date in recent_dates:
    day = df[df["trade_date"] == date].dropna(subset=["next_ret"])
    day = day[day["close"] >= 3]  # Exclude ST-like
    if len(day) < 50:
        continue
    
    old_score = calc_score_vectorized(day, old_config, global_means, global_stds)
    new_score = calc_score_vectorized(day, new_config, global_means, global_stds)
    
    old_top10 = day.loc[old_score.nlargest(10).index, "next_ret"].mean()
    new_top10 = day.loc[new_score.nlargest(10).index, "next_ret"].mean()
    
    old_daily.append(old_top10)
    new_daily.append(new_top10)
    
    winner = "NEW" if new_top10 > old_top10 else "OLD"
    if new_top10 > old_top10:
        new_wins += 1
    else:
        old_wins += 1
    
    print(f"  {str(date)[:10]:<15} {old_top10*100:>+8.2f}%    {new_top10*100:>+8.2f}%    {winner}")

old_cum = (1 + pd.Series(old_daily)).cumprod().iloc[-1] - 1
new_cum = (1 + pd.Series(new_daily)).cumprod().iloc[-1] - 1

print(f"\n  " + "=" * 50)
print(f"  Cumulative Return:")
print(f"  Old Config: {old_cum*100:+.2f}%")
print(f"  New Config: {new_cum*100:+.2f}%")
print(f"  Improvement: {(new_cum - old_cum)*100:+.2f}%")
print(f"\n  Win Rate: Old={old_wins}, New={new_wins}")

# Also test buy-and-hold benchmark
benchmark_rets = []
for date in recent_dates:
    day = df[df["trade_date"] == date].dropna(subset=["next_ret"])
    if len(day) > 0:
        benchmark_rets.append(day["next_ret"].mean())
benchmark_cum = (1 + pd.Series(benchmark_rets)).cumprod().iloc[-1] - 1
print(f"\n  Benchmark (equal weight all): {benchmark_cum*100:+.2f}%")

print(f"\n{'='*70}")
if new_cum > old_cum:
    print(f"  RESULT: New config WINS by {(new_cum - old_cum)*100:+.2f}%")
    print(f"  Action: Deploy new factor config")
else:
    print(f"  RESULT: Old config still better")
    print(f"  Action: Keep old config, investigate further")
print(f"{'='*70}")
