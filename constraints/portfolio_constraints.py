# -*- coding: utf-8 -*-
"""
组合约束模块
============================================================
P1 改进: 行业/市值/板块分散化约束
P2 改进: ST 股票过滤
============================================================
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Set
from config import get_board


class PortfolioConstraints:
    """组合约束引擎。"""

    def __init__(
        self,
        max_same_board_new: int = 2,       # 同板块最多新增数
        max_board_pct: float = 0.50,       # 单板块最大仓位占比
        min_amount_percentile: float = 0.20,  # 最低成交额分位数
        exclude_st: bool = True,           # 排除 ST 股票
    ):
        self.max_same_board_new = max_same_board_new
        self.max_board_pct = max_board_pct
        self.min_amount_percentile = min_amount_percentile
        self.exclude_st = exclude_st

    def get_board_name(self, code: str) -> str:
        """获取股票板块名称。"""
        board, _ = get_board(code)
        return board

    def is_st_stock(self, name: str) -> bool:
        """判断是否为 ST 股票。"""
        if not name:
            return False
        name_upper = name.upper()
        return 'ST' in name_upper or '*ST' in name_upper

    def filter_st_stocks(
        self,
        candidates: List[dict],
    ) -> List[dict]:
        """
        过滤 ST 股票。
        """
        if not self.exclude_st:
            return candidates

        filtered = []
        for c in candidates:
            name = c.get('name', '')
            if not self.is_st_stock(name):
                filtered.append(c)
        return filtered

    def filter_by_board_constraint(
        self,
        candidates: List[dict],
        current_holdings: Dict[str, dict],
    ) -> List[dict]:
        """
        过滤掉会导致板块过度集中的候选股。
        只限制新增数量，不考虑已有持仓。

        返回: 过滤后的候选列表
        """
        # 统计候选中的板块分布
        board_count = {}
        filtered = []
        for c in candidates:
            code = c['code']
            # 跳过已持仓的
            if code in current_holdings:
                filtered.append(c)
                continue

            board = self.get_board_name(code)
            current_count = board_count.get(board, 0)

            # 检查板块集中度
            if current_count >= self.max_same_board_new:
                continue  # 该板块新增已满

            filtered.append(c)
            board_count[board] = current_count + 1

        return filtered

    def filter_by_amount(
        self,
        candidates: List[dict],
        df: pd.DataFrame,
    ) -> List[dict]:
        """
        过滤成交额过小的股票 (避免流动性风险)。
        """
        latest_date = df['trade_date'].max()
        latest = df[df['trade_date'] == latest_date]

        if latest.empty:
            return candidates

        # 计算成交额阈值
        amount_threshold = latest['amount'].quantile(self.min_amount_percentile)

        filtered = []
        for c in candidates:
            code = c['code']
            ts_code = f"{code}.SZ" if code.startswith(('0', '3')) else f"{code}.SH"
            stock_data = latest[latest['ts_code'] == ts_code]

            if stock_data.empty:
                continue

            amount = stock_data['amount'].iloc[0]
            if amount >= amount_threshold:
                filtered.append(c)

        return filtered

    def apply_all(
        self,
        candidates: List[dict],
        current_holdings: Dict[str, dict],
        df: pd.DataFrame,
    ) -> List[dict]:
        """
        应用所有约束, 返回最终候选列表。
        """
        # 0. 过滤 ST 股票
        filtered = self.filter_st_stocks(candidates)

        # 1. 板块约束 (只限制新增)
        filtered = self.filter_by_board_constraint(filtered, current_holdings)

        # 2. 成交额约束
        filtered = self.filter_by_amount(filtered, df)

        return filtered


# 全局实例
constraints = PortfolioConstraints()
