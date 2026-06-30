"""W23-S1（吸收原 S4）— 全仓 grep 旧模板名字面量零残留。

机械绑 contract.yaml acceptance::test_no_old_template_name_literal_anywhere
（W23-S1·AC12）+ uat/W23-S1.md AC12。

扫描范围 = skill root 下全部 .py / .md 文本文件，排除：
  - 本测试自身（含旧名字面量作断言参数·非残留）；
  - dev/（planner 产物 / RFC 镜像 / 证据·不在 skill 交付边界·gitignored）；
  - .git / __pycache__（非源文本）。

旧名整词匹配（含 .tmpl/.tpl 结尾）：用边界判定排除 contract.yaml.tmpl 之外的新名子串误命中。
  「uat.tmpl」需整词——uat.tmpl.md / uat.tmpl.yaml 都不算旧名残留（后缀延伸 ≠ 旧名）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·逐项拆独立 assert。
"""
from __future__ import annotations

import re
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
_THIS_FILE = Path(__file__).resolve()

_EXCLUDE_DIRS = {".git", "__pycache__", "dev", ".pytest_cache"}
_SCAN_EXT = {".py", ".md"}
# W23-S1 改名验收套自身（本测试 + 同目录兄弟 test_*）合法持有旧名字面量作
# 「旧名已移除 / 旧名清除」负向断言参数·非交付物残留 → 与「本测试自身」同类排除。
_EXCLUDE_REL_DIRS = (("tests", "W23-S1"),)


def _scan_files():
    for p in SKILL_ROOT.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix not in _SCAN_EXT:
            continue
        if p.resolve() == _THIS_FILE:
            continue
        rel_parts = p.relative_to(SKILL_ROOT).parts
        if set(rel_parts) & _EXCLUDE_DIRS:
            continue
        # 排除本改名验收套目录（旧名作负向断言参数·非残留）
        if any(rel_parts[: len(d)] == d for d in _EXCLUDE_REL_DIRS):
            continue
        yield p


def grep_repo_literal(literal: str) -> list:
    """整词匹配旧模板名字面量·返回命中 (相对路径, 行号) 列表。

    整词边界：literal 前后不得紧跟「字母/数字/点/连字符」——避免
    uat.tmpl 误命中 uat.tmpl.md / uat.tmpl.yaml（后缀延伸非旧名残留）。
    """
    pattern = re.compile(
        r"(?<![A-Za-z0-9.\-])" + re.escape(literal) + r"(?![A-Za-z0-9.\-])"
    )
    hits = []
    for p in _scan_files():
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for i, line in enumerate(text.splitlines(), start=1):
            if pattern.search(line):
                hits.append((str(p.relative_to(SKILL_ROOT)), i))
    return hits


def test_no_old_template_name_literal_anywhere():
    hits = grep_repo_literal("contract.yaml.tmpl")
    assert hits == []  # contract.yaml.tmpl 旧字面量全仓零残留
    hits2 = grep_repo_literal("global.yaml.tpl")
    assert hits2 == []  # global.yaml.tpl 旧字面量全仓零残留
    hits3 = grep_repo_literal("uat.tmpl")  # 整词·排除 uat.tmpl.md 子串误命中
    assert hits3 == []  # uat.tmpl 旧字面量全仓零残留
