"""W21-FINISH-S0 — heal_self_repo / heal_business_project 保留 scripts/memory 漂移收敛。

收尾接线 Step 0：删 W12 install-if-missing 的必要前置。

问题（BUG）:
  heal_self_repo (L1463-1464) / heal_business_project (L1605-1606) 调 check_four_symptoms
  拿到诊断后，把 diagnosis["drift"] **整个替换**成只剩 global_agents——
  把 check 已诊断出的 scripts/memory 漂移丢了 → repair_four_treatments 虽有 scripts/memory
  收敛能力（script_drift_converged/memory_drift_converged）也没诊断可处置 →
  scripts/memory 漂移在 heal_* 里永远不收敛。删 W12（rfc 脚本/memory install-if-missing
  分发）后 scripts/memory 彻底没人管。

改法（本测试驱动）:
  1. heal_self_repo / heal_business_project 新增可注入参数
     src_scripts/src_memory/scripts_target/memory_target（默认 None → 透传走既有默认·
     生产走默认·测试注入 tmp_path 隔离）。
  2. 调 check_four_symptoms 透传 scripts/memory 的 src/target（让漂移被诊断）。
  3. 构造 filtered_diagnosis 保留 scripts/memory 子键（不再整个替换成只剩 global_agents）。
     - self-repo: scripts/memory 各跑 _source_missing_failclosed（剔源缺失·标红）后放进
       filtered_diagnosis["drift"]["scripts"]/["memory"]。
     - business: agent 漂移仍清空（走删除路径）；scripts/memory 漂移保留（对称做源缺失 fail-closed）。
  4. 调 repair_four_treatments 透传 scripts/memory src/target。
  5. 返回 dict 把 scripts/memory source_missing 纳入·源缺失也让 health.red=True。

边界结论（钉死·见 progress.md 阶段 A）:
  _content_drifted（L286）对「落位缺失但源在」返回 True（缺件=漂移·待装入）→
  _converge_file_to_source「缺→装」首装。故 scripts/memory 全局副本**缺失**时·只要源在·
  heal_* 透传诊断给 repair → 装入（首装能力保留·删 W12 install-if-missing 不丢首装）。
  本测试 test_*_global_copy_missing_installs_it 钉死该结论。

铁律:
- ⛔ `assert X or Y` 二选一断言禁用；多判据独立 assert（W15 D1-F）。
- ✅ `assert x in {...}` 集合断言合法。
- ✅ iso_home 隔离（照抄 W21-S8）：monkeypatch HOME + setattr sec.Path.home + delenv
   SKY_AGENTS_TARGET·绝不碰真实 ~/.claude/scripts、~/.claude/memory、~/.claude/agents。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，把 checks 目录加入 sys.path 后 import 模块（照抄 W21-S8 范式）
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    MARKER_DEV_REPO_TOKEN,
    heal_business_project,
    heal_self_repo,
)

# W27-S4 适配：原分发脚本 sky-rfc-quality-check.py 整族删（生产 SCRIPT_DRIFT_NAMES 清空·
#   残留走 _SCRIPT_ORPHAN_DENYLIST 清）。heal 的脚本类漂移收敛**机制**保留——本文件用合成
#   分发脚本名 + script_drift_subject fixture（monkeypatch 注入名单）继续验机制不丢。
SCRIPT_FNAME = "sky-demo-dist.py"
MEMORY_FNAME = "feedback_rfc_traps.md"


# ---------------------------------------------------------------------------
# fixture helpers — 受控目录构造（tmp_path·iso_home·绝不碰真实环境）
# ---------------------------------------------------------------------------

@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """隔离 HOME → tmp_path/home（全局 scripts/memory/agents 全落 tmp·绝不碰真实 ~/.claude）。

    照抄 W21-S8 iso_home：① monkeypatch HOME；② setattr sec.Path.home（双保险）；
    ③ delenv SKY_AGENTS_TARGET（防 agent 落点被环境变量旁路到真实目录）。
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


