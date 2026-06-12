"""
AStock Quantitative System - Unified Configuration
============================================================
All settings in one place. No scattered configs.
"""
from pathlib import Path

# ============================================================
# PATHS
# ============================================================
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data" / "raw"
CACHE_DIR = PROJECT_ROOT / "data" / "cache"  # Fixed: was DATA_DIR / "cache"
RAW_DIR = DATA_DIR / "raw"
LOGS_DIR = PROJECT_ROOT / "logs"
REPORTS_DIR = PROJECT_ROOT / "reports"

# Create dirs
for d in [DATA_DIR, CACHE_DIR, RAW_DIR, LOGS_DIR, REPORTS_DIR]:
    d.mkdir(exist_ok=True)

# File paths
PARQUET_FILE = CACHE_DIR / "daily_full_factors.parquet"
ACCOUNT_FILE = PROJECT_ROOT / "paper_account.json"
WATCHLIST_FILE = PROJECT_ROOT / "watchlist.json"
STRATEGY_FILE = PROJECT_ROOT / "strategy.json"

# ============================================================
# CAPITAL
# ============================================================
INITIAL_CAPITAL = 170000  # 初始资金
POSITION_SIZE = 0.1       # 单只股票仓位比例 (10%)
TARGET_VOLATILITY = 0.02     # daily target vol (2%) for position sizing
VOL_LOOKBACK = 20            # days to look back for realized vol
MAX_POSITIONS = 5         # 最大持仓数量

# ============================================================
# FACTORS - Buy (8 factors, validated)
# ============================================================
# Format: {name: (direction, weight)}
# direction: 'long' = 买高值, 'short' = 买低值(取反)
BUY_FACTORS = {
    'overnight_ret':   ('long',  1.0),   # 隔夜动量
    'rev_1':           ('short', 1.0),   # 日频反转
    'close_position':  ('long',  0.8),   # 收盘位置
    'intraday_mom':    ('long',  0.8),   # 日内动量
    'amihud_5':        ('long',  0.5),   # 流动性
    'volume_shock':    ('short', 0.5),   # 成交量反转
    'volatility_60':   ('short', 0.6),   # 波动率
    'rev_3':           ('short', 0.6),   # 3日反转
}

# ============================================================
# FACTORS - Sell (6 factors)
# ============================================================
# Format: {name: threshold}  (value > threshold → sell signal)
SELL_FACTORS = {
    'rsi_overbought':       0.0,    # RSI超买 (>70)
    'bollinger_upper':      0.95,   # 布林上轨
    'volume_climax':        0.5,    # 量能高潮
    'smart_money_outflow':  5000,   # 主力流出
    'momentum_exhaustion':  0.01,   # 动量衰竭
    'turnover_spike':       1.0,    # 换手飙升
}

# ============================================================
# FACTORS - Short (bidirectional channel)
# ============================================================
# High value = stock should be SHORTED/sold (independent from BUY)
SHORT_FACTORS = {
    'rev_1':           1.0,    # yesterday gain -> reversal short
    'rev_3':           0.8,    # 3-day gain -> reversal short
    'volume_shock':    0.6,    # volume spike -> exhaustion short
    'volatility_60':   0.5,    # high vol -> risk short
    'decline_fade':    0.7,    # washout (high = not declining = sell)
}


# ============================================================
# FACTORS - T-trading (4 factors)
# ============================================================
# Format: {name: threshold}
T_FACTORS = {
    'intraday_range':         0.03,   # 日内振幅 >3%
    'gap_reversal':           0.3,    # 跳空反转 >30%
    'close_position_extreme': 0.15,   # 收盘极端 >15%
    'volume_reversal':        0.3,    # 量价反转 >30%
}

# ============================================================
# FACTORS - Macro Commodities (28 factors)
# ============================================================
# 大宗商品宏观因子: 能源/金属/航运/中国商品指数
# 数据源: AKShare (免费)
# 集成方式: 类似 global_alpha.py，按 trade_date 合并
MACRO_COMMODITY_FACTORS = {
    # 价格动量 (energy) - WTI油价上涨=A股利空 (IC=-0.10)
    'wti_mom_20':       {'direction': 'short', 'weight': 1.0, 'category': 'macro_energy'},
    # 天然气波动率=正向信号 (IC=+0.06)
    'natgas_vol_20':    {'direction': 'long',  'weight': 0.7, 'category': 'macro_energy'},
    # 铜=经济晴雨表，上涨=利好 (IC=+0.06)
    'copper_mom_5':     {'direction': 'long',  'weight': 0.8, 'category': 'macro_metals'},
    'copper_mom_20':    {'direction': 'long',  'weight': 0.7, 'category': 'macro_metals'},
    # EIA 库存意外 (库存增加=油价看空)
    'eia_surprise':     {'direction': 'short', 'weight': 0.5, 'category': 'macro_energy'},
    # BDI 航运 (IC=-0.02, 弱负)
    'bdi_mom_20':       {'direction': 'short', 'weight': 0.4, 'category': 'macro_shipping'},
    # 中国能源指数 (IC=-0.03, 能源成本上升=利空)
    'cn_energy_mom_20': {'direction': 'short', 'weight': 0.5, 'category': 'macro_cn'},
    # 金铜比 (避险指标, IC=-0.03)
    'gold_copper_ratio': {'direction': 'short', 'weight': 0.5, 'category': 'macro_cross'},
    # 波动率因子 (正向)
    'copper_vol_20':    {'direction': 'long',  'weight': 0.5, 'category': 'macro_metals'},
    'silver_vol_20':    {'direction': 'long',  'weight': 0.4, 'category': 'macro_metals'},
    'wti_vol_20':       {'direction': 'long',  'weight': 0.4, 'category': 'macro_energy'},
}

