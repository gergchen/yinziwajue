# News Sentiment Factor Implementation Plan

> For agentic workers: Use superpowers:executing-plans to implement task-by-task.

**Goal:** Add news sentiment factors (blacklist + sentiment + block trade) to A-share factor trading system

**Architecture:** Three factor modules + data pipeline extension + signal integration

**Tech Stack:** Python, akshare, pandas, pytest

---

## File Structure

| File | Action | Responsibility |
|------|--------|---------------|
| factors/news_sentiment.py | Create | P0 blacklist + P1 sentiment factor |
| factors/block_trade.py | Create | P2 block trade factor |
| data_pipeline.py | Modify | Add announcement/block trade download |
| config.py | Modify | Add news keywords config |
| generate_signal.py | Modify | Integrate blacklist filter |
| auto_ths_trade.py | Modify | Integrate blacklist filter |
| tests/test_news_factors.py | Create | All tests |

---

## Task 1: Blacklist Keywords Config (config.py)

**Files:** Modify config.py

- [ ] Step 1: Add blacklist keywords to config.py
- [ ] Step 2: Verify config importable

## Task 2: Announcement Data Download (data_pipeline.py)

**Files:** Modify data_pipeline.py, Create tests/test_news_factors.py

- [ ] Step 1: Write failing test for download_announcements
- [ ] Step 2: Run test to verify failure
- [ ] Step 3: Implement download_announcements
- [ ] Step 4: Run test to verify pass

## Task 3: Blacklist Factor (factors/news_sentiment.py)

**Files:** Create factors/news_sentiment.py

- [ ] Step 1: Write 3 failing tests (detect reduce, pass safe, expire 30 days)
- [ ] Step 2: Run tests to verify failure
- [ ] Step 3: Implement AnnouncementFilter class
- [ ] Step 4: Run tests to verify pass (3/3)

## Task 4: Sentiment Factor (factors/news_sentiment.py)

**Files:** Modify factors/news_sentiment.py

- [ ] Step 1: Write failing test for sentiment scoring
- [ ] Step 2: Run test to verify failure
- [ ] Step 3: Implement NewsSentimentFactor class
- [ ] Step 4: Run test to verify pass

## Task 5: Block Trade Factor (factors/block_trade.py)

**Files:** Create factors/block_trade.py

- [ ] Step 1: Write 2 failing tests (discount signal, premium signal)
- [ ] Step 2: Run tests to verify failure
- [ ] Step 3: Implement BlockTradeFactor class
- [ ] Step 4: Run tests to verify pass

## Task 6: Signal Integration

**Files:** Modify generate_signal.py, Modify auto_ths_trade.py

- [ ] Step 1: Add blacklist filter to generate_signal.py
- [ ] Step 2: Add blacklist filter to auto_ths_trade.py
- [ ] Step 3: End-to-end test

## Task 7: Data Download Script

**Files:** Create download_news_data.py

- [ ] Step 1: Create download script
- [ ] Step 2: Run download (30 days announcements + block trades)

## Task 8: Scheduled Task

- [ ] Step 1: Register daily news update task (15:05)

---

## Acceptance Criteria

- [ ] Stocks with reduction announcements auto-excluded (002749 filtered)
- [ ] Sentiment factor computable (-1 to +1)
- [ ] Block trade factor computable (-1 to +1)
- [ ] End-to-end test passes
- [ ] Daily auto-update scheduled
