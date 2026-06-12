# -*- coding: utf-8 -*-
"""
仓位调节器 - 大盘/新闻/板块信号 → 仓位控制
============================================================
核心逻辑:
  个股因子 → 选哪只股票
  本模块   → 做不做 / 做多少 / 做哪个板块

信号输出:
  position_ratio: 0.0~1.0 (建议仓位比例)
  sector_boost:   dict {板块: 加权系数}
  regime:         当前市场状态
============================================================
"""
import pandas as pd
import numpy as np
from datetime import datetime


class PositionOverlay:

    def __init__(self):
        self.signals = {}

    def compute(self, df):
        """
        从日线数据计算仓位信号。
        
        返回: dict {
            'position_ratio': float (0~1),
            'regime': str,
            'details': dict,
            'sector_boost': dict,
        }
        """
        df = df.copy()
        latest = df['trade_date'].max()
        today = df[df['trade_date'] == latest]

        # ============================================================
        # 1. 大盘情绪 (涨跌比 + 均线站上率 + 涨停/跌停比)
        # ============================================================
        returns = today['returns'].dropna()
        if len(returns) == 0:
            return self._default()

        up = (returns > 0).sum()
        down = (returns < 0).sum()
        breadth = up / max(down, 1)

        # 站上20日均线比例
        g = df.groupby('ts_code')
        ma20 = g['close'].transform(lambda s: s.rolling(20, min_periods=10).mean())
        today_mask = df['trade_date'] == latest
        above = (df.loc[today_mask, 'close'] > ma20.loc[today_mask]).mean()

        # 涨跌停
        prefix = today['ts_code'].str[:3]
        lim_up = np.where(prefix.isin(['300','301','688','689']), 0.195, 0.095)
        lim_down = -lim_up
        n_limit_up = (today['returns'].values >= lim_up).sum()
        n_limit_down = (today['returns'].values <= lim_down).sum()
        limit_ratio = (n_limit_up - n_limit_down) / max(len(today), 1)

        # 5日动量
        mkt_ret5 = df.groupby('trade_date')['returns'].mean().tail(5).mean()

        # 大盘情绪分 (0~100)
        score = 0
        if breadth > 1.5: score += 30
        elif breadth > 1.0: score += 15
        elif breadth < 0.5: score -= 20

        if above > 0.6: score += 25
        elif above > 0.4: score += 10
        elif above < 0.3: score -= 15

        if limit_ratio > 0.02: score += 15
        elif limit_ratio < -0.02: score -= 15

        if mkt_ret5 > 0.01: score += 20
        elif mkt_ret5 > 0: score += 10
        elif mkt_ret5 < -0.02: score -= 20

        score = max(0, min(100, score + 50))  # 归到 0~100

        # ============================================================
        # 2. Regime 判定
        # ============================================================
        if score >= 70:
            regime = 'bull'
            pos_ratio = 1.0
        elif score >= 45:
            regime = 'sideways'
            pos_ratio = 0.7
        elif score >= 25:
            regime = 'cautious'
            pos_ratio = 0.4
        else:
            regime = 'bear'
            pos_ratio = 0.0

        # ============================================================
        # 3. 板块动量 (选强板块)
        # ============================================================
        df['_board'] = df['ts_code'].str[:3].apply(
            lambda x: 'gem' if x in ['300','301'] else
                      'star' if x in ['688','689'] else
                      'sme' if x in ['002','003'] else
                      'main_sz' if x in ['000','001'] else
                      'main_sh' if x.startswith('60') else 'other'
        )
        board_names = {
            'main_sh': '沪主板', 'main_sz': '深主板',
            'sme': '中小板', 'gem': '创业板', 'star': '科创板'
        }

        recent = df[df['trade_date'] >= df['trade_date'].max() - pd.Timedelta(days=30)]
        board_ret = recent.groupby('_board')['returns'].mean()
        board_rank = board_ret.rank(ascending=False)

        sector_boost = {}
        for board, ret in board_ret.items():
            name = board_names.get(board, board)
            if ret > board_ret.quantile(0.7):
                sector_boost[name] = 1.3  # 强势板块 +30%
            elif ret < board_ret.quantile(0.3):
                sector_boost[name] = 0.7  # 弱势板块 -30%
            else:
                sector_boost[name] = 1.0

        # ============================================================
        # 4. 近期涨跌停情绪
        # ============================================================
        recent_5d = df[df['trade_date'] >= df['trade_date'].max() - pd.Timedelta(days=7)]
        recent_returns = recent_5d.groupby('trade_date')['returns'].mean()
        volatility = recent_returns.std()

        # 高波动降仓
        if volatility > 0.025:
            pos_ratio *= 0.7

        details = {
            'breadth': round(breadth, 2),
            'above_ma20': round(above * 100, 1),
            'limit_up': int(n_limit_up),
            'limit_down': int(n_limit_down),
            'mkt_ret5': round(mkt_ret5 * 100, 2),
            'sentiment_score': score,
            'volatility': round(volatility * 100, 2),
        }

        self.signals = {
            'position_ratio': round(pos_ratio, 2),
            'regime': regime,
            'details': details,
            'sector_boost': sector_boost,
            'date': str(latest.date() if hasattr(latest, 'date') else latest),
        }
        return self.signals

    def _default(self):
        return {
            'position_ratio': 0.5,
            'regime': 'unknown',
            'details': {},
            'sector_boost': {},
            'date': '',
        }

    def format_report(self, sig=None):
        """格式化输出"""
        if sig is None:
            sig = self.signals
        if not sig:
            return "No signal"

        lines = []
        d = sig.get('details', {})
        lines.append("=" * 50)
        lines.append(f"  仓位调节器  |  {sig.get('date', '')}")
        lines.append("=" * 50)
        lines.append(f"")
        lines.append(f"  市场状态: {sig['regime'].upper()}")
        lines.append(f"  建议仓位: {sig['position_ratio']*100:.0f}%")
        lines.append(f"")
        lines.append(f"  大盘指标:")
        lines.append(f"    涨跌比:     {d.get('breadth', '-')} (>1.5=强, <0.5=弱)")
        lines.append(f"    站上MA20:   {d.get('above_ma20', '-')}% (>60%=强)")
        lines.append(f"    涨停/跌停:  {d.get('limit_up', 0)} / {d.get('limit_down', 0)}")
        lines.append(f"    5日收益:    {d.get('mkt_ret5', '-')}%")
        lines.append(f"    情绪分:     {d.get('sentiment_score', '-')}/100")
        lines.append(f"    波动率:     {d.get('volatility', '-')}%")
        lines.append(f"")
        if sig.get('sector_boost'):
            lines.append(f"  板块加权:")
            for name, boost in sorted(sig['sector_boost'].items(), key=lambda x: -x[1]):
                tag = "↑" if boost > 1.1 else "↓" if boost < 0.9 else "→"
                lines.append(f"    {name:<8} {tag} x{boost:.1f}")
        lines.append("=" * 50)
        return '\n'.join(lines)


overlay = PositionOverlay()
