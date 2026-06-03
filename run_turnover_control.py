"""
run_turnover_control.py - 换手率控制版多因子回测
============================================================
策略:
  1. 只在信号反转时换仓 (持仓不在TopN才卖)
  2. 换手率惩罚 (每1%换手额外扣0.05%)
  3. 对比不同换手控制强度
============================================================
"""
import sys, os, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd, numpy as np
from data.loader import load_data
from regime.regime_detector import RegimeDetector

P = lambda *a, **kw: print(*a, **kw, flush=True)
BUY_COST = 0.00025 + 0.00001 + 0.001
SELL_COST = 0.00025 + 0.001 + 0.00001 + 0.001
RT_COST = BUY_COST + SELL_COST

FACTORS = {
    'overnight_ret':  {'dir': 'long',  'w': 1.0},
    'rev_1':          {'dir': 'short', 'w': 1.0},
    'close_position': {'dir': 'long',  'w': 0.8},
    'intraday_mom':   {'dir': 'long',  'w': 0.8},
    'amihud_5':       {'dir': 'long',  'w': 0.5},
    'volume_shock':   {'dir': 'short', 'w': 0.5},
    'low_vol_60':     {'dir': 'short', 'w': 0.6},
    'rev_3':          {'dir': 'short', 'w': 0.6},
}

BEST_COMBO = ['rev_1', 'volume_shock', 'low_vol_60']

P("=" * 70)
P("  TURNOVER-CONTROLLED MULTI-FACTOR BACKTEST")
P("=" * 70)

P("\n[1] Loading ...")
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
P(f"  {n_raw} -> {n_stocks}")

P("[2] Regime ...")
df = RegimeDetector().classify(df)

P("[3] Factors ...")
g = df.groupby('ts_code')
df['overnight_ret'] = g.apply(lambda x: (x['open'] - x['close'].shift(1)) / x['close'].shift(1), include_groups=False).reset_index(level=0, drop=True)
df['rev_1'] = g['close'].transform(lambda s: -s.pct_change(1))
df['rev_3'] = g['close'].transform(lambda s: -s.pct_change(3))
df['intraday_mom'] = (df['close'] - df['open']) / df['open']
df['close_position'] = (df['close'] - df['low']) / (df['high'] - df['low']).replace(0, np.nan)
df['amihud_5'] = g.apply(lambda x: (x['returns'].abs() / x['amount'].replace(0, np.nan) * 1e8).rolling(5, min_periods=3).mean(), include_groups=False).reset_index(level=0, drop=True)
df['volume_shock'] = g['vol'].transform(lambda s: s / s.rolling(5, min_periods=3).mean())
df['low_vol_60'] = g['returns'].transform(lambda s: s.rolling(60, min_periods=40).std())

P("[4] Pivots ...")
dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates, n_codes = len(dates), len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}

ret_pivot = np.full((n_dates, n_codes), np.nan)
fp = {fn: np.full((n_dates, n_codes), np.nan) for fn in FACTORS}
cols = ['trade_date', 'ts_code', 'next_return'] + list(FACTORS.keys())
for _, row in df[cols].iterrows():
    di = date_idx.get(row['trade_date'])
    ci = code_idx.get(row['ts_code'])
    if di is None or ci is None: continue
    ret_pivot[di, ci] = row['next_return']
    for fn in FACTORS:
        v = row.get(fn)
        if v is not None and not pd.isna(v):
            fp[fn][di, ci] = v

regime_vec = np.empty(n_dates, dtype='U10')
for d in dates:
    regime_vec[date_idx[d]] = df.loc[df['trade_date'] == d, 'regime'].iloc[0]
P(f"  {n_dates}x{n_codes}")

# Market
mkt_dr = np.nanmean(ret_pivot, axis=1)

# ============================================================
# Composite
# ============================================================
def make_composite(factor_list):
    composite = np.full((n_dates, n_codes), np.nan)
    total_w = sum(FACTORS[f]['w'] for f in factor_list)
    for fn in factor_list:
        cfg = FACTORS[fn]
        w = cfg['w'] / total_w
        direction = cfg['dir']
        for di in range(n_dates):
            row = fp[fn][di]
            valid = ~np.isnan(row)
            if valid.sum() < 30: continue
            mu = np.nanmean(row)
            sigma = np.nanstd(row)
            if sigma < 1e-10: continue
            z = (row - mu) / sigma
            if direction == 'short': z = -z
            prev = composite[di]
            composite[di] = np.where(valid, np.where(np.isnan(prev), 0, prev) + z * w, prev)
    return composite

