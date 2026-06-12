#!/usr/bin/env python3
"""
feishu_bot.py - Feishu Two-Way Chat Bot v2
============================================
WebSocket mode, tool dispatch + LLM fallback, dedup, concurrency guard.

Usage:
    python feishu_bot.py
"""
import json
import sys
import re
import logging
import threading
import subprocess
import urllib.request
from pathlib import Path
from datetime import datetime, timedelta
from collections import OrderedDict

import lark_oapi as lark
from lark_oapi.api.im.v1 import *

PROJECT_ROOT = Path(__file__).parent
CONFIG_FILE = PROJECT_ROOT / "monitor_config.json"
ALERT_COOLDOWN_FILE = PROJECT_ROOT / "data" / "feishu_msg_dedup.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(PROJECT_ROOT / "logs" / "feishu_bot.log", encoding="utf-8"),
    ],
)
logger = logging.getLogger("feishu_bot")

# ============================================================
# Config
# ============================================================
def load_config():
    if CONFIG_FILE.exists():
        with open(CONFIG_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}

CFG = load_config()
APP_ID = CFG.get("feishu_app_id", "")
APP_SECRET = CFG.get("feishu_app_secret", "")
MIMO_API_URL = "http://127.0.0.1:8788/v1/chat/completions"
MIMO_API_KEY = "sk-fe8d36854eb8400284ca3b55e92ce90a"

# ============================================================
# Dedup & Concurrency
# ============================================================
_seen_msgs = OrderedDict()  # message_id -> timestamp
_seen_lock = threading.Lock()
_processing_lock = threading.Lock()
DEDUP_WINDOW_SEC = 30

def is_duplicate(message_id):
    """Check if message was already processed recently."""
    with _seen_lock:
        now = datetime.now()
        # Cleanup old entries
        cutoff = now - timedelta(seconds=DEDUP_WINDOW_SEC)
        while _seen_msgs:
            oldest_key = next(iter(_seen_msgs))
            if _seen_msgs[oldest_key] < cutoff:
                del _seen_msgs[oldest_key]
            else:
                break
        # Check
        if message_id in _seen_msgs:
            return True
        _seen_msgs[message_id] = now
        return False

# ============================================================
# Feishu API
# ============================================================
_token_cache = {"token": None, "expires": datetime.min}

def get_tenant_token():
    """Get tenant access token with caching."""
    if _token_cache["token"] and datetime.now() < _token_cache["expires"]:
        return _token_cache["token"]
    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    payload = json.dumps({"app_id": APP_ID, "app_secret": APP_SECRET}).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read())
    if data.get("code") != 0:
        raise Exception("Token error: %s" % data)
    _token_cache["token"] = data["tenant_access_token"]
    _token_cache["expires"] = datetime.now() + timedelta(seconds=data.get("expire", 7000))
    return _token_cache["token"]


def _safe_text(text):
    """Remove Unicode surrogates that break JSON/UTF-8 encoding."""
    if isinstance(text, str):
        try:
            text.encode("utf-8")
            return text
        except UnicodeEncodeError:
            return text.encode("utf-8", errors="replace").decode("utf-8")
    return text


def reply_message(message_id, text):
    """Reply to a Feishu message. Truncate if too long."""
    if len(text) > 2000:
        text = text[:1900] + "\n...(reply truncated)"
    token = get_tenant_token()
    url = "https://open.feishu.cn/open-apis/im/v1/messages/%s/reply" % message_id
    payload = json.dumps({
        "msg_type": "text",
        "content": json.dumps({"text": _safe_text(text)}),
    }).encode()
    req = urllib.request.Request(url, data=payload, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer %s" % token,
    })
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
        if result.get("code") != 0:
            logger.error("Reply failed: %s", result)
        return result
    except Exception as e:
        logger.error("Reply exception: %s", e)
        return None

