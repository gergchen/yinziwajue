import sys, os, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd, numpy as np
from data.loader import load_data
from regime.regime_detector import RegimeDetector

P = lambda *a, **kw: print(*a, **kw, flush=True)
RT_COST = 0.00025 + 0.00001 + 0.001 + 0.00025 + 0.001 + 0.00001 + 0.001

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

P("=" * 70)
P("  TURNOVER CONTROL v2 (Replace + Cap)")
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
df = RegimeDetector().classify(df)

P("[2] Factors ...")
g = df.groupby('ts_code')
df['overnight_ret'] = g.apply(lambda x: (x['open'] - x['close'].shift(1)) / x['close'].shift(1), include_groups=False).reset_index(level=0, drop=True)
df['rev_1'] = g['close'].transform(lambda s: -s.pct_change(1))
df['rev_3'] = g['close'].transform(lambda s: -s.pct_change(3))
df['intraday_mom'] = (df['close'] - df['open']) / df['open']
df['close_position'] = (df['close'] - df['low']) / (df['high'] - df['low']).replace(0, np.nan)
df['amihud_5'] = g.apply(lambda x: (x['returns'].abs() / x['amount'].replace(0, np.nan) * 1e8).rolling(5, min_periods=3).mean(), include_groups=False).reset_index(level=0, drop=True)
df['volume_shock'] = g['vol'].transform(lambda s: s / s.rolling(5, min_periods=3).mean())
df['low_vol_60'] = g['returns'].transform(lambda s: s.rolling(60, min_periods=40).std())

P("[3] Pivots ...")
dates = sorted(df['trade_date'].unique())
codes = sorted(df['ts_code'].unique())
n_dates, n_codes = len(dates), len(codes)
date_idx = {d: i for i, d in enumerate(dates)}
code_idx = {c: i for i, c in enumerate(codes)}

ret_pivot = np.full((n_dates, n_codes), np.nan)
fp = {fn: np.full((n_dates, n_codes), np.nan) for fn in FACTORS}
for _, row in df[['trade_date', 'ts_code', 'next_return'] + list(FACTORS.keys())].iterrows():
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

mkt_dr = np.nanmean(ret_pivot, axis=1)

def make_composite(factor_list):
    composite = np.full((n_dates, n_codes), np.nan)
    total_w = sum(FACTORS[f]['w'] for f in factor_list)
    for fn in factor_list:
        cfg = FACTORS[fn]
        w = cfg['w'] / total_w
        for di in range(n_dates):
            row = fp[fn][di]
            valid = ~np.isnan(row)
            if valid.sum() < 30: continue
            mu = np.nanmean(row)
            sigma = np.nanstd(row)
            if sigma < 1e-10: continue
            z = (row - mu) / sigma
            if cfg['dir'] == 'short': z = -z
            prev = composite[di]
            composite[di] = np.where(valid, np.where(np.isnan(prev), 0, prev) + z * w, prev)
    return composite

# ============================================================
# Smart replace: only swap stocks that fell out of top-N
# ============================================================
def run_smart(composite, top_n, max_daily_change=None):
    """
    Smart rebalance:
    - Keep stocks still in top-N
    - Only replace stocks that fell out
    - Optional: cap daily changes at max_daily_change
    """
    equity = 1.0
    holdings = set()  # code indices
    daily_rets = []
    turn_log = []

    for di in range(n_dates):
        if regime_vec[di] == 'high_vol':
            holdings = set()
            daily_rets.append(0); turn_log.append(0)
            continue

        scores = composite[di]
        valid = ~np.isnan(scores)
        if valid.sum() < top_n:
            ret = 0
            if holdings:
                r = [ret_pivot[di, ci] for ci in holdings if not np.isnan(ret_pivot[di, ci])]
                if r: ret = np.mean(r)
            equity *= (1 + ret)
            daily_rets.append(ret); turn_log.append(0)
            continue

        vi = np.where(valid)[0]
        vs = scores[vi]
        top_indices = set(vi[np.argsort(-vs)[:top_n]].tolist())

        # Keep stocks still in top
        still_in = holdings & top_indices
        dropped = holdings - top_indices
        new_slots = top_indices - holdings

        # Fill dropped slots with new picks
        n_replace = len(dropped)
        if max_daily_change is not None:
            n_replace = min(n_replace, max_daily_change)

        new_picks = list(new_slots)[:n_replace]
        new_holdings = still_in | set(new_picks)

        # If first day, buy all
        if not holdings:
            new_holdings = top_indices
            n_replace = top_n

        turn = n_replace / top_n
        equity *= (1 - turn * RT_COST)
        holdings = new_holdings
        turn_log.append(turn)

        ret = 0
        if holdings:
            r = [ret_pivot[di, ci] for ci in holdings if not np.isnan(ret_pivot[di, ci])]
            if r: ret = np.mean(r)
        equity *= (1 + ret)
        daily_rets.append(ret)

    return np.array(daily_rets), np.array(turn_log), equity

