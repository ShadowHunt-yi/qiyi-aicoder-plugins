"""W26-S4 — 流程纪律（P13）：偏离 RFC 明文建议必给 Sky 编号确认菜单·别静默自决。

机械绑 dev/W26/contract.yaml design_points W26-S4-DP1 + acceptance AC-S4-1 + uat/W26-S4.md。
权威源：飞书 RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb v0.13（P13·治 W25 合并 ship 偏离 §1.10 未给确认菜单）。

⛔ 铁律（W15 D1-F·contract acceptance 头注）：禁 assert X or Y·多判据逐项拆独立 assert。
类型：纯文档型断言（read agent .md content + 子串·门禁 check_c 放行）。
"""
from __future__ import annotations

from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ORCHESTRATOR_MD = SKILL_ROOT / "templates" / "agents" / "qiyi-orchestrator.md"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# ───────────────────────── AC-S4-1：偏离 RFC 编号确认菜单纪律 ─────────────────────────

def test_orchestrator_deviation_confirm_menu():
    """验 qiyi-orchestrator.md 含偏离 RFC 明文建议必给 Sky 编号确认菜单纪律（独立断言纪律行存在）。"""
    text = _read(ORCHESTRATOR_MD)

    # ── DP1（P13）：grep 锚=「偏离 RFC」纪律行存在 ──
    assert "偏离 RFC" in text, "DP1/P13：缺「偏离 RFC」纪律行（grep 锚）"

    # ── 编号确认菜单（核心要求·别静默自决）──
    assert "确认菜单" in text, "DP1：缺「确认菜单」（偏离须给 Sky 菜单·非静默自决）"
    assert "编号" in text, "DP1：缺「编号」（键盘易输入菜单·呼应全局回答红线）"

    # ── 菜单三件套：推荐 + 推荐理由 + 编号备选（呼应全局 CLAUDE.md 回答红线）──
    assert "推荐" in text, "DP1：缺「推荐」（三件套之推荐主菜）"
    assert "理由" in text, "DP1：缺「理由」（三件套之推荐理由）"
    assert "备选" in text, "DP1：缺「备选」（三件套之编号备选菜单）"

    # ── 触发条件明确：偏离 RFC 明文建议（合并 ship / 改顺序 / 跳步骤）→ 停下给菜单 ──
    assert "静默" in text, "DP1：缺「静默」（明确禁静默自决）"
    # 合并 ship 是 W25 真实偏离案例（§1.10 实现顺序）·触发条件锚
    assert "合并 ship" in text, "DP1：缺触发条件锚「合并 ship」（W25 偏离 §1.10 实证案例）"


def test_orchestrator_deviation_menu_in_discipline_section():
    """验偏离 RFC 纪律落在「编排执行优化纪律」段内（与 D10/D11/D13 同源·结构一致·独立断言）。"""
    text = _read(ORCHESTRATOR_MD)

    # 编排执行优化纪律段存在（W25-S5 已建·偏离 RFC 纪律接此段·结构同源）
    assert "编排执行优化纪律" in text, "缺「编排执行优化纪律」段（偏离 RFC 纪律宿主段）"

    # 偏离 RFC 纪律出现在编排纪律段之后（同段·非散落别处）
    idx_section = text.find("编排执行优化纪律")
    idx_deviation = text.find("偏离 RFC")
    assert idx_section >= 0, "编排执行优化纪律段未找到"
    assert idx_deviation >= 0, "偏离 RFC 纪律未找到"
    assert idx_deviation > idx_section, (
        "偏离 RFC 纪律应在编排执行优化纪律段之后（同段固化·非散落别处）")
