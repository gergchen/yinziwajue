#!/usr/bin/env python3
"""
fix_close_prices.py -- 三源投票收盘价修正
====================================================
数据源：腾讯(主) > 新浪(校验) > 东财(可选)
任意源失败不阻塞，2/3一致即可确定收盘价

用法:
    python fix_close_prices.py              # 修正最新一天
    python fix_close_prices.py --all        # 修正全部数据
    python fix_close_prices.py --check      # 只检查不修正
"""
import sys, json, argparse, time
sys.path.insert(0, r"d:\claude\yinziwajue")
sys.stdout.reconfigure(encoding="utf-8")

import pandas as pd
import numpy as np
import urllib.request
from pathlib import Path
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")
DATA_FILE = PROJECT_ROOT / "data" / "raw" / "daily.parquet"
LOG_FILE = PROJECT_ROOT / "reports" / "fix_close.log"


def log(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except:
        pass


# ============================================================
# 数据源适配器
# ============================================================

def fetch_tencent(codes):
    """腾讯财经：批量获取，最快最稳"""
    result = {}
    tencent_codes = []
    for code in codes:
        prefix = "sh" if code.startswith(('6', '5')) else "sz"
        tencent_codes.append(f"{prefix}{code}")

    batch_size = 500
    for i in range(0, len(tencent_codes), batch_size):
        batch = tencent_codes[i:i+batch_size]
        url = f"http://qt.gtimg.cn/q={','.join(batch)}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read().decode("gbk")
            for line in data.strip().split(";"):
                if "~" not in line:
                    continue
                parts = line.split("~")
                if len(parts) < 40:
                    continue
                code = parts[2]
                close = float(parts[3]) if parts[3] else 0
                vol = int(parts[36]) if parts[36] else 0
                if code and close > 0:
                    result[code] = {"close": close, "vol": vol}
        except Exception as e:
            log(f"[WARN] 腾讯批次失败: {e}")
    return result


def fetch_sina(codes):
    """新浪财经：批量获取，备用校验"""
    result = {}
    sina_codes = []
    for code in codes:
        prefix = "sh" if code.startswith(('6', '5')) else "sz"
        sina_codes.append(f"{prefix}{code}")

    batch_size = 500
    for i in range(0, len(sina_codes), batch_size):
        batch = sina_codes[i:i+batch_size]
        url = f"http://hq.sinajs.cn/list={','.join(batch)}"
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0",
                "Referer": "http://finance.sina.com.cn"
            })
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = resp.read().decode("gbk")
            for line in data.strip().split("\n"):
                if "=" not in line:
                    continue
                parts = line.split('"')[1].split(",")
                if len(parts) < 10:
                    continue
                code_part = line.split("=")[0].split("_")[-1]
                code = code_part[2:]
                close = float(parts[3]) if parts[3] else 0
                vol = int(parts[8]) if parts[8] else 0
                if code and close > 0:
                    result[code] = {"close": close, "vol": vol}
        except Exception as e:
            log(f"[WARN] 新浪批次失败: {e}")
    return result


def fetch_eastmoney_batch(codes):
    """东方财富：批量获取（全市场一次请求）"""
    result = {}
    url = ("http://push2.eastmoney.com/api/qt/clist/get?"
           "pn=1&pz=6000&po=1&np=1&ut=bd1d9ddb04089700cf9c27f6f7426281"
           "&fltt=2&invt=2&fid=f3&fs=m:0+t:6,m:0+t:80,m:1+t:2,m:1+t:23"
           "&fields=f2,f5,f12,f14")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for item in data.get("data", {}).get("diff", []):
            code = item.get("f12", "")
            close = item.get("f2")
            vol = item.get("f5", 0)
            if code and close and close != "-" and float(close) > 0:
                result[code] = {"close": float(close), "vol": int(vol) if vol and vol != "-" else 0}
    except Exception as e:
        log(f"[WARN] 东方财富批量失败: {e}")
    return result


# ============================================================
# 三源投票核心
# ============================================================

def three_source_vote(tencent, sina, eastmoney, codes):
    """三源投票确定收盘价
    规则：
    1. 至少2源一致（偏差<0.1%）→ 取一致值
    2. 3源都不一致 → 取中位数
    3. 只有1源有值 → 用该值
    4. 全无 → 跳过
    """
    merged = {}
    stats = {"three_agree": 0, "two_agree": 0, "median": 0, "single": 0, "skip": 0}

    for code in codes:
        sources = []
        if code in tencent and tencent[code]["vol"] > 0:
            sources.append(("tencent", tencent[code]["close"]))
        if code in sina and sina[code]["vol"] > 0:
            sources.append(("sina", sina[code]["close"]))
        if code in eastmoney and eastmoney[code]["vol"] > 0:
            sources.append(("eastmoney", eastmoney[code]["close"]))

        if not sources:
            stats["skip"] += 1
            continue

        if len(sources) == 1:
            merged[code] = {"close": sources[0][1], "source": sources[0][0]}
            stats["single"] += 1
            continue

        # 检查一致性
        closes = [s[1] for s in sources]
        names = [s[0] for s in sources]

        # 两两比较
        agreements = []
        for i in range(len(closes)):
            for j in range(i+1, len(closes)):
                diff = abs(closes[i] - closes[j]) / max(closes[i], closes[j])
                if diff < 0.001:  # 偏差<0.1%视为一致
                    agreements.append((i, j))

        if len(agreements) >= 1:
            # 有至少一对一致
            if len(sources) == 3 and len(agreements) == 3:
                # 三源全部一致
                merged[code] = {"close": closes[0], "source": "three_agree"}
                stats["three_agree"] += 1
            else:
                # 两源一致，取一致对的均值
                best_pair = agreements[0]
                avg_close = (closes[best_pair[0]] + closes[best_pair[1]]) / 2
                src_name = f"{names[best_pair[0]]}+{names[best_pair[1]]}"
                merged[code] = {"close": avg_close, "source": src_name}
                stats["two_agree"] += 1
        else:
            # 全不一致，取中位数
            sorted_closes = sorted(zip(names, closes), key=lambda x: x[1])
            median_idx = len(sorted_closes) // 2
            merged[code] = {"close": sorted_closes[median_idx][1], "source": "median"}
            stats["median"] += 1

    return merged, stats


