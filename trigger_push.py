#!/usr/bin/env python3
"""trigger_push.py — 触发市场认知引擎推送服务
====================================================
通过调用 localhost:8005 的 API 触发推送。
无需直接调 LLM 或飞书，全部由市场认知引擎后端处理。

用法:
  python trigger_push.py review      → 收盘复盘
  python trigger_push.py strategy    → 早盘策略
====================================================
"""
import sys, json, urllib.request, urllib.error

API_BASE = "http://127.0.0.1:8005"


def trigger(endpoint: str) -> bool:
    url = f"{API_BASE}/api/push/{endpoint}"
    try:
        req = urllib.request.Request(url, method="POST", headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            result = json.loads(resp.read())
            print(f"结果: {result}")
            return result.get("status") in ("ok", "fallback")
    except urllib.error.URLError as e:
        print(f"API 调用失败: {e}")
        return False


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("review", "strategy"):
        print(__doc__)
        sys.exit(1)
    ok = trigger(sys.argv[1])
    sys.exit(0 if ok else 1)
