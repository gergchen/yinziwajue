#!/usr/bin/env python3
"""tests/test_pipelines.py — 测试早盘和盘后编排脚本"""
import sys
import json
from pathlib import Path
from unittest.mock import patch

import pytest

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


class TestRunStep:
    """Test the run_step function (shared by both pipelines)."""

    def test_success(self, tmp_path):
        script = tmp_path / "ok.py"
        script.write_text("import sys; sys.exit(0)", encoding="utf-8")
        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            assert run_step("OK", "ok.py", timeout=10) is True

    def test_failure(self, tmp_path):
        script = tmp_path / "fail.py"
        script.write_text("import sys; sys.exit(1)", encoding="utf-8")
        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            assert run_step("Fail", "fail.py", timeout=10) is False

    def test_timeout(self, tmp_path):
        script = tmp_path / "slow.py"
        script.write_text("import time; time.sleep(60)", encoding="utf-8")
        with patch("after_close_pipeline.PROJECT_ROOT", tmp_path):
            from after_close_pipeline import run_step
            assert run_step("Timeout", "slow.py", timeout=2) is False


class TestAfterClosePipeline:
    """Test the after-close pipeline orchestration."""

    def test_dry_run(self):
        from after_close_pipeline import run_pipeline
        assert run_pipeline(dry_run=True) is True

    def test_skip_data_dry_run(self):
        from after_close_pipeline import run_pipeline
        assert run_pipeline(skip_data=True, dry_run=True) is True


class TestMorningPipeline:
    """Test the morning pipeline."""

    def test_dry_run(self):
        from morning_pipeline import run_pipeline
        assert run_pipeline(dry_run=True) is True


class TestReportStatus:
    """Test status reporting."""

    def test_creates_file(self, tmp_path):
        status_file = tmp_path / "data" / "task_status.json"
        with patch("after_close_pipeline.STATUS_FILE", status_file):
            from after_close_pipeline import report_status
            report_status("TestTask", True, "ok")
        assert status_file.exists()
        data = json.loads(status_file.read_text(encoding="utf-8"))
        assert data["TestTask"]["success"] is True
        assert data["TestTask"]["detail"] == "ok"

    def test_morning_report_creates_file(self, tmp_path):
        status_file = tmp_path / "data" / "task_status.json"
        with patch("morning_pipeline.STATUS_FILE", status_file):
            from morning_pipeline import report_status
            report_status("MorningTask", False, "failed")
        assert status_file.exists()
        data = json.loads(status_file.read_text(encoding="utf-8"))
        assert data["MorningTask"]["success"] is False
