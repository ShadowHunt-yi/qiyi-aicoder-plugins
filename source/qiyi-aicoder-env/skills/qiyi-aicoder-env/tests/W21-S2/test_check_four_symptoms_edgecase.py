"""W21-S2 对抗 + edgecase 补遗（路2 subagent parse-fail → 主 agent 补）。

路2 对抗 subagent parse-fail 无产出（落盘前中断）→ 主 agent 补对抗 + edgecase。
独立性：攻 generator 写的 _detect_*（非主 agent 自写）+ Evaluator 已 9 PASS 双证兜底。
核心攻击：S2 误诊会不会误导 S3 误删（删当前版 / 删活 agent / 删源）。

铁律：⛔ assert X or Y 二选一禁用（W15 D1-F）；tmp_path 隔离。
"""
from __future__ import annotations

import sys
from pathlib import Path

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

from qiyi_env_check import (  # noqa: E402
    _detect_pileup,
    _detect_orphan_residual,
    _detect_redundant,
    check_four_symptoms,
)


# ══ _detect_pileup current_version 排除（核心：误诊 → S3 误删当前版）══════════════
def test_w21_s2_edge_pileup_current_version_exact_match_excluded(tmp_path):
    """current_version 精确匹配 cache 目录名 → 排除（保护·当前版不进 cache_old）。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "3.5.0").mkdir()
    (cache / "3.4.0").mkdir()
    r = _detect_pileup(plugin_cache_root=cache, current_version="3.5.0")
    names = {p.name for p in r["cache_old"]}
    assert "3.5.0" not in names   # 当前版排除（独立断言）
    assert "3.4.0" in names       # 旧版算堆积（独立断言）


def test_w21_s2_edge_pileup_version_format_mismatch_current_not_excluded(tmp_path):
    """⚠️ S2→S3 风险固化：current_version 与 cache 目录名格式不一致（"3.5.0" vs "v3.5.0"）
    → 精确字符串匹配下当前版**不被排除**·进 cache_old。

    这是 S2 诊断语义（_detect_pileup 只做 child.name==current_version 精确匹配）·非 S2 bug；
    真正保护当前版的双保险责任在 **S3**（删 cache_old 前须规范化版本号 + 读 installed 确认·
    见 W21-S3 dispatch 要求）。本测试固化此边界·防 S3 盲删 cache_old 误删当前版。
    """
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "v3.5.0").mkdir()  # 带 v 前缀·与 current "3.5.0" 格式不一致
    r = _detect_pileup(plugin_cache_root=cache, current_version="3.5.0")
    names = {p.name for p in r["cache_old"]}
    assert "v3.5.0" in names   # 格式不一致 → 当前版漏排（S3 须双保险·非 S2 bug）


def test_w21_s2_edge_pileup_current_none_all_candidates(tmp_path):
    """current_version=None → 全版本算候选堆积（S2 诊断语义·当前版保护交 S3）。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "3.5.0").mkdir()
    (cache / "3.4.0").mkdir()
    r = _detect_pileup(plugin_cache_root=cache, current_version=None)
    assert len(r["cache_old"]) == 2   # 全候选


def test_w21_s2_edge_pileup_malformed_version_dir_is_candidate(tmp_path):
    """畸形版本号目录（非 x.y.z）也算候选（S2 不挑格式·全报 S3 判处置）。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "garbage-dir").mkdir()
    (cache / "3.5.0").mkdir()
    r = _detect_pileup(plugin_cache_root=cache, current_version="3.5.0")
    names = {p.name for p in r["cache_old"]}
    assert "garbage-dir" in names   # 畸形也报（当前版 3.5.0 排除）
    assert "3.5.0" not in names


def test_w21_s2_edge_pileup_missing_cache_failsafe(tmp_path):
    """cache 根不存在 → fail-safe 空·不崩（保护 > 报告·§1.7）。"""
    r = _detect_pileup(plugin_cache_root=tmp_path / "nonexist", current_version="3.5.0")
    assert r["cache_old"] == []


# ══ _detect_orphan_residual denylist 边界（防 S3 误删活 agent）═══════════════════
def test_w21_s2_edge_orphan_active_agent_not_flagged(tmp_path):
    """denylist 外活 sky-* agent（qiyi-generator）不误判废弃（防 S3 误删活 agent·W19 簇B 教训）。"""
    d = tmp_path / "agents"
    d.mkdir()
    (d / "qiyi-generator.md").write_text("# active agent", encoding="utf-8")        # denylist 外
    (d / "sky-agent-watchdog.md").write_text("# orphan", encoding="utf-8")          # denylist 内
    r = _detect_orphan_residual(d)
    assert "sky-agent-watchdog.md" in r    # denylist 内废弃被标（独立断言）
    assert "qiyi-generator.md" not in r     # denylist 外活 agent 绝不标（独立断言·防泛删）


# ══ _detect_redundant 不算源（防 S3 删唯一源）═══════════════════════════════════
def test_w21_s2_edge_redundant_single_source_not_flagged(tmp_path):
    """单处副本（权威源一份）→ 非冗余（len==1·防 S3 把唯一源当冗余删）。"""
    d1 = tmp_path / "a"
    d1.mkdir()
    (d1 / "x.md").write_text("src", encoding="utf-8")
    r = _detect_redundant("x.md", [d1, tmp_path / "b"])   # b 无副本
    assert len(r) == 1   # 单源·调用方据 len>1 判冗余·此处不触发


# ══ check_four_symptoms 目录异常 fail-safe ═════════════════════════════════════
def test_w21_s2_edge_check_missing_dirs_failsafe(tmp_path, monkeypatch):
    """项目级/全局级目录全不存在 → 扫描 fail-safe 不崩·返回结构完整（两处覆盖标记在）。"""
    monkeypatch.setenv("HOME", str(tmp_path / "iso_home"))   # 隔离全局 + cache 根
    proj = tmp_path / "biz"
    proj.mkdir()   # 空项目·无 .claude/.sky
    r = check_four_symptoms(
        proj,
        src_agents=tmp_path / "src",          # 不存在源
        agents_target=tmp_path / "glob_agents",  # 不存在全局
    )
    assert r["scanned_scopes"] == ["project", "global"]   # 结构完整（独立断言）
    assert "pileup" in r                                   # 不崩（独立断言）