# ============================================================
# 主逻辑
# ============================================================

def fix_close_prices(date_str=None, check_only=False, fix_all=False):
    """修正收盘价主逻辑"""
    log("=" * 55)
    log("三源投票收盘价修正 开始")
    log("=" * 55)

    t0 = time.time()

    # 加载数据
    df = pd.read_parquet(DATA_FILE)
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df["code"] = df["ts_code"].str.split(".").str[0]

    # 确定日期
    if fix_all:
        dates = sorted(df["trade_date"].unique())
        log(f"修正全部: {len(dates)} 天")
    elif date_str:
        dates = [pd.to_datetime(date_str)]
    else:
        dates = [df["trade_date"].max()]
        log(f"修正日期: {dates[0].date()}")

    all_codes = df["code"].unique().tolist()
    log(f"股票数: {len(all_codes)}")

    # 并行拉取三源
    log("\n[1/3] 并行拉取三源...")
    with ThreadPoolExecutor(max_workers=3) as executor:
        futures = {
            executor.submit(fetch_tencent, all_codes): "tencent",
            executor.submit(fetch_sina, all_codes): "sina",
            executor.submit(fetch_eastmoney_batch, all_codes): "eastmoney",
        }
        results = {}
        for future in as_completed(futures):
            name = futures[future]
            try:
                results[name] = future.result()
                log(f"  {name}: {len(results[name])} 只")
            except Exception as e:
                log(f"  {name}: 失败 ({e})")
                results[name] = {}

    # 三源投票
    log("\n[2/3] 三源投票...")
    close_data, vote_stats = three_source_vote(
        results.get("tencent", {}),
        results.get("sina", {}),
        results.get("eastmoney", {}),
        all_codes
    )
    log(f"  三源一致: {vote_stats['three_agree']}")
    log(f"  两源一致: {vote_stats['two_agree']}")
    log(f"  取中位数: {vote_stats['median']}")
    log(f"  单源可用: {vote_stats['single']}")
    log(f"  跳过: {vote_stats['skip']}")

    # 修正
    log("\n[3/3] 修正数据...")
    total_fixed = 0
    total_checked = 0
    warnings = []

    for target_date in dates:
        day_mask = df["trade_date"] == target_date
        day_data = df[day_mask]

        if day_data.empty:
            continue

        fixed = 0
        checked = 0

        for idx, row in day_data.iterrows():
            code = row["code"]
            if code not in close_data:
                continue

            # 跳过停牌
            if close_data[code].get("vol", 0) == 0:
                continue

            checked += 1
            tdx_close = row["close"]
            api_close = close_data[code]["close"]

            if tdx_close > 0:
                diff_pct = abs(tdx_close - api_close) / tdx_close * 100
            else:
                diff_pct = 0

            if diff_pct > 0.5:
                if not check_only:
                    df.at[idx, "close"] = api_close
                fixed += 1
                if diff_pct > 3:
                    src = close_data[code]["source"]
                    warnings.append(f"  {code}: TDX={tdx_close:.2f} -> {src}={api_close:.2f} ({diff_pct:.1f}%)")

        log(f"  {target_date.date()}: 检查={checked}, 修正={fixed}")
        if checked > 0:
            log(f"  偏差率: {fixed/checked*100:.1f}%")
        total_fixed += fixed
        total_checked += checked

    # 保存
    if not check_only and total_fixed > 0:
        df = df.drop(columns=["code"])
        df.to_parquet(DATA_FILE, index=False)
        log(f"\n[OK] 已保存: {DATA_FILE}")

    # 告警
    for w in warnings[:10]:
        log(w)
    if len(warnings) > 10:
        log(f"  ... 还有 {len(warnings)-10} 个")

    elapsed = time.time() - t0
    log(f"\n{'='*55}")
    log(f"完成: 检查={total_checked}, 修正={total_fixed}, 耗时={elapsed:.1f}s")
    log(f"{'='*55}")

    return {"checked": total_checked, "fixed": total_fixed, "warnings": warnings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="三源投票收盘价修正")
    parser.add_argument("--all", action="store_true", help="修正全部")
    parser.add_argument("--date", type=str, default=None, help="指定日期")
    parser.add_argument("--check", action="store_true", help="只检查")
    args = parser.parse_args()

    fix_close_prices(date_str=args.date, check_only=args.check, fix_all=args.all)