@pytest.fixture
def script_drift_subject(monkeypatch):
    """W27-S4：注入合成分发脚本名到生产 SCRIPT_DRIFT_NAMES（生产名单已清空·机制保留验证用）。"""
    monkeypatch.setattr(sec, "SCRIPT_DRIFT_NAMES", (SCRIPT_FNAME,))


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _make_self_repo(tmp_path: Path) -> Path:
    """造一个被 is_self_repo 认作开发仓的项目根（明牌哨兵三判据全满足）。

    判据：① basename == qiyi-aicoder-env；② DEV-REPO-MARKER.md 在；③ frontmatter 含暗号。
    """
    pr = tmp_path / "qiyi-aicoder-env"
    pr.mkdir()
    (pr / "DEV-REPO-MARKER.md").write_text(
        f"---\n{MARKER_DEV_REPO_TOKEN}\n---\n开发仓明牌\n", encoding="utf-8")
    return pr


def _make_business(tmp_path: Path) -> Path:
    """造一个普通业务项目根（无明牌·is_self_repo=False）。"""
    pr = tmp_path / "sky-policy-review"
    pr.mkdir()
    return pr


def _seed_agent_src(tmp_path: Path, name: str = "agents") -> Path:
    """造 agent 源目录（空·只要目录在·本 Step 不验 agent 收敛细节）。"""
    src = tmp_path / name
    src.mkdir(parents=True, exist_ok=True)
    return src


def _seed_script_src(tmp_path: Path, content: str = "SCRIPT-SRC\n") -> Path:
    src = tmp_path / "tpl_scripts"
    src.mkdir(parents=True, exist_ok=True)
    (src / SCRIPT_FNAME).write_text(content, encoding="utf-8")
    return src


def _seed_memory_src(tmp_path: Path, content: str = "MEMORY-SRC\n") -> Path:
    src = tmp_path / "tpl_memory"
    src.mkdir(parents=True, exist_ok=True)
    (src / MEMORY_FNAME).write_text(content, encoding="utf-8")
    return src


def _scripts_target(iso_home: Path) -> Path:
    d = iso_home / ".claude" / "scripts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _memory_target(iso_home: Path) -> Path:
    d = iso_home / ".claude" / "memory"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _seed_global_script(iso_home: Path, content: str) -> Path:
    d = _scripts_target(iso_home)
    p = d / SCRIPT_FNAME
    p.write_text(content, encoding="utf-8")
    return p


def _seed_global_memory(iso_home: Path, content: str) -> Path:
    d = _memory_target(iso_home)
    p = d / MEMORY_FNAME
    p.write_text(content, encoding="utf-8")
    return p


# ═════════════════════════════════════════════════════════════════════════════
# 1 — heal_self_repo：scripts/memory 全局副本漂移（!=源）→ 真收敛（副本变 ==源）
# ═════════════════════════════════════════════════════════════════════════════

def test_heal_self_repo_converges_script_memory_drift(tmp_path, iso_home, script_drift_subject):
    """heal_self_repo 造 scripts/memory 全局副本漂移（!=源）→ treatment 的
    script_drift_converged / memory_drift_converged 非空（真收敛·副本变 ==源）。

    钉死 BUG 修复：现状 heal_self_repo 把 drift 整个替换成只剩 global_agents →
    scripts/memory 永不收敛。改后保留 scripts/memory 子键 → repair 收敛。
    """
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    script_src = _seed_script_src(tmp_path, "SCRIPT-AUTHORITY\n")
    mem_src = _seed_memory_src(tmp_path, "MEMORY-AUTHORITY\n")
    s_tgt = _scripts_target(iso_home)
    m_tgt = _memory_target(iso_home)
    # 全局两副本都漂移（内容 != 源·待收敛覆盖）
    script_landed = _seed_global_script(iso_home, "SCRIPT-DRIFTED-LOCAL\n")
    mem_landed = _seed_global_memory(iso_home, "MEMORY-DRIFTED-LOCAL\n")

    out = heal_self_repo(
        pr, src_agents=agent_src,
        src_scripts=script_src, src_memory=mem_src,
        scripts_target=s_tgt, memory_target=m_tgt)

    treat = out["treatment"]
    # 断言 1（独立）：脚本被收敛（回执非空·真写盘）
    assert str(script_landed) in treat["script_drift_converged"]
    # 断言 2（独立）：memory 被收敛（回执非空·真写盘）
    assert str(mem_landed) in treat["memory_drift_converged"]
    # 断言 3（独立）：脚本副本收敛后 SHA-256 == 源（真覆盖·副本变 ==源）
    assert _sha256(script_landed) == _sha256(script_src / SCRIPT_FNAME)
    # 断言 4（独立）：memory 副本收敛后 SHA-256 == 源
    assert _sha256(mem_landed) == _sha256(mem_src / MEMORY_FNAME)
    # 断言 5（独立·守骨架）：is_self_repo 识别成立（走的是开发仓自愈分支·非空壳）
    assert out["is_self_repo"] is True


