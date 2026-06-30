"""W21-S4 — 开发仓自愈流程骨架（is_self_repo=True · 源=开发位 templates/ 最新）。

绑 W21 RFC v0.7 §1.4（开发仓自愈流程 + 第 2 张图）+ UAT W21-S4 5 AC + contract
design_points L72-84（STAGE_DEV / heal_self_repo / _source_missing_failclosed / SELF_REPO_EXEMPT_MSG）。

方案 1（Sky 拍板）：建编排骨架·暂不接主路径——heal_self_repo 是独立新编排，
  把 S1（is_self_repo）+ S2（check_four_symptoms 只读诊断）+ S3（repair_four_treatments 处置）
  按 is_self_repo=True 串起来，加检查驱动幂等 + 源缺失 fail-closed + 豁免。
  ⛔ 不接 run_repair / main 主路径（STAGE_DEV「全面豁免」主路径保持原样·主路径语义切换归 W21 收尾）。

骨架边界（S4 只验框架·具体收敛动作归 S6）：
  - AC5「清全局裸名」具体清理动作不在 S4 实现·S4 只验「不删自家项目级 agent」豁免成立。

铁律：
  - 独立断言（W15 D1-F）：禁 `assert a or b`·多判据拆独立 assert。
  - tmp_path + monkeypatch HOME 隔离·绝不碰真实环境。
  - 开发仓识别走 D-E 明牌哨兵（造 DEV-REPO-MARKER.md + 目录名 qiyi-aicoder-env + 暗号）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    MANAGED_AGENT_NAMES,
    SELF_REPO_EXEMPT_MSG,
    _CONVERGE_ORPHAN_DENYLIST,
    heal_self_repo,
    is_self_repo,
)


# W21-FINISH-S1：heal_self_repo 现串入 S6 基线收敛（agent 项目级同步 / 身份 / 通用规则）。
#   原 W21-S4 用例（骨架态·S6 未串）的「no-op / 项目级字节不变」断言需隔离 S6 维度——
#   否则 S6-1 同步项目级 agent 到源 / S6-4 装全局 global.yaml / S6-5 收敛通用规则会让
#   changed 翻 True、项目级 agent 被收敛到源（真实 dormant→live 半适配·非测试该改 bug）。
#   下方 helper 把 S6 四类全局位/源都注入隔离「空源 / == 源」→ S6 全 no-op，保用例原意图。
def _s6_isolate_args(tmp_path, iso_home):
    """返回 heal_self_repo 的 S6 隔离注入参数（身份 + 通用规则源/全局位全注入空/隔离·S6 no-op）。

    - global_yaml_target → iso_home 下（已存在则 S6-4 在则不动·不存在则装·本 helper 预置一份避免装入噪声）；
    - global_yaml_tpl → 空 tpl（即便装也不触发 changed 的额外语义·但预置 global.yaml 后 S6-4 no-op）；
    - common_rules_target + src_common_rules → 空源目录（S6-5 源缺失 → 跳过·repaired 空·no-op）。
    """
    gy = iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    gy.parent.mkdir(parents=True, exist_ok=True)
    gy.write_text('display_name: ""\nfeishu_open_id: ""\n', encoding="utf-8")  # 预置 → S6-4 在则不动
    tpl = tmp_path / "s6_global.tmpl.yaml"
    tpl.write_text('display_name: ""\nfeishu_open_id: ""\n', encoding="utf-8")
    cr_src = tmp_path / "s6_common_rules_empty"   # 空源 → S6-5 逐文件源缺失跳过 → repaired 空
    cr_src.mkdir(parents=True, exist_ok=True)
    cr_tgt = iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules"
    return dict(
        global_yaml_target=gy, global_yaml_tpl=tpl,
        common_rules_target=cr_tgt, src_common_rules=cr_src,
    )


# ---------------------------------------------------------------------------
# fixture helpers
# ---------------------------------------------------------------------------

MARKER_TEXT = (
    "---\n"
    "marker: qiyi-aicoder-env-self-repo\n"
    "managed-by: qiyi-aicoder-env\n"
    "---\n"
    "# DEV-REPO-MARKER（明牌哨兵）\n"
)


def _make_self_repo(tmp_path: Path) -> Path:
    """造一个被 is_self_repo 认定为 True 的开发仓根（目录名 + 明牌 + 暗号三判据全真）。"""
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    (repo / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    return repo


def _seed_dev_templates(repo: Path, agent_bodies: dict) -> Path:
    """在开发仓内造 templates/agents/（= 开发位权威源），写各 agent md 内容。

    注意：converge_source_root() = SKILL_ROOT/templates（相对脚本自身），与本 tmp 仓无关；
      故所有用到「源」的调用都显式注入 src_agents=<本仓 templates/agents>，隔离真实源。
    """
    src = repo / "templates" / "agents"
    src.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (src / f"{name}.md").write_text(body, encoding="utf-8")
    return src


def _seed_global_agents(home: Path, agent_bodies: dict) -> Path:
    """造全局 ~/.claude/agents/ 副本（check 全局扫描位 + repair 收敛目标）。"""
    g = home / ".claude" / "agents"
    g.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (g / f"{name}.md").write_text(body, encoding="utf-8")
    return g


@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """隔离 HOME → tmp_path/home（全局 agent / installed / cache 全落 tmp·绝不碰真实）。

    W21-FINISH-S1：补 delenv SKY_AGENTS_TARGET（与 W21-S6/S8 一致·防 _global_agents_dir
      走环境变量绕过 HOME 隔离写真实 ~/.claude/agents·S6 清全局 agent 尤须防）。
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


