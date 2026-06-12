"""
AStock Trading Executor
============================================================
Handles buy/sell/hold decisions and T+1 rules.
Merges: auto_trade*.py, live_trader.py
"""
import json
from datetime import datetime, timedelta
from pathlib import Path

from config import (
    INITIAL_CAPITAL, POSITION_SIZE, MAX_POSITIONS,
    STOP_LOSS, TAKE_PROFIT, TAKE_PROFIT_SELL,
    T_THRESHOLD, T_SHARES,
    ACCOUNT_FILE, get_name
)
COOLDOWN_FILE = Path(__file__).parent / "data" / "stop_loss_cooldown.json"
COOLDOWN_DAYS = 5
MIN_HOLD_DAYS = 2       # 最小持仓天数(止损除外)
from data_pipeline import pipeline


class TradingExecutor:
    """交易执行器"""
    
    def __init__(self):
        self.account = self._load_account()
    
    def _load_account(self):
        """加载账户"""
        if ACCOUNT_FILE.exists():
            with open(ACCOUNT_FILE, encoding='utf-8') as f:
                return json.load(f)
        return {
            'cash': INITIAL_CAPITAL,
            'positions': {},
            'trades': [],
            'updated': '',
        }
    
    def _save_account(self):
        """保存账户"""
        self.account['updated'] = datetime.now().strftime('%Y-%m-%d %H:%M')
        with open(ACCOUNT_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.account, f, ensure_ascii=False, indent=2)
    
    # ============================================================
    # BUY
    # ============================================================
    def buy(self, code, price, shares=None, reason=''):
        """
        买入股票
        
        Args:
            code: 股票代码
            price: 买入价格
            shares: 买入股数 (None=自动计算)
            reason: 买入原因
        """
        # 冷却期检查: 止损后N天内不重新买入
        if COOLDOWN_FILE.exists():
            try:
                with open(COOLDOWN_FILE, encoding="utf-8") as f:
                    cooldown = json.load(f)
                if code in cooldown:
                    stop_date = datetime.strptime(cooldown[code]["date"], "%Y-%m-%d")
                    days_since = (datetime.now() - stop_date).days
                    if days_since < COOLDOWN_DAYS:
                        print(f"[COOLDOWN] {code} was stopped out {days_since}d ago, wait {COOLDOWN_DAYS - days_since}d more")
                        return False
            except Exception:
                pass

        # T+1: 允许当天加仓, 卖出T+1由sell()保证
        
        # Auto calculate shares
        if shares is None:
            max_amount = self.account['cash'] * POSITION_SIZE
            shares = int(max_amount / price / 100) * 100  # Round to 100
        
        if shares <= 0:
            print(f"[ERROR] Insufficient funds for {code}")
            return False
        
        cost = shares * price
        
        if cost > self.account['cash']:
            print(f"[ERROR] Not enough cash: need {cost}, have {self.account['cash']}")
            return False
        
        # Execute
        self.account['cash'] -= cost
        
        if code in self.account['positions']:
            # Average up/down
            pos = self.account['positions'][code]
            old_cost = pos['cost'] * pos['shares']
            new_cost = old_cost + cost
            pos['shares'] += shares
            pos['cost'] = new_cost / pos['shares']
        else:
            self.account['positions'][code] = {
                'name': get_name(code),
                'cost': price,
                'shares': shares,
                'buy_date': datetime.now().strftime('%Y-%m-%d'),
                'can_sell_date': (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d'),
            }
        
        # Record trade
        self.account['trades'].append({
            'date': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'action': 'BUY',
            'code': code,
            'name': get_name(code),
            'price': price,
            'shares': shares,
            'amount': cost,
            'reason': reason,
        })
        
        self._save_account()
        print(f"[BUY] {code} {get_name(code)}: {shares}股 @ {price:.2f} = {cost:,.0f}")
        return True
    
    # ============================================================
    # SELL
    # ============================================================
    def sell(self, code, price, shares=None, reason=''):
        """
        卖出股票
        
        Args:
            code: 股票代码
            price: 卖出价格
            shares: 卖出股数 (None=全部)
            reason: 卖出原因
        """
        if code not in self.account['positions']:
            print(f"[ERROR] No position in {code}")
            return False
        
        pos = self.account['positions'][code]
        
        # T+1 检查: 今天买的股票不能卖
        today = datetime.now().strftime('%Y-%m-%d')
        buy_date = pos.get('buy_date', '')
        if buy_date == today:
            print(f"[T+1] Cannot sell {code} today (bought {buy_date}), must wait until tomorrow")
            return False

        # 最小持仓期: 持仓不满MIN_HOLD_DAYS天不允许卖出(止损除外)
        is_stop_loss = "stop" in reason.lower() or "\u6b62\u635f" in reason
        if not is_stop_loss and buy_date:
            bd = datetime.strptime(buy_date, "%Y-%m-%d")
            hold_days = (datetime.now() - bd).days
            if hold_days < MIN_HOLD_DAYS:
                print(f"[HOLD] {code} held only {hold_days}d (min={MIN_HOLD_DAYS}), skip: {reason}")
                return False
        
        if shares is None:
            shares = pos['shares']
        
        shares = min(shares, pos['shares'])
        
        proceeds = shares * price
        pnl = (price - pos['cost']) * shares
        pnl_pct = (price - pos['cost']) / pos['cost']
        
        # Execute
        self.account['cash'] += proceeds
        
        # Update position
        pos['shares'] -= shares
        if pos['shares'] <= 0:
            del self.account['positions'][code]
        
        # Record trade
        self.account['trades'].append({
            'date': datetime.now().strftime('%Y-%m-%d %H:%M'),
            'action': 'SELL',
            'code': code,
            'name': get_name(code),
            'price': price,
            'shares': shares,
            'amount': proceeds,
            'pnl': round(pnl, 2),
            'pnl_pct': round(pnl_pct * 100, 2),
            'reason': reason,
        })
        
        self._save_account()
        print(f"[SELL] {code} {get_name(code)}: {shares}股 @ {price:.2f} PnL={pnl:+,.0f} ({pnl_pct:+.1%})")
        return True
    
    # ============================================================
    # CHECK POSITIONS
    # ============================================================
    def check_positions(self):
        """
        检查持仓状态
        
        Returns:
            list of dict: position info with action suggestions
        """
        results = []
        
        for code, pos in self.account['positions'].items():
            quotes = pipeline.get_realtime([code])
            if not quotes:
                continue
            
            q = quotes[0]
            cost = pos.get('cost', 0)
            shares = pos.get('shares', 0)
            
            if cost > 0 and shares > 0:
                pnl_pct = (q['price'] - cost) / cost
                pnl = (q['price'] - cost) * shares
                
                # Determine action
                action = 'HOLD'
                reason = ''
                
                if pnl_pct <= STOP_LOSS:
                    action = 'STOP_LOSS'
                    reason = f'PnL {pnl_pct:.1%} <= {STOP_LOSS:.1%}'
                elif pnl_pct >= TAKE_PROFIT:
                    action = 'TAKE_PROFIT'
                    reason = f'PnL {pnl_pct:.1%} >= {TAKE_PROFIT:.1%}'
                
                results.append({
                    'code': code,
                    'name': get_name(code),
                    'cost': cost,
                    'price': q['price'],
                    'shares': shares,
                    'pnl': round(pnl, 2),
                    'pnl_pct': round(pnl_pct * 100, 2),
                    'action': action,
                    'reason': reason,
                })
        
        return results
    
    # ============================================================
    # AUTO EXECUTE
    # ============================================================
    def auto_execute(self, strategy):
        """
        自动执行策略
        
        Args:
            strategy: StrategyGenerator output
        """
        print(f"\n{'='*60}")
        print(f"  Auto Execute - {datetime.now().strftime('%H:%M')}")
        print(f"{'='*60}")
        
        # Execute sells first
        for sell in strategy.get('sell_candidates', []):
            code = sell['code']
            action = sell['action']
            
            if action == 'STOP_LOSS':
                # Sell all
                self.sell(code, sell['price'], reason='Stop loss')
            elif action == 'TAKE_PROFIT':
                # Sell half
                half_shares = sell['shares'] // 2
                self.sell(code, sell['price'], shares=half_shares, reason='Take profit')
            elif action == 'FACTOR_SELL':
                # Sell all
                self.sell(code, sell['price'], reason='Factor sell signal')
        
        # Then buy (if cash available and positions < max)
        current_positions = len(self.account['positions'])
        for buy in strategy.get('buy_candidates', []):
            if current_positions >= MAX_POSITIONS:
                break
            
            code = buy['code']
            price = buy['price']
            
            if self.buy(code, price, reason=f"Factor score={buy['buy_score']:.2f}"):
                current_positions += 1
        
        print(f"\n[CASH] {self.account['cash']:,.0f}")


# Global instance
executor = TradingExecutor()