def report(name, dr, tl, eq):
    sh = np.nanmean(dr) / np.nanstd(dr) * np.sqrt(252) if np.nanstd(dr) > 0 else 0
    ann = (eq ** (252/n_dates) - 1) if eq > 0 else -1
    avg_turn = np.mean(tl[tl > 0]) if (tl > 0).any() else 0
    annual_turn = np.sum(tl) * 252 / n_dates
    win = (dr > 0).mean()
    mdd = 1  # simplified
    return sh, ann, avg_turn, annual_turn, win

# ============================================================
# Run
# ============================================================
combos = [
    (['rev_1', 'volume_shock', 'low_vol_60'],                    "Rev1d+VolShk+LowVol"),
    (['rev_1', 'volume_shock'],                                   "Rev1d+VolShk"),
    (['rev_1', 'low_vol_60'],                                     "Rev1d+LowVol"),
    (['overnight_ret', 'rev_1', 'close_position'],               "Overnight+Rev1d+ClosePos"),
    (['rev_1'],                                                   "Rev1d only"),
    (['overnight_ret'],                                           "Overnight only"),
    (['overnight_ret', 'close_position', 'intraday_mom'],        "Overnight+ClosePos+IntraMom"),
    (['rev_1', 'volume_shock', 'low_vol_60', 'overnight_ret'],   "4-Factor"),
    (list(FACTORS.keys()),                                        "Full 8-Factor"),
]

caps = [None, 50, 30, 20, 15, 10, 5]

P(f"\n{'='*70}")
P(f"  SMART REPLACE (keep winners, only swap losers)")
P(f"{'='*70}")

P(f"\n  {'Combo':<32}", end="")
for cap in caps:
    label = f"Cap{cap}" if cap else "NoCap"
    P(f" {label:>10}", end="")
P()
P(f"  {'-'*32}", end="")
for _ in caps:
    P(f" {'-'*10}", end="")
P()

for factor_list, name in combos:
    comp = make_composite(factor_list)
    P(f"  {name:<32}", end="")
    for cap in caps:
        dr, tl, eq = run_smart(comp, 50, cap)
        sh, ann, at, ant, win = report(name, dr, tl, eq)
        P(f" {sh:>8.2f}  ", end="")
    P()

P(f"\n  Market benchmark: Sharpe={np.nanmean(mkt_dr)/np.nanstd(mkt_dr)*np.sqrt(252):.3f}")

# Best detailed
P(f"\n{'='*70}")
P(f"  DETAILED: Top 5 configs")
P(f"{'='*70}")

all_configs = []
for factor_list, name in combos:
    comp = make_composite(factor_list)
    for cap in caps:
        dr, tl, eq = run_smart(comp, 50, cap)
        sh, ann, at, ant, win = report(name, dr, tl, eq)
        cap_label = f"Cap{cap}" if cap else "NoCap"
        all_configs.append((f"{name} {cap_label}", sh, ann, at, ant, win))

all_configs.sort(key=lambda x: x[1], reverse=True)
P(f"\n  {'Config':<45} {'Sharpe':>8} {'Annual':>8} {'AvgTurn':>8} {'AnnTurn':>8} {'Win%':>6}")
P(f"  {'-'*80}")
for name, sh, ann, at, ant, win in all_configs[:15]:
    P(f"  {name:<45} {sh:>8.3f} {ann*100:>7.1f}% {at*100:>7.1f}% {ant*100:>7.0f}% {win*100:>5.1f}%")
