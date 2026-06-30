"""bugfix — check_prompts_hook 开发仓 STAGE_DEV 分支落地缺口（check/repair 判据对齐）。

性质：补 W21-FINISH-S3 已评审通过的 STAGE_DEV 开发仓豁免在 **check 侧**的落地缺口。
  repair 侧（heal_self_repo S6 + _adapt_heal_result L4467）已落地「开发仓 agent 走项目级·
  全局缺 agent 是正确态·不报 missing」；但 check 侧 check_prompts_hook 只对 STAGE_NATIVE_STEP2
  做了语义反转（L2877），STAGE_DEV **fallthrough** 到老逻辑（L2920+）查全局缺 7 → 误报 missing。
  → 开发仓跑 `--mode check` prompts_hook 永远假阳性 missing（all_ok=False·与 repair 行为矛盾）。

正确态（== repair 侧 heal_self_repo S6 不动点·复用同 helper 保 check/repair 判据零分叉）：
  ① 项目级 .claude/agents/ 装齐全 10 MANAGED + SHA-256==源（_project_agents_installed=True）；
  ② 全局 ~/.claude/agents/ 无本 skill 管理 MANAGED 残留（_clean_global_bare_agents 的清理目标）；
  两者皆满足 → check 判 ok（= repair 是 no-op）；项目级缺 → missing（需 auto-heal 装项目级）；
  全局有残留 → 非 ok（需 auto-heal 清全局裸名）。
  ⛔ 不查「全局缺 7」（W20 前老逻辑·开发仓 agent 在项目级/plugin 原生·非全局）。

判据零分叉：check STAGE_DEV 用 templates_root（默认 AGENTS_TEMPLATE_DIR = SKILL_ROOT/templates/agents）
  调 _project_agents_installed —— 与 repair 侧 converge_agents_to_project 用的
  converge_source_root()/agents（== SKILL_ROOT/templates/agents）**同一路径**。

约束：stdlib-only / tmp_path 隔离 fake HOME（⛔ 禁动真实 ~/.claude/agents/）/ 跨平台 Path API /
  ⛔ 禁 `assert A or B` 二选一断言（W15 D1-F·多判据拆独立 assert）。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

# tests/ 根下 → parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/）。
SKILL_ROOT = Path(__file__).resolve().parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"
SHIP_GATE_TEMPLATE = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_dev_stage", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)

TEN_MANAGED = ec.MANAGED_AGENT_NAMES  # 动态镜像生产名单（W27-S4 后 9 = 7 核心 + orchestrator + planner-reviewer）


def _make_dev_repo(tmp_path: Path) -> Path:
    """造 is_self_repo=True 的开发仓 fixture（三判据 AND：目录名 + 明牌 + frontmatter 暗号）。"""
    dev_repo = tmp_path / "qiyi-aicoder-env"            # 判据 #1：目录名
    dev_repo.mkdir()
    (dev_repo / "DEV-REPO-MARKER.md").write_text(       # 判据 #2/#3：明牌 + frontmatter 暗号
        f"---\n{ec.MARKER_DEV_REPO_TOKEN}\n---\n# dev repo marker (test fixture)\n",
        encoding="utf-8")
    return dev_repo


def _install_project_agents(dev_repo: Path, names) -> Path:
    """把指定 agent 从 TEMPLATES_AGENTS 复制到项目级 .claude/agents/（内容==源）。"""
    proj = dev_repo / ".claude" / "agents"
    proj.mkdir(parents=True, exist_ok=True)
    for n in names:
        src = TEMPLATES_AGENTS / f"{n}.md"
        (proj / f"{n}.md").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return proj


@pytest.fixture
def fake_global_agents(tmp_path, monkeypatch):
    """隔离 fake HOME + 空全局 agents 目录（⛔ 不污染真实 ~/.claude/agents/）。"""
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    global_agents = iso_home / ".claude" / "agents"
    global_agents.mkdir(parents=True)
    return global_agents


# ═════════════════════════════════════════════════════════════════════════════
# 断言 1（核心·真红）：开发仓 STAGE_DEV + 项目级装齐全 10 ==源 + 全局无残留 → status=ok
#   反例（当前 bug）：STAGE_DEV fallthrough 老逻辑查全局缺 7 → missing（假阳性）。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_stage_project_installed_global_clean_is_ok(tmp_path, fake_global_agents):
    """开发仓正确态（项目级装齐 + 全局无残留）→ check_prompts_hook 判 ok（非误报 missing）。"""
    dev_repo = _make_dev_repo(tmp_path)
    # 前置：确认 is_self_repo + STAGE_DEV
    assert ec.is_self_repo(dev_repo) is True
    assert ec._detect_agent_stage(dev_repo) == ec.STAGE_DEV
    # 项目级装齐全 10 ==源
    _install_project_agents(dev_repo, TEN_MANAGED)
    assert ec._project_agents_installed(dev_repo, TEMPLATES_AGENTS) is True  # 前置：== repair 不动点①
    # 全局空（无残留）
    assert list(fake_global_agents.glob("*.md")) == []                      # 前置：== repair 不动点②
    # W22-S1：装真实 ship-gate（隔离 ship-gate 维度·F3-B 后 STAGE_DEV ok 需 ship-gate 也健康）
    _gate_scripts = fake_global_agents.parent / "scripts"
    _gate_scripts.mkdir(parents=True, exist_ok=True)
    (_gate_scripts / "qiyi-ship-gate.py").write_text(
        SHIP_GATE_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")

    res = ec.check_prompts_hook(dev_repo, agents_dir=fake_global_agents,
                                templates_root=TEMPLATES_AGENTS)
    assert res["status"] == "ok", (
        "开发仓 STAGE_DEV（项目级装齐全 10 ==源 + 全局无残留）应判 ok（== repair 不动点·"
        "agent 在项目级非全局）；当前 fallthrough 老逻辑查全局缺 7 误报 missing。"
        f"实际 status={res['status']!r} detail={res.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# 断言 2（真红）：开发仓 STAGE_DEV + 项目级缺件 → missing 且 detail 指向「项目级」
#   反例（当前 bug）：fallthrough detail 说「全局缺...装入」（不含「项目级」语义）。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_stage_project_missing_reports_project_level(tmp_path, fake_global_agents):
    """开发仓项目级缺件 → missing，且 detail 指向项目级（非老逻辑的「全局缺」）。"""
    dev_repo = _make_dev_repo(tmp_path)
    # 项目级只装 5 个（缺 5）→ _project_agents_installed=False
    _install_project_agents(dev_repo, list(TEN_MANAGED)[:5])
    assert ec._project_agents_installed(dev_repo, TEMPLATES_AGENTS) is False  # 前置：未装齐

    res = ec.check_prompts_hook(dev_repo, agents_dir=fake_global_agents,
                                templates_root=TEMPLATES_AGENTS)
    assert res["status"] == "missing", (
        f"项目级缺件应判 missing；实际 status={res['status']!r} detail={res.get('detail')!r}")
    assert "项目级" in (res.get("detail", "") + res.get("repair_action", "")), (
        "项目级缺件的 missing 应指向「项目级」（auto-heal 装项目级）·非老逻辑「全局缺...装入」；"
        f"实际 detail={res.get('detail')!r} repair_action={res.get('repair_action')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# 断言 3（真红）：开发仓 STAGE_DEV + 项目级装齐 + 全局有残留 → 非 ok 且 detail 指向「残留」
#   反例（当前 bug）：fallthrough 把全局残留当「部分在」、缺的当 missing·detail 说「全局缺...装入」。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_stage_global_residual_reports_cleanup(tmp_path, fake_global_agents):
    """开发仓项目级装齐但全局有残留 → 非 ok，且 detail 指向残留待清（解遮蔽）。"""
    dev_repo = _make_dev_repo(tmp_path)
    _install_project_agents(dev_repo, TEN_MANAGED)
    assert ec._project_agents_installed(dev_repo, TEMPLATES_AGENTS) is True
    # 全局放一个本 skill 管理残留（遮蔽 plugin/项目级·应报待清）
    (fake_global_agents / "qiyi-planner.md").write_text(
        "# 残留 qiyi-planner 遮蔽副本（开发仓全局不该有·应报待清）\n", encoding="utf-8")

    res = ec.check_prompts_hook(dev_repo, agents_dir=fake_global_agents,
                                templates_root=TEMPLATES_AGENTS)
    assert res["status"] != "ok", (
        f"全局有本 skill 残留应判非 ok（报待清）；实际 status={res['status']!r}")
    assert "残留" in (res.get("detail", "") + res.get("repair_action", "")), (
        "全局残留的非 ok 应指向「残留」待清（解遮蔽）·非老逻辑「全局缺...装入」；"
        f"实际 detail={res.get('detail')!r} repair_action={res.get('repair_action')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# 测试 F1（round2·真红）：开发仓 agent 源不全（botched checkout）→ check 应 broken/repairable=False
#   反例（round1 残留分叉）：not proj_installed → missing/repairable=True →「永远修不好的 missing 循环」
#   （converge 静默 skip 坏源·项目级永装不齐·下次 check 仍 missing·而 repair 侧 heal 已判 WARN→broken）。
#   镜像 heal_self_repo gate_level==WARN → broken（L1764）·消 check/repair status+repairable 分叉。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_stage_source_incomplete_reports_broken_not_repairable(tmp_path, fake_global_agents):
    """开发仓 templates/agents 源不全 → check broken/repairable=False（对齐 repair·非误导 missing/可修）。"""
    dev_repo = _make_dev_repo(tmp_path)
    # fake 源目录：MANAGED 全集少放最后一个（W27-S4 后全集 9·放 8）→ 源不全
    #   （botched checkout / 误删 templates·按 [:-1] 取子集不硬编码总数）
    fake_src = tmp_path / "fake_templates_agents"
    fake_src.mkdir()
    partial = list(TEN_MANAGED)[:-1]
    for n in partial:
        (fake_src / f"{n}.md").write_text(
            (TEMPLATES_AGENTS / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert ec._source_agents_complete(fake_src) is False  # 前置：源不全
    # 项目级装这批（== fake 源·但全 MANAGED 核实必 False·缺的那个源也缺）
    proj = dev_repo / ".claude" / "agents"
    proj.mkdir(parents=True)
    for n in partial:
        (proj / f"{n}.md").write_text(
            (fake_src / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert ec._project_agents_installed(dev_repo, fake_src) is False  # 前置：未装齐全 MANAGED

    res = ec.check_prompts_hook(dev_repo, agents_dir=fake_global_agents,
                                templates_root=fake_src)
    assert res["status"] == "broken", (
        "开发仓 agent 源不全（botched checkout）应判 broken（镜像 heal_self_repo WARN→broken）·"
        f"非误导性 missing；实际 status={res['status']!r} detail={res.get('detail')!r}")
    assert res["repairable"] is False, (
        "源不全不可自愈（需人工补 templates/agents）应 repairable=False·消「repairable=True 永远修不好循环」；"
        f"实际 repairable={res.get('repairable')!r}")
