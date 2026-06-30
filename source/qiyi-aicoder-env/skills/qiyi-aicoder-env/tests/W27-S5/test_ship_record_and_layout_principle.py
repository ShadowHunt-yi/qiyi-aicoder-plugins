"""W27-S5 — Deployer 新工件 ship-record.md 硬步骤 + artifact-layout 统一原则协议条款。

机械绑 contract.yaml design_points::W27-S5-DP5（qiyi-deployer.md 硬步骤——ship 时必写
dev/{W}/docs/ship-record.md·D4 验收物化）+ DP8（统一原则进 artifact-layout.md：交付物
一律落盘 + 不带点前缀·唯一例外 git 自身管理物）+ uat/W27-S5.md AC-S5-4/AC-S5-6。

agent 提示词 body 走 §6 D3「方案 d」：结构正确性靠 pytest（语义行为靠运行实例 + Reviewer）。
agent 三副本字节一致（templates/agents/ 源 + plugin 根 agents/ + 项目级 .claude/agents/）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert。
路径定位：本 test 在 tests/W27-S5/x.py → parents[2] = skill root（code-root）。
"""
from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_ROOT = REPO_ROOT.parents[1]  # skills/qiyi-aicoder-env → 上两级 = plugin 根（含 agents/）

DEPLOYER_SRC = REPO_ROOT / "templates" / "agents" / "qiyi-deployer.md"
ARTIFACT_LAYOUT = REPO_ROOT / "templates" / "pack" / "artifact-layout.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# ═════════════════════════════════════════════════════════════════
# AC-S5-4 — Deployer 新工件 ship-record.md（D4 验收物化·提示词硬步骤）
# ═════════════════════════════════════════════════════════════════

def test_ship_record_artifact_in_deployer():
    """AC-S5-4 主测：qiyi-deployer.md 含 ship-record.md 硬步骤·落位 dev/{W}/docs/·
    要素六项齐：commit/tag/版本/push 记录/手册 diff URL/门禁终态指针（逐项独立断言·禁 or）。"""
    text = _read(DEPLOYER_SRC)
    assert "ship-record.md" in text
    # 落位字面：dev/{W}/docs/ship-record.md（复盘和审计直接读它）
    assert "dev/{W}/docs/ship-record.md" in text
    # 六要素在硬步骤区域内逐项独立断言（取 ship-record.md 首次出现起的步骤窗口）
    idx = text.index("ship-record.md")
    step_window = text[idx:idx + 800]
    for element in ("commit", "tag", "版本", "push 记录", "手册 diff URL", "门禁终态指针"):
        assert element in step_window, f"ship-record 硬步骤缺要素：{element}"


def test_ship_record_is_hard_step_not_optional():
    """AC-S5-4：ship-record 是硬步骤（必写语义·非可选建议）——步骤窗口含「必写」。"""
    text = _read(DEPLOYER_SRC)
    idx = text.index("ship-record.md")
    # 向前取一行上下文（步骤标题区）+ 向后步骤窗口
    window = text[max(0, idx - 200):idx + 800]
    assert "必写" in window


def test_deployer_triple_copy_byte_identical():
    """改后的 qiyi-deployer.md 三副本字节一致（templates 源 + plugin 根 + 项目级）。"""
    src = DEPLOYER_SRC.read_bytes()
    assert (PLUGIN_ROOT / "agents" / "qiyi-deployer.md").read_bytes() == src, \
        "plugin 根 qiyi-deployer.md 副本与源不一致"
    assert (PLUGIN_ROOT / ".claude" / "agents" / "qiyi-deployer.md").read_bytes() == src, \
        "项目级 qiyi-deployer.md 副本与源不一致"


# ═════════════════════════════════════════════════════════════════
# AC-S5-6 — artifact-layout.md 统一原则协议条款（DP8）
# ═════════════════════════════════════════════════════════════════

def test_artifact_layout_no_dot_prefix_principle():
    """AC-S5-6 主测：artifact-layout.md 含统一原则协议条款——交付物一律落盘 +
    文件夹与文件名不带点前缀 + 唯一例外 git 自身管理物（逐项独立断言·禁 or）。"""
    layout = _read(ARTIFACT_LAYOUT)
    # 条款一：交付物一律落盘（不允许只存在于 stdout / 对话）
    assert "一律落盘" in layout
    assert "stdout" in layout
    # 条款二：不带点前缀（DP8 锚「点前缀」·Mac/Obsidian/IDE 可见）
    assert "点前缀" in layout
    # 条款三：唯一例外 = git 自身管理物（.git / .gitignore）
    assert "唯一例外" in layout
    assert ".git" in layout
    assert ".gitignore" in layout


def test_artifact_layout_principle_lists_current_new_names():
    """AC-S5-6 配套：协议条款落到现行新名（planner-done.ini / planner-review /
    rfc-approved.ini / ship-record.md 四件全列·逐项独立断言）。"""
    layout = _read(ARTIFACT_LAYOUT)
    assert "planner-done.ini" in layout
    assert "planner-review" in layout
    assert "rfc-approved.ini" in layout
    assert "ship-record.md" in layout
