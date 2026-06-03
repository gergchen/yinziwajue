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
# RISK MANAGEMENT
# ============================================================
STOP_LOSS = -0.05        # 止损线: -5%
TAKE_PROFIT = 0.15       # 止盈线: +15%
TAKE_PROFIT_SELL = 0.5   # 止盈卖出比例: 50%
T_THRESHOLD = 0.02       # 做T阈值: ±2%
T_SHARES = 100           # 做T股数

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
# STOCK NAMES (常用股票)
# ============================================================
STOCK_NAMES = {
    '000001': '平安银行', '000002': '万科A', '000063': '中兴通讯',
    '000333': '美的集团', '000651': '格力电器', '000858': '五粮液',
    '002230': '科大讯飞', '002415': '海康威视', '002594': '比亚迪',
    '300059': '东方财富', '300124': '汇川技术', '300750': '宁德时代',
    '600000': '浦发银行', '600009': '上海机场', '600016': '民生银行',
    '600030': '中信证券', '600036': '招商银行', '600048': '保利发展',
    '600276': '恒瑞医药', '600309': '万华化学', '600519': '贵州茅台',
    '600585': '海螺水泥', '600887': '伊利股份', '601012': '隆基绿能',
    '601166': '兴业银行', '601318': '中国平安', '601398': '工商银行',
    '601888': '中国中免', '603259': '药明康德',    '000967': '盈峰环境', '002361': '神剑股份', '002865': '钧达股份',
    '300351': '永贵电器', '300571': '平治信息', '300632': '光莆股份',
    '300849': '锦盛新材', '301236': '软通动力', '301329': '信音电子',
    '301439': '泓淋电力', '600343': '航天动力', '603220': '中贝通信',
    '603019': '中科曙光',
}

def get_name(code):
    """获取股票名称"""
    return STOCK_NAMES.get(code, code)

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
