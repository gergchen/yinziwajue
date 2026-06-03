"""
official_announcements.py - 官方公告分析模块
============================================================
数据源 (全部官方/权威):
  1. 上交所/深交所公告 (stock_notice_report)
  2. 公司财务数据 (stock_financial_abstract)
  3. 公司业绩预告 (stock_yjyg_em)

特点:
  - 只用官方数据源，不用自媒体/小道消息
  - 公告内容经过交易所审核
  - 财务数据经过审计
============================================================
"""
import akshare as ak
import pandas as pd
from datetime import datetime, timedelta


def get_official_notices(date_str=None, limit=100):
    """
    获取交易所官方公告
    
    参数:
      date_str: 日期字符串，如 "20260602"
      limit: 返回条数
    
    返回:
      list of dict: [{code, title, type, date, url}]
    """
    if date_str is None:
        date_str = datetime.now().strftime("%Y%m%d")
    
    try:
        df = ak.stock_notice_report(symbol="全部", date=date_str)
        if df is None or df.empty:
            return []
        
        results = []
        for _, row in df.head(limit).iterrows():
            code = str(row.iloc[0]) if len(row) > 0 else ""
            title = str(row.iloc[1]) if len(row) > 1 else ""
            notice_type = str(row.iloc[2]) if len(row) > 2 else ""
            notice_date = str(row.iloc[3]) if len(row) > 3 else ""
            url = str(row.iloc[5]) if len(row) > 5 else ""
            
            if code and title and title != "nan":
                results.append({
                    "code": code,
                    "title": title.strip(),
                    "type": notice_type.strip() if notice_type != "nan" else "",
                    "date": notice_date.strip() if notice_date != "nan" else "",
                    "url": url.strip() if url != "nan" else "",
                    "source": "交易所公告",
                    "credibility": 1.0,  # 最高可信度
                })
        
        return results
    except Exception as e:
        print(f"获取公告失败: {e}")
        return []


def get_financial_data(stock_code):
    """
    获取公司财务数据
    
    返回:
      dict: 最新财务指标
    """
    try:
        df = ak.stock_financial_abstract(symbol=stock_code)
        if df is None or df.empty:
            return None
        
        # 获取最新一期数据
        latest = {}
        for _, row in df.iterrows():
            indicator = str(row.iloc[1]) if len(row) > 1 else ""
            value = row.iloc[2] if len(row) > 2 else None  # 最新一期
            if indicator and value is not None:
                latest[indicator] = value
        
        return latest
    except Exception as e:
        return None


def analyze_official_announcements(stock_codes):
    """
    分析官方公告对股票的影响
    
    返回:
      dict: {code: {sentiment, signals, credibility}}
    """
    # 获取今日公告
    notices = get_official_notices()
    
    results = {}
    for code in stock_codes:
        # 筛选该股票的公告
        stock_notices = [n for n in notices if n["code"] == code]
        
        if not stock_notices:
            results[code] = {
                "sentiment": 0,
                "signals": [],
                "credibility": 0,
                "notice_count": 0,
            }
            continue
        
        # 分析公告内容
        positive_signals = []
        negative_signals = []
        
        positive_keywords = [
            "业绩预增", "净利润增长", "营收增长", "中标", "签约", "合作",
            "回购", "增持", "分红", "送转", "扭亏", "预盈"
        ]
        negative_keywords = [
            "业绩预减", "净利润下降", "营收下降", "亏损", "减持", "质押",
            "处罚", "调查", "诉讼", "担保", "风险提示", "退市"
        ]
        
        for notice in stock_notices:
            title = notice["title"]
            
            for kw in positive_keywords:
                if kw in title:
                    positive_signals.append(f"{kw}: {title[:30]}")
                    break
            
            for kw in negative_keywords:
                if kw in title:
                    negative_signals.append(f"{kw}: {title[:30]}")
                    break
        
        # 计算情感分数
        pos_count = len(positive_signals)
        neg_count = len(negative_signals)
        total = pos_count + neg_count
        
        if total == 0:
            sentiment = 0
        else:
            sentiment = (pos_count - neg_count) / total
        
        results[code] = {
            "sentiment": round(sentiment, 3),
            "positive_signals": positive_signals,
            "negative_signals": negative_signals,
            "credibility": 1.0,  # 官方公告可信度最高
            "notice_count": len(stock_notices),
        }
    
    return results


def get_sector_announcements():
    """
    获取板块相关公告
    
    返回:
      dict: {sector: {count, sentiment}}
    """
    sector_keywords = {
        "半导体": ["芯片", "半导体", "集成电路", "光刻"],
        "新能源": ["新能源", "光伏", "风电", "储能", "锂电"],
        "医药": ["医药", "创新药", "疫苗", "医疗器械"],
        "消费": ["消费", "白酒", "食品", "零售"],
        "金融": ["银行", "券商", "保险", "基金"],
        "地产": ["地产", "房地产", "楼市"],
        "科技": ["人工智能", "AI", "大模型", "机器人", "云计算"],
        "军工": ["军工", "国防", "航天", "导弹"],
    }
    
    notices = get_official_notices(limit=200)
    
    sector_stats = {}
    for sector, keywords in sector_keywords.items():
        count = 0
        sentiment = 0
        for notice in notices:
            title = notice["title"]
            for kw in keywords:
                if kw in title:
                    count += 1
                    # 简单情感分析
                    if any(p in title for p in ["增长", "利好", "中标", "合作"]):
                        sentiment += 1
                    elif any(n in title for n in ["下降", "亏损", "风险"]):
                        sentiment -= 1
                    break
        
        sector_stats[sector] = {
            "count": count,
            "sentiment": round(sentiment / max(count, 1), 3),
        }
    
    return sector_stats


if __name__ == "__main__":
    print("=" * 60)
    print("  官方公告分析")
    print("=" * 60)
    
    # 获取今日公告
    notices = get_official_notices()
    print(f"\n  今日公告: {len(notices)}条")
    
    # 板块公告统计
    sectors = get_sector_announcements()
    print(f"\n  板块公告统计:")
    for sector, info in sorted(sectors.items(), key=lambda x: -x[1]["count"]):
        if info["count"] > 0:
            print(f"    {sector}: {info['count']}条 (情感: {info['sentiment']:+.3f})")
    
    # 持仓股票公告
    import json
    with open(r"D:\claude\yinziwajue\paper_account.json", encoding="utf-8") as f:
        account = json.load(f)
    
    codes = list(account["positions"].keys())
    results = analyze_official_announcements(codes)
    
    print(f"\n  持仓股票公告:")
    for code, info in results.items():
        if info["notice_count"] > 0:
            print(f"    {code}: {info['notice_count']}条公告, 情感={info['sentiment']:+.3f}")
            for sig in info.get("positive_signals", [])[:2]:
                print(f"      利好: {sig}")
            for sig in info.get("negative_signals", [])[:2]:
                print(f"      利空: {sig}")
