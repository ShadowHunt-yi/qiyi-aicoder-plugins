"""W27-S1 — DP6/DR4：qiyi-evaluator.md 加「横向实证」硬步骤（防死代码再发·零新副本）。

机械绑 dev/W27/contract.yaml W27-S1-DP6 + AC-S1-6 + uat/W27-S1.md「DR4 防死代码再发」。
agent 三副本同步纪律（§5.2 + W20）：templates/agents/ 源 + plugin 根 agents/ +
项目级 .claude/agents/ 三处 SHA 一致（改源后必须同步两副本）。

注：本测试对象是 agent 提示词（文档 .md·语义行为类）·子串断言是文档型 DP 的唯一可行验收
（门禁 check_c 文档来源放行口径·W26-S2 round3 B2）。⛔ 禁 assert X or Y。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent  # skills/qiyi-aicoder-env/
PLUGIN_ROOT = SKILL_ROOT.parent.parent                       # 开发仓 plugin 根
EVALUATOR_SRC = SKILL_ROOT / "templates" / "agents" / "qiyi-evaluator.md"
EVALUATOR_PLUGIN = PLUGIN_ROOT / "agents" / "qiyi-evaluator.md"
EVALUATOR_PROJECT = PLUGIN_ROOT / ".claude" / "agents" / "qiyi-evaluator.md"


def test_evaluator_prompt_horizontal_verify():
    """AC-S1-6：验 qiyi-evaluator.md 含横向实证硬步骤——对每个交付函数 grep 调用点排除
    def/tests + 至少真跑一次入口（独立断言步骤行存在 + 两要素语义各自明确·禁 or）。"""
    text = EVALUATOR_SRC.read_text(encoding="utf-8")

    # ── 断言 1：硬步骤段存在（「横向实证」关键词·DP6 锚）──
    assert "横向实证" in text, (
        "DP6/DR4：qiyi-evaluator.md 必须含「横向实证」硬步骤段（防死代码再发）")
    # ── 断言 2（要素 1·独立）：grep 调用点 ──
    assert "grep 调用点" in text, (
        "DP6：硬步骤须含要素「对每个交付函数 grep 调用点」（语义明确）")
    # ── 断言 3（要素 1 边界·独立）：排除 def ──
    assert "排除 def" in text, (
        "DP6：grep 调用点要素须明确「排除 def」（def 命中≠接线为真）")
    # ── 断言 4（要素 1 边界·独立）：排除 tests ──
    assert "tests" in text, (
        "DP6：grep 调用点要素须明确排除 tests（测试调用≠生产接线）")
    # ── 断言 5（要素 2·独立）：至少真跑一次入口 ──
    assert "真跑" in text, (
        "DP6：硬步骤须含要素「至少真跑一次入口」之「真跑」（真行为验证）")
    assert "入口" in text, (
        "DP6：硬步骤须含要素「至少真跑一次入口」之「入口」（从用户入口验）")


def test_evaluator_prompt_three_copies_synced():
    """DP6 配套（三副本同步纪律·§5.2/W20）：templates/agents/ 源 + plugin 根 agents/ +
    项目级 .claude/agents/ 三处 qiyi-evaluator.md SHA-256 一致（逐项独立断言存在 + 一致）。"""
    assert EVALUATOR_SRC.is_file(), "三副本：templates/agents/qiyi-evaluator.md 源必须存在"
    assert EVALUATOR_PLUGIN.is_file(), "三副本：plugin 根 agents/qiyi-evaluator.md 必须存在"
    assert EVALUATOR_PROJECT.is_file(), (
        "三副本：项目级 .claude/agents/qiyi-evaluator.md 必须存在（开发仓 stage=dev 常态）")

    sha_src = hashlib.sha256(EVALUATOR_SRC.read_bytes()).hexdigest()
    sha_plugin = hashlib.sha256(EVALUATOR_PLUGIN.read_bytes()).hexdigest()
    sha_project = hashlib.sha256(EVALUATOR_PROJECT.read_bytes()).hexdigest()
    assert sha_plugin == sha_src, (
        "三副本：plugin 根 agents/ 副本 SHA 必须 == templates/agents/ 源（改源后同步）")
    assert sha_project == sha_src, (
        "三副本：项目级 .claude/agents/ 副本 SHA 必须 == templates/agents/ 源（改源后同步）")
