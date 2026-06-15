#!/usr/bin/env python3
"""
feishu_bot.py - Full-featured Feishu AI Assistant
===================================================
WebSocket mode, MiMo LLM + function calling, full tool chain.
Equivalent to Codex desktop capabilities via Feishu chat.

Usage:
    python feishu_bot.py
"""
import json
import sys
import time
import re
import os
import glob as globmod
import logging
import threading
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timedelta
from collections import OrderedDict

import lark_oapi as lark
from lark_oapi.api.im.v1 import *

PROJECT_ROOT = Path(__file__).parent.parent.parent
CONFIG_FILE = PROJECT_ROOT / "monitor_config.json"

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
MIMO_API_KEY = os.environ.get("MIMO_API_KEY", "")
MIMO_MODEL = "mimo-v2.5-pro"

TOOL_TIMEOUT = 30
MAX_TOOL_OUTPUT = 3000
MSG_MAX_LEN = 3500
WORK_DIR = str(PROJECT_ROOT)

# ============================================================
# Dedup & Concurrency
# ============================================================
_seen_msgs = OrderedDict()
_seen_lock = threading.Lock()
_processing_lock = threading.Lock()
DEDUP_WINDOW_SEC = 30

def is_duplicate(message_id):
    with _seen_lock:
        now = datetime.now()
        cutoff = now - timedelta(seconds=DEDUP_WINDOW_SEC)
        while _seen_msgs:
            oldest_key = next(iter(_seen_msgs))
            if _seen_msgs[oldest_key] < cutoff:
                del _seen_msgs[oldest_key]
            else:
                break
        if message_id in _seen_msgs:
            return True
        _seen_msgs[message_id] = now
        return False

# ============================================================
# Feishu API
# ============================================================
_token_cache = {"token": None, "expires": datetime.min}

def get_tenant_token():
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
    if isinstance(text, str):
        try:
            text.encode("utf-8")
            return text
        except UnicodeEncodeError:
            return text.encode("utf-8", errors="replace").decode("utf-8")
    return str(text)


def reply_message(message_id, text):
    text = _safe_text(text)
    if len(text) > MSG_MAX_LEN:
        text = text[:MSG_MAX_LEN - 100] + "\n...(truncated)"
    token = get_tenant_token()
    url = "https://open.feishu.cn/open-apis/im/v1/messages/%s/reply" % message_id
    payload = json.dumps({
        "msg_type": "text",
        "content": json.dumps({"text": text}),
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
# Tools for LLM function calling
# ============================================================
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Execute a PowerShell command on Windows. Use for file ops, system info, git commands, running scripts, installing packages, etc.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "PowerShell command to execute"}
                },
                "required": ["command"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a text file. Returns first 500 lines.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path (absolute or relative to project root)"},
                    "encoding": {"type": "string", "description": "File encoding", "default": "utf-8"}
                },
                "required": ["path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write content to a file. Creates parent dirs if needed.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File path"},
                    "content": {"type": "string", "description": "Content to write"}
                },
                "required": ["path", "content"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_files",
            "description": "Find files matching a glob pattern. Returns matching paths.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Glob pattern, e.g. '*.py' or '**/*.json'"},
                    "directory": {"type": "string", "description": "Root directory to search in", "default": "."}
                },
                "required": ["pattern"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_in_files",
            "description": "Search for text inside files (like grep). Returns matching lines with file paths.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Text to search for"},
                    "directory": {"type": "string", "description": "Directory to search in", "default": "."},
                    "pattern": {"type": "string", "description": "File pattern filter", "default": "*.py"}
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Execute Python code and return output. Use for data analysis, calculations, quick scripts.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "Python code to execute"}
                },
                "required": ["code"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "read_report",
            "description": "Read project reports: signal (latest signal/stock picks), top10 (daily strategy), health (factor health), holdings (portfolio), market (market overview).",
            "parameters": {
                "type": "object",
                "properties": {
                    "report_name": {
                        "type": "string",
                        "enum": ["signal", "top10", "health", "holdings", "market", "review"],
                        "description": "Which report to read"
                    }
                },
                "required": ["report_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_stock_price",
            "description": "Get real-time stock price for a given stock code.",
            "parameters": {
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "6-digit stock code, e.g. '600519'"}
                },
                "required": ["code"]
            }
        }
    },
]


