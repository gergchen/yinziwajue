"""
因子基类
============================================================
所有因子必须继承 Factor 并实现 compute 方法。

约定:
  - compute 输入: OHLCV DataFrame (含 ts_code, trade_date, open, high, low, close, vol, amount)
  - compute 输出: pd.Series, index 与输入 df 对齐
  - 不允许在 compute 内部修改输入 df
  - 因子名通过 name 属性注册
============================================================
"""
from typing import Dict, Type
import pandas as pd


# 全局注册表（由 factory.py 管理）
_registry: Dict[str, Type["Factor"]] = {}


class Factor:
    """因子基类。"""

    name: str = "base_factor"
    description: str = ""

    def compute(self, df: pd.DataFrame) -> pd.Series:
        """
        计算因子值。

        参数
        ----------
        df : DataFrame
            含 ts_code, trade_date, open, high, low, close, vol, amount

        返回
        -------
        Series
            与 df 等长的因子值，index 与 df 一致
        """
        raise NotImplementedError(
            f"因子 {self.name} 未实现 compute 方法"
        )

    def __repr__(self) -> str:
        return f"Factor(name='{self.name}', desc='{self.description}')"


def register_factor(cls: Type[Factor]) -> Type[Factor]:
    """装饰器：将因子类注册到全局注册表。"""
    name = cls.name
    if name in _registry:
        raise ValueError(f"因子名 '{name}' 已注册: {_registry[name]}")
    _registry[name] = cls
    return cls
