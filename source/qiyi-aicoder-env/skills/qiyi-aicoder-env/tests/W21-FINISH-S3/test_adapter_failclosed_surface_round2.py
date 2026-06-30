"""W21-FINISH-S3 round2 — 修 4 簇 Reviewer 接线缺陷（适配层 fail-closed 信号 surface + step③ stage 守卫）。

Reviewer 对抗路 findings F1/F2/F3/F4/F8（dev/subagent-share/W21-FINISH-S3/reviewer/findings.md）·
主 agent triage 读码核实**都是真问题**·本文件先 RED 证缺陷·再驱动 GREEN：

  - 簇 A（F3·HIGH）：`_adapt_heal_result` global_identity status **只来自 register_result**·
    heal 身份子回执 global_yaml_ensured(可 failsafe)/user_yaml_cleaned(可 broken·unlink OSError
    真实可触发) 只挂子字段·status 未经 _worst_status 并入 → main all_ok 不捕获身份 broken/failsafe·
    假绿（破 run_repair「broken 不静默」不变式）。对比 CLAUDE.md/prompts_hook 维度都正确 _worst_status·
    唯独 global_identity 漏。
  - 簇 B（F4·HIGH）：适配层完全不读 heal.health.red + source_missing_*.red → 脚本/memory 源缺失
    fail-closed 标红（W21 体检自愈核心健康信号）接主路径后 dormant → 源损坏(botched checkout)时
    health.red=True 被吞·main all_ok=True 假绿（源坏却说健康）。
  - 簇 C（F1/F2·MED·同根）：heal_business step③ 项目级删 `_delete_residual_managed_agents(proj,
    plugin_root=None)` 无 stage 守卫·无条件执行·但「全局 Step1 兜底」只对 STAGE_USAGE_STEP1 成立。
    STAGE_UNCERTAIN(坏 plugin_root)/NATIVE_STEP2 半迁移下 step① 不装全局 → 未迁 agent 仅存项目级 →
    step③ 删唯一份(dispatch 死)。违 Sky 方案 D「装成功才清」。
  - 簇 D（F8·MED·与 F3 同类）：heal_self_repo 合成 agent_hook status 硬编码 "ok"·吞
    _clean_global_bare_agents 的 gated(WARN·botched checkout 信号) / converge_agents_to_project
    的 failsafe(源坏没装上) → 维护者读 per-item prompts_hook=ok 看不到「agent 源坏」。

铁律：
- ⛔ `assert X or Y` 二选一禁用；多判据独立 assert。✅ `assert x in {...}` 合法。
- ✅ iso_home 三重隔离（monkeypatch HOME + setattr sec.Path.home + delenv SKY_AGENTS_TARGET）·
   ⛔ 绝不碰真实 ~/.claude/agents、~/.claude/qiyi-aicoder-env。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
"""
from __future__ import annotations

import os
import shutil
import subprocess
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
    STAGE_NATIVE_STEP2,
    STAGE_UNCERTAIN,
    heal_business_project,
    heal_self_repo,
    run_repair,
)

SKILL_ROOT = CHECKS_DIR.parent
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"


# ---------------------------------------------------------------------------
# fixtures（照抄既有 test_run_repair_routes_to_heal.py 的 iso_home·三重隔离）
# ---------------------------------------------------------------------------

@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """三重隔离 HOME → tmp_path/home·绝不碰真实 ~/.claude。"""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")
    return home


def _make_business_project(tmp_path: Path) -> Path:
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    return biz


def _seed_global_agents(home: Path, bodies: dict) -> Path:
    g = home / ".claude" / "agents"
    g.mkdir(parents=True, exist_ok=True)
    for n, body in bodies.items():
        (g / f"{n}.md").write_text(body, encoding="utf-8")
    return g


def _base_register():
    return {"item": "global_identity", "status": "ok", "registered": False,
            "detail": "", "fix": "", "repairable": True}


def _base_ship_gate():
    return {"item": "prompts_hook", "status": "ok", "repaired": None}


def _base_dev_skeleton():
    return {"item": "dev_skeleton", "status": "ok", "detail": "",
            "fix": "", "repairable": True}


def _base_claude_md():
    return {"item": "CLAUDE.md", "status": "ok", "detail": "",
            "fix": "", "repairable": True}


