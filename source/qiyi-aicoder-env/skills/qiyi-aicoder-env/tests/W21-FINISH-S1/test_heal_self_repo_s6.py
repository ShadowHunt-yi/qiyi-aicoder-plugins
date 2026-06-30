"""W21-FINISH-S1 — heal_self_repo 串入 S6 五函数基线收敛 + §3 开发仓豁免。

收尾接线 Step 1：把 heal_self_repo（开发仓自愈编排·is_self_repo=True 分支）补成 RFC §1.4
画的完整样子——在 repair_four_treatments 之后、check_pack 之前，按顺序串入 S6 五函数 +
§3 处置。**仍是 leaf·不接 run_repair/main 主路径**（顶层接线归 Step3）。

串入内容（按顺序·任务精确要求）:
  1. converge_agents_to_project(pr, src_agents=src) — agent 同步到项目级 .claude/agents/。
  2. _clean_global_bare_agents(pr, global_agents_dir=glob, src_agents=src) — 清全局裸名。
     ⚠️ 顺序铁律: 必须在 converge_agents_to_project **之后**（先建项目级全 10 兜底·再清全局·
     否则两头都没=5/28 雷）；且两者 src **同源**（_clean 前置②核实用的源 == converge 装的源）。
  3. _clean_project_user_yaml(pr) — 清项目级 .sky/user.yaml 身份残留（D-B）。
  4. _ensure_global_yaml_single_point(...) — 全局 global.yaml 在则不动·缺则装（D-B 身份单点）。
  5. converge_common_rules_global(...) — 3 通用规则收敛全局单点（D-C）。
  6. §3 开发仓豁免（盲区②）: heal_self_repo 是 is_self_repo=True 分支·**绝不收敛开发仓自己的
     项目 CLAUDE.md §3 段**（对齐 run_repair L4029 `if _is_usage_mode(pr)` 才收敛 §3 的开发态豁免）。
     回执标 claude_md_exempt（可观测）。

返回 dict 扩展键（别撞已有）:
  agent_project_synced / global_bare_cleaned / user_yaml_cleaned / global_yaml_ensured /
  common_rules_converged / claude_md_exempt。changed 口径纳入 S6 真动手；health.red 沿用。

铁律:
- ⛔ `assert X or Y` 二选一断言禁用；多判据独立 assert（W15 D1-F）。
- ✅ `assert x in {...}` 集合断言合法。
- ✅ iso_home 隔离（照抄 W21-S6/S8）：monkeypatch HOME + setattr sec.Path.home + delenv
   SKY_AGENTS_TARGET·绝不碰真实 ~/.claude/agents、~/.claude/qiyi-aicoder-env。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
- ✅ 所有用到「源」/「全局」一律显式注入隔离参数（防绕过 HOME 隔离写真实环境）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，把 checks 目录加入 sys.path 后 import 模块（照抄 W21-S6/S8 范式）
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    MANAGED_AGENT_NAMES,
    MARKER_DEV_REPO_TOKEN,
    heal_self_repo,
)

# D-C 三个通用规则文件名（contract L113-115·内容全项目相同）
COMMON_RULES = ("scenario-routing.md", "skill-map.md", "feishu-sync.md")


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
    """隔离 HOME → tmp_path/home（三重隔离·绝不碰真实 ~/.claude）。

    照抄 W21-S6/S8 iso_home：① setenv HOME；② setattr sec.Path.home（双保险·_home() 兜底也走 tmp）；
    ③ delenv SKY_AGENTS_TARGET（防 _global_agents_dir 走环境变量绕过 HOME 隔离写真实）。
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


