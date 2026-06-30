"""W25-S4 — per-W 子文件夹隔离接线（heal 建 dev/{W}/ 骨架 + artifact_root=dev/{W}）。

绑 contract W25-S4-DP1（heal 建 dev/{W}/ per-W 骨架）+ DP2（artifact_root=dev/{W}）+ AC-S4-1。
D9=D 源头消除覆盖：每个 W 一个自包含 dev/{W}/·历史 W 留底不被覆盖。
逐项独立断言（⛔ assert X or Y 禁用）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as ec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    PER_W_SKELETON_SUBDIRS,
    per_w_artifact_root,
    read_active_w,
    repair_per_w_skeleton,
)


# ── DP2 artifact_root=dev/{W}（per-W 隔离接线·DEFAULT_ARTIFACT_ROOT 默认 dev → dev/{W}）──
def test_per_w_artifact_root_value():
    # artifact_root 传 dev/{W}（如 dev/W25）
    assert per_w_artifact_root("W25") == Path("dev") / "W25"


def test_per_w_artifact_root_based_on_default():
    # 基于 DEFAULT_ARTIFACT_ROOT（"dev"）·非硬编码字面
    assert per_w_artifact_root("W99") == Path(ec.DEFAULT_ARTIFACT_ROOT) / "W99"


def test_per_w_artifact_root_string_form():
    # 字符串形式含 dev/{W} 锚（contract grep artifact_root + dev/{W}）
    assert str(per_w_artifact_root("W25")) == "dev/W25"


# ── DP1 heal 建 dev/{W}/ per-W 骨架 ──────────────────────────────────────────
def test_per_w_skeleton_root_built(tmp_path):
    repair_per_w_skeleton(tmp_path, "W25")
    assert (tmp_path / "dev" / "W25").is_dir()


def test_per_w_skeleton_subagent_share_built(tmp_path):
    repair_per_w_skeleton(tmp_path, "W25")
    assert (tmp_path / "dev" / "W25" / "subagent-share").is_dir()


def test_per_w_skeleton_docs_built(tmp_path):
    repair_per_w_skeleton(tmp_path, "W25")
    assert (tmp_path / "dev" / "W25" / "docs").is_dir()


def test_per_w_skeleton_uat_built(tmp_path):
    repair_per_w_skeleton(tmp_path, "W25")
    assert (tmp_path / "dev" / "W25" / "uat").is_dir()


def test_per_w_skeleton_all_subdirs_built(tmp_path):
    """全 PER_W_SKELETON_SUBDIRS 子结构建出（逐项独立断言·遍历但每项单独 assert）。"""
    repair_per_w_skeleton(tmp_path, "W25")
    w_root = tmp_path / "dev" / "W25"
    for sub in PER_W_SKELETON_SUBDIRS:
        assert (w_root / sub).is_dir(), f"per-W 子结构缺 {sub}"


def test_per_w_skeleton_subdirs_include_contract_stories_sprint(tmp_path):
    # contract/stories/sprint-status 子结构（D9 per-W 自包含·逐项独立断言）
    assert "contract" in PER_W_SKELETON_SUBDIRS
    assert "stories" in PER_W_SKELETON_SUBDIRS
    assert "sprint-status" in PER_W_SKELETON_SUBDIRS


# ── DP1 幂等：重复跑不抛、历史 W 留底不被覆盖（D9 源头消除覆盖）──────────────────
def test_per_w_skeleton_idempotent(tmp_path):
    repair_per_w_skeleton(tmp_path, "W25")
    sentinel = tmp_path / "dev" / "W25" / "docs" / "keep.md"
    sentinel.write_text("KEEP", encoding="utf-8")
    repair_per_w_skeleton(tmp_path, "W25")  # 二次跑
    assert sentinel.read_text(encoding="utf-8") == "KEEP"


def test_per_w_skeleton_historical_w_not_overwritten(tmp_path):
    """建 dev/W25/ 不碰 dev/W24/（per-W 隔离·历史 W 留底）。"""
    old = tmp_path / "dev" / "W24" / "docs"
    old.mkdir(parents=True)
    (old / "old.md").write_text("OLD-W24-ARTIFACT", encoding="utf-8")
    repair_per_w_skeleton(tmp_path, "W25")
    assert (old / "old.md").read_text(encoding="utf-8") == "OLD-W24-ARTIFACT"


def test_per_w_skeleton_returns_item_repaired(tmp_path):
    r = repair_per_w_skeleton(tmp_path, "W25")
    assert r["status"] == "ok"
    assert r["item"] == "per_w_skeleton"


# ── DP1 read_active_w 来源 .rfc-approved STORY=（heal 据此定位 per-W）──────────
def test_read_active_w_from_rfc_approved(tmp_path):
    (tmp_path / ".rfc-approved").write_text(
        "RFC_URL=x\nSCENE=S3\nSTORY=W25\n", encoding="utf-8")
    assert read_active_w(tmp_path) == "W25"


def test_read_active_w_missing_file_returns_empty(tmp_path):
    # fail-soft：无 .rfc-approved → ""（heal 软跳过 per-W·不阻塞）
    assert read_active_w(tmp_path) == ""


def test_read_active_w_missing_story_field_returns_empty(tmp_path):
    (tmp_path / ".rfc-approved").write_text("RFC_URL=x\nSCENE=S3\n", encoding="utf-8")
    assert read_active_w(tmp_path) == ""


def test_read_active_w_crlf_and_whitespace(tmp_path):
    (tmp_path / ".rfc-approved").write_text(
        "RFC_URL=x\r\nSTORY= W25 \r\n", encoding="utf-8")
    assert read_active_w(tmp_path) == "W25"


# ── round2 接线集成：per-W heal 接 run_repair 主路径步骤 5b 真生效（W17-S1 同类·防接线断裂）──
@pytest.fixture
def biz_project_with_active_w(tmp_path, monkeypatch):
    """业务项目根（非自指）+ .rfc-approved STORY=W25·隔离 fake HOME 不污染 host 全局。"""
    root = tmp_path / "biz-proj"
    root.mkdir()
    (root / "SKILL.md").write_text("# skill", encoding="utf-8")
    (root / "selftest.py").write_text("# selftest", encoding="utf-8")
    (root / "checks").mkdir()
    (root / "templates").mkdir()
    (root / ".gitignore").write_text("dev/\n", encoding="utf-8")
    (root / ".rfc-approved").write_text(
        "RFC_URL=x\nSCENE=S3\nSTORY=W25\n", encoding="utf-8")
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    return root


def test_run_repair_builds_per_w_skeleton_step5b(biz_project_with_active_w):
    """run_repair 主路径步骤 5b：读 .rfc-approved STORY=W25 → 建 dev/W25/ per-W 骨架（真接线）。"""
    ec.run_repair(biz_project_with_active_w)
    w_root = biz_project_with_active_w / "dev" / "W25"
    assert w_root.is_dir()
    assert (w_root / "subagent-share").is_dir()


def test_run_repair_per_w_all_subdirs_step5b(biz_project_with_active_w):
    """步骤 5b 建出全 PER_W_SKELETON_SUBDIRS（逐项独立断言·接线不丢子结构）。"""
    ec.run_repair(biz_project_with_active_w)
    w_root = biz_project_with_active_w / "dev" / "W25"
    for sub in PER_W_SKELETON_SUBDIRS:
        assert (w_root / sub).is_dir(), f"步骤 5b 接线后 per-W 缺 {sub}"


def test_run_repair_no_active_w_skips_per_w_step5b(tmp_path, monkeypatch):
    """fail-soft：无 .rfc-approved（无活跃 W）→ 步骤 5b 软跳过·不建 dev/{W}/·不阻塞（一级 dev/ 仍建）。"""
    root = tmp_path / "biz-proj"
    root.mkdir()
    (root / "SKILL.md").write_text("# skill", encoding="utf-8")
    (root / "selftest.py").write_text("# selftest", encoding="utf-8")
    (root / "checks").mkdir()
    (root / "templates").mkdir()
    (root / ".gitignore").write_text("dev/\n", encoding="utf-8")
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    ec.run_repair(root)
    # 一级 dev/ 骨架仍建（步骤 5 不受 5b 软跳过影响）
    assert (root / "dev").is_dir()
    # 无活跃 W → 不建任何 dev/W*/ per-W 子文件夹
    per_w_dirs = [p for p in (root / "dev").iterdir()
                  if p.is_dir() and p.name.startswith("W")]
    assert per_w_dirs == []


# ── round2 防御：read_active_w 加 ^W\d+$ 格式校验（拒非法/陈旧 W·防路径穿越）──────────
def test_read_active_w_valid_format_accepted(tmp_path):
    (tmp_path / ".rfc-approved").write_text("STORY=W25\n", encoding="utf-8")
    assert read_active_w(tmp_path) == "W25"


def test_read_active_w_rejects_path_traversal(tmp_path):
    """陈旧/恶意 STORY 含路径穿越 → 拒绝返回 ""（防 mkdir ../ 逃逸 per-W 隔离）。"""
    (tmp_path / ".rfc-approved").write_text("STORY=../../etc\n", encoding="utf-8")
    assert read_active_w(tmp_path) == ""


def test_read_active_w_rejects_non_w_prefix(tmp_path):
    """非 W 前缀（如 EPIC-3 / 裸数字）→ 拒绝（W 命名空间专属·防陈旧取错）。"""
    (tmp_path / ".rfc-approved").write_text("STORY=EPIC-3\n", encoding="utf-8")
    assert read_active_w(tmp_path) == ""


def test_read_active_w_rejects_w_with_suffix(tmp_path):
    """W25-S1（带子任务后缀）非合法 per-W 锚（per-W 锚 = 纯 W\\d+）→ 拒绝。"""
    (tmp_path / ".rfc-approved").write_text("STORY=W25-S1\n", encoding="utf-8")
    assert read_active_w(tmp_path) == ""


def test_read_active_w_rejects_empty_w(tmp_path):
    """STORY=W（无数字）→ 拒绝（^W\\d+$ 要求至少一位数字）。"""
    (tmp_path / ".rfc-approved").write_text("STORY=W\n", encoding="utf-8")
    assert read_active_w(tmp_path) == ""


# ── AC-S4-1 综合（独立断言：骨架建出 + artifact_root 值 dev/{W}）──────────────
def test_per_w_subfolder_artifact_root(tmp_path):
    # 骨架建出
    repair_per_w_skeleton(tmp_path, "W25")
    assert (tmp_path / "dev" / "W25").is_dir()
    assert (tmp_path / "dev" / "W25" / "subagent-share").is_dir()
    # artifact_root 值 dev/{W}
    assert str(per_w_artifact_root("W25")) == "dev/W25"