def _minimal_business_heal(**overrides):
    """最小 heal_business 风格嵌套 dict（4 硬约束适配层入参·可 override 子回执）。"""
    heal = {
        "is_self_repo": False, "not_business": False, "source_root": "x",
        "treatment": {"drift_converged": [], "script_drift_converged": [],
                      "memory_drift_converged": [], "orphan_deleted": [],
                      "redundant_removed": [], "cache_cleaned": [], "worktrees_cleaned": []},
        "treatment_business": {"project_agents_deleted": [], "global_agents_deleted": [],
                               "global_orphans_cleaned": [], "agent_treatment_skipped": False},
        "agent_hook": {"item": "prompts_hook", "status": "ok", "detail": "", "fix": "",
                       "repairable": True, "stage": "usage_step1", "deleted": [],
                       "cleaned": [], "repaired": None},
        "pack": {"item": "pack", "status": "ok", "detail": "", "fix": "",
                    "repairable": True, "repaired": []},
        # 身份子回执（默认健康·簇 A 由 override 注入 broken/failsafe）
        "user_yaml_cleaned": {"item": "global_identity", "status": "ok", "cleaned": []},
        "global_yaml_ensured": {"item": "global_identity", "status": "ok",
                                "installed": False, "failsafe": False},
        "common_rules_converged": {"item": "claude_md", "status": "ok", "repaired": [],
                                   "skipped": [], "failsafe": False},
        "claude_md_converged": {"item": "claude_md", "status": "ok", "repaired": "",
                                "failsafe": False},
        # 源缺失回执（默认无缺·簇 B 由 override 注入 red=True）
        "source_missing_scripts": {"missing": [], "filtered_drift": [],
                                   "report": "源齐备", "red": False},
        "source_missing_memory": {"missing": [], "filtered_drift": [],
                                  "report": "源齐备", "red": False},
        "changed": False,
    }
    heal.update(overrides)
    return heal


def _adapt(heal, ph_recheck=None):
    return sec._adapt_heal_result(
        heal,
        register_result=_base_register(),
        ship_gate_result=_base_ship_gate(),
        dev_skeleton_result=_base_dev_skeleton(),
        claude_md_result=_base_claude_md(),
        prompts_hook_recheck=ph_recheck,
    )


# ===========================================================================
# 簇 A（F3·HIGH）— 适配层 global_identity 必须 surface heal 身份子回执的 broken/failsafe
# ===========================================================================

def test_clusterA_adapter_global_identity_surfaces_user_yaml_broken(iso_home, tmp_path):
    """簇 A·RED：heal user_yaml_cleaned.status=broken（_clean_project_user_yaml unlink OSError
    真实可触发）·register=ok → global_identity.status 必须 != "ok"（broken surface）。

    现状（缺陷）：gi["status"] 只取 register（ok）·user_yaml broken 仅挂 heal_user_yaml_cleaned
    子字段·status 不并入 → global_identity.status=ok（假绿·破「broken 不静默」不变式）。
    """
    heal = _minimal_business_heal(
        user_yaml_cleaned={"item": "global_identity", "status": "broken",
                           "detail": "删项目级身份残留失败（权限/竞态）",
                           "fix": "检查 .sky/user.yaml 权限", "repairable": True,
                           "cleaned": []},
    )
    by_item = _adapt(heal)
    gi = by_item["global_identity"]
    # broken 必须 surface 到 global_identity.status（main all_ok 据此捕获·非假绿）
    assert gi["status"] == "broken"
    # registered 子字段不被覆盖（硬约束 2 仍成立）
    assert gi["registered"] is False


def test_clusterA_adapter_global_identity_surfaces_global_yaml_failsafe(iso_home, tmp_path):
    """簇 A·RED：heal global_yaml_ensured.status=failsafe（tpl 不可读·身份单点没装上）·
    register=ok → global_identity.status 必须 != "ok"（failsafe surface·非静默吞）。

    现状（缺陷）：failsafe 仅挂 heal_global_yaml 子字段·status 不并入 → global_identity.status=ok。
    """
    heal = _minimal_business_heal(
        global_yaml_ensured={"item": "global_identity", "status": "failsafe",
                             "detail": "全局 global.yaml 缺失但 tpl 源不可读（fail-safe：不装）",
                             "fix": "检查 templates/global.tmpl.yaml", "repairable": False,
                             "installed": False, "failsafe": True},
    )
    by_item = _adapt(heal)
    gi = by_item["global_identity"]
    # failsafe 是未知 status → _worst_status 当 broken 级（>ok）→ surface（main all_ok=False）
    assert gi["status"] != "ok"
    assert gi["registered"] is False


