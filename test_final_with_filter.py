import sys, warnings; warnings.filterwarnings('ignore')
sys.path.insert(0, 'd:/claude/yinziwajue')
from backtest.realistic_backtest import RealisticBacktester
from data.loader import load_data
from regime.regime_detector import RegimeDetector
import pandas as pd, numpy as np

df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

# Regime
df = RegimeDetector().classify(df)

# Best composite
neg_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']
comp = pd.Series(0.0, index=df.index)
cnt = 0
for f in neg_factors:
    if f not in df.columns: continue
    z = df.groupby('trade_date')[f].transform(lambda x: -(x - x.mean()) / (x.std() + 1e-10))
    comp += z.fillna(0)
    cnt += 1
df['best_comp'] = comp / max(cnt, 1)

print("FINAL TEST: Best params (Top150, Weekly) with Regime Filter")
print("%-20s %8s %8s %8s %8s %8s" % ("Strategy", "Sharpe", "Annual", "MaxDD", "WinRate", "Cash%"))
print("-" * 65)

configs = [
    ("No Filter",           False, ["bear", "high_vol"]),
    ("Filter Bear",         True,  ["bear"]),
    ("Filter HighVol",      True,  ["high_vol"]),
    ("Filter Bear+HighVol", True,  ["bear", "high_vol"]),
    ("Filter Bear+HV+Side", True,  ["bear", "high_vol", "sideways"]),
]

for name, flag, cash_regs in configs:
    bt = RealisticBacktester(
        initial_cash=1_000_000, top_n=150, rebalance_freq='W',
        regime_filter=flag, cash_regimes=cash_regs,
    )
    r = bt.run(df, 'best_comp')
    s = r.get('summary', {})
    if s:
        cash_pct = s.get('cash_ratio', 0) * 100
        print("%-20s %8.3f %7.1f%% %7.1f%% %6.1f%% %7.1f%%" % (
            name, s.get('sharpe',0), s.get('annual_return',0)*100,
            s.get('max_drawdown',0)*100, s.get('win_rate',0)*100, cash_pct))