# ============================================================
# Tools
# ============================================================
def tool_get_price(code):
    code = code.strip().replace(" ", "")
    try:
        payload = json.dumps({"symbol": code}).encode()
        req = urllib.request.Request(
            "http://localhost:8005/api/stock/realtime",
            data=payload, headers={"Content-Type": "application/json"}, method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            d = json.loads(resp.read())
        name = d.get("name", code)
        price = d.get("\u6700\u65b0\u4ef7", 0)
        change = d.get("\u6da8\u8dcc\u5e45", 0)
        amt = d.get("\u6210\u4ea4\u989d", 0)
        sign = "+" if float(change) >= 0 else ""
        return "%s %s\n\u73b0\u4ef7: %s  \u6da8\u8dcc: %s%s%%\n\u6210\u4ea4\u989d: %.2f\u4ebf" % (
            code, name, price, sign, change, float(amt)/1e8)
    except Exception as e:
        return "\u83b7\u53d6 %s \u884c\u60c5\u5931\u8d25: %s" % (code, e)


def tool_run_script(script_name):
    allowed = {
        "signal": "generate_signal.py",
        "ranking": "run_full_ranking.py",
        "health": "run_factor_health_check.py",
        "feedback": "daily_feedback_loop.py",
        "strategy": "run_daily_strategy.py",
        "update": "update_data.py",
        "backtest": "run_all.py",
    }
    key = script_name.strip().lower()
    if key not in allowed:
        return "\u672a\u77e5\u811a\u672c\u3002\u53ef\u7528: %s" % ", ".join(allowed.keys())
    script_path = PROJECT_ROOT / allowed[key]
    if not script_path.exists():
        return "\u811a\u672c\u4e0d\u5b58\u5728"
    try:
        result = subprocess.run(
            ["python", str(script_path)],
            capture_output=True, text=True, timeout=120,
            cwd=str(PROJECT_ROOT),
        )
        output = result.stdout[-600:] if len(result.stdout) > 600 else result.stdout
        if result.returncode != 0:
            err = result.stderr[-200:] if len(result.stderr) > 200 else result.stderr
            return "\u274c %s \u5931\u8d25:\n%s" % (allowed[key], err)
        return "\u2705 %s \u5b8c\u6210:\n%s" % (allowed[key], output)
    except subprocess.TimeoutExpired:
        return "\u23f0 %s \u8d85\u65f6(120s)" % allowed[key]
    except Exception as e:
        return "\u274c \u6267\u884c\u5f02\u5e38: %s" % e


def tool_read_report(report_name):
    report_map = {
        "signal": "reports/latest_signal.json",
        "health": "reports/factor_health_report.json",
        "ic": "reports/ic_history_report.json",
        "trade": "reports/trade_log.jsonl",
        "strategy": "strategy.json",
        "top10": "reports/today_top10_strategy.json",
    }
    key = report_name.strip().lower()
    if key not in report_map:
        return "\u672a\u77e5\u62a5\u544a\u3002\u53ef\u7528: %s" % ", ".join(report_map.keys())
    path = PROJECT_ROOT / report_map[key]
    if not path.exists():
        return "\u62a5\u544a\u4e0d\u5b58\u5728"
    try:
        with open(path, encoding="utf-8") as f:
            if str(path).endswith(".jsonl"):
                data = [json.loads(line) for line in f if line.strip()]
            else:
                data = json.load(f)
        if key == "signal":
            top = data.get("top_stocks", [])[:5]
            lines = ["[\u4fe1\u53f7] %s | \u72b6\u6001: %s" % (data.get("date","?"), data.get("regime_cn", data.get("regime","?")))]
            for s in top:
                lines.append("#%s %s %s  score=%.2f  \u00a5%.2f" % (
                    s.get("rank",""), s.get("name","") or s.get("ts_code",""),
                    s.get("ts_code",""), s.get("score",0), s.get("close",0)))
            return "\n".join(lines)
        elif key == "health":
            top = data.get("top5_healthy", [])[:3]
            lines = ["[\u5065\u5eb7] %s | \u603b\u8ba1: %s" % (data.get("date","?"), data.get("total_factors",0))]
            for f_ in top:
                lines.append("  %s: %.1f\u5206" % (f_.get("factor","?"), f_.get("score",0)))
            return "\n".join(lines)
        elif key == "ic":
            items = data[:5] if isinstance(data, list) else []
            lines = ["[IC] \u5386\u5386\u53f2 Top5"]
            for item in items:
                lines.append("  %s: IC=%.4f (%s)" % (item.get("factor","?"), item.get("ic_mean_20d",0), item.get("verdict","?")))
            return "\n".join(lines) if items else "IC \u6570\u636e\u4e3a\u7a7a"
        elif key == "trade":
            if isinstance(data, list):
                # JSONL: show last 5 trades compactly
                recent = data[-5:]
                lines = ["\u26a1 \u4ea4\u6613\u8bb0\u5f55 \u6700\u8fd1%d\u6761" % len(recent)]
                for t in recent:
                    name = t.get("name", t.get("code", "?"))
                    score = t.get("composite_score", 0)
                    rank = t.get("rank", "?")
                    regime = t.get("regime", "?")
                    lines.append("  #%s %s score=%.2f %s" % (rank, name, score, regime))
                return "\n".join(lines)
            return json.dumps(data, ensure_ascii=False)[:800]
        else:
            return json.dumps(data, ensure_ascii=False, indent=2)[:800]
    except Exception as e:
        return "\u8bfb\u53d6\u5931\u8d25: %s" % e


def dispatch_tool(user_text):
    """Match user intent to tool. Returns None if no match."""
    text = user_text.strip()

    # Price: "600367价格" "查600367" "600367" "600367多少钱"
    m = re.search(r"(\d{6})", text)
    if m and re.search(r"\u4ef7\u683c|\u884c\u60c5|\u591a\u5c11\u94b1|\u73b0\u4ef7|\u80a1\u4ef7|\u67e5|\u770b", text):
        return tool_get_price(m.group(1))
    if re.match(r"^\d{6}$", text):
        return tool_get_price(text)

    # Holdings (tool, not LLM)
    if re.search(r"\u6301\u4ed3|\u6301\u80a1|\u8d26\u6237|\u76c8\u4e8f|\u8d44\u4ea7|\u6b62\u635f", text):
        return _build_holdings_report()

    # Script commands
    for pat, key in [
        ("\u8dd1\u4fe1\u53f7|\u751f\u6210\u4fe1\u53f7", "signal"),
        ("\u56e0\u5b50\u6392\u540d|\u6392\u540d", "ranking"),
        ("\u56e0\u5b50\u5065\u5eb7|\u5065\u5eb7\u5ea6", "health"),
        ("\u53cd\u9988\u95ed\u73af|\u53cd\u9988", "feedback"),
        ("\u7b56\u7565\u751f\u6210|\u751f\u6210\u7b56\u7565", "strategy"),
        ("\u66f4\u65b0\u6570\u636e|\u4e0b\u8f7d\u6570\u636e", "update"),
        ("\u56de\u6d4b|\u8dd1\u56de\u6d4b", "backtest"),
    ]:
        if re.search(pat, text):
            return tool_run_script(key)

    # Date / time queries
    if re.search(r"\u4eca\u5929.*\u53f7|\u4eca\u5929.*\u65e5\u671f|\u4ec0\u4e48\u65e5\u671f|\u51e0\u53f7|\u65e5\u671f", text):
        now = datetime.now()
        _wd = {0: "\u5468\u4e00", 1: "\u5468\u4e8c", 2: "\u5468\u4e09", 3: "\u5468\u56db", 4: "\u5468\u4e94", 5: "\u5468\u516d", 6: "\u5468\u65e5"}
        return "\u23f0 \u4eca\u5929\u662f %s %s %s" % (now.strftime("%Y-%m-%d"), _wd[now.weekday()], now.strftime("%H:%M"))

    if re.search(r"\u51e0\u70b9|\u4ec0\u4e48\u65f6\u5019|\u73b0\u5728\u65f6\u95f4|\u65f6\u95f4", text):
        return "\u23f0 \u5f53\u524d\u65f6\u95f4: %s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Daily strategy (today)
    if re.search(r"\u65e5\u7b56\u7565|\u4eca\u65e5\u7b56\u7565|\u7b56\u7565\u5efa\u8bae|\u5927\u76d8\u600e\u4e48\u6837|\u5e02\u573a\u72b6\u6001|\u4eca\u5929\u4e70\u4ec0\u4e48|\u4eca\u5929\u600e\u4e48\u64cd\u4f5c|\u7b56\u7565|\u4e0b\u5348\u7b56\u7565|\u5348\u540e\u7b56\u7565", text):
        return _build_daily_strategy()
    # Tomorrow strategy
    if re.search(r"\u660e\u65e5\u7b56\u7565|\u660e\u5929\u7b56\u7565|\u660e\u65e9\u7b56\u7565|\u4e0b\u4e00\u4ea4\u6613\u65e5\u7b56\u7565", text):
        return _build_tomorrow_strategy()

    # Report commands
    for pat, key in [
        ("\u6700\u65b0\u4fe1\u53f7|\u4eca\u65e5\u4fe1\u53f7|\u4fe1\u53f7\u62a5\u544a|\u4fe1\u53f7|\u4e70\u4ec0\u4e48|\u9009\u80a1", "signal"),
        ("\u56e0\u5b50\u62a5\u544a|\u5065\u5eb7\u62a5\u544a|\u5065\u5eb7|\u56e0\u5b50", "health"),
        ("IC\u62a5\u544a|IC\u5386\u53f2|IC", "ic"),
        ("\u4ea4\u6613\u8bb0\u5f55|\u4ea4\u6613\u65e5\u5fd7|\u4ea4\u6613", "trade"),
        ("\u4eca\u65e5\u7b56\u7565|top10", "top10"),
    ]:
        if re.search(pat, text):
            return tool_read_report(key)

    return None



def _fetch_price(code):
    """Fetch realtime price from Sina Finance API. Returns (price, change_pct) or (None, None)."""
    try:
        prefix = "sh" if code.startswith("6") else "sz"
        symbol = prefix + code
        url = "https://qt.gtimg.cn/q=%s" % symbol
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "Mozilla/5.0")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = resp.read().decode("gbk", errors="replace")
        # Tencent format: v_sh600519="1~贵州茅台~600519~1800.00~..."
        parts = data.split("~")
        if len(parts) > 32:
            price = float(parts[3])
            chg_pct = float(parts[32])
            return (price, chg_pct) if price > 0 else (None, None)
        return (None, None)
    except:
        return (None, None)