def test_clusterA_adapter_global_identity_ok_when_all_healthy(iso_home, tmp_path):
    """簇 A·守正：身份子回执全 ok + register ok → global_identity.status=ok（不误红健康态）。

    防过修：修复不能把健康身份态误判 broken（_worst_status(ok,ok,ok)==ok）。
    """
    heal = _minimal_business_heal()  # 默认全 ok
    by_item = _adapt(heal)
    assert by_item["global_identity"]["status"] == "ok"


# ===========================================================================
# 簇 B（F4·HIGH）— 适配层必须读 health.red / source_missing_*.red → all_ok 能捕获源损坏
# ===========================================================================

def test_clusterB_adapter_source_missing_scripts_red_breaks_all_ok(iso_home, tmp_path):
    """簇 B·RED（适配层级·精确）：heal.source_missing_scripts.red=True（脚本源缺失·需人工补）→
    by_item 必须有某项 status != "ok"（让 main all_ok=False 捕获源损坏）。

    现状（缺陷）：适配层完全不读 source_missing_*.red → 5 键全 ok → all_ok=True（假绿·源坏却说健康）。
    """
    heal = _minimal_business_heal(
        source_missing_scripts={"missing": ["sky-rfc-quality-check.py"],
                                "filtered_drift": [],
                                "report": "源缺失 sky-rfc-quality-check.py·需人工补",
                                "red": True},
    )
    by_item = _adapt(heal)
    # 模拟 main 的 all_ok 口径（5 键 status 全 ok 才 all_ok）
    statuses = [by_item[k]["status"] for k in by_item]
    all_ok = all(s == "ok" for s in statuses)
    assert all_ok is False, f"源缺失 red=True 应破 all_ok·实际 statuses={statuses}"


def test_clusterB_adapter_source_missing_memory_red_breaks_all_ok(iso_home, tmp_path):
    """簇 B·RED：heal.source_missing_memory.red=True（memory 源缺失）→ all_ok 能捕获。"""
    heal = _minimal_business_heal(
        source_missing_memory={"missing": ["feedback_rfc_traps.md"],
                               "filtered_drift": [],
                               "report": "源缺失 feedback_rfc_traps.md·需人工补",
                               "red": True},
    )
    by_item = _adapt(heal)
    statuses = [by_item[k]["status"] for k in by_item]
    assert all(s == "ok" for s in statuses) is False


def test_clusterB_adapter_health_red_breaks_all_ok(iso_home, tmp_path):
    """簇 B·RED：heal.health.red=True（heal_self_repo 三类源缺失总开关）→ all_ok 能捕获。

    heal_self_repo 产 health={"red":bool}（agent/scripts/memory 任一源缺失即红）。
    适配层接主路径后必须让 health.red surface 到 all_ok。
    """
    heal = _minimal_business_heal(health={"red": True})
    by_item = _adapt(heal)
    statuses = [by_item[k]["status"] for k in by_item]
    assert all(s == "ok" for s in statuses) is False


def test_clusterB_adapter_source_missing_detail_observable(iso_home, tmp_path):
    """簇 B·可观测：源缺失 red=True 时·report 文案应并入某项 detail（维护者看得到哪类源缺）。"""
    heal = _minimal_business_heal(
        source_missing_scripts={"missing": ["sky-rfc-quality-check.py"],
                                "filtered_drift": [],
                                "report": "源缺失 sky-rfc-quality-check.py·需人工补",
                                "red": True},
    )
    by_item = _adapt(heal)
    # detail 全文拼接里能找到「源缺失」字样（非黑洞丢弃·可观测）
    all_detail = " ".join(str(by_item[k].get("detail", "")) for k in by_item)
    assert "源缺失" in all_detail


def test_clusterB_adapter_no_source_missing_keeps_ok(iso_home, tmp_path):
    """簇 B·守正：无源缺失（red 全 False·无 health）→ all_ok 不被误破（防过修）。"""
    heal = _minimal_business_heal()  # 默认 red 全 False·无 health 键
    by_item = _adapt(heal)
    statuses = [by_item[k]["status"] for k in by_item]
    assert all(s == "ok" for s in statuses) is True


# ===========================================================================
# 簇 B（F4·HIGH）— 端到端真子进程 main auto-heal·业务项目 scripts 源缺失 → all_ok=False
# ===========================================================================

