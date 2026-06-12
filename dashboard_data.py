"""
dashboard_data.py — 仪表盘数据采集层
====================================================
所有函数返回结构化 dict，供 system_dashboard.py 消费
"""
import sys, json, subprocess, time
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")

import pandas as pd
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")


def get_test_results():
    """运行单元测试，返回结构化结果"""
    test_files = list((PROJECT_ROOT / "tests").glob("test_*.py"))
    results = []
    total_pass = 0
    total_fail = 0

    for tf in sorted(test_files):
        try:
            r = subprocess.run(
                ["python", str(tf)],
                capture_output=True, text=True,
                cwd=str(PROJECT_ROOT), timeout=30,
                encoding="utf-8", errors="replace"
            )
            passed = r.stdout.count("PASS:")
            failed = r.stdout.count("FAIL:")
            total = passed + failed
            results.append({
                "file": tf.name,
                "passed": passed,
                "failed": failed,
                "total": total,
                "status": "PASS" if failed == 0 else "FAIL",
                "elapsed": 0
            })
            total_pass += passed
            total_fail += failed
        except Exception as e:
            results.append({
                "file": tf.name,
                "passed": 0, "failed": 1, "total": 1,
                "status": "ERROR",
                "error": str(e)
            })
            total_fail += 1

    return {
        "total_pass": total_pass,
        "total_fail": total_fail,
        "total": total_pass + total_fail,
        "status": "PASS" if total_fail == 0 else "FAIL",
        "files": results,
        "updated": datetime.now().strftime("%H:%M:%S")
    }


def get_data_freshness():
    """检查数据文件新鲜度"""
    files = [
        ("data/raw/daily.parquet", "日线行情"),
        ("data/cache/daily_full_factors.parquet", "因子缓存"),
        ("data/announcements.parquet", "公告数据"),
        ("data/block_trades.parquet", "大宗交易"),
        ("data/raw/news_cctv.parquet", "CCTV新闻"),
    ]
    results = []
    now = datetime.now()

    for path, desc in files:
        p = PROJECT_ROOT / path
        if not p.exists():
            results.append({
                "file": path, "desc": desc,
                "status": "MISSING", "size_mb": 0, "rows": 0,
                "latest": "N/A", "age_hours": 999
            })
            continue

        mtime = datetime.fromtimestamp(p.stat().st_mtime)
        age_hours = (now - mtime).total_seconds() / 3600
        size_mb = round(p.stat().st_size / 1024 / 1024, 1)

        # 读取行数和最新日期
        rows = 0
        latest = "N/A"
        try:
            df = pd.read_parquet(p)
            rows = len(df)
            for col in ["trade_date", "date", "datetime"]:
                if col in df.columns:
                    latest = pd.to_datetime(df[col]).max().strftime("%Y-%m-%d")
                    break
        except:
            pass

        status = "OK" if age_hours < 48 else "STALE"
        results.append({
            "file": path, "desc": desc,
            "status": status, "size_mb": size_mb, "rows": rows,
            "latest": latest, "age_hours": round(age_hours, 1)
        })

    ok_count = sum(1 for r in results if r["status"] == "OK")
    return {
        "total": len(results),
        "ok": ok_count,
        "stale": len(results) - ok_count,
        "status": "PASS" if ok_count == len(results) else "WARN",
        "files": results,
        "updated": datetime.now().strftime("%H:%M:%S")
    }


def get_task_status():
    """获取定时任务状态"""
    tasks = [
        "StockSignalMorning", "StockTradeMorning",
        "StockDataUpdate", "StockNewsUpdate",
        "StockRebuildCache",
        "StockSignalAfternoon", "StockTradeAfternoon",
        "StockDailyReview", "StockFactorAttribution"
    ]
    results = []

    for task in tasks:
        try:
            r = subprocess.run(
                ["schtasks", "/query", "/tn", task, "/fo", "LIST"],
                capture_output=True, text=True, encoding="utf-8", errors="replace"
            )
            if r.returncode == 0:
                status = "Ready"
                next_run = "N/A"
                for line in r.stdout.split(chr(10)):
                    line = line.strip()
                    if "Status" in line and ":" in line:
                        parts = line.split(":", 1)
                        if len(parts) == 2:
                            status = parts[1].strip()
                    if "Next Run Time" in line and ":" in line:
                        parts = line.split(":", 1)
                        if len(parts) == 2:
                            next_run = parts[1].strip()
                results.append({
                    "name": task, "status": status,
                    "next_run": next_run
                })
            else:
                results.append({"name": task, "status": "NOT FOUND", "next_run": "N/A"})
        except Exception as e:
            results.append({"name": task, "status": "ERROR", "next_run": str(e)})

    ready_count = sum(1 for r in results if r["status"] == "Ready")
    return {
        "total": len(results),
        "ready": ready_count,
        "status": "PASS" if ready_count == len(results) else "WARN",
        "tasks": results,
        "updated": datetime.now().strftime("%H:%M:%S")
    }