# ═════════════════════════════════════════════════════════════════════════════
# 2 — heal_self_repo：scripts/memory 源缺失 → source_missing 标红 + 该项不收敛（fail-closed）
# ═════════════════════════════════════════════════════════════════════════════

def test_heal_self_repo_script_memory_source_missing_fail_closed(tmp_path, iso_home, script_drift_subject):
    """heal_self_repo scripts/memory 源缺失 → source_missing 标红 + 该项不收敛（fail-closed 不瞎补）。

    源目录在但源文件缺（开发仓 templates/ 部分损坏）→ 不拿空/无源覆盖好副本。
    独立断言：标红（health.red=True / source_missing red）+ 不收敛（副本字节不变）。
    """
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    # 源目录存在但源文件缺（造空目录·不写源文件）
    script_src = tmp_path / "tpl_scripts_empty"
    script_src.mkdir()
    mem_src = tmp_path / "tpl_memory_empty"
    mem_src.mkdir()
    s_tgt = _scripts_target(iso_home)
    m_tgt = _memory_target(iso_home)
    # 全局两副本存在且内容固定（源缺失 → 不该被动·字节不变）
    script_landed = _seed_global_script(iso_home, "GOOD-LOCAL-SCRIPT\n")
    mem_landed = _seed_global_memory(iso_home, "GOOD-LOCAL-MEMORY\n")

    out = heal_self_repo(
        pr, src_agents=agent_src,
        src_scripts=script_src, src_memory=mem_src,
        scripts_target=s_tgt, memory_target=m_tgt)

    # 断言 1（独立·标红）：health.red=True（scripts/memory 源缺失即标红·可观测）
    assert out["health"]["red"] is True
    # 断言 2（独立·可观测）：scripts 源缺失纳入回执（source_missing 暴露·需人工补）
    assert SCRIPT_FNAME in out["source_missing_scripts"]["missing"]
    # 断言 3（独立·可观测）：memory 源缺失纳入回执
    assert MEMORY_FNAME in out["source_missing_memory"]["missing"]
    # 断言 4（独立·不收敛·fail-closed）：脚本副本字节不变（没拿空/无源覆盖好副本）
    assert script_landed.read_text(encoding="utf-8") == "GOOD-LOCAL-SCRIPT\n"
    # 断言 5（独立·不收敛·fail-closed）：memory 副本字节不变
    assert mem_landed.read_text(encoding="utf-8") == "GOOD-LOCAL-MEMORY\n"
    # 断言 6（独立·不收敛回执）：源缺失项不进收敛回执（剔出·不交 repair）
    assert str(script_landed) not in out["treatment"]["script_drift_converged"]
    assert str(mem_landed) not in out["treatment"]["memory_drift_converged"]


# ═════════════════════════════════════════════════════════════════════════════
# 3 — heal_self_repo：scripts/memory 全局副本缺失 → 装入（首装能力·删 W12 不丢·边界钉死）
# ═════════════════════════════════════════════════════════════════════════════