def _copy_skill_without_memory_source(tmp_path: Path) -> Path:
    """复制 skill（checks/ + templates/）到 tmp·删 templates/memory/ 制造 memory 源缺失。

    SKILL_ROOT = Path(__file__).resolve().parent.parent → 复制后脚本自身定位新 templates/
    （converge_source_root() = <copy>/templates）·删 memory/ → heal_business source_missing_
    memory.red=True（真实 botched-checkout 场景·非 mock）。返回复制后的脚本路径。

    W27-S4 适配：原场景删 templates/scripts/——分发脚本族已删·生产 SCRIPT_DRIFT_NAMES 清空
    （scripts 源缺失合法不红）→ e2e RED 主角换 memory 源（MEMORY_DRIFT_NAMES 仍含
    feedback_rfc_traps.md·同一 source_missing fail-closed surface·F4 覆盖不丢）。
    """
    skill_copy = tmp_path / "skillcopy"
    (skill_copy / "checks").mkdir(parents=True)
    shutil.copy2(CHECKS_DIR / "qiyi_env_check.py", skill_copy / "checks" / "qiyi_env_check.py")
    # 复制 templates/ 但删 memory/（制造 memory 源缺失·fail-closed health.red）
    shutil.copytree(SKILL_ROOT / "templates", skill_copy / "templates")
    memory_src = skill_copy / "templates" / "memory"
    if memory_src.exists():
        shutil.rmtree(memory_src)
    assert not memory_src.exists(), "复制后 templates/memory/ 应已删（制造源缺失）"
    return skill_copy / "checks" / "qiyi_env_check.py"


def _seed_global_noise_free(home: Path) -> None:
    """中和 CLAUDE.md(global_scenario) + BMAD 环境噪声·让 all_ok 纯反映源缺失（隔离 F4 效应）。

    不中和则 CLAUDE.md=broken(全局缺场景分流) + BMAD=missing(无 bmad skill) 独立令 all_ok=False·
    无论 F4 修没修都 False → 假 RED（test passes for wrong reason）。中和后 healthy run all_ok=True·
    源缺失是唯一能破 all_ok 的因 → 真 RED（现状 all_ok=True 假绿·修后 False）。
    """
    (home / ".claude").mkdir(parents=True, exist_ok=True)
    (home / ".claude" / "CLAUDE.md").write_text("场景分流铁律占位\n", encoding="utf-8")
    (home / ".claude" / "skills" / "bmad-foo").mkdir(parents=True, exist_ok=True)


def _run_main_subprocess(script: Path, biz: Path, home: Path):
    import json as _json
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["SKY_AUTO_HEAL_NONINTERACTIVE"] = "1"
    env.pop("SKY_AGENTS_TARGET", None)
    proc = subprocess.run(
        [sys.executable, str(script), "--mode", "auto-heal",
         "--project-root", str(biz)],
        capture_output=True, text=True, env=env, timeout=120,
    )
    return proc, _json.loads(proc.stdout)


def test_clusterB_e2e_subprocess_business_memory_source_missing_all_ok_false(
        iso_home, tmp_path):
    """簇 B·RED（端到端·任务指定形态）：真子进程跑 main auto-heal·业务项目 memory 源缺失 →
    all_ok=False + rc!=0（source_missing fail-closed 必 surface·非假绿 rc=0）。

    原缺陷（F4）：适配层不读 source_missing_*.red → 源缺失也 all_ok=True·rc=0（假绿掩盖 botched 源）。
    W27-S4 适配：RED 主角 scripts 源 → memory 源（分发脚本族已删·见 _copy_skill_without_memory_source）。
    隔离：HOME=tmp（子进程独立环境）·脚本复制到 tmp 删 memory 源·绝不碰真实 ~/.claude / 真实 templates。
    ⚠️ 中和 CLAUDE.md/BMAD 环境噪声（_seed_global_noise_free）→ all_ok 纯反映源缺失（真 RED·
       否则 CLAUDE.md/BMAD 独立令 all_ok=False·修没修都 False=假 RED·见 §3 reviewer F4 probe 教训）。
    """
    _seed_global_noise_free(iso_home)
    script = _copy_skill_without_memory_source(tmp_path)
    biz = _make_business_project(tmp_path)
    proc, out = _run_main_subprocess(script, biz, iso_home)
    # 源缺失 fail-closed → all_ok 必 False + rc 必非 0（source_missing surface·非假绿）
    assert out["all_ok"] is False, f"memory 源缺失应 all_ok=False·实际 out={out}"
    assert proc.returncode != 0, f"all_ok=False 应 rc!=0·实际 rc={proc.returncode}"


