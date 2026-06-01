import sys, warnings; warnings.filterwarnings('ignore')
sys.path.insert(0, 'd:/claude/yinziwajue')
import pandas as pd, numpy as np
from data.loader import load_data
from factors.factory import list_factors, get_factor
from regime.regime_detector import RegimeDetector
from backtest.realistic_backtest import RealisticBacktester

df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)
df = RegimeDetector().classify(df)
for name in list_factors():
    try: df[name] = get_factor(name).compute(df)
    except: pass

avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()

neg_factors = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']
comp = pd.Series(0.0, index=df.index)
cnt = 0
for f in neg_factors:
    if f not in df.columns: continue
    z = df.groupby('trade_date')[f].transform(lambda x: -(x - x.mean()) / (x.std() + 1e-10))
    comp += z.fillna(0)
    cnt += 1
df['comp'] = comp / max(cnt, 1)

market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
mkt_ann = (market_eq.iloc[-1] ** (252/len(market_eq)) - 1)
mkt_sharpe = mkt_ann / (market_daily.std() * np.sqrt(252))
mkt_mdd = ((market_eq / market_eq.expanding().max()) - 1).min()

print("%-35s %8s %8s %8s %8s" % ("Config", "Sharpe", "Annual", "MaxDD", "WinRate"))
print("-" * 75)

results = {}
for top_n in [100, 200, 300, 400, 500]:
    for freq in ['M', 'Q']:
        for reg in [False, True]:
            try:
                bt = RealisticBacktester(initial_cash=1_000_000, top_n=top_n, rebalance_freq=freq, regime_filter=reg, cash_regimes=['high_vol'])
                r = bt.run(df, 'comp')
                s = r['summary']
                label = "Top%d %s%s" % (top_n, freq, "+HV" if reg else "")
                results[label] = s
                print("%-35s %8.3f %7.1f%% %7.1f%% %6.1f%%" % (label, s.get('sharpe',0), s.get('annual_return',0)*100, s.get('max_drawdown',0)*100, s.get('win_rate',0)*100))
            except: pass

print("%-35s %8.3f %7.1f%% %7.1f%%" % ("Market Benchmark", mkt_sharpe, mkt_ann*100, mkt_mdd*100))
