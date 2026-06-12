#!/usr/bin/env python3
"""monitor_factor_ic.py — 因子 IC 异常监控 + 飞书报警
============================================================
在收盘流水线中调用，检查所有活跃因子的 IC 状态：
  1. 连续 N 天 IC < 0 → 报警
  2. IC 均值相比历史下降 >50% → 报警
  3. 因子健康度 < 30 → 报警

结果保存到 data/factor_ic_history.json，异常时推送飞书。
============================================================
"""
import sys, os, json, warnings
from datetime import datetime
from pathlib import Path

warnings.filterwarnings("ignore")
os.chdir(Path(__file__).parent)
sys.path.insert(0, ".")

import pandas as pd
import numpy as np

from config import PARQUET_FILE, REPORTS_DIR, BUY_FACTORS
from evaluation.ic import calc_daily_ic_series, calc_ic_stats
from evaluation.factor_health import FactorHealth

# ── 配置 ──
IC_HISTORY_FILE = Path("data/factor_ic_history.json")
ROLLING_WINDOW = 20          # 滚动 IC 窗口（天）
NEGATIVE_STREAK_ALERT = 5    # 连续 IC<0 天数阈值
IC_DROP_RATIO = 0.5          # IC 均值下降比例阈值
HEALTH_SCORE_ALERT = 30      # 健康度报警阈值
LOOKBACK_DAYS = 60           # 计算 IC 的回看天数

health_scorer = FactorHealth()


def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    try:
        print(f"[{ts}] {msg}", flush=True)
    except UnicodeEncodeError:
        print(f"[{ts}] {msg.encode("utf-8", errors="replace").decode("utf-8")}", flush=True)


def load_factor_data() -> pd.DataFrame | None:
    """加载因子缓存数据"""
    if not PARQUET_FILE.exists():
        log(f"因子缓存不存在: {PARQUET_FILE}")
        return None
    log(f"加载因子缓存: {PARQUET_FILE.name}")
    df = pd.read_parquet(PARQUET_FILE)
    df = df.replace([np.inf, -np.inf], np.nan)
    if "next_return" not in df.columns and "returns" in df.columns:
        df["next_return"] = df.groupby("ts_code")["returns"].shift(-1)
    return df


def compute_ic_for_factor(df: pd.DataFrame, factor_name: str) -> dict:
    """计算单个因子的 IC 统计"""
    if factor_name not in df.columns:
        return {"status": "missing", "factor": factor_name}

    ic_series = calc_daily_ic_series(df, factor_name)
    if len(ic_series) < 5:
        return {"status": "insufficient_data", "factor": factor_name, "n_days": len(ic_series)}

    stats = calc_ic_stats(ic_series)
    health = health_scorer.score(ic_series=ic_series)

    # 最近 N 天的 IC
    recent = ic_series.tail(LOOKBACK_DAYS)
    recent_negative_streak = 0
    for v in reversed(recent.values):
        if v < 0:
            recent_negative_streak += 1
        else:
            break

    return {
        "status": "ok",
        "factor": factor_name,
        "mean_ic": round(stats["mean_ic"], 4),
        "ic_ir": round(stats["ir"], 4),
        "win_rate": round(stats["win_rate"], 4),
        "health_score": round(health, 1),
        "recent_negative_streak": recent_negative_streak,
        "recent_mean_ic": round(float(recent.mean()), 4) if len(recent) > 0 else 0,
        "n_days": len(ic_series),
        "last_date": str(ic_series.index[-1]) if len(ic_series) > 0 else "",
    }


def check_anomalies(results: list, history: dict) -> list:
    """检查异常，返回报警列表"""
    alerts = []

    for r in results:
        if r["status"] != "ok":
            continue

        factor = r["factor"]
        reason = []

        # 1. 连续 IC < 0
        if r["recent_negative_streak"] >= NEGATIVE_STREAK_ALERT:
            reason.append(f"连续{r['recent_negative_streak']}天IC<0")

        # 2. IC 均值下降 — 兼容旧格式(list)和新格式(dict)
        prev = history.get(factor, {})
        prev_mean = None
        if isinstance(prev, list) and len(prev) > 0:
            prev_mean = prev[-1].get("ic_mean_20d")
        elif isinstance(prev, dict):
            prev_mean = prev.get("mean_ic")
        if prev_mean is not None and prev_mean > 0:
            drop = (prev_mean - r["mean_ic"]) / abs(prev_mean)
            if drop > IC_DROP_RATIO:
                reason.append(f"IC均值下降{drop*100:.0f}%({prev_mean:.4f}→{r['mean_ic']:.4f})")

        # 3. 健康度低
        if r["health_score"] < HEALTH_SCORE_ALERT:
            reason.append(f"健康度仅{r['health_score']:.0f}")

        if reason:
            alerts.append({"factor": factor, "reasons": reason, "stats": r})

    return alerts