def test_clusterB_e2e_subprocess_healthy_source_all_ok_true_control(iso_home, tmp_path):
    """簇 B·守正（端到端控制组）：scripts 源**齐全** + 噪声中和 → all_ok=True + rc=0（防过修）。

    与上面 RED 同环境但保留 scripts 源 → healthy run 必 all_ok=True（证 all_ok=False 纯由源缺失驱动·
    非环境其它因素·也证修复不会把健康态误红）。
    """
    _seed_global_noise_free(iso_home)
    # 完整复制 skill（**不删** scripts 源·healthy）
    skill_copy = tmp_path / "skillcopy_ok"
    (skill_copy / "checks").mkdir(parents=True)
    shutil.copy2(CHECKS_DIR / "qiyi_env_check.py", skill_copy / "checks" / "qiyi_env_check.py")
    shutil.copytree(SKILL_ROOT / "templates", skill_copy / "templates")
    assert (skill_copy / "templates" / "scripts").exists(), "control 组 scripts 源应在"
    biz = _make_business_project(tmp_path)
    proc, out = _run_main_subprocess(skill_copy / "checks" / "qiyi_env_check.py", biz, iso_home)
    # healthy 源 + 噪声中和 → all_ok=True + rc=0（控制组·证源缺失是唯一变量）
    assert out["all_ok"] is True, f"healthy 源应 all_ok=True·实际 out={out}"
    assert proc.returncode == 0, f"all_ok=True 应 rc=0·实际 rc={proc.returncode}"


# ===========================================================================
# 簇 C（F1/F2·MED·同根）— heal_business step③ 项目级删需 stage 守卫（装成功才清·过渡态不删唯一份）
# ===========================================================================