# ============================================================
# MACRO TIMING - Position Sizing Rules
# ============================================================
# Based on backtest analysis: macro signal is negative -> reduce position
# Optimal: reduce to 40-50% when macro is bearish
MACRO_TIMING = {
    'enabled': True,
    # Z-score thresholds for position sizing
    'thresholds': {
        'bearish': -0.5,    # macro_z < -0.5 -> defensive position
        'neutral': 0.0,     # macro_z between -0.5 and 0 -> reduced
        'bullish': 0.5,     # macro_z > 0.5 -> full position
    },
    # Position ratios at each threshold
    'positions': {
        'defensive': 0.40,  # 40% position when bearish
        'reduced': 0.70,    # 70% position when neutral
        'full': 1.00,       # 100% position when bullish
    },
    # How much weight macro timing has in final decision (0-1)
    # 0 = ignore macro, 1 = fully follow macro
    'decision_weight': 0.20,  # 20% weight (conservative)
}

# ============================================================
# RISK MANAGEMENT
# ============================================================
STOP_LOSS = -0.05        # 止损线: -5%
TAKE_PROFIT = 0.15       # 止盈线: +15%
TAKE_PROFIT_SELL = 0.5   # 止盈卖出比例: 50%

# Regime-aware 止损: 震荡/高波动市场放宽止损, 减少假突破
STOP_LOSS_BY_REGIME = {
    "bull":     -0.05,   # 牛市: -5%
    "sideways": -0.07,   # 震荡: -7% (给波动留空间)
    "high_vol": -0.08,   # 高波动: -8%
    "bear":      0.00,   # 熊市: 不持仓
}   # 止盈卖出比例: 50%

# ============================================================
# PORTFOLIO DRAWDOWN CIRCUIT BREAKER
# ============================================================
MAX_PORTFOLIO_DRAWDOWN = 0.15       # total drawdown 15% -> reduce to 50%
MAX_PORTFOLIO_DRAWDOWN_HALT = 0.25  # total drawdown 25% -> clear all, go cash
PORTFOLIO_REDUCE_RATIO = 0.5        # reduce to 50% when triggered

# ============================================================
# TRANSACTION COSTS (realistic simulation)
# ============================================================
COMMISSION_RATE = 0.00025    # 0.025% per side (broker commission)
STAMP_TAX_RATE = 0.001       # 0.1% sell-only (A-share stamp tax)
SLIPPAGE_RATE = 0.001        # 0.1% estimated slippage per trade
TOTAL_COST_PER_TRADE = COMMISSION_RATE * 2 + STAMP_TAX_RATE + SLIPPAGE_RATE  # round-trip

T_THRESHOLD = 0.02       # 做T阈值: ±2%
T_SHARES = 100           # 做T股数

# ============================================================
# REGIME RULES
# ============================================================
REGIME_RULES = {
    "bull":     {"position": 1.0,  "stop_loss": -0.05, "action": "正常选股做多", "cn": "牛市"},
    "sideways": {"position": 0.7,  "stop_loss": -0.07, "action": "选股做多, 控制仓位", "cn": "震荡"},
    "high_vol": {"position": 0.0,  "stop_loss": -0.08, "action": "空仓, 全部持有现金", "cn": "高波动"},
    "bear":     {"position": 0.0,  "stop_loss":  0.00, "action": "空仓, 全部持有现金", "cn": "熊市"},
}

# ============================================================
# DATA SOURCES
# ============================================================
# TDX Servers (通达信)
TDX_SERVERS = [
    ('180.153.18.170', 7709),
    ('180.153.18.171', 7709),
    ('202.108.253.130', 7709),
    ('60.191.117.167', 7709),
    ('218.108.47.69', 7709),
]

# Data window
DATA_WINDOW = 120  # 120天数据

# ============================================================
# STOCK NAMES (动态解析)
# ============================================================
# The old hardcoded STOCK_NAMES dict has been replaced by
# utils.name_resolver which uses: local API → akshare → disk cache.
# Backward-compatible STOCK_NAMES is an empty dict; callers should
# use get_name() instead.

