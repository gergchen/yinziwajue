"""
test_professional.py - 资深交易员优化 (深市792只)
============================================================
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from config import REPORT_DIR
from data.loader import load_data
from regime.regime_detector import RegimeDetector
from backtest.realistic_backtest import RealisticBacktester

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white", "axes.grid": True, "grid.alpha": 0.3})

SEP = "=" * 80
factors_list = ['turnover_rate', 'volume_ratio', 'volume_trend', 'amount_change']

def build_comp(df, neutral=False):
    comp = pd.Series(0.0, index=df.index)
    cnt = 0
    for f in factors_list:
        if f not in df.columns: continue
        val = -df[f]
        if neutral and 'industry' in df.columns:
            ind_mean = val.groupby(df['industry']).transform('mean')
            val = val - ind_mean
        z = val.groupby(df['trade_date']).transform(lambda x: (x - x.mean()) / (x.std() + 1e-10))
        comp += z.fillna(0)
        cnt += 1
    return comp / max(cnt, 1)

def get_industry(ts_code):
    code = str(ts_code).split('.')[0]
    if code.startswith(('000','001')): return 'SZ_MAIN'
    if code.startswith(('002','003')): return 'SME'
    if code.startswith('300'): return 'GEM'
    return 'OTHER'

print(SEP)
print("  PROFESSIONAL OPTIMIZATION (792 SZ stocks)")
print(SEP)

# Load
print("\n[1] Loading ...")
df = load_data(use_cache=False)
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)
df = RegimeDetector().classify(df)
df['industry'] = df['ts_code'].apply(get_industry)

print(f"  {df['ts_code'].nunique()} stocks")
print(f"  Industry: {df.groupby('industry')['ts_code'].nunique().to_dict()}")

# Market benchmark
market_daily = df.groupby('trade_date')['next_return'].mean()
market_eq = (1 + market_daily.dropna()).cumprod()
mkt_ann = (market_eq.iloc[-1] ** (252/len(market_eq)) - 1)
mkt_vol = market_daily.std() * np.sqrt(252)
mkt_sharpe = mkt_ann / mkt_vol if mkt_vol > 0 else 0
mkt_mdd = ((market_eq / market_eq.expanding().max()) - 1).min()

results = {}

# ============================================================
# Baseline
# ============================================================
print(f"\n[2] Baseline: Top150, Weekly, HV-filter")
df['comp'] = build_comp(df)
bt = RealisticBacktester(initial_cash=1_000_000, top_n=150, rebalance_freq='W', regime_filter=True, cash_regimes=['high_vol'])
r = bt.run(df, 'comp')
results['Baseline'] = r['summary']

# ============================================================
# OPT 1: Liquidity Filter
# ============================================================
print("[3] Liquidity Filter ...")
avg_amt = df.groupby('ts_code')['amount'].mean()
q20 = avg_amt.quantile(0.20)
df_liq = df[df['ts_code'].isin(avg_amt[avg_amt > q20].index)].copy()
df_liq['comp'] = build_comp(df_liq)
n1 = min(100, df_liq['ts_code'].nunique())
bt1 = RealisticBacktester(initial_cash=1_000_000, top_n=n1, rebalance_freq='W', regime_filter=True, cash_regimes=['high_vol'])
results['Liq Filter'] = bt1.run(df_liq, 'comp')['summary']

# ============================================================
# OPT 2: Industry Neutral
# ============================================================
print("[4] Industry Neutral ...")
df['comp_neutral'] = build_comp(df, neutral=True)
results['Ind Neutral'] = bt.run(df, 'comp_neutral')['summary']

# ============================================================
# OPT 3: Market Cap Segmentation
# ============================================================
print("[5] Market Cap Segmentation ...")
main_codes = df[df['industry'] == 'SZ_MAIN']['ts_code'].unique()
sme_codes = df[df['industry'] == 'SME']['ts_code'].unique()
gem_codes = df[df['industry'] == 'GEM']['ts_code'].unique()
print(f"  SZ_MAIN: {len(main_codes)}, SME: {len(sme_codes)}, GEM: {len(gem_codes)}")

for name, codes in [('SZ_Main', main_codes), ('SME', sme_codes), ('GEM', gem_codes)]:
    if len(codes) < 20: continue
    df_sub = df[df['ts_code'].isin(codes)].copy()
    df_sub['comp'] = build_comp(df_sub)
    n = min(50, len(codes))
    bt_sub = RealisticBacktester(initial_cash=1_000_000, top_n=n, rebalance_freq='W', regime_filter=True, cash_regimes=['high_vol'])
    results[f'{name} Top{n}'] = bt_sub.run(df_sub, 'comp')['summary']

# ============================================================
# OPT 4: Impact Cost
# ============================================================
print("[6] Impact Cost ...")
bt_cost = RealisticBacktester(initial_cash=1_000_000, top_n=150, rebalance_freq='W', regime_filter=True, cash_regimes=['high_vol'], slippage_rate=0.005)
results['Impact Cost'] = bt_cost.run(df, 'comp')['summary']

# ============================================================
# OPT 5: Combined Best
# ============================================================
print("[7] Combined Best ...")
df_best = df_liq.copy()
df_best['comp_best'] = build_comp(df_best, neutral=True)
n_b = min(100, df_best['ts_code'].nunique())
bt_b = RealisticBacktester(initial_cash=1_000_000, top_n=n_b, rebalance_freq='W', regime_filter=True, cash_regimes=['high_vol'])
r_b = bt_b.run(df_best, 'comp_best')
results['COMBINED BEST'] = r_b['summary']

# ============================================================
# Results
# ============================================================
print(f"\n{SEP}")
print("  ALL RESULTS")
print(SEP)
print(f"\n  {'Strategy':<25} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8}")
print(f"  {'-'*60}")
for name, s in results.items():
    if s:
        print(f"  {name:<25} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0)*100:>7.1f}% {s.get('max_drawdown',0)*100:>7.1f}% {s.get('win_rate',0)*100:>7.1f}%")
print(f"  {'Market (EW 792)':<25} {mkt_sharpe:>8.3f} {mkt_ann*100:>7.1f}% {mkt_mdd*100:>7.1f}%")

# ============================================================
# Chart
# ============================================================
fig, ax = plt.subplots(figsize=(14, 6))
plot_items = [
    ('Baseline', r.get('equity'), '#3498db'),
    ('Liq Filter', results.get('Liq Filter', {}), '#e67e22'),
    ('Ind Neutral', results.get('Ind Neutral', {}), '#9b59b6'),
    ('COMBINED BEST', r_b.get('equity'), '#2ecc71'),
]
for name, data, color in plot_items:
    if isinstance(data, dict):
        eq = data.get('equity')
    else:
        eq = data
    if eq is not None and hasattr(eq, 'empty') and not eq.empty:
        lw = 2 if 'COMBINED' in name else 1
        ax.plot(eq.index, eq.values, label=name, color=color, linewidth=lw)
ax.plot(market_eq.index, market_eq.values, label='Market', color='gray', linewidth=1, alpha=0.5)
ax.axhline(y=1.0, color='gray', linestyle='--', linewidth=0.5)
ax.set_title('Professional Optimization: Strategy Comparison', fontsize=14, fontweight='bold')
ax.set_ylabel('Portfolio Value')
ax.legend(fontsize=10)
plt.tight_layout()
fig.savefig(CHART_DIR / "professional_optimization.png", dpi=150, bbox_inches="tight")
plt.close(fig)
print(f"\n  Chart: reports/charts/professional_optimization.png")
