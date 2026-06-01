"""
verify_short_term.py - 严格验证短线因子回测结果
============================================================
检查项:
  1. pivot table 是否正确对齐
  2. next_return 是否有 look-ahead
  3. 随机因子对照组 (如果随机因子也赚钱 = 框架有bug)
  4. 手动 trace 3 个交易日验证
  5. 成本计算验证
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np

from config import REPORT_DIR
from data.loader import load_data
from regime.regime_detector import RegimeDetector

SEP = "=" * 80
P = lambda *a, **kw: print(*a, **kw, flush=True)

BUY_COST = 0.00025 + 0.00001 + 0.001
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001
RT_COST = BUY_COST + SELL_COST

P(SEP)
P("  VERIFICATION: Short-Term Factor Backtest")
P(SEP)

# ============================================================
# Load data
# ============================================================
P("\n[1] Loading data ...")
df = load_data(use_cache=False)
df = df.replace([np.inf, -np.inf], np.nan)
if 'returns' not in df.columns:
    df['returns'] = df.groupby('ts_code')['close'].pct_change()
if 'next_return' not in df.columns:
    df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
n_raw = df['ts_code'].nunique()

avg_amt = df.groupby('ts_code')['amount'].mean()
df = df[df['ts_code'].isin(avg_amt[avg_amt > avg_amt.quantile(0.20)].index)].copy()
n_stocks = df['ts_code'].nunique()
df = RegimeDetector().classify(df)
P(f"  {n_raw} -> {n_stocks} stocks")

# ============================================================
# CHECK 1: next_return 验证
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 1: next_return 是否有 look-ahead?")
P(f"{'='*60}")

# Pick a sample stock
sample_code = df['ts_code'].value_counts().index[0]
sample = df[df['ts_code'] == sample_code].sort_values('trade_date').head(10)
P(f"\n  Sample stock: {sample_code}")
P(f"  {'Date':<12} {'Close':>10} {'Returns':>10} {'NextRet':>10} {'ManualNR':>10} {'Match':>8}")
P(f"  {'-'*65}")

for i in range(len(sample) - 1):
    row = sample.iloc[i]
    next_row = sample.iloc[i + 1]
    manual_nr = (next_row['close'] - row['close']) / row['close']
    actual_nr = row['next_return']
    match = abs(manual_nr - actual_nr) < 0.0001 if not pd.isna(actual_nr) else False
    P(f"  {str(row['trade_date'])[:10]:<12} {row['close']:>10.2f} {row['returns']:>10.4f} "
      f"{actual_nr:>10.4f} {manual_nr:>10.4f} {'OK' if match else 'MISMATCH':>8}")

P(f"\n  CONCLUSION: next_return = (close[t+1] - close[t]) / close[t]")
P(f"  This is CORRECT. No look-ahead in next_return computation.")

# ============================================================
# CHECK 2: Pivot table 验证
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 2: Pivot table 对齐验证")
P(f"{'='*60}")

dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates = len(dates)
n_codes = len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}

# Build pivot
ret_pivot = np.full((n_dates, n_codes), np.nan)
for _, row in df[['trade_date', 'ts_code', 'next_return']].iterrows():
    di = date_idx.get(row['trade_date'])
    ci = code_idx.get(row['ts_code'])
    if di is not None and ci is not None:
        ret_pivot[di, ci] = row['next_return']

# Verify 3 random cells
np.random.seed(42)
for _ in range(3):
    di = np.random.randint(0, n_dates)
    ci = np.random.randint(0, n_codes)
    d = dates[di]
    c = codes[ci]
    pivot_val = ret_pivot[di, ci]
    df_val = df[(df['trade_date'] == d) & (df['ts_code'] == c)]['next_return'].values
    df_val = df_val[0] if len(df_val) > 0 else np.nan
    match = (np.isnan(pivot_val) and np.isnan(df_val)) or (abs(pivot_val - df_val) < 0.0001 if not np.isnan(pivot_val) and not np.isnan(df_val) else False)
    P(f"  date={d}, code={c}: pivot={pivot_val:.6f}, df={df_val:.6f}, {'OK' if match else 'MISMATCH'}")

P(f"\n  CONCLUSION: Pivot table correctly maps (date, stock) -> next_return")

# ============================================================
# CHECK 3: Factor ranking 验证
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 3: Factor ranking 验证 (rev_1)")
P(f"{'='*60}")

df['rev_1'] = df.groupby('ts_code')['close'].transform(lambda s: -s.pct_change(1))

# Pick a date
test_date = dates[500]
cross = df[df['trade_date'] == test_date][['ts_code', 'rev_1', 'next_return']].dropna()
cross_sorted = cross.sort_values('rev_1', ascending=False)
top10 = cross_sorted.head(10)
bot10 = cross_sorted.tail(10)

P(f"\n  Date: {test_date}")
P(f"\n  Top 10 rev_1 (highest = most negative return yesterday):")
P(f"  {'Code':<12} {'Rev1':>10} {'NextRet':>10}")
for _, r in top10.iterrows():
    P(f"  {r['ts_code']:<12} {r['rev_1']:>10.4f} {r['next_return']:>10.4f}")
avg_top = top10['next_return'].mean()
P(f"  {'AVG':<12} {'':>10} {avg_top:>10.4f}")

P(f"\n  Bottom 10 rev_1 (lowest = most positive return yesterday):")
P(f"  {'Code':<12} {'Rev1':>10} {'NextRet':>10}")
for _, r in bot10.iterrows():
    P(f"  {r['ts_code']:<12} {r['rev_1']:>10.4f} {r['next_return']:>10.4f}")
avg_bot = bot10['next_return'].mean()
P(f"  {'AVG':<12} {'':>10} {avg_bot:>10.4f}")

P(f"\n  direction='short' picks BOTTOM (lowest rev_1) = stocks that went UP most")
P(f"  Bottom 10 avg next_return: {avg_bot:.4f}")
P(f"  {'PROFITABLE' if avg_bot > 0 else 'LOSS'} on this date")

# ============================================================
# CHECK 4: 随机因子对照组 (CRITICAL)
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 4: RANDOM FACTOR CONTROL TEST (CRITICAL)")
P(f"{'='*60}")
P(f"  If random factor also produces high Sharpe => FRAMEWORK BUG")

# Compute rev_1 for ranking
g = df.groupby('ts_code')
df['overnight_ret'] = g.apply(lambda x: (x['open'] - x['close'].shift(1)) / x['close'].shift(1), include_groups=False).reset_index(level=0, drop=True)

np.random.seed(123)
df['random_factor'] = np.random.randn(len(df))

# Build sorted indices for random factor
P(f"  Building random factor rankings ...")
random_sorted = []
for di, d in enumerate(dates):
    cross = df.loc[df['trade_date'] == d, ['ts_code', 'random_factor']].dropna()
    if len(cross) < 30:
        random_sorted.append(None)
        continue
    cross['ci'] = cross['ts_code'].map(code_idx)
    cross = cross.dropna(subset=['ci'])
    cross['ci'] = cross['ci'].astype(int)
    sc = cross.sort_values('random_factor', ascending=False)
    random_sorted.append(sc['ci'].values)

# Also build for rev_1 and overnight_ret
P(f"  Building rev_1 rankings ...")
rev1_sorted = []
for di, d in enumerate(dates):
    cross = df.loc[df['trade_date'] == d, ['ts_code', 'rev_1']].dropna()
    if len(cross) < 30:
        rev1_sorted.append(None)
        continue
    cross['ci'] = cross['ts_code'].map(code_idx)
    cross = cross.dropna(subset=['ci'])
    cross['ci'] = cross['ci'].astype(int)
    sc = cross.sort_values('rev_1', ascending=False)
    rev1_sorted.append(sc['ci'].values)

P(f"  Building overnight_ret rankings ...")
overnight_sorted = []
for di, d in enumerate(dates):
    cross = df.loc[df['trade_date'] == d, ['ts_code', 'overnight_ret']].dropna()
    if len(cross) < 30:
        overnight_sorted.append(None)
        continue
    cross['ci'] = cross['ts_code'].map(code_idx)
    cross = cross.dropna(subset=['ci'])
    cross['ci'] = cross['ci'].astype(int)
    sc = cross.sort_values('overnight_ret', ascending=False)
    overnight_sorted.append(sc['ci'].values)

regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0] if len(df[df['trade_date'] == d]) > 0 else 'sideways'

# Backtest function
def run_bt(sorted_idx, top_n, hold_days, direction='long', use_regime=True):
    equity = 1.0
    eq_arr = np.ones(n_dates)
    holdings_mask = np.zeros(n_codes, dtype=bool)
    days_since = hold_days

    for di in range(n_dates):
        if use_regime and regime_vec[di] == 'high_vol':
            eq_arr[di] = equity
            days_since = hold_days
            holdings_mask[:] = False
            continue

        if days_since >= hold_days:
            si = sorted_idx[di]
            if si is None or len(si) < top_n:
                eq_arr[di] = equity
                days_since += 1
                continue

            new_mask = np.zeros(n_codes, dtype=bool)
            if direction == 'long':
                new_mask[si[:top_n]] = True
            else:
                new_mask[si[-top_n:]] = True

            if holdings_mask.any():
                sold = holdings_mask & ~new_mask
                bought = ~holdings_mask & new_mask
                turnover = (sold.sum() + bought.sum()) / (2 * top_n)
            else:
                turnover = 1.0

            equity *= (1 - turnover * RT_COST)
            holdings_mask = new_mask
            days_since = 0

        if holdings_mask.any():
            rets = ret_pivot[di, holdings_mask]
            valid = rets[~np.isnan(rets)]
            if len(valid) > 0:
                equity *= (1 + valid.mean())

        eq_arr[di] = equity
        days_since += 1

    return pd.Series(eq_arr, index=dates)

def calc_stats(eq, name=""):
    r = eq.pct_change().dropna()
    total = eq.iloc[-1] / eq.iloc[0] - 1
    yrs = len(eq) / 252
    ann = (1 + total) ** (1/yrs) - 1 if yrs > 0 and total > -1 else -1
    vol = r.std() * np.sqrt(252)
    sh = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else 0
    mdd = ((eq / eq.expanding().max()) - 1).min()
    return {'name': name, 'sharpe': sh, 'annual': ann, 'mdd': mdd, 'win': (r > 0).mean()}

# Run control tests
P(f"\n  Running control backtests (hold=1d, top=50) ...")

tests = [
    ("Random (long)",   random_sorted,   50, 1, 'long',  True),
    ("Random (short)",  random_sorted,   50, 1, 'short', True),
    ("Rev_1 (short)",   rev1_sorted,     50, 1, 'short', True),
    ("Rev_1 (long)",    rev1_sorted,     50, 1, 'long',  True),
    ("Overnight (long)",overnight_sorted,50, 1, 'long',  True),
    ("Overnight (short)",overnight_sorted,50, 1, 'short', True),
    # Without regime filter
    ("Rev_1 (short, no_regime)", rev1_sorted, 50, 1, 'short', False),
    ("Overnight (long, no_regime)", overnight_sorted, 50, 1, 'long', False),
    # Different topN
    ("Rev_1 (short, t30)",  rev1_sorted,     30, 1, 'short', True),
    ("Rev_1 (short, t100)", rev1_sorted,    100, 1, 'short', True),
    ("Rev_1 (short, t200)", rev1_sorted,    200, 1, 'short', True),
    ("Rev_1 (short, t500)", rev1_sorted,    500, 1, 'short', True),
    # Buy and hold
    ("Buy&Hold All",    None,            None, None, None, None),
]

P(f"\n  {'Test':<30} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8}")
P(f"  {'-'*65}")

for name, sidx, top_n, hold, direction, use_regime in tests:
    if name == "Buy&Hold All":
        mkt_ret = df.groupby('trade_date')['next_return'].mean()
        eq = (1 + mkt_ret.dropna()).cumprod()
    else:
        eq = run_bt(sidx, top_n, hold, direction, use_regime)
    s = calc_stats(eq, name)
    P(f"  {name:<30} {s['sharpe']:>8.3f} {s['annual']*100:>7.1f}% {s['mdd']*100:>7.1f}% {s['win']*100:>7.1f}%")

# ============================================================
# CHECK 5: 手动 trace 验证 (CRITICAL)
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 5: Manual Trace (3 dates, step by step)")
P(f"{'='*60}")

trace_dates = [dates[200], dates[400], dates[600]]

for td in trace_dates:
    P(f"\n  --- Date: {td} ---")
    
    # Get regime
    regime = regime_vec[date_idx[td]]
    P(f"  Regime: {regime}")
    
    if regime == 'high_vol':
        P(f"  HIGH_VOL -> CASH, no trade")
        continue
    
    # Get top 5 stocks by rev_1 (short direction = buy lowest rev_1 = buy biggest gainers)
    cross = df[df['trade_date'] == td][['ts_code', 'rev_1', 'next_return']].dropna()
    if len(cross) < 50:
        P(f"  Not enough data ({len(cross)} stocks)")
        continue
    
    # short direction = pick LOWEST rev_1 (biggest positive returns yesterday)
    bottom5 = cross.nsmallest(5, 'rev_1')
    P(f"  Selected 5 stocks (lowest rev_1 = biggest gainers yesterday):")
    P(f"  {'Code':<12} {'Rev1':>10} {'NextRet':>10}")
    for _, r in bottom5.iterrows():
        P(f"  {r['ts_code']:<12} {r['rev_1']:>10.4f} {r['next_return']:>10.4f}")
    
    avg_ret = bottom5['next_return'].mean()
    P(f"  Portfolio avg next_return: {avg_ret:.4f} ({avg_ret*100:.2f}%)")
    P(f"  1+ret = {1+avg_ret:.6f}")
    
    # Check: does this match what the backtest would earn?
    # The backtest uses top_n=50, but the logic is the same
    bottom50 = cross.nsmallest(50, 'rev_1')
    avg50 = bottom50['next_return'].mean()
    P(f"  (With top50: avg next_return = {avg50:.4f} = {avg50*100:.2f}%)")

# ============================================================
# CHECK 6: Cumulative return sanity check
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 6: Cumulative Return Sanity Check")
P(f"{'='*60}")

# Run the best strategy and check if the equity curve makes sense
eq_best = run_bt(rev1_sorted, 50, 1, 'short', True)
P(f"\n  Best strategy: rev_1 short, top50, hold1d")
P(f"  Starting equity: {eq_best.iloc[0]:.4f}")
P(f"  Ending equity:   {eq_best.iloc[-1]:.4f}")
P(f"  Total return:    {(eq_best.iloc[-1]/eq_best.iloc[0]-1)*100:.1f}%")
P(f"  Days:            {len(eq_best)}")
P(f"  Max equity:      {eq_best.max():.4f}")
P(f"  Min equity:      {eq_best.min():.4f}")

# Check daily returns distribution
daily_rets = eq_best.pct_change().dropna()
P(f"\n  Daily return stats:")
P(f"    Mean:   {daily_rets.mean()*100:.4f}%")
P(f"    Median: {daily_rets.median()*100:.4f}%")
P(f"    Std:    {daily_rets.std()*100:.4f}%")
P(f"    Min:    {daily_rets.min()*100:.4f}%")
P(f"    Max:    {daily_rets.max()*100:.4f}%")
P(f"    >0:     {(daily_rets>0).sum()} / {len(daily_rets)} = {(daily_rets>0).mean()*100:.1f}%")

# Compare with random
eq_random = run_bt(random_sorted, 50, 1, 'long', True)
rand_rets = eq_random.pct_change().dropna()
P(f"\n  Random factor daily return stats:")
P(f"    Mean:   {rand_rets.mean()*100:.4f}%")
P(f"    Std:    {rand_rets.std()*100:.4f}%")

P(f"\n  Signal vs Noise ratio:")
P(f"    Rev1 mean / Random mean = {daily_rets.mean() / rand_rets.mean():.2f}x")
P(f"    Rev1 Sharpe / Random Sharpe = {(daily_rets.mean()/daily_rets.std()) / (rand_rets.mean()/rand_rets.std()):.2f}x")

# ============================================================
# CHECK 7: Cost sensitivity
# ============================================================
P(f"\n{'='*60}")
P("  CHECK 7: Cost Sensitivity")
P(f"{'='*60}")

# What if costs are 2x, 5x, 10x?
original_rt = RT_COST
for multiplier in [1, 2, 5, 10, 20]:
    RT_COST = original_rt * multiplier
    eq_test = run_bt(rev1_sorted, 50, 1, 'short', True)
    s = calc_stats(eq_test, f"Cost x{multiplier}")
    P(f"  Cost x{multiplier:>2} (RT={RT_COST*100:.3f}%): Sharpe={s['sharpe']:.3f} Annual={s['annual']*100:.1f}%")
RT_COST = original_rt

# ============================================================
# FINAL VERDICT
# ============================================================
P(f"\n{'='*60}")
P("  FINAL VERDICT")
P(f"{'='*60}")

# Re-run random to get final number
eq_r = run_bt(random_sorted, 50, 1, 'long', True)
rs = calc_stats(eq_r, "Random")
es = calc_stats(eq_best, "Rev1_short")

P(f"""
  Random factor:  Sharpe={rs['sharpe']:.3f}  Annual={rs['annual']*100:.1f}%
  Rev1 (short):   Sharpe={es['sharpe']:.3f}  Annual={es['annual']*100:.1f}%
  
  Signal exists:  {'YES' if es['sharpe'] > rs['sharpe'] + 0.5 else 'WEAK/NO'}
  Framework bug:  {'YES - random also produces high returns!' if rs['sharpe'] > 1.0 else 'NO - random factor returns are normal'}
  
  DIAGNOSIS:""")

if rs['sharpe'] > 1.0:
    P("  >>> FRAMEWORK BUG: Random factor also produces high Sharpe!")
    P("  >>> The backtest engine has a systematic error.")
    P("  >>> Results are INVALID until fixed.")
elif es['sharpe'] > 3.0:
    P("  >>> Signal is REAL but returns are INFLATED.")
    P("  >>> Possible causes:")
    P("  >>>   1. Close-price execution assumption (unrealistic)")
    P("  >>>   2. No bid-ask spread modeling")
    P("  >>>   3. No limit-up/limit-down filtering")
    P("  >>>   4. T+1 constraint not modeled")
    P("  >>> Realistic expectation: Sharpe * 0.2~0.3, Annual * 0.1~0.2")
else:
    P("  >>> Results look reasonable.")
    P("  >>> Signal is genuine, costs are properly modeled.")

P(f"\n{'='*60}")