def send_feishu_alert(alerts: list):
    """通过飞书推送报警"""
    try:
        sys.path.insert(0, ".")
        from feishu_push import send_feishu, load_config
        load_config()
    except ImportError:
        log("飞书模块不可用，跳过推送")
        return

    if not alerts:
        return

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"[!] 因子IC异常报警 | {now}", "─" * 40]

    for a in alerts:
        lines.append(f"[X] {a['factor']}")
        for reason in a["reasons"]:
            lines.append(f"   • {reason}")
        s = a["stats"]
        lines.append(f"   IC={s['mean_ic']:.4f}  IR={s['ic_ir']:.2f}  健康={s['health_score']:.0f}")
        lines.append("")

    lines.append("─" * 40)
    lines.append("建议: 检查因子权重或临时降权")

    msg = "\n".join(lines)
    ok = send_feishu(msg)
    if ok:
        log("飞书报警推送成功")
    else:
        log("飞书报警推送失败")


def save_history(results: list):
    """保存 IC 历史记录（兼容旧格式list + 新格式dict）"""
    history = {}
    if IC_HISTORY_FILE.exists():
        try:
            history = json.loads(IC_HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass

    today = datetime.now().strftime("%Y-%m-%d")
    for r in results:
        if r["status"] != "ok":
            continue
        factor = r["factor"]
        entry = {
            "mean_ic": r["mean_ic"],
            "health_score": r["health_score"],
            "last_check": today,
        }
        # 旧格式是 list，转为新格式 dict
        if factor in history and isinstance(history[factor], list):
            # 取最后一条的 ic_mean_20d 作为历史基准
            if history[factor]:
                last = history[factor][-1]
                entry["prev_mean_ic"] = last.get("ic_mean_20d")
                entry["prev_health_score"] = last.get("score")
            history[factor] = entry
        elif factor not in history:
            history[factor] = entry
        else:
            history[factor].update(entry)

    IC_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    IC_HISTORY_FILE.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"IC历史已保存: {IC_HISTORY_FILE}")


def save_report(results: list, alerts: list):
    """保存监控报告"""
    today = datetime.now().strftime("%Y%m%d")
    report = {
        "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "total_factors": len(results),
        "ok_factors": sum(1 for r in results if r["status"] == "ok"),
        "alert_count": len(alerts),
        "alerts": [
            {"factor": a["factor"], "reasons": a["reasons"]}
            for a in alerts
        ],
        "details": results,
    }
    out = REPORTS_DIR / f"factor_ic_monitor_{today}.json"
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"监控报告: {out.name}")


def main():
    log("=" * 50)
    log("  因子 IC 异常监控")
    log("=" * 50)

    df = load_factor_data()
    if df is None:
        log("无法加载数据，退出")
        return 1

    # 获取所有活跃因子
    active_factors = list(BUY_FACTORS.keys())
    # 也检查数据中可用的因子
    all_cols = [c for c in df.columns if c not in [
        "ts_code", "trade_date", "open", "high", "low", "close",
        "vol", "amount", "returns", "next_return", "log_return", "vwap",
        "adj_factor", "turnover_rate",
    ]]
    # 合并活跃因子和所有可用因子
    check_factors = list(dict.fromkeys(active_factors + all_cols))

    log(f"检查 {len(check_factors)} 个因子...")

    results = []
    for factor in check_factors:
        r = compute_ic_for_factor(df, factor)
        results.append(r)

    # 加载历史
    history = {}
    if IC_HISTORY_FILE.exists():
        try:
            history = json.loads(IC_HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass

    # 检查异常
    alerts = check_anomalies(results, history)

    # 汇总
    ok_count = sum(1 for r in results if r["status"] == "ok")
    log(f"\n结果: {ok_count}/{len(results)} 因子有效, {len(alerts)} 个异常")

    if alerts:
        log("\n[!] 异常因子:")
        for a in alerts:
            log(f"  [X] {a['factor']}: {', '.join(a['reasons'])}")
        send_feishu_alert(alerts)
    else:
        log("\n[OK] 所有因子 IC 正常")

    # 保存
    save_history(results)
    save_report(results, alerts)

    return 0  # IC alerts are warnings, not failures


if __name__ == "__main__":
    sys.exit(main())