def execute_tool(name, args):
    """Execute a tool and return the result string."""
    try:
        if name == "run_shell":
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", args["command"]],
                capture_output=True, timeout=TOOL_TIMEOUT, cwd=WORK_DIR,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
            )
            output = (r.stdout or b"").decode("utf-8", errors="replace") + (r.stderr or b"").decode("utf-8", errors="replace")
            if not output.strip():
                output = "(no output, exit code: %d)" % r.returncode
            return output[:MAX_TOOL_OUTPUT]

        elif name == "read_file":
            p = Path(args["path"])
            if not p.is_absolute():
                p = Path(WORK_DIR) / p
            enc = args.get("encoding", "utf-8")
            lines = p.read_text(encoding=enc).splitlines()[:500]
            return "\n".join(lines)[:MAX_TOOL_OUTPUT]

        elif name == "write_file":
            p = Path(args["path"])
            if not p.is_absolute():
                p = Path(WORK_DIR) / p
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(args["content"], encoding="utf-8")
            return "Written %d bytes to %s" % (len(args["content"]), p)

        elif name == "search_files":
            d = args.get("directory", ".")
            if not Path(d).is_absolute():
                d = str(Path(WORK_DIR) / d)
            matches = globmod.glob(str(Path(d) / args["pattern"]), recursive=True)
            return "\n".join(matches[:100])[:MAX_TOOL_OUTPUT] or "(no matches)"

        elif name == "search_in_files":
            d = args.get("directory", ".")
            if not Path(d).is_absolute():
                d = str(Path(WORK_DIR) / d)
            pat = args.get("pattern", "*")
            cmd = 'Get-ChildItem -Path "%s" -Recurse -Filter "%s" -File | Select-String -Pattern "%s" | Select-Object -First 50 | ForEach-Object { "$($_.Path):$($_.LineNumber): $($_.Line.Trim())" }' % (
                d, pat, args["query"].replace('"', '`"'))
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", cmd],
                capture_output=True, timeout=TOOL_TIMEOUT,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
            )
            return (r.stdout or b"").decode("utf-8", errors="replace")[:MAX_TOOL_OUTPUT] or "(no matches)"

        elif name == "run_python":
            r = subprocess.run(
                [sys.executable, "-c", args["code"]],
                capture_output=True, timeout=TOOL_TIMEOUT, cwd=WORK_DIR,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
            )
            output = (r.stdout or b"").decode("utf-8", errors="replace") + (r.stderr or b"").decode("utf-8", errors="replace")
            if not output.strip():
                output = "(no output)"
            return output[:MAX_TOOL_OUTPUT]

        elif name == "read_report":
            return _read_project_report(args["report_name"])

        elif name == "get_stock_price":
            return _get_stock_price(args["code"])

        else:
            return "Unknown tool: %s" % name

    except subprocess.TimeoutExpired:
        return "ERROR: Command timed out after %ds" % TOOL_TIMEOUT
    except Exception as e:
        return "ERROR: %s" % str(e)[:500]


