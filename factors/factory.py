"""
因子工厂 / 注册中心
============================================================
职责:
  1. 导入所有因子模块，触发 @register_factor 装饰器
  2. 提供 get_factor / list_factors / compute_all_factors 接口
============================================================
"""
import logging
import importlib
from typing import Dict, List, Optional, Type

import pandas as pd

from .base import Factor, _registry

logger = logging.getLogger(__name__)

# 所有因子模块路径（自动导入）
_FACTOR_MODULES = [
    # V1 原始因子 (20个)
    "factors.momentum",
    "factors.volatility",
    "factors.liquidity",
    "factors.trend",
    "factors.efficiency",
    # V7 新增因子 (16个)
    "factors.mean_reversion",
    "factors.quality",
    "factors.volume_price",
    "factors.advanced_momentum",
    "factors.short_term",
    # V8 新增因子: 卖出信号 + 做T信号
    "factors.sell_signals",
    "factors.t_signals",
    # V9 新增因子: 洗盘检测
    "factors.washout",
]

# 保证只导入一次
_imported = False


def _ensure_imported() -> None:
    """延迟导入所有因子模块，触发注册装饰器。"""
    global _imported
    if _imported:
        return
    for mod_name in _FACTOR_MODULES:
        try:
            importlib.import_module(mod_name)
        except Exception as e:
            logger.warning("导入因子模块失败 %s: %s", mod_name, e)
    _imported = True


def list_factors() -> List[str]:
    """返回所有已注册的因子名列表。"""
    _ensure_imported()
    return sorted(_registry.keys())


def get_factor(name: str) -> Factor:
    """根据名称获取因子实例。"""
    _ensure_imported()
    if name not in _registry:
        raise KeyError(f"未知因子: '{name}'，可用: {list(_registry.keys())}")
    return _registry[name]()


def compute_all_factors(
    df: pd.DataFrame,
    factor_names: Optional[List[str]] = None,
) -> pd.DataFrame:
    """批量计算指定因子，合并到 df 后返回。"""
    _ensure_imported()
    names = factor_names or list_factors()

    result = df.copy()
    for name in names:
        try:
            factor = get_factor(name)
            result[name] = factor.compute(df)
            logger.debug("因子 %s 计算完成", name)
        except Exception as e:
            logger.error("因子 %s 计算失败: %s", name, e)
            result[name] = None

    return result


def factor_summary() -> str:
    """打印因子清单。"""
    _ensure_imported()
    lines = [
        f"因子总数: {len(_registry)}",
        "",
        "V1 原始因子 (20):",
    ]

    v1_names = [
        "momentum_20", "momentum_60", "momentum_120",
        "volatility_20", "volatility_60", "ATR_20",
        "turnover_rate", "volume_ratio", "amount_change",
        "ma_gap_20_60", "price_above_ma60", "trend_strength",
        "efficiency_ratio", "up_efficiency", "down_efficiency",
        "high_low_ratio", "return_skew_20",
        "volume_trend", "ma_gap_5_20",
    ]

    new_names = [n for n in sorted(_registry.keys()) if n not in v1_names]

    for name in v1_names:
        if name in _registry:
            cls = _registry[name]
            desc = cls.description if hasattr(cls, "description") else ""
            lines.append(f"  {name:30s}  {desc}")

    lines.append(f"\nV7 新增因子 ({len(new_names)}):")
    for name in new_names:
        cls = _registry[name]
        desc = cls.description if hasattr(cls, "description") else ""
        lines.append(f"  {name:30s}  {desc}")

    return "\n".join(lines)
