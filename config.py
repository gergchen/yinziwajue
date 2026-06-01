"""
AStock Alpha Lab V1 — 全局配置
"""
import os
from pathlib import Path

# ============================================================
# 路径配置
# ============================================================
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data" / "raw"
CACHE_DIR = PROJECT_ROOT / "data" / "cache"
REPORT_DIR = PROJECT_ROOT / "reports"

for _d in [DATA_DIR, CACHE_DIR, REPORT_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# ============================================================
# 数据参数
# ============================================================
START_DATE = "20100101"
END_DATE = "20251231"

# 数据源: "tushare" 或 "akshare"
DATA_SOURCE = "akshare"

# Tushare Token（用户需自行替换）
TUSHARE_TOKEN = os.getenv("TUSHARE_TOKEN", "")

# ============================================================
# 回测参数
# ============================================================
TOP_N = 30            # Top N 选股
REBALANCE_FREQ = "M"  # 调仓频率: "M" = 月末, "W" = 周末, "D" = 每日
HOLDING_COST = 0.0003  # 单边手续费 + 滑点 (万3)
BENCHMARK_INDEX = "000300.SH"  # 基准: 沪深300

# ============================================================
#  IC 筛选参数
# ============================================================
IC_THRESHOLD = 0.02   # 均值 IC 绝对值 >= 0.02 视为有效
IC_IR_THRESHOLD = 0.5 # IC_IR >= 0.5 视为稳定
