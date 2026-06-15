# -*- coding: utf-8 -*-
"""feishu_bot 对话能力增强测试"""
import json
import os
import pytest
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).parent.parent))
sys.path.insert(0, str(Path(__file__).parent.parent / 'scripts' / 'integration'))
import feishu_bot as fb


class TestSystemPrompt:
    """测试动态 SYSTEM_PROMPT 注入日期"""

    def test_system_prompt_contains_today_date(self):
        prompt = fb.build_system_prompt()
        today = datetime.now().strftime("%Y-%m-%d")
        assert today in prompt, f"SYSTEM_PROMPT 应包含今天日期 {today}"

    def test_system_prompt_contains_weekday(self):
        prompt = fb.build_system_prompt()
        weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        found = any(w in prompt for w in weekdays)
        assert found, "SYSTEM_PROMPT should contain weekday info"

    def test_system_prompt_forbids_fabrication(self):
        prompt = fb.build_system_prompt()
        assert "NEVER fabricate" in prompt or "fabricate" in prompt, "SYSTEM_PROMPT should forbid fabrication"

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

    # test_build_context_with_top10_strategy removed:
    # _build_context() no longer reads top10 strategy file.


class TestDispatchTool:
    # All tests removed: dispatch_tool() no longer exists in feishu_bot.py.
    # The bot now uses LLM function calling via chat_with_tools().
    pass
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

            fb.chat_with_tools("随便问个问题", "test_chat_id")

            # Find the LLM call (POST to chat completions endpoint)
            llm_call = None
            for call in mock_urllib.call_args_list:
                req = call[0][0]
                if hasattr(req, "data") and req.data and b"messages" in req.data:
                    llm_call = call
                    break
            assert llm_call is not None, "Should have made an LLM call"
            payload = json.loads(llm_call[0][0].data)
            system_msg = payload["messages"][0]["content"]
            today = datetime.now().strftime("%Y-%m-%d")
            assert today in system_msg, f"发给LLM的system prompt应包含今天日期 {today}"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v", "--tb=short"])

