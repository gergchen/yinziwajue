# -*- coding: utf-8 -*-
"""
风险平价优化器
============================================================
P2 改进: 从等权升级到风险平价 (Risk Parity)
============================================================
核心思想:
  每只股票对组合的风险贡献相等
  高波动股票 → 低仓位
  低波动股票 → 高仓位
============================================================
"""
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from typing import Dict, List, Optional


class RiskParityOptimizer:
    """风险平价优化器。"""

    def __init__(
        self,
        risk_free_rate: float = 0.02,  # 无风险利率 (年化)
        lookback_days: int = 60,        # 协方差计算回溯天数
    ):
        self.risk_free_rate = risk_free_rate
        self.lookback_days = lookback_days

    def compute_covariance_matrix(
        self,
        returns_df: pd.DataFrame,
        codes: List[str],
    ) -> np.ndarray:
        """
        计算协方差矩阵。

        参数
        ----------
        returns_df : DataFrame, columns = ts_code, trade_date, returns
        codes : 股票代码列表

        返回
        -------
        协方差矩阵 (annualized)
        """
        # 过滤最近 N 天的数据
        latest_date = returns_df['trade_date'].max()
        cutoff_date = latest_date - pd.Timedelta(days=self.lookback_days * 1.5)  # 留余量
        recent = returns_df[returns_df['trade_date'] >= cutoff_date]

        # pivot 成宽表
        pivot = recent.pivot_table(
            index='trade_date',
            columns='ts_code',
            values='returns',
        )

        # 只保留目标股票
        available_codes = [c for c in codes if c in pivot.columns]
        if len(available_codes) < 2:
            return None, available_codes

        pivot = pivot[available_codes].dropna()

        # 计算协方差矩阵 (年化)
        cov_matrix = pivot.cov().values * 252

        return cov_matrix, available_codes

    def risk_parity_weights(
        self,
        cov_matrix: np.ndarray,
        max_iter: int = 1000,
    ) -> np.ndarray:
        """
        计算风险平价权重。

        目标: 每只股票对组合的风险贡献相等

        返回
        -------
        权重数组 (sum = 1)
        """
        n = cov_matrix.shape[0]
        if n == 0:
            return np.array([])

        # 目标函数: 最小化风险贡献的方差
        def objective(weights):
            portfolio_vol = np.sqrt(weights @ cov_matrix @ weights)
            if portfolio_vol < 1e-10:
                return 0

            # 边际风险贡献
            marginal_risk = cov_matrix @ weights
            # 风险贡献
            risk_contrib = weights * marginal_risk / portfolio_vol
            # 目标: 所有风险贡献相等
            target_risk = portfolio_vol / n
            # 最小化偏差
            return np.sum((risk_contrib - target_risk) ** 2)

        # 初始权重: 等权
        x0 = np.ones(n) / n

        # 约束: 权重和 = 1
        constraints = {'type': 'eq', 'fun': lambda w: np.sum(w) - 1}

        # 边界: 每只股票 0% ~ 40%
        bounds = [(0.0, 0.4)] * n

        # 优化
        result = minimize(
            objective,
            x0,
            method='SLSQP',
            bounds=bounds,
            constraints=constraints,
            options={'maxiter': max_iter, 'ftol': 1e-10},
        )

        if result.success:
            weights = result.x
            # 归一化
            weights = weights / weights.sum()
            return weights
        else:
            # 优化失败，返回等权
            return np.ones(n) / n

    def optimize(
        self,
        returns_df: pd.DataFrame,
        codes: List[str],
        scores: Optional[Dict[str, float]] = None,
    ) -> Dict[str, float]:
        """
        执行风险平价优化。

        参数
        ----------
        returns_df : DataFrame with ts_code, trade_date, returns
        codes : 候选股票代码列表
        scores : 因子得分 (可选，用于调整目标权重)

        返回
        -------
        {code: weight} 字典
        """
        # 计算协方差矩阵
        cov_matrix, available_codes = self.compute_covariance_matrix(returns_df, codes)

        if cov_matrix is None or len(available_codes) < 2:
            # 不够计算，返回等权
            equal_weight = 1.0 / max(len(codes), 1)
            return {code: equal_weight for code in codes}

        # 计算风险平价权重
        weights = self.risk_parity_weights(cov_matrix)

        # 构建结果
        result = {}
        for i, code in enumerate(available_codes):
            result[code] = float(weights[i])

        # 对于不在协方差矩阵中的股票，给等权
        equal_weight = 1.0 / max(len(codes), 1)
        for code in codes:
            if code not in result:
                result[code] = equal_weight * 0.5  # 降权

        return result

    def format_report(
        self,
        weights: Dict[str, float],
        codes: List[str],
        names: Dict[str, str],
    ) -> str:
        """格式化输出。"""
        lines = []
        lines.append("=" * 50)
        lines.append("  风险平价权重")
        lines.append("=" * 50)
        lines.append(f"  {'Code':<8} {'Name':<10} {'Weight':>8}")
        lines.append(f"  {'-'*30}")

        for code in codes:
            w = weights.get(code, 0)
            name = names.get(code, '')
            lines.append(f"  {code:<8} {name:<10} {w*100:>7.1f}%")

        lines.append("=" * 50)
        return '\n'.join(lines)


# 全局实例
risk_parity = RiskParityOptimizer()