def get_factor_summary():
    """获取因子摘要"""
    try:
        from config import BUY_FACTORS, SELL_FACTORS, SHORT_FACTORS, T_FACTORS
        from factors.factory import list_factors

        all_factors = list_factors()
        return {
            "total": len(all_factors),
            "buy": len(BUY_FACTORS),
            "sell": len(SELL_FACTORS),
            "short": len(SHORT_FACTORS),
            "t": len(T_FACTORS),
            "news": 3,
            "status": "PASS",
            "updated": datetime.now().strftime("%H:%M:%S")
        }
    except Exception as e:
        return {"total": 0, "status": "ERROR", "error": str(e)}


def get_paper_account():
    """获取模拟账户状态（含成本、现价、盈亏）"""
    acct_file = PROJECT_ROOT / "paper_account.json"
    if not acct_file.exists():
        return {"status": "MISSING", "cash": 0, "positions": [], "total_value": 0}

    with open(acct_file, "r", encoding="utf-8") as f:
        acct = json.load(f)

    # 获取最新价格
    prices = {}
    try:
        import urllib.request
        codes = list(acct.get("positions", {}).keys())
        if codes:
            tencent_codes = []
            for code in codes:
                prefix = "sh" if code.startswith(('6', '5')) else "sz"
                tencent_codes.append(f"{prefix}{code}")
            url = f"http://qt.gtimg.cn/q={','.join(tencent_codes)}"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = resp.read().decode("gbk")
            for line in data.strip().split(";"):
                if "~" not in line:
                    continue
                parts = line.split("~")
                if len(parts) >= 40:
                    code = parts[2]
                    close = float(parts[3]) if parts[3] else 0
                    if code and close > 0:
                        prices[code] = close
    except:
        pass

    positions = []
    total_market_value = 0
    total_cost_value = 0
    total_pnl = 0

    for code, pos in acct.get("positions", {}).items():
        qty = pos.get("qty", 0)
        cost = pos.get("cost_price", 0)
        current_price = prices.get(code, cost)  # 没有实时价就用成本价
        market_value = qty * current_price
        cost_value = qty * cost
        pnl = market_value - cost_value
        pnl_pct = (pnl / cost_value * 100) if cost_value > 0 else 0

        total_market_value += market_value
        total_cost_value += cost_value
        total_pnl += pnl

        positions.append({
            "code": code,
            "name": pos.get("name", code),
            "qty": qty,
            "cost": cost,
            "current_price": round(current_price, 2),
            "market_value": round(market_value, 2),
            "cost_value": round(cost_value, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 2),
            "buy_date": pos.get("buy_date", "")
        })

    cash = acct.get("cash", 0)
    total_value = total_market_value + cash

    return {
        "status": "OK",
        "cash": cash,
        "total_value": round(total_value, 2),
        "total_market_value": round(total_market_value, 2),
        "total_cost_value": round(total_cost_value, 2),
        "total_pnl": round(total_pnl, 2),
        "total_pnl_pct": round(total_pnl / total_cost_value * 100, 2) if total_cost_value > 0 else 0,
        "position_count": len(positions),
        "positions": positions,
        "updated": acct.get("updated", "N/A")
    }


def get_full_verify():
    """运行full_verify.py，返回结构化结果"""
    try:
        r = subprocess.run(
            ["python", "tests/full_verify.py"],
            capture_output=True, text=True,
            cwd=str(PROJECT_ROOT), timeout=60,
            encoding="utf-8", errors="replace"
        )
        output = r.stdout

        # 解析结果
        checks = []
        for line in output.split("\n"):
            if "[/8]" in line or "[/10]" in line:
                checks.append(line.strip())

        passed = "VERIFICATION PASSED" in output
        return {
            "status": "PASS" if passed else "FAIL",
            "output": output,
            "checks": checks,
            "updated": datetime.now().strftime("%H:%M:%S")
        }
    except Exception as e:
        return {"status": "ERROR", "error": str(e)}
