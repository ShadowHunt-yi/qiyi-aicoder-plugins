"""W21-FINISH-S6 — scripts 类废弃残留清理（对称扩 agent orphan 到 scripts/.py）。

dogfood 暴露 gap（RFC §3.2 废弃残留 2·验收素材）：~/.claude/scripts/ 的废弃脚本
sky-agent-watchdog.py / qiyi-planner-gate.py（源 templates/scripts/ 已无）W21 清不掉——
_cleanup_orphan_agents 只清 ~/.claude/agents/ 的 {name}.md；_CONVERGE_ORPHAN_DENYLIST 只含
agent 名（无 .py）。本 Step 对称扩 agent orphan 三件套到 scripts 类让其闭环。

设计要点（progress §0-2·扩展非重造·复用 agent orphan 三件套形态）：
  - 新 _SCRIPT_ORPHAN_DENYLIST = frozenset({"sky-agent-watchdog.py","qiyi-planner-gate.py"})（全文件名带 .py）；
  - 新 _detect_orphan_residual_scripts(target, denylist=None)（全文件名只读探测·不拼 {name}.md）；
  - 新 _cleanup_orphan_scripts(scripts_target)（删全文件名 .py·OSError 单条跳过·denylist 外保留）；
  - check_four_symptoms.orphan_residual 加 scripts 子键（诊断 ~/.claude/scripts/·复用 scripts_target 隔离）；
  - repair_four_treatments orphan 段加 scripts 清理（回执 orphan_scripts_deleted·additive·不并 agent orphan_deleted）；
  - heal_self_repo / heal_business_project 已透传 scripts_target → 主路径真触发（端到端）。

铁律：
- ⛔ `assert X or Y` 二选一断言禁用；多判据用独立 assert（W15 D1-F·项目铁律）。
- ✅ `assert x in {...}` 集合断言合法（非 or 二选一）。
- ✅ 隔离铁律（最高优先·本轮碰真实 ~/.claude/scripts/ 风险）：iso_home（tmp_path + monkeypatch
   HOME + setattr sec.Path.home + delenv SKY_AGENTS_TARGET）·绝不碰真实 ~/.claude/scripts、~/.claude/agents。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，把 checks 目录加入 sys.path 后 import 模块（照抄 W21-S8/S1 范式）
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    MANAGED_AGENT_NAMES,
    MARKER_DEV_REPO_TOKEN,
    _SCRIPT_ORPHAN_DENYLIST,
    _cleanup_orphan_scripts,
    _detect_orphan_residual_scripts,
    check_four_symptoms,
    heal_business_project,
    heal_self_repo,
    repair_four_treatments,
)

# 确认废弃的脚本全文件名（源 templates/scripts/ 已无·denylist 内·存量应被清）
WATCHDOG_FNAME = "sky-agent-watchdog.py"
PLANNER_GATE_FNAME = "qiyi-planner-gate.py"
# W27-S4：sky-rfc-quality-check.py 随 W12 评估族整族删·已**收编 denylist**（原「在用·
#   S8 漂移收敛对象」语义反转为废弃·存量副本应被清）——原作 denylist-外样本处全换主角。
RFC_QUALITY_FNAME = "sky-rfc-quality-check.py"   # W27-S4 收编 denylist（废弃·存量应被清）
# denylist 外的脚本（开发仓自用 / 用户自建·一律保留·防泛删·AC3 关键）
VERSION_CHECK_FNAME = "qiyi-version-check.py"     # 开发仓自用（保留·不在任何 denylist）
MYOWN_FNAME = "sky-myown.py"                      # 用户自建（共享目录·保留）


# ---------------------------------------------------------------------------
# fixture helpers — 受控目录构造（tmp_path·iso_home·绝不碰真实环境）
# ---------------------------------------------------------------------------

MARKER_TEXT = (
    "---\n"
    f"{MARKER_DEV_REPO_TOKEN}\n"
    "managed-by: qiyi-aicoder-env\n"
    "---\n"
    "# DEV-REPO-MARKER（明牌哨兵）\n"
)


@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """隔离 HOME → tmp_path/home（全局 scripts/agents/memory 全落 tmp·绝不碰真实 ~/.claude）。

    最高优先隔离铁律（本轮碰真实 ~/.claude/scripts/）：
      ① monkeypatch.setenv HOME（_home() 走 os.environ['HOME']）；
      ② setattr sec.Path.home（双保险·防 Path.home() 旁路读真实家目录）；
      ③ delenv SKY_AGENTS_TARGET（防 agent 落点被环境变量旁路到真实目录）。
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