# ============================================================
# Turnover-controlled backtest
# ============================================================
def run_tc(composite, top_n, mode='replace', max_turnover=1.0, penalty=0.0):
    """
    mode:
      'replace' = 只替换掉出TopN的 (最低换手)
      'full'    = 每天全换 (原始行为)
      'cap'     = 每天最多换max_turnover比例
    penalty: 每1%换手额外扣除的成本
    """
    equity = 1.0
    holdings = np.zeros(n_codes, dtype=bool)
    daily_rets = []
    turn_log = []

    for di in range(n_dates):
        if regime_vec[di] == 'high_vol':
            holdings[:] = False
            daily_rets.append(0); turn_log.append(0)
            continue

        scores = composite[di]
        valid = ~np.isnan(scores)
        if valid.sum() < top_n:
            ret = 0
            if holdings.any():
                r = ret_pivot[di, holdings]
                v = r[~np.isnan(r)]
                if len(v) > 0: ret = v.mean()
            equity *= (1 + ret)
            daily_rets.append(ret); turn_log.append(0)
            continue

        vi = np.where(valid)[0]
        vs = scores[vi]
        top = vi[np.argsort(-vs)[:top_n]]
        target = np.zeros(n_codes, dtype=bool)
        target[top] = True

        if mode == 'full':
            # 每天全换
            if holdings.any():
                sold = (holdings & ~target).sum()
                bought = (~holdings & target).sum()
                turn = (sold + bought) / (2 * top_n)
            else:
                turn = 1.0
            holdings = target.copy()

        elif mode == 'replace':
            # 只替换掉出TopN的
            still_in = holdings & target  # 还在TopN的
            dropped = holdings & ~target   # 掉出TopN的
            slots = dropped.sum()          # 空出来的位置
            new_picks = target & ~holdings # 新进入TopN的
            # 从新进入的里面选slots个填补
            if slots > 0 and new_picks.sum() > 0:
                new_idx = np.where(new_picks)[0]
                add = new_idx[:slots]
                holdings = still_in.copy()
                holdings[add] = True
                turn = slots / top_n
            else:
                turn = 0

        elif mode == 'cap':
            # 每天最多换max_turnover比例
            if holdings.any():
                need_sell = holdings & ~target
                need_buy_count = need_sell.sum()
                max_change = int(top_n * max_turnover)
                if need_buy_count > max_change:
                    # 只换一部分
                    sell_idx = np.where(need_sell)[0][:max_change]
                    buy_candidates = target & ~holdings
                    buy_idx = np.where(buy_candidates)[0][:max_change]
                    holdings[sell_idx] = False
                    holdings[buy_idx] = True
                    turn = max_change / top_n
                else:
                    holdings = target.copy()
                    turn = need_buy_count / top_n
            else:
                holdings = target.copy()
                turn = 1.0

        # Cost
        cost = turn * RT_COST + turn * penalty
        equity *= (1 - cost)
        turn_log.append(turn)

        # Return
        ret = 0
        if holdings.any():
            r = ret_pivot[di, holdings]
            v = r[~np.isnan(r)]
            if len(v) > 0: ret = v.mean()
        equity *= (1 + ret)
        daily_rets.append(ret)

    return np.array(daily_rets), np.array(turn_log), equity

def report(name, dr, tl, eq):
    sh = np.nanmean(dr) / np.nanstd(dr) * np.sqrt(252) if np.nanstd(dr) > 0 else 0
    ann = (eq ** (252/n_dates) - 1) if eq > 0 else -1
    avg_turn = np.mean(tl[tl > 0]) if (tl > 0).any() else 0
    annual_turn = np.sum(tl) * 252 / n_dates
    annual_cost = annual_turn * RT_COST
    win = (dr > 0).mean()
    return sh, ann, avg_turn, annual_turn, annual_cost, win

# ============================================================
# Run matrix
# ============================================================
comp = make_composite(BEST_COMBO)

