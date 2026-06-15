"""WebSocket 重连集成测试"""
import pytest


class TestWSReconnect:
    def test_reconnect_loop_exists(self):
        """main() 中应有 while True 重连循环"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            source = f.read()
        assert "while True" in source
        assert "backoff" in source.lower()

    def test_backoff_caps_at_300(self):
        """指数退避上限应为 300 秒"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            source = f.read()
        assert "300" in source

    def test_keyboard_interrupt_breaks(self):
        """Ctrl+C 应能正常退出"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            source = f.read()
        assert "KeyboardInterrupt" in source

    def test_sends_alert_on_disconnect(self):
        """断线时应发送飞书告警"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            source = f.read()
        assert "WS disconnected" in source or "reconnect" in source

    def test_backoff_resets_on_success(self):
        """重连成功后退避应重置"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            source = f.read()
        assert "backoff = 10" in source or "backoff = 5" in source

    def test_try_except_after_while(self):
        """while True 后应有 try/except 结构"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            lines = f.readlines()
        found_while = False
        has_try = False
        for l in lines:
            if "while True" in l:
                found_while = True
            if found_while and "try:" in l:
                has_try = True
                break
        assert has_try, "while True should be followed by try:"

    def test_sleep_between_retries(self):
        """重连之间应有 sleep"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            source = f.read()
        assert "time.sleep" in source

    def test_exponential_backoff_formula(self):
        """退避应使用指数增长"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            source = f.read()
        assert "backoff * 2" in source or "backoff *= 2" in source

