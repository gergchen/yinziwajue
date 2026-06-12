"""
download_all_market.py - 全市场 A 股下载 (pytdx, 前复权)
============================================================
使用 pytdx 下载历史数据，确保与实时行情（pytdx）复权方式一致。
所有价格均为前复权价格。
"""
import os, sys, time
import pandas as pd
from pytdx.hq import TdxHq_API
import socket

socket.setdefaulttimeout(10)

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
from config import DATA_DIR, TDX_SERVERS


def connect_tdx():
    """Connect to a working TDX server"""
    api = TdxHq_API()
    for host, port in TDX_SERVERS:
        try:
            if api.connect(host, port):
                return api
        except Exception:
            continue
    raise ConnectionError("Cannot connect to any TDX server")


def get_stock_list(api, market):
    """获取指定市场的 A 股列表"""
    stocks = []
    start = 0
    while True:
        batch = api.get_security_list(market=market, start=start)
        if not batch:
            break
        for s in batch:
            code = s["code"]
            if market == 0:  # 深市
                if code.startswith(("000", "001", "002", "003", "300", "301")):
                    stocks.append(code)
            else:  # 沪市
                if code.startswith(("600", "601", "603", "605", "688", "689")):
                    stocks.append(code)
        start += len(batch)
        if len(batch) < 1000:
            break
    return stocks


def download_market(api, stocks, market):
    """Download historical bars for a list of stocks"""
    all_dfs = []
    success = 0
    failed = 0

    for i, code in enumerate(stocks):
        try:
            bars = api.get_security_bars(9, market, code, 0, 800)
            if bars and len(bars) > 100:
                df = pd.DataFrame(bars)
                suffix = "SZ" if market == 0 else "SH"
                df["ts_code"] = f"{code}.{suffix}"
                df["trade_date"] = pd.to_datetime(df["datetime"])
                df = df[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]]
                df = df.sort_values("trade_date").drop_duplicates("trade_date").reset_index(drop=True)
                all_dfs.append(df)
                success += 1
            else:
                failed += 1
        except Exception:
            failed += 1

        if (i + 1) % 500 == 0:
            print(f"  [{i+1}/{len(stocks)}] OK={success} FAIL={failed}")

    return all_dfs, success, failed


def main():
    print("Connecting to TDX (pytdx, 前复权) ...")
    api = connect_tdx()

    sz_stocks = get_stock_list(api, 0)
    sh_stocks = get_stock_list(api, 1)
    total = len(sz_stocks) + len(sh_stocks)
    print(f"  SZ: {len(sz_stocks)} stocks, SH: {len(sh_stocks)} stocks")
    print(f"  Total: {total} stocks")

    all_dfs = []
    start_time = time.time()

    print(f"\nDownloading SZ ({len(sz_stocks)} stocks) ...")
    dfs, ok, fail = download_market(api, sz_stocks, 0)
    all_dfs.extend(dfs)
    print(f"  SZ done: OK={ok} FAIL={fail}")

    print(f"\nDownloading SH ({len(sh_stocks)} stocks) ...")
    dfs, ok2, fail2 = download_market(api, sh_stocks, 1)
    all_dfs.extend(dfs)
    print(f"  SH done: OK={ok2} FAIL={fail2}")

    api.disconnect()

    if not all_dfs:
        print("No data!")
        return

    result = pd.concat(all_dfs, ignore_index=True)
    result = result.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)
    result["returns"] = result.groupby("ts_code")["close"].pct_change()
    result["next_return"] = result.groupby("ts_code")["returns"].shift(-1)

    output_path = DATA_DIR / "daily.parquet"
    result.to_parquet(output_path, index=False)

    elapsed = time.time() - start_time
    n_stocks = result["ts_code"].nunique()
    n_rows = len(result)
    d_min = result["trade_date"].min().date()
    d_max = result["trade_date"].max().date()
    print(f"\n" + "="*60)
    print(f"  Done! {n_stocks} stocks, {n_rows:,} rows")
    print(f"  Date: {d_min} ~ {d_max}")
    print(f"  Time: {elapsed:.0f}s")
    print(f"  Source: pytdx (forward-adjusted)")
    print(f"  Saved: {output_path}")
    print("="*60)


if __name__ == "__main__":
    main()