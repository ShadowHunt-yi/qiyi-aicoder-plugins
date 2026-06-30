"""W23-S1 — 硬编码常量同步护栏：selftest.PACK 新后缀名。

机械绑 contract.yaml acceptance::test_hardcoded_constants_synced_to_new_names
（W23-S1-DP2/DP3）+ uat/W23-S1.md AC6/AC7。

W27-S4 适配：原同时护栏 release_e2e_verify.PACK_FILES——该脚本已随 W12 评估族删除
（不在发布链路·零真跑·断言与生产相反），其 PACK_FILES 断言随之移除；
selftest.PACK 护栏保留（W23 类型末段化新名同步仍需防回退）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·逐项拆独立 assert。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


selftest = _load("selftest_w23s1", SKILL_ROOT / "selftest.py")


def test_hardcoded_constants_synced_to_new_names():
    assert "contract.tmpl.yaml" in selftest.PACK  # selftest 同步新名
    assert "flag.tmpl.yaml" in selftest.PACK
    assert "rfc-approved.tmpl.ini" in selftest.PACK
    assert "uat.tmpl.md" in selftest.PACK
    assert "contract.yaml.tmpl" not in selftest.PACK  # 旧名清除
