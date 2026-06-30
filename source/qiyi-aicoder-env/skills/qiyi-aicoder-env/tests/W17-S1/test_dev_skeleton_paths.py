"""dev/ 骨架 auto-heal 落位 dev/staging|rfc-preview|subagent-share（W17-S1 UAT-S1-1/3/4）。

P2-a（watchdog 死链清理）后：本文件只测 dev_skeleton 通用骨架（六 agent 协同层），
原 UAT-S1-2 watchdog 心跳/abort 路径测试随 sky-agent-watchdog.py 一并移除
（见 test_no_watchdog_residue.py 守门）。dev_skeleton 生产入口 = checks/qiyi_env_check.py
run_repair → repair_dev_skeleton，独立于 watchdog（watchdog 删除不影响）。

机械绑 contract.yaml acceptance（禁 assert X or Y）：
  - test_w17_s1_dev_skeleton_created          (UAT-S1-1)
  - test_w17_s1_staging_rfc_preview_in_dev    (UAT-S1-3)
  - test_w17_s1_dev_visible_non_hidden        (UAT-S1-4)
"""
import importlib.util
import sys
from pathlib import Path

import pytest

# parent.parent.parent = skill root（与 tests/W17-S2 同模式）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"

# round 2（路 2 finding #1/#2 治根）：UAT-S1-1/UAT-S1-3 驱动真实 auto-heal
# 生产入口 checks/qiyi_env_check.py（不再手动调 watchdog.ensure_dev_skeleton 假绿）。
_spec_ec = importlib.util.spec_from_file_location(
    "qiyi_env_check_w17s1", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec_ec)
sys.modules[_spec_ec.name] = ec
_spec_ec.loader.exec_module(ec)


@pytest.fixture
def fake_project(tmp_path, monkeypatch):
    """模拟业务项目根（非自指）：放 5 项现状成品，dev/ 由生产 auto-heal 建。

    隔离 fake HOME 避免污染 host 全局 agents/scripts（run_repair 会修全局件）。
    """
    root = tmp_path / "biz-proj"
    root.mkdir()
    (root / "SKILL.md").write_text("# skill", encoding="utf-8")
    (root / "selftest.py").write_text("# selftest", encoding="utf-8")
    (root / "checks").mkdir()
    (root / "templates").mkdir()
    (root / ".gitignore").write_text("dev/\n", encoding="utf-8")
    # 隔离 fake HOME（host 零接触）
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    return root


# ─────────────────────────────────────────────────────────────────────────────
# test_w17_s1_dev_skeleton_created（UAT-S1-1）—— 真集成：驱动 auto-heal
# ─────────────────────────────────────────────────────────────────────────────
def test_w17_s1_dev_skeleton_created(fake_project):
    """业务项目跑生产 auto-heal（run_repair）后 dev/ 骨架真建出（UAT-S1-1）。"""
    ec.run_repair(fake_project)

    dev_root = fake_project / "dev"
    # dev/ 根存在（W26-S2 DR15 退役顶层骨架·只建 dev/ 根·per-W 子结构由 repair_per_w_skeleton 建）
    assert dev_root.exists()
    assert dev_root.is_dir()
    # DR15 退役：顶层三子目录不再建（staging/rfc-preview/subagent-share 无消费方）
    assert not (dev_root / "staging").exists()
    assert not (dev_root / "rfc-preview").exists()
    assert not (dev_root / "subagent-share").exists()

    # 项目根成品 6 项齐（逐项独立断言，禁 assert X or Y）
    assert (fake_project / "SKILL.md").exists()
    assert (fake_project / "selftest.py").exists()
    assert (fake_project / "checks").exists()
    assert (fake_project / "templates").exists()
    assert (fake_project / ".gitignore").exists()
    assert (fake_project / "dev").exists()


def test_w17_s1_dev_skeleton_idempotent(fake_project):
    """幂等：重复跑生产 auto-heal 不抛、不破坏已有内容（W26-S2 DR15 退役后 dev/ 根下放哨兵）。"""
    ec.run_repair(fake_project)
    # DR15 退役顶层骨架后·在 dev/ 根放个文件（非 staging·已退役），再跑一次，文件应保留
    sentinel = fake_project / "dev" / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")
    ec.run_repair(fake_project)
    assert sentinel.exists()
    assert sentinel.read_text(encoding="utf-8") == "keep"


# ─────────────────────────────────────────────────────────────────────────────
# test_w17_s1_staging_rfc_preview_in_dev（UAT-S1-3）—— W26-S2 DR15 退役适配
# ─────────────────────────────────────────────────────────────────────────────
def test_w17_s1_staging_rfc_preview_in_dev(fake_project):
    """W26-S2 DR15 退役：dev/staging、dev/rfc-preview 顶层骨架不再建（无消费方·UAT-S1-3）。

    ⚠️ W26-S2 DR15 退役适配（RFC §3.12）：原验「staging 落 dev/staging/、rfc-preview 落
    dev/rfc-preview/（auto-heal 真建）」·该顶层骨架 W26 已退役（无消费方·六 agent IO 全走
    dev/{W}/subagent-share/·顶层无消费方）·本测试改验「auto-heal 后顶层 staging/rfc-preview 不再建」。
    """
    ec.run_repair(fake_project)
    dev_root = fake_project / "dev"

    # DR15 退役：staging 顶层骨架不再建（无消费方·per-W 子结构由 repair_per_w_skeleton 建）
    assert not (dev_root / "staging").exists()
    # DR15 退役：rfc-preview 顶层骨架不再建
    assert not (dev_root / "rfc-preview").exists()


# ─────────────────────────────────────────────────────────────────────────────
# test_w17_s1_dev_visible_non_hidden（UAT-S1-4）—— 真集成：驱动 auto-heal
# ─────────────────────────────────────────────────────────────────────────────
def test_w17_s1_dev_visible_non_hidden(fake_project):
    """dev/ 为非 hidden 目录（名不以 . 开头·W26-S2 DR15 退役后只验 dev/ 根·UAT-S1-4）。"""
    ec.run_repair(fake_project)
    dev_root = fake_project / "dev"

    # dev/ 为非 hidden 目录（名不以 . 开头·artifact-root IDE 可见·DR15 退役后保留此契约）
    assert dev_root.name == "dev"
    assert not dev_root.name.startswith(".")
    # dev/ 根建出且可见（DR15 退役顶层骨架·subagent-share 不再在顶层·改验 dev/ 根本身）
    assert dev_root.is_dir()
