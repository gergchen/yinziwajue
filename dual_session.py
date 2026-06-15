"""
dual_session.py - 双会话交易模块
"""
from datetime import datetime
from config import SCHEDULE

# Regime规则配置
REGIME_RULES = {
    "bull": {
        "morning": {"execute": True, "position_ratio": 1.0},
        "afternoon": {"execute": True, "position_ratio": 0.8}
    },
    "sideways": {
        "morning": {"execute": True, "position_ratio": 0.7},
        "afternoon": {"execute": True, "position_ratio": 0.5}
    },
    "bear": {
        "morning": {"execute": False, "position_ratio": 0.3},
        "afternoon": {"execute": False, "position_ratio": 0.2}
    },
}

def should_execute_session(session, regime, morning_executed=False):
    """判断是否应该执行交易"""
    rules = REGIME_RULES.get(regime, REGIME_RULES["sideways"])
    session_rules = rules.get(session, {})
    
    # 如果是下午盘且早上已执行，检查是否允许下午执行
    if session == "afternoon" and morning_executed:
        return session_rules.get("execute", True)
    
    return session_rules.get("execute", False)

def get_session_position_ratio(regime):
    """获取会话仓位比例"""
    rules = REGIME_RULES.get(regime, REGIME_RULES["sideways"])
    morning_rules = rules.get("morning", {})
    return morning_rules.get("position_ratio", 0.5)

def save_trade_state(state, file_path):
    """保存交易状态"""
    import json
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

def load_trade_state(file_path):
    """加载交易状态"""
    import json
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}

def mark_executed(state, session):
    """标记交易已执行"""
    if session == "morning":
        state["morning_executed"] = True
    elif session == "afternoon":
        state["afternoon_executed"] = True
    
    return state
