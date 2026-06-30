"""CONVERGE-CS3 TDD — qiyi-orchestrator.md 保 register_global_identity（保 wanrong 权威）。

P2-a（watchdog 死链清理）后：原「watchdog rc 词表」四态分诊段（AC3/AC4）+ rc=1 push.json
消费模板段（AC5）测试随 watchdog 链路一并移除（见 test_no_watchdog_residue.py 守门）；
本文件只留 orchestrator 的 register_global_identity 引用保留（AC1）+ 旧 heal_user_yaml
绝迹（AC2）+ frontmatter 合法性（AC6）。

文档型 Story（agent 提示词 body）：grep 锚 + frontmatter 解析验收。

断言纪律（W15 D1-F）：
- ⛔ `assert X or Y` 二选一禁用；多判据用独立 assert。
"""
from __future__ import annotations

from pathlib import Path

import pytest

ORCH = (
    Path(__file__).resolve().parent.parent
    / "templates"
    / "agents"
    / "qiyi-orchestrator.md"
)


@pytest.fixture(scope="module")
def body() -> str:
    return ORCH.read_text(encoding="utf-8")


# ── AC1 · register_global_identity 引用保留（保 wanrong 权威） ──
def test_register_global_identity_kept(body: str) -> None:
    assert "register_global_identity" in body


# ── AC2 · heal_user_yaml 旧引用不存在（lane 残留已清理） ──
def test_no_heal_user_yaml(body: str) -> None:
    assert "heal_user_yaml" not in body


# ── AC6 · frontmatter 完好（name/description/tools 合法可被 CC 识别） ──
def test_frontmatter_valid(body: str) -> None:
    assert body.startswith("---\n"), "agent md 必须以 YAML frontmatter 开头"
    # 第二个 '---' 分隔符闭合 frontmatter
    end = body.index("\n---", 4)
    fm = body[4:end]
    assert "name:" in fm
    assert "description:" in fm
    assert "tools:" in fm