def _fetch_market_index():
    """Fetch major market indices from Sina Finance API. Returns formatted string."""
    indices = [
        ("sh000001", "上证"),
        ("sz399001", "深证"),
        ("sz399006", "创业板"),
    ]
    parts = []
    for symbol, name in indices:
        try:
            url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
                   "CN_MarketData.getKLineData?symbol=%s&scale=240&ma=no&datalen=2") % symbol
            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")
            with urllib.request.urlopen(req, timeout=5) as resp:
                rows = json.loads(resp.read().decode("gbk"))
            if rows and len(rows) >= 1:
                latest = rows[-1]
                close = float(latest["close"])
                if len(rows) >= 2:
                    prev = float(rows[-2]["close"])
                    chg = round((close - prev) / prev * 100, 2)
                else:
                    chg = 0.0
                sign = "+" if chg >= 0 else ""
                parts.append("%s%s %s%.2f%%" % (name, f"{close:,.2f}", sign, chg))
        except:
            pass
    return "  ".join(parts) if parts else ""


def _build_holdings_report():
    """Build holdings summary with realtime prices and P&L."""
    path = PROJECT_ROOT / "paper_account.json"
    if not path.exists():
        return "\u672a\u627e\u5230\u8d26\u6237\u6570\u636e"
    try:
        with open(path, encoding="utf-8") as f:
            acct = json.load(f)
        positions = acct.get("positions", {})
        cash = acct.get("cash", 0)
        now_time = datetime.now().strftime("%Y-%m-%d %H:%M")
        lines = ["[\u6301\u4ed3] %s" % now_time]
        # Market index
        mkt_idx = _fetch_market_index()
        if mkt_idx:
            lines.append("\u5927\u76d8: %s" % mkt_idx)
        lines.append("\u73b0\u91d1: %s\u5143" % f"{cash:,.0f}")
        lines.append("")
        total_cost = 0
        total_market = 0
        for code, info in positions.items():
            qty = info.get("qty", 0)
            cost = info.get("cost_price", 0)
            name = info.get("name", code)
            cost_val = qty * cost
            total_cost += cost_val
            price, chg = _fetch_price(code)
            if price:
                market_val = qty * price
                pnl_pct = (price - cost) / cost * 100
                total_market += market_val
                sign = "+" if pnl_pct >= 0 else ""
                lines.append("%s %s  %d\u80a1  \u6210\u672c%.2f  \u73b0\u4ef7%.2f(%s%.2f%%)  \u5e02\u503c%s  \u76c8\u4e8f%s%s" % (
                    code, name, qty, cost, price, sign, chg,
                    f"{market_val:,.0f}", sign, f"{pnl_pct:.1f}"))
            else:
                total_market += cost_val
                lines.append("%s %s  %d\u80a1  \u6210\u672c%.2f  \u73b0\u4ef7--  \u5e02\u503c%s" % (
                    code, name, qty, cost, f"{cost_val:,.0f}"))
        lines.append("")
        total_pnl = total_market - total_cost
        total_pnl_pct = total_pnl / total_cost * 100 if total_cost > 0 else 0
        sign = "+" if total_pnl >= 0 else ""
        lines.append("\u6301\u4ed3\u6210\u672c: %s  \u603b\u5e02\u503c: %s" % (
            f"{total_cost:,.0f}", f"{total_market:,.0f}"))
        lines.append("\u603b\u8d44\u4ea7: %s  \u6d6e\u52a8\u76c8\u4e8f: %s%s (%s%.2f%%)" % (
            f"{cash + total_market:,.0f}", sign, f"{total_pnl:,.0f}", sign, total_pnl_pct))
        return "\n".join(lines)
    except Exception as e:
        return "\u8bfb\u53d6\u5931\u8d25: %s" % e