# ===========================================================================
# AC1 — 源即开发位：is_self_repo=True 时比对基准 = 仓内 templates/（非 plugin 安装位）
# ===========================================================================

def test_w21_s4_self_repo_source_is_dev_templates(tmp_path, iso_home):
    repo = _make_self_repo(tmp_path)
    # 开发位源：全部 agent 写 "SRC" 内容
    src = _seed_dev_templates(repo, {n: "SRC\n" for n in AGENT_NAMES})
    # 全局副本：一个 agent 漂移（内容 != 源）→ check 应据「仓内 templates 源」判漂移
    _seed_global_agents(iso_home, {n: ("SRC\n" if n != "qiyi-generator" else "DRIFTED\n")
                                   for n in AGENT_NAMES})

    result = heal_self_repo(repo, src_agents=src)

    # 断言 1：编排回执标明「源 = 开发位 templates/」（基准是仓内·非 plugin 安装位）
    assert result["source_root"] == str(src)
    # 断言 2：is_self_repo=True 被识别（开发仓自愈分支成立）
    assert result["is_self_repo"] is True
    # 断言 3：据仓内源判出 qiyi-generator 漂移（基准确实是开发位 templates·非 plugin）
    assert "qiyi-generator.md" in result["diagnosis"]["drift"]["global_agents"]


# ===========================================================================
# AC2 — 检查驱动幂等：逐类查实际==源时不动手（无修复回执·重复跑结果稳定）
# ===========================================================================

