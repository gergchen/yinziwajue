"""data/loader.py — Unified data loading layer with error boundary and caching."""

import json
import pandas as pd
import streamlit as st
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any
import re

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
REPORTS_DIR = PROJECT_ROOT / "reports"
DATA_DIR = PROJECT_ROOT / "data"

# ── Chinese name mappings ──────────────────────────────────────
FACTOR_CN = {
    "ATR_20": "20日ATR", "amihud_5": "5日非流动性", "amount_change": "成交额变化",
    "atr_stop": "ATR止损", "bollinger_pos": "布林带位置", "bollinger_upper": "布林上轨",
    "close_position": "收盘位置", "close_position_extreme": "收盘极端",
    "decline_fade": "下跌衰竭", "dist_52w_high": "距52周高点",
    "down_efficiency": "下跌效率", "downside_deviation": "下行偏差",
    "efficiency_ratio": "效率系数", "gap_reversal": "跳空反转",
    "high_low_ratio": "高低比", "intraday_mom": "日内动量",
    "intraday_range": "日内振幅", "ma_gap_5_20": "5-20均线差",
    "ma_gap_20_60": "20-60均线差", "max_recovery_speed": "最大恢复速度",
    "mean_reversion_20": "20日均值回归", "momentum_20": "20日动量",
    "momentum_60": "60日动量", "momentum_120": "120日动量",
    "momentum_acceleration": "动量加速", "momentum_exhaustion": "动量衰竭",
    "momentum_quality": "动量质量", "obv_trend": "OBV趋势",
    "overnight_ret": "隔夜收益", "price_above_ma60": "价格超MA60",
    "range_compress": "振幅压缩", "relative_strength_60": "60日相对强度",
    "return_consistency": "收益一致性", "return_skew_20": "20日收益偏度",
    "rev_1": "1日反转", "rev_3": "3日反转", "rev_5": "5日反转",
    "rolling_sharpe_60": "60日滚动夏普", "rsi_14": "14日RSI",
    "rsi_6": "6日RSI", "rsi_overbought": "RSI超买",
    "smart_money_flow": "主力资金流", "smart_money_outflow": "主力流出",
    "trend_strength": "趋势强度", "turnover_rate": "换手率",
    "turnover_spike": "换手飙升", "up_efficiency": "上涨效率",
    "volatility_20": "20日波动率", "volatility_60": "60日波动率",
    "volume_climax": "量能高潮", "volume_confirmed_mom": "量价确认动量",
    "volume_price_corr": "量价相关性", "volume_ratio": "量比",
    "volume_reversal": "量价反转", "volume_shock": "成交量冲击",
    "volume_trend": "成交量趋势", "volume_weighted_mom": "量加权动量",
    "washout_composite": "洗盘综合",
}

TASK_CN = {
    "StockMorningPipeline": "09:20 早盘流水线",
    "StockTradeMorning": "09:30 早盘交易",
    "StockSignalMidday": "11:35 午间信号",
    "StockTradeMidday": "11:45 午间交易",
    "StockSignalLate": "14:30 尾盘信号",
    "StockTradeLate": "14:50 尾盘交易",
    "StockAfterClose": "15:05 收盘后处理",
    "StockNewsUpdate": "15:05 新闻更新",
    "StockRebuildCache": "15:10 因子重建",
    "StockFactorScan": "15:18 因子扫描",
    "StockDailyReview": "15:35 日终复盘",
    "StockFactorAttribution": "15:40 因子归因",
    "StockHealthCheck": "00:22 健康检查",
    "StockReviewPush": "15:40 复盘推送",
    "StockStrategyPush": "08:50 策略推送",
    "StockWeeklyVerify": "周一09:00 周验证",
    "StockSignalMorning": "09:25 早盘信号(禁用)",
    "StockDataUpdate": "15:05 数据更新(禁用)",
    "StockStopLoss_0930": "09:30 止损监控",
    "StockStopLoss_1000": "10:00 止损监控",
    "StockStopLoss_1030": "10:30 止损监控",
    "StockStopLoss_1100": "11:00 止损监控",
    "StockStopLoss_1130": "11:30 止损监控",
    "StockStopLoss_1300": "13:00 止损监控",
    "StockStopLoss_1330": "13:30 止损监控",
    "StockStopLoss_1400": "14:00 止损监控",
    "StockStopLoss_1430": "14:30 止损监控",
    "StockStopLoss_1500": "15:00 止损监控",
}

