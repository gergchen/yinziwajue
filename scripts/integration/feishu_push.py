#!/usr/bin/env python3
"""
feishu_push.py — 飞书推送 + Mimo LLM 内容生成
====================================================
功能:
  1. send_feishu()  — 通过 Webhook 发送文本消息到飞书群
  2. call_mimo()    — 调用 Mimo LLM (本地 localhost:8788) 生成内容
  3. push_review()  — 收盘复盘（信号数据 → Mimo → 飞书）
  4. push_strategy()— 早盘策略（信号数据 → Mimo → 飞书）

用法:
  python feishu_push.py --test          # 测试 Webhook 连通
  python feishu_push.py --review        # 推送收盘复盘
  python feishu_push.py --strategy      # 推送早盘策略
====================================================
"""
import sys, os, json, urllib.request, urllib.error
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# ── Mimo LLM 配置（复用 Codex 的配置） ──
MIMO_API_URL = "http://127.0.0.1:8788/v1/chat/completions"
MIMO_MODEL = "mimo-v2.5-pro"
MIMO_API_KEY = os.environ.get("MIMO_API_KEY", "")

# ── 飞书 Webhook URL（从 monitor_config.json 读取） ──
FEISHU_WEBHOOK = None

def load_config():
    global FEISHU_WEBHOOK
    cfg_file = PROJECT_ROOT.parent.parent / "monitor_config.json"  # Project root
    if cfg_file.exists():
        with open(cfg_file, encoding="utf-8") as f:
            cfg = json.load(f)
        FEISHU_WEBHOOK = cfg.get("feishu_webhook", "")


# ──────────────────────────────────────────────────────
#  Webhook 消息发送
# ──────────────────────────────────────────────────────

def send_feishu(text: str) -> bool:
    """通过 Webhook 发送文本消息到飞书群。返回 True=成功"""
    if not FEISHU_WEBHOOK:
        print("[feishu] Webhook 未配置")
        return False
    try:
        payload = json.dumps({
            "msg_type": "text",
            "content": {"text": text}
        }).encode()
        req = urllib.request.Request(
            FEISHU_WEBHOOK,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read())
            ok = body.get("StatusCode") == 0 or body.get("code") == 0
            if ok:
                print("[feishu] 推送成功")
            else:
                print(f"[feishu] 推送失败: {body}")
            return ok
    except Exception as e:
        print(f"[feishu] 推送异常: {e}")
        return False


# ──────────────────────────────────────────────────────
#  Mimo LLM 调用
# ──────────────────────────────────────────────────────