def test_w21_s4_self_repo_check_driven_no_op_when_equal(tmp_path, iso_home):
    repo = _make_self_repo(tmp_path)
    src = _seed_dev_templates(repo, {n: "SAME\n" for n in AGENT_NAMES})
    # 全局副本逐个 == 源（实际==源·无任何病症）
    _seed_global_agents(iso_home, {n: "SAME\n" for n in AGENT_NAMES})
    # W21-FINISH-S0：heal_self_repo 现透传 scripts/memory 收敛——本「全等→no-op」用例须把
    #   scripts/memory 维度也隔离成「实际==源」（否则默认源=真实 templates/·全局副本缺失 →
    #   缺件漂移 → 装入 → changed=True·破坏本用例 no-op 意图）。造空源 + 不造全局副本两端皆「无」
    #   即「实际==源（都没有该文件）」→ _content_drifted 源不可读 fail-safe False → no-op。
    sm_script_src = tmp_path / "tpl_scripts_empty"
    sm_script_src.mkdir()
    sm_mem_src = tmp_path / "tpl_memory_empty"
    sm_mem_src.mkdir()
    sm_script_tgt = iso_home / ".claude" / "scripts"
    sm_script_tgt.mkdir(parents=True)
    sm_mem_tgt = iso_home / ".claude" / "memory"
    sm_mem_tgt.mkdir(parents=True)
    # W21-FINISH-S1：heal_self_repo 现串入 S6 基线收敛——本「全等→no-op」用例须把 S6 维度也
    #   隔离成「实际==源 / 源缺跳过」（否则 S6-1 同步项目级 agent / S6-4 装 global.yaml /
    #   S6-5 收敛通用规则 → changed=True·破坏 no-op 意图）。① 项目级 .claude/agents/ seed 成
    #   == 源（S6-1 no-op·源仅 7·extra 3 源缺跳过不进 repaired）；② S6 身份/通用规则注入隔离
    #   （global.yaml 预置 → S6-4 在则不动；通用规则空源 → S6-5 跳过）。
    proj = repo / ".claude" / "agents"
    proj.mkdir(parents=True)
    for n in AGENT_NAMES:
        (proj / f"{n}.md").write_text("SAME\n", encoding="utf-8")  # 项目级 == 源 → S6-1 no-op
    s6 = _s6_isolate_args(tmp_path, iso_home)

    first = heal_self_repo(
        repo, src_agents=src,
        src_scripts=sm_script_src, src_memory=sm_mem_src,
        scripts_target=sm_script_tgt, memory_target=sm_mem_tgt, **s6)

    # 断言 1：实际==源 → 不动手（无漂移收敛回执）
    assert first["treatment"]["drift_converged"] == []
    # 断言 2：无废弃残留删（denylist 内无副本）
    assert first["treatment"]["orphan_deleted"] == []
    # 断言 3：编排自报 no-op（changed=False·检查驱动没东西可修·S6 也全 no-op）
    assert first["changed"] is False

    # 加固4（round2 ADV-4·幂等扩全 7·消抽查盲区）：实际==源逐一核全 7 核心 agent。
    #   原断言只抽查 qiyi-generator·扩到全 7 都验「实际==源」+「重复跑字节不变」。
    g = iso_home / ".claude" / "agents"
    # 断言 4：全 7 核心 agent 实际==源（"SAME\n"·一个不漏）
    for n in AGENT_NAMES:
        assert (g / f"{n}.md").read_text(encoding="utf-8") == "SAME\n"

    # 幂等：再跑一次·全 7 核心 agent 字节级不变 + 回执仍 no-op
    #   W21-FINISH-S0：第二次同样隔离 scripts/memory（与首次同参·维持「全等→no-op」意图）。
    before = {n: (g / f"{n}.md").read_bytes() for n in AGENT_NAMES}
    second = heal_self_repo(
        repo, src_agents=src,
        src_scripts=sm_script_src, src_memory=sm_mem_src,
        scripts_target=sm_script_tgt, memory_target=sm_mem_tgt, **s6)
    # 断言 5：重复跑全 7 核心 agent 全局副本字节级不变（稳定幂等·扩全 7 非抽查）
    for n in AGENT_NAMES:
        assert (g / f"{n}.md").read_bytes() == before[n]
    # 断言 6：第二次仍 no-op
    assert second["changed"] is False


# ───────────────────────────────────────────────────────────────────────────
# AC2 加固（round2 ADV-3·changed 正向路径）：上方 AC2 只测了 no-op（changed=False）。
#   补「真漂移」正向场景——全局 agent 副本内容 != 源 → 跑 heal_self_repo → changed=True +
#   drift_converged 非空（验 changed 正向路径真翻为 True·非恒 False·区别 no-op）。
# ───────────────────────────────────────────────────────────────────────────

def test_w21_s4_self_repo_changed_true_when_drift_converged(tmp_path, iso_home):
    repo = _make_self_repo(tmp_path)
    src = _seed_dev_templates(repo, {n: "SRC\n" for n in AGENT_NAMES})
    # 全局副本一个真漂移（qiyi-generator 内容 != 源·其余 == 源）→ 触发漂移收敛
    _seed_global_agents(iso_home, {n: ("SRC\n" if n != "qiyi-generator" else "DRIFTED\n")
                                   for n in AGENT_NAMES})

    result = heal_self_repo(repo, src_agents=src)

    # 断言 1（changed 正向）：有漂移被收敛 → changed=True（非 no-op·正向路径真翻 True）
    assert result["changed"] is True
    # 断言 2：drift_converged 非空（确实有处置发生·非空转）
    assert result["treatment"]["drift_converged"] != []
    # 断言 3：被收敛的是漂移的 qiyi-generator（回执含其全局路径）
    landed = iso_home / ".claude" / "agents" / "qiyi-generator.md"
    assert str(landed) in result["treatment"]["drift_converged"]
    # 断言 4（漂移真被修）：收敛后全局副本内容 == 源（DRIFTED → SRC）
    assert landed.read_text(encoding="utf-8") == "SRC\n"