FILE_CN = {
    "data/raw/daily.parquet": "日线行情", "data/cache/daily_full_factors.parquet": "因子缓存",
    "data/announcements.parquet": "公告数据", "data/block_trades.parquet": "大宗交易",
    "data/raw/news_cctv.parquet": "CCTV新闻",
}

TEST_CN = {
    "test_factors.py": "因子计算", "test_news_factors.py": "新闻因子",
    "test_daily_review.py": "日终复盘", "test_dual_session.py": "双时段交易",
    "test_dynamic_weights.py": "动态权重", "test_feishu_bot.py": "飞书机器人",
    "test_p0_integration.py": "P0集成", "test_p1_p2_p3.py": "P1/P2/P3",
    "test_robust_optimization.py": "鲁棒优化", "test_buy.py": "买入逻辑",
    "test_ths_32.py": "同花顺接口",
}


def cn_factor(name: str) -> str:
    return FACTOR_CN.get(name, name)


def cn_task(name: str) -> str:
    """Return Chinese task name, or a cleaned CamelCase→words fallback."""
    if name in TASK_CN:
        return TASK_CN[name]
    # CamelCase → separate words, e.g. "StockFactorScan" → "Stock Factor Scan"
    cleaned = re.sub(r'_+', ' ', name)
    cleaned = re.sub(r'([a-z])([A-Z])', r'\1 \2', cleaned)
    cleaned = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1 \2', cleaned)
    return cleaned.strip()


def cn_file(name: str) -> str:
    return FILE_CN.get(name, name)


def cn_test(name: str) -> str:
    return TEST_CN.get(name, name)


# ── Data Loaders ───────────────────────────────────────────────

@st.cache_data(ttl=60)
def load_factor_scan() -> Optional[Dict]:
    """Load factor scan results."""
    f = REPORTS_DIR / "factor_scan_result.json"
    if not f.exists():
        return None
    try:
        with open(f, encoding="utf-8") as fp:
            return json.load(fp)
    except Exception:
        return None


@st.cache_data(ttl=30)
def load_signal() -> Optional[Dict]:
    """Load latest signal."""
    f = REPORTS_DIR / "latest_signal.json"
    if not f.exists():
        return None
    try:
        with open(f, encoding="utf-8") as fp:
            return json.load(fp)
    except Exception:
        return None