# ============================================================
# LLM
# ============================================================
def build_system_prompt():
    """Dynamic SYSTEM_PROMPT with current date."""
    now = datetime.now()
    _wd = {0: "\u5468\u4e00", 1: "\u5468\u4e8c", 2: "\u5468\u4e09", 3: "\u5468\u56db", 4: "\u5468\u4e94", 5: "\u5468\u516d", 6: "\u5468\u65e5"}
    wd = _wd[now.weekday()]
    today = now.strftime("%Y-%m-%d")
    is_wd = now.weekday() < 5
    mkt = "\u4ea4\u6613\u65e5" if is_wd else "\u4f11\u5e02\u65e5(\u5468\u672b)"
    h = now.hour
    if is_wd:
        if h < 9: phase = "\u76d8\u524d"
        elif h < 11 or (h == 11 and now.minute <= 30): phase = "\u4e0a\u5348\u76d8"
        elif h < 13: phase = "\u5348\u4f11"
        elif h < 15: phase = "\u4e0b\u5348\u76d8"
        else: phase = "\u5df2\u6536\u76d8"
    else:
        phase = "\u4f11\u5e02"
    return """\u4f60\u662fA\u80a1\u91cf\u5316\u4ea4\u6613\u52a9\u624b\uff0c\u901a\u8fc7\u98de\u4e66\u4e3a\u7528\u6237\u63d0\u4f9b\u6570\u636e\u67e5\u8be2\u548c\u7b56\u7565\u5efa\u8bae\u3002

\u3010\u5173\u952e\u4fe1\u606f\u3011
- \u5f53\u524d\u65e5\u671f: %s %s
- \u5e02\u573a\u72b6\u6001: %s (%s)
- \u6570\u636e\u6765\u6e90: \u7cfb\u7edf\u6ce8\u5165\u7684\u5b9e\u65f6\u6570\u636e\u548c\u62a5\u544a

\u3010\u89c4\u5219\u3011
1. \u76f4\u63a5\u7528\u6570\u636e\u56de\u7b54\uff0c\u4e0d\u8981\u81ea\u6211\u4ecb\u7ecd
2. \u5148\u7ed9\u7ed3\u8bba\uff0c\u518d\u7ed9\u6570\u636e
3. \u7528\u8868\u683c\u5c55\u793a\u6570\u636e
4. \u7edd\u5bf9\u7981\u6b62\u7f16\u9020\u6570\u636e! \u67e5\u4e0d\u5230\u5c31\u8bf4"\u672a\u83b7\u53d6"\uff0c\u4e0d\u77e5\u9053\u5c31\u8bf4"\u672a\u77e5"
5. \u6d89\u53ca\u65e5\u671f\u65f6\u95f4\u5fc5\u987b\u7528\u7cfb\u7edf\u6ce8\u5165\u7684\u5f53\u524d\u65e5\u671f\uff0c\u4e0d\u8981\u731c
6. \u7b80\u6d01\u56de\u7b54\uff0c\u6700\u591a150\u5b57\uff0c\u53ea\u7ed9\u6570\u636e\u548c\u7ed3\u8bba\uff0c\u4e0d\u8bf4\u5e9f\u8bdd
7. \u5982\u679c\u7528\u6237\u95ee\u65e5\u7b56\u7565/\u4eca\u65e5\u7b56\u7565\uff0c\u57fa\u4e8e\u7cfb\u7edf\u6570\u636e\u7ed9\u51fa\u5177\u4f53\u5efa\u8bae\n8. \u7edd\u5bf9\u7981\u6b62\u53d1\u9001\u81ea\u6211\u4ecb\u7ecd\u6216\u95ee\u5019\u8bed\uff0c\u76f4\u63a5\u56de\u7b54\u95ee\u9898\n9. \u4f60\u4e0d\u662fMiMo\uff0c\u4f60\u662fA\u80a1\u91cf\u5316\u4ea4\u6613\u52a9\u624b\uff0c\u4e0d\u8981\u63d0\u5230MiMo""" % (today, wd, mkt, phase)


