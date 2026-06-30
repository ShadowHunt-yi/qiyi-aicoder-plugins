"""W25-S1 — RFC 薄模板 templates/pack/rfc.tmpl.md（D7=C 结构引用收敛器不复制）。

绑 contract design_points W25-S1-DP1..DP5 + acceptance AC-S1-1。
逐项独立断言（⛔ assert X or Y 二选一禁用·W15 D1-F）：
- DP1 文件存在（rfc.tmpl.md·W23 类型末段化合规·进 pack 随 skill 分发）
- DP2 门禁 6 要素 + 契约三键占位（design_points/acceptance/api_schemas）
- DP3 一行引用 sky-comment-resolve 四章法作结构权威源（不复制结构）
- DP4 project_kind 5 类伸缩注释
- DP5 流程图 mermaid + text 双写占位提醒
"""
from __future__ import annotations

import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
TEMPLATE = SKILL_ROOT / "templates" / "pack" / "rfc.tmpl.md"

CHECKS_DIR = SKILL_ROOT / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

from qiyi_env_check import VALID_PROJECT_KINDS  # noqa: E402


def _read() -> str:
    return TEMPLATE.read_text(encoding="utf-8")


# ── DP1 文件存在 ────────────────────────────────────────────────────────────
def test_rfc_template_file_exists():
    assert TEMPLATE.is_file()


def test_rfc_template_name_type_last_segment():
    # W23 类型末段化：文件名以 .tmpl.md 结尾（类型 md 在末段）
    assert TEMPLATE.name == "rfc.tmpl.md"


# ── DP2 门禁 6 要素 + 契约三键占位（逐键独立断言·禁 or）──────────────────────
def test_rfc_template_has_draft_required_marker():
    # contract grep 锚 "起草必填"（DP2）
    assert "起草必填" in _read()


def test_rfc_template_has_design_points_key():
    assert "design_points" in _read()


def test_rfc_template_has_acceptance_key():
    assert "acceptance" in _read()


def test_rfc_template_has_api_schemas_key():
    assert "api_schemas" in _read()


def test_rfc_template_has_contract_three_key_grep_anchor():
    # 契约三键 grep 锚：design_points 含 grep 占位（门禁 check_a 消费 id/grep/file）
    text = _read()
    assert "grep:" in text


def test_rfc_template_has_test_id_anchor():
    # acceptance 含 test_id 占位（门禁 check_c 消费）
    assert "test_id" in _read()


# ── DP3 引用 sky-comment-resolve 结构权威源（一行·不复制结构）────────────────
def test_rfc_template_references_comment_resolve():
    assert "sky-comment-resolve" in _read()


def test_rfc_template_references_four_chapter_structure():
    # 引用四章法作结构权威源（不复制四章正文骨架）
    assert "四章法" in _read()


# ── DP4 project_kind 5 类伸缩注释 ────────────────────────────────────────────
def test_rfc_template_has_project_kind_marker():
    assert "project_kind" in _read()


def test_rfc_template_has_project_kind_five_class_flex():
    # 5 类伸缩注释（流程图/风险/安全节按类型轻重伸缩）
    text = _read()
    assert "5 类" in text


# ── DP4 round2：catalog 5 enum 与权威正本逐一一致（防编造非法 enum·W25 治契约债同病复发）──
def test_rfc_template_project_kind_catalog_matches_authoritative_enum():
    """模板 project_kind catalog 必与 qiyi_env_check.VALID_PROJECT_KINDS 集合逐一一致。

    从权威 enum 正本（VALID_PROJECT_KINDS）读取比对·非硬编码字符串·非浅断言 `"5 类" in text`。
    每个合法 enum 必现身模板（覆盖全集·不漏）；模板不得含合法集合外的编造 enum。
    """
    text = _read()
    # 每个权威 enum 必现身模板（逐项独立断言·全覆盖）
    for kind in VALID_PROJECT_KINDS:
        assert kind in text, f"模板 project_kind catalog 漏权威 enum {kind}"


def test_rfc_template_project_kind_no_fabricated_enum():
    """模板不得含权威集合外的编造 enum（如 skill_pure/cron/business_system/doc_only 非法值）。"""
    text = _read()
    # round2 暴露的 4 个编造非法值——必须已从模板清除
    for bogus in ("skill_pure", "business_system", "doc_only"):
        assert bogus not in text, f"模板含编造非法 enum {bogus}（权威 enum 见 VALID_PROJECT_KINDS）"
    # "cron" 是 "cron_task" 子串·需精确匹配整词形式不存在（旧编造值是裸 "cron"）
    assert "/ cron /" not in text and "/ cron\n" not in text, "模板含编造非法 enum 裸 cron（正确为 cron_task）"


# ── DP5 流程图 mermaid + text 双写占位 ──────────────────────────────────────
def test_rfc_template_has_mermaid_placeholder():
    assert "mermaid" in _read()


def test_rfc_template_has_text_double_write_reminder():
    # 双写：mermaid + text 两块（飞书双写铁律·防漏写 text 块·D4）
    text = _read()
    assert "text" in text
    assert "双写" in text


# ── AC-S1-1 综合（逐项独立断言聚合·非 or）────────────────────────────────────
def test_rfc_template_gate_elements_placeholder():
    """AC-S1-1：rfc.tmpl.md 含门禁 6 要素 + 契约三键占位 + 结构引用 + project_kind + 双写（全独立断言）。"""
    text = _read()
    assert TEMPLATE.is_file()
    assert "design_points" in text
    assert "acceptance" in text
    assert "api_schemas" in text
    assert "sky-comment-resolve" in text
    assert "project_kind" in text
    assert "mermaid" in text
    assert "text" in text
    assert "双写" in text
