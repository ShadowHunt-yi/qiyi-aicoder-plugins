"""W24-S4（需求1·D11=A/D12=A）— 语义层 qiyi-planner-reviewer.md + orchestrator 接线结构断言。

机械绑 contract.yaml design_points::W24-S4-DP3/DP4/DP5（name: qiyi-planner-reviewer /
5 维度语义评 / qiyi-planner-check 接线）+ uat/W24-S4.md AC-S4-8~12。

agent 提示词 body 走 §6 D3「方案 d」：结构正确性靠 pytest（语义行为靠运行实例 + Reviewer）。
agent 三副本字节一致（templates/agents/ 源 + plugin 根 agents/ + 项目级 .claude/agents/）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert。
路径定位：本 test 在 tests/W24/x.py → parents[2] = skill root。
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_ROOT = REPO_ROOT.parents[1]  # skills/qiyi-aicoder-env → 上两级 = plugin 根（含 agents/）

PLANNER_REVIEWER_SRC = REPO_ROOT / "templates" / "agents" / "qiyi-planner-reviewer.md"
PLANNER_REVIEWER_PLUGIN = PLUGIN_ROOT / "agents" / "qiyi-planner-reviewer.md"
PLANNER_REVIEWER_PROJECT = PLUGIN_ROOT / ".claude" / "agents" / "qiyi-planner-reviewer.md"

ORCH_SRC = REPO_ROOT / "templates" / "agents" / "qiyi-orchestrator.md"
ORCH_PLUGIN = PLUGIN_ROOT / "agents" / "qiyi-orchestrator.md"
ORCH_PROJECT = PLUGIN_ROOT / ".claude" / "agents" / "qiyi-orchestrator.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# ─────────────────────────────────────────────────────────────────
# AC-S4-8/9/10/11：语义层 agent frontmatter + body 关键段。
# ─────────────────────────────────────────────────────────────────

def test_planner_reviewer_agent_frontmatter():
    """AC-S4-8：frontmatter 含 name: qiyi-planner-reviewer + tools: Read, Write。"""
    text = _read(PLANNER_REVIEWER_SRC)
    assert "name: qiyi-planner-reviewer" in text
    assert "tools: Read, Write" in text


def test_planner_reviewer_five_dimensions():
    """AC-S4-9：body 含 5 维度评 + 4 档评分（拆分粒度/AC 可测性/依赖顺序/RFC 一致性/漏 Story）。"""
    text = _read(PLANNER_REVIEWER_SRC)
    assert "5 维度语义评" in text          # DP4 grep 锚
    for dim in ("拆分粒度", "AC 可测性", "依赖顺序", "RFC 一致性", "漏 Story"):
        assert dim in text, f"缺 5 维度之一：{dim}"
    # 4 档评分符号逐项独立 assert。
    for grade in ("✅", "⚠️", "🟡", "🔴"):
        assert grade in text, f"缺 4 档评分符号：{grade}"


def test_planner_reviewer_dispatch_precondition():
    """AC-S4-10：声明前置机制层 pass 才 dispatch（exit 0 才上语义层·省 token）。"""
    text = _read(PLANNER_REVIEWER_SRC)
    assert "qiyi-planner-check" in text          # DP3 配套·点名机制层脚本
    assert "pass 才 dispatch" in text
    assert "exit 0" in text


def test_planner_reviewer_no_auto_block():
    """AC-S4-11：声明不自动 BLOCK + 产摘要交 triage + 不改 planner 产出（D12·防自审零污染）。"""
    text = _read(PLANNER_REVIEWER_SRC)
    assert "不自动 BLOCK" in text
    assert "triage" in text
    assert "不改 Planner 产出" in text
    assert "零污染" in text


# ─────────────────────────────────────────────────────────────────
# AC-S4-12：orchestrator 接线（机制 check → 语义 reviewer → triage → 写 planner-done.ini）。
# （W27-S5 去点改名消费方同步：.planner-done → planner-done.ini·本测试断言改新名）
# ─────────────────────────────────────────────────────────────────

def test_orchestrator_wires_planner_gate_before_done():
    """AC-S4-12：orchestrator 含 qiyi-planner-check 接线 + 顺序在 planner-done.ini 前。"""
    text = _read(ORCH_SRC)
    assert "qiyi-planner-check" in text          # DP5 grep 锚·机制层接线
    assert "qiyi-planner-reviewer" in text        # 语义层接线
    assert "planner-done.ini" in text            # W27-S5 去点新名为正本
    # fail → BLOCK 重产语义。
    assert "BLOCK" in text
    assert "重产" in text
    # 顺序：qiyi-planner-check 出现位置 早于 planner-done.ini（接线插在产出与 planner-done.ini 之间）。
    assert text.index("qiyi-planner-check") < text.index("planner-done.ini")


# ─────────────────────────────────────────────────────────────────
# 三副本字节一致（templates/agents/ 源 + plugin 根 agents/ + 项目级 .claude/agents/）。
# ─────────────────────────────────────────────────────────────────

def test_planner_reviewer_triple_copy_byte_identical():
    """新建 agent qiyi-planner-reviewer.md 三副本字节一致（防漂移·W20 双位置 + 项目级）。"""
    src = PLANNER_REVIEWER_SRC.read_bytes()
    assert PLANNER_REVIEWER_PLUGIN.read_bytes() == src, "plugin 根副本与源不一致"
    assert PLANNER_REVIEWER_PROJECT.read_bytes() == src, "项目级副本与源不一致"


def test_orchestrator_triple_copy_byte_identical():
    """改后的 qiyi-orchestrator.md 三副本字节一致（接线同步三处）。"""
    src = ORCH_SRC.read_bytes()
    assert ORCH_PLUGIN.read_bytes() == src, "plugin 根 orchestrator 副本与源不一致"
    assert ORCH_PROJECT.read_bytes() == src, "项目级 orchestrator 副本与源不一致"