# ===========================================================================
# AC3 — 源缺失 fail-closed：开发仓源损坏（agent 模板丢了）→ 跳过不瞎补 + 标红
# ===========================================================================

def test_w21_s4_self_repo_source_missing_fail_closed_red(tmp_path, iso_home):
    repo = _make_self_repo(tmp_path)
    # 开发仓源损坏：故意不写 qiyi-evaluator.md（该 agent 模板丢了）
    bodies = {n: "SRC\n" for n in AGENT_NAMES if n != "qiyi-evaluator"}
    src = _seed_dev_templates(repo, bodies)
    # 全局有 qiyi-evaluator 副本（但源没了·无更权威可依）
    _seed_global_agents(iso_home, {n: "WHATEVER\n" for n in AGENT_NAMES})

    result = heal_self_repo(repo, src_agents=src)

    # 断言 1（跳过不瞎补）：源缺失的 qiyi-evaluator 不进收敛回执（没拿坏/无源覆盖好副本）
    converged = result["treatment"]["drift_converged"]
    assert not any("qiyi-evaluator" in c for c in converged)

    # 断言 2（健康报告标红）：报告含「开发仓源缺失 qiyi-evaluator·需人工补」标红项
    failclosed = result["source_missing"]
    assert "qiyi-evaluator.md" in failclosed["missing"]
    assert result["health"]["red"] is True
    assert "需人工补" in failclosed["report"]


# ───────────────────────────────────────────────────────────────────────────
# AC3 加固（round2 ADV-2·源整体不存在边界·编排层防 repair 拿空源覆盖好副本）：
#   上方 AC3 测试只覆盖「源部分缺」（单个 agent 模板丢）。补「源目录**整体不存在**」极端
#   边界——经 heal_self_repo 编排：全集源缺失全标红 + 全局好副本**字节不变**（filtered_drift
#   隔离 repair 真生效·不拿空源覆盖好的全局副本=不损坏好副本）。
# ───────────────────────────────────────────────────────────────────────────

def test_w21_s4_self_repo_source_dir_absent_failclosed_no_overwrite(
        tmp_path, iso_home):
    repo = _make_self_repo(tmp_path)
    # 源目录**整体不存在**（不造 templates/agents/·src 指向不存在路径·开发位源彻底损坏）
    absent_src = repo / "templates" / "agents"
    assert not absent_src.exists()  # 前置：确认源目录真不存在
    # 全局有完整好副本（每个内容独特·便于字节级核对未被覆盖）
    good_bodies = {n: f"GOOD-{n}\n" for n in AGENT_NAMES}
    _seed_global_agents(iso_home, good_bodies)
    before = {n: (iso_home / ".claude" / "agents" / f"{n}.md").read_bytes()
              for n in AGENT_NAMES}

    result = heal_self_repo(repo, src_agents=absent_src)

    # 断言 1（全标红）：源目录整体不存在 → AGENT_NAMES 全集进 missing
    for n in AGENT_NAMES:
        assert f"{n}.md" in result["source_missing"]["missing"]
    # 断言 2（编排层 health 标红）：红传到 health（源缺失即标红口径）
    assert result["health"]["red"] is True
    # 断言 3（不瞎补·空源不进处置）：drift_converged 为空（没拿空源覆盖任何副本）
    assert result["treatment"]["drift_converged"] == []
    # 断言 4（核心保护·好副本字节不变）：全局每个好副本内容字节级未被改动
    for n in AGENT_NAMES:
        after = (iso_home / ".claude" / "agents" / f"{n}.md").read_bytes()
        assert after == before[n]


# ===========================================================================
# AC4 — 豁免不装 pack：is_self_repo=True 不装 .sky/pack/（复用 W19 report-only）
# ===========================================================================

