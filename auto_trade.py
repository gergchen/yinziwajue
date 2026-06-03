#!/usr/bin/env python3
"""auto_trade.py - 全自动模拟盘交易"""
import os, sys, json, argparse, time
from datetime import datetime
from pathlib import Path
import pandas as pd, numpy as np

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data.loader import load_data
from factors.factory import get_factor
from regime.regime_detector import RegimeDetector
from config import REPORT_DIR

REGIME_RULES = {
    "bull":     {"position": 1.0,  "cn": "牛市"},
    "sideways": {"position": 0.7,  "cn": "震荡"},
    "high_vol": {"position": 0.0,  "cn": "高波动"},
    "bear":     {"position": 0.0,  "cn": "熊市"},
}
FACTOR_CONFIG = {
    'overnight_ret': {'direction': 'long',  'weight': 1.0},
    'rev_1':         {'direction': 'short', 'weight': 1.0},
    'close_position':{'direction': 'long',  'weight': 0.8},
    'intraday_mom':  {'direction': 'long',  'weight': 0.8},
    'amihud_5':      {'direction': 'long',  'weight': 0.5},
    'volume_shock':  {'direction': 'short', 'weight': 0.5},
    'volatility_60': {'direction': 'short', 'weight': 0.6},
    'rev_3':         {'direction': 'short', 'weight': 0.6},
}

def generate_signal(top_n=30):
    df = load_data(use_cache=True)
    df = df.replace([np.inf, -np.inf], np.nan)
    if 'returns' not in df.columns:
        df['returns'] = df.groupby('ts_code')['close'].pct_change()
    if 'next_return' not in df.columns:
        df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
    last_date = df['trade_date'].max()
    df = RegimeDetector().classify(df)
    current_regime = df.groupby('trade_date')['regime'].last().mode()[0]
    rule = REGIME_RULES.get(current_regime, REGIME_RULES['sideways'])
    if rule['position'] == 0:
        return {'date': str(last_date.date()), 'regime': current_regime, 'position_ratio': 0.0, 'stocks': [], 'warning': f"市场{rule['cn']}空仓"}
    for name in FACTOR_CONFIG:
        try: df[name] = get_factor(name).compute(df)
        except: pass
    df_latest = df[df['trade_date'] == last_date].copy()
    composite = pd.Series(0.0, index=df_latest.index)
    for name, cfg in FACTOR_CONFIG.items():
        if name not in df_latest.columns: continue
        z = (df_latest[name] - df_latest[name].mean()) / (df_latest[name].std() + 1e-10)
        if cfg['direction'] == 'short': z = -z
        composite += z.fillna(0) * cfg['weight']
    df_latest['composite_score'] = composite.values
    df_sorted = df_latest.dropna(subset=['composite_score']).sort_values('composite_score', ascending=False)
    stocks = []
    for _, row in df_sorted.head(top_n).iterrows():
        code = str(row['ts_code']).split('.')[0]
        stocks.append({'ts_code': str(row['ts_code']), 'code': code, 'close': round(float(row['close']), 2), 'score': round(float(row['composite_score']), 4)})
    return {'date': str(last_date.date()), 'regime': current_regime, 'position_ratio': rule['position'], 'stocks': stocks}

