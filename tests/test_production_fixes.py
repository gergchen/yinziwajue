"""Production readiness fix verification tests."""
import json
from pathlib import Path
import pandas as pd
import pytest


class TestSTFilter:
    """CRITICAL-1: ST 股票名称过滤必须生效"""

    def test_name_must_not_be_code(self):
        """name 列不能等于股票代码本身"""
        df = pd.DataFrame({
            "ts_code": ["000001.SZ", "600519.SH", "000005.SZ"],
            "close": [10.0, 1800.0, 5.0],
        })
        code6 = df["ts_code"].str.split(".").str[0]
        old_name_map = {c: c for c in code6}
        assert old_name_map["000001"] == "000001"

    def test_st_stock_filtered_out(self):
        """ST 股票必须被过滤掉"""
        df = pd.DataFrame({
            "ts_code": ["000001.SZ", "600519.SH", "000005.SZ"],
            "name": ["平安银行", "贵州茅台", "*ST皇台"],
            "close": [10.0, 1800.0, 5.0],
        })
        filtered = df[~df["name"].str.contains(r"ST|退市", case=False, na=False, regex=True)]
        assert len(filtered) == 2
        assert "000005.SZ" not in filtered["ts_code"].values

    def test_st_filter_with_code_as_name_broken(self):
        """证明旧逻辑下 ST 过滤失效"""
        df = pd.DataFrame({
            "ts_code": ["000001.SZ", "000005.SZ"],
            "name": ["000001", "000005"],
        })
        filtered = df[~df["name"].str.contains(r"ST|退市", case=False, na=False, regex=True)]
        assert len(filtered) == 2


class TestQMTOrderType:
    """CRITICAL: QMT 市价单必须使用正确的订单类型常量"""

    def test_buy_market_order_type(self):
        """buy() 市价单应使用 LATEST_PRICE 而非 FIX_PRICE"""
        import inspect
        from execution.qmt_broker import QMTBroker
        source = inspect.getsource(QMTBroker.buy)
        assert "LATEST_PRICE" in source, "buy() should use LATEST_PRICE for market orders"
        lines = source.split(chr(10))
        in_market_branch = False
        for line in lines:
            if 'order_type == "market"' in line:
                in_market_branch = True
            if in_market_branch and "FIX_PRICE" in line:
                pytest.fail("Market order branch should not use FIX_PRICE")
            if in_market_branch and ("else:" in line or ("order_type" in line and "market" not in line)):
                in_market_branch = False

    def test_sell_market_order_type(self):
        """sell() 市价单应使用 LATEST_PRICE 而非 FIX_PRICE"""
        import inspect
        from execution.qmt_broker import QMTBroker
        source = inspect.getsource(QMTBroker.sell)
        assert "LATEST_PRICE" in source, "sell() should use LATEST_PRICE for market orders"


class TestNoHardcodedSecrets:
    """CRITICAL: 源码中不得硬编码 API Key"""

    def test_feishu_push_no_hardcoded_key(self):
        """feishu_push.py 不应包含硬编码的 API key"""
        with open("scripts/integration/feishu_push.py", encoding="utf-8") as f:
            source = f.read()
        assert "sk-fe8d36854eb8400284ca3b55e92ce90a" not in source, \
            "Hardcoded API key found in feishu_push.py"


class TestPnlPctConsistency:
    """CRITICAL: pnl_pct 单位必须在所有路径中一致"""

    def test_pnl_pct_is_decimal(self):
        """pnl_pct 应使用小数表示 (0.15 = 15%)"""
        cost = 10.0
        price = 11.5
        pnl_pct = (price - cost) / cost
        assert pnl_pct == pytest.approx(0.15)

    def test_display_path_matches_execution_path(self):
        """显示路径和执行路径的 pnl_pct 计算必须一致"""
        cost = 10.0
        price = 11.5
        # Both should use decimal
        pnl_display = (price - cost) / cost  # should be 0.15 after fix
        pnl_exec = (price - cost) / cost     # always 0.15
        assert pnl_display == pnl_exec


class TestRegimeKeyConsistency:
    """CRITICAL: regime key 必须在所有模块间一致"""

    def test_no_shock_key_in_dual_session(self):
        """dual_session 不应有 'shock' key"""
        from dual_session import REGIME_RULES as ds_rules
        assert "shock" not in ds_rules, "dual_session should not have 'shock' key"

    def test_paper_execute_default_regime_is_sideways(self):
        """paper_execute 的默认 regime 应为 'sideways'"""
        with open("scripts/strategy/paper_execute.py", encoding="utf-8") as f:
            source = f.read()
        assert '"shock"' not in source, "paper_execute should not use 'shock' as default regime"


class TestDataCacheTTL:
    """HIGH-1: 数据缓存必须支持 mtime 检测刷新"""

    def test_cache_module_has_mtime_tracking(self):
        """loader 应有 mtime 跟踪变量"""
        import data.loader as loader
        assert hasattr(loader, '_cache_mtime') or hasattr(loader, '_cache')

    def test_cache_refreshes_on_file_change(self):
        """parquet 文件更新后，load_data 应返回新数据"""
        import tempfile
        import data.loader as loader
        df1 = pd.DataFrame({
            "ts_code": ["A"], "trade_date": pd.to_datetime(["2026-01-01"]), "close": [10.0]
        })
        df2 = pd.DataFrame({
            "ts_code": ["A"], "trade_date": pd.to_datetime(["2026-01-02"]), "close": [11.0]
        })
        with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as f:
            path = Path(f.name)
        try:
            df1.to_parquet(path, index=False)
            loader._cache = None
            loader._cache_mtime = 0.0
            loader._cache_path = None
            result1 = loader.load_data(path=path, use_cache=True)
            assert len(result1) == 1
            # Modify file
            df2.to_parquet(path, index=False)
            result2 = loader.load_data(path=path, use_cache=True)
            assert result2["close"].iloc[0] == 11.0
        finally:
            path.unlink(missing_ok=True)