def test_w21_s4_self_repo_exempt_no_install_pack(tmp_path, iso_home):
    repo = _make_self_repo(tmp_path)
    src = _seed_dev_templates(repo, {n: "SRC\n" for n in AGENT_NAMES})
    _seed_global_agents(iso_home, {n: "SRC\n" for n in AGENT_NAMES})

    result = heal_self_repo(repo, src_agents=src)

    # 断言 1：pack 走 exempt（复用 W19 既有 report-only·status == SELF_REPO_EXEMPT_MSG）
    assert result["pack"]["status"] == SELF_REPO_EXEMPT_MSG
    # 断言 2：开发仓不装 .sky/pack/ 项目副本（目录不被创建）
    assert not (repo / ".sky" / "pack").exists()


# ===========================================================================
# AC5 — 豁免不删自家 agent：不把自家项目级 sky-* agent 当外人删（项目内最新保留）
# ===========================================================================

def test_w21_s4_self_repo_exempt_no_delete_own_agents(tmp_path, iso_home):
    repo = _make_self_repo(tmp_path)
    src = _seed_dev_templates(repo, {n: "SRC\n" for n in AGENT_NAMES})
    _seed_global_agents(iso_home, {n: "SRC\n" for n in AGENT_NAMES})

    # 造自家项目级 .claude/agents/ 下的 sky-* agent。
    #   W21-FINISH-S1：本用例核心断言「项目级 agent **不被删除**」（5/28 误删保护·豁免成立）。
    #   ⚠️ S6-1 现会把项目级 agent **同步到源**（D-A：templates 是项目级 agent 的权威源·CC 项目级
    #     优先）——故项目级 seed 成 == 源（"SRC\n"），S6-1 对它们 no-op·隔离「同步覆盖」噪声，
    #     聚焦验证唯一变量 = 删除路径不碰项目级（豁免成立）。orchestrator 同 seed == 源。
    proj_agents = repo / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    own = {}
    for n in AGENT_NAMES:
        p = proj_agents / f"{n}.md"
        p.write_text("SRC\n", encoding="utf-8")  # == 源 → S6-1 no-op（隔离同步噪声·聚焦删除豁免）
        own[n] = p
    # 再加一个 qiyi-orchestrator（denylist 外·绝不该删·== 源 → S6-1 no-op）
    orch = proj_agents / "qiyi-orchestrator.md"
    orch.write_text("SRC\n", encoding="utf-8")
    # 源也补 orchestrator（S6-1 全 10 同步·有源才 no-op·无源会 skip 不影响存在性·但补齐更干净）
    (src / "qiyi-orchestrator.md").write_text("SRC\n", encoding="utf-8")

    heal_self_repo(repo, src_agents=src)

    # 断言 1：7 核心 agent 项目级文件全部保留（开发仓自家 agent 不被删·豁免成立）
    for n in AGENT_NAMES:
        assert own[n].exists()
    # 断言 2：qiyi-orchestrator 项目级文件保留（denylist 外·绝不泛删）
    assert orch.exists()
    # 断言 3：项目级 agent 内容字节不变（== 源·S6-1 no-op·删除路径未篡改/覆盖项目级）
    assert (proj_agents / "qiyi-generator.md").read_text(encoding="utf-8") == "SRC\n"


# ===========================================================================
# AC5 加固（round2 CR-2+ADV-1·防 5/28 误删雷·最高优先级）：
#   上方 test_w21_s4_self_repo_exempt_no_delete_own_agents「空过」——它只 seed 7 核心
#   AGENT_NAMES（∩ _CONVERGE_ORPHAN_DENYLIST = 空集）→ 废弃残留诊断 orphan.global_agents
#   恒空 → repair_four_treatments 的 `if orphan.get("global_agents")` 为假 →
#   _cleanup_orphan_agents **从不被调** → 删除路径根本没运行。它的「项目级保留」断言绿只
#   是「项目级天然不在删除目标」（架构成立），**无法区分**「豁免成立」vs「删除整体跳过」。
#
#   本加固造 denylist 内全局残留（sky-agent-watchdog.md）让删除路径**真触发**·再独立断言：
#     ① 全局 denylist 残留**被删**（证明废弃残留删除路径真运行·非整体跳过）；
#     ② 项目级 7 核心 + qiyi-orchestrator **全保留**（删除真运行时豁免仍成立）；
#     ③ 项目级内容字节不变。
#   若未来实现退化成「删除时连项目级一起误删」（5/28 雷复发）·本测试在删除路径真触发下会红。
# ===========================================================================

