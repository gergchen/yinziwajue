# -*- coding: utf-8 -*-
"""
dual_session.py — 双时段自适应交易逻辑
====================================================
根据Regime自动选择早上开盘或收盘前执行交易

早盘09:30 + 尾盘14:50 双时段执行
Regime只影响仓位比例，不影响是否执行
"""
import json
from pathlib import Path
from datetime import datetime
import sys
sys.path.insert(0, str(Path(__file__).parent))
from config import REGIME_RULES

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
TRADE_STATE_FILE = PROJECT_ROOT / "data" / "trade_state.json"


# ============================================================
# 核心逻辑
# ============================================================

# Regime到执行时机的映射
# 早盘+尾盘都执行，regime只影响仓位
# Regime仓位配置 - 统一使用 config.py 的 REGIME_RULES
# 早盘+尾盘都执行，regime只影响仓位比例
# position_ratio 从 REGIME_RULES[regime]["position"] 获取


def should_execute_session(session: str, regime: str, morning_executed: bool = False) -> bool:
    """判断当前session是否应该执行交易
    早盘+尾盘都执行，不再二选一"""
    if session not in ("morning", "midday", "afternoon"):
        return False
    # All sessions execute; regime only affects position ratio
    return True


def get_session_position_ratio(regime: str) -> float:
    """获取当前regime的仓位系数"""
    rule = REGIME_RULES.get(regime, REGIME_RULES["sideways"])
    return rule["position"]


def save_trade_state(state: dict, path: str = None):
    """保存交易状态"""
    p = Path(path) if path else TRADE_STATE_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def load_trade_state(path: str = None) -> dict:
    """读取交易状态"""
    p = Path(path) if path else TRADE_STATE_FILE
    if p.exists():
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "morning_executed": False,
        "afternoon_executed": False,
        "regime": None,
        "session_used": None,
    }


def mark_executed(state: dict, session: str) -> dict:
    """标记某session已执行"""
    if session == "morning":
        state["morning_executed"] = True
    elif session == "afternoon":
        state["afternoon_executed"] = True
    state["session_used"] = session
    return state


def get_today_state() -> dict:
    """获取今日状态，如果日期不对则重置"""
    state = load_trade_state()
    today = datetime.now().strftime("%Y-%m-%d")
    if state.get("date") != today:
        state = {
            "date": today,
            "morning_executed": False,
            "afternoon_executed": False,
            "regime": None,
            "session_used": None,
        }
    return state