configs = [
    ("Original (full replace)", "full",   1.0, 0.0),
    ("Replace only (signal)",   "replace", 1.0, 0.0),
    ("Cap 30%/day",            "cap",     0.3, 0.0),
    ("Cap 20%/day",            "cap",     0.2, 0.0),
    ("Cap 10%/day",            "cap",     0.1, 0.0),
    ("Replace + penalty 0.1%", "replace", 1.0, 0.001),
    ("Replace + penalty 0.2%", "replace", 1.0, 0.002),
    ("Replace + penalty 0.5%", "replace", 1.0, 0.005),
    ("Cap20% + penalty 0.1%",  "cap",     0.2, 0.001),
    ("Cap10% + penalty 0.2%",  "cap",     0.1, 0.002),
]

# Also test different combos with replace mode
combo_configs = [
    (['rev_1', 'volume_shock', 'low_vol_60'], "Rev1d+VolShk+LowVol"),
    (['rev_1', 'volume_shock'],               "Rev1d+VolShk"),
    (['rev_1', 'low_vol_60'],                 "Rev1d+LowVol"),
    (['overnight_ret', 'rev_1', 'close_position'], "Overnight+Rev1d+ClosePos"),
    (['rev_1'],                               "Rev1d only"),
    (['overnight_ret'],                       "Overnight only"),
    (['rev_1', 'volume_shock', 'low_vol_60', 'overnight_ret', 'close_position'], "5-Factor"),
    (list(FACTORS.keys()),                    "Full 8-Factor"),
]

P(f"\n{'='*70}")
P(f"  PART 1: TURNOVER CONTROL (Best combo: Rev1d+VolShk+LowVol)")
P(f"{'='*70}")
P(f"\n  {'Config':<28} {'Sharpe':>8} {'Annual':>8} {'AvgTurn':>8} {'AnnTurn':>8} {'AnnCost':>8} {'Win%':>6}")
P(f"  {'-'*78}")

for name, mode, max_t, pen in configs:
    dr, tl, eq = run_tc(comp, 50, mode, max_t, pen)
    sh, ann, at, ant, ac, win = report(name, dr, tl, eq)
    P(f"  {name:<28} {sh:>8.3f} {ann*100:>7.1f}% {at*100:>7.1f}% {ant*100:>7.0f}% {ac*100:>7.1f}% {win*100:>5.1f}%")

P(f"\n{'='*70}")
P(f"  PART 2: COMBO RANKING (Replace mode, no penalty)")
P(f"{'='*70}")
P(f"\n  {'Combo':<35} {'Sharpe':>8} {'Annual':>8} {'AvgTurn':>8} {'AnnTurn':>8} {'Win%':>6}")
P(f"  {'-'*78}")

combo_results = []
for factor_list, name in combo_configs:
    c = make_composite(factor_list)
    dr, tl, eq = run_tc(c, 50, 'replace', 1.0, 0.0)
    sh, ann, at, ant, ac, win = report(name, dr, tl, eq)
    combo_results.append((name, sh, ann, at, ant, win))
    P(f"  {name:<35} {sh:>8.3f} {ann*100:>7.1f}% {at*100:>7.1f}% {ant*100:>7.0f}% {win*100:>5.1f}%")

P(f"\n{'='*70}")
P(f"  PART 3: BEST CONFIG (Cap20% + Replace)")
P(f"{'='*70}")

# Find best realistic config
P(f"\n  Testing top combos with Cap20% mode:")
P(f"\n  {'Combo':<35} {'Sharpe':>8} {'Annual':>8} {'AnnTurn':>8} {'AnnCost':>8}")
P(f"  {'-'*65}")

for factor_list, name in combo_configs[:5]:
    c = make_composite(factor_list)
    dr, tl, eq = run_tc(c, 50, 'cap', 0.2, 0.0)
    sh, ann, at, ant, ac, win = report(name, dr, tl, eq)
    P(f"  {name:<35} {sh:>8.3f} {ann*100:>7.1f}% {ant*100:>7.0f}% {ac*100:>7.1f}%")

P(f"\n  Market: Sharpe={np.nanmean(mkt_dr)/np.nanstd(mkt_dr)*np.sqrt(252):.3f}")
