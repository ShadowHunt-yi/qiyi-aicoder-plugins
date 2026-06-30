"""W25-S7 — check5 假阳性修复（DP6·_OLD_NAME_MARKERS 英文标记词边界匹配）。

绑 contract design_point W25-S7-DP6 + acceptance AC-S7-2。
根因：check5 line 378 用 `old in anchor_text` substring → "old" ⊂ "scaffold" 误命中
（W25 dogfood 自身 orch-scaffold.sh 锚抓到·DP2 file 被迫留空规避）。
修法：英文标记（old/OLD）改词边界 `\bold\b`；中文标记（旧名/原名等）保持 substring。
逐项独立断言（⛔ assert X or Y 二选一禁用·W15 D1-F）：
- 含 old 子串的合法词（scaffold / bold / hold）不误报为旧名
- 中文旧名标记（旧名 / 原名）仍 substring 识别
- 真词边界 old / OLD 标记仍能识别
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
CHECK_PATH = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-planner-check.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("_qiyi_planner_check_w25s7", CHECK_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MOD = _load_module()


def _has_old_marker(text: str) -> bool:
    """调被测的旧名标记判定函数（GREEN 后存在）。"""
    return MOD._anchor_has_old_marker(text)


# ── 含 old 子串的合法词不误报（词边界修复核心）────────────────────────────
def test_scaffold_not_flagged_as_old():
    # "old" ⊂ "scaffold"·词边界后不应误命中
    assert _has_old_marker("scripts/orch-scaffold.sh") is False


def test_bold_not_flagged_as_old():
    assert _has_old_marker("bold-text") is False


def test_hold_not_flagged_as_old():
    assert _has_old_marker("placeholder hold") is False


def test_gold_not_flagged_as_old():
    assert _has_old_marker("gold-standard") is False


# ── 真词边界 old / OLD 标记仍识别 ────────────────────────────────────────────
def test_standalone_old_still_flagged():
    assert _has_old_marker("the old name") is True


def test_uppercase_OLD_still_flagged():
    assert _has_old_marker("OLD file") is True


def test_old_with_punctuation_boundary_flagged():
    # 标点构成词边界·old. 仍识别
    assert _has_old_marker("name(old)") is True


# ── 中文旧名标记仍 substring 识别（中文无词边界问题）─────────────────────────
def test_chinese_legacy_marker_still_flagged():
    assert _has_old_marker("指旧名字符串") is True


def test_chinese_yuanming_marker_still_flagged():
    assert _has_old_marker("沿用原名") is True


def test_module_exposes_old_marker_helper():
    # 修复后应抽出可测的词边界判定 helper（grep 锚 "词边界"）
    assert hasattr(MOD, "_anchor_has_old_marker")
    assert "词边界" in CHECK_PATH.read_text(encoding="utf-8")