STOCK_NAMES: dict[str, str] = {}

def get_name(code: str) -> str:
    """获取股票名称 — delegates to resolver with multi-source fallback."""
    from utils.name_resolver import get_stock_name
    return get_stock_name(code)

# ============================================================
# SCHEDULED TASKS
# ============================================================
SCHEDULE = {
    'morning_run': '09:25',    # 早盘分析
    'market_scan': '09:30',    # 开盘扫描
    'midday_check': '11:25',   # 午盘检查
    'afternoon_scan': '13:30', # 下午扫描
    'daily_plan': '15:05',     # 收盘计划
}



def vol_adjusted_size(base_size, stock_vol, target_vol=TARGET_VOLATILITY):
    """Adjust position size based on stock volatility.
    High vol -> smaller position, Low vol -> larger position.
    Capped at 2x base_size to prevent over-concentration."""
    if stock_vol <= 0:
        return base_size
    ratio = target_vol / stock_vol
    return min(base_size * ratio, base_size * 2.0)

# ============================================================
# MARKET MICROSTATE ADJUSTMENT
# ============================================================
# Dynamic factor weight adjustment based on market microstructure.
# When market is in momentum mode, reduce reversal factor weights.
# When market is in reversal mode, boost reversal factor weights.
REGIME_FACTOR_ADJUST = {
    "momentum_regime": {
        "boost": ["intraday_mom", "overnight_ret", "close_position", "momentum_20"],
        "reduce": ["rev_1", "rev_3", "volume_shock"],
        "boost_ratio": 1.5,
        "reduce_ratio": 0.3,
        "disable_short": True,
    },
    "reversal_regime": {
        "boost": ["rev_1", "rev_3", "volume_shock", "volatility_60"],
        "reduce": ["intraday_mom", "overnight_ret", "close_position"],
        "boost_ratio": 1.5,
        "reduce_ratio": 0.5,
        "disable_short": False,
    },
    "neutral": {
        "boost": [],
        "reduce": [],
        "boost_ratio": 1.0,
        "reduce_ratio": 1.0,
        "disable_short": False,
    },
}

# ============================================================
# BOARD DETECTION & LIMIT-UP THRESHOLDS
# ============================================================
def get_board(code):
    """Detect A-share board from code. Returns (board_name, limit_pct)."""
    code = str(code).split('.')[0].replace(' ', '')
    if code.startswith(('688', '689')):
        return ('STAR', 0.20)       # 科创板 20%
    if code.startswith(('300', '301')):
        return ('ChiNext', 0.20)    # 创业板 20%
    if code.startswith(('000', '001', '002', '003', '600', '601', '603')):
        return ('Main', 0.10)       # 主板 10%
    return ('Unknown', 0.10)

def is_limit_up(code, return_pct):
    """Check if a return percentage represents a limit-up for this stock's board."""
    _, limit = get_board(code)
    return return_pct >= limit * 0.98  # 98% of limit (allow 2% tolerance)

def is_near_limit(code, return_pct):
    """Check if stock is near limit-up but NOT sealed (danger zone).
    Near limit = between 70%-98% of limit range.
    Example: main board 7%-9.8%, ChiNext 14%-19.6%"""
    _, limit = get_board(code)
    return limit * 0.70 <= return_pct < limit * 0.98

def has_main_force_turnover(vol_ratio, turnover_ratio):
    """Check if there's evidence of main force turnover.
    vol_ratio: today's volume / 20-day average volume
    turnover_ratio: today's turnover rate / 20-day average turnover rate
    Returns True if volume > 2x AND turnover > 1.5x (new force entering)."""
    return vol_ratio >= 2.0 and turnover_ratio >= 1.5

# ============================================================
# NEWS SENTIMENT - Blacklist keywords
# ============================================================
BLACKLIST_KEYWORDS = [
    "减持", "质押", "违规", "立案", "退市", "风险警示",
    "被ST", "暂停上市", "终止上市", "立案调查",
    "行政处罚", "公开谴责", "通报批评",
]
BLACKLIST_DAYS = 30

SENTIMENT_POSITIVE = [
    "预增", "增长", "净利润增长", "中标", "签约", "合作",
    "回购", "增持", "超预期", "分红", "送转",
]
SENTIMENT_NEGATIVE = [
    "预减", "亏损", "净利润下降", "减持", "质押", "处罚",
    "退市", "被ST", "立案", "违规",
]

# ============================================================
# REAL-TIME ANALYSIS
# ============================================================
ANALYSIS_CACHE_DIR = PROJECT_ROOT / "data" / "analysis"
ANALYSIS_CACHE_FILE = ANALYSIS_CACHE_DIR / "realtime_result.json"
ANALYSIS_CACHE_TTL = 60  # seconds
ANALYSIS_IC_LOOKBACK = 20  # days for rolling IC
ANALYSIS_TREND_LOOKBACK = 20  # days for trend detection
