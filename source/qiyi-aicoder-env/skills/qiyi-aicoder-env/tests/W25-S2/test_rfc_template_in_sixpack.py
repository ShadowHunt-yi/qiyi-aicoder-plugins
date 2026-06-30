"""W25-S2 — rfc.tmpl.md 纳入 pack 清单 + check 守源完好判据（W26-S1 P25/DR1 退役适配）。

绑 contract W25-S2-DP1（清单纳入）+ W25-S2-DP2（check 守源判据）+ AC-S2-1。

⚠️ W26-S1 P25/DR1 退役适配（RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §3.7）：
   原 W25-S2 验证「converge_pack 装 .sky/pack 副本 → check ok」（装副本契约）·该契约 W26-S1 已退役
   （业务项目 .sky/pack 副本零消费方·读 plugin 正本）。本文件**装副本类测试改退役语义**（converge_pack
   不装副本·清存量·check 业务项目无副本=ok）；**守源类 + 清单成员断言保留**（PACK_REQUIRED_MEMBERS
   守源 broken 分支 W26 仍有效·防 pack 源被误删）。

逐项独立断言（⛔ assert X or Y 二选一禁用）。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

from qiyi_env_check import (  # noqa: E402
    PACK_REQUIRED_MEMBERS,
    PACK_TEMPLATE_DIR,
    check_pack,
    converge_pack,
)

RFC_TMPL = "rfc.tmpl.md"


def _src_pack() -> Path:
    return PACK_TEMPLATE_DIR


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ── DP1 清单纳入：源 pack 目录含 rfc.tmpl.md（W26 退役不影响 pack 模板源·正本仍随 plugin 分发）─
def test_rfc_tmpl_in_pack_source_dir():
    src_names = {p.name for p in _src_pack().iterdir() if p.is_file()}
    assert RFC_TMPL in src_names


# ── W26-S1 P25 退役：业务项目 converge_pack 不装 .sky/pack 副本（读 plugin 正本）──────────────
def test_converge_pack_not_install_copy_business(tmp_path):
    """P25 退役：业务项目 converge_pack **不装** .sky/pack/ 副本（原装入·退役后不装·读 plugin 正本）。"""
    proj = tmp_path / "sky-policy-review"  # 非 qiyi-aicoder-env·非自指
    proj.mkdir()
    converge_pack(proj)
    dst = proj / ".sky" / "pack" / RFC_TMPL
    assert not dst.exists(), "P25 退役：业务项目不装 .sky/pack 副本（读 plugin 正本 templates/pack/）"


def test_converge_pack_cleans_stale_copy_business(tmp_path):
    """DR1 清存量：业务项目已有 .sky/pack 存量副本 → converge_pack 清之（不装·读 plugin 正本）。"""
    proj = tmp_path / "sky-policy-review"
    proj.mkdir()
    stale = proj / ".sky" / "pack"
    stale.mkdir(parents=True)
    (stale / RFC_TMPL).write_text("stale copy", encoding="utf-8")
    converge_pack(proj)
    assert not stale.exists(), "DR1：converge_pack 清业务项目 .sky/pack 存量副本（退役·读 plugin 正本）"


# ── W26-S1 P25 退役：check_pack 业务项目无 .sky/pack 副本 = ok（退役正确态）──────────────────
def test_check_pack_ok_when_no_copy_business(tmp_path):
    """P25 退役：业务项目无 .sky/pack 副本 → check_pack ok（退役正确态·读 plugin 正本）。"""
    proj = tmp_path / "sky-policy-review"
    proj.mkdir()
    res = check_pack(proj)
    assert res["status"] == "ok", "P25 退役：业务项目无 .sky/pack 副本应 ok（退役正确态）"


def test_check_pack_missing_when_stale_copy_business(tmp_path):
    """P25 退役：业务项目存量 .sky/pack 副本存在 → check_pack missing（该清·退役）。"""
    proj = tmp_path / "sky-policy-review"
    proj.mkdir()
    stale = proj / ".sky" / "pack"
    stale.mkdir(parents=True)
    (stale / RFC_TMPL).write_text("stale", encoding="utf-8")
    res = check_pack(proj)
    assert res["status"] == "missing", "P25 退役：业务项目存量副本应判 missing（该 DR1 清·读 plugin 正本）"


# ── round2 守源缺失分支：源缺必备成员 → broken（W26 退役后仍守源·防 check 形同虚设·W24 教训4）──
def _fake_full_pack_source(templates_root: Path) -> Path:
    """造一份齐全的 fake pack 源（拷真源全文件）·返回 templates_root（含 pack/ 子目录）。"""
    sdir = templates_root / "pack"
    sdir.mkdir(parents=True, exist_ok=True)
    for src in PACK_TEMPLATE_DIR.iterdir():
        if src.is_file():
            (sdir / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return templates_root


def test_check_pack_source_complete_not_broken(tmp_path):
    """齐全 fake 源 + 业务项目 → check 不因守源判 broken（守源放行齐全源）。"""
    troot = _fake_full_pack_source(tmp_path / "tpl")
    proj = tmp_path / "sky-policy-review"
    proj.mkdir()
    res = check_pack(proj, templates_root=troot)
    assert res["status"] != "broken"


def test_check_pack_source_missing_required_member_is_broken(tmp_path):
    """源缺必备成员（删 rfc.tmpl.md）→ check 判 broken（守源缺失分支·非形同虚设）。"""
    troot = _fake_full_pack_source(tmp_path / "tpl")
    (troot / "pack" / "rfc.tmpl.md").unlink()  # 删源必备成员
    proj = tmp_path / "sky-policy-review"
    proj.mkdir()
    res = check_pack(proj, templates_root=troot)
    assert res["status"] == "broken"


def test_check_pack_source_missing_member_names_it(tmp_path):
    """守源 broken detail 列出缺失的必备成员名（rfc.tmpl.md·定位可读）。"""
    troot = _fake_full_pack_source(tmp_path / "tpl")
    (troot / "pack" / "rfc.tmpl.md").unlink()
    proj = tmp_path / "sky-policy-review"
    proj.mkdir()
    res = check_pack(proj, templates_root=troot)
    assert "rfc.tmpl.md" in res["detail"]


def test_check_pack_source_missing_artifact_layout_is_broken(tmp_path):
    """源缺 artifact-layout.md（W25-S3 必备）→ broken（守源覆盖全 PACK_REQUIRED_MEMBERS）。"""
    troot = _fake_full_pack_source(tmp_path / "tpl")
    (troot / "pack" / "artifact-layout.md").unlink()
    proj = tmp_path / "sky-policy-review"
    proj.mkdir()
    res = check_pack(proj, templates_root=troot)
    assert res["status"] == "broken"
    assert "artifact-layout.md" in res["detail"]


def test_pack_required_members_includes_rfc_and_artifact_layout():
    """守源必备清单含 W25 新增两成员（防漏守·常量层独立断言）。"""
    assert "rfc.tmpl.md" in PACK_REQUIRED_MEMBERS
    assert "artifact-layout.md" in PACK_REQUIRED_MEMBERS


# ── AC-S2-1 综合（逐项独立断言：清单含 + 退役不装 + check 退役态 ok）─────────────────────────
def test_rfc_template_in_pack_and_retired(tmp_path):
    # 清单含（pack 模板源仍含 rfc.tmpl.md·随 plugin 分发·退役只退 .sky/pack 副本不退源）
    src_names = {p.name for p in _src_pack().iterdir() if p.is_file()}
    assert RFC_TMPL in src_names
    # P25 退役：业务项目 converge 不装副本
    proj = tmp_path / "sky-policy-review"
    proj.mkdir()
    converge_pack(proj)
    dst = proj / ".sky" / "pack" / RFC_TMPL
    assert not dst.exists()
    # check 退役态 ok（无副本=正确态·读 plugin 正本）
    assert check_pack(proj)["status"] == "ok"
