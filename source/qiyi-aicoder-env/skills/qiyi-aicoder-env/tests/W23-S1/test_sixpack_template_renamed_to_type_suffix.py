"""W23-S1 — templates/pack/ 4 模板按类型末段新名存在·旧名移除。

机械绑 contract.yaml acceptance::test_pack_template_renamed_to_type_suffix
（W23-S1-DP1/DP2）+ uat/W23-S1.md AC1/AC3。

权威源：飞书 RFC node Qme7wX4e6iINS2kl9mmc67HZnGg §1.1-1.2（D1=A 语义中缀·评审通过 2026-06-08）。
命名规则：<名字>.<语义中缀>.<标准类型>。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·多判据逐项拆独立 assert。
"""
from __future__ import annotations

from pathlib import Path

# tests/W23-S1/ → parent.parent.parent = skill root
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent


def test_pack_template_renamed_to_type_suffix():
    sdir = SKILL_ROOT / "templates" / "pack"
    # 新名存在
    assert (sdir / "contract.tmpl.yaml").is_file()  # 契约模板新名
    assert (sdir / "flag.tmpl.yaml").is_file()  # flag 模板新名
    assert (sdir / "rfc-approved.tmpl.ini").is_file()  # RFC 模板新名（INI 内容）
    assert (sdir / "uat.tmpl.md").is_file()  # UAT 模板新名
    # 旧名移除
    assert not (sdir / "contract.yaml.tmpl").exists()  # 旧名已移除
    assert not (sdir / "flag.tmpl").exists()  # 旧名已移除
    assert not (sdir / "rfc-approved.tmpl").exists()  # 旧名已移除
    assert not (sdir / "uat.tmpl").exists()  # 旧名已移除