# ============================================================
# Project data readers
# ============================================================
def _read_project_report(report_name):
    """Read project data files and return formatted text."""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")

    if report_name == "signal":
        path = PROJECT_ROOT / "reports" / "latest_signal.json"
        if not path.exists():
            return "Signal report not found"
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        top = data.get("top_stocks", [])[:5]
        lines = ["[Signal] %s | Regime: %s" % (data.get("date", "?"), data.get("regime_cn", data.get("regime", "?")))]
        for s in top:
            lines.append("#%s %s %s score=%.2f" % (s.get("rank", ""), s.get("name", "") or s.get("ts_code", ""), s.get("ts_code", ""), s.get("score", 0)))
        return "\n".join(lines)

    elif report_name == "top10":
        path = PROJECT_ROOT / "reports" / "today_top10_strategy.json"
        if not path.exists():
            return "Top10 strategy not found"
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        stocks = data.get("top10", data.get("stocks", []))[:10]
        lines = ["[Strategy] %s | Regime: %s" % (data.get("date", "?"), data.get("regime", "?"))]
        for i, s in enumerate(stocks, 1):
            code = s.get("code", s.get("ts_code", "?"))
            name = s.get("name", "")
            score = s.get("score", 0)
            lines.append("%d. %s %s score=%.2f" % (i, code, name, score))
        return "\n".join(lines)

    elif report_name == "health":
        path = PROJECT_ROOT / "reports" / "factor_health_report.json"
        if not path.exists():
            return "Health report not found"
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        top5 = data.get("top5_healthy", [])[:5]
        lines = ["[Health] %s | Total: %s" % (data.get("date", "?"), data.get("total_factors", 0))]
        for f_ in top5:
            lines.append("  %s: %.1f" % (f_.get("factor", "?"), f_.get("score", 0)))
        return "\n".join(lines)

    elif report_name == "holdings":
        path = PROJECT_ROOT / "paper_account.json"
        if not path.exists():
            return "Portfolio not found"
        with open(path, encoding="utf-8") as f:
            acct = json.load(f)
        positions = acct.get("positions", {})
        cash = acct.get("cash", 0)
        total = sum(v.get("qty", 0) * v.get("cost_price", 0) for v in positions.values())
        lines = ["[Holdings] Cash: %.0f | Positions: %d | Total: %.0f" % (cash, len(positions), cash + total)]
        for code, p in positions.items():
            lines.append("  %s %s qty=%d cost=%.2f" % (code, p.get("name", ""), p.get("qty", 0), p.get("cost_price", 0)))
        return "\n".join(lines)

    elif report_name == "market":
        return _get_market_overview()

    elif report_name == "review":
        # Find latest review file
        review_dir = PROJECT_ROOT / "reports"
        reviews = sorted(review_dir.glob("review_*.txt"), reverse=True)
        if reviews:
            return reviews[0].read_text(encoding="utf-8")[:MAX_TOOL_OUTPUT]
        return "No review files found"

    return "Unknown report: %s" % report_name


def _get_stock_price(code):
    code = code.strip().replace(" ", "")
    try:
        prefix = "sh" if code.startswith("6") else "sz"
        symbol = prefix + code
        url = "https://qt.gtimg.cn/q=%s" % symbol
        req = urllib.request.Request(url)
        req.add_header("User-Agent", "Mozilla/5.0")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = resp.read().decode("gbk", errors="replace")
        parts = data.split("~")
        if len(parts) > 32:
            name = parts[1]
            price = parts[3]
            chg_pct = parts[32]
            return "%s(%s) Price: %s Change: %s%%" % (name, code, price, chg_pct)
        return "Price data unavailable for %s" % code
    except Exception as e:
        return "Failed to get price for %s: %s" % (code, e)


def _get_market_overview():
    indices = [("sh000001", "Shanghai"), ("sz399001", "Shenzhen"), ("sz399006", "ChiNext")]
    parts = []
    for symbol, name in indices:
        try:
            url = ("https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
                   "CN_MarketData.getKLineData?symbol=%s&scale=240&ma=no&datalen=2") % symbol
            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")
            with urllib.request.urlopen(req, timeout=5) as resp:
                rows = json.loads(resp.read().decode("gbk"))
            if rows and len(rows) >= 2:
                close = float(rows[-1]["close"])
                prev = float(rows[-2]["close"])
                chg = round((close - prev) / prev * 100, 2)
                sign = "+" if chg >= 0 else ""
                parts.append("%s %.2f %s%.2f%%" % (name, close, sign, chg))
        except:
            pass
    return "[Market] " + "  ".join(parts) if parts else "Market data unavailable"


