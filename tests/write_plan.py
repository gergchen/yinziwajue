import sys
sys.stdout.reconfigure(encoding="utf-8")

plan = """# 消息面因子系统实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为A股因子交易系统添加消息面因子（黑名单过滤+情感评分+大宗交易信号）

**Architecture:** 三个独立因子模块 + 数据管道扩展 + 选股链路集成。P0黑名单优先，P1情感次之，P2大宗交易最后。

**Tech Stack:** Python, akshare, pandas, pytest

---

## 文件结构

| 文件 | 操作 | 职责 |
|------|------|------|
| `factors/news_sentiment.py` | 新建 | P0黑名单 + P1情感因子 |
| `factors/block_trade.py` | 新建 | P2大宗交易因子 |
| `data_pipeline.py` | 修改 | 新增公告/大宗交易数据下载 |
| `config.py` | 修改 | 新增消息面关键词配置 |
| `generate_signal.py` | 修改 | 集成黑名单过滤 |
| `auto_ths_trade.py` | 修改 | 集成黑名单过滤 |
| `tests/test_news_factors.py` | 新建 | 全部测试 |

---

## Task 1: 黑名单关键词配置 (config.py)

**Files:**
- Modify: `config.py`

- [ ] **Step 1: 在config.py末尾添加黑名单关键词配置**

```python
# ============================================================
# NEWS SENTIMENT - Blacklist keywords
# ============================================================
BLACKLIST_KEYWORDS = [
    "减持", "质押", "违规", "立案", "退市", "风险警示",
    "被ST", "暂停上市", "终止上市", "立案调查",
    "行政处罚", "公开谴责", "通报批评",
]
BLACKLIST_DAYS = 30  # 公告后多少天内有效

SENTIMENT_POSITIVE = [
    "预增", "增长", "净利润增长", "中标", "签约", "合作",
    "回购", "增持", "超预期", "分红", "送转",
]
SENTIMENT_NEGATIVE = [
    "预减", "亏损", "净利润下降", "减持", "质押", "处罚",
    "退市", "被ST", "立案", "违规",
]
```

- [ ] **Step 2: 验证配置可导入**

Run: `python -c "from config import BLACKLIST_KEYWORDS; print(len(BLACKLIST_KEYWORDS))"`
Expected: `10`

---

## Task 2: 公告数据下载 (data_pipeline.py)

**Files:**
- Modify: `data_pipeline.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_news_factors.py
def test_download_announcements():
    """测试公告数据下载"""
    from data_pipeline import download_announcements
    df = download_announcements(days=7)
    assert len(df) > 0
    assert "code" in df.columns
    assert "title" in df.columns
    assert "date" in df.columns
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_news_factors.py::test_download_announcements -v`
Expected: FAIL (function not defined)

- [ ] **Step 3: 实现 download_announcements**

在 data_pipeline.py 末尾添加:

```python
def download_announcements(days=30):
    """下载近N天的全市场公告"""
    import akshare as ak
    from datetime import datetime, timedelta
    
    all_dfs = []
    for i in range(days):
        date = (datetime.now() - timedelta(days=i)).strftime("%Y%m%d")
        try:
            df = ak.stock_notice_report(symbol="全部", date=date)
            if df is not None and len(df) > 0:
                df.columns = ["code", "name", "title", "type", "date", "url"]
                all_dfs.append(df)
        except:
            continue
    
    if not all_dfs:
        return pd.DataFrame(columns=["code", "name", "title", "type", "date", "url"])
    
    result = pd.concat(all_dfs, ignore_index=True)
    result["date"] = pd.to_datetime(result["date"])
    result.to_parquet(PROJECT_ROOT / "data" / "announcements.parquet", index=False)
    return result
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_news_factors.py::test_download_announcements -v`
Expected: PASS

---

## Task 3: 黑名单因子 (factors/news_sentiment.py)

**Files:**
- Create: `factors/news_sentiment.py`
- Create: `tests/test_news_factors.py`

- [ ] **Step 1: 写失败测试**

```python
# tests/test_news_factors.py
import pandas as pd

def test_blacklist_detects_reduce():
    """减持公告应被标记为黑名单"""
    from factors.news_sentiment import AnnouncementFilter
    af = AnnouncementFilter()
    announcements = pd.DataFrame({
        "code": ["002749", "300001"],
        "title": ["002749:关于股东减持计划公告", "300001:关于中标公告"],
        "date": pd.to_datetime(["2026-06-05", "2026-06-05"]),
    })
    result = af.check_blacklist("002749", announcements)
    assert result["is_blacklisted"] == True
    assert "减持" in result["reason"]

def test_blacklist_passes_safe():
    """无风险公告应通过"""
    from factors.news_sentiment import AnnouncementFilter
    af = AnnouncementFilter()
    announcements = pd.DataFrame({
        "code": ["300001"],
        "title": ["300001:关于中标公告"],
        "date": pd.to_datetime(["2026-06-05"]),
    })
    result = af.check_blacklist("300001", announcements)
    assert result["is_blacklisted"] == False

def test_blacklist_expires_after_30_days():
    """30天后黑名单应自动解除"""
    from factors.news_sentiment import AnnouncementFilter
    af = AnnouncementFilter()
    announcements = pd.DataFrame({
        "code": ["002749"],
        "title": ["002749:关于股东减持计划公告"],
        "date": pd.to_datetime(["2026-04-01"]),  # 68天前
    })
    result = af.check_blacklist("002749", announcements)
    assert result["is_blacklisted"] == False
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_news_factors.py -v`
Expected: FAIL (module not found)

- [ ] **Step 3: 实现 AnnouncementFilter**

```python
# factors/news_sentiment.py
"""消息面因子: 黑名单过滤 + 情感评分"""
import pandas as pd
from datetime import datetime, timedelta
from config import BLACKLIST_KEYWORDS, BLACKLIST_DAYS, SENTIMENT_POSITIVE, SENTIMENT_NEGATIVE


class AnnouncementFilter:
    """P0: 公告黑名单过滤器"""
    
    def check_blacklist(self, code, announcements, today=None):
        """检查股票是否在黑名单中"""
        if today is None:
            today = datetime.now()
        
        stock_ann = announcements[announcements["code"] == code]
        if stock_ann.empty:
            return {"is_blacklisted": False, "reason": ""}
        
        for _, row in stock_ann.iterrows():
            title = str(row["title"])
            ann_date = pd.to_datetime(row["date"])
            days_ago = (today - ann_date).days
            
            if days_ago > BLACKLIST_DAYS:
                continue
            
            for kw in BLACKLIST_KEYWORDS:
                if kw in title:
                    return {
                        "is_blacklisted": True,
                        "reason": f"{kw}公告({ann_date.date()}, {days_ago}天前)",
                    }
        
        return {"is_blacklisted": False, "reason": ""}
    
    def filter_stocks(self, stock_codes, announcements, today=None):
        """批量过滤，返回安全股票列表"""
        safe = []
        blacklisted = []
        for code in stock_codes:
            result = self.check_blacklist(code, announcements, today)
            if result["is_blacklisted"]:
                blacklisted.append((code, result["reason"]))
            else:
                safe.append(code)
        return safe, blacklisted


class NewsSentimentFactor:
    """P1: 新闻情感因子"""
    
    def compute(self, code, announcements, today=None):
        """计算单只股票的情感分数 (-1 到 +1)"""
        if today is None:
            today = datetime.now()
        
        stock_ann = announcements[announcements["code"] == code]
        if stock_ann.empty:
            return 0.0
        
        score = 0.0
        count = 0
        for _, row in stock_ann.iterrows():
            title = str(row["title"])
            ann_date = pd.to_datetime(row["date"])
            days_ago = (today - ann_date).days
            
            if days_ago > 30:
                continue
            
            pos = sum(1 for kw in SENTIMENT_POSITIVE if kw in title)
            neg = sum(1 for kw in SENTIMENT_NEGATIVE if kw in title)
            score += (pos - neg)
            count += 1
        
        if count == 0:
            return 0.0
        
        return max(-1.0, min(1.0, score / count))
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_news_factors.py -v`
Expected: 3/3 PASS

---

## Task 4: 大宗交易因子 (factors/block_trade.py)

**Files:**
- Create: `factors/block_trade.py`
- Modify: `tests/test_news_factors.py`

- [ ] **Step 1: 写失败测试**

```python
def test_block_trade_discount_signal():
    """折价大宗交易应产生负信号"""
    from factors.block_trade import BlockTradeFactor
    btf = BlockTradeFactor()
    trades = pd.DataFrame({
        "证券代码": ["002749"],
        "折溢率": [-8.0],
        "成交额": [50000000],
    })
    result = btf.compute("002749", trades)
    assert result < 0

def test_block_trade_premium_signal():
    """溢价大宗交易应产生正信号"""
    from factors.block_trade import BlockTradeFactor
    btf = BlockTradeFactor()
    trades = pd.DataFrame({
        "证券代码": ["300001"],
        "折溢率": [3.0],
        "成交额": [50000000],
    })
    result = btf.compute("300001", trades)
    assert result > 0
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_news_factors.py::test_block_trade_discount_signal -v`
Expected: FAIL

- [ ] **Step 3: 实现 BlockTradeFactor**

```python
# factors/block_trade.py
"""P2: 大宗交易异动因子"""
import pandas as pd


class BlockTradeFactor:
    """大宗交易信号因子"""
    
    def compute(self, code, block_trades):
        """计算大宗交易信号 (-1 到 +1)"""
        stock_trades = block_trades[block_trades["证券代码"] == code]
        if stock_trades.empty:
            return 0.0
        
        signals = []
        for _, row in stock_trades.iterrows():
            premium = float(row.get("折溢率", 0))
            if premium < -5:
                signals.append(-0.5)  # 大幅折价 = 卖压
            elif premium < -2:
                signals.append(-0.2)  # 小幅折价
            elif premium > 2:
                signals.append(0.5)   # 溢价 = 看好
            else:
                signals.append(0.0)   # 平价
        
        return max(-1.0, min(1.0, sum(signals) / len(signals)))
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_news_factors.py -v`
Expected: 5/5 PASS

---

## Task 5: 集成到选股链路

**Files:**
- Modify: `generate_signal.py`
- Modify: `auto_ths_trade.py`

- [ ] **Step 1: 在 generate_signal.py 中添加黑名单过滤**

在选股结果排序后、输出TopN前，加入:

```python
# 消息面黑名单过滤
try:
    from factors.news_sentiment import AnnouncementFilter
    import pandas as pd
    ann_file = PROJECT_ROOT / "data" / "announcements.parquet"
    if ann_file.exists():
        announcements = pd.read_parquet(ann_file)
        af = AnnouncementFilter()
        stock_codes = [str(s["ts_code"]).split(".")[0] for s in top_stocks]
        safe, blocked = af.filter_stocks(stock_codes, announcements)
        if blocked:
            print(f"  黑名单过滤: 排除 {len(blocked)} 只")
            for code, reason in blocked:
                print(f"    - {code}: {reason}")
            top_stocks = [s for s in top_stocks 
                         if str(s["ts_code"]).split(".")[0] in safe]
except Exception as e:
    print(f"  黑名单过滤跳过: {e}")
```

- [ ] **Step 2: 在 auto_ths_trade.py 中添加相同过滤**

- [ ] **Step 3: 端到端测试**

Run: `python generate_signal.py`
Expected: 黑名单过滤日志输出

---

## Task 6: 数据下载脚本

**Files:**
- Create: `download_news_data.py`

- [ ] **Step 1: 创建下载脚本**

```python
#!/usr/bin/env python3
"""下载公告和大宗交易数据"""
import sys
sys.path.insert(0, r"d:\claude\yinziwajue")
from data_pipeline import download_announcements
import akshare as ak
import pandas as pd
from pathlib import Path

PROJECT_ROOT = Path(r"d:\claude\yinziwajue")

print("下载公告数据 (近30天)...")
ann = download_announcements(days=30)
print(f"  公告: {len(ann)} 条")

print("下载大宗交易数据...")
try:
    block = ak.stock_dzjy_mrtj()
    block.to_parquet(PROJECT_ROOT / "data" / "block_trades.parquet", index=False)
    print(f"  大宗交易: {len(block)} 条")
except Exception as e:
    print(f"  大宗交易下载失败: {e}")

print("完成")
```

- [ ] **Step 2: 运行下载**

Run: `python download_news_data.py`
Expected: 公告数据和大宗交易数据下载成功

---

## Task 7: 计划任务注册

- [ ] **Step 1: 添加每日公告更新任务**

```powershell
schtasks /create /tn "StockNewsUpdate" /tr "C:\Python314\python.exe d:\claude\yinziwajue\download_news_data.py" /sc daily /st 15:05 /f
```

---

## 验收检查清单

- [ ] 减持公告股票自动排除 (002749不再入选)
- [ ] 情感因子可计算 (-1到+1)
- [ ] 大宗交易因子可计算 (-1到+1)
- [ ] 全链路端到端测试通过
- [ ] 计划任务每天自动更新
"""

path = r"d:\claude\yinziwajue\docs\superpowers\plans\2026-06-08-news-sentiment-factor.md"
import os
os.makedirs(os.path.dirname(path), exist_ok=True)
with open(path, "w", encoding="utf-8") as f:
    f.write(plan)
print(f"Plan written: {path}")