def test_w21_s4_self_repo_exempt_no_delete_own_agents_when_delete_path_runs(
        tmp_path, iso_home):
    repo = _make_self_repo(tmp_path)
    src = _seed_dev_templates(repo, {n: "SRC\n" for n in AGENT_NAMES})
    (src / "qiyi-orchestrator.md").write_text("SRC\n", encoding="utf-8")  # S6-1 全 10 同步·补源
    _seed_global_agents(iso_home, {n: "SRC\n" for n in AGENT_NAMES})

    # 关键：造**全局** denylist 内废弃残留（如 sky-agent-watchdog.md）→ 让废弃残留删除
    #   路径真触发（_detect_orphan_residual 命中 → repair 调 _cleanup_orphan_agents）。
    #   从 _CONVERGE_ORPHAN_DENYLIST 取真实成员（随 denylist 演进自适应·不硬编码名字）。
    glob_agents = iso_home / ".claude" / "agents"
    denylist_name = sorted(_CONVERGE_ORPHAN_DENYLIST)[0]  # 当前 = sky-agent-watchdog
    residual = glob_agents / f"{denylist_name}.md"
    residual.write_text("STALE-WATCHDOG\n", encoding="utf-8")

    # 造自家项目级 .claude/agents/ 下的 sky-* agent（不该被当外人删）。
    #   W21-FINISH-S1：S6-1 现会把项目级 **受管 10** agent 同步到源（D-A）——故 7 核心 +
    #     orchestrator 项目级 seed 成 == 源（"SRC\n"·S6-1 no-op·隔离同步噪声）。
    #   ⚠️ 项目级也放一份同名 denylist 残留（sky-agent-watchdog.md）——sky-agent-watchdog **不在**
    #     MANAGED_AGENT_NAMES（S6-1 不碰它·保持 OWN-WATCHDOG）·验删除真运行时只删全局残留·
    #     绝不连项目级一起误删（5/28 雷的精确复发形态）。
    proj_agents = repo / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    own = {}
    for n in AGENT_NAMES:
        p = proj_agents / f"{n}.md"
        p.write_text("SRC\n", encoding="utf-8")  # == 源 → S6-1 no-op
        own[n] = p
    orch = proj_agents / "qiyi-orchestrator.md"
    orch.write_text("SRC\n", encoding="utf-8")  # == 源 → S6-1 no-op
    proj_residual = proj_agents / f"{denylist_name}.md"
    proj_residual.write_text("OWN-WATCHDOG\n", encoding="utf-8")  # 非 MANAGED → S6-1 不碰·字节不变

    result = heal_self_repo(repo, src_agents=src)

    # 断言 1（删除路径真运行的硬证据）：全局 denylist 残留**被删**（解遮蔽真发生）。
    assert not residual.exists()
    # 断言 2（回执可观测·删除路径确实跑了非空转）：orphan_deleted 含被删的全局残留路径。
    assert str(residual) in result["treatment"]["orphan_deleted"]

    # 断言 3（删除真运行时豁免仍成立）：项目级 7 核心 agent 全部保留。
    for n in AGENT_NAMES:
        assert own[n].exists()
    # 断言 4：项目级 qiyi-orchestrator 保留（绝不泛删·豁免成立）。
    assert orch.exists()
    # 断言 5（5/28 雷精确锚）：项目级同名 denylist 残留**保留**（废弃残留删只动全局·
    #   绝不连项目级一起删·repair_four_treatments 只对 glob_agents 删 denylist）。
    assert proj_residual.exists()
    # 断言 6：项目级内容字节不变（== 源·S6 未篡改/覆盖项目级·denylist 残留非 MANAGED 不被 S6-1 碰）。
    assert own["qiyi-generator"].read_text(encoding="utf-8") == "SRC\n"
    assert proj_residual.read_text(encoding="utf-8") == "OWN-WATCHDOG\n"
