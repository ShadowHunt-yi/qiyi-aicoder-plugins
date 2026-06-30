"""W17-S1 round 2 · dev/ 骨架接入 auto-heal 生产链路（路 2 对抗 finding #1/#2 治根）。

round 1 真问题（路 2 对抗评审）：
  - ensure_dev_skeleton / dev_staging_dir / dev_rfc_preview_dir 只在 watchdog 定义、
    只被 tests 手动调用，**生产代码零调用** → 业务项目跑 skill auto-heal 后 dev/staging、
    dev/rfc-preview 永不被建，违 RFC UAT-1「业务项目跑 skill auto-heal 后产 dev/ 骨架」契约。
  - round 1 测试自己手动调 ensure_dev_skeleton 再断言目录存在 = UAT-1 假绿
    （验的是函数本身，不是生产集成）。

本模块治根：驱动**真实 auto-heal/repair 入口**（checks/qiyi_env_check.py run_repair）——
  - 业务项目（fake project，非自指）跑 auto-heal 后 dev/ 骨架真建出；
  - 开发仓自指（is_self_repo 真）时 skip、不建 dev/（§5 自指豁免，复用 check_pack
    同一 is_self_repo() 判据）；
  - ⛔ 不再手动调 ensure_dev_skeleton —— 入口必须是 auto-heal。

被测：checks/qiyi_env_check.py
  - repair_dev_skeleton(project_root)   : auto-heal 链路建 dev/ 骨架 + 自指豁免
  - run_repair(project_root)            : 唯一修复编排路径，串入 dev_skeleton 项

S1 边界：不碰 done flag（S2）、--artifact-root 默认值（S2）、门禁 check_a/b/d（S3）。
"""
import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W17-S1/ → parent.parent.parent = skill root
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"

_spec = importlib.util.spec_from_file_location(
    "qiyi_env_check_w17s1_autoheal", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# dev/ 一级骨架子目录（§2.5.2 · 与 watchdog DEV_SKELETON_SUBDIRS 同源）
DEV_SUBDIRS = ("staging", "rfc-preview", "subagent-share")


@pytest.fixture
def fake_project(tmp_path):
    """模拟一个业务项目根（非自指）：放 5 项现状成品，dev/ 待 auto-heal 建。

    关键：basename 不是 qiyi-aicoder-env，且无 templates/agents/qiyi-generator.md
    + templates/pack/ → is_self_repo()=False（业务项目，dev/ 应被建）。
    """
    root = tmp_path / "biz-proj"
    root.mkdir()
    (root / "SKILL.md").write_text("# skill", encoding="utf-8")
    (root / "selftest.py").write_text("# selftest", encoding="utf-8")
    (root / "checks").mkdir()
    (root / "templates").mkdir()
    (root / ".gitignore").write_text("dev/\n", encoding="utf-8")
    return root


@pytest.fixture
def fake_self_repo(tmp_path):
    """模拟开发仓自指：满足 is_self_repo() 三判据 AND。

    判据 #1 basename == qiyi-aicoder-env
    判据 #2 templates/agents/qiyi-generator.md 文件指纹存在
    判据 #3 templates/pack/ 目录存在
    → is_self_repo()=True → dev/ 骨架 auto-heal 应 skip。
    """
    root = tmp_path / "qiyi-aicoder-env"
    root.mkdir()
    (root / "SKILL.md").write_text("# skill", encoding="utf-8")
    (root / "selftest.py").write_text("# selftest", encoding="utf-8")
    (root / "checks").mkdir()
    agents = root / "templates" / "agents"
    agents.mkdir(parents=True)
    (agents / "qiyi-generator.md").write_text("# generator", encoding="utf-8")
    (root / "templates" / "pack").mkdir(parents=True)
    (root / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵（is_self_repo 新判据 #2/#3）
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    (root / ".gitignore").write_text("dev/\n", encoding="utf-8")
    return root


# ─────────────────────────────────────────────────────────────────────────────
# repair_dev_skeleton 直接接口 —— auto-heal 链路单元（非手动调 watchdog 假绿）
# ─────────────────────────────────────────────────────────────────────────────
def test_repair_dev_skeleton_builds_dev_for_biz_project(fake_project):
    """业务项目（非自指）跑 repair_dev_skeleton → dev/ 骨架真建出。"""
    r = ec.repair_dev_skeleton(fake_project)

    dev_root = fake_project / "dev"
    assert dev_root.exists()
    assert dev_root.is_dir()
    # 三子目录逐项独立断言（禁 assert X or Y）
    assert not (dev_root / "staging").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "staging").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "rfc-preview").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "rfc-preview").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "subagent-share").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "subagent-share").exists()  # DR15 退役顶层骨架·不再建
    # 回执 status == ok（纳入 all_ok 闭环）
    assert r["item"] == "dev_skeleton"
    assert r["status"] == "ok"


