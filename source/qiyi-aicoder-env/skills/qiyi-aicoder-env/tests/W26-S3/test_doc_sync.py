"""W26-S3 — 规范自洽与文档同步（纯文档·根因 C+D）。

机械绑 dev/W26/contract.yaml design_points W26-S3-DP1~DP5 + acceptance AC-S3-1/AC-S3-2
+ uat/W26-S3.md。权威源：飞书 RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb v0.13（本地镜像
dev/W26/docs/W26-RFC-v0.13.md·§3.6 DR9 完整目录树 / §3.7 DR10 sixpack→pack 改名 / §1.3
N5 / §1.5 目录树 / P4 历史 W 不回迁 / P18 场景 A 手写 B heal / P21 SKILL.md 编排纪律 / P9 术语统一）。

⛔ 铁律（W15 D1-F·contract acceptance 头注）：禁 assert X or Y·多判据逐项拆独立 assert。
类型：纯文档型断言（read .md content + 子串·非 inspect.getsource 子串·门禁 check_c 放行）。

⚠️ 本文件含「sixpack 旧名无残留」断言（验改名彻底）——sixpack 字面是被验证的「旧名」对象·
   ⛔ 禁批量 sixpack→pack 替换本文件（替换会让旧名断言自指矛盾）。
"""
from __future__ import annotations

from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ARTIFACT_LAYOUT = SKILL_ROOT / "templates" / "pack" / "artifact-layout.md"
SKILL_MD = SKILL_ROOT / "SKILL.md"

# 「旧名」字面（用拼接构造·避免本文件被批量 sixpack→pack 替换误伤断言对象）。
_OLD_PACK_NAME = "six" + "pack"
_OLD_PACK_CN = "六" + "件套"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# ───────────────────────── AC-S3-1：artifact-layout.md 完整树 + pack 术语 ─────────────────────────

def test_artifact_layout_full_tree_and_pack_term():
    """验 artifact-layout.md 含完整目录树 + 历史 W 不回迁说明 + 术语 pack 改名（无 sixpack 旧名）
    + 场景 A 手写/B heal 区分（逐项独立断言·⛔ 禁 or）。"""
    text = _read(ARTIFACT_LAYOUT)

    # ── DP1：完整目录树（DR9=A 单一正本）——两套场景树 + 六 agent IO 表 ──
    assert "## 1. 场景 A" in text, "DP1：缺场景 A 开发仓目录树标题"
    assert "## 2. 场景 B" in text, "DP1：缺场景 B 业务项目目录树标题"
    # 完整树含 per-W 关键节点（contract / stories / subagent-share / docs / uat）
    assert "contract.yaml" in text, "DP1：目录树缺 contract.yaml 节点"
    assert "stories.yaml" in text, "DP1：目录树缺 stories.yaml 节点"
    assert "subagent-share" in text, "DP1：目录树缺 subagent-share 节点"
    assert "uat/" in text, "DP1：目录树缺 uat/ 节点"

    # ── DP1（P4）：历史 W（≤W24）扁平不回迁说明（grep 锚=「历史 W」）──
    assert "历史 W" in text, "DP1/P4：缺「历史 W」字样（grep 锚）"
    assert "不回迁" in text, "DP1/P4：缺「不回迁」扁平留底说明"
    # 历史 W 边界明确 ≤W24（per-W 隔离从 W25 起·≤W24 扁平遗留）
    assert "W24" in text, "DP1/P4：缺历史 W 边界 W24 锚"

    # ── DP2（DR10/P9）：术语 sixpack→pack 改名（全文无 sixpack 旧名活引用）──
    assert ".sky/pack" in text, "DP2：缺新名 .sky/pack（pack 改名后路径）"
    assert "templates/pack" in text, "DP2：缺新名 templates/pack（pack 改名后模板正本路径）"
    assert _OLD_PACK_NAME not in text, (
        f"DP2：artifact-layout.md 残留旧名 {_OLD_PACK_NAME}（DR10 改名须彻底·无旧名活引用）")

    # ── DP3（P18）：场景 A 手写 / 场景 B heal 派生 来源区分（grep 锚=「手写」）──
    assert "手写" in text, "DP3/P18：缺「手写」来源标识（grep 锚）"
    assert "heal" in text, "DP3/P18：缺 heal 派生来源标识"
    # 区分明确——手写来源 与 heal 派生来源 两类都出现
    assert "派生" in text, "DP3/P18：缺「派生」区分用词（手写 vs heal 派生）"


# ───────────────────────── AC-S3-2：SKILL.md 编排纪律 + pack 术语 ─────────────────────────

def test_skillmd_orchestration_discipline_and_pack_term():
    """验 SKILL.md 含 D10/D11/D13 编排纪律 + 术语 sixpack→pack 统一（逐项独立断言）。"""
    text = _read(SKILL_MD)

    # ── DP4（P21）：§4/§6 补 D10/D11/D13 编排纪律（grep 锚=「D10/D11/D13」）──
    assert "D10/D11/D13" in text, "DP4/P21：缺「D10/D11/D13」编排纪律锚"
    # 三纪律语义要点各自出现（per-story 落盘 + grep 全仓同步锚 + 当轮 dispatch 生效）
    assert "per-story" in text, "DP4：缺 D10 per-story 落盘语义"
    assert "grep 全仓" in text, "DP4：缺 D11 grep 全仓同步锚语义"
    assert "当轮" in text and "dispatch" in text, "DP4：缺 D13 当轮 dispatch 生效语义"

    # ── DP5（P9/DR10）：术语「六件套/sixpack」→「pack」统一（全文无旧名活引用）──
    assert _OLD_PACK_NAME not in text, (
        f"DP5：SKILL.md 残留旧名 {_OLD_PACK_NAME}（DR10 术语统一须彻底）")
    assert _OLD_PACK_CN not in text, (
        f"DP5：SKILL.md 残留旧名「{_OLD_PACK_CN}」（P9 概念 v4.1.0 退役·术语规范化）")
    # 新名 pack 在位（术语统一到 pack）
    assert "pack" in text, "DP5：缺新名 pack（术语统一对象）"