def _seed_global_scripts(home: Path, fnames) -> Path:
    """造全局 ~/.claude/scripts/ 下若干脚本副本（隔离 tmp home·非真实）。返回 scripts 目录。"""
    d = home / ".claude" / "scripts"
    d.mkdir(parents=True, exist_ok=True)
    for fn in fnames:
        (d / fn).write_text(f"BODY-{fn}\n", encoding="utf-8")
    return d


def _make_self_repo(tmp_path: Path) -> Path:
    """造被 is_self_repo 认作开发仓的项目根（明牌哨兵三判据全满足）。"""
    pr = tmp_path / "qiyi-aicoder-env"
    pr.mkdir()
    (pr / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    return pr


def _seed_agent_src(tmp_path: Path) -> Path:
    """造 agent 源目录（全 10 MANAGED·各自独特内容·heal_* converge 用）。"""
    src = tmp_path / "tpl_agents"
    src.mkdir(parents=True, exist_ok=True)
    for n in MANAGED_AGENT_NAMES:
        (src / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")
    return src


def _empty_dir(tmp_path: Path, name: str) -> Path:
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _global_yaml_tpl(tmp_path: Path) -> Path:
    tpl = tmp_path / "global.tmpl.yaml"
    tpl.write_text('display_name: ""\nfeishu_open_id: ""\n', encoding="utf-8")
    return tpl


def _seed_common_rules_src(tmp_path: Path) -> Path:
    src = tmp_path / "src_common_rules"
    src.mkdir(parents=True, exist_ok=True)
    for fn in ("scenario-routing.md", "skill-map.md", "feishu-sync.md"):
        (src / fn).write_text(f"RULE-SRC-{fn}\n", encoding="utf-8")
    return src


# ═════════════════════════════════════════════════════════════════════════════
# 边界常量自检：_SCRIPT_ORPHAN_DENYLIST 只钉死两个废弃脚本·绝不含在用 / 自用脚本
# ═════════════════════════════════════════════════════════════════════════════

def test_w21s6_script_denylist_well_formed():
    """_SCRIPT_ORPHAN_DENYLIST 边界（独立断言·防泛删核心契约·AC3 锚）。"""
    # 断言 1：含 sky-agent-watchdog.py（v3.2.0 删死链链路·源已无·确认废弃）
    assert WATCHDOG_FNAME in _SCRIPT_ORPHAN_DENYLIST
    # 断言 2：含 qiyi-planner-gate.py（源最后见 v2.0.0·之后删·现源零引用）
    assert PLANNER_GATE_FNAME in _SCRIPT_ORPHAN_DENYLIST
    # 断言 3（W27-S4 语义反转）：含 sky-rfc-quality-check.py（整族删·收编·存量被清）
    assert RFC_QUALITY_FNAME in _SCRIPT_ORPHAN_DENYLIST
    # 断言 4（独立·防泛删）：⛔ 不含 qiyi-version-check.py（开发仓自用·保留）
    assert VERSION_CHECK_FNAME not in _SCRIPT_ORPHAN_DENYLIST
    # 断言 5：全文件名带 .py（非 agent 名·全名探测口径）
    assert all(name.endswith(".py") for name in _SCRIPT_ORPHAN_DENYLIST)


# ═════════════════════════════════════════════════════════════════════════════
# 验收 1 — 诊断：scripts/ 有这俩 → check_four_symptoms.orphan_residual.scripts 命中
# ═════════════════════════════════════════════════════════════════════════════

def test_w21s6_check_diagnoses_orphan_scripts(tmp_path, iso_home):
    """验收 1：~/.claude/scripts/ 含两个废弃脚本 → check_four_symptoms 的
    orphan_residual.scripts 子键命中（独立断言每个·按全文件名）。"""
    biz = tmp_path / "sky-policy-review"  # 业务项目（无哨兵·is_self_repo=False）
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    # 全局 scripts/ 放三个废弃脚本（含 W27-S4 收编的 rfc-quality·均待诊断）
    #   + 一个 denylist 外脚本（version-check·不应命中 orphan）
    scripts_dir = _seed_global_scripts(
        iso_home, [WATCHDOG_FNAME, PLANNER_GATE_FNAME, RFC_QUALITY_FNAME,
                   VERSION_CHECK_FNAME])

    diag = check_four_symptoms(biz, src_agents=agent_src, scripts_target=scripts_dir)

    # 断言 1：orphan_residual 区有 scripts 子键（扩展非破坏既有 global_agents / project_agents）
    assert "scripts" in diag["orphan_residual"]
    # 断言 2（独立）：sky-agent-watchdog.py 命中废弃残留诊断
    assert WATCHDOG_FNAME in diag["orphan_residual"]["scripts"]
    # 断言 3（独立）：qiyi-planner-gate.py 命中废弃残留诊断
    assert PLANNER_GATE_FNAME in diag["orphan_residual"]["scripts"]
    # 断言 4（W27-S4 语义反转）：收编后的 sky-rfc-quality-check.py 命中废弃残留诊断
    assert RFC_QUALITY_FNAME in diag["orphan_residual"]["scripts"]
    # 断言 4b（独立·防误报）：denylist 外 qiyi-version-check.py 不命中（保留）
    assert VERSION_CHECK_FNAME not in diag["orphan_residual"]["scripts"]
    # 断言 5（守骨架）：agent 类既有 orphan 诊断键仍在（扩展非破坏·additive）
    assert "global_agents" in diag["orphan_residual"]


def test_w21s6_detect_orphan_residual_scripts_helper(tmp_path):
    """验收 1 锚谓词：_detect_orphan_residual_scripts 只读探测全文件名·denylist 内命中。"""
    d = tmp_path / "scripts"
    d.mkdir()
    (d / WATCHDOG_FNAME).write_text("X\n", encoding="utf-8")
    (d / VERSION_CHECK_FNAME).write_text("Y\n", encoding="utf-8")  # denylist 外（W27-S4 后样本换主角）

    out = _detect_orphan_residual_scripts(d)

    # 断言 1：denylist 内存在的脚本进残留清单（全文件名·非拼接 {name}.md）
    assert WATCHDOG_FNAME in out
    # 断言 2（独立·防泛删）：denylist 外脚本不进清单
    assert VERSION_CHECK_FNAME not in out
    # 断言 3：只读（探测后副本字节不变·in 集合断言）
    assert (d / WATCHDOG_FNAME).read_text(encoding="utf-8") in {"X\n"}


# ═════════════════════════════════════════════════════════════════════════════
# 验收 2 — 清理：repair_four_treatments → 被删·回执 orphan_scripts_deleted
# ═════════════════════════════════════════════════════════════════════════════

def test_w21s6_repair_cleans_orphan_scripts(tmp_path, iso_home):
    """验收 2：据 check 诊断·repair_four_treatments 删两个废弃脚本·回执 orphan_scripts_deleted。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    scripts_dir = _seed_global_scripts(
        iso_home, [WATCHDOG_FNAME, PLANNER_GATE_FNAME])
    watchdog_p = scripts_dir / WATCHDOG_FNAME
    planner_p = scripts_dir / PLANNER_GATE_FNAME

    diag = check_four_symptoms(biz, src_agents=agent_src, scripts_target=scripts_dir)
    treat = repair_four_treatments(diag, scripts_target=scripts_dir)

    # 断言 1（独立·真删）：sky-agent-watchdog.py 全局副本被删（磁盘消失）
    assert not watchdog_p.exists()
    # 断言 2（独立·真删）：qiyi-planner-gate.py 全局副本被删
    assert not planner_p.exists()
    # 断言 3（独立·回执）：watchdog 路径进 orphan_scripts_deleted 回执（可观测）
    assert str(watchdog_p) in treat["orphan_scripts_deleted"]
    # 断言 4（独立·回执）：planner-gate 路径进回执
    assert str(planner_p) in treat["orphan_scripts_deleted"]
    # 断言 5（守骨架·additive 不并 agent）：agent 类 orphan_deleted 回执键仍独立存在
    assert "orphan_deleted" in treat
    # 断言 6（独立·不混并）：scripts 删的不混进 agent orphan_deleted（粒度隔离）
    assert str(watchdog_p) not in treat["orphan_deleted"]


# ═════════════════════════════════════════════════════════════════════════════
# 验收 3 — denylist 外保留（防泛删·关键）：在用 / 自用 / 用户自建脚本一律不删
# ═════════════════════════════════════════════════════════════════════════════

def test_w21s6_denylist_outsiders_spared(tmp_path, iso_home):
    """验收 3（防泛删·最关键）：scripts/ 放 denylist 外两脚本（version-check / myown）
    → 各自独立断言保留不删（~/.claude/scripts/ 是共享目录·绝不泛删 sky-*.py）。

    W27-S4：rfc-quality 已收编 denylist → 从「应保留」组移入「应删」组（语义反转）。
    """
    scripts_dir = _seed_global_scripts(
        iso_home,
        [WATCHDOG_FNAME, PLANNER_GATE_FNAME, RFC_QUALITY_FNAME,  # denylist 内（应删·含 W27-S4 收编）
         VERSION_CHECK_FNAME, MYOWN_FNAME])                       # denylist 外（应保留）

    # 直调清理原语（最小面·验「denylist 外一律保留」契约·不经诊断放宽）
    deleted = _cleanup_orphan_scripts(scripts_dir)

    # 断言 1（W27-S4 语义反转）：sky-rfc-quality-check.py 被删（收编 denylist·存量清）
    assert not (scripts_dir / RFC_QUALITY_FNAME).exists()
    # 断言 2（独立·防泛删）：qiyi-version-check.py 保留（开发仓自用）
    assert (scripts_dir / VERSION_CHECK_FNAME).exists()
    # 断言 3（独立·防泛删）：sky-myown.py 保留（用户自建·共享目录）
    assert (scripts_dir / MYOWN_FNAME).exists()
    # 断言 4（独立·确认废弃链路真删）：denylist 内两既有脚本仍被删（保留不等于不删废弃的）
    assert not (scripts_dir / WATCHDOG_FNAME).exists()
    assert not (scripts_dir / PLANNER_GATE_FNAME).exists()
    # 断言 5（独立·回执口径）：denylist 外不进回执·收编的 rfc-quality 进回执
    assert str(scripts_dir / RFC_QUALITY_FNAME) in deleted
    assert str(scripts_dir / VERSION_CHECK_FNAME) not in deleted
    assert str(scripts_dir / MYOWN_FNAME) not in deleted


# ═════════════════════════════════════════════════════════════════════════════
# 验收 4 — heal_* 主路径真触发：scripts 废弃残留被清（端到端·非空转）
# ═════════════════════════════════════════════════════════════════════════════

def _self_heal_args(tmp_path, iso_home, agent_src, scripts_dir):
    """heal_self_repo 通用注入参数（全隔离·照抄 W21-FINISH-S1 _common_args）。"""
    return dict(
        src_agents=agent_src,
        agents_target=iso_home / ".claude" / "agents",
        src_scripts=_empty_dir(tmp_path, "tpl_scripts_empty"),
        src_memory=_empty_dir(tmp_path, "tpl_memory_empty"),
        scripts_target=scripts_dir,
        memory_target=iso_home / ".claude" / "memory",
        global_yaml_target=iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml",
        global_yaml_tpl=_global_yaml_tpl(tmp_path),
        common_rules_target=iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules",
        src_common_rules=_seed_common_rules_src(tmp_path),
    )


def test_w21s6_heal_self_repo_cleans_orphan_scripts_e2e(tmp_path, iso_home):
    """验收 4（开发仓主路径·端到端·防空转）：heal_self_repo 真编排 → scripts 废弃残留被清。"""
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    scripts_dir = _seed_global_scripts(
        iso_home, [WATCHDOG_FNAME, PLANNER_GATE_FNAME, RFC_QUALITY_FNAME,
                   VERSION_CHECK_FNAME])

    args = _self_heal_args(tmp_path, iso_home, agent_src, scripts_dir)

    heal_self_repo(pr, **args)

    # 断言 1（独立·端到端真清）：sky-agent-watchdog.py 经 heal 主路径被清
    assert not (scripts_dir / WATCHDOG_FNAME).exists()
    # 断言 2（独立·端到端真清）：qiyi-planner-gate.py 经 heal 主路径被清
    assert not (scripts_dir / PLANNER_GATE_FNAME).exists()
    # 断言 3（W27-S4 语义反转）：收编的 sky-rfc-quality-check.py 经 heal 主路径被清
    assert not (scripts_dir / RFC_QUALITY_FNAME).exists()
    # 断言 4（独立·防泛删）：denylist 外 qiyi-version-check.py 未被误删（共享目录保护）
    assert (scripts_dir / VERSION_CHECK_FNAME).exists()


def test_w21s6_heal_business_project_cleans_orphan_scripts_e2e(tmp_path, iso_home):
    """验收 4（业务项目主路径·端到端·防空转）：heal_business_project 真编排 → scripts 废弃残留被清。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    for n in AGENT_NAMES:
        (agent_src / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")
    scripts_dir = _seed_global_scripts(
        iso_home, [WATCHDOG_FNAME, PLANNER_GATE_FNAME, RFC_QUALITY_FNAME,
                   VERSION_CHECK_FNAME])

    heal_business_project(
        biz,
        src_agents=agent_src,
        agents_target=iso_home / ".claude" / "agents",
        src_scripts=_empty_dir(tmp_path, "tpl_scripts_empty_biz"),
        src_memory=_empty_dir(tmp_path, "tpl_memory_empty_biz"),
        scripts_target=scripts_dir,
        memory_target=iso_home / ".claude" / "memory",
        global_yaml_target=iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml",
        global_yaml_tpl=_global_yaml_tpl(tmp_path),
        common_rules_target=iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules",
        src_common_rules=_seed_common_rules_src(tmp_path),
    )

    # 断言 1（独立·端到端真清）：sky-agent-watchdog.py 经业务 heal 主路径被清
    assert not (scripts_dir / WATCHDOG_FNAME).exists()
    # 断言 2（独立·端到端真清）：qiyi-planner-gate.py 经业务 heal 主路径被清
    assert not (scripts_dir / PLANNER_GATE_FNAME).exists()
    # 断言 3（W27-S4 语义反转）：收编的 sky-rfc-quality-check.py 经业务 heal 主路径被清
    assert not (scripts_dir / RFC_QUALITY_FNAME).exists()
    # 断言 4（独立·防泛删）：denylist 外 qiyi-version-check.py 未被误删
    assert (scripts_dir / VERSION_CHECK_FNAME).exists()


# ═════════════════════════════════════════════════════════════════════════════
# 守骨架：scripts orphan 清理是 additive·agent orphan 回执/诊断字段不破
# ═════════════════════════════════════════════════════════════════════════════

def test_w21s6_agent_orphan_keys_intact_after_extension(tmp_path, iso_home):
    """守骨架：扩 scripts orphan 后·agent 类既有 orphan_residual / orphan_deleted 字段仍在
    （扩展非破坏·additive·agent 行为不破）。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    scripts_dir = _seed_global_scripts(iso_home, [WATCHDOG_FNAME])

    diag = check_four_symptoms(biz, src_agents=agent_src, scripts_target=scripts_dir)
    treat = repair_four_treatments(diag, scripts_target=scripts_dir)

    # 断言 1：诊断 agent 类既有键仍在（global_agents / project_agents·扩展非破坏）
    assert "global_agents" in diag["orphan_residual"]
    assert "project_agents" in diag["orphan_residual"]
    # 断言 2：诊断 scripts 新键并列加入（不替换 agent 键）
    assert "scripts" in diag["orphan_residual"]
    # 断言 3：处置 agent 既有回执键仍在（orphan_deleted·扩展非破坏）
    assert "orphan_deleted" in treat
    # 断言 4：处置 scripts 新回执键并列加入（orphan_scripts_deleted·additive）
    assert "orphan_scripts_deleted" in treat