def test_heal_self_repo_global_copy_missing_installs_it(tmp_path, iso_home, script_drift_subject):
    """边界结论钉死：scripts/memory 全局副本**缺失**（源在）→ heal_self_repo **装入**。

    _content_drifted「落位缺失但源在 → True（缺件=漂移·待装入）」+ _converge_file_to_source
    「缺→装」→ 删 W12 install-if-missing 后首装能力靠此保留（不丢）。

    独立断言：缺失副本被装入（副本文件出现 + 内容 ==源 + 进收敛回执）。
    """
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    script_src = _seed_script_src(tmp_path, "SCRIPT-AUTHORITY-INSTALL\n")
    mem_src = _seed_memory_src(tmp_path, "MEMORY-AUTHORITY-INSTALL\n")
    # 全局目标目录存在但副本文件**缺失**（首装场景·删 W12 后这是唯一装入路径）
    s_tgt = _scripts_target(iso_home)
    m_tgt = _memory_target(iso_home)
    script_landed = s_tgt / SCRIPT_FNAME
    mem_landed = m_tgt / MEMORY_FNAME
    assert not script_landed.exists()  # 前置：副本不存在
    assert not mem_landed.exists()

    out = heal_self_repo(
        pr, src_agents=agent_src,
        src_scripts=script_src, src_memory=mem_src,
        scripts_target=s_tgt, memory_target=m_tgt)

    # 断言 1（独立·首装）：脚本副本被装入（文件出现）
    assert script_landed.is_file()
    # 断言 2（独立·首装）：memory 副本被装入（文件出现）
    assert mem_landed.is_file()
    # 断言 3（独立·内容）：装入内容 == 源
    assert _sha256(script_landed) == _sha256(script_src / SCRIPT_FNAME)
    assert _sha256(mem_landed) == _sha256(mem_src / MEMORY_FNAME)
    # 断言 4（独立·回执）：装入进收敛回执（可观测·缺→装也算收敛真写盘）
    assert str(script_landed) in out["treatment"]["script_drift_converged"]
    assert str(mem_landed) in out["treatment"]["memory_drift_converged"]


# ═════════════════════════════════════════════════════════════════════════════
# 4 — heal_business_project：scripts/memory 漂移收敛；agent 漂移仍清空（走删除·不收敛）
# ═════════════════════════════════════════════════════════════════════════════

def test_heal_business_project_converges_script_memory_not_agent(tmp_path, iso_home, script_drift_subject):
    """heal_business_project scripts/memory 漂移 → 收敛；agent 漂移仍清空
    （走删除路径·不收敛·treatment.drift_converged 不含 agent）。

    业务项目 agent 类业务 = 删回 plugin 原生（§1.5）·非「漂移→覆盖」→ drift.global_agents
    仍过滤掉不交 repair。scripts/memory 类则保留收敛（本 Step 修复点）。
    """
    pr = _make_business(tmp_path)
    # plugin 源 agents/ 含一个 agent（造业务项目全局 agent 副本漂移·验它**不**被覆盖收敛）
    agent_src = _seed_agent_src(tmp_path)
    (agent_src / "qiyi-planner.md").write_text(
        "version: 9.9.9\nPLUGIN-AGENT-SRC\n", encoding="utf-8")
    script_src = _seed_script_src(tmp_path, "SCRIPT-PLUGIN-SRC\n")
    mem_src = _seed_memory_src(tmp_path, "MEMORY-PLUGIN-SRC\n")
    s_tgt = _scripts_target(iso_home)
    m_tgt = _memory_target(iso_home)
    # 全局 agent 副本漂移（内容 != plugin 源·但 agent 走删除非覆盖·不该进 drift_converged）
    glob_agents = iso_home / ".claude" / "agents"
    glob_agents.mkdir(parents=True, exist_ok=True)
    agent_landed = glob_agents / "qiyi-planner.md"
    agent_landed.write_text("version: 1.0.0\nOLD-GLOBAL-AGENT\n", encoding="utf-8")
    # 全局 scripts/memory 副本漂移（!= 源·待收敛覆盖）
    script_landed = _seed_global_script(iso_home, "SCRIPT-DRIFTED-BIZ\n")
    mem_landed = _seed_global_memory(iso_home, "MEMORY-DRIFTED-BIZ\n")

    out = heal_business_project(
        pr, src_agents=agent_src,
        src_scripts=script_src, src_memory=mem_src,
        scripts_target=s_tgt, memory_target=m_tgt)

    treat = out["treatment"]
    # 断言 1（独立）：脚本被收敛（业务项目 scripts 类保留·真写盘）
    assert str(script_landed) in treat["script_drift_converged"]
    # 断言 2（独立）：memory 被收敛
    assert str(mem_landed) in treat["memory_drift_converged"]
    # 断言 3（独立·内容）：脚本副本收敛后 ==源
    assert _sha256(script_landed) == _sha256(script_src / SCRIPT_FNAME)
    assert _sha256(mem_landed) == _sha256(mem_src / MEMORY_FNAME)
    # 断言 4（独立·agent 走删除非覆盖）：agent 漂移不进 drift_converged（清空·不收敛）
    assert str(agent_landed) not in treat["drift_converged"]
    # 断言 5（独立·agent 走删除非覆盖）：agent 全局副本未被 plugin 源覆盖（内容仍是旧的·非 plugin 源）
    #   （agent 类只走 _delete_residual_managed_agents 删除·此例 plugin_root=None → fail-closed
    #    不删·但关键是**不被收敛覆盖**·内容不变成 plugin 源）
    assert "PLUGIN-AGENT-SRC" not in agent_landed.read_text(encoding="utf-8")
    # 断言 6（独立·守骨架）：business 分支成立（非空壳·is_self_repo=False）
    assert out["is_self_repo"] is False