def _make_self_repo(tmp_path: Path) -> Path:
    """造被 is_self_repo 认作开发仓的项目根（明牌哨兵三判据全满足）。

    判据：① basename == qiyi-aicoder-env；② DEV-REPO-MARKER.md 在；③ frontmatter 含暗号。
    """
    pr = tmp_path / "qiyi-aicoder-env"
    pr.mkdir()
    (pr / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    return pr


def _seed_agent_src(tmp_path: Path, bodies: dict | None = None) -> Path:
    """造 agent 源目录 templates/agents/（默认全 10 MANAGED·各自独特内容便于逐字节核对）。"""
    src = tmp_path / "tpl_agents"
    src.mkdir(parents=True, exist_ok=True)
    if bodies is None:
        bodies = {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES}
    for name, body in bodies.items():
        (src / f"{name}.md").write_text(body, encoding="utf-8")
    return src


def _seed_global_agents(iso_home: Path, bodies: dict) -> Path:
    """造全局 ~/.claude/agents/ 副本（清全局裸名目标·⚠️ 隔离 tmp home 下·非真实）。"""
    g = iso_home / ".claude" / "agents"
    g.mkdir(parents=True, exist_ok=True)
    for name, body in bodies.items():
        (g / f"{name}.md").write_text(body, encoding="utf-8")
    return g


def _seed_common_rules_src(tmp_path: Path) -> Path:
    """造通用规则源（3 个·各自独特内容）。"""
    src = tmp_path / "src_common_rules"
    src.mkdir(parents=True, exist_ok=True)
    for fn in COMMON_RULES:
        (src / fn).write_text(f"RULE-SRC-{fn}\n", encoding="utf-8")
    return src


def _global_yaml_tpl(tmp_path: Path) -> Path:
    tpl = tmp_path / "global.tmpl.yaml"
    tpl.write_text('display_name: ""\nfeishu_open_id: ""\n', encoding="utf-8")
    return tpl


def _empty_src_dir(tmp_path: Path, name: str) -> Path:
    """造空源目录（占位·本用例不验该类收敛细节·隔离变量）。"""
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _common_args(tmp_path, iso_home, agent_src):
    """heal_self_repo 通用注入参数（全隔离·scripts/memory/通用规则/身份源全注入 tmp）。"""
    return dict(
        src_agents=agent_src,
        agents_target=iso_home / ".claude" / "agents",
        src_scripts=_empty_src_dir(tmp_path, "tpl_scripts_empty"),
        src_memory=_empty_src_dir(tmp_path, "tpl_memory_empty"),
        scripts_target=iso_home / ".claude" / "scripts",
        memory_target=iso_home / ".claude" / "memory",
        global_yaml_target=iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml",
        global_yaml_tpl=_global_yaml_tpl(tmp_path),
        common_rules_target=iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules",
        src_common_rules=_seed_common_rules_src(tmp_path),
    )


# ═════════════════════════════════════════════════════════════════════════════
# 1 — converge→clean 顺序：项目级装齐全 10 + 全局裸名被清（双前置满足）
# ═════════════════════════════════════════════════════════════════════════════

def test_s6_converge_then_clean_order(tmp_path, iso_home):
    """造开发仓 + agent 源全 10·跑 heal_self_repo →
    ① 项目级 .claude/agents/ 装齐全 10（== 源）；② 全局裸名被清（双前置满足·gated=False）。

    顺序铁律验证：先 converge（建项目级全 10 兜底）再 clean（清全局）→ 删的都有项目级 ==源 兜底。
    """
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)  # 源全 10·SRC-{n}
    args = _common_args(tmp_path, iso_home, agent_src)
    # 全局全 10 STALE 旧副本（待清的解遮蔽目标·STALE != 源）+ 两个外来 sky-*（保留·非泛删）
    glob = _seed_global_agents(iso_home, {n: "STALE\n" for n in MANAGED_AGENT_NAMES})
    (glob / "sky-foo.md").write_text("OTHER-SKILL\n", encoding="utf-8")
    (glob / "sky-myown.md").write_text("USER-OWN\n", encoding="utf-8")

    out = heal_self_repo(pr, **args)

    proj = pr / ".claude" / "agents"
    # 断言 1（独立·项目级齐）：全 10 受管 agent 在项目级都存在
    for n in MANAGED_AGENT_NAMES:
        assert (proj / f"{n}.md").is_file()
    # 断言 2（独立·内容==源·SHA-256）：全 10 项目级逐字节 == 源
    for n in MANAGED_AGENT_NAMES:
        assert sec._sha256_of(proj / f"{n}.md") == sec._sha256_of(agent_src / f"{n}.md")
    # 断言 3（独立·清门已过）：双前置满足 → 清全局未被 gate（gated=False）
    assert out["global_bare_cleaned"]["gated"] is False
    # 断言 4（独立·全局裸名清掉）：全 10 受管 agent 全局副本被删
    for n in MANAGED_AGENT_NAMES:
        assert not (glob / f"{n}.md").exists()
    # 断言 5（独立·别 skill 保留·非泛删）：sky-foo / sky-myown 未被误删
    assert (glob / "sky-foo.md").exists()
    assert (glob / "sky-myown.md").exists()
    # 断言 6（独立·回执纳入）：agent_project_synced 回执含装入/覆盖路径（可观测）
    assert out["agent_project_synced"]["repaired"] != []


