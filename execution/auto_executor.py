# -*- coding: utf-8 -*-
"""
自动执行器
============================================================
P3 改进: 信号生成 → 下单自动化
============================================================
功能:
  1. 读取策略信号
  2. 验证信号有效性
  3. 生成订单
  4. 记录执行日志
============================================================
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from datetime import datetime as _dt
from config import (
    ACCOUNT_FILE, STRATEGY_FILE, REPORTS_DIR,
    STOP_LOSS, TAKE_PROFIT, POSITION_SIZE, MAX_POSITIONS
)

logger = logging.getLogger(__name__)


class AutoExecutor:
    """自动执行器。"""

    def __init__(self):
        self.account = self._load_account()
        self.strategy = self._load_strategy()

    def _load_account(self) -> dict:
        """加载账户信息。"""
        if ACCOUNT_FILE.exists():
            with open(ACCOUNT_FILE, encoding='utf-8') as f:
                return json.load(f)
        return {'cash': 170000, 'positions': {}, 'trades': []}

    def _load_strategy(self) -> dict:
        """加载策略信号。"""
        if STRATEGY_FILE.exists():
            with open(STRATEGY_FILE, encoding='utf-8') as f:
                return json.load(f)
        return {}

    def validate_signal(self, signal: dict) -> tuple:
        """
        验证信号有效性。

        返回: (is_valid, reason)
        """
        code = signal.get('code')
        action = signal.get('action')
        price = signal.get('price', 0)

        if not code:
            return False, "缺少股票代码"

        if action not in ('BUY', 'SELL', 'HOLD'):
            return False, f"无效操作: {action}"

        if price <= 0:
            return False, f"无效价格: {price}"

        # 检查持仓数量限制
        if action == 'BUY':
            if len(self.account.get('positions', {})) >= MAX_POSITIONS:
                return False, f"持仓数量已达上限: {MAX_POSITIONS}"

        return True, "OK"

    def calculate_order(self, signal: dict) -> dict:
        """
        计算订单详情。

        返回: order dict
        """
        code = signal.get('code')
        action = signal.get('action')
        price = signal.get('price', 0)
        pos_pct = signal.get('pos_pct', POSITION_SIZE)

        # 计算目标仓位
        total_value = self.account.get('cash', 0)
        for pos in self.account.get('positions', {}).values():
            total_value += pos.get('shares', 0) * pos.get('cost', 0)

        target_value = total_value * pos_pct
        target_shares = int(target_value / price / 100) * 100  # 取整到 100 股

        if action == 'BUY':
            # 检查现金是否足够
            cost = target_shares * price
            if cost > self.account.get('cash', 0):
                target_shares = int(self.account.get('cash', 0) / price / 100) * 100
                cost = target_shares * price

            return {
                'code': code,
                'action': 'BUY',
                'price': price,
                'shares': target_shares,
                'cost': cost,
                'reason': signal.get('reason', '策略信号'),
            }

        elif action == 'SELL':
            # 检查持仓
            position = self.account.get('positions', {}).get(code)
            if not position:
                return {
                    'code': code,
                    'action': 'SELL',
                    'price': price,
                    'shares': 0,
                    'cost': 0,
                    'reason': '无持仓',
                }

            shares = position.get('shares', 0)
            return {
                'code': code,
                'action': 'SELL',
                'price': price,
                'shares': shares,
                'cost': shares * price,
                'reason': signal.get('reason', '策略信号'),
            }

        return {
            'code': code,
            'action': 'HOLD',
            'price': price,
            'shares': 0,
            'cost': 0,
            'reason': '持有',
        }

    def generate_orders(self) -> List[dict]:
        """
        根据策略信号生成订单。

        返回: order list
        """
        orders = []

        # 读取策略
        buy_candidates = self.strategy.get('buy_candidates', [])
        sell_candidates = self.strategy.get('sell_candidates', [])
        hold_positions = self.strategy.get('hold_positions', [])

        # 生成卖出订单
        for signal in sell_candidates:
            order = self.calculate_order({
                'code': signal.get('code'),
                'action': 'SELL',
                'price': signal.get('price', 0),
                'reason': signal.get('action', 'SELL'),
            })
            if order['shares'] > 0:
                orders.append(order)

        # 生成买入订单
        for signal in buy_candidates:
            order = self.calculate_order({
                'code': signal.get('code'),
                'action': 'BUY',
                'price': signal.get('price', 0),
                'pos_pct': signal.get('pos_pct', POSITION_SIZE),
                'reason': '策略买入',
            })
            if order['shares'] > 0:
                orders.append(order)

        return orders

    def execute_orders(self, orders: List[dict]) -> List[dict]:
        """
        执行订单 (模拟)。

        返回: execution results
        """
        results = []

        for order in orders:
            # 验证订单
            is_valid, reason = self.validate_signal(order)
            if not is_valid:
                results.append({
                    **order,
                    'status': 'REJECTED',
                    'reason': reason,
                })
                continue

            # 模拟执行
            code = order['code']
            action = order['action']
            shares = order['shares']
            price = order['price']

            if action == 'BUY':
                # 扣减现金
                cost = shares * price
                self.account['cash'] = self.account.get('cash', 0) - cost

                # 增加持仓
                if code not in self.account.get('positions', {}):
                    self.account['positions'][code] = {
                        'shares': 0,
                        'cost': 0,
                    }
                pos = self.account['positions'][code]
                total_shares = pos['shares'] + shares
                total_cost = pos['shares'] * pos['cost'] + cost
                pos['shares'] = total_shares
                pos['cost'] = total_cost / total_shares if total_shares > 0 else 0

            elif action == 'SELL':
                # T+1 检查: 今天买的不能卖
                pos_info = self.account.get('positions', {}).get(code, {})
                buy_date = pos_info.get('buy_date', '' )
                today_str = _dt.now().strftime('%Y-%m-%d')
                if buy_date == today_str:
                    results.append({
                        **order,
                        'status': 'REJECTED',
                        'reason': f'T+1: bought today ({buy_date}), cannot sell',
                    })
                    continue

                # 增加现金
                revenue = shares * price
                self.account['cash'] = self.account.get('cash', 0) + revenue

                # 减少持仓
                if code in self.account.get('positions', {}):
                    pos = self.account['positions'][code]
                    pos['shares'] -= shares
                    if pos['shares'] <= 0:
                        del self.account['positions'][code]

            # 记录交易
            trade = {
                'date': datetime.now().strftime('%Y-%m-%d %H:%M'),
                'code': code,
                'action': action,
                'shares': shares,
                'price': price,
                'cost': shares * price,
                'reason': order.get('reason', ''),
            }
            self.account.setdefault('trades', []).append(trade)

            results.append({
                **order,
                'status': 'EXECUTED',
                'reason': '模拟执行',
            })

        # 保存账户
        self._save_account()

        return results

    def _save_account(self):
        """保存账户信息。"""
        with open(ACCOUNT_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.account, f, ensure_ascii=False, indent=2)

    def generate_execution_report(self, orders: List[dict], results: List[dict]) -> str:
        """
        生成执行报告。

        返回: report text
        """
        lines = []
        lines.append("=" * 60)
        lines.append(f"  订单执行报告  |  {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        lines.append("=" * 60)
        lines.append("")

        executed = [r for r in results if r.get('status') == 'EXECUTED']
        rejected = [r for r in results if r.get('status') == 'REJECTED']

        lines.append(f"  总订单: {len(orders)}")
        lines.append(f"  已执行: {len(executed)}")
        lines.append(f"  已拒绝: {len(rejected)}")
        lines.append("")

        if executed:
            lines.append("  [已执行]")
            for r in executed:
                lines.append(f"    {r['code']} {r['action']} {r['shares']}股 @ {r['price']:.2f}")
            lines.append("")

        if rejected:
            lines.append("  [已拒绝]")
            for r in rejected:
                lines.append(f"    {r['code']} {r['action']} - {r.get('reason', '')}")
            lines.append("")

        # 账户状态
        lines.append("  [账户状态]")
        lines.append(f"    现金: {self.account.get('cash', 0):,.0f}")
        lines.append(f"    持仓: {len(self.account.get('positions', {}))} 只")
        lines.append("")

        lines.append("=" * 60)

        return '\n'.join(lines)


# 全局实例
executor = AutoExecutor()