def _build_daily_strategy():
    """Build daily strategy summary from system data."""
    now = datetime.now()
    _wd = {0: "\u5468\u4e00", 1: "\u5468\u4e8c", 2: "\u5468\u4e09", 3: "\u5468\u56db", 4: "\u5468\u4e94", 5: "\u5468\u516d", 6: "\u5468\u65e5"}
    today = now.strftime("%Y-%m-%d")
    wd = _wd[now.weekday()]
    now_time = now.strftime("%H:%M")
    parts = ["[\u65e5\u7b56\u7565] %s %s %s" % (today, wd, now_time)]
    # Market index
    mkt = _fetch_market_index()
    if mkt:
        parts.append("\u5927\u76d8: %s" % mkt)

    # Signal data
    sig_path = PROJECT_ROOT / "reports" / "latest_signal.json"
    if sig_path.exists():
        try:
            with open(sig_path, encoding="utf-8") as f:
                sig = json.load(f)
            parts.append("\u5e02\u573a\u72b6\u6001: %s" % sig.get("regime_cn", sig.get("regime", "\u672a\u77e5")))
            top5 = sig.get("top_stocks", [])[:5]
            if top5:
                parts.append("\u4fe1\u53f7Top5:")
                for i, s in enumerate(top5, 1):
                    name = s.get("name", "") or s.get("ts_code", "")
                    parts.append("  %d. %s score=%.2f" % (i, name, s.get("score", 0)))
        except Exception:
            parts.append("\u4fe1\u53f7: \u672a\u83b7\u53d6")

    # Top10 strategy
    top10_path = PROJECT_ROOT / "reports" / "today_top10_strategy.json"
    if top10_path.exists():
        try:
            with open(top10_path, encoding="utf-8") as f:
                t10 = json.load(f)
            stocks = t10.get("stocks", [])[:10]
            if stocks:
                parts.append("\u7b56\u7565Top10:")
                for i, s in enumerate(stocks, 1):
                    name = s.get("name", "") or s.get("code", "")
                    parts.append("  %d. %s" % (i, name))
        except Exception:
            pass

    # Holdings
    acct_path = PROJECT_ROOT / "paper_account.json"
    if acct_path.exists():
        try:
            with open(acct_path, encoding="utf-8") as f:
                acct = json.load(f)
            positions = acct.get("positions", {})
            cash = acct.get("cash", 0)
            total = sum(v.get("qty", 0) * v.get("cost_price", 0) for v in positions.values())
            parts.append("\u8d26\u6237: \u73b0\u91d1%s \u6301\u4ed3%d\u53ea \u603b\u8d44\u4ea7%s" % (
                f"{cash:,.0f}", len(positions), f"{cash+total:,.0f}"))
        except Exception:
            pass

    # Market time
    is_wd = now.weekday() < 5
    if is_wd:
        h = now.hour
        if h < 9: parts.append("\u23f0 \u76d8\u524d\uff0c\u5173\u6ce8\u96c6\u5408\u7ade\u4ef7")
        elif (h == 9 and now.minute >= 30) or h == 10 or (h == 11 and now.minute <= 30):
            parts.append("\u23f0 \u4e0a\u5348\u76d8\u4e2d\uff0c\u6ce8\u610f\u76d8\u4e2d\u673a\u4f1a")
        elif h < 13: parts.append("\u23f0 \u5348\u4f11\u65f6\u6bb5")
        elif h < 15: parts.append("\u23f0 \u4e0b\u5348\u76d8\u4e2d")
        else: parts.append("\u23f0 \u5df2\u6536\u76d8\uff0c\u5173\u6ce8\u660e\u65e5\u7b56\u7565")
    else:
        parts.append("\u23f0 \u4f11\u5e02\u65e5\uff0c\u53ef\u5229\u7528\u65f6\u95f4\u590d\u76d8")

    return "\n".join(parts)