def test_heal_business_project_script_memory_source_missing_fail_closed(tmp_path, iso_home, script_drift_subject):
    """heal_business_project scripts/memory 源缺失（plugin 源损坏）→ fail-closed 标红 +
    该项不收敛（与 self-repo 对称·诚实标注:本 Step TDD 设计决策）。

    业务项目源=plugin 安装位·同样可能源缺失（plugin 安装不全）→ 对称处理:不拿空源覆盖好副本。
    """
    pr = _make_business(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    # plugin scripts/memory 源目录在但源文件缺
    script_src = tmp_path / "biz_tpl_scripts_empty"
    script_src.mkdir()
    mem_src = tmp_path / "biz_tpl_memory_empty"
    mem_src.mkdir()
    s_tgt = _scripts_target(iso_home)
    m_tgt = _memory_target(iso_home)
    script_landed = _seed_global_script(iso_home, "GOOD-BIZ-SCRIPT\n")
    mem_landed = _seed_global_memory(iso_home, "GOOD-BIZ-MEMORY\n")

    out = heal_business_project(
        pr, src_agents=agent_src,
        src_scripts=script_src, src_memory=mem_src,
        scripts_target=s_tgt, memory_target=m_tgt)

    # 断言 1（独立·标红）：scripts/memory 源缺失 → changed 不因瞎补置位 + 副本字节不变
    assert script_landed.read_text(encoding="utf-8") == "GOOD-BIZ-SCRIPT\n"
    assert mem_landed.read_text(encoding="utf-8") == "GOOD-BIZ-MEMORY\n"
    # 断言 2（独立·可观测）：scripts 源缺失纳入回执
    assert SCRIPT_FNAME in out["source_missing_scripts"]["missing"]
    # 断言 3（独立·可观测）：memory 源缺失纳入回执
    assert MEMORY_FNAME in out["source_missing_memory"]["missing"]
    # 断言 4（独立·不收敛）：源缺失项不进收敛回执
    assert str(script_landed) not in out["treatment"]["script_drift_converged"]
    assert str(mem_landed) not in out["treatment"]["memory_drift_converged"]


# ═════════════════════════════════════════════════════════════════════════════
# 5 — 守骨架：heal_self_repo / heal_business_project 既有 agent 漂移收敛行为不破
#   （drift.global_agents 仍按既有语义·新增 scripts/memory 不影响 agent 收敛/删除）
# ═════════════════════════════════════════════════════════════════════════════

def test_heal_self_repo_agent_drift_still_converges(tmp_path, iso_home):
    """守骨架：heal_self_repo agent 漂移仍走收敛（drift.global_agents 收敛行为不被
    scripts/memory 扩展破坏·新增子键 additive）。"""
    pr = _make_self_repo(tmp_path)
    # agent 源含一个 agent（开发仓 templates/agents/）
    agent_src = _seed_agent_src(tmp_path)
    (agent_src / "qiyi-planner.md").write_text(
        "version: 2.0.0\nAGENT-SRC-AUTHORITY\n", encoding="utf-8")
    script_src = _seed_script_src(tmp_path, "SCRIPT-SRC\n")
    mem_src = _seed_memory_src(tmp_path, "MEMORY-SRC\n")
    s_tgt = _scripts_target(iso_home)
    m_tgt = _memory_target(iso_home)
    # 全局 agent 副本漂移（开发仓 agent 走收敛覆盖·与业务项目删除路径相反）
    glob_agents = iso_home / ".claude" / "agents"
    glob_agents.mkdir(parents=True, exist_ok=True)
    agent_landed = glob_agents / "qiyi-planner.md"
    agent_landed.write_text("version: 1.0.0\nOLD-AGENT\n", encoding="utf-8")
    _seed_global_script(iso_home, "SCRIPT-SRC\n")   # 一致·隔离变量
    _seed_global_memory(iso_home, "MEMORY-SRC\n")   # 一致·隔离变量

    out = heal_self_repo(
        pr, src_agents=agent_src, agents_target=glob_agents,
        src_scripts=script_src, src_memory=mem_src,
        scripts_target=s_tgt, memory_target=m_tgt)

    # 断言 1（独立·守骨架）：agent 漂移仍进 drift_converged（agent 收敛行为不被破坏）
    assert str(agent_landed) in out["treatment"]["drift_converged"]
    # 断言 2（独立）：agent 副本收敛后 ==源（开发仓 agent 走收敛覆盖）
    assert _sha256(agent_landed) == _sha256(agent_src / "qiyi-planner.md")
    # 断言 3（独立·additive）：scripts/memory 回执键仍在（扩展并列·不替换 agent）
    assert "script_drift_converged" in out["treatment"]
    assert "memory_drift_converged" in out["treatment"]


def test_heal_default_params_none_no_break(tmp_path, iso_home):
    """守骨架（零破坏）：新增 scripts/memory 参数默认 None → 不传时走既有默认·
    heal_self_repo / heal_business_project 仍正常返回结构（不抛·向后兼容）。

    生产调用不传 scripts/memory 参数（走默认 ~/.claude/scripts、~/.claude/memory·
    iso_home 已隔离）·验默认路径分支不崩 + 回执结构完整。
    """
    self_pr = _make_self_repo(tmp_path)
    biz_pr = _make_business(tmp_path)
    agent_src = _seed_agent_src(tmp_path)

    # 不传 scripts/memory 任何参数（全走默认·iso_home 隔离到 tmp 的 ~/.claude）
    out_self = heal_self_repo(self_pr, src_agents=agent_src)
    out_biz = heal_business_project(biz_pr, src_agents=agent_src)

    # 断言 1（独立）：self_repo 返回结构含新 source_missing_scripts/memory 键（可观测·不抛）
    assert "source_missing_scripts" in out_self
    assert "source_missing_memory" in out_self
    # 断言 2（独立）：business 同结构含新键
    assert "source_missing_scripts" in out_biz
    assert "source_missing_memory" in out_biz
    # 断言 3（独立·守骨架）：treatment 回执含 scripts/memory 收敛键（结构完整）
    assert "script_drift_converged" in out_self["treatment"]
    assert "memory_drift_converged" in out_self["treatment"]
    assert "script_drift_converged" in out_biz["treatment"]
    assert "memory_drift_converged" in out_biz["treatment"]