# ============================================================
# System prompt & context
# ============================================================
def build_system_prompt():
    now = datetime.now()
    _wd = {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}
    wd = _wd[now.weekday()]
    today = now.strftime("%Y-%m-%d")
    is_wd = now.weekday() < 5
    mkt = "Trading day" if is_wd else "Weekend (closed)"
    h = now.hour
    if is_wd:
        if h < 9: phase = "Pre-market"
        elif h < 11 or (h == 11 and now.minute <= 30): phase = "Morning session"
        elif h < 13: phase = "Lunch break"
        elif h < 15: phase = "Afternoon session"
        else: phase = "Closed"
    else:
        phase = "Closed"

    return """You are a full-capability AI assistant running on the user's Windows PC, accessible via Feishu chat.

You have access to tools that let you:
- Run any PowerShell command (file ops, git, system info, scripts)
- Read and write files
- Search files and text within files
- Execute Python code for data analysis
- Read project reports (stock signals, strategies, portfolio, market data)
- Get real-time stock prices

Rules:
1. Use tools when needed - don't just describe what you could do, actually do it
2. Give conclusions first, then data
3. Keep responses concise (max 300 chars for simple answers, longer for reports/data)
4. NEVER fabricate data - if you can't get it, say so
5. Current date: %s %s | Market: %s (%s)
6. Use Chinese by default unless user writes in English
7. Dangerous operations (delete files, format) require confirmation
8. For stock/strategy questions, always use read_report tool to get real data
""" % (today, wd, mkt, phase)


def _build_context():
    now = datetime.now()
    parts = ["Current: %s %s" % (now.strftime("%Y-%m-%d %H:%M"), {0: "Mon", 1: "Tue", 2: "Wed", 3: "Thu", 4: "Fri", 5: "Sat", 6: "Sun"}[now.weekday()])]

    path = PROJECT_ROOT / "paper_account.json"
    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                acct = json.load(f)
            positions = acct.get("positions", {})
            cash = acct.get("cash", 0)
            total = sum(v.get("qty", 0) * v.get("cost_price", 0) for v in positions.values())
            parts.append("Portfolio: Cash=%.0f Positions=%d Total=%.0f" % (cash, len(positions), cash + total))
        except:
            pass

    sig_path = PROJECT_ROOT / "reports" / "latest_signal.json"
    if sig_path.exists():
        try:
            with open(sig_path, encoding="utf-8") as f:
                sig = json.load(f)
            top3 = sig.get("top_stocks", [])[:3]
            top_str = ", ".join("%s(%.2f)" % (s.get("name", "") or s.get("ts_code", ""), s.get("score", 0)) for s in top3)
            parts.append("Signal: %s %s Top3[%s]" % (sig.get("date", "?"), sig.get("regime_cn", sig.get("regime", "?")), top_str))
        except:
            pass

    return " | ".join(parts)


# ============================================================
# LLM with function calling
# ============================================================
_user_history = {}  # chat_id -> message list
MAX_HISTORY = 20

def _get_history(chat_id):
    if chat_id not in _user_history:
        _user_history[chat_id] = []
    return _user_history[chat_id]

def _add_history(chat_id, role, content):
    h = _get_history(chat_id)
    h.append({"role": role, "content": content})
    if len(h) > MAX_HISTORY:
        _user_history[chat_id] = h[-MAX_HISTORY:]


