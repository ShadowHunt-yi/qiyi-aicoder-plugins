"""W21-FINISH-S4 — 删 run_repair 里 W12 脚本/memory install-if-missing 分发（与 S8 SHA-256 收敛冲突）。

收尾接线 Step 4（删除类·单独 commit 可回滚）：W12 的脚本/memory install-if-missing 与
W21-S8 SHA-256 收敛语义相反（已存在就跳过 vs 漂移就覆盖）→ 删调用点·heal four_treatments 接管。

W27-S4 适配（W12 评估族整族删·本文件随之收窄到 memory 维度 + AC3 静态守卫）：
  - 原 AC1/AC2 的 **scripts 主角**（sky-rfc-quality-check.py）已整族删（模板源删 +
    SCRIPT_DRIFT_NAMES 清空 + 收编 _SCRIPT_ORPHAN_DENYLIST 清残留）→ scripts 维度测试删除
    （收敛机制本身由 tests/W21-S8 + tests/W21-FINISH-S0 以合成脚本名继续覆盖）；
  - 原 AC4「rfc agent 分流保留」（repair_rfc_reviewer/repair_rfc_risk_checker 调用仍在）
    语义反转——两 agent 连同 repair_* 函数已删·AC4 测试删除（删除态由 tests/W27-S4 守）；
  - 保留：memory 维度 AC1/AC2（feedback_rfc_traps.md 不在删除清单·heal 收敛继续管）+
    AC3 静态守卫（run_repair 体内无 repair_rfc_quality_check/repair_rfc_traps_memory 调用·
    函数删除后该断言依然成立且防回潮）。

本文件验（W27-S4 后 5 用例）：
  前置  memory 源同一性（W12 memory 源 == S8 源·字节级同一份）；
  AC1（memory）漂移 → run_repair 后 == 源（heal four_treatments 接管）；
  AC2（memory）缺失 → run_repair 后装入（==源·唯一装入路径）；
  AC3 run_repair 体内无 repair_rfc_quality_check()/repair_rfc_traps_memory() 调用（静态源码断言）。

铁律：
- ⛔ `assert X or Y` 二选一禁用；多判据独立 assert（W15 D1-F·项目断言铁律）。✅ `assert x in {...}` 合法。
- ✅ iso_home 三重隔离（monkeypatch HOME + setattr sec.Path.home + delenv SKY_AGENTS_TARGET）·
   ⛔ 绝不碰真实 ~/.claude/agents、~/.claude/scripts、~/.claude/memory（本会话刚发生写真实全局事故）。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
"""
from __future__ import annotations

import ast
import hashlib
import inspect
import sys
from pathlib import Path

import pytest

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    run_repair,
)

TEMPLATES_AGENTS = CHECKS_DIR.parent / "templates" / "agents"
# W12 memory 源 == S8 源（字节级同一份·主 agent 前置已核实·scripts 源 W27-S4 已删）
SRC_MEMORY = CHECKS_DIR.parent / "templates" / "memory" / "feedback_rfc_traps.md"


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# fixtures（三重隔离 HOME·镜像 W21-FINISH-S3·绝不碰真实 ~/.claude）
# ---------------------------------------------------------------------------

@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """三重隔离 HOME → tmp_path/home·绝不碰真实 ~/.claude。"""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    # 非交互（身份登记软跳过·不阻塞）
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")
    return home


