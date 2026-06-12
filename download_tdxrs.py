"""
download_tdxrs.py - 下载 A 股行情数据 (pytdx, 前复权)
============================================================
"""
import os
import sys
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import DATA_DIR

STOCKS = [
    ("000001", 0), ("000002", 0), ("000333", 0), ("000568", 0),
    ("000651", 0), ("000725", 0), ("000858", 0), ("002230", 0),
    ("002415", 0), ("002594", 0), ("300015", 0), ("300059", 0),
    ("300750", 0), ("300760", 0),
    ("600000", 1), ("600009", 1), ("600016", 1), ("600028", 1),
    ("600030", 1), ("600036", 1), ("600048", 1), ("600050", 1),
    ("600104", 1), ("600276", 1), ("600309", 1), ("600519", 1),
    ("600585", 1), ("600690", 1), ("600745", 1), ("600887", 1),
    ("600900", 1), ("601012", 1), ("601088", 1), ("601166", 1),
    ("601318", 1), ("601398", 1), ("601628", 1), ("601668", 1),
    ("601857", 1), ("601888", 1), ("601899", 1), ("601919", 1),
    ("601985", 1), ("601988", 1), ("603259", 1), ("603288", 1),
    ("603501", 1), ("603799", 1), ("603986", 1),
]


def download_all():
    from pytdx.hq import TdxHq_API
    import socket
    socket.setdefaulttimeout(10)

    print(f"Downloading {len(STOCKS)} stocks via pytdx (forward-adjusted) ...")
    api = TdxHq_API()
    from config import TDX_SERVERS
    connected = False
    for host, port in TDX_SERVERS:
        try:
            if api.connect(host, port):
                connected = True
                break
        except Exception:
            continue
    if not connected:
        print("Cannot connect to TDX server")
        return

    all_dfs = []

    for code, market in STOCKS:
        try:
            bars = api.get_security_bars(9, market, code, 0, 800)
            if not bars:
                continue

            df = pd.DataFrame(bars)
            df["ts_code"] = f"{code}.{'SZ' if market == 0 else 'SH'}"
            df["trade_date"] = pd.to_datetime(df["datetime"])
            df = df[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount"]]
            df = df.sort_values("trade_date").drop_duplicates("trade_date").reset_index(drop=True)
            all_dfs.append(df)
            print(f"  [OK] {code}: {len(df)} bars")
        except Exception as e:
            print(f"  [ERR] {code}: {e}")

    api.disconnect()

    if not all_dfs:
        print("No data!")
        return

    result = pd.concat(all_dfs, ignore_index=True)
    result = result.sort_values(["ts_code", "trade_date"]).reset_index(drop=True)

    # 计算收益率列
    result["returns"] = result.groupby("ts_code")["close"].pct_change()
    result["next_return"] = result.groupby("ts_code")["returns"].shift(-1)

    output_path = DATA_DIR / "daily.parquet"
    result.to_parquet(output_path, index=False)

    print(f"\n{'='*60}")
    print(f"  Done! {len(result):,} rows, {result['ts_code'].nunique()} stocks")
    print(f"  Date: {result['trade_date'].min().date()} ~ {result['trade_date'].max().date()}")
    print(f"  Saved: {output_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    download_all()