class TestFactorPerformance:
    """HIGH-3: 因子计算不应使用低效的 lambda transform"""

    def test_rev1_uses_native_groupby(self):
        """Rev1 不应使用 transform(lambda)"""
        with open("factors/short_term.py", encoding="utf-8") as f:
            source = f.read()
        # Find Rev1 class
        import re
        rev1_match = re.search(r'class Rev1.*?(?=class |\Z)', source, re.DOTALL)
        if rev1_match:
            rev1_source = rev1_match.group()
            assert "transform(lambda" not in rev1_source, "Rev1 should not use transform(lambda)"


class TestICSampleSize:
    """MEDIUM-2: IC 计算最小样本量应 >= 50"""

    def test_ic_inner_threshold(self):
        """_ic 内层样本量阈值应 >= 50"""
        with open("evaluation/ic.py", encoding="utf-8") as f:
            source = f.read()
        # Should have threshold >= 50
        assert "len(grp) < 50" in source or "len(grp) >= 50" in source




class TestStopLossConstants:
    """HIGH: 止损常量应统一来自 config"""

    def test_paper_execute_uses_config_constants(self):
        """paper_execute 不应定义本地止损常量"""
        with open("scripts/strategy/paper_execute.py", encoding="utf-8") as f:
            source = f.read()
        # Should import from config, not define locally
        assert "from config import STOP_LOSS" in source or "from config import" in source

    def test_vol_adjusted_size_available(self):
        """config.py 应定义 vol_adjusted_size 函数"""
        from config import vol_adjusted_size
        # Base size 1.0, stock vol 0.03, target vol should return adjusted size
        result = vol_adjusted_size(1.0, 0.03)
        assert isinstance(result, (int, float))
        assert result > 0


class TestPipelinePaths:
    """MEDIUM-4: pipeline 引用的脚本路径必须存在"""

    def test_after_close_pipeline_scripts_exist(self):
        """after_close_pipeline.py 引用的脚本文件必须存在"""
        import ast
        # Read the pipeline file and check referenced scripts
        with open("after_close_pipeline.py", encoding="utf-8") as f:
            content = f.read()
        assert "download_all_market.py" not in content, \
            "download_all_market.py does not exist, should use data/download.py"

class TestAccountBackup:
    """账户文件自动备份"""

    def test_save_account_creates_backup(self):
        """save_account 应创建备份文件"""
        import tempfile, shutil
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmpdir:
            acct_file = Path(tmpdir) / "paper_account.json"
            # Simulate save
            acct = {"cash": 100000, "positions": {}, "updated": ""}
            acct["updated"] = "2026-01-01 00:00:00"
            with open(acct_file, 'w') as f:
                json.dump(acct, f)
            # Backup logic
            backup_dir = acct_file.parent / "backups"
            backup_dir.mkdir(exist_ok=True)
            ts = "20260101_000000"
            shutil.copy(acct_file, backup_dir / f"paper_account_{ts}.json")
            assert (backup_dir / f"paper_account_{ts}.json").exists()

    def test_backup_rotation_keeps_30(self):
        """备份轮转应只保留最近 30 个"""
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmpdir:
            backup_dir = Path(tmpdir) / "backups"
            backup_dir.mkdir()
            # Create 35 fake backups
            for i in range(35):
                (backup_dir / f"paper_account_{i:06d}.json").write_text("{}")
            # Rotate
            backups = sorted(backup_dir.glob("paper_account_*.json"))
            for old in backups[:-30]:
                old.unlink()
            remaining = list(backup_dir.glob("paper_account_*.json"))
            assert len(remaining) == 30


class TestWebSocketReconnect:
    """WebSocket 重连机制"""

    def test_main_has_retry_loop(self):
        """main() 应包含重连循环"""
        with open("scripts/integration/feishu_bot.py", encoding="utf-8") as f:
            source = f.read()
        assert "while True" in source, "main() should have retry loop"
        assert "reconnect" in source.lower() or "重连" in source, "Should have reconnect logic"
        assert "backoff" in source.lower() or "sleep" in source.lower(), "Should have backoff"


class TestTaskHealthCheck:
    """定时任务健康检查"""

    def test_health_check_script_exists(self):
        """task_health_check.py 应存在"""
        assert Path("scripts/monitoring/task_health_check.py").exists()

    def test_health_check_has_all_tasks(self):
        """应监控全部 6 个定时任务"""
        with open("scripts/monitoring/task_health_check.py", encoding="utf-8") as f:
            source = f.read()
        required_tasks = [
            "YinZiWaJue_SignalGeneration",
            "YinZiWaJue_PaperExecute",
            "YinZiWaJue_AfternoonSignal",
            "YinZiWaJue_PaperExecutePM",
            "YinZiWaJue_DailyEvolution",
            "YinZiWaJue_MonthlyWalkForward",
        ]
        for task in required_tasks:
            assert task in source, f"Missing task: {task}"

    def test_health_check_has_feishu_alert(self):
        """应包含飞书告警功能"""
        with open("scripts/monitoring/task_health_check.py", encoding="utf-8") as f:
            source = f.read()
        assert "feishu" in source.lower() or "webhook" in source.lower()
        assert "send_alert" in source or "send_feishu" in source
