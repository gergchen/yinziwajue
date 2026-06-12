"""tests/test_news_factors.py - 消息面因子测试"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from datetime import datetime


# === P0: Blacklist Filter Tests ===

def test_blacklist_detects_reduce():
    """reduction announcement should be blacklisted"""
    from factors.news_sentiment import AnnouncementFilter
    af = AnnouncementFilter()
    announcements = pd.DataFrame({
        "code": ["002749", "300001"],
        "title": ["002749:关于股东减持计划公告", "300001:关于中标公告"],
        "date": pd.to_datetime(["2026-06-05", "2026-06-05"]),
    })
    result = af.check_blacklist("002749", announcements)
    assert result["is_blacklisted"] == True, f"Expected blacklisted, got {result}"
    print("PASS: test_blacklist_detects_reduce")


def test_blacklist_passes_safe():
    """no-risk announcement should pass"""
    from factors.news_sentiment import AnnouncementFilter
    af = AnnouncementFilter()
    announcements = pd.DataFrame({
        "code": ["300001"],
        "title": ["300001:关于中标公告"],
        "date": pd.to_datetime(["2026-06-05"]),
    })
    result = af.check_blacklist("300001", announcements)
    assert result["is_blacklisted"] == False, f"Expected safe, got {result}"
    print("PASS: test_blacklist_passes_safe")


def test_blacklist_expires_after_30_days():
    """blacklist should expire after 30 days"""
    from factors.news_sentiment import AnnouncementFilter
    af = AnnouncementFilter()
    announcements = pd.DataFrame({
        "code": ["002749"],
        "title": ["002749:关于股东减持计划公告"],
        "date": pd.to_datetime(["2026-04-01"]),
    })
    result = af.check_blacklist("002749", announcements, today=datetime(2026, 6, 8))
    assert result["is_blacklisted"] == False, f"Expected expired, got {result}"
    print("PASS: test_blacklist_expires_after_30_days")


# === P1: Sentiment Factor Tests ===

def test_sentiment_positive():
    """positive announcement should yield positive score"""
    from factors.news_sentiment import NewsSentimentFactor
    nsf = NewsSentimentFactor()
    announcements = pd.DataFrame({
        "code": ["300001"],
        "title": ["300001:2026年半年度业绩预增公告"],
        "date": pd.to_datetime(["2026-06-05"]),
    })
    score = nsf.compute("300001", announcements)
    assert score > 0, f"Expected positive, got {score}"
    print("PASS: test_sentiment_positive")


def test_sentiment_negative():
    """negative announcement should yield negative score"""
    from factors.news_sentiment import NewsSentimentFactor
    nsf = NewsSentimentFactor()
    announcements = pd.DataFrame({
        "code": ["002749"],
        "title": ["002749:关于股东减持计划公告"],
        "date": pd.to_datetime(["2026-06-05"]),
    })
    score = nsf.compute("002749", announcements)
    assert score < 0, f"Expected negative, got {score}"
    print("PASS: test_sentiment_negative")


def test_sentiment_no_announcement():
    """no announcement should yield 0"""
    from factors.news_sentiment import NewsSentimentFactor
    nsf = NewsSentimentFactor()
    announcements = pd.DataFrame(columns=["code", "title", "date"])
    score = nsf.compute("999999", announcements)
    assert score == 0.0, f"Expected 0, got {score}"
    print("PASS: test_sentiment_no_announcement")


# === P2: Block Trade Factor Tests ===

def test_block_trade_discount():
    """discount block trade should yield negative signal"""
    from factors.block_trade import BlockTradeFactor
    btf = BlockTradeFactor()
    trades = pd.DataFrame({
        "code": ["002749"],
        "premium_pct": [-8.0],
        "amount": [50000000],
    })
    result = btf.compute("002749", trades)
    assert result < 0, f"Expected negative, got {result}"
    print("PASS: test_block_trade_discount")


def test_block_trade_premium():
    """premium block trade should yield positive signal"""
    from factors.block_trade import BlockTradeFactor
    btf = BlockTradeFactor()
    trades = pd.DataFrame({
        "code": ["300001"],
        "premium_pct": [3.0],
        "amount": [50000000],
    })
    result = btf.compute("300001", trades)
    assert result > 0, f"Expected positive, got {result}"
    print("PASS: test_block_trade_premium")


def test_block_trade_no_trades():
    """no block trades should yield 0"""
    from factors.block_trade import BlockTradeFactor
    btf = BlockTradeFactor()
    trades = pd.DataFrame(columns=["code", "premium_pct", "amount"])
    result = btf.compute("999999", trades)
    assert result == 0.0, f"Expected 0, got {result}"
    print("PASS: test_block_trade_no_trades")


if __name__ == "__main__":
    tests = [
        test_blacklist_detects_reduce,
        test_blacklist_passes_safe,
        test_blacklist_expires_after_30_days,
        test_sentiment_positive,
        test_sentiment_negative,
        test_sentiment_no_announcement,
        test_block_trade_discount,
        test_block_trade_premium,
        test_block_trade_no_trades,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except Exception as e:
            print(f"FAIL: {t.__name__}: {e}")
            failed += 1
    print(f"\n=== Results: {passed}/{passed+failed} passed ===")
