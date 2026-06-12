# -*- coding: utf-8 -*-
"""
P1/P2/P3 集成测试: 约束 + 风险平价 + 自动化
============================================================
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
import numpy as np
import pytest


@pytest.fixture
def sample_df():
    """构造模拟数据: 50只股票, 120天"""
    np.random.seed(42)
    n_stocks = 50
    n_days = 120
    codes = [f'{i:06d}.SZ' for i in range(1, n_stocks + 1)] * n_days
    dates = pd.date_range('2024-01-01', periods=n_days).tolist() * n_stocks
    
    n = n_stocks * n_days
    close = np.random.uniform(10, 50, n)
    returns = np.random.randn(n) * 0.02
    
    df = pd.DataFrame({
        'ts_code': sorted(codes),
        'trade_date': sorted(dates),
        'close': close,
        'open': close * 0.99,
        'high': close * 1.02,
        'low': close * 0.98,
        'vol': np.random.uniform(1e6, 1e7, n),
        'amount': np.random.uniform(1e7, 1e8, n),
        'returns': returns,
        'realized_vol_60': np.abs(np.random.randn(n) * 0.02),
    })
    return df


class TestPortfolioConstraints:
    """P1: 组合约束测试"""

    def test_st_stock_filter(self):
        """ST 股票过滤"""
        from constraints.portfolio_constraints import PortfolioConstraints
        
        constraints = PortfolioConstraints()
        
        candidates = [
            {'code': '000001', 'name': '平安银行'},
            {'code': '000002', 'name': 'ST万科'},
            {'code': '000003', 'name': '*ST新海'},
            {'code': '000004', 'name': '国农科技'},
        ]
        
        filtered = constraints.filter_st_stocks(candidates)
        
        # 应该过滤掉 ST 和 *ST
        assert len(filtered) == 2
        assert filtered[0]['code'] == '000001'
        assert filtered[1]['code'] == '000004'

    def test_board_constraint(self):
        """板块约束"""
        from constraints.portfolio_constraints import PortfolioConstraints
        
        constraints = PortfolioConstraints(max_same_board_new=1)
        
        candidates = [
            {'code': '300001'},  # ChiNext
            {'code': '300002'},  # ChiNext
            {'code': '000001'},  # Main
        ]
        
        current_holdings = {}
        
        filtered = constraints.filter_by_board_constraint(candidates, current_holdings)
        
        # ChiNext 只能新增 1 只
        assert len(filtered) == 2
        assert filtered[0]['code'] == '300001'
        assert filtered[1]['code'] == '000001'

    def test_amount_filter(self, sample_df):
        """成交额过滤"""
        from constraints.portfolio_constraints import PortfolioConstraints
        
        constraints = PortfolioConstraints(min_amount_percentile=0.5)
        
        candidates = [
            {'code': '000001'},
            {'code': '000002'},
        ]
        
        filtered = constraints.filter_by_amount(candidates, sample_df)
        
        # 过滤后应该少于等于原始数量
        assert len(filtered) <= len(candidates)


class TestRiskParity:
    """P2: 风险平价优化器测试"""

    def test_covariance_matrix(self, sample_df):
        """协方差矩阵计算"""
        from portfolio.risk_parity import RiskParityOptimizer
        
        optimizer = RiskParityOptimizer()
        codes = ['000001.SZ', '000002.SZ', '000003.SZ']
        
        cov_matrix, available_codes = optimizer.compute_covariance_matrix(sample_df, codes)
        
        if cov_matrix is not None:
            assert cov_matrix.shape[0] == len(available_codes)
            assert cov_matrix.shape[1] == len(available_codes)

    def test_risk_parity_weights(self):
        """风险平价权重计算"""
        from portfolio.risk_parity import RiskParityOptimizer
        
        optimizer = RiskParityOptimizer()
        
        # 差异明显的协方差矩阵
        cov_matrix = np.array([
            [0.01, 0.005],
            [0.005, 0.09],
        ])
        
        weights = optimizer.risk_parity_weights(cov_matrix)
        
        # 权重和应该为 1
        assert abs(sum(weights) - 1.0) < 0.01
        # 权重应该大于 0
        assert all(w > 0 for w in weights)

    def test_optimize(self, sample_df):
        """完整优化流程"""
        from portfolio.risk_parity import RiskParityOptimizer
        
        optimizer = RiskParityOptimizer()
        codes = ['000001.SZ', '000002.SZ', '000003.SZ']
        
        result = optimizer.optimize(sample_df, codes)
        
        assert isinstance(result, dict)
        assert len(result) > 0


class TestAutoExecutor:
    """P3: 自动执行器测试"""

    def test_validate_signal_valid(self):
        """有效信号验证"""
        from execution.auto_executor import AutoExecutor
        
        executor = AutoExecutor()
        
        # 有效信号 - SELL (不需要检查持仓限制)
        is_valid, _ = executor.validate_signal({
            'code': '000001',
            'action': 'SELL',
            'price': 10.0,
        })
        assert is_valid

    def test_validate_signal_invalid(self):
        """无效信号验证"""
        from execution.auto_executor import AutoExecutor
        
        executor = AutoExecutor()
        
        # 无效信号 - 缺少代码
        is_valid, _ = executor.validate_signal({
            'action': 'BUY',
            'price': 10.0,
        })
        assert not is_valid
        
        # 无效信号 - 无效价格
        is_valid, _ = executor.validate_signal({
            'code': '000001',
            'action': 'BUY',
            'price': -10.0,
        })
        assert not is_valid

    def test_calculate_order(self):
        """订单计算"""
        from execution.auto_executor import AutoExecutor
        
        executor = AutoExecutor()
        
        order = executor.calculate_order({
            'code': '000001',
            'action': 'BUY',
            'price': 10.0,
            'pos_pct': 0.1,
        })
        
        assert order['code'] == '000001'
        assert order['action'] == 'BUY'
        assert order['shares'] >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
