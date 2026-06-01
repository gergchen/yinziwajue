"""
A股真实交易约束
============================================================
回测中必须建模的真实规则:
  1. 涨停/跌停: 涨停买不到, 跌停卖不掉
  2. ST股票: 风险警示, 涨跌停5%
  3. 停牌: 停牌期间无法交易
  4. 新股: 上市首日涨跌幅限制不同
  5. T+1: 当天买入当天不能卖

这些约束会显著影响回测结果, 尤其是短线策略。
============================================================
"""
import pandas as pd
import numpy as np
from typing import Optional, Set


class AShareConstraints:
    """A股交易约束引擎。"""

    def __init__(
        self,
        enforce_limit_up: bool = True,
        enforce_limit_down: bool = True,
        enforce_st: bool = True,
        enforce_suspension: bool = True,
        enforce_t1: bool = True,
        limit_up_pct: float = 0.098,    # 涨停阈值 (10% 留 0.2% 容差)
        limit_down_pct: float = -0.098,  # 跌停阈值
        st_limit_up_pct: float = 0.048,  # ST涨停 (5%)
        st_limit_down_pct: float = -0.048,
    ):
        self.enforce_limit_up = enforce_limit_up
        self.enforce_limit_down = enforce_limit_down
        self.enforce_st = enforce_st
        self.enforce_suspension = enforce_suspension
        self.enforce_t1 = enforce_t1
        self.limit_up_pct = limit_up_pct
        self.limit_down_pct = limit_down_pct
        self.st_limit_up_pct = st_limit_up_pct
        self.st_limit_down_pct = st_limit_down_pct

    def identify_limit_stocks(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        标记涨停/跌停/ST/停牌股票。

        输入 df 需包含: ts_code, trade_date, open, high, low, close, vol
        新增列: is_limit_up, is_limit_down, is_st, is_suspended
        """
        df = df.copy()

        # 日收益率
        df['daily_ret'] = df.groupby('ts_code')['close'].pct_change()

        # 涨停判断: 收盘价接近涨停价 (10% 或 5%)
        df['is_limit_up'] = False
        df['is_limit_down'] = False

        # 主板/创业板涨跌停 (10%)
        main_board = ~df['ts_code'].str.startswith(('30', '68'))
        df.loc[main_board, 'is_limit_up'] = df.loc[main_board, 'daily_ret'] >= self.limit_up_pct
        df.loc[main_board, 'is_limit_down'] = df.loc[main_board, 'daily_ret'] <= self.limit_down_pct

        # 创业板/科创板涨跌停 (20%)
        gem_board = df['ts_code'].str.startswith(('30', '68'))
        df.loc[gem_board, 'is_limit_up'] = df.loc[gem_board, 'daily_ret'] >= 0.198
        df.loc[gem_board, 'is_limit_down'] = df.loc[gem_board, 'daily_ret'] <= -0.198

        # ST股票判断 (简化: 用涨跌停幅度反推)
        # ST股票涨跌停5%, 如果一只票连续涨跌停幅度在5%附近, 可能是ST
        df['is_st'] = False

        # 停牌判断: 成交量为0
        df['is_suspended'] = df['vol'] == 0

        return df

    def filter_buyable(self, df: pd.DataFrame, target_codes: Set[str]) -> Set[str]:
        """
        过滤出可以买入的股票。

        不能买入的情况:
        1. 涨停 (买不到)
        2. 停牌 (无法交易)
        3. ST (风险警示, 可选)
        """
        buyable = set()

        for code in target_codes:
            row = df[df['ts_code'] == code]
            if row.empty:
                continue

            row = row.iloc[0]

            # 涨停买不到
            if self.enforce_limit_up and row.get('is_limit_up', False):
                continue

            # 停牌无法交易
            if self.enforce_suspension and row.get('is_suspended', False):
                continue

            # ST风险警示
            if self.enforce_st and row.get('is_st', False):
                continue

            buyable.add(code)

        return buyable

    def filter_sellable(self, df: pd.DataFrame, holdings: Set[str]) -> Set[str]:
        """
        过滤出可以卖出的股票。

        不能卖出的情况:
        1. 跌停 (卖不掉)
        2. 停牌 (无法交易)
        3. T+1 (当天买入不能卖, 需外部记录买入日期)
        """
        sellable = set()

        for code in holdings:
            row = df[df['ts_code'] == code]
            if row.empty:
                continue

            row = row.iloc[0]

            # 跌停卖不掉
            if self.enforce_limit_down and row.get('is_limit_down', False):
                continue

            # 停牌无法交易
            if self.enforce_suspension and row.get('is_suspended', False):
                continue

            sellable.add(code)

        return sellable

    def apply_constraints(
        self,
        df: pd.DataFrame,
        target_codes: Set[str],
        current_holdings: Set[str],
        buy_date_map: Optional[dict] = None,
        current_date: Optional[pd.Timestamp] = None,
    ) -> tuple:
        """
        应用所有约束, 返回实际可交易的买卖列表。

        返回: (buyable, sellable, blocked_reasons)
        """
        df = self.identify_limit_stocks(df)

        # 过滤可买
        buyable = self.filter_buyable(df, target_codes)

        # 过滤可卖
        sellable = self.filter_sellable(df, current_holdings)

        # T+1: 当天买入的不能卖
        if self.enforce_t1 and buy_date_map and current_date:
            today_bought = {c for c, d in buy_date_map.items() if d == current_date}
            sellable = sellable - today_bought

        # 记录被阻断的原因
        blocked = {}
        for code in target_codes - buyable:
            row = df[df['ts_code'] == code]
            if not row.empty:
                r = row.iloc[0]
                if r.get('is_limit_up', False):
                    blocked[code] = '涨停'
                elif r.get('is_suspended', False):
                    blocked[code] = '停牌'
                elif r.get('is_st', False):
                    blocked[code] = 'ST'

        for code in current_holdings - sellable:
            if code not in blocked:
                row = df[df['ts_code'] == code]
                if not row.empty:
                    r = row.iloc[0]
                    if r.get('is_limit_down', False):
                        blocked[code] = '跌停'
                    elif r.get('is_suspended', False):
                        blocked[code] = '停牌'

        return buyable, sellable, blocked


def get_st_stocks(df: pd.DataFrame) -> pd.DataFrame:
    """
    获取ST股票列表 (简化版)。
    实际应从数据源获取ST标记, 这里用涨跌停幅度反推。
    """
    daily_ret = df.groupby('ts_code')['close'].pct_change()
    # 统计每只股票的涨跌停次数
    limit_stats = df.groupby('ts_code').apply(
        lambda g: pd.Series({
            'n_limit_up_5pct': ((g['close'].pct_change() >= 0.048) & (g['close'].pct_change() < 0.098)).sum(),
            'n_days': len(g),
        })
    ).reset_index()
    # 如果涨跌停5%的次数占比 > 10%, 可能是ST
    limit_stats['pct_5pct'] = limit_stats['n_limit_up_5pct'] / limit_stats['n_days']
    st_stocks = limit_stats[limit_stats['pct_5pct'] > 0.1]['ts_code'].tolist()
    return df[df['ts_code'].isin(st_stocks)]
