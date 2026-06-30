"""W23-S1 — 全局身份模板 global.yaml.tpl → global.tmpl.yaml·新名存在旧名移除。

机械绑 contract.yaml acceptance::test_global_yaml_tpl_renamed（W23-S1-DP6）+ uat/W23-S1.md AC2/AC3。
权威源：飞书 RFC node Qme7wX4e6iINS2kl9mmc67HZnGg §1.2（评审通过 2026-06-08）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·逐项拆独立 assert。
"""
from __future__ import annotations

from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent


def test_global_yaml_tpl_renamed():
    tdir = SKILL_ROOT / "templates"
    assert (tdir / "global.tmpl.yaml").is_file()  # 全局模板新名
    assert not (tdir / "global.yaml.tpl").exists()  # 旧名已移除
