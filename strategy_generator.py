"""
AStock Strategy Generator
============================================================
Generates buy/sell/hold signals based on factors.
Merges: final_strategy*.py, strategy_pure.py, step4_*.py
"""
import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path
import json

from config import (
    BUY_FACTORS, SELL_FACTORS, T_FACTORS,
    INITIAL_CAPITAL, POSITION_SIZE, MAX_POSITIONS,
    STOP_LOSS, TAKE_PROFIT, TAKE_PROFIT_SELL,
    ACCOUNT_FILE, STRATEGY_FILE, REPORTS_DIR,
    get_name
)
from data_pipeline import pipeline
from factor_calculator import FactorCalculator


class StrategyGenerator:
    """策略生成器"""
    
    def __init__(self):
        self.factor_calc = None
        self.latest_data = None
    
    def load_data(self):
        """加载因子数据"""
        if not pipeline.factors.load():
            return False
        
        self.latest_data = pipeline.factors.get_latest()
        self.factor_calc = FactorCalculator(pipeline.factors.df)
        return True
    
    # ============================================================
    # SCAN: Find candidates
    # ============================================================
    def scan_candidates(self, top_n=30):
        """
        扫描候选股票
        
        Returns:
            list of dict: [{code, factor_score, sell_signals, ...}]
        """
        if self.latest_data is None:
            if not self.load_data():
                return []
        
        # Rank by factor score
        ranked = self.factor_calc.rank_stocks(
            self.latest_data, 
            max_sell_signals=1, 
            top_n=top_n
        )
        
        # Get codes
        codes = []
        for _, row in ranked.iterrows():
            ts_code = str(row['ts_code'])
            code = ts_code.split('.')[0]
            codes.append({
                'code': code,
                'ts_code': ts_code,
                'buy_score': row['buy_score'],
                'sell_signals': row['sell_signals'],
            })
        
        return codes
    
    def filter_active(self, candidates):
        """过滤停牌股"""
        codes = [c['code'] for c in candidates]
        quotes = pipeline.get_realtime(codes)
        
        active_codes = {q['code'] for q in quotes if q['volume'] > 0}
        
        return [c for c in candidates if c['code'] in active_codes]
    
    # ============================================================
    # GENERATE: Daily strategy
    # ============================================================
    def generate_daily_strategy(self):
        """
        生成每日策略
        
        Returns:
            dict: {
                'date': str,
                'buy_candidates': [...],
                'sell_candidates': [...],
                'hold_positions': [...],
                'market_sentiment': str,
            }
        """
        # Load account
        account = self._load_account()
        positions = account.get('positions', {})
        
        # Scan candidates
        candidates = self.scan_candidates(top_n=50)
        
        # Filter active stocks
        active_candidates = self.filter_active(candidates)
        
        # Get realtime prices
        codes = [c['code'] for c in active_candidates]
        quotes = pipeline.get_realtime(codes)
        price_map = {q['code']: q for q in quotes}
        
        # Separate: new buy vs existing positions
        buy_candidates = []
        for c in active_candidates:
            if c['code'] not in positions:
                q = price_map.get(c['code'])
                if q and q['change'] > -2:  # Not dropping hard
                    buy_candidates.append({
                        **c,
                        'price': q['price'],
                        'change': q['change'],
                    })
        
        # Check existing positions
        hold_positions = []
        sell_candidates = []
        
        for code, pos in positions.items():
            q_list = pipeline.get_realtime([code])
            if not q_list:
                continue
            
            q = q_list[0]
            cost = pos.get('cost', 0)
            shares = pos.get('shares', 0)
            
            if cost > 0 and shares > 0:
                pnl_pct = (q['price'] - cost) / cost
                
                # Check sell signals from factors
                stock_factor = self._get_stock_factor(code)
                
                position_info = {
                    'code': code,
                    'name': get_name(code),
                    'cost': cost,
                    'price': q['price'],
                    'shares': shares,
                    'pnl_pct': round(pnl_pct * 100, 2),
                    'sell_signals': stock_factor.get('sell_signals', 0),
                }
                
                # Determine action
                if pnl_pct <= STOP_LOSS:
                    position_info['action'] = 'STOP_LOSS'
                    sell_candidates.append(position_info)
                elif pnl_pct >= TAKE_PROFIT:
                    position_info['action'] = 'TAKE_PROFIT'
                    sell_candidates.append(position_info)
                elif stock_factor.get('sell_signals', 0) >= 3:
                    position_info['action'] = 'FACTOR_SELL'
                    sell_candidates.append(position_info)
                else:
                    position_info['action'] = 'HOLD'
                    hold_positions.append(position_info)
        
        # Market sentiment
        if quotes:
            up = sum(1 for q in quotes if q['change'] > 0)
            down = sum(1 for q in quotes if q['change'] < 0)
            if up > down * 2:
                sentiment = 'BULLISH'
            elif down > up * 2:
                sentiment = 'BEARISH'
            else:
                sentiment = 'NEUTRAL'
        else:
            sentiment = 'UNKNOWN'
        
        strategy = {
            'date': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'market_sentiment': sentiment,
            'buy_candidates': buy_candidates[:5],
            'sell_candidates': sell_candidates,
            'hold_positions': hold_positions,
            'account': {
                'cash': account.get('cash', INITIAL_CAPITAL),
                'positions_count': len(positions),
            },
        }
        
        # Save strategy
        self._save_strategy(strategy)
        
        return strategy
    
    def _get_stock_factor(self, code):
        """获取单只股票的因子数据"""
        if self.latest_data is None:
            return {}
        
        ts_code = f"{code}.SZ" if code.startswith(('0', '3')) else f"{code}.SH"
        stock_data = self.latest_data[self.latest_data['ts_code'] == ts_code]
        
        if stock_data.empty:
            return {}
        
        analysis = self.factor_calc.analyze(stock_data)
        if analysis.empty:
            return {}
        
        row = analysis.iloc[0]
        return {
            'buy_score': row['buy_score'],
            'sell_signals': row['sell_signals'],
            't_score': row['t_score'],
        }
    
    # ============================================================
    # ACCOUNT
    # ============================================================
    def _load_account(self):
        """加载账户"""
        if ACCOUNT_FILE.exists():
            with open(ACCOUNT_FILE, encoding='utf-8') as f:
                return json.load(f)
        return {'cash': INITIAL_CAPITAL, 'positions': {}, 'trades': []}
    
    def _save_strategy(self, strategy):
        """保存策略"""
        with open(STRATEGY_FILE, 'w', encoding='utf-8') as f:
            json.dump(strategy, f, ensure_ascii=False, indent=2)
    
    # ============================================================
    # FORMAT
    # ============================================================
    def format_strategy(self, strategy):
        """格式化策略为可读文本"""
        lines = []
        lines.append("=" * 60)
        lines.append(f"  AStock Daily Strategy - {strategy['date']}")
        lines.append("=" * 60)
        lines.append(f"\nMarket: {strategy['market_sentiment']}")
        lines.append(f"Cash: {strategy['account']['cash']:,.0f}")
        lines.append(f"Positions: {strategy['account']['positions_count']}")
        
        if strategy['buy_candidates']:
            lines.append(f"\n[BUY CANDIDATES]")
            for i, s in enumerate(strategy['buy_candidates'], 1):
                lines.append(f"  {i}. {s['code']} {get_name(s['code'])} - {s['price']:.2f} ({s['change']:+.2f}%) Score={s['buy_score']:.2f}")
        
        if strategy['sell_candidates']:
            lines.append(f"\n[SELL SIGNALS]")
            for s in strategy['sell_candidates']:
                lines.append(f"  {s['code']} {s['name']} - {s['action']} PnL={s['pnl_pct']:+.1f}%")
        
        if strategy['hold_positions']:
            lines.append(f"\n[HOLD]")
            for s in strategy['hold_positions']:
                lines.append(f"  {s['code']} {s['name']} - {s['price']:.2f} PnL={s['pnl_pct']:+.1f}%")
        
        lines.append(f"\n{'='*60}")
        
        return '\n'.join(lines)


# Global instance
strategy_gen = StrategyGenerator()