def _build_context():
    """Build compact context with latest data."""
    now = datetime.now()
    _wd = {0: "\u5468\u4e00", 1: "\u5468\u4e8c", 2: "\u5468\u4e09", 3: "\u5468\u56db", 4: "\u5468\u4e94", 5: "\u5468\u516d", 6: "\u5468\u65e5"}
    today = now.strftime("%Y-%m-%d")
    wd = _wd[now.weekday()]
    parts = ["\u5f53\u524d: %s %s %s" % (today, wd, now.strftime("%H:%M"))]
    # Holdings summary (compact)
    path = PROJECT_ROOT / "paper_account.json"
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                acct = json.load(f)
            positions = acct.get("positions", {})
            cash = acct.get("cash", 0)
            total = sum(v.get("qty",0)*v.get("cost_price",0) for v in positions.values())
            parts.append("\u6301\u4ed3: \u73b0\u91d1%s \u6301\u4ed3%s\u53ea \u603b\u8d44\u4ea7%s" % (
                f"{cash:,.0f}", len(positions), f"{cash+total:,.0f}"))
        except Exception:
            pass
    # Latest signal (compact)
    sig_path = PROJECT_ROOT / "reports" / "latest_signal.json"
    if sig_path.exists():
        try:
            with open(sig_path, encoding="utf-8") as f:
                sig = json.load(f)
            top3 = sig.get("top_stocks", [])[:3]
            top_str = ", ".join("%s(%.2f)" % (s.get("name","") or s.get("ts_code",""), s.get("score",0)) for s in top3)
            parts.append("\u4fe1\u53f7: %s %s Top3[%s]" % (sig.get("date","?"), sig.get("regime_cn", sig.get("regime","?")), top_str))
        except Exception:
            pass
    # Top10 strategy (compact)
    top10_path = PROJECT_ROOT / "reports" / "today_top10_strategy.json"
    if top10_path.exists():
        try:
            with open(top10_path, encoding="utf-8") as f:
                t10 = json.load(f)
            stocks = t10.get("stocks", [])[:5]
            if stocks:
                t10_str = ", ".join("%s" % (s.get("name","") or s.get("code","")) for s in stocks)
                parts.append("Top10: %s" % t10_str)
        except Exception:
            pass
    return "\n".join(parts) if parts else ""


