# -*- coding: utf-8 -*-
"""
换手率平滑处理
============================================================
进阶优化 3: 高换手率与交易摩擦成本
============================================================
问题: IC 和 Regime 动态变化导致权重剧烈变化，频繁调仓
方案: 迟滞区间 (Hysteresis) + 持仓容忍度
============================================================
"""
import numpy as np
import pandas as pd
from typing import Dict, List, Optional


class TurnoverSmoother:
    """换手率平滑器。"""

    def __init__(
        self,
        regime_hysteresis: float = 0.1,      # Regime 切换迟滞区间
        ic_smoothing_window: int = 5,         # IC 平滑窗口
        position_tolerance: int = 10,         # 持仓容忍度 (排名跌到多少名内不换)
        min_hold_days: int = 3,               # 最小持仓天数
    ):
        self.regime_hysteresis = regime_hysteresis
        self.ic_smoothing_window = ic_smoothing_window
        self.position_tolerance = position_tolerance
        self.min_hold_days = min_hold_days

    def smooth_regime_transition(
        self,
        current_regime: str,
        new_regime: str,
        confidence: float,
        current_hold_days: int,
    ) -> str:
        """
        平滑 Regime 切换

        参数
        ----------
        current_regime : 当前 Regime
        new_regime : 新检测到的 Regime
        confidence : 切换置信度 (0-1)
        current_hold_days : 当前持仓天数

        返回
        -------
        平滑后的 Regime
        """
        # 如果是同一个 Regime，不需要切换
        if current_regime == new_regime:
            return new_regime

        # 如果持仓天数不够，延迟切换
        if current_hold_days < self.min_hold_days:
            return current_regime

        # 如果置信度不够，延迟切换
        if confidence < (0.5 + self.regime_hysteresis):
            return current_regime

        return new_regime

    def smooth_ic_weights(
        self,
        current_weights: Dict[str, float],
        new_weights: Dict[str, float],
        alpha: float = 0.3,
    ) -> Dict[str, float]:
        """
        平滑 IC 权重变化

        参数
        ----------
        current_weights : 当前权重
        new_weights : 新计算的权重
        alpha : 平滑系数 (0-1, 越小越平滑)

        返回
        -------
        平滑后的权重
        """
        smoothed = {}

        for factor in set(list(current_weights.keys()) + list(new_weights.keys())):
            curr_w = current_weights.get(factor, 0)
            new_w = new_weights.get(factor, 0)

            # 指数移动平均
            smoothed_w = alpha * new_w + (1 - alpha) * curr_w
            smoothed[factor] = smoothed_w

        return smoothed

    def should_replace_position(
        self,
        current_rank: int,
        new_rank: int,
        current_hold_days: int,
    ) -> bool:
        """
        判断是否应该替换持仓

        参数
        ----------
        current_rank : 当前持仓排名
        new_rank : 候选股票排名
        current_hold_days : 当前持仓天数

        返回
        -------
        是否替换
        """
        # 如果持仓天数不够，不换
        if current_hold_days < self.min_hold_days:
            return False

        # 如果当前持仓还在容忍范围内，不换
        if current_rank <= self.position_tolerance:
            return False

        # 如果新股票排名明显更好，替换
        if new_rank < current_rank * 0.5:  # 新股票排名至少好一倍
            return True

        return False

    def calculate_turnover_cost(
        self,
        trades: List[dict],
        commission_rate: float = 0.00025,
        stamp_tax_rate: float = 0.001,
        slippage_rate: float = 0.001,
    ) -> float:
        """
        计算换手成本

        参数
        ----------
        trades : 交易记录
        commission_rate : 佣金率
        stamp_tax_rate : 印花税率
        slippage_rate : 滑点率

        返回
        -------
        总换手成本
        """
        total_cost = 0

        for trade in trades:
            amount = trade.get('amount', 0)
            action = trade.get('action', '')

            # 佣金 (双边)
            cost = amount * commission_rate * 2

            # 印花税 (只卖出)
            if action == 'SELL':
                cost += amount * stamp_tax_rate

            # 滑点
            cost += amount * slippage_rate

            total_cost += cost

        return total_cost


# 全局实例
turnover_smoother = TurnoverSmoother()
