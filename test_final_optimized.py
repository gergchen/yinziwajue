"""
最终优化测试 - 找到最佳因子组合
"""
import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
from data.loader import load_data
from factors.factory import list_factors, get_factor
from evaluation.ic import calc_ic
from backtest.realistic_backtest import RealisticBacktester

print("=" * 80)
print("  Optimized Multi-Factor Backtest")
print("=" * 80)

df = load_data()
df = df.replace([float('inf'), float('-inf')], float('nan'))
for col in ['returns', 'next_return']:
    if col not in df.columns:
        df[col] = df.groupby('ts_code')['close'].pct_change()
        if col == 'next_return':
            df[col] = df.groupby('ts_code')['returns'].shift(-1)

# Compute all factors
for name in list_factors():
    try:
        factor = get_factor(name)
        df[name] = factor.compute(df)
    except:
        pass

# Calculate IC
factor_ics = {}
for name in list_factors():
    if name not in df.columns:
        continue
    try:
        cross = df.dropna(subset=[name, 'next_return'])
        ic = calc_ic(cross[name], cross['next_return'])
        factor_ics[name] = float(ic) if ic is not None and not np.isnan(ic) else 0.0
    except:
        factor_ics[name] = 0.0

# ============================================================
# Best combinations to test
# ============================================================
combos = {
    # 新因子组合: 均值回归 + 质量
    "MR+Quality": ['rsi_14', 'bollinger_pos', 'rolling_sharpe_60', 'return_consistency', 'dist_52w_high'],
    # 量价 + 高级动量
    "VolumePrice+AdvMom": ['obv_trend', 'smart_money_flow', 'volume_weighted_mom', 'momentum_acceleration', 'momentum_quality'],
    # 防御型 (已验证最好)
    "Defensive5": ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency', 'rolling_sharpe_60'],
    # 全新因子16个
    "All New (16)": [n for n in list_factors() if n not in [
        'momentum_20', 'momentum_60', 'momentum_120',
        'volatility_20', 'volatility_60', 'ATR_20',
        'turnover_rate', 'volume_ratio', 'amount_change',
        'ma_gap_20_60', 'price_above_ma60', 'trend_strength',
        'efficiency_ratio', 'up_efficiency', 'down_efficiency',
        'high_low_ratio', 'price_reversal_5', 'return_skew_20',
        'volume_trend', 'ma_gap_5_20',
    ]],
    # 最优: 防御 + 均值回归 + 质量
    "Optimized V7": ['momentum_120', 'volatility_60', 'dist_52w_high', 'return_consistency',
                      'rolling_sharpe_60', 'rsi_14', 'smart_money_flow', 'momentum_quality'],
    # 纯负IC因子 (反向使用)
    "Negative IC (反向)": sorted(factor_ics.items(), key=lambda x: x[1])[:5],
}

# Test different top_n values
for top_n in [10, 20, 30]:
    print(f"\n{'='*80}")
    print(f"  Top {top_n} Stocks, Monthly Rebalance")
    print(f"{'='*80}")
    print(f"{'Strategy':<30} {'Sharpe':>8} {'Annual':>8} {'MaxDD':>8} {'WinRate':>8} {'#Factors':>10}")
    print("-" * 80)

    bt = RealisticBacktester(initial_cash=1_000_000, top_n=top_n, rebalance_freq='M')

    for name, factors in combos.items():
        try:
            if isinstance(factors, list) and isinstance(factors[0], tuple):
                factor_list = [x[0] for x in factors]
            else:
                factor_list = [f for f in factors if f in df.columns]

            if not factor_list:
                continue

            df_copy = df.copy()
            composite = pd.Series(0.0, index=df_copy.index)
            valid = 0
            for col in factor_list:
                if col not in df_copy.columns:
                    continue
                z = df_copy.groupby('trade_date')[col].transform(
                    lambda x: (x - x.mean()) / (x.std() + 1e-10)
                )
                composite += z.fillna(0)
                valid += 1

            if valid == 0:
                continue

            df_copy['composite_v7'] = composite / valid
            result = bt.run(df_copy, 'composite_v7')
            s = result['summary']
            if s:
                print(f"{name:<30} {s.get('sharpe',0):>8.3f} {s.get('annual_return',0):>8.2%} {s.get('max_drawdown',0):>8.2%} {s.get('win_rate',0):>8.2%} {valid:>10}")
        except Exception as e:
            print(f"{name:<30}  ERR: {e}")

print(f"\n{'='*80}")
print("  Done.")
print(f"{'='*80}")