class LocalPaperAccount:
    def __init__(self, initial_cash=170000):
        self.cash = initial_cash
        self.positions = {}
        self.trades = []
        self.state_file = PROJECT_ROOT / "paper_account.json"
        self._load_state()
    def _load_state(self):
        if self.state_file.exists():
            with open(self.state_file, 'r', encoding='utf-8') as f:
                state = json.load(f)
            self.cash = state.get('cash', self.cash)
            self.positions = state.get('positions', {})
            self.trades = state.get('trades', [])
            print(f"  Loaded: cash={self.cash:.0f}, positions={len(self.positions)}")
    def _save_state(self):
        state = {'cash': self.cash, 'positions': self.positions, 'trades': self.trades[-200:], 'updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        with open(self.state_file, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    def get_balance(self):
        total_market = sum(p['market_value'] for p in self.positions.values())
        return {'cash': self.cash, 'market_value': total_market, 'total_assets': self.cash + total_market}
    def buy(self, code, price, shares):
        amount = price * shares
        cost = amount * 0.00025 + 5
        total = amount + cost
        if total > self.cash:
            max_shares = int((self.cash - 5) / price / 100) * 100
            if max_shares <= 0: return False
            shares = max_shares
            amount = price * shares
            cost = amount * 0.00025 + 5
            total = amount + cost
        self.cash -= total
        if code in self.positions:
            pos = self.positions[code]
            old_amount = pos['shares'] * pos['avg_price']
            pos['shares'] += shares
            pos['avg_price'] = (old_amount + amount) / pos['shares']
        else:
            self.positions[code] = {'shares': shares, 'avg_price': price, 'market_value': amount}
        self.trades.append({'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'action': 'BUY', 'code': code, 'price': price, 'shares': shares, 'amount': round(amount, 2), 'cost': round(cost, 2)})
        print(f"  BUY {code} {shares}股 @ {price} = {amount:.0f}")
        return True
    def sell(self, code, price, shares):
        if code not in self.positions: return False
        pos = self.positions[code]
        sell_shares = min(shares, pos['shares'])
        amount = price * sell_shares
        cost = amount * 0.00025 + amount * 0.001 + 5
        self.cash += amount - cost
        pos['shares'] -= sell_shares
        if pos['shares'] <= 0: del self.positions[code]
        self.trades.append({'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'action': 'SELL', 'code': code, 'price': price, 'shares': sell_shares})
        print(f"  SELL {code} {sell_shares}股 @ {price}")
        return True
    def rebalance(self, target_stocks, position_ratio):
        balance = self.get_balance()
        total = balance['total_assets']
        target_value = total * position_ratio
        current_codes = set(self.positions.keys())
        target_codes = set(s['code'] for s in target_stocks)
        for code in current_codes - target_codes:
            pos = self.positions[code]
            self.sell(code, pos['avg_price'], pos['shares'])
        if target_stocks:
            per_stock = target_value / len(target_stocks)
            for s in target_stocks:
                code, price = s['code'], s['close']
                shares = int(per_stock / price / 100) * 100
                if shares > 0: self.buy(code, price, shares)
        self._save_state()
        return self.get_balance()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['local', 'ths', 'preview'], default='preview')
    parser.add_argument('--cash', type=float, default=170000)
    parser.add_argument('--top-n', type=int, default=30)
    args = parser.parse_args()
    print(f"\n{'='*60}")
    print(f"  Auto Trade  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}")
    signal = generate_signal(top_n=args.top_n)
    print(f"\n  Signal: {signal['date']}, Regime={signal.get('regime','?')}")
    print(f"  Position: {signal['position_ratio']*100:.0f}%")
    if signal.get('warning'): print(f"  Warning: {signal['warning']}")
    if not signal['stocks']:
        print("\n  No signal, hold cash")
        return
    print(f"\n  Top 5:")
    for i, s in enumerate(signal['stocks'][:5]):
        print(f"    {i+1}. {s['code']} @ {s['close']} (score={s['score']})")
    if args.mode == 'preview':
        print("\n  Preview mode, no trade executed")
        return
    if args.mode == 'local':
        print(f"\n--- Local Paper Account (cash: {args.cash:,.0f}) ---")
        account = LocalPaperAccount(initial_cash=args.cash)
        balance = account.rebalance(signal['stocks'], signal['position_ratio'])
        print(f"\n  Done:")
        print(f"    Cash: {balance['cash']:,.0f}")
        print(f"    Market Value: {balance['market_value']:,.0f}")
        print(f"    Total: {balance['total_assets']:,.0f}")
        print(f"    Positions: {len(account.positions)}")
    elif args.mode == 'ths':
        import easytrader
        user = easytrader.use('ths')
        user.connect(r'C:\同花顺软件\同花顺\xiadan.exe')
        for s in signal['stocks'][:10]:
            try:
                user.buy(s['code'], price=s['close'], amount=100)
                time.sleep(1)
            except Exception as e:
                print(f"  FAIL {s['code']}: {e}")
    with open(REPORT_DIR / "latest_signal.json", 'w', encoding='utf-8') as f:
        json.dump(signal, f, ensure_ascii=False, indent=2)

if __name__ == '__main__':
    main()
