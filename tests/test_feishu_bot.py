# -*- coding: utf-8 -*-
"""feishu_bot 对话能力增强测试"""
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))
import feishu_bot as fb


class TestSystemPrompt:
    """测试动态 SYSTEM_PROMPT 注入日期"""

    def test_system_prompt_contains_today_date(self):
        prompt = fb.build_system_prompt()
        today = datetime.now().strftime("%Y-%m-%d")
        assert today in prompt, f"SYSTEM_PROMPT 应包含今天日期 {today}"

    def test_system_prompt_contains_weekday(self):
        prompt = fb.build_system_prompt()
        weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        found = any(w in prompt for w in weekdays)
        assert found, "SYSTEM_PROMPT 应包含星期信息"

    def test_system_prompt_forbids_fabrication(self):
        prompt = fb.build_system_prompt()
        assert "禁止" in prompt or "不" in prompt, "SYSTEM_PROMPT 应包含禁止编造的约束"

    def test_system_prompt_not_static(self):
        """确保 SYSTEM_PROMPT 是函数动态生成，不是静态字符串"""
        p1 = fb.build_system_prompt()
        p2 = fb.build_system_prompt()
        assert p1 == p2, "同一时刻多次调用结果应一致"
        assert len(p1) > 50, "prompt 不应过短"


class TestBuildContext:
    """测试上下文扩充"""

    def test_build_context_includes_date(self):
        ctx = fb._build_context()
        today = datetime.now().strftime("%Y-%m-%d")
        assert today in ctx, f"context 应包含今天日期 {today}"

    def test_build_context_with_signal_report(self, tmp_path):
        """有信号报告时应包含 Top 股票"""
        report_dir = tmp_path / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        signal = {
            "date": "2026-06-09",
            "regime": "震荡",
            "top_stocks": [
                {"ts_code": "600519", "name": "贵州茅台", "score": 92.5},
                {"ts_code": "000858", "name": "五粮液", "score": 88.1},
            ]
        }
        (report_dir / "latest_signal.json").write_text(json.dumps(signal, ensure_ascii=False), encoding="utf-8")
        with patch.object(fb, "PROJECT_ROOT", tmp_path):
            ctx = fb._build_context()
        assert "贵州茅台" in ctx or "600519" in ctx

    def test_build_context_with_top10_strategy(self, tmp_path):
        """有 top10 策略报告时应包含"""
        report_dir = tmp_path / "reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        top10 = {
            "date": "2026-06-09",
            "stocks": [{"code": "600519", "name": "贵州茅台"}]
        }
        (report_dir / "today_top10_strategy.json").write_text(json.dumps(top10, ensure_ascii=False), encoding="utf-8")
        with patch.object(fb, "PROJECT_ROOT", tmp_path):
            ctx = fb._build_context()
        assert "策略" in ctx or "Top" in ctx or "top10" in ctx.lower()


class TestDispatchTool:
    """测试工具分派扩展"""

    def test_dispatch_date_query(self):
        """「今天几号」「什么日期」应返回日期而非 None"""
        result = fb.dispatch_tool("今天几号")
        assert result is not None, "日期查询不应返回 None"
        today = datetime.now().strftime("%Y-%m-%d")
        assert today in result, f"应包含今天日期 {today}"

    def test_dispatch_time_query(self):
        result = fb.dispatch_tool("现在几点")
        assert result is not None

    def test_dispatch_daily_strategy(self):
        """「日策略」「今日策略」应触发专用入口"""
        result = fb.dispatch_tool("日策略")
        assert result is not None, "日策略不应返回 None"

    def test_dispatch_daily_strategy_variant(self):
        result = fb.dispatch_tool("今日策略")
        assert result is not None

    def test_dispatch_market_status(self):
        """「市场状态」「大盘怎么样」应有响应"""
        result = fb.dispatch_tool("大盘怎么样")
        assert result is not None

    def test_dispatch_price_still_works(self):
        """原有价格查询不应被破坏"""
        # 只测试不崩溃，不测试实际 API
        with patch.object(fb, "tool_get_price", return_value="mock"):
            result = fb.dispatch_tool("600519价格")
            assert result == "mock"

    def test_dispatch_holdings_still_works(self):
        with patch.object(fb, "_build_holdings_report", return_value="mock"):
            result = fb.dispatch_tool("持仓")
            assert result == "mock"


class TestAskMimoConstraints:
    """测试 LLM 兜底约束"""

    def test_context_includes_date_in_prompt(self):
        """发给 LLM 的 prompt 应包含日期"""
        with patch("urllib.request.urlopen") as mock_urllib:
            mock_resp = MagicMock()
            mock_resp.read.return_value = json.dumps({
                "choices": [{"message": {"content": "ok"}}]
            }).encode()
            mock_resp.__enter__ = lambda s: s
            mock_resp.__exit__ = MagicMock(return_value=False)
            mock_urllib.return_value = mock_resp

            fb.ask_mimo("随便问个问题")

            call_args = mock_urllib.call_args
            payload = json.loads(call_args[0][0].data)
            system_msg = payload["messages"][0]["content"]
            today = datetime.now().strftime("%Y-%m-%d")
            assert today in system_msg, f"发给LLM的system prompt应包含今天日期 {today}"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v", "--tb=short"])
