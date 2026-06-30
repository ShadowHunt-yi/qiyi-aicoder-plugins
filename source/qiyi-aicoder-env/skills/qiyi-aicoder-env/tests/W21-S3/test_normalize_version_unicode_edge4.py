"""W21-S3 round2 簇 2 · EDGE-4 — _normalize_version 对 Unicode 数字不崩（fail-closed None）。

绑 reviewer-edgecase EDGE-4：Python `'²'.isdigit()`==True 但 `int('²')` 抛 ValueError·
_normalize_version L871 旧判据 `if not p.isdigit()` 放行 Unicode 数字段 → L873 `int(p)` 无 try
→ 异常穿透到 repair_four_treatments 整体崩·违背本函数 docstring「非法格式 → None」契约。

修复（簇 2）：判据加 `or not p.isascii()`·非 ASCII 数字段（²/① 等上标/带圈/全角）统一走 fail-closed None。

铁律（W15 D1-F）：禁 `assert a or b`·多判据拆独立 assert。
隔离：tmp_path + monkeypatch HOME·绝不碰真实 ~/.claude/plugins。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import _clean_plugin_cache, _normalize_version  # noqa: E402


# ---------------------------------------------------------------------------
# EDGE-4 ①：_normalize_version 对 Unicode 数字段返 None（不抛 ValueError）
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bad", ["3.²", "①.0", "²", "3.5.①", "v2.³.0"])
def test_normalize_version_unicode_digit_returns_none_not_raise(bad):
    """EDGE-4 ①：含 Unicode 数字段（isdigit()=True 但 int() 抛）→ 返 None·不穿透异常。

    旧实现 L871 `if not p.isdigit()` 放行 ² → `int('²')` 抛 ValueError 穿透崩。
    修复后非 ASCII 数字段统一 fail-closed None（契约：非法格式 → None）。
    """
    # 前置：确认这些段确实是 isdigit()=True 的 Unicode 数字（攻击成立的根因）
    assert "²".isdigit() is True, "前置：'²'.isdigit() 应为 True（攻击根因）"
    assert "②".isdigit() is True, "前置：'②'.isdigit() 应为 True"

    # 核心断言：不抛异常 + 返 None（fail-closed）
    result = _normalize_version(bad)  # 旧实现这里会抛 ValueError → 测试红
    assert result is None, f"Unicode 数字版本应 fail-closed 返 None：{bad!r} → {result!r}"


def test_normalize_version_ascii_still_parses_ok():
    """回归护栏：纯 ASCII 数字版本仍正常解析（修复别误伤合法路径）。"""
    assert _normalize_version("3.5.0") == (3, 5, 0)
    assert _normalize_version("v3.05.0") == (3, 5, 0)  # 去 v 前缀 + 消前导零
    assert _normalize_version("2.5.0.2") == (2, 5, 0, 2)


# ---------------------------------------------------------------------------
# EDGE-4 ②：_clean_plugin_cache 对含 Unicode 数字形态的 current 走 fail-closed 不崩
# ---------------------------------------------------------------------------

def _write_installed_plugins(home: Path, version: str) -> Path:
    """隔离 HOME 写 fake installed_plugins.json（version 可为非规范形态·测 fail-closed）。"""
    f = home / ".claude" / "plugins" / "installed_plugins.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "version": 2,
        "plugins": {
            "qiyi-aicoder-env@qiyi-open": [
                {"scope": "user", "installPath": str(home), "version": version}
            ]
        },
    }
    f.write_text(json.dumps(data), encoding="utf-8")
    return f


def _seed_cache(home: Path, versions) -> Path:
    cache_root = (home / ".claude" / "plugins" / "cache"
                  / "qiyi-open" / "qiyi-aicoder-env")
    for v in versions:
        d = cache_root / v
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"# v{v}\n", encoding="utf-8")
    return cache_root


def test_clean_plugin_cache_current_unicode_version_failclosed_not_crash(tmp_path, monkeypatch):
    """EDGE-4 ②：installed current 含 Unicode 数字（如 '3.²'）→ _normalize_version 返 None
    → _clean_plugin_cache 走 fail-closed 返 []·不崩·不删任何 cache（保护 > 清理）。

    旧链路：current='3.²' → _normalize_version 在 int('²') 抛 ValueError 穿透 → 整体崩。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    versions = ["3.4.0", "3.5.0"]
    cache_root = _seed_cache(iso_home, versions)
    # current 写成 Unicode 数字形态（非规范·应 fail-closed）
    _write_installed_plugins(iso_home, "3.²")

    cache_old = [str(cache_root / v) for v in versions]
    cleaned = _clean_plugin_cache(cache_old)  # 旧实现抛 ValueError → 红

    # fail-closed：不删任何 cache（current 非规范无法可靠比较 → 保护）
    assert cleaned == [], f"current 非规范应 fail-closed 不删·实得清理回执：{cleaned}"
    # 两版本 cache 目录都还在（没被误删）
    for v in versions:
        assert (cache_root / v).is_dir(), f"fail-closed 下 cache 不应被删：{v}"


def test_clean_plugin_cache_cache_dir_unicode_name_not_crash(tmp_path, monkeypatch):
    """EDGE-4 ②补：cache_old 清单含 Unicode 数字目录名（如 '3.①'）→ _same_version 比对该名
    走 fail-closed False·不崩·该非法名目录按非当前版处置（删）·当前版仍保护。

    验证 _same_version → _normalize_version 对 cache 目录名也不被 int(Unicode) 击穿。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    versions = ["3.①", "3.4.0", "3.5.0"]  # 含 Unicode 数字目录名 + 旧版 + 当前版
    cache_root = _seed_cache(iso_home, versions)
    _write_installed_plugins(iso_home, "3.5.0")  # current 规范

    cache_old = [str(cache_root / v) for v in versions]
    cleaned = _clean_plugin_cache(cache_old)  # 旧实现遇 '3.①' 比对时抛 ValueError → 红

    # 当前版保护（绝不删）
    assert (cache_root / "3.5.0").is_dir(), "当前版被误删"
    # 旧版被清
    assert not (cache_root / "3.4.0").exists(), "旧版 3.4.0 未被清"
    # Unicode 名目录：_same_version 对它 fail-closed False（非当前版）→ 被清（不崩）
    assert not (cache_root / "3.①").exists(), "Unicode 名目录应按非当前版被清（不崩）"
    assert str(cache_root / "3.5.0") not in cleaned, "当前版不应入清理回执"