@st.cache_data(ttl=30)
def load_trade_log() -> List[Dict]:
    """Load trade log (JSONL)."""
    f = REPORTS_DIR / "trade_log.jsonl"
    if not f.exists():
        return []
    rows = []
    try:
        with open(f, encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
    except Exception:
        pass
    return rows


@st.cache_data(ttl=30)
def load_paper_trades() -> List[Dict]:
    """Load paper trades (JSONL)."""
    f = REPORTS_DIR / "paper_trades.jsonl"
    if not f.exists():
        return []
    rows = []
    try:
        with open(f, encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
    except Exception:
        pass
    return rows


@st.cache_data(ttl=60)
def load_review(date_str: Optional[str] = None) -> Optional[Dict]:
    """Load daily review JSON."""
    if date_str is None:
        date_str = datetime.now().strftime("%Y%m%d")
    f = REPORTS_DIR / f"review_{date_str}.json"
    if not f.exists():
        return None
    try:
        with open(f, encoding="utf-8") as fp:
            return json.load(fp)
    except Exception:
        return None


@st.cache_data(ttl=60)
def load_factor_attribution(date_str: Optional[str] = None) -> Optional[Dict]:
    """Load factor attribution JSON.

    Falls back to the most recent available file if today's doesn't exist.
    """
    if date_str is None:
        date_str = datetime.now().strftime("%Y%m%d")
    f = REPORTS_DIR / f"factor_attribution_{date_str}.json"
    if not f.exists():
        attribution_files = sorted(
            REPORTS_DIR.glob("factor_attribution_*.json"),
            key=lambda p: p.stem,
            reverse=True,
        )
        if not attribution_files:
            return None
        f = attribution_files[0]
    try:
        with open(f, encoding="utf-8") as fp:
            data = json.load(fp)
            if not data:
                return None
            return data
    except Exception:
        return None


def get_latest_attribution_date() -> Optional[str]:
    """Return the date string (YYYYMMDD) of the most recent attribution file."""
    attribution_files = sorted(
        REPORTS_DIR.glob("factor_attribution_*.json"),
        key=lambda p: p.stem,
        reverse=True,
    )
    if attribution_files:
        stem = attribution_files[0].stem
        return stem.replace("factor_attribution_", "")
    return None


@st.cache_data(ttl=30)
def load_account() -> Optional[Dict]:
    """Load paper account with real-time prices."""
    f = PROJECT_ROOT / "paper_account.json"
    if not f.exists():
        return None
    try:
        with open(f, encoding="utf-8") as fp:
            acct = json.load(fp)
    except Exception:
        return None

    raw = acct.get("positions", {})
    codes = list(raw.keys())
    prices = {}

    if codes:
        try:
            import urllib.request
            tc = []
            for c in codes:
                p = "sh" if c.startswith(("6", "5")) else "sz"
                tc.append(f"{p}{c}")
            url = f"http://qt.gtimg.cn/q={','.join(tc)}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = resp.read().decode("gbk")
            for line in data.strip().split(";"):
                if "~" not in line:
                    continue
                parts = line.split("~")
                if len(parts) >= 40:
                    c, name = parts[2], parts[1]
                    p_val = float(parts[3]) if parts[3] else 0
                    if c and p_val > 0:
                        prices[c] = p_val
                        if c in raw and (not raw[c].get("name") or raw[c]["name"] == c):
                            raw[c]["name"] = name
        except Exception:
            pass

    positions = []
    total_mv, total_cost, total_pnl = 0, 0, 0
    for code, pos in raw.items():
        qty = pos.get("qty", 0)
        cost = pos.get("cost_price", 0)
        cur = prices.get(code, cost)
        mv = qty * cur
        cv = qty * cost
        pnl = mv - cv
        pnl_pct = (pnl / cv * 100) if cv > 0 else 0
        total_mv += mv
        total_cost += cv
        total_pnl += pnl
        positions.append({
            "code": code, "name": pos.get("name", code),
            "qty": qty, "cost": cost, "current_price": round(cur, 2),
            "market_value": round(mv, 2), "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 2), "buy_date": pos.get("buy_date", ""),
        })

    cash = acct.get("cash", 0)
    realized = sum(t.get("pnl", 0) for t in acct.get("trades", []) if t.get("action") == "SELL")
    acct["positions"] = positions
    acct["total_value"] = round(total_mv + cash, 2)
    acct["total_market_value"] = round(total_mv, 2)
    acct["realized_pnl"] = round(realized, 2)
    acct["unrealized_pnl"] = round(total_pnl, 2)
    acct["total_pnl"] = round(realized + total_pnl, 2)
    acct["total_pnl_pct"] = round((realized + total_pnl) / (total_cost + abs(realized) + 1) * 100, 2)
    acct["position_count"] = len(positions)
    return acct


@st.cache_data(ttl=120)
def load_data_freshness() -> List[Dict]:
    """Check data file freshness."""
    now = datetime.now()
    files = [
        ("data/raw/daily.parquet", "日线行情"),
        ("data/cache/daily_full_factors.parquet", "因子缓存"),
        ("data/announcements.parquet", "公告数据"),
        ("data/block_trades.parquet", "大宗交易"),
        ("data/raw/news_cctv.parquet", "CCTV新闻"),
    ]
    results = []
    for path, desc in files:
        p = PROJECT_ROOT / path
        if not p.exists():
            results.append({"file": path, "desc": desc, "status": "missing", "age_hours": None, "size_mb": 0})
            continue
        mtime = datetime.fromtimestamp(p.stat().st_mtime)
        age_hours = (now - mtime).total_seconds() / 3600
        size_mb = round(p.stat().st_size / 1024 / 1024, 1)
        status = "fresh" if age_hours < 24 else "stale"
        results.append({
            "file": path, "desc": desc, "status": status,
            "age_hours": round(age_hours, 1), "size_mb": size_mb,
            "latest": mtime.strftime("%m-%d %H:%M"),
        })
    return results


@st.cache_data(ttl=120)
def load_task_status() -> Dict:
    """Get Windows scheduled tasks for the trading system."""
    import subprocess
    tasks = []
    task_names = list(TASK_CN.keys())
    try:
        r = subprocess.run(
            ["schtasks", "/query", "/fo", "csv", "/nh"],
            capture_output=True, timeout=10,
        )
        # schtasks on Chinese Windows outputs in GBK/cp936, not UTF-8
        raw_bytes = r.stdout
        try:
            stdout_text = raw_bytes.decode("gbk")
        except (UnicodeDecodeError, LookupError):
            stdout_text = raw_bytes.decode("utf-8", errors="replace")
        for line in stdout_text.strip().split("\n"):
            parts = line.replace('"', '').split(",")
            if len(parts) >= 3:
                name = parts[0].strip().lstrip("\\")
                if name in task_names:
                    raw_status = parts[2].strip()
                    # Map Chinese/English status to standard values
                    if "Ready" in raw_status or "\u5c31\u7eea" in raw_status:
                        status = "Ready"
                    elif "Running" in raw_status or "\u6b63\u5728\u8fd0\u884c" in raw_status:
                        status = "Running"
                    elif "Disabled" in raw_status or "\u5df2\u7981\u7528" in raw_status:
                        status = "Disabled"
                    elif "Error" in raw_status:
                        status = "Error"
                    else:
                        status = raw_status
                    tasks.append({"name": name, "status": status})
    except Exception:
        pass
    # Add missing tasks
    found = {t["name"] for t in tasks}
    for name in task_names:
        if name not in found:
            tasks.append({"name": name, "status": "Not Found"})
    # Get last_run times via PowerShell Get-ScheduledTaskInfo
    last_runs = {}
    try:
        import json as _json
        ps_names_json = _json.dumps(task_names)
        ps_script = (
            "$tasks = '" + ps_names_json + "' | ConvertFrom-Json; "
            "foreach ($t in $tasks) { "
            "try { $i = Get-ScheduledTaskInfo -TaskName $t -EA 1; "
            "Write-Output ($t + '|' + $i.LastRunTime) } "
            "catch { Write-Output ($t + '|N/A') } }"
        )
        r2 = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            capture_output=True, text=True, timeout=30,
            encoding="utf-8", errors="replace",
        )
        for line in r2.stdout.strip().split("\n"):
            if "|" in line:
                p2 = line.strip().split("|", 1)
                last_runs[p2[0].strip()] = p2[1].strip()
    except Exception:
        pass
    for t in tasks:
        raw = last_runs.get(t["name"], "")
        t["last_run"] = raw.encode("utf-8", errors="replace").decode("utf-8") if raw else ""
    return {"tasks": tasks}
def load_test_results() -> Dict:
    """Run unit tests and return structured results."""
    import subprocess
    test_files = sorted((PROJECT_ROOT / "tests").glob("test_*.py"))
    results = []
    total_pass, total_fail = 0, 0

    for tf in test_files:
        try:
            r = subprocess.run(
                ["python", str(tf)],
                capture_output=True, text=True,
                cwd=str(PROJECT_ROOT), timeout=30,
                encoding="utf-8", errors="replace",
            )
            passed = r.stdout.count("PASS:")
            failed = r.stdout.count("FAIL:")
            total = passed + failed
            results.append({
                "file": tf.name, "passed": passed, "failed": failed,
                "total": total, "status": "PASS" if failed == 0 else "FAIL",
            })
            total_pass += passed
            total_fail += failed
        except Exception as e:
            results.append({
                "file": tf.name, "passed": 0, "failed": 1,
                "total": 1, "status": "ERROR",
            })
            total_fail += 1

    return {
        "total_pass": total_pass, "total_fail": total_fail,
        "total": total_pass + total_fail,
        "status": "PASS" if total_fail == 0 else "FAIL",
        "files": results,
        "updated": datetime.now().strftime("%H:%M:%S"),
    }


def get_ic_color(ic_value: float) -> str:
    """Return color class based on IC value."""
    if ic_value > 0.02:
        return "strong"
    elif ic_value > 0:
        return "weak"
    return "neg"



def change_task_time(task_name: str, new_time: str) -> dict:
    """Change a scheduled task's run time.
    
    Args:
        task_name: Windows task name (e.g. 'StockFactorScan')
        new_time: New time in HH:MM format (e.g. '15:30')
    
    Returns:
        dict with 'success' bool and 'message' str
    """
    import subprocess
    try:
        # Get current task info
        r = subprocess.run(
            ["schtasks", "/query", "/tn", task_name, "/fo", "list", "/v"],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        if r.returncode != 0:
            return {"success": False, "message": f"Task {task_name} not found"}
        
        # Parse current schedule type
        output = r.stdout
        if "Disabled" in output:
            return {"success": False, "message": f"Task {task_name} is disabled, enable it first"}
        
        # Build time string for today
        from datetime import datetime
        today = datetime.now().strftime("%Y/%m/%d")
        time_str = f"{today} {new_time}:00"
        
        # Use XML export/import for precise control
        xml_path = Path(r"D:\claude\yinziwajue\logs") / f"{task_name}.xml"
        
        # Export current task
        r1 = subprocess.run(
            ["schtasks", "/query", "/tn", task_name, "/xml"],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        if r1.returncode != 0:
            return {"success": False, "message": "Failed to export task XML"}
        
        xml_content = r1.stdout
        
        # Modify the time in XML
        import re
        # Pattern: <Start>YYYY-MM-DDTHH:MM:SS</Start>
        xml_content = re.sub(
            r"<Start>[^<]+</Start>",
            f"<Start>{today.replace('/', '-')[:10]}T{new_time}:00</Start>",
            xml_content
        )
        
        # Write modified XML
        with open(xml_path, "w", encoding="utf-8") as f:
            f.write(xml_content)
        
        # Import modified task
        r2 = subprocess.run(
            ["schtasks", "/create", "/tn", task_name, "/xml", str(xml_path), "/f"],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        
        # Clean up
        xml_path.unlink(missing_ok=True)
        
        if r2.returncode == 0:
            return {"success": True, "message": f"Task {task_name} time changed to {new_time}"}
        else:
            return {"success": False, "message": f"Failed to update: {r2.stderr[:200]}"}
    except Exception as e:
        return {"success": False, "message": str(e)}


def toggle_task(task_name: str, enable: bool = True) -> dict:
    """Enable or disable a scheduled task."""
    import subprocess
    try:
        action = "/enable" if enable else "/disable"
        r = subprocess.run(
            ["schtasks", "/change", "/tn", task_name, action],
            capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        if r.returncode == 0:
            state = "enabled" if enable else "disabled"
            return {"success": True, "message": f"Task {task_name} {state}"}
        else:
            return {"success": False, "message": f"Failed: {r.stderr[:200]}"}
    except Exception as e:
        return {"success": False, "message": str(e)}

def get_pnl_color(value: float) -> str:
    """Return color for PnL values (A-stock: red=gain, green=loss)."""
    if value > 0:
        return "#dc2626"
    elif value < 0:
        return "#16a34a"
    return "#a8a29e"


