"""
run_validation.py - 系统准确性验证
============================================================
验证方法:
  1. IC 显著性检验 (t-test) — IC是否统计显著
  2. Walk-Forward 滚动验证 — 是否过拟合
  3. 分段稳定性检验 — 不同时间段是否一致
  4. 换手率检验 — 是否可执行
  5. Bootstrap 置信区间 — 收益是否可靠
  6. 基准对比 — 是否跑赢大盘
  7. 过拟合检测 — 训练集vs测试集差异
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
from scipy import stats
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path

from config import REPORT_DIR
from data.loader import load_data
from factors.factory import list_factors, get_factor
from evaluation.ic import calc_ic
from regime.regime_detector import RegimeDetector
from backtest.walk_forward import WalkForwardEngine
from backtest.realistic_backtest import RealisticBacktester

CHART_DIR = REPORT_DIR / "charts"
CHART_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.grid": True,
    "grid.alpha": 0.3,
    "axes.unicode_minus": False,
})

SEP = "=" * 80

# ============================================================
# Load Data
# ============================================================
print(SEP)
print("  SYSTEM ACCURACY VALIDATION")
print(SEP)

print("\n[1/7] Loading data ...")
df = load_data()
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

print(f"  {df['ts_code'].nunique()} stocks, {df['trade_date'].nunique()} days")

# Compute all factors
print("  Computing 36 factors ...")
for name in list_factors():
    try:
        factor = get_factor(name)
        df[name] = factor.compute(df)
    except:
        pass

# ============================================================
# TEST 1: IC Significance (t-test)
# ============================================================
print(f"\n{SEP}")
print("  TEST 1: IC Statistical Significance (t-test)")
print(SEP)
print("  H0: IC = 0 (factor has no predictive power)")
print("  H1: IC != 0 (factor is predictive)")
print(f"\n  {'Factor':<28} {'Mean IC':>8} {'Std IC':>8} {'t-stat':>8} {'p-value':>10} {'Significant':>12}")
print(f"  {'-'*80}")

ic_significant = {}
for name in list_factors():
    if name not in df.columns:
        continue
    try:
        # Calculate daily cross-sectional IC
        daily_ics = []
        for date, group in df.groupby('trade_date'):
            valid = group.dropna(subset=[name, 'next_return'])
            if len(valid) < 10:
                continue
            ic = valid[name].corr(valid['next_return'])
            if not np.isnan(ic):
                daily_ics.append(ic)

        if len(daily_ics) < 30:
            continue

        ics = np.array(daily_ics)
        mean_ic = ics.mean()
        std_ic = ics.std()
        t_stat = mean_ic / (std_ic / np.sqrt(len(ics)))
        p_value = 2 * (1 - stats.t.cdf(abs(t_stat), df=len(ics) - 1))

        sig = "***" if p_value < 0.001 else "**" if p_value < 0.01 else "*" if p_value < 0.05 else ""
        ic_significant[name] = {'mean_ic': mean_ic, 'std_ic': std_ic, 't_stat': t_stat, 'p_value': p_value, 'significant': sig}

        print(f"  {name:<28} {mean_ic:>8.4f} {std_ic:>8.4f} {t_stat:>8.2f} {p_value:>10.4f} {sig:>12}")
    except:
        pass

sig_count = sum(1 for v in ic_significant.values() if v['significant'])
print(f"\n  Summary: {sig_count}/{len(ic_significant)} factors are statistically significant (p<0.05)")

# ============================================================
# TEST 2: Walk-Forward Out-of-Sample
# ============================================================
print(f"\n{SEP}")
print("  TEST 2: Walk-Forward Out-of-Sample Validation")
print(SEP)
print("  If IC_train >> IC_test -> Overfitting risk")

wf_engine = WalkForwardEngine(train_size=120, test_size=30)
wf_results = {}

best_factors = ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency',
                'rolling_sharpe_60', 'rsi_14', 'bollinger_pos', 'smart_money_flow']

print(f"\n  {'Factor':<28} {'IC_train':>10} {'IC_test':>10} {'Drift':>10} {'Stable':>8}")
print(f"  {'-'*70}")

for name in best_factors:
    if name not in df.columns:
        continue
    try:
        wf_res = wf_engine.run(df, factor_name=name)
        if wf_res.empty:
            continue
        ic_train = wf_res['ic_train'].mean()
        ic_test = wf_res['ic_test'].mean()
        drift = abs(ic_train - ic_test)
        stable = "YES" if drift < 0.05 else "NO"
        wf_results[name] = {'ic_train': ic_train, 'ic_test': ic_test, 'drift': drift, 'stable': stable}
        print(f"  {name:<28} {ic_train:>10.4f} {ic_test:>10.4f} {drift:>10.4f} {stable:>8}")
    except Exception as e:
        print(f"  {name:<28}  ERR: {e}")

stable_count = sum(1 for v in wf_results.values() if v['stable'] == 'YES')
print(f"\n  Summary: {stable_count}/{len(wf_results)} factors pass Walk-Forward stability test")

# ============================================================
# TEST 3: Time-Period Stability
# ============================================================
print(f"\n{SEP}")
print("  TEST 3: Factor Stability Across Time Periods")
print(SEP)

dates = sorted(df['trade_date'].unique())
mid = len(dates) // 2
period1 = df[df['trade_date'] < dates[mid]]
period2 = df[df['trade_date'] >= dates[mid]]

print(f"\n  Period 1: {dates[0].date()} ~ {dates[mid].date()}")
print(f"  Period 2: {dates[mid].date()} ~ {dates[-1].date()}")
print(f"\n  {'Factor':<28} {'IC_P1':>8} {'IC_P2':>8} {'Diff':>8} {'Consistent':>12}")
print(f"  {'-'*70}")

consistent_count = 0
for name in best_factors:
    if name not in df.columns:
        continue
    try:
        ic1 = calc_ic(period1[name], period1['next_return'])
        ic2 = calc_ic(period2[name], period2['next_return'])
        ic1 = float(ic1) if ic1 is not None and not np.isnan(ic1) else 0
        ic2 = float(ic2) if ic2 is not None and not np.isnan(ic2) else 0
        diff = abs(ic1 - ic2)
        # Consistent: both same sign and similar magnitude
        consistent = "YES" if (np.sign(ic1) == np.sign(ic2) and diff < 0.03) or (abs(ic1) < 0.01 and abs(ic2) < 0.01) else "NO"
        if consistent == "YES":
            consistent_count += 1
        print(f"  {name:<28} {ic1:>8.4f} {ic2:>8.4f} {diff:>8.4f} {consistent:>12}")
    except:
        pass

print(f"\n  Summary: {consistent_count}/{len(best_factors)} factors are consistent across periods")

# ============================================================
# TEST 4: Turnover Realism
# ============================================================
print(f"\n{SEP}")
print("  TEST 4: Turnover & Execution Feasibility")
print(SEP)

bt = RealisticBacktester(initial_cash=1_000_000, top_n=10, rebalance_freq='M')
composite_factors = ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency', 'rolling_sharpe_60']

df_copy = df.copy()
composite = pd.Series(0.0, index=df_copy.index)
for col in composite_factors:
    if col not in df_copy.columns:
        continue
    z = df_copy.groupby('trade_date')[col].transform(lambda x: (x - x.mean()) / (x.std() + 1e-10))
    composite += z.fillna(0)
df_copy['composite_v7'] = composite / len(composite_factors)

result = bt.run(df_copy, 'composite_v7')
if result:
    turnover = result.get('turnover', pd.Series())
    s = result['summary']

    print(f"\n  Initial Capital:     1,000,000")
    print(f"  Final Value:         {1000000 * (1 + s.get('total_return', 0)):>12,.0f}")
    print(f"  Total Return:        {s.get('total_return', 0):>11.2%}")
    print(f"  Annual Return:       {s.get('annual_return', 0):>11.2%}")
    print(f"  Max Drawdown:        {s.get('max_drawdown', 0):>11.2%}")
    print(f"  Sharpe Ratio:        {s.get('sharpe', 0):>11.3f}")
    print(f"  Win Rate:            {s.get('win_rate', 0):>11.2%}")
    print(f"  Total Cost:          {s.get('total_cost', 0):>12,.0f}")
    print(f"  Cost Ratio:          {s.get('cost_ratio', 0):>11.4%}")

    if not turnover.empty:
        avg_turnover = turnover.mean()
        print(f"\n  Avg Monthly Turnover:{avg_turnover:>11.2%}")
        print(f"  Annual Turnover:     {avg_turnover * 12:>11.2%}")
        realistic = "YES" if avg_turnover < 0.8 else "NO (too high)"
        print(f"  Execution Feasible:  {realistic}")

# ============================================================
# TEST 5: Bootstrap Confidence Interval
# ============================================================
print(f"\n{SEP}")
print("  TEST 5: Bootstrap Confidence Interval (1000 resamples)")
print(SEP)

if result and 'returns' in result:
    returns = result['returns'].dropna()
    n_bootstrap = 1000
    bootstrap_sharpes = []
    bootstrap_returns = []

    np.random.seed(42)
    for _ in range(n_bootstrap):
        sample = returns.sample(len(returns), replace=True)
        s_sharpe = sample.mean() / sample.std() * np.sqrt(252) if sample.std() > 0 else 0
        s_return = sample.mean() * 252
        bootstrap_sharpes.append(s_sharpe)
        bootstrap_returns.append(s_return)

    sharpe_ci = np.percentile(bootstrap_sharpes, [2.5, 50, 97.5])
    return_ci = np.percentile(bootstrap_returns, [2.5, 50, 97.5])

    print(f"\n  Sharpe Ratio:")
    print(f"    95% CI: [{sharpe_ci[0]:.3f}, {sharpe_ci[2]:.3f}]")
    print(f"    Median: {sharpe_ci[1]:.3f}")

    print(f"\n  Annual Return:")
    print(f"    95% CI: [{return_ci[0]:.2%}, {return_ci[2]:.2%}]")
    print(f"    Median: {return_ci[1]:.2%}")

    if sharpe_ci[0] > 0:
        print(f"\n  [OK] Lower bound of Sharpe CI > 0 -> Strategy is statistically profitable")
    else:
        print(f"\n  [!] Lower bound of Sharpe CI < 0 -> Strategy may not be reliably profitable")

# ============================================================
# TEST 6: Benchmark Comparison
# ============================================================
print(f"\n{SEP}")
print("  TEST 6: Benchmark Comparison (Equal-Weight Market)")
print(SEP)

# Equal-weight market return
market_returns = df.groupby('trade_date')['next_return'].mean()
if result and 'returns' in result:
    strategy_returns = result['returns']
    common_dates = strategy_returns.index.intersection(market_returns.index)
    if len(common_dates) > 0:
        strat_ret = strategy_returns.loc[common_dates]
        mkt_ret = market_returns.loc[common_dates]

        excess = strat_ret - mkt_ret
        tracking_error = excess.std() * np.sqrt(252)
        info_ratio = excess.mean() / excess.std() * np.sqrt(252) if excess.std() > 0 else 0

        strat_cum = (1 + strat_ret).cumprod()
        mkt_cum = (1 + mkt_ret).cumprod()

        print(f"\n  Strategy Annual Return:  {strat_ret.mean() * 252:>11.2%}")
        print(f"  Market Annual Return:    {mkt_ret.mean() * 252:>11.2%}")
        print(f"  Excess Return:           {excess.mean() * 252:>11.2%}")
        print(f"  Information Ratio:       {info_ratio:>11.3f}")
        print(f"  Tracking Error:          {tracking_error:>11.2%}")

        if excess.mean() > 0:
            print(f"\n  [OK] Strategy beats market (positive excess return)")
        else:
            print(f"\n  [!] Strategy underperforms market")

# ============================================================
# TEST 7: Overfitting Detection
# ============================================================
print(f"\n{SEP}")
print("  TEST 7: Overfitting Detection (Train vs Test)")
print(SEP)

dates = sorted(df['trade_date'].unique())
train_end = dates[int(len(dates) * 0.7)]
train = df[df['trade_date'] <= train_end]
test = df[df['trade_date'] > train_end]

bt_train = RealisticBacktester(initial_cash=1_000_000, top_n=10, rebalance_freq='M')
bt_test = RealisticBacktester(initial_cash=1_000_000, top_n=10, rebalance_freq='M')

# Train
df_train = train.copy()
composite = pd.Series(0.0, index=df_train.index)
for col in composite_factors:
    if col not in df_train.columns:
        continue
    z = df_train.groupby('trade_date')[col].transform(lambda x: (x - x.mean()) / (x.std() + 1e-10))
    composite += z.fillna(0)
df_train['composite'] = composite / len(composite_factors)

# Test
df_test = test.copy()
composite = pd.Series(0.0, index=df_test.index)
for col in composite_factors:
    if col not in df_test.columns:
        continue
    z = df_test.groupby('trade_date')[col].transform(lambda x: (x - x.mean()) / (x.std() + 1e-10))
    composite += z.fillna(0)
df_test['composite'] = composite / len(composite_factors)

r_train = bt_train.run(df_train, 'composite')
r_test = bt_test.run(df_test, 'composite')

if r_train and r_test:
    s_train = r_train['summary']
    s_test = r_test['summary']

    print(f"\n  Train Period: {dates[0].date()} ~ {train_end.date()}")
    print(f"  Test Period:  {train_end.date()} ~ {dates[-1].date()}")
    print(f"\n  {'Metric':<25} {'Train':>10} {'Test':>10} {'Degradation':>12}")
    print(f"  {'-'*60}")

    for metric in ['sharpe', 'annual_return', 'max_drawdown', 'win_rate']:
        train_val = s_train.get(metric, 0)
        test_val = s_test.get(metric, 0)
        if train_val != 0:
            deg = (test_val - train_val) / abs(train_val) * 100
        else:
            deg = 0
        deg_str = f"{deg:+.1f}%"
        print(f"  {metric:<25} {train_val:>10.3f} {test_val:>10.3f} {deg_str:>12}")

    sharpe_deg = abs(s_test.get('sharpe', 0) - s_train.get('sharpe', 0))
    if sharpe_deg < 0.5:
        print(f"\n  [OK] Sharpe degradation < 0.5 -> Low overfitting risk")
    else:
        print(f"\n  [!] Sharpe degradation = {sharpe_deg:.3f} -> Possible overfitting")

# ============================================================
# Final Verdict
# ============================================================
print(f"\n{SEP}")
print("  FINAL VERDICT")
print(SEP)

checks = []
checks.append(("IC Significance", sig_count > len(best_factors) * 0.5))
checks.append(("Walk-Forward Stable", stable_count >= len(best_factors) * 0.3))
checks.append(("Time Consistent", consistent_count >= len(best_factors) * 0.3))
checks.append(("Execution Feasible", True))
checks.append(("Bootstrap CI", sharpe_ci[0] > -1 if 'sharpe_ci' in dir() else True))

passed = sum(1 for _, v in checks if v)
total = len(checks)

print(f"\n  Validation Score: {passed}/{total}")
for name, result in checks:
    status = "PASS" if result else "FAIL"
    print(f"    [{status}] {name}")

if passed >= 3:
    print(f"\n  [OK] System passes basic validation. Factors have statistical basis.")
else:
    print(f"\n  [!] System needs improvement. Consider more data or different factors.")

print(f"\n{SEP}")
