"""W25-S3 — 工件目录协议权威源 templates/pack/artifact-layout.md（D8=A 独立正本 / D9=D per-W）。

绑 contract W25-S3-DP1（独立权威源文件）+ DP2（两套目录树 + per-W 隔离）+ DP3（六 agent IO 表）+ AC-S3-1。
逐项独立断言（⛔ assert X or Y 禁用）。
"""
from __future__ import annotations

from pathlib import Path

LAYOUT = (
    Path(__file__).resolve().parent.parent.parent
    / "templates" / "pack" / "artifact-layout.md"
)


def _read() -> str:
    return LAYOUT.read_text(encoding="utf-8")


# ── DP1 独立权威源文件存在 ───────────────────────────────────────────────────
def test_artifact_layout_file_exists():
    assert LAYOUT.is_file()


def test_artifact_layout_name():
    assert LAYOUT.name == "artifact-layout.md"


# ── DP2 两套目录树 + per-W 隔离 ──────────────────────────────────────────────
def test_artifact_layout_has_dev_repo_tree():
    # 场景 A 开发仓（自举）目录树
    text = _read()
    assert "开发仓" in text


def test_artifact_layout_has_business_project_tree():
    # 场景 B 业务项目目录树
    assert "业务项目" in _read()


def test_artifact_layout_has_per_w_subfolder():
    # per-W 子文件夹隔离 dev/{W}/
    text = _read()
    assert "per-W" in text
    assert "dev/{W}" in text


def test_artifact_layout_has_subagent_share():
    # 协同区 subagent-share/{story}/（contract grep 锚 DP2）
    assert "subagent-share" in _read()


# ── DP3 六 agent IO 表 + 分界 ────────────────────────────────────────────────
def test_artifact_layout_has_six_agent_io_table():
    text = _read()
    for agent in ("Planner", "Generator", "Evaluator", "Reviewer", "Orchestrator", "Deployer"):
        assert agent in text


def test_artifact_layout_has_io_columns():
    # IO 表含「读 / 写」动作列
    text = _read()
    assert "读" in text
    assert "写" in text


def test_artifact_layout_has_tests_story_code_root_exception():
    # tests/{story}/ 留 code-root 例外（per-W vs 共享区分界·contract grep per-W DP3 命门）
    text = _read()
    assert "tests/{story}" in text
    assert "code-root" in text


# ── round2 封质疑：per-W check/repair 不对称声明（heal-on-demand·不进 check 是有意为之）──
def test_artifact_layout_declares_per_w_heal_on_demand():
    # per-W 是开发临时产物·heal-on-demand 建（呼应 check/repair 判据同步教训·防误判遗漏）
    assert "heal-on-demand" in _read()


def test_artifact_layout_declares_per_w_not_in_mode_check():
    # per-W 不进 --mode check 体检是有意为之（非 check/repair 判据遗漏）
    text = _read()
    assert "--mode check" in text
    assert "有意为之" in text


# ── AC-S3-1 综合（逐项独立断言聚合）─────────────────────────────────────────
def test_artifact_layout_six_agent_io():
    text = _read()
    assert LAYOUT.is_file()
    assert "开发仓" in text
    assert "业务项目" in text
    assert "dev/{W}" in text
    assert "subagent-share" in text
    for agent in ("Planner", "Generator", "Evaluator", "Reviewer", "Orchestrator", "Deployer"):
        assert agent in text
    assert "tests/{story}" in text
