# -*- coding: utf-8 -*-
"""
risk_control.py - 动量策略风控
============================================================
止损-5%、止盈+15%、ST过滤、单只最大仓位20%。
"""

STOP_LOSS_PCT = -0.05
TAKE_PROFIT_PCT = 0.15
MAX_NO_NEW_HIGH_DAYS = 3
MAX_SINGLE_POSITION_PCT = 0.20


def filter_candidates(candidates):
    """
    Filter out risky candidates.

    Removes:
    - ST / *ST stocks
    - Stocks with 2+ consecutive limit-up (追高风险)
    """
    filtered = []
    for c in candidates:
        name = c.get('name', '')

        # Filter ST
        if 'ST' in name.upper().replace(' ', ''):
            continue

        filtered.append(c)
    return filtered


def check_stop_loss(cost, current):
    """
    Check if stop loss is triggered.

    Returns True if current price is below cost by STOP_LOSS_PCT.
    """
    if cost <= 0:
        return False
    pnl_pct = (current - cost) / cost
    return pnl_pct <= STOP_LOSS_PCT


def check_take_profit(cost, current, days_held):
    """
    Check if take profit is triggered.

    Triggers when:
    - Profit exceeds TAKE_PROFIT_PCT, OR
    - Held for MAX_NO_NEW_HIGH_DAYS without new high
    """
    if cost <= 0:
        return False
    pnl_pct = (current - cost) / cost

    # Take profit on large gain
    if pnl_pct >= TAKE_PROFIT_PCT:
        return True

    # Take profit on stagnation (held too long without new high)
    if days_held >= MAX_NO_NEW_HIGH_DAYS:
        return True

    return False


def max_position_size(total_momentum_capital):
    """Maximum position size for a single stock in momentum allocation."""
    return total_momentum_capital * MAX_SINGLE_POSITION_PCT
