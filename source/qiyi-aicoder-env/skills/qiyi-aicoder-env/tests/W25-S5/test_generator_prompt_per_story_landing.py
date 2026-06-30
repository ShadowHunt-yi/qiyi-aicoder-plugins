"""W25-S5 — 编排 agent 提示词补强（D10/D11/D13·改 qiyi-generator.md + qiyi-orchestrator.md）。

绑 contract design_points W25-S5-DP1..DP4 + acceptance AC-S5-1。
逐项独立断言（⛔ assert X or Y 二选一禁用·W15 D1-F）：
- DP1 qiyi-generator.md 补 TDD 后必落 per-story evidence/flag 强制落盘（grep 锚 per-story）
- DP2 qiyi-orchestrator.md 补多 Story 一开始按 per-story 布局组织（grep per-story）
- DP3 qiyi-orchestrator.md 补 mv/rename 后 grep 全仓同步引用锚纪律（grep 全仓）
- DP4 qiyi-orchestrator.md 补改了 agent X 当轮 dispatch 必显式带新行为（grep 当轮）
- 三副本同步：templates/agents == 项目根 agents/ == .claude/agents/（SHA 一致）
"""
from __future__ import annotations

import hashlib
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
PROJECT_ROOT = SKILL_ROOT.parent.parent  # skills/qiyi-aicoder-env -> source/qiyi-aicoder-env

GEN_SRC = SKILL_ROOT / "templates" / "agents" / "qiyi-generator.md"
ORCH_SRC = SKILL_ROOT / "templates" / "agents" / "qiyi-orchestrator.md"

GEN_PLUGIN = PROJECT_ROOT / "agents" / "qiyi-generator.md"
ORCH_PLUGIN = PROJECT_ROOT / "agents" / "qiyi-orchestrator.md"

GEN_PROJ = PROJECT_ROOT / ".claude" / "agents" / "qiyi-generator.md"
ORCH_PROJ = PROJECT_ROOT / ".claude" / "agents" / "qiyi-orchestrator.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ── DP1 qiyi-generator.md 补 per-story 强制落盘 ───────────────────────────────
def test_generator_prompt_has_per_story_anchor():
    assert "per-story" in _read(GEN_SRC)


def test_generator_prompt_has_force_landing_discipline():
    text = _read(GEN_SRC)
    # 强制落盘语义：evidence + flag 必落 per-story 目录
    assert "强制落盘" in text


def test_generator_prompt_mentions_evidence_and_flag_per_story():
    text = _read(GEN_SRC)
    assert "evidence" in text
    assert "subagent-share" in text


# ── DP2 qiyi-orchestrator.md 多 Story 一开始按 per-story 布局 ──────────────────
def test_orchestrator_prompt_has_per_story_anchor():
    assert "per-story" in _read(ORCH_SRC)


def test_orchestrator_prompt_multistory_layout_from_start():
    text = _read(ORCH_SRC)
    assert "一开始" in text


# ── DP3 qiyi-orchestrator.md mv/rename 后 grep 全仓同步锚纪律 ──────────────────
def test_orchestrator_prompt_has_grep_whole_repo_anchor():
    assert "grep 全仓" in _read(ORCH_SRC)


def test_orchestrator_prompt_rename_sync_discipline():
    text = _read(ORCH_SRC)
    # mv/rename 后同步引用锚（拆独立断言·禁 assert X or Y）
    assert "引用锚" in text


def test_orchestrator_prompt_has_rename_keyword():
    text = _read(ORCH_SRC)
    assert "重命名" in text


def test_orchestrator_prompt_has_mv_keyword():
    text = _read(ORCH_SRC)
    assert "mv" in text


# ── DP4 qiyi-orchestrator.md 改 agent 当轮 dispatch 必显式带新行为 ─────────────
def test_orchestrator_prompt_has_current_round_anchor():
    assert "当轮" in _read(ORCH_SRC)


def test_orchestrator_prompt_current_round_explicit_behavior():
    text = _read(ORCH_SRC)
    # 当轮 dispatch 必 prompt 显式带新行为（花名册启动加载·当轮改不生效）
    assert "显式" in text


# ── 三副本同步（SHA 一致·避免使用态用旧版 + check 报漂移）──────────────────
def test_generator_three_copies_sha_identical():
    s = _sha(GEN_SRC)
    assert _sha(GEN_PLUGIN) == s
    assert _sha(GEN_PROJ) == s


def test_orchestrator_three_copies_sha_identical():
    s = _sha(ORCH_SRC)
    assert _sha(ORCH_PLUGIN) == s
    assert _sha(ORCH_PROJ) == s
