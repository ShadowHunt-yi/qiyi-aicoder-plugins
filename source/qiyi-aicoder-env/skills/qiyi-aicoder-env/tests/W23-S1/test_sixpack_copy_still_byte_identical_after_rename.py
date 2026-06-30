"""W23-S1 — repair_pack 退役护栏（W26-S1 P25/DR1 退役适配·原「复制逻辑 1:1 字节一致」）。

机械绑 contract.yaml acceptance::test_pack_copy_still_byte_identical_after_rename
（W23-S1·AC4/AC5）+ uat/W23-S1.md AC4/AC5。

⚠️ W26-S1 P25/DR1 退役适配（RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §3.7）：
   原 W23-S1 验证「repair_pack 装 .sky/pack 副本字节级一致」（复制逻辑 1:1 护栏）·该装副本契约
   W26-S1 已退役（业务项目 .sky/pack 副本零消费方·读 plugin 正本）。退役后 repair_pack = 清存量
   （不装副本）·本测试改验「退役后 repair_pack 不装副本 + 清存量 + check 退役态 ok」。

fixture = tmp_path 业务项目（非自指仓·check_pack 不豁免）+ 注入真实 templates_root。
stdlib-only / tmp_path 隔离（host 零接触）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·逐项拆独立 assert。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_ROOT = SKILL_ROOT / "templates"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w23s1", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)

repair_pack = ec.repair_pack
check_pack = ec.check_pack


def test_pack_copy_still_byte_identical_after_rename(tmp_path):
    proj = tmp_path / "biz-project"
    proj.mkdir()
    tmpl_root = TEMPLATES_ROOT

    # P25 退役：repair_pack 不装 .sky/pack 副本（原装入·退役后不装·读 plugin 正本）。
    repair_pack(proj, templates_root=tmpl_root)
    assert not (proj / ".sky" / "pack").exists()  # 退役：不装副本

    # DR1 清存量：先造存量副本 → repair_pack 清之（不装·读 plugin 正本）。
    stale = proj / ".sky" / "pack"
    stale.mkdir(parents=True)
    (stale / "contract.tmpl.yaml").write_text("stale", encoding="utf-8")
    repair_pack(proj, templates_root=tmpl_root)
    assert not stale.exists()  # DR1 清存量

    # 退役态复检 ok（业务项目无 .sky/pack 副本=退役正确态·读 plugin 正本）。
    r = check_pack(proj, templates_root=tmpl_root)
    assert r["status"] == "ok"  # 退役正确态