def test_clusterC_uncertain_stage_does_not_delete_project_agents(iso_home, tmp_path):
    """簇 C·RED（F1）：STAGE_UNCERTAIN（坏 plugin_root·解析失败 fail-closed）下·
    业务项目项目级 agent 不被 step③ 删（fail-closed 态不该删项目级·保护 > 修漂移）。

    现状（缺陷）：step③ `_delete_residual_managed_agents(proj, plugin_root=None)` 无 stage 守卫·
    UNCERTAIN 态 step① 不装全局（fail-closed 只报告）→ 项目级若是唯一份 → step③ 删 → agent vanish。
    """
    biz = _make_business_project(tmp_path)
    # 全局空（无 agent 副本·项目级是潜在唯一份）
    (iso_home / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
    # 业务项目项目级有 7 核心 agent（潜在唯一 live 副本）
    proj_agents = biz / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in AGENT_NAMES:
        (proj_agents / f"{n}.md").write_text(f"# {n} proj-only\n", encoding="utf-8")
    # 坏 plugin_root（不存在路径）→ _detect_agent_stage 解析失败 → STAGE_UNCERTAIN
    bad_plugin = tmp_path / "does-not-exist-plugin"
    assert not bad_plugin.exists()

    result = heal_business_project(biz, plugin_root=bad_plugin)

    # 前置确证：确实进了 UNCERTAIN fail-closed 态（坏 plugin → 解析失败）
    assert result["agent_hook"]["stage"] == STAGE_UNCERTAIN
    # 核心断言：UNCERTAIN 态项目级 agent 不被删（fail-closed 不动手·逐项独立断言）
    for n in AGENT_NAMES:
        assert (proj_agents / f"{n}.md").exists(), \
            f"UNCERTAIN fail-closed 态项目级 {n} 不该被删（保护唯一份）"
    # 留痕：treatment_business.project_agents_deleted 为空（没删）
    assert result["treatment_business"]["project_agents_deleted"] == []


def test_clusterC_half_migration_native_step2_keeps_unmigrated_project_agent(
        iso_home, tmp_path):
    """簇 C·RED（F2）：半迁移 STAGE_NATIVE_STEP2（plugin 部分原生）·未迁 agent 仅存项目级 →
    该 agent 项目级不被 step③ 删光（无全局/plugin 兜底的未迁 agent 必须保护）。

    现状（缺陷）：Step2 step① 不装全局（plugin 有原生→不 cp）·未迁 agent 全局/plugin 都无副本·
    step③ plugin_root=None 无条件删项目级 10 → 未迁 agent 全 vanish（dispatch 死·probe 实证 7 vanish）。
    """
    biz = _make_business_project(tmp_path)
    # fake plugin 半迁移：只前 3 个 MANAGED 有 plugin 原生 agents/，未迁的没有
    plugin = tmp_path / "plugin-half"
    plugin_agents = plugin / "agents"
    plugin_agents.mkdir(parents=True)
    migrated = list(MANAGED_AGENT_NAMES[:3])
    unmigrated = [n for n in MANAGED_AGENT_NAMES if n not in migrated]
    for n in migrated:
        (plugin_agents / f"{n}.md").write_text(f"# {n} plugin native\n", encoding="utf-8")
    # 全局空（未迁 agent 全局无副本）
    (iso_home / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
    # 业务项目项目级有全 10（含未迁的——未迁 agent 项目级是唯一 live 副本）
    proj_agents = biz / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (proj_agents / f"{n}.md").write_text(f"# {n} proj-only\n", encoding="utf-8")

    result = heal_business_project(biz, plugin_root=plugin)

    # 前置确证：plugin 有原生 → STAGE_NATIVE_STEP2（半迁移态）
    assert result["agent_hook"]["stage"] == STAGE_NATIVE_STEP2
    # 核心断言：未迁 agent（plugin/全局都无替身）项目级不被删（保护唯一份·逐项独立断言）
    for n in unmigrated:
        assert (proj_agents / f"{n}.md").exists(), \
            f"未迁 agent {n}（无 plugin/全局兜底）项目级不该被删（保护唯一份·防 dispatch 死）"


def test_clusterC_full_native_plugin_still_cleans_project_shadow(iso_home, tmp_path):
    """簇 C·守正（不破 Sky 方案 D 正常态）：plugin 全 native（全 10 替身）→ 业务项目项目级
    遮蔽残留仍被清（清项目级遮蔽·plugin 兜底·正常态不被守卫误拦）。

    防过修：stage 守卫不能把「全 native plugin 有兜底」的正常清项目级遮蔽也拦掉。
    """
    biz = _make_business_project(tmp_path)
    # fake plugin 全 native（全 10 替身·业务正常态）
    plugin = tmp_path / "plugin-full"
    plugin_agents = plugin / "agents"
    plugin_agents.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (plugin_agents / f"{n}.md").write_text(f"# {n} plugin native\n", encoding="utf-8")
    (iso_home / ".claude" / "agents").mkdir(parents=True, exist_ok=True)
    # 项目级遮蔽残留（业务项目不该有·全 native plugin 有兜底→该清）
    proj_agents = biz / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in AGENT_NAMES:
        (proj_agents / f"{n}.md").write_text(f"# {n} proj-shadow\n", encoding="utf-8")
    # 别 skill agent（绝不该被清·MANAGED 名单外）
    (proj_agents / "sky-foo.md").write_text("OTHER\n", encoding="utf-8")

    result = heal_business_project(biz, plugin_root=plugin)

    assert result["agent_hook"]["stage"] == STAGE_NATIVE_STEP2
    # 全 native plugin 有兜底 → 项目级 MANAGED 遮蔽被清（逐项独立断言）
    for n in AGENT_NAMES:
        assert not (proj_agents / f"{n}.md").exists(), \
            f"全 native plugin 有兜底·项目级遮蔽 {n} 应被清（不被守卫误拦）"
    # 别 skill sky-foo 保留（非泛删·共享命名空间保护）
    assert (proj_agents / "sky-foo.md").exists()


# ===========================================================================
# 簇 D（F8·MED·与 F3 同类）— heal_self_repo agent_hook 不静默吞 converge failsafe / clean WARN
# ===========================================================================

def _make_self_repo_with_agent_src(tmp_path: Path, give_names) -> Path:
    """造 is_self_repo=True 开发仓·仓内 templates/agents/ 只给 give_names（残缺=botched checkout）。"""
    dev = tmp_path / "qiyi-aicoder-env"
    (dev / "templates" / "agents").mkdir(parents=True)
    for n in give_names:
        (dev / "templates" / "agents" / f"{n}.md").write_text(
            f"# {n} dev src\n", encoding="utf-8")
    (dev / "templates" / "pack").mkdir(parents=True)
    for fn in ("scenario-routing.md", "skill-map.md", "feishu-sync.md"):
        (dev / "templates" / "pack" / fn).write_text(f"# {fn}\n", encoding="utf-8")
    (dev / "DEV-REPO-MARKER.md").write_text(
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8")
    return dev


def test_clusterD_self_repo_agent_hook_surfaces_warn_gated_botched_checkout(
        iso_home, tmp_path):
    """簇 D·RED（F8）：开发仓 agent 源残缺（botched checkout·7 个只给 2 个）→ _clean_global_bare_
    agents WARN-gated → 合成 agent_hook.status 必须 != "ok"（WARN/源坏信号 surface·非硬编码 ok）。

    现状（缺陷）：agent_hook status 硬编码 "ok"·吞 global_bare_cleaned.gated(WARN) +
    agent_project_synced 只装了部分 → 维护者看 prompts_hook=ok 看不到「agent 源坏·清理被 WARN 拦」。
    """
    # 全局裸名旧副本（待清·但源残缺→WARN-gated 不清）
    _seed_global_agents(iso_home, {"qiyi-generator": "GLOBAL BARE\n"})
    # 开发仓源残缺：MANAGED 10 个只给前 2（botched checkout·_source_agents_complete=False→WARN）
    give = list(MANAGED_AGENT_NAMES[:2])
    dev = _make_self_repo_with_agent_src(tmp_path, give)
    src_agents = dev / "templates" / "agents"

    result = heal_self_repo(
        dev, src_agents=src_agents,
        agents_target=iso_home / ".claude" / "agents")

    # 前置确证：源残缺 → 全局裸名清理 WARN-gated（botched checkout 信号·5/28 保护正确触发）
    gbc = result["global_bare_cleaned"]
    assert gbc["gated"] is True
    assert gbc["gate_level"] == "WARN"
    # 核心断言：合成 agent_hook.status 必须 surface WARN/源坏（非硬编码 ok·不静默吞）
    assert result["agent_hook"]["status"] != "ok", \
        "源残缺 botched checkout(WARN-gated) 应 surface 到 agent_hook.status·非硬编码 ok"


def test_clusterD_self_repo_agent_hook_surfaces_converge_failsafe(iso_home, tmp_path):
    """簇 D·RED（F8）：converge_agents_to_project failsafe（源目录不可解析·项目级没装上）→
    合成 agent_hook.status 必须 != "ok"（failsafe 是源坏·应升 status·不静默吞）。

    现状（缺陷）：agent_hook status 硬编码 ok·吞 agent_project_synced.failsafe（源坏没装上）。
    """
    # 开发仓但 src_agents 指向不存在目录（converge_agents_to_project failsafe）
    dev = _make_self_repo_with_agent_src(tmp_path, list(MANAGED_AGENT_NAMES[:2]))
    bad_src = tmp_path / "no-such-agents-src"
    assert not bad_src.exists()

    result = heal_self_repo(
        dev, src_agents=bad_src,
        agents_target=iso_home / ".claude" / "agents")

    # 前置确证：源不可解析 → converge_agents_to_project failsafe
    aps = result["agent_project_synced"]
    assert aps["failsafe"] is True
    # 核心断言：failsafe（源坏没装上）surface 到 agent_hook.status（非硬编码 ok）
    assert result["agent_hook"]["status"] != "ok", \
        "converge failsafe（源坏项目级没装上）应 surface 到 agent_hook.status·非硬编码 ok"


def test_clusterD_self_repo_agent_hook_ok_when_healthy(iso_home, tmp_path):
    """簇 D·守正：开发仓源齐全（全 10 MANAGED）+ 正常 converge → agent_hook.status=ok
    （健康态不误红·防过修）。

    gated 在「源齐全·项目级正常装好后清全局」场景为 gate_level=OK（gated=False）→ status 保持 ok。
    """
    # 全 10 源齐全（非 botched·_source_agents_complete=True）
    dev = _make_self_repo_with_agent_src(tmp_path, list(MANAGED_AGENT_NAMES))
    src_agents = dev / "templates" / "agents"
    (iso_home / ".claude" / "agents").mkdir(parents=True, exist_ok=True)

    result = heal_self_repo(
        dev, src_agents=src_agents,
        agents_target=iso_home / ".claude" / "agents")

    # 源齐全·converge 正常（非 failsafe）
    assert result["agent_project_synced"]["failsafe"] is False
    # 健康态 agent_hook.status=ok（不被守卫误红·防过修）
    assert result["agent_hook"]["status"] == "ok"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
