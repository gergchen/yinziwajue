# -*- coding: utf-8 -*-
"""
hybrid_allocator.py - 混合仓位分配器
============================================================
根据市场状态分配均值回归和动量追涨的资金比例。
动态调整: 3天连续亏损降低动量比例，3天连续盈利提升。
"""

# Base momentum allocation by regime
REGIME_ALLOCATION = {
    'bull': 0.30,      # 牛市: 30% 动量
    'neutral': 0.15,   # 震荡: 15% 动量
    'bear': 0.05,      # 熊市: 5% 动量
}

MIN_MOMENTUM_PCT = 0.05
MAX_MOMENTUM_PCT = 0.30


def allocate(regime, total_capital):
    """
    Allocate capital between mean reversion and momentum strategies.

    Parameters
    ----------
    regime : str
        Market regime: 'bull', 'neutral', or 'bear'
    total_capital : float
        Total available capital

    Returns
    -------
    dict
        {mean_reversion, momentum, momentum_pct, regime}
    """
    momentum_pct = REGIME_ALLOCATION.get(regime, 0.15)
    momentum_capital = total_capital * momentum_pct
    reversion_capital = total_capital - momentum_capital

    return {
        'mean_reversion': round(reversion_capital, 2),
        'momentum': round(momentum_capital, 2),
        'momentum_pct': round(momentum_pct, 4),
        'regime': regime,
    }


def adjust_for_performance(history, current_split):
    """
    Adjust momentum allocation based on recent performance.

    Parameters
    ----------
    history : list of float
        Recent daily returns (negative = loss)
    current_split : float
        Current momentum allocation percentage

    Returns
    -------
    float
        Adjusted momentum allocation percentage
    """
    if len(history) < 3:
        return current_split

    recent_3 = history[-3:]

    # 3 consecutive losses -> reduce
    if all(r < 0 for r in recent_3):
        adjusted = max(current_split - 0.05, MIN_MOMENTUM_PCT)
        return adjusted

    # 3 consecutive wins -> increase
    if all(r > 0 for r in recent_3):
        adjusted = min(current_split + 0.05, MAX_MOMENTUM_PCT)
        return adjusted

    return current_split


def generate_orders(allocator_result, momentum_stocks, reversion_stocks):
    """
    Generate buy/sell orders based on allocation.

    Parameters
    ----------
    allocator_result : dict
        Output from allocate()
    momentum_stocks : list
        Top momentum stocks from scorer
    reversion_stocks : list
        Top mean-reversion stocks from factor ranking

    Returns
    -------
    list of dicts
        Order instructions
    """
    orders = []

    # Momentum orders
    mom_capital = allocator_result['momentum']
    if momentum_stocks and mom_capital > 0:
        per_stock = mom_capital / min(len(momentum_stocks), 5)
        for s in momentum_stocks[:5]:
            orders.append({
                'code': s.get('code', ''),
                'name': s.get('name', ''),
                'side': 'buy',
                'capital': round(per_stock, 2),
                'strategy': 'momentum',
                'score': s.get('score', 0),
            })

    # Reversion orders
    rev_capital = allocator_result['mean_reversion']
    if reversion_stocks and rev_capital > 0:
        per_stock = rev_capital / min(len(reversion_stocks), 10)
        for s in reversion_stocks[:10]:
            orders.append({
                'code': s.get('code', '') or s.get('ts_code', ''),
                'name': s.get('name', ''),
                'side': 'buy',
                'capital': round(per_stock, 2),
                'strategy': 'mean_reversion',
                'score': s.get('score', 0),
            })

    return orders
