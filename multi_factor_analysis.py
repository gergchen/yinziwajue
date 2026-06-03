import sys
sys.path.insert(0, r'D:\claude\yinziwajue')
import pandas as pd
import numpy as np
from datetime import datetime

print("=" * 70)
print(f"  Multi-Factor Analysis - {datetime.now().strftime('%Y-%m-%d %H:%M')}")
print("=" * 70)

cache = r"D:\claude\yinziwajue\data\cache\daily_full_factors.parquet"
df = pd.read_parquet(cache)
df = df.replace([np.inf, -np.inf], np.nan)
df = df.sort_values(["ts_code", "trade_date"])

stocks = {'300849.SZ': '300849', '301329.SZ': '301329', '301439.SZ': '301439'}

BUY_FACTORS = {
    'overnight_ret': ('long', 1.0, 'Overnight'), 'rev_1': ('short', 1.0, 'Rev_1d'),
    'close_position': ('long', 0.8, 'ClosePos'), 'intraday_mom': ('long', 0.8, 'IntradayMom'),
    'amihud_5': ('long', 0.5, 'Liquidity'), 'volume_shock': ('short', 0.5, 'VolShock'),
    'volatility_60': ('short', 0.6, 'Vol60'), 'rev_3': ('short', 0.6, 'Rev_3d'),
}

SELL_FACTORS = {
    'rsi_overbought': (0.0, 'RSI_OB'), 'bollinger_upper': (0.95, 'BollUp'),
    'volume_climax': (0.5, 'VolClimax'), 'smart_money_outflow': (5000, 'SmartOut'),
    'momentum_exhaustion': (0.01, 'MomExhaust'), 'turnover_spike': (1.0, 'TurnSpike'),
}

last_date = df['trade_date'].max()
latest = df[df['trade_date'] == last_date].copy()

global_stats = {}
for factor in BUY_FACTORS.keys():
    if factor in df.columns:
        global_stats[factor] = (df[factor].mean(), df[factor].std())

print(f"\nData date: {last_date.date()}")
results = []

for ts_code, code in stocks.items():
    stock_data = latest[latest['ts_code'] == ts_code]
    if stock_data.empty:
        print(f"{code}: No data")
        continue
    
    row = stock_data.iloc[0]
    print(f"\n{'='*50}")
    print(f"  {code}")
    print(f"{'='*50}")
    
    buy_score = 0
    buy_details = []
    for factor, (direction, weight, name) in BUY_FACTORS.items():
        if factor in row.index and pd.notna(row[factor]):
            value = row[factor]
            mean, std = global_stats.get(factor, (0, 1))
            z = (value - mean) / (std + 1e-10)
            if direction == 'short':
                z = -z
            contribution = z * weight
            buy_score += contribution
            buy_details.append((name, value, z, contribution))
    
    sell_score = 0
    sell_signals = []
    for factor, (threshold, name) in SELL_FACTORS.items():
        if factor in row.index and pd.notna(row[factor]):
            value = row[factor]
            if value > threshold:
                sell_signals.append(f"{name}={value:.3f}>{threshold}")
                sell_score += 1
    sell_score = min(sell_score / max(len(SELL_FACTORS), 1), 1.0)
    
    print(f"\n[Buy Score]: {buy_score:.3f}")
    print(f"{'Factor':<12} {'Value':>10} {'Z':>8} {'Contrib':>8}")
    print("-" * 42)
    for name, value, z, contrib in sorted(buy_details, key=lambda x: abs(x[3]), reverse=True):
        print(f"{name:<12} {value:>10.4f} {z:>8.3f} {contrib:>8.3f}")
    
    print(f"\n[Sell Score]: {sell_score:.1%}")
    if sell_signals:
        for s in sell_signals:
            print(f"  !! {s}")
    else:
        print(f"  OK No sell signals")
    
    if buy_score > 2 and sell_score < 0.3:
        advice = "HOLD - Strong"
    elif buy_score > 0 and sell_score < 0.5:
        advice = "WATCH - Neutral"
    elif sell_score >= 0.5:
        advice = "REDUCE - Sell signals"
    else:
        advice = "CAUTION - Weak"
    
    print(f"\n[Advice]: {advice}")
    results.append({'code': code, 'buy_score': buy_score, 'sell_score': sell_score, 'advice': advice})

print(f"\n{'='*70}")
print(f"  PORTFOLIO SUMMARY")
print(f"{'='*70}")
print(f"\n{'Code':<10} {'BuyScore':>10} {'SellScore':>10} {'Advice':<20}")
print("-" * 55)
for r in sorted(results, key=lambda x: x['buy_score'], reverse=True):
    print(f"{r['code']:<10} {r['buy_score']:>10.3f} {r['sell_score']:>10.1%} {r['advice']:<20}")