def test_repair_dev_skeleton_builds_dev_for_self_repo(fake_self_repo):
    """P2B-S1（A1 · 反转 W17-S1 自指豁免）：自指仓**也建** dev/（破豁免盲区）。

    旧契约（反转前）：is_self_repo 真 → skip 不建 dev/ + 返回 SELF_REPO_EXEMPT_MSG。
    新契约（P2B-S1 A1 · RFC v0.3 §2.5）：豁免本意「不污染开发仓 git」实际反让 plugin 根
    最脏 → 自指仓也建 dev/ + 收编散落产物，统一正常 ok 语义。
    """
    # 前置自检：fixture 确实满足 is_self_repo()
    assert ec.is_self_repo(fake_self_repo) is True

    r = ec.repair_dev_skeleton(fake_self_repo)

    # A1：dev/ 骨架被建（不再 skip）—— 逐项独立断言
    dev_root = fake_self_repo / "dev"
    assert dev_root.exists()
    assert dev_root.is_dir()
    assert not (dev_root / "staging").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "rfc-preview").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "subagent-share").exists()  # DR15 退役顶层骨架·不再建
    # 回执 status 转正常 ok（不再 self-repo exempt）
    assert r["item"] == "dev_skeleton"
    assert r["status"] == "ok"
    assert r["status"] != ec.SELF_REPO_EXEMPT_MSG


def test_repair_dev_skeleton_idempotent(fake_project):
    """幂等：重复跑不抛、不破坏已有内容。"""
    ec.repair_dev_skeleton(fake_project)
    sentinel = fake_project / "dev" / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")
    ec.repair_dev_skeleton(fake_project)  # 第二次
    assert sentinel.exists()
    assert sentinel.read_text(encoding="utf-8") == "keep"


# ─────────────────────────────────────────────────────────────────────────────
# run_repair 编排集成 —— 真实 auto-heal 入口驱动（UAT-1 真绿）
# ─────────────────────────────────────────────────────────────────────────────
def test_run_repair_builds_dev_skeleton_for_biz_project(fake_project, monkeypatch):
    """业务项目跑 run_repair（auto-heal 唯一编排路径）→ dev/ 骨架被建出。

    这是 UAT-1 真集成断言：不手动调 ensure_dev_skeleton，而驱动生产 run_repair。
    隔离 HOME 避免污染 host 全局 agents/scripts。
    """
    # 隔离 fake HOME（host 零接触）
    iso_home = fake_project.parent / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))

    results = ec.run_repair(fake_project)

    # run_repair 结果含 dev_skeleton 项
    items = {r["item"] for r in results}
    assert "dev_skeleton" in items

    # dev/ 骨架真建出（生产编排集成，非手动调）
    dev_root = fake_project / "dev"
    assert dev_root.exists()
    assert not (dev_root / "staging").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "rfc-preview").exists()  # DR15 退役顶层骨架·不再建
    assert not (dev_root / "subagent-share").exists()  # DR15 退役顶层骨架·不再建


def test_run_repair_builds_dev_skeleton_for_self_repo(fake_self_repo, monkeypatch):
    """P2B-S1（A1 · 反转）：自指仓跑 run_repair → dev_skeleton 项正常 ok，dev/ 被建。

    旧契约：dev_skeleton 项标 SELF_REPO_EXEMPT_MSG + dev/ 不建。
    新契约（A1）：自指仓也建 dev/，dev_skeleton 项转正常 ok（破豁免盲区）。
    """
    iso_home = fake_self_repo.parent / "iso_HOME2"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))

    results = ec.run_repair(fake_self_repo)

    matching = [r for r in results if r["item"] == "dev_skeleton"]
    assert len(matching) == 1
    assert matching[0]["status"] == "ok"
    assert matching[0]["status"] != ec.SELF_REPO_EXEMPT_MSG
    # A1：dev/ 骨架被建（不再 skip）
    assert (fake_self_repo / "dev").exists()
    assert not (fake_self_repo / "dev" / "staging").exists()  # DR15 退役顶层骨架·不再建


def test_run_repair_dev_skeleton_does_not_break_all_ok(fake_project, monkeypatch):
    """dev_skeleton 项 status=ok 不破坏 all_ok 闭环语义（业务项目侧）。"""
    iso_home = fake_project.parent / "iso_HOME3"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))

    results = ec.run_repair(fake_project)
    matching = [r for r in results if r["item"] == "dev_skeleton"]
    assert len(matching) == 1
    # 业务项目建成功 → ok（不引入新的 all_ok 阻断点）
    assert matching[0]["status"] == "ok"
