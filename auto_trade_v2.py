#!/usr/bin/env python3
"""auto_trade_v2.py - 全自动模拟盘（含ST过滤+实时价格）"""
import os, sys, json, argparse, time
from datetime import datetime
from pathlib import Path
import pandas as pd, numpy as np, requests

PROJECT_ROOT = Path(__file__).parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from data.loader import load_data
from factors.factory import get_factor
from regime.regime_detector import RegimeDetector
from config import REPORT_DIR

ASTOCK_API = "http://localhost:8005"

REGIME_RULES = {
    "bull":     {"position": 1.0,  "cn": "牛市"},
    "sideways": {"position": 0.7,  "cn": "震荡"},
    "high_vol": {"position": 0.0,  "cn": "高波动"},
    "bear":     {"position": 0.3,  "cn": "熊市"},  # 熊市30%仓位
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

def get_realtime_price(code):
    """从AStock API获取实时价格"""
    try:
        r = requests.post(f"{ASTOCK_API}/api/stock/realtime", json={"symbol": code}, timeout=10)
        data = r.json()
        return {
            "price": float(data.get("最新价", 0)),
            "name": data.get("名称", ""),
            "change": float(data.get("涨跌幅", 0)),
            "source": data.get("_quality", {}).get("source", "unknown"),
        }
    except:
        return None

def is_st_stock(name):
    """判断是否ST股"""
    if not name:
        return False
    return "ST" in name.upper() or "*ST" in name or "st" in name.lower()

def generate_signal(top_n=30):
    """生成交易信号（含ST过滤）"""
    print("Loading data ...")
    import os as _os; cache = r'D:\claude\yinziwajue\data\cache\daily_full_factors.parquet'; df = pd.read_parquet(cache) if _os.path.exists(cache) else load_data(use_cache=True)
    df = df.replace([np.inf, -np.inf], np.nan)
    if 'returns' not in df.columns:
        df['returns'] = df.groupby('ts_code')['close'].pct_change()
    if 'next_return' not in df.columns:
        df['next_return'] = df.groupby('ts_code')['returns'].shift(-1)
    last_date = df['trade_date'].max()
    print(f"  Data: {df['ts_code'].nunique()} stocks, up to {last_date.date()}")

    print("Detecting regime ...")
    df = RegimeDetector().classify(df)
    current_regime = df.groupby('trade_date')['regime'].last().mode()[0]
    rule = REGIME_RULES.get(current_regime, REGIME_RULES['sideways'])
    print(f"  Regime: {rule['cn']} ({current_regime}), Position: {rule['position']*100:.0f}%")

    if rule['position'] == 0:
        return {'date': str(last_date.date()), 'regime': current_regime, 'position_ratio': 0.0, 'stocks': [], 'warning': f"市场{rule['cn']}空仓"}

    print("Computing factors ...")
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
    for _, row in df_sorted.iterrows():
        if len(stocks) >= top_n:
            break
        code = str(row['ts_code']).split('.')[0]
        # 获取实时价格和名称
        rt = get_realtime_price(code)
        if not rt or rt['price'] <= 0:
            continue
        # 过滤ST股
        if is_st_stock(rt['name']):
            print(f"  SKIP ST: {code} {rt['name']}")
            continue
        # 过滤价格<2元（可能是垃圾股）
        if rt['price'] < 2:
            print(f"  SKIP low price: {code} {rt['price']}")
            continue
        stocks.append({
            'ts_code': str(row['ts_code']),
            'code': code,
            'name': rt['name'],
            'close': rt['price'],
            'change': rt['change'],
            'score': round(float(row['composite_score']), 4),
            'source': rt['source'],
        })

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
    def _save_state(self):
        state = {'cash': self.cash, 'positions': self.positions, 'trades': self.trades[-200:], 'updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        with open(self.state_file, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    def get_balance(self):
        total_market = sum(p['market_value'] for p in self.positions.values())
        return {'cash': self.cash, 'market_value': total_market, 'total_assets': self.cash + total_market}
    def buy(self, code, price, shares, name=""):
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
            pos['market_value'] = pos['shares'] * price
        else:
            self.positions[code] = {'shares': shares, 'avg_price': price, 'market_value': amount, 'name': name}
        self.trades.append({'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'action': 'BUY', 'code': code, 'name': name, 'price': price, 'shares': shares})
        print(f"  BUY {code} {name} {shares}股 @ {price} = {amount:.0f}")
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
        self.trades.append({'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 'action': 'SELL', 'code': code, 'shares': sell_shares})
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
                if shares > 0: self.buy(code, price, shares, s.get('name', ''))
        self._save_state()
        return self.get_balance()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['local', 'preview'], default='preview')
    parser.add_argument('--cash', type=float, default=170000)
    parser.add_argument('--top-n', type=int, default=10)
    args = parser.parse_args()

    print(f"\n{'='*60}")
    print(f"  Auto Trade V2  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"  ST过滤 + 实时价格(腾讯证券)")
    print(f"{'='*60}")

    signal = generate_signal(top_n=args.top_n)
    print(f"\n  Signal: {signal['date']}, Regime={signal.get('regime','?')}")
    print(f"  Position: {signal['position_ratio']*100:.0f}%")

    if not signal['stocks']:
        print("\n  No signal, hold cash")
        return

    print(f"\n  Top {len(signal['stocks'])} stocks:")
    print(f"  {'Code':<10} {'Name':<12} {'Price':<10} {'Change':<10} {'Score':<10} {'Source'}")
    print(f"  {'-'*60}")
    for s in signal['stocks']:
        print(f"  {s['code']:<10} {s['name']:<12} {s['close']:<10.2f} {s['change']:<+10.2f} {s['score']:<10.4f} {s['source']}")

    if args.mode == 'preview':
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

    with open(REPORT_DIR / "latest_signal.json", 'w', encoding='utf-8') as f:
        json.dump(signal, f, ensure_ascii=False, indent=2)

if __name__ == '__main__':
    main()