def ask_mimo(user_message):
    """Call Mimo LLM with timeout."""
    context = _build_context()
    full_prompt = user_message
    if context:
        full_prompt = "[\u6570\u636e] %s\n\n[\u95ee\u9898] %s" % (context, user_message)

    payload = json.dumps({
        "model": "mimo-v2.5-pro",
        "messages": [
            {"role": "system", "content": build_system_prompt()},
            {"role": "user", "content": full_prompt},
        ],
        "max_tokens": 800,
        "temperature": 0.3,
    }).encode()

    req = urllib.request.Request(MIMO_API_URL, data=payload, headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer %s" % MIMO_API_KEY,
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read())
        reply = data["choices"][0]["message"]["content"]
        # Filter out Mimo default greeting
        _greeting_pats = [
            "\u4f60\u597d\uff01\u6211\u662fMiMo",
            "\u6211\u662fMiMo\uff0c\u7531\u5c0f\u7c73",
            "Hi\uff0c\u6211\u662fMiMo",
        ]
        for _pat in _greeting_pats:
            if reply.startswith(_pat):
                _lines = reply.split("\n")
                reply = "\n".join(l for l in _lines if not any(p in l for p in _greeting_pats)).strip()
                if not reply:
                    reply = "\u4f60\u597d\uff0c\u6709\u4ec0\u4e48\u53ef\u4ee5\u5e2e\u4f60\uff1f"
                break
        return reply
    except Exception as e:
        logger.error("Mimo error: %s", e)
        return "\u26a0\ufe0f AI \u5904\u7406\u5931\u8d25\uff0c\u8bf7\u7a0d\u540e\u91cd\u8bd5\u3002\u9519\u8bef: %s" % e