def call_mimo(system_prompt: str, user_prompt: str, max_retry=2) -> str | None:
    """调用 Mimo LLM，返回生成文本。失败返回 None"""
    for attempt in range(1, max_retry + 1):
        try:
            payload = json.dumps({
                "model": MIMO_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.7,
                "max_tokens": 2048,
            }).encode()
            req = urllib.request.Request(
                MIMO_API_URL,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {MIMO_API_KEY}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                result = json.loads(resp.read())
                content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
                if content:
                    return content.strip()
                print(f"[mimo] 返回内容为空: {result}")
        except Exception as e:
            print(f"[mimo] 调用失败(attempt {attempt}): {e}")
    return None


# ──────────────────────────────────────────────────────
#  读取信号数据
# ──────────────────────────────────────────────────────

def load_signal_data() -> dict | None:
    """读取 latest_signal.json"""
    path = PROJECT_ROOT / "reports" / "latest_signal.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return None

def load_portfolio() -> dict | None:
    """读取 paper_account.json"""
    path = PROJECT_ROOT / "paper_account.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return None


# ──────────────────────────────────────────────────────
#  收盘复盘
# ──────────────────────────────────────────────────────

SYSTEM_REVIEW = """你是一位专业的A股量化分析师。请根据提供的收盘数据，生成一份简洁的今日复盘报告。
要求:
- 语气专业、简洁，控制在 300 字以内
- 包括: 今日市场状态、持仓表现、操作总结、明日展望
- 不要使用 Markdown 格式，纯文本即可
- 用 emoji 点缀关键信息"""

def build_review_prompt(signal: dict, portfolio: dict) -> str:
    regime = signal.get("regime_cn", "未知")
    action = signal.get("action", "")
    position = signal.get("position_ratio", 0) * 100
    top = signal.get("top_stocks", [])[:5]
    top_lines = "\n".join(f"  {s['code']} {s.get('name','')} score={s['score']}" for s in top)

    positions = portfolio.get("positions", {})
    cash = portfolio.get("cash", 0)
    pos_lines = "\n".join(f"  {c} {p.get('name','')} {p['qty']}股 @{p['cost_price']}" for c, p in positions.items())
    total_cost = sum(p["qty"] * p["cost_price"] for p in positions.values())
    total_assets = cash + total_cost
    actual_position_pct = (total_cost / total_assets * 100) if total_assets > 0 else 0

    return f"""【今日市场数据】
日期: {signal.get("date","未知")}
市场状态: {regime} | {action}
建议仓位: {position:.0f}%

【Top5 信号股】
{top_lines}

【持仓概况】
现金: {cash:.0f}
持仓市值: {total_cost:.0f}
总资产: {total_assets:.0f}
实际仓位: {actual_position_pct:.1f}%  (注意: 有现金就说明未满仓, 不要写"满仓")
持仓明细:
{pos_lines if pos_lines else "  空仓"}"""


# ──────────────────────────────────────────────────────
#  早盘策略
# ──────────────────────────────────────────────────────

SYSTEM_STRATEGY = """你是一位专业的A股短线策略师。请根据今日的量化信号数据，生成一份今日操作策略。
要求:
- 语气果断、清晰，控制在 300 字以内
- 包括: 今日市场判断、关注方向、操作建议、风险提示
- 不要使用 Markdown 格式，纯文本即可
- 用 emoji 点缀关键信息"""

def build_strategy_prompt(signal: dict, portfolio: dict) -> str:
    regime = signal.get("regime_cn", "未知")
    action = signal.get("action", "")
    position = signal.get("position_ratio", 0) * 100
    top = signal.get("top_stocks", [])[:5]
    top_lines = "\n".join(f"  {s['code']} {s.get('name','')} score={s['score']}" for s in top)

    positions = portfolio.get("positions", {})
    cash = portfolio.get("cash", 0)
    pos_lines = "\n".join(f"  {c} {p.get('name','')} {p['qty']}股" for c, p in positions.items())

    return f"""【今日信号数据】
日期: {signal.get("date","未知")}
市场状态: {regime} | {action}
建议仓位: {position:.0f}%

【Top5 候选股】
{top_lines}

【当前持仓】
{pos_lines if pos_lines else "  空仓"}
现金: {cash:.0f}"""


# ──────────────────────────────────────────────────────
#  推送入口
# ──────────────────────────────────────────────────────

def push_review():
    """收盘复盘推送"""
    load_config()
    signal = load_signal_data()
    portfolio = load_portfolio()
    if not signal:
        print("[review] 无信号数据，跳过")
        return

    print("[review] 正在调用 Mimo LLM 生成复盘...")
    prompt = build_review_prompt(signal, portfolio or {"cash": 0, "positions": {}})
    content = call_mimo(SYSTEM_REVIEW, prompt)

    if content:
        # 使用信号数据的日期，而非当前日期（避免周末/节假日日期错位）
        data_date = signal.get("date") if signal else datetime.now().strftime("%Y-%m-%d")
        msg = f"📊 A股收盘复盘 | {data_date}\n{'─'*40}\n{content}"
        send_feishu(msg)
        # 同时保存到 reports
        out = PROJECT_ROOT / "reports" / f"review_{data_date.replace('-','')}.txt"
        out.write_text(msg, encoding="utf-8")
        print(f"[review] 已保存到 {out.name}")
    else:
        # 降级：直接推送数据摘要
        fallback_review(signal, portfolio)


def fallback_review(signal: dict | None, portfolio: dict | None):
    """Mimo 不可用时的降级推送"""
    data_date = signal.get("date") if signal else datetime.now().strftime("%Y-%m-%d")
    lines = [f"📊 A股收盘复盘 | {data_date}", "─" * 40]

    if signal:
        lines.append(f"市场状态: {signal.get('regime_cn','未知')} | {signal.get('action','')}")
        lines.append(f"建议仓位: {signal.get('position_ratio',0)*100:.0f}%")
        top = signal.get("top_stocks", [])[:5]
        if top:
            lines.append("")
            lines.append("Top5 信号股:")
            for s in top:
                lines.append(f"  {s['code']} {s.get('name','')} score={s['score']}")

    if portfolio:
        positions = portfolio.get("positions", {})
        cash = portfolio.get("cash", 0)
        total_cost = sum(p["qty"] * p["cost_price"] for p in positions.values())
        lines.append("")
        lines.append(f"总资产: {cash + total_cost:.0f}  现金: {cash:.0f}")
        if positions:
            lines.append("持仓:")
            for c, p in positions.items():
                lines.append(f"  {c} {p.get('name','')} {p['qty']}股")

    send_feishu("\n".join(lines))


def push_strategy():
    """早盘策略推送"""
    load_config()
    signal = load_signal_data()
    portfolio = load_portfolio()
    if not signal:
        print("[strategy] 无信号数据，跳过")
        return

    print("[strategy] 正在调用 Mimo LLM 生成策略...")
    prompt = build_strategy_prompt(signal, portfolio or {"cash": 0, "positions": {}})
    content = call_mimo(SYSTEM_STRATEGY, prompt)

    if content:
        data_date = signal.get("date") if signal else datetime.now().strftime("%Y-%m-%d")
        msg = f"☀️ A股今日策略 | {data_date}\n{'─'*40}\n{content}"
        send_feishu(msg)
        out = PROJECT_ROOT / "reports" / f"strategy_{data_date.replace('-','')}.txt"
        out.write_text(msg, encoding="utf-8")
        print(f"[strategy] 已保存到 {out.name}")
    else:
        fallback_strategy(signal, portfolio)


def fallback_strategy(signal: dict | None, portfolio: dict | None):
    """Mimo 不可用时的降级推送"""
    data_date = signal.get("date") if signal else datetime.now().strftime("%Y-%m-%d")
    lines = [f"☀️ A股今日策略 | {data_date}", "─" * 40]

    if signal:
        lines.append(f"市场判断: {signal.get('regime_cn','未知')}")
        lines.append(f"操作建议: {signal.get('action','')}")
        lines.append(f"建议仓位: {signal.get('position_ratio',0)*100:.0f}%")
        top = signal.get("top_stocks", [])[:5]
        if top:
            lines.append("")
            lines.append("关注个股:")
            for s in top:
                lines.append(f"  {s['code']} {s.get('name','')} score={s['score']}")

    send_feishu("\n".join(lines))


# ──────────────────────────────────────────────────────
#  CLI
# ──────────────────────────────────────────────────────

def test_webhook():
    """测试飞书 Webhook 连通性"""
    load_config()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    ok = send_feishu(f"🟢 飞书推送测试\n来自 A股量化系统\n时间: {now}")
    if ok:
        print("✅ Webhook 测试通过！")
    else:
        print("❌ Webhook 测试失败，检查 URL 或网络")


if __name__ == "__main__":
    if "--test" in sys.argv:
        test_webhook()
    elif "--review" in sys.argv:
        push_review()
    elif "--strategy" in sys.argv:
        push_strategy()
    else:
        print(__doc__)

