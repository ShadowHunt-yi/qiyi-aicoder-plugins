"""bugfix — check_claude_md 漏查 §3 封条块内容漂移（check/converge 判据对齐·#1）。

性质：补 check_claude_md 漏跟 W19/W21 §3「封条块覆盖收敛」升级的 check 侧落地缺口。
  repair 侧 converge_claude_md_section 已升级为「sentinel(BEGIN/END)封条块内容收敛到==源」
  （封条之间覆盖·块外用户内容保留），但 check_claude_md 仍停在 _proj_claude_md_ok「关键词
  在位」判据（"研发流程"+"canonical" 在即 ok·**不查封条块==源**）。
  → 业务项目 §3 封条块漂移（关键词仍在）时 check 报 ok（假阴性漏报），但 auto-heal 会覆盖收敛
    → check 说健康、repair 却改了东西（check/repair 判据分叉·与 prompts_hook 同源病）。

正确态（== converge_claude_md_section 不动点·复用只读谓词 _claude_md_section_synced 镜像 converge 判定）：
  - 业务项目（is_self_repo=False）：§3 封条块==源 → ok·漂移 → 非 ok(需收敛)·封条损坏 → broken·没装 → missing；
  - 开发仓（is_self_repo=True）：保持只查在位、**豁免漂移**（对齐 heal_self_repo §3 豁免·CLAUDE.md 手写工作副本）。

判据对齐：封条块是「块前 prefix + BEGIN..END 封条块 + 块后 suffix」结构·必须只比封条块==源
  （⛔ 不能整文件 SHA-256·会把用户改块外内容误判成 §3 漂移）·与 converge no-op 判据(L2679)同尺子。

约束：stdlib-only / tmp_path 隔离 fake HOME / 跨平台 Path API / ⛔ 禁 `assert A or B`。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
CLAUDE_MD_BLOCK = SKILL_ROOT / "templates" / "claude-md-block.md"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_cmd_drift", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


def _src_block() -> str:
    """真实 §3 封条块源（含唯一有序 BEGIN..END·关键词「研发流程」「canonical」在内）。"""
    return CLAUDE_MD_BLOCK.read_text(encoding="utf-8").rstrip("\n")


def _drifted_block() -> str:
    """漂移块：封条内容改一字（保留 BEGIN/END 封条 + 关键词）→ 关键词判据仍 ok·封条块≠源。"""
    src = _src_block()
    drifted = src.replace("项目门禁", "项目门禁_DRIFT", 1)
    assert drifted != src, "fixture 前置：替换锚「项目门禁」应在源块内"
    assert "研发流程" in drifted and "canonical" in drifted, "漂移块须保留关键词（隔离 #1·非缺关键词的 missing）"
    assert ec._CLAUDE_MD_BLOCK_BEGIN_MARK in drifted and ec._CLAUDE_MD_BLOCK_END_MARK in drifted, \
        "漂移块须保留封条 sentinel（仍是有效封条块·只内容漂移）"
    return drifted


@pytest.fixture
def fake_global_ok(tmp_path, monkeypatch):
    """fake HOME + 全局 CLAUDE.md 含「场景分流」（check_claude_md global_ok=True·隔离 global 干扰）。"""
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    (iso_home / ".claude" / "CLAUDE.md").write_text(
        "# 全局规则\n## 场景分流铁律\nS1/S2/S3 ...\n", encoding="utf-8")
    return iso_home


# ═════════════════════════════════════════════════════════════════════════════
# 测试 1（核心·真红）：业务项目 §3 封条块漂移（关键词仍在）→ check 应非 ok
#   反例（当前 bug）：_proj_claude_md_ok 关键词判据「研发流程+canonical 在」→ ok（假阴性漏报）。
# ═════════════════════════════════════════════════════════════════════════════
def test_biz_section_drift_reports_not_ok(tmp_path, fake_global_ok):
    """业务项目 §3 封条块漂移（内容≠源·关键词仍在）→ check_claude_md 非 ok（对齐 converge 覆盖收敛）。"""
    biz = tmp_path / "my-biz-project"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False  # 前置：业务项目
    biz_md = "# 我的项目\n\n用户自有内容\n\n" + _drifted_block() + "\n\n用户块后内容\n"
    (biz / "CLAUDE.md").write_text(biz_md, encoding="utf-8")

    res = ec.check_claude_md(biz)
    assert res["status"] != "ok", (
        "业务项目 §3 封条块漂移（关键词仍在·内容≠源）应判非 ok（对齐 converge_claude_md_section "
        "覆盖收敛·auto-heal 会改它）·当前关键词判据漏报 ok；"
        f"实际 status={res['status']!r} detail={res.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# 测试 2：业务项目 §3 封条块==源 → ok（修复后仍 ok·不破坏正确场景）
# ═════════════════════════════════════════════════════════════════════════════
def test_biz_section_synced_is_ok(tmp_path, fake_global_ok):
    """业务项目 §3 封条块==源 → check_claude_md ok。"""
    biz = tmp_path / "my-biz-project"
    biz.mkdir()
    biz_md = "# 我的项目\n\n用户自有内容\n\n" + _src_block() + "\n\n用户块后内容\n"
    (biz / "CLAUDE.md").write_text(biz_md, encoding="utf-8")

    res = ec.check_claude_md(biz)
    assert res["status"] == "ok", (
        f"业务项目 §3 封条块==源应判 ok；实际 status={res['status']!r} detail={res.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# 测试 3：开发仓 §3 封条块漂移 → 豁免判 ok（对齐 heal_self_repo §3 豁免·CLAUDE.md 手写工作副本）
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_repo_section_drift_exempt_ok(tmp_path, fake_global_ok):
    """开发仓 §3 封条块漂移 → check_claude_md 豁免判 ok（开发仓 CLAUDE.md 手写·heal 不收敛）。"""
    dev_repo = tmp_path / "qiyi-aicoder-env"
    dev_repo.mkdir()
    (dev_repo / "DEV-REPO-MARKER.md").write_text(
        f"---\n{ec.MARKER_DEV_REPO_TOKEN}\n---\n# dev marker\n", encoding="utf-8")
    assert ec.is_self_repo(dev_repo) is True  # 前置：开发仓
    dev_md = "# 开发仓\n\n" + _drifted_block() + "\n"
    (dev_repo / "CLAUDE.md").write_text(dev_md, encoding="utf-8")

    res = ec.check_claude_md(dev_repo)
    assert res["status"] == "ok", (
        "开发仓 §3 封条块漂移应豁免判 ok（对齐 heal_self_repo §3 豁免·不查漂移）；"
        f"实际 status={res['status']!r} detail={res.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# 测试 4（真红·谓词未实现）：_claude_md_section_synced 谓词状态 ⟺ converge_claude_md_section 行为
#   synced ⟺ converge no-op（不写盘）·drifted ⟺ converge 写盘收敛（判据零分叉·锁定两实现不漂移）。
# ═════════════════════════════════════════════════════════════════════════════
def test_predicate_consistent_with_converge(tmp_path):
    """只读谓词 _claude_md_section_synced 与 converge_claude_md_section 实际行为一致（锁定不漂移）。"""
    biz = tmp_path / "my-biz-project"
    biz.mkdir()

    # case synced：封条块==源 → 谓词 synced ⟺ converge no-op（before==after）
    (biz / "CLAUDE.md").write_text("# x\n\n" + _src_block() + "\n", encoding="utf-8")
    assert ec._claude_md_section_synced(biz) == "synced"
    before = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    ec.converge_claude_md_section(biz)
    after = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert before == after, "synced 状态下 converge 应 no-op（不写盘）"

    # case drifted：封条块漂移 → 谓词 drifted ⟺ converge 写盘收敛（before!=after）
    (biz / "CLAUDE.md").write_text("# x\n\n" + _drifted_block() + "\n", encoding="utf-8")
    assert ec._claude_md_section_synced(biz) == "drifted"
    before2 = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    ec.converge_claude_md_section(biz)
    after2 = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert before2 != after2, "drifted 状态下 converge 应写盘收敛"


# ═════════════════════════════════════════════════════════════════════════════
# 测试 5（round2·F2 对抗评审补缺）：谓词其余 3 态 ⟺ converge 行为一致（机制锁定双实现不漂移）
#   补 test_predicate_consistent_with_converge 只测 synced/drifted 的浅断言缺口（Reviewer F2）。
#   not_installed⟺converge append写盘 · sentinel_broken⟺converge broken不写盘 · source_unreadable⟺converge failsafe不写盘。
# ═════════════════════════════════════════════════════════════════════════════
def test_predicate_consistent_with_converge_other_states(tmp_path):
    """谓词 not_installed/sentinel_broken/source_unreadable 态 ⟺ converge 实际行为一致（锁定不漂移）。"""
    # ── not_installed ⟺ converge append（无封条无 marker → 装封条·status ok·写盘）──
    biz1 = tmp_path / "biz_not_installed"
    biz1.mkdir()
    (biz1 / "CLAUDE.md").write_text("# 只有用户内容\n无封条无 marker\n", encoding="utf-8")
    assert ec._claude_md_section_synced(biz1) == "not_installed"
    before1 = (biz1 / "CLAUDE.md").read_text(encoding="utf-8")
    r1 = ec.converge_claude_md_section(biz1)
    after1 = (biz1 / "CLAUDE.md").read_text(encoding="utf-8")
    assert r1["status"] == "ok", "not_installed → converge append 应 status ok"
    assert before1 != after1, "not_installed → converge 应写盘（首装封条）"
    assert ec._CLAUDE_MD_BLOCK_BEGIN_MARK in after1, "converge append 后应含封条 BEGIN"

    # ── sentinel_broken ⟺ converge broken（半 sentinel：有 BEGIN 无 END → 报人工·不写盘）──
    biz2 = tmp_path / "biz_sentinel_broken"
    biz2.mkdir()
    half = "# x\n\n" + ec._CLAUDE_MD_BLOCK_BEGIN_MARK + " -->\n内容但无 END 封条\n"
    (biz2 / "CLAUDE.md").write_text(half, encoding="utf-8")
    assert ec._claude_md_section_synced(biz2) == "sentinel_broken"
    before2 = (biz2 / "CLAUDE.md").read_text(encoding="utf-8")
    r2 = ec.converge_claude_md_section(biz2)
    after2 = (biz2 / "CLAUDE.md").read_text(encoding="utf-8")
    assert r2["status"] == "broken", "sentinel_broken → converge 应报 broken（不吞块外内容）"
    assert before2 == after2, "sentinel_broken → converge 不写盘（保护 > 修漂移）"

    # ── source_unreadable ⟺ converge failsafe（block_src 不存在 → 不覆盖·failsafe）──
    biz3 = tmp_path / "biz_src_bad"
    biz3.mkdir()
    (biz3 / "CLAUDE.md").write_text("# x\n", encoding="utf-8")
    bad_src = tmp_path / "nonexistent_block.md"
    assert ec._claude_md_section_synced(biz3, block_src=bad_src) == "source_unreadable"
    before3 = (biz3 / "CLAUDE.md").read_text(encoding="utf-8")
    r3 = ec.converge_claude_md_section(biz3, block_src=bad_src)
    after3 = (biz3 / "CLAUDE.md").read_text(encoding="utf-8")
    assert r3.get("failsafe") is True, "source_unreadable → converge 应 failsafe"
    assert before3 == after3, "source_unreadable → converge 不写盘"