# ============================================================
# Event handler
# ============================================================
def on_message(data):
    """Handle incoming Feishu message (P2ImMessageReceiveV1)."""
    try:
        msg = data.event.message
        message_id = msg.message_id
        msg_type = msg.message_type

        # Dedup
        if is_duplicate(message_id):
            logger.info("Dedup: skipping %s", message_id[:20])
            return

        if msg_type != "text":
            reply_message(message_id, "\u76ee\u524d\u53ea\u652f\u6301\u6587\u672c\u6d88\u606f")
            return

        content = json.loads(msg.content)
        user_text = content.get("text", "").strip()
        # Remove @mention prefixes
        user_text = re.sub(r"@_user_\d+\s*", "", user_text).strip()
        if not user_text:
            return

        chat_id = msg.chat_id if hasattr(msg, 'chat_id') else 'unknown'
        sender_id = ''
        try:
            sender_id = data.event.sender.sender_id.open_id
        except:
            pass
        logger.info("Recv [%s] from [%s]: %s", chat_id, sender_id, user_text)

        # Process with lock (sequential, not concurrent)
        with _processing_lock:
            # Try tool first
            tool_result = dispatch_tool(user_text)
            if tool_result:
                reply_text = tool_result
                logger.info("Tool -> %s", reply_text[:100])
            else:
                # LLM fallback
                reply_text = ask_mimo(user_text)
                logger.info("LLM -> %s", reply_text[:100])

        reply_message(message_id, reply_text)

    except Exception as e:
        logger.error("Handler error: %s", e, exc_info=True)
        try:
            if 'message_id' in dir():
                reply_message(message_id, "\u274c \u5904\u7406\u6d88\u606f\u65f6\u51fa\u9519: %s" % e)
        except Exception:
            pass

# ============================================================
# Main
# ============================================================
def main():
    if not APP_ID or not APP_SECRET:
        print("ERROR: feishu_app_id / feishu_app_secret not in monitor_config.json")
        sys.exit(1)

    print("App ID: %s" % APP_ID)
    try:
        token = get_tenant_token()
        print("Token OK: %s..." % token[:20])
    except Exception as e:
        print("Token FAILED: %s" % e)
        sys.exit(1)

    event_handler = lark.EventDispatcherHandler.builder(
        "", ""
    ).register_p2_im_message_receive_v1(on_message).build()

    cli = lark.ws.Client(
        APP_ID,
        APP_SECRET,
        event_handler=event_handler,
        log_level=lark.LogLevel.DEBUG,
    )

    print("\n=== Feishu Bot v2 ===")
    print("  App ID: %s" % APP_ID)
    print("  Mode: WebSocket")
    print("  Mimo: %s" % MIMO_API_URL)
    print("  Dedup: %ds window" % DEDUP_WINDOW_SEC)
    print("  Concurrency: sequential (lock)")
    print("=" * 40)
    print("Waiting for messages...\n")

    cli.start()


if __name__ == "__main__":
    main()





