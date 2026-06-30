"""W21-S3 — _clean_plugin_cache ADV-MAIN-1 双保险（路2 对抗补遗·防误删当前版）。

绑 ADV-MAIN-1（dev/subagent-share/W21-S2/reviewer-adversarial/findings.json）：
  攻击：S2 _detect_pileup 用 child.name == current_version 精确字符串相等排除当前版。
        版本号格式不一致（如 cache 目录 'v3.5.0' vs installed '3.5.0' / '3.5.0.2' / 前导零）
        → 当前版漏排进 cache_old → S3 盲删会误删当前版（灾难·当前安装版没了）。

  S3 必须三条双保险（findings.json s3_requirement）：
    ① 规范化版本号比较（非裸字符串相等·容忍 v 前缀 / 位数差）；
    ② 删前读 installed_plugins.json 确认当前安装版·当前版绝不删（⛔ 不硬编码 3.5.0/4.0.0·动态读）；
    ③ fail-closed：current_version 不确定 / 解析失败 → 不删（保护 > 清理）。

铁律（真删安全第一）：全程 tmp_path mock + monkeypatch HOME 隔离·绝不碰真实 cache。
独立断言（W15 D1-F）：禁 `assert a or b`·多判据拆独立 assert。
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
from qiyi_env_check import (  # noqa: E402
    _clean_plugin_cache,
    _installed_plugin_version,
    _normalize_version,
)


# ---------------------------------------------------------------------------
# fixture helpers
# ---------------------------------------------------------------------------

def _seed_cache(home: Path, versions: list[str]) -> Path:
    cache_root = (home / ".claude" / "plugins" / "cache"
                  / "qiyi-open" / "qiyi-aicoder-env")
    for v in versions:
        d = cache_root / v
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"# v{v}\n", encoding="utf-8")
    return cache_root


def _write_installed(home: Path, version, *, present=True, malformed=False,
                     skill_present=True) -> Path:
    """写 fake installed_plugins.json（镜像真实结构·可造各种异常态）。"""
    f = home / ".claude" / "plugins" / "installed_plugins.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    if not present:
        return f  # 不写文件（模拟 installed 缺失）
    if malformed:
        f.write_text("{ this is not valid json ", encoding="utf-8")
        return f
    plugins = {}
    if skill_present:
        plugins["qiyi-aicoder-env@qiyi-open"] = [
            {"scope": "user", "version": version,
             "installPath": str(home / "x" / str(version))}
        ]
    else:
        # 有 installed 文件但无本 skill 条目（别的 plugin 在·本 skill 不在）
        plugins["other@mkt"] = [{"version": "1.0.0"}]
    f.write_text(json.dumps({"version": 2, "plugins": plugins}), encoding="utf-8")
    return f


# ===========================================================================
# 双保险② — 动态读 installed_plugins.json 拿当前安装版（⛔ 不硬编码）
# ===========================================================================

def test_w21_s3_installed_version_dynamic_read_not_hardcoded(tmp_path, monkeypatch):
    """双保险②：_installed_plugin_version 动态读 installed_plugins.json 的真实版本。

    ⛔ 反硬编码核验：installed 写 '3.5.0'（非 UAT 文案 '4.0.0+'）→ 读回必须是 '3.5.0'。
    走 _home() → monkeypatch HOME 隔离。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))
    _write_installed(iso_home, "3.5.0")

    got = _installed_plugin_version()
    # 动态读到 installed 真实版本（非任何硬编码假设值）
    assert got == "3.5.0", f"未动态读到 installed 真实版本：{got}"


def test_w21_s3_installed_version_missing_file_returns_none(tmp_path, monkeypatch):
    """双保险③前置：installed_plugins.json 缺失 → 返回 None（交调用方 fail-closed）。"""
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))
    _write_installed(iso_home, None, present=False)

    assert _installed_plugin_version() is None, "installed 缺失应返回 None（不假设版本）"


def test_w21_s3_installed_version_malformed_returns_none(tmp_path, monkeypatch):
    """双保险③前置：installed_plugins.json 损坏（非法 JSON）→ 返回 None（解析失败不假设）。"""
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))
    _write_installed(iso_home, None, malformed=True)

    assert _installed_plugin_version() is None, "installed 损坏应返回 None（解析失败 fail-closed）"


def test_w21_s3_installed_version_skill_entry_absent_returns_none(tmp_path, monkeypatch):
    """双保险③前置：installed 有文件但无本 skill 条目 → 返回 None（本 skill 未登记不假设）。"""
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))
    _write_installed(iso_home, None, skill_present=False)

    assert _installed_plugin_version() is None, "本 skill 无 installed 条目应返回 None"


# ===========================================================================
# 双保险① — 规范化版本号比较（容忍 v 前缀 / 前导零 / 位数差）
# ===========================================================================

def test_w21_s3_normalize_version_tolerates_v_prefix():
    """双保险①：规范化容忍 'v' 前缀（'v3.5.0' 与 '3.5.0' 视为同版本）。"""
    assert _normalize_version("v3.5.0") == _normalize_version("3.5.0"), (
        "v 前缀未被规范化（ADV-MAIN-1：cache 'v3.5.0' vs installed '3.5.0' 应判同版）"
    )


def test_w21_s3_normalize_version_tolerates_leading_zero():
    """双保险①：规范化容忍前导零（'3.05.0' 与 '3.5.0' 视为同版本·逐段数值比较）。"""
    assert _normalize_version("3.05.0") == _normalize_version("3.5.0"), (
        "前导零未被规范化（ADV-MAIN-1 列举的格式漂移之一）"
    )