# ═════════════════════════════════════════════════════════════════════════════
# 2 — 清全局裸名双前置 fail-closed：项目级没装好 → 全局裸名不清（gated·一个不删·唯一份保住）
# ═════════════════════════════════════════════════════════════════════════════

def test_s6_clean_fail_closed_when_project_not_installed(tmp_path, iso_home):
    """项目级**没装好**（源不全·converge 也建不齐全 10）时·全局裸名**不清**（gated）——
    验「先建项目级再清」的保护成立（全局副本一个不删·唯一份保住·5/28 雷的保护成立）。

    构造：源 templates/agents/ 缺 3 个 extra（只给 7 = AGENT_NAMES）→ converge 只能建 7 →
    项目级缺 extra 3 → _project_agents_installed(全10) 判 False → _clean_global_bare_agents
    前置② gated → 全局一个不删（保险栓罩全 10·删的超集必先有兜底）。

    ⚠️ 隔离 pre-S6 agent-drift 收敛混淆：全局 7 核心副本 seed 成 == 源（SRC-{n}）→ pre-S6
      repair_four_treatments 对它们 no-op（不漂移·不覆盖噪声）；3 个 extra 全局副本无源→
      pre-S6 源缺失 fail-closed 剔除不动。这样全 10 全局副本本应**字节不变 + 全部仍存在**·
      唯一变量 = S6-2 fail-closed「项目级没装好 → 一个不删」。
    """
    pr = _make_self_repo(tmp_path)
    # 源只给 7（AGENT_NAMES）·故意缺 3 个 extra（orchestrator / 2 rfc）→ converge 建不齐全 10
    agent_src = _seed_agent_src(tmp_path, {n: f"SRC-{n}\n" for n in AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, agent_src)
    # 全局：7 核心 seed 成 == 源（隔离 pre-S6 drift 收敛混淆）+ 3 extra 唯一份（无源·不被动）
    core_bodies = {n: f"SRC-{n}\n" for n in AGENT_NAMES}
    extra_bodies = {n: "ONLY-COPY\n" for n in MANAGED_AGENT_NAMES if n not in AGENT_NAMES}
    glob = _seed_global_agents(iso_home, {**core_bodies, **extra_bodies})
    before = {n: (glob / f"{n}.md").read_bytes() for n in MANAGED_AGENT_NAMES}

    out = heal_self_repo(pr, **args)

    # 断言 1（独立·fail-closed 触发）：项目级未装好（缺 extra）→ gated=True
    assert out["global_bare_cleaned"]["gated"] is True
    # 断言 2（独立·清理回执空）：S6-2 没删任何东西
    assert out["global_bare_cleaned"]["cleaned"] == []
    # 断言 3（独立·全 10 唯一份保住·逐项仍存在）：全局每个受管副本未被 S6-2 删除（仍在）
    for n in MANAGED_AGENT_NAMES:
        assert (glob / f"{n}.md").is_file()
    # 断言 4（独立·字节不变·隔离 pre-S6 drift 后全 10 应字节稳定）：S6 未篡改全局副本内容
    for n in MANAGED_AGENT_NAMES:
        assert (glob / f"{n}.md").read_bytes() == before[n]


# ═════════════════════════════════════════════════════════════════════════════
# 3 — 身份：项目级 .sky/user.yaml 残留被清 + 全局 global.yaml 缺则装（在则不动）
# ═════════════════════════════════════════════════════════════════════════════

def test_s6_identity_project_cleaned_global_installed(tmp_path, iso_home):
    """D-B 身份纯全局：① 项目级 .sky/user.yaml 残留被清；② 全局 global.yaml 缺 → 装（从 tpl）。"""
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    args = _common_args(tmp_path, iso_home, agent_src)
    # 项目级身份残留（待清·身份只留全局一份）
    uy = sec._user_yaml_path(pr)
    uy.parent.mkdir(parents=True, exist_ok=True)
    uy.write_text("display_name: 残留身份\nfeishu_open_id: ou_xxxxxx\n", encoding="utf-8")
    gy = args["global_yaml_target"]
    assert not gy.exists()  # 前置：全局身份单点缺失（待装）

    out = heal_self_repo(pr, **args)

    # 断言 1（独立·项目级残留被清）：.sky/user.yaml 不再存在
    assert not uy.exists()
    # 断言 2（独立·回执标明被删）：user_yaml_cleaned.cleaned 含被删路径
    assert str(uy) in out["user_yaml_cleaned"]["cleaned"]
    # 断言 3（独立·全局缺则装）：global.yaml 现已存在
    assert gy.is_file()
    # 断言 4（独立·回执标明已装）：global_yaml_ensured.installed=True
    assert out["global_yaml_ensured"]["installed"] is True
    # 断言 5（独立·内容==tpl 源）：装入内容逐字节 == tpl
    assert gy.read_text(encoding="utf-8") == args["global_yaml_tpl"].read_text(encoding="utf-8")


def test_s6_global_yaml_present_not_overwritten(tmp_path, iso_home):
    """D-B 身份单点·在则不动：全局 global.yaml 已存在 → 不覆盖（保用户已填身份·字节不变）。"""
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    args = _common_args(tmp_path, iso_home, agent_src)
    gy = args["global_yaml_target"]
    gy.parent.mkdir(parents=True, exist_ok=True)
    gy.write_text("display_name: 已有用户\nfeishu_open_id: ou_existing\n", encoding="utf-8")
    before = gy.read_bytes()

    out = heal_self_repo(pr, **args)

    # 断言 1（独立·在则不动·字节不变）：已有 global.yaml 内容未被覆盖
    assert gy.read_bytes() == before
    # 断言 2（独立·回执标明未装）：installed=False（已在位·幂等）
    assert out["global_yaml_ensured"]["installed"] is False


# ═════════════════════════════════════════════════════════════════════════════
# 4 — 通用规则：3 个通用规则收敛全局单点（== 源）
# ═════════════════════════════════════════════════════════════════════════════

def test_s6_common_rules_converge_global(tmp_path, iso_home):
    """D-C：3 通用规则（scenario-routing/skill-map/feishu-sync）收敛全局单点（内容==源）。"""
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    args = _common_args(tmp_path, iso_home, agent_src)
    gdir = args["common_rules_target"]
    src_rules = args["src_common_rules"]
    # 全局单点：缺 2 个 + 1 个漂移（待收敛·== 源）
    gdir.mkdir(parents=True, exist_ok=True)
    (gdir / "scenario-routing.md").write_text("OLD-DRIFT\n", encoding="utf-8")

    out = heal_self_repo(pr, **args)

    # 断言 1（独立·3 个齐）：3 个通用规则在全局单点都存在
    for fn in COMMON_RULES:
        assert (gdir / fn).is_file()
    # 断言 2（独立·内容==源·逐字节）：3 个全局内容 == 源
    for fn in COMMON_RULES:
        assert (gdir / fn).read_text(encoding="utf-8") == (src_rules / fn).read_text(encoding="utf-8")
    # 断言 3（独立·回执含装入/覆盖）：缺的 2 + 漂移的 1 进 common_rules_converged.repaired
    assert str(gdir / "skill-map.md") in out["common_rules_converged"]["repaired"]
    assert str(gdir / "feishu-sync.md") in out["common_rules_converged"]["repaired"]
    assert str(gdir / "scenario-routing.md") in out["common_rules_converged"]["repaired"]


# ═════════════════════════════════════════════════════════════════════════════
# 5 — §3 开发仓豁免（盲区②）：开发仓自己的项目 CLAUDE.md 未被改 + 回执标 exempt
# ═════════════════════════════════════════════════════════════════════════════

def test_s6_claude_md_section_exempt_dev_repo_untouched(tmp_path, iso_home):
    """§3 开发仓豁免：造带自定义 §3 的开发仓 CLAUDE.md·heal_self_repo 跑后**字节不变**
    （绝不收敛开发仓自己的项目 CLAUDE.md §3 段·防污染 dogfood）+ 回执标 claude_md_exempt.exempt=True。

    对齐 run_repair L4029 `if _is_usage_mode(pr)` 才收敛 §3 的开发态豁免语义。
    """
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    args = _common_args(tmp_path, iso_home, agent_src)
    # 造一个带自定义 §3 段的开发仓 CLAUDE.md（手写工作副本·绝不该被收敛覆盖）
    claude_md = pr / "CLAUDE.md"
    custom = (
        "# CLAUDE.md — 开发仓手写工作副本\n\n"
        "## 3. 项目研发流程（canonical·手写·绝不收敛）\n\n"
        "这是开发仓自定义的 §3 段·和 templates/claude-md-block.md 源**不一样**·"
        "收敛会污染 dogfood。SELF-REPO-CUSTOM-SECTION-3-MARKER\n"
    )
    claude_md.write_text(custom, encoding="utf-8")
    before = claude_md.read_bytes()

    out = heal_self_repo(pr, **args)

    # 断言 1（独立·核心保护）：开发仓自己的 CLAUDE.md 字节级未被改动（§3 未被收敛）
    assert claude_md.read_bytes() == before
    # 断言 2（独立·内容仍是自定义）：自定义标记仍在（未被源块替换）
    assert "SELF-REPO-CUSTOM-SECTION-3-MARKER" in claude_md.read_text(encoding="utf-8")
    # 断言 3（独立·回执标 exempt·可观测）：claude_md_exempt.exempt=True
    assert out["claude_md_exempt"]["exempt"] is True


# ═════════════════════════════════════════════════════════════════════════════
# 6 — 守骨架：Step0 scripts/memory + four_treatments/pack 豁免/source_missing 不破
#   + 新增 S6 默认参数零破坏
# ═════════════════════════════════════════════════════════════════════════════

def test_s6_preserves_step0_skeleton(tmp_path, iso_home, monkeypatch):
    """守骨架：S6 串入后·Step0 的 scripts/memory 收敛 + 既有 four_treatments / pack 豁免 /
    source_missing 行为不破（回执键齐全·语义不变）。

    W27-S4 适配：脚本主角改合成分发脚本名 + monkeypatch 注入 SCRIPT_DRIFT_NAMES（原
    sky-rfc-quality-check.py 已整族删·生产名单清空·机制保留本测试继续守）。
    """
    monkeypatch.setattr(sec, "SCRIPT_DRIFT_NAMES", ("sky-demo-dist.py",))
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    # scripts/memory 源 + 全局副本都漂移（验 Step0 收敛仍发生）
    s_src = tmp_path / "tpl_scripts"
    s_src.mkdir()
    (s_src / "sky-demo-dist.py").write_text("SCRIPT-AUTHORITY\n", encoding="utf-8")
    m_src = tmp_path / "tpl_memory"
    m_src.mkdir()
    (m_src / "feedback_rfc_traps.md").write_text("MEMORY-AUTHORITY\n", encoding="utf-8")
    s_tgt = iso_home / ".claude" / "scripts"
    s_tgt.mkdir(parents=True)
    m_tgt = iso_home / ".claude" / "memory"
    m_tgt.mkdir(parents=True)
    script_landed = s_tgt / "sky-demo-dist.py"
    script_landed.write_text("SCRIPT-DRIFTED\n", encoding="utf-8")
    mem_landed = m_tgt / "feedback_rfc_traps.md"
    mem_landed.write_text("MEMORY-DRIFTED\n", encoding="utf-8")

    out = heal_self_repo(
        pr, src_agents=agent_src,
        agents_target=iso_home / ".claude" / "agents",
        src_scripts=s_src, src_memory=m_src,
        scripts_target=s_tgt, memory_target=m_tgt,
        global_yaml_target=iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml",
        global_yaml_tpl=_global_yaml_tpl(tmp_path),
        common_rules_target=iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules",
        src_common_rules=_seed_common_rules_src(tmp_path))

    # 断言 1（独立·Step0 scripts 收敛仍发生）：脚本被收敛（回执非空）
    assert str(script_landed) in out["treatment"]["script_drift_converged"]
    # 断言 2（独立·Step0 memory 收敛仍发生）：memory 被收敛
    assert str(mem_landed) in out["treatment"]["memory_drift_converged"]
    # 断言 3（独立·pack 豁免不破）：pack 回执仍是开发仓自指豁免（status == SELF_REPO_EXEMPT_MSG·report-only）
    assert out["pack"]["status"] == sec.SELF_REPO_EXEMPT_MSG
    # 断言 4（独立·source_missing 既有键齐）：agent/scripts/memory 三类源缺失回执仍在
    assert "source_missing" in out
    assert "source_missing_scripts" in out
    assert "source_missing_memory" in out
    # 断言 5（独立·is_self_repo 分支成立）：走开发仓自愈分支（非空壳）
    assert out["is_self_repo"] is True


def test_s6_default_params_none_no_break(tmp_path, iso_home):
    """守骨架（零破坏）：S6 新增参数默认 None → 不传时走既有默认·heal_self_repo 仍正常返回
    （不抛·向后兼容·结构完整含 S6 新键）。

    生产调用不传 S6 参数（走默认·iso_home 隔离到 tmp 的 ~/.claude + 真实 templates 只读源）·
    验默认路径分支不崩 + S6 回执结构完整。
    """
    pr = _make_self_repo(tmp_path)
    # 不传任何 S6 参数（全走默认·iso_home 隔离全局位·真实 templates 作只读源）
    out = heal_self_repo(pr)

    # 断言 1（独立·S6 新键齐）：6 个 S6 扩展键都在返回结构里
    assert "agent_project_synced" in out
    assert "global_bare_cleaned" in out
    assert "user_yaml_cleaned" in out
    assert "global_yaml_ensured" in out
    assert "common_rules_converged" in out
    assert "claude_md_exempt" in out
    # 断言 2（独立·既有键不破）：Step0/骨架既有键仍在
    assert "treatment" in out
    assert "pack" in out
    assert "health" in out
    assert "changed" in out
    # 断言 3（独立·§3 默认也豁免）：默认参数下 §3 仍 exempt（is_self_repo=True 恒豁免）
    assert out["claude_md_exempt"]["exempt"] is True


# ═════════════════════════════════════════════════════════════════════════════
# 7 — changed 口径：S6 真动手纳入 changed
# ═════════════════════════════════════════════════════════════════════════════

def test_s6_changed_reflects_s6_action(tmp_path, iso_home):
    """changed 口径纳入 S6 真动手：S6 有收敛/清理动作（agent 同步 / 清全局 / 装 global.yaml /
    收敛通用规则任一非空）→ changed=True（即使 four_treatments 全 no-op）。"""
    pr = _make_self_repo(tmp_path)
    agent_src = _seed_agent_src(tmp_path)
    args = _common_args(tmp_path, iso_home, agent_src)
    # 全局裸名 STALE（清理会动手）+ 全局 global.yaml 缺（装会动手）+ 通用规则缺（收敛会动手）
    _seed_global_agents(iso_home, {n: "STALE\n" for n in MANAGED_AGENT_NAMES})

    out = heal_self_repo(pr, **args)

    # 断言 1（独立·S6 真动手）：changed=True（S6 同步项目级 + 清全局 + 装 global.yaml + 收敛规则）
    assert out["changed"] is True
    # 断言 2（独立·agent 项目级同步确有动作）：agent_project_synced.repaired 非空
    assert out["agent_project_synced"]["repaired"] != []
    # 断言 3（独立·global.yaml 确有装入）：global_yaml_ensured.installed=True
    assert out["global_yaml_ensured"]["installed"] is True
