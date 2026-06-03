# -*- coding: utf-8 -*-
import sys, os, warnings
warnings.filterwarnings('ignore')
os.chdir('d:/claude/yinziwajue')
sys.path.insert(0, '.')
import pandas as pd, numpy as np
from datetime import datetime
from pathlib import Path

P = lambda *a, **kw: print(*a, **kw, flush=True)
holdings_path = Path('data/portfolio_holdings.csv')
log_path = Path('reports/portfolio_daily_log.csv')

def get_prices():
    from data.loader import load_data
    df = load_data(use_cache=False)
    ld = df['trade_date'].max()
    latest = df[df['trade_date'] == ld][['ts_code','close']].copy()
    latest['code'] = latest['ts_code'].str[:6]
    return latest[['code','close']], ld

def track():
    P("=" * 60)
    P(f"  Portfolio Tracker  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    P("=" * 60)

    h = pd.read_csv(holdings_path, dtype={'code': str})
    h['code'] = h['code'].str.zfill(6)
    prices, data_date = get_prices()
    h = h.merge(prices, on='code', how='left')
    h['price'] = h['close'].fillna(h['cost_price'])

    h['mval'] = h['qty'] * h['price']
    h['cval'] = h['qty'] * h['cost_price']
    h['pnl'] = h['mval'] - h['cval']
    h['pnl_pct'] = (h['price'] / h['cost_price'] - 1) * 100

    tc = h['cval'].sum()
    tv = h['mval'].sum()
    tp = h['pnl'].sum()
    tr = (tv / tc - 1) * 100

    m = h[h['category'] == 'model']
    hu = h[h['category'] == 'human']
    mp = m['pnl'].sum()
    hp = hu['pnl'].sum()
    mr = (m['mval'].sum() / max(m['cval'].sum(), 1) - 1) * 100
    hr = (hu['mval'].sum() / max(hu['cval'].sum(), 1) - 1) * 100

    P(f"\n  Data: {data_date.date()}")
    P(f"  Total: {tv:.0f}  PnL: {tp:+.0f} ({tr:+.2f}%)")
    P(f"  Model({len(m)}): PnL {mp:+.0f} ({mr:+.2f}%)")
    P(f"  Human({len(hu)}): PnL {hp:+.0f} ({hr:+.2f}%)")

    P(f"\n  {'Code':<8} {'Name':<10} {'Cat':<6} {'Cost':>8} {'Now':>8} {'PnL':>8} {'PnL%':>7}")
    P(f"  {'-'*60}")
    for _, r in h.sort_values('pnl_pct', ascending=False).iterrows():
        t = 'MODEL' if r['category'] == 'model' else 'HUMAN'
        P(f"  {r['code']:<8} {r['name']:<10} {t:<6} {r['cost_price']:>8.2f} {r['price']:>8.2f} {r['pnl']:>+8.0f} {r['pnl_pct']:>+6.2f}%")

    w = "MODEL" if mr > hr else "HUMAN" if hr > mr else "TIE"
    P(f"\n  Winner: {w}  (Model {mr:+.2f}% vs Human {hr:+.2f}%)")

    row = {'date': str(data_date.date()), 'total_pnl': tp, 'total_ret': tr, 'model_ret': mr, 'human_ret': hr, 'winner': w}
    if log_path.exists():
        log = pd.read_csv(log_path)
        log = pd.concat([log, pd.DataFrame([row])], ignore_index=True)
    else:
        log = pd.DataFrame([row])
    log.to_csv(log_path, index=False)
    P(f"  Saved: {log_path}")

if __name__ == '__main__':
    track()