def test_w21_s3_normalize_version_distinguishes_real_difference():
    """双保险①：规范化不能把真不同版本判同（'3.5.0' != '3.4.0'·别保护过头漏删旧版）。"""
    assert _normalize_version("3.5.0") != _normalize_version("3.4.0"), (
        "规范化误判：真不同版本（3.5.0 vs 3.4.0）应不相等（否则旧版漏删）"
    )


# ===========================================================================
# 双保险①+② 联合 — 格式漂移时当前版仍被保护（ADV-MAIN-1 核心攻击）
# ===========================================================================

def test_w21_s3_clean_cache_protects_current_despite_format_drift(tmp_path, monkeypatch):
    """ADV-MAIN-1 核心攻击：cache 目录名格式与 installed 不一致时·当前版仍被保护。

    攻击场景：cache 目录 'v3.5.0'（带 v 前缀）+ installed '3.5.0'（无前缀）。
      若用裸字符串相等（S2 L699 语义）→ 'v3.5.0' != '3.5.0' → 当前版进 cache_old → 盲删误删当前版。
      双保险①规范化比较 + ②动态读 installed → 'v3.5.0' 规范化后 == '3.5.0' → 保护·不删。

    独立断言（拆开·禁 or）：当前版（格式漂移形态）保留 + 旧版被清。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    # cache 当前版用带 v 前缀形态（格式漂移）·旧版正常形态
    cache_root = _seed_cache(iso_home, ["v3.5.0", "3.4.0", "2.7.0"])
    # installed 当前版 = '3.5.0'（无前缀·与 cache 'v3.5.0' 格式不一致）
    _write_installed(iso_home, "3.5.0")

    # cache_old 候选含全部（模拟 S2 精确匹配把格式漂移的当前版误列入）
    candidates = [str(cache_root / v) for v in ["v3.5.0", "3.4.0", "2.7.0"]]
    cleaned = _clean_plugin_cache(candidates)

    # 独立断言①：当前版（格式漂移形态 'v3.5.0'）被保护·不删（ADV-MAIN-1 核心）
    assert (cache_root / "v3.5.0").is_dir(), (
        "格式漂移当前版 'v3.5.0' 被误删（ADV-MAIN-1 灾难·裸字符串相等的坑）"
    )
    # 独立断言②：旧版被清
    assert not (cache_root / "3.4.0").exists(), "旧版 3.4.0 未被清"
    assert not (cache_root / "2.7.0").exists(), "旧版 2.7.0 未被清"
    # 当前版不在清理回执里
    assert not any("v3.5.0" in str(x) for x in cleaned), (
        f"当前版误入清理回执：{cleaned}"
    )


# ===========================================================================
# 双保险③ — fail-closed：installed 读不到当前版 → 不盲删（保护 > 清理）
# ===========================================================================

def test_w21_s3_clean_cache_fail_closed_when_installed_missing(tmp_path, monkeypatch):
    """双保险③ fail-closed：installed_plugins.json 缺失（当前版不确定）→ 不删任何 cache。

    ADV-MAIN-1 s3_requirement③：current_version 不确定 / 解析失败 → 不删（保护 > 清理）。
    基础防护（findings：留 TODO 标 W21-S7 完整 fail-closed）·宁可不清也不误删当前版。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    cache_root = _seed_cache(iso_home, ["3.5.0", "3.4.0", "2.7.0"])
    # installed 缺失（当前版无法确认）
    _write_installed(iso_home, None, present=False)

    candidates = [str(cache_root / v) for v in ["3.5.0", "3.4.0", "2.7.0"]]
    cleaned = _clean_plugin_cache(candidates)

    # fail-closed：一个都不删（当前版不确定·宁可不清也不误删）
    assert cleaned == [], f"installed 缺失时应 fail-closed 不删·实际删了：{cleaned}"
    for v in ["3.5.0", "3.4.0", "2.7.0"]:
        assert (cache_root / v).is_dir(), (
            f"installed 缺失时 fail-closed 应保全部·{v} 被删（违反保护>清理）"
        )


def test_w21_s3_clean_cache_fail_closed_when_installed_malformed(tmp_path, monkeypatch):
    """双保险③ fail-closed：installed 损坏（解析失败）→ 不删任何 cache。"""
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    cache_root = _seed_cache(iso_home, ["3.5.0", "3.4.0"])
    _write_installed(iso_home, None, malformed=True)

    candidates = [str(cache_root / v) for v in ["3.5.0", "3.4.0"]]
    cleaned = _clean_plugin_cache(candidates)

    assert cleaned == [], f"installed 损坏时应 fail-closed 不删·实际删了：{cleaned}"
    assert (cache_root / "3.5.0").is_dir(), "fail-closed 应保当前版"
    assert (cache_root / "3.4.0").is_dir(), "fail-closed 应保旧版（解析失败宁可不清）"


def test_w21_s3_clean_cache_normal_path_clears_old_keeps_current(tmp_path, monkeypatch):
    """正常路径（installed 可读·格式一致）：清旧版·保当前版（双保险不误伤正常清理）。

    独立断言：当前版保留 + 旧版被清（验双保险不过度保护致旧版漏删）。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    cache_root = _seed_cache(iso_home, ["3.5.0", "3.4.0", "2.8.0", "2.7.0"])
    _write_installed(iso_home, "3.5.0")

    candidates = [str(cache_root / v) for v in ["3.5.0", "3.4.0", "2.8.0", "2.7.0"]]
    cleaned = _clean_plugin_cache(candidates)

    # 独立断言①：当前版保留
    assert (cache_root / "3.5.0").is_dir(), "正常路径当前版被误删"
    # 独立断言②：3 个旧版全清
    for v in ["3.4.0", "2.8.0", "2.7.0"]:
        assert not (cache_root / v).exists(), f"正常路径旧版未清：{v}"
    assert len(cleaned) == 3, f"正常路径清理数不对（期望 3 旧版）：{cleaned}"