def _make_business_project(tmp_path: Path) -> Path:
    """造 is_self_repo=False 的业务项目根（无明牌·名非 qiyi-aicoder-env）。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    return biz


def _seed_global_agents(home: Path) -> Path:
    """全局装真实 agent 基线（使用态 == 源·四态壳 Step1 no-op·不干扰 scripts/memory 验证）。"""
    g = home / ".claude" / "agents"
    g.mkdir(parents=True, exist_ok=True)
    for n in AGENT_NAMES:
        (g / f"{n}.md").write_text(
            (TEMPLATES_AGENTS / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")
    return g


# ===========================================================================
# 前置——源同一性核实（W12 源 == S8 源·删 W12 安全的物理前提）
# ===========================================================================

def test_s4_w12_source_equals_s8_source_memory():
    """W12 RFC_TRAPS_MEMORY_TEMPLATE == S8 converge_source_root()/memory/ 同一文件（字节级）。"""
    w12_src = sec.RFC_TRAPS_MEMORY_TEMPLATE
    s8_src = sec.converge_source_root() / "memory" / "feedback_rfc_traps.md"
    assert w12_src.is_file()
    assert s8_src.is_file()
    assert _sha(w12_src) == _sha(s8_src)


# ===========================================================================
# AC1 — 删除安全回归（核心）：scripts/memory 漂移 → heal four_treatments 收敛回源
# ===========================================================================

def test_s4_run_repair_business_memory_drift_converged_after_w12_removed(iso_home, tmp_path):
    """AC1（memory）：全局 memory 副本**漂移**（!=源）→ run_repair 后 == 源（heal four_treatments 接管）。

    与脚本同——W12 repair_rfc_traps_memory「缺则装」不覆盖漂移；heal SHA-256 收敛漂移→覆盖。
    """
    biz = _make_business_project(tmp_path)
    _seed_global_agents(iso_home)
    memory_target = sec._rfc_traps_memory_target()  # ~/.claude/memory/feedback_rfc_traps.md
    memory_target.parent.mkdir(parents=True, exist_ok=True)
    # 篡改：存在但 != 源（漂移）
    memory_target.write_text(
        SRC_MEMORY.read_text(encoding="utf-8") + "\n# S4 MEMORY DRIFT\n", encoding="utf-8")
    assert _sha(memory_target) != _sha(SRC_MEMORY)

    run_repair(biz)

    assert _sha(memory_target) == _sha(SRC_MEMORY)
    assert "S4 MEMORY DRIFT" not in memory_target.read_text(encoding="utf-8")


# ===========================================================================
# AC2 — 首装不丢：scripts/memory 缺失 → heal 装入（删 W12 后唯一装入路径·真验边界）
# ===========================================================================

def test_s4_run_repair_business_memory_missing_installed_after_w12_removed(iso_home, tmp_path):
    """AC2（memory）：全局 memory 副本**缺失** → run_repair 后被装入（==源·删 W12 后唯一装入路径）。"""
    biz = _make_business_project(tmp_path)
    _seed_global_agents(iso_home)
    memory_target = sec._rfc_traps_memory_target()
    assert not memory_target.exists()

    run_repair(biz)

    assert memory_target.is_file()
    assert _sha(memory_target) == _sha(SRC_MEMORY)


# ===========================================================================
# AC3 — W12 调用点已移除（静态源码断言·删除前 RED / 删除后 GREEN·驱动本次删除）
# ===========================================================================

def _run_repair_body_call_names() -> set:
    """解析 run_repair 函数体的所有顶层调用名（AST·静态·不执行）。

    返回 run_repair 体内被调用的函数名集合（ast.Call → func.id / func.attr）。
    用于断言 W12 两调用点已移除 + rfc agent 两调用点保留（精准·不靠正则误伤注释/文档串）。
    """
    src = inspect.getsource(run_repair)
    tree = ast.parse(src)
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                names.add(f.id)
            elif isinstance(f, ast.Attribute):
                names.add(f.attr)
    return names


def test_s4_run_repair_no_rfc_quality_check_call():
    """AC3（脚本）：run_repair 体内**无** repair_rfc_quality_check() 调用（W12 脚本 install-if-missing 已删）。

    删除前 RED（调用还在）→ 删除后 GREEN（驱动本次删除）。AST 解析·精准不误伤注释。
    """
    called = _run_repair_body_call_names()
    assert "repair_rfc_quality_check" not in called


def test_s4_run_repair_no_rfc_traps_memory_call():
    """AC3（memory）：run_repair 体内**无** repair_rfc_traps_memory() 调用（W12 memory install-if-missing 已删）。"""
    called = _run_repair_body_call_names()
    assert "repair_rfc_traps_memory" not in called


# ===========================================================================
# （原 AC4「rfc agent 分流保留」3 用例已随 W27-S4 整族删除移除——两 rfc agent 及其
#   repair_* 函数已删·「不再被装」的删除态守卫见 tests/W27-S4/test_w27_s4_deletion.py）
# ===========================================================================

if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