def chat_with_tools(user_text, chat_id):
    """Full LLM chat with function calling. Handles multi-round tool calls."""
    system_prompt = build_system_prompt()
    context = _build_context()

    history = _get_history(chat_id)
    messages = [{"role": "system", "content": system_prompt + "\n\n[Context] " + context}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_text})

    for _ in range(5):  # Max 5 tool call rounds
        payload = json.dumps({
            "model": MIMO_MODEL,
            "messages": messages,
            "tools": TOOLS,
            "tool_choice": "auto",
            "max_tokens": 1500,
            "temperature": 0.2,
        }).encode()
        req = urllib.request.Request(MIMO_API_URL, data=payload, headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer %s" % MIMO_API_KEY,
        })
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read())
        except Exception as e:
            logger.error("LLM error: %s", e)
            return "AI processing failed: %s" % e

        msg = data["choices"][0]["message"]
        messages.append(msg)

        if not msg.get("tool_calls"):
            reply = msg.get("content", "(no response)")
            # Filter MiMo default greeting
            for pat in ["你好！我是MiMo", "我是MiMo，由小米", "Hi，我是MiMo"]:
                if reply.startswith(pat):
                    lines = reply.split("\n")
                    reply = "\n".join(l for l in lines if pat not in l).strip()
                    if not reply:
                        reply = "Hello, how can I help?"
                    break
            # Save to history
            _add_history(chat_id, "user", user_text)
            _add_history(chat_id, "assistant", reply)
            return reply

        # Execute tool calls
        for tc in msg["tool_calls"]:
            fn = tc["function"]
            try:
                args = json.loads(fn["arguments"])
            except:
                args = {}
            logger.info("Tool: %s(%s)", fn["name"], str(args)[:80])
            result = execute_tool(fn["name"], args)
            logger.info("Result: %s...", str(result)[:80])
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": result,
            })

    _add_history(chat_id, "user", user_text)
    _add_history(chat_id, "assistant", "(max tool rounds reached)")
    return "(Reached max tool call rounds)"


# ============================================================
# Event handler
# ============================================================
def on_message(data):
    try:
        msg = data.event.message
        message_id = msg.message_id
        msg_type = msg.message_type

        if is_duplicate(message_id):
            logger.info("Dedup: skipping %s", message_id[:20])
            return

        if msg_type != "text":
            reply_message(message_id, "Currently only supports text messages")
            return

        content = json.loads(msg.content)
        user_text = content.get("text", "").strip()
        user_text = re.sub(r"@_user_\d+\s*", "", user_text).strip()
        if not user_text:
            return

        chat_id = msg.chat_id if hasattr(msg, "chat_id") else "unknown"
        sender_id = ""
        try:
            sender_id = data.event.sender.sender_id.open_id
        except:
            pass
        logger.info("Recv [%s] from [%s]: %s", chat_id, sender_id, user_text[:80])

        with _processing_lock:
            reply_text = chat_with_tools(user_text, chat_id)
            logger.info("Reply: %s", reply_text[:100])

        reply_message(message_id, reply_text)

    except Exception as e:
        logger.error("Handler error: %s", e, exc_info=True)
        try:
            if "message_id" in dir():
                reply_message(message_id, "Error: %s" % e)
        except:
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

    tools_str = ", ".join(t["function"]["name"] for t in TOOLS)
    print("\n=== Feishu Full-Feature Bot ===")
    print("  App ID: %s" % APP_ID)
    print("  Mode: WebSocket")
    print("  LLM: %s (function calling)" % MIMO_MODEL)
    print("  Tools: %s" % tools_str)
    print("  Work dir: %s" % WORK_DIR)
    print("  Dedup: %ds window" % DEDUP_WINDOW_SEC)
    print("=" * 40)
    print("Waiting for messages...\n")

    backoff = 10
    while True:
        try:
            cli = lark.ws.Client(
                APP_ID,
                APP_SECRET,
                event_handler=event_handler,
                log_level=lark.LogLevel.DEBUG,
            )
            cli.start()  # blocking
        except KeyboardInterrupt:
            print("Bot stopped by user")
            break
        except Exception as e:
            print("WS disconnected: %s, reconnecting in %ds..." % (e, backoff))
            time.sleep(backoff)
            backoff = min(backoff * 2, 300)  # exponential backoff, max 5 min
        else:
            # Normal exit (shouldn't happen, but reset backoff)
            backoff = 10


if __name__ == "__main__":
    main()