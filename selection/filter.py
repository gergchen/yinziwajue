"""
因子筛选模块
============================================================
职责: 基于 IC 指标对因子进行筛选。
============================================================
"""
import logging
from typing import Dict, List, Optional

import pandas as pd
import numpy as np

from config import IC_THRESHOLD, IC_IR_THRESHOLD

logger = logging.getLogger(__name__)


def filter_by_ic(
    ic_summaries: Dict[str, dict],
    ic_threshold: float = IC_THRESHOLD,
    ic_ir_threshold: float = IC_IR_THRESHOLD,
) -> List[str]:
    """
    根据 IC 指标筛选有效因子。

    条件:
      |mean_ic| >= ic_threshold  AND  ic_ir >= ic_ir_threshold

    参数
    ----------
    ic_summaries    : {factor_name: ic_summary_dict}
    ic_threshold    : 均值 IC 阈值
    ic_ir_threshold : IC_IR 阈值

    返回
    -------
    List[str]  通过筛选的因子名列表
    """
    passed = []
    for name, s in ic_summaries.items():
        mean_ic = s.get("mean_ic", 0)
        ic_ir = s.get("ic_ir_ic", 0)
        if abs(mean_ic) >= ic_threshold and abs(ic_ir) >= ic_ir_threshold:
            passed.append(name)
    return passed


def rank_factors_by_ic_ir(
    ic_summaries: Dict[str, dict],
    top_n: Optional[int] = None,
) -> List[str]:
    """
    按 IC_IR 降序排列因子。
    """
    scored = [
        (name, abs(s.get("ic_ir_ic", 0)))
        for name, s in ic_summaries.items()
    ]
    scored.sort(key=lambda x: x[1], reverse=True)
    ranked = [name for name, _ in scored]
    return ranked[:top_n] if top_n else ranked
