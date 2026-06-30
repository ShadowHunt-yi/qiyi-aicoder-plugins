"""W21-S3 round2 — _clean_plugin_cache 双保险加固（probe T3 缺口）。

主 agent 双保险独立 probe（dev/subagent-share/W21-S3/evaluator/probe_double_insurance.py）T3 暴露缺口：
installed 非规范版本（3.5.0-rc1）→ _installed_plugin_version 读到非 None·但 _normalize_version 返 None
→ _same_version 永远 False → 当前版漏保护被删（current≠None 不触发原 ③fail-closed）。
round2 加固：current 规范化失败也 fail-closed。

铁律：⛔ assert X or Y 二选一禁用（W15 D1-F）；tmp_path + monkeypatch HOME 隔离。
"""
from __future__ import annotations

import sys
from pathlib import Path

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402


def _seed(tmp_path, monkeypatch, installed_version, cache_versions):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    plugins = tmp_path / "home" / ".claude" / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "installed_plugins.json").write_text(
        '{"version":2,"plugins":{"qiyi-aicoder-env@qiyi-open":[{"version":"'
        + installed_version + '"}]}}',
        encoding="utf-8",
    )
    cache = plugins / "cache" / "qiyi-open" / "qiyi-aicoder-env"
    cache.mkdir(parents=True)
    paths = []
    for v in cache_versions:
        (cache / v).mkdir()
        paths.append(cache / v)
    return paths


def test_w21_s3_round2_noncanonical_installed_failclosed(tmp_path, monkeypatch):
    """installed 版本非规范（3.5.0-rc1·_normalize_version None）→ fail-closed 不删任何 cache
    （防当前版漏保护被删·probe T3 缺口加固）。"""
    cur, old = _seed(tmp_path, monkeypatch, "3.5.0-rc1", ["3.5.0-rc1", "3.4.0"])
    cleaned = sec._clean_plugin_cache([cur, old])
    assert cleaned == []     # fail-closed 一个不删（独立断言）
    assert cur.exists()      # 当前版保留（独立断言·核心：不再被误删）
    assert old.exists()      # fail-closed 代价：无法确认当前版时旧版也不删（保护>清理·独立断言）


def test_w21_s3_round2_canonical_installed_still_cleans(tmp_path, monkeypatch):
    """回归保护：installed 规范（3.5.0）时加固不影响正常清理——当前版保护 + 旧版仍清。"""
    cur, old = _seed(tmp_path, monkeypatch, "3.5.0", ["3.5.0", "3.4.0"])
    cleaned = {Path(p).name for p in sec._clean_plugin_cache([cur, old])}
    assert "3.4.0" in cleaned       # 旧版仍清（加固不影响正常·独立断言）
    assert "3.5.0" not in cleaned   # 当前版保护（独立断言）
    assert cur.exists()             # 当前版目录真保留（独立断言）
