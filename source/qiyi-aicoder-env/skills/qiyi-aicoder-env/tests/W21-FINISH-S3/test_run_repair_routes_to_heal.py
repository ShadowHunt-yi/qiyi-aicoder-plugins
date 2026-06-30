"""W21-FINISH-S3 — run_repair 主路径接线 heal_*（W21 从 dormant 变 live·按 Sky 方案 D）。

收尾接线 Step 3（顶层接线·改主路径·最高风险）：run_repair 顶层 is_self_repo 分流到
heal_self_repo / heal_business_project，让 W21 的 heal_* 基线收敛真接进主路径。

Sky 方案 D（核心·消 W19/W20 vs heal_business 冲突）= agent 正确业务逻辑「先装基线 → 装成功后清冗余」：
  - 开发仓(is_self_repo=True)：heal_self_repo converge_agents_to_project + _clean_global_bare_agents；
  - 业务项目(is_self_repo=False)：heal_business agent 改「先装(repair_prompts_hook 四态壳:
    Step1 装全局/Step2 删全局残留·保 W19/W20) + 清项目级遮蔽」。
  四态壳天然满足：plugin_root=None→STAGE_USAGE_STEP1→Step1 copy(装/覆盖·W19)；
  真 plugin 原生→STAGE_NATIVE_STEP2→删全局残留(W20)。

本文件验「接线对不对」（端到端契约 + 适配层 4 硬约束）：
  - run_repair(业务·plugin_root=None) → heal_business 触发·agent 先装·scripts/pack/身份/规则收敛；
  - 适配层 _adapt_heal_result 把 heal_* 嵌套 dict → by_item 5 键（每键最多一项·status 取最差·
    global_identity 带 registered·§3/规则归并 CLAUDE.md·多维度映射可观测）；
  - 固定步骤保留（register_global_identity / ship-gate / dev_skeleton）。

铁律：
- ⛔ `assert X or Y` 二选一禁用；多判据独立 assert（W15 D1-F）。✅ `assert x in {...}` 合法。
- ✅ iso_home 三重隔离（monkeypatch HOME + setattr sec.Path.home + delenv SKY_AGENTS_TARGET）·
   ⛔ 绝不碰真实 ~/.claude/agents、~/.claude/qiyi-aicoder-env（本会话刚发生写真实全局事故）。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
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
    run_repair,
)

TEMPLATES_AGENTS = CHECKS_DIR.parent / "templates" / "agents"


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """三重隔离 HOME → tmp_path/home·绝不碰真实 ~/.claude。"""
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    # 非交互（身份登记软跳过·不阻塞）——除非测试显式设 SKY_USER_*
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")
    return home


def _make_business_project(tmp_path: Path) -> Path:
    """造 is_self_repo=False 的业务项目根（无明牌·名非 qiyi-aicoder-env）。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    return biz


def _seed_global_agents(home: Path, bodies: dict) -> Path:
    g = home / ".claude" / "agents"
    g.mkdir(parents=True, exist_ok=True)
    for n, body in bodies.items():
        (g / f"{n}.md").write_text(body, encoding="utf-8")
    return g


# ===========================================================================
# 适配层 _adapt_heal_result — 4 硬约束（heal_* 嵌套 dict → by_item 5 键）
# ===========================================================================

def test_s3_adapt_heal_result_one_item_per_key(iso_home, tmp_path):
    """硬约束 1+3：适配层每 item 键**最多一项**（agent 多回执合并单 prompts_hook·
    §3/规则归并单 CLAUDE.md）。防 W19-S1 len(prompts_hook)==1 RED。

    构造一个 heal_business 风格嵌套 dict（多个 agent/规则维度），过适配层后 by_item 每键唯一。
    """
    # 最小 heal 风格回执（含多 agent 维度 + §3 + 通用规则 + pack + scripts/memory）
    heal = {
        "is_self_repo": False,
        "not_business": False,
        "source_root": "x",
        "treatment": {"drift_converged": [], "script_drift_converged": ["s1"],
                      "memory_drift_converged": [], "orphan_deleted": [],
                      "redundant_removed": [], "cache_cleaned": [], "worktrees_cleaned": []},
        "treatment_business": {"project_agents_deleted": ["/p/qiyi-planner.md"],
                               "global_agents_deleted": [],
                               "agent_treatment_skipped": False},
        "agent_hook": {"item": "prompts_hook", "status": "ok", "detail": "d",
                         "fix": "", "repairable": True, "stage": "usage_step1",
                         "deleted": [], "cleaned": ["/g/sky-agent-watchdog.md"],
                         "repaired": "/g/qiyi-generator.md"},
        "pack": {"item": "pack", "status": "ok", "detail": "sp", "fix": "",
                    "repairable": True, "repaired": []},
        "user_yaml_cleaned": {"cleaned": []},
        "global_yaml_ensured": {"installed": False, "failsafe": False},
        "common_rules_converged": {"item": "claude_md", "status": "ok", "repaired": [],
                                   "skipped": [], "failsafe": False},
        "claude_md_converged": {"item": "claude_md", "status": "ok", "repaired": "",
                                "failsafe": False},
        "changed": True,
    }
    by_item = sec._adapt_heal_result(
        heal,
        register_result={"item": "global_identity", "status": "ok",
                         "detail": "", "fix": "", "repairable": True, "registered": False},
        ship_gate_result={"item": "prompts_hook", "status": "ok", "repaired": None},
        dev_skeleton_result={"item": "dev_skeleton", "status": "ok", "detail": "",
                             "fix": "", "repairable": True},
        claude_md_result={"item": "CLAUDE.md", "status": "ok", "detail": "",
                          "fix": "", "repairable": True},
    )
    # 1) 每个键唯一（by_item 是 dict·键唯一天然·但须含 5 主键且无重复 item 丢失）
    for key in ("CLAUDE.md", "prompts_hook", "pack", "dev_skeleton", "global_identity"):
        assert key in by_item
    # 2) prompts_hook 只有一项（多 agent 回执合并·非平铺多条）
    assert by_item["prompts_hook"]["item"] == "prompts_hook"
    # 3) CLAUDE.md 只有一项（§3 + 通用规则归并单项）
    assert by_item["CLAUDE.md"]["item"] == "CLAUDE.md"


def test_s3_adapt_heal_result_prompts_hook_status_worst(iso_home, tmp_path):
    """硬约束 1：agent 多回执合并·status 取**最差**（broken > missing > ok）。

    prompts_hook 回执 broken + ship-gate ok → 合并后 prompts_hook status=broken（最差胜出）。
    """
    heal = {
        "is_self_repo": False, "not_business": False, "source_root": "x",
        "treatment": {"drift_converged": [], "script_drift_converged": [],
                      "memory_drift_converged": [], "orphan_deleted": [],
                      "redundant_removed": [], "cache_cleaned": [], "worktrees_cleaned": []},
        "treatment_business": {"project_agents_deleted": [], "global_agents_deleted": [],
                               "agent_treatment_skipped": False},
        "agent_hook": {"item": "prompts_hook", "status": "broken", "detail": "bad",
                         "fix": "", "repairable": False, "stage": "uncertain",
                         "deleted": [], "cleaned": [], "repaired": None},
        "pack": {"item": "pack", "status": "ok", "detail": "", "fix": "",
                    "repairable": True, "repaired": []},
        "user_yaml_cleaned": {"cleaned": []},
        "global_yaml_ensured": {"installed": False, "failsafe": False},
        "common_rules_converged": {"item": "claude_md", "status": "ok", "repaired": [],
                                   "skipped": [], "failsafe": False},
        "claude_md_converged": {"item": "claude_md", "status": "ok", "repaired": "",
                                "failsafe": False},
        "changed": False,
    }
    by_item = sec._adapt_heal_result(
        heal,
        register_result={"item": "global_identity", "status": "ok", "registered": False,
                         "detail": "", "fix": "", "repairable": True},
        ship_gate_result={"item": "prompts_hook", "status": "ok", "repaired": None},
        dev_skeleton_result={"item": "dev_skeleton", "status": "ok", "detail": "",
                             "fix": "", "repairable": True},
        claude_md_result={"item": "CLAUDE.md", "status": "ok", "detail": "",
                          "fix": "", "repairable": True},
    )
    # broken 最差胜出（合并 prompts_hook 维度·broken > missing > ok）
    assert by_item["prompts_hook"]["status"] == "broken"


def test_s3_adapt_heal_result_global_identity_carries_registered(iso_home, tmp_path):
    """硬约束 2：global_identity 带 register 的 `registered`（heal 身份回执并子字段·别平铺覆盖）。

    register_result registered=True 必须保留到 by_item['global_identity']（test_user_identity_global
    依赖此·run_repair_registers_global_not_project）。
    """
    heal = {
        "is_self_repo": False, "not_business": False, "source_root": "x",
        "treatment": {"drift_converged": [], "script_drift_converged": [],
                      "memory_drift_converged": [], "orphan_deleted": [],
                      "redundant_removed": [], "cache_cleaned": [], "worktrees_cleaned": []},
        "treatment_business": {"project_agents_deleted": [], "global_agents_deleted": [],
                               "agent_treatment_skipped": False},
        "agent_hook": {"item": "prompts_hook", "status": "ok", "detail": "", "fix": "",
                         "repairable": True, "stage": "usage_step1", "deleted": [],
                         "cleaned": [], "repaired": None},
        "pack": {"item": "pack", "status": "ok", "detail": "", "fix": "",
                    "repairable": True, "repaired": []},
        "user_yaml_cleaned": {"cleaned": []},
        "global_yaml_ensured": {"installed": True, "failsafe": False},
        "common_rules_converged": {"item": "claude_md", "status": "ok", "repaired": [],
                                   "skipped": [], "failsafe": False},
        "claude_md_converged": {"item": "claude_md", "status": "ok", "repaired": "",
                                "failsafe": False},
        "changed": True,
    }
    by_item = sec._adapt_heal_result(
        heal,
        register_result={"item": "global_identity", "status": "ok", "registered": True,
                         "detail": "reg", "fix": "", "repairable": True},
        ship_gate_result={"item": "prompts_hook", "status": "ok", "repaired": None},
        dev_skeleton_result={"item": "dev_skeleton", "status": "ok", "detail": "",
                             "fix": "", "repairable": True},
        claude_md_result={"item": "CLAUDE.md", "status": "ok", "detail": "",
                          "fix": "", "repairable": True},
    )
    # registered 子字段保留（别被 heal 身份回执 _ensure_global_yaml/_clean_user_yaml 平铺覆盖丢掉）
    assert by_item["global_identity"]["registered"] is True


def test_s3_adapt_heal_result_multidim_observable(iso_home, tmp_path):
    """硬约束 4：多维度（scripts/memory/worktree/cache/冗余）映射进 5 键 detail/子字段（可观测）。

    heal treatment 的 scripts/memory 收敛清单非空 → 适配后某项 detail/子字段能看到（非黑洞丢弃）。
    """
    heal = {
        "is_self_repo": False, "not_business": False, "source_root": "x",
        "treatment": {"drift_converged": [], "script_drift_converged": ["/g/s.py"],
                      "memory_drift_converged": ["/g/m.md"], "orphan_deleted": [],
                      "redundant_removed": [], "cache_cleaned": [], "worktrees_cleaned": []},
        "treatment_business": {"project_agents_deleted": [], "global_agents_deleted": [],
                               "agent_treatment_skipped": False},
        "agent_hook": {"item": "prompts_hook", "status": "ok", "detail": "", "fix": "",
                         "repairable": True, "stage": "usage_step1", "deleted": [],
                         "cleaned": [], "repaired": None},
        "pack": {"item": "pack", "status": "ok", "detail": "", "fix": "",
                    "repairable": True, "repaired": []},
        "user_yaml_cleaned": {"cleaned": []},
        "global_yaml_ensured": {"installed": False, "failsafe": False},
        "common_rules_converged": {"item": "claude_md", "status": "ok", "repaired": [],
                                   "skipped": [], "failsafe": False},
        "claude_md_converged": {"item": "claude_md", "status": "ok", "repaired": "",
                                "failsafe": False},
        "changed": True,
    }
    by_item = sec._adapt_heal_result(
        heal,
        register_result={"item": "global_identity", "status": "ok", "registered": False,
                         "detail": "", "fix": "", "repairable": True},
        ship_gate_result={"item": "prompts_hook", "status": "ok", "repaired": None},
        dev_skeleton_result={"item": "dev_skeleton", "status": "ok", "detail": "",
                             "fix": "", "repairable": True},
        claude_md_result={"item": "CLAUDE.md", "status": "ok", "detail": "",
                          "fix": "", "repairable": True},
    )
    # scripts/memory 收敛动作映射进某项的 heal_detail 子字段（可观测·非黑洞）
    # 约定：适配层在 prompts_hook 项挂 heal_treatment 子字段（多维度处置可观测）
    ph = by_item["prompts_hook"]
    assert "heal_treatment" in ph
    assert ph["heal_treatment"]["script_drift_converged"] == ["/g/s.py"]
    assert ph["heal_treatment"]["memory_drift_converged"] == ["/g/m.md"]


# ===========================================================================
# 端到端 — run_repair(业务·plugin_root=None) → heal_business 触发（W21 live）
# ===========================================================================

def test_s3_run_repair_business_routes_to_heal_business(iso_home, tmp_path):
    """run_repair(业务·plugin_root=None) 顶层分流到 heal_business（W21 live·非 dormant）。

    证据：run_repair 返回 results 含 prompts_hook + pack + dev_skeleton + global_identity 项
    （主路径产物·heal_business 接管非 agent 基线 + 四态壳 agent + 固定步骤）。
    """
    biz = _make_business_project(tmp_path)
    # 全局装真实 agent 基线（使用态 == 源·四态壳 Step1 no-op）
    _seed_global_agents(iso_home, {n: (TEMPLATES_AGENTS / f"{n}.md").read_text(encoding="utf-8")
                                   for n in AGENT_NAMES})

    results = run_repair(biz)  # plugin_root 默认 None → 业务分支

    items = {r["item"] for r in results}
    # 主路径 5 维产物在位（heal_business 接管 + 固定步骤·非空转）
    assert "CLAUDE.md" in items
    assert "prompts_hook" in items
    assert "pack" in items
    assert "dev_skeleton" in items
    assert "global_identity" in items
    # prompts_hook 只有一项（适配层硬约束 1·防多条）
    ph_items = [r for r in results if r["item"] == "prompts_hook"]
    assert len(ph_items) == 1


def test_s3_run_repair_business_agent_install_first_then_clean_project_shadow(iso_home, tmp_path):
    """Sky 方案 D 业务侧「先装 → 清项目级遮蔽」（plugin_root=None·端到端）。

    - 全局 agent：四态壳 Step1 装/覆盖（先装·不删全局·W19 就地收敛）；
    - 项目级 .claude/agents/ sky-* 遮蔽残留：清掉（业务项目不该有·先装兜底后清项目级）。
    """
    biz = _make_business_project(tmp_path)
    # 全局篡改 qiyi-generator（漂移）→ 四态壳 Step1 应覆盖回源（先装/收敛）
    bodies = {n: (TEMPLATES_AGENTS / f"{n}.md").read_text(encoding="utf-8") for n in AGENT_NAMES}
    glob = _seed_global_agents(iso_home, bodies)
    (glob / "qiyi-generator.md").write_text(
        bodies["qiyi-generator"] + "\nS3 STALE\n", encoding="utf-8")
    # 项目级遮蔽残留（业务项目不该有 sky-*·应清）
    proj_agents = biz / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in AGENT_NAMES:
        (proj_agents / f"{n}.md").write_text("PROJ-SHADOW\n", encoding="utf-8")
    # 别 skill 项目级 agent（非 MANAGED·绝不该被清）
    (proj_agents / "sky-foo.md").write_text("OTHER\n", encoding="utf-8")

    run_repair(biz)

    import hashlib
    def _sha(p):
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    # 1) 全局 qiyi-generator 收敛回源（先装·就地收敛·W19·非删）
    assert _sha(glob / "qiyi-generator.md") == _sha(TEMPLATES_AGENTS / "qiyi-generator.md")
    # 2) 全局 agent 仍在位（先装非删·零删除全局）—— 逐项独立断言
    for n in AGENT_NAMES:
        assert (glob / f"{n}.md").exists()
    # 3) 项目级 MANAGED 遮蔽残留被清（清项目级遮蔽·逐项独立断言）
    for n in AGENT_NAMES:
        assert not (proj_agents / f"{n}.md").exists()
    # 4) 别 skill sky-foo 保留（非泛删·MANAGED 名单外·共享命名空间保护）
    assert (proj_agents / "sky-foo.md").exists()


def test_s3_run_repair_business_memory_drift_converged(iso_home, tmp_path):
    """非 agent 基线收敛接管：run_repair(业务) 触发 memory **漂移**收敛（heal_business four_treatments·W21 live）。

    用 memory 漂移作干净判别——repair_rfc_traps_memory 只「缺则装」**不覆盖漂移**；
    heal_business four_treatments 走 SHA-256 收敛（漂移→覆盖回源）。故落位 memory 篡改（存在但 != 源）
    只有 heal_business 接管才会收敛回源——证 W21 非 agent 基线 live（非 dormant·非 rfc 旧步骤覆盖）。
    """
    biz = _make_business_project(tmp_path)
    _seed_global_agents(iso_home, {n: (TEMPLATES_AGENTS / f"{n}.md").read_text(encoding="utf-8")
                                   for n in AGENT_NAMES})
    # 全局 memory 篡改（源 = plugin templates/memory/feedback_rfc_traps.md·heal 默认 converge_source_root()/memory）
    src_memory = CHECKS_DIR.parent / "templates" / "memory" / "feedback_rfc_traps.md"
    assert src_memory.is_file(), "templates/memory/feedback_rfc_traps.md 应在"
    memory_glob_target = sec._rfc_traps_memory_target()
    memory_glob_target.parent.mkdir(parents=True, exist_ok=True)
    # 篡改：存在但 != 源（漂移·repair_rfc_traps_memory「缺则装」不会覆盖它）
    memory_glob_target.write_text(
        src_memory.read_text(encoding="utf-8") + "\n# S3 MEMORY DRIFT\n", encoding="utf-8")

    import hashlib
    def _sha(p):
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    # 前置：篡改后 != 源（确证漂移·非缺件）
    assert _sha(memory_glob_target) != _sha(src_memory)

    run_repair(biz)

    # memory 漂移收敛回 plugin 源（heal_business four_treatments 接管·W21 live·非 rfc 旧步骤）
    assert _sha(memory_glob_target) == _sha(src_memory)
    converged = memory_glob_target.read_text(encoding="utf-8")
    assert "S3 MEMORY DRIFT" not in converged


# ===========================================================================
# 端到端 — run_repair(开发仓·is_self_repo=True) → heal_self_repo 触发
# ===========================================================================

def test_s3_run_repair_self_repo_routes_to_heal_self(iso_home, tmp_path, monkeypatch):
    """run_repair(开发仓) 顶层分流到 heal_self_repo（开发仓 agent converge+clean·W21 live）。

    造 is_self_repo=True 开发仓（明牌哨兵）+ 仓内 templates/agents 源 → run_repair 应:
      - 项目级 .claude/agents/ 同步源（converge_agents_to_project·开发仓 CC 项目级优先）；
      - 不删开发仓自己（§3 豁免 / pack 豁免）。
    """
    # 造开发仓（明牌三判据满足·仓内 templates/agents 全 10 源）
    dev = tmp_path / "qiyi-aicoder-env"
    (dev / "templates" / "agents").mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (dev / "templates" / "agents" / f"{n}.md").write_text(f"# {n} dev src\n", encoding="utf-8")
    (dev / "templates" / "pack").mkdir(parents=True)
    for fn in ("scenario-routing.md", "skill-map.md", "feishu-sync.md"):
        (dev / "templates" / "pack" / fn).write_text(f"# {fn}\n", encoding="utf-8")
    (dev / "DEV-REPO-MARKER.md").write_text(
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8")
    assert sec.is_self_repo(dev) is True

    # 注入开发仓源（heal_self_repo src_agents / common rules 等走仓内 templates·隔离）
    # run_repair 顶层应据 is_self_repo 自动定位仓内源（converge_source_root 相对 SKILL_ROOT）。
    # 这里只验路由 + 项目级同步发生（不验源内容细节·细节归 leaf 测试）。
    results = run_repair(dev)

    items = {r["item"] for r in results}
    # 主路径产物在位（heal_self_repo 接管 + 固定步骤）
    assert "prompts_hook" in items
    assert "pack" in items
    assert "dev_skeleton" in items
    # pack 项开发仓豁免（不装 .sky/pack/·self-repo exempt 语义·非 ok 装入）
    sp = [r for r in results if r["item"] == "pack"][0]
    assert sp["status"] == sec.SELF_REPO_EXEMPT_MSG
    # 开发仓不装 .sky/pack/（豁免·防自指污染）
    assert not (dev / ".sky" / "pack").exists()


# ===========================================================================
# 防空转 — heal_* 默认 tpl/源路径解析正确（dormant→live 暴露的默认路径缺陷·[[major-migration-callsite-sweep]]）
# ===========================================================================

def test_s3_ensure_global_yaml_default_tpl_path_resolves_to_real_template(iso_home, tmp_path):
    """防空转：_ensure_global_yaml_single_point 默认 tpl 源路径必须指向真实 templates/global.tmpl.yaml。

    Step3 让 heal_* 接进主路径后·默认 tpl 路径若错（off-by-dir）→ 缺则装永远 fail-safe（installed=False）
    → 身份单点在生产**空转**（dormant→live 假活）。本测试钉死默认 tpl 路径解析到真实模板（存在且可读）。
    mutation：默认 tpl 路径错指（如 .parent 多退一层）→ tpl 不存在 → installed=False·本测试红。
    """
    # 默认 tpl 路径（不注入 tpl_src）→ 必须解析到真实存在的 templates/global.tmpl.yaml
    real_tpl = sec.converge_source_root() / "global.tmpl.yaml"
    assert real_tpl.is_file(), "templates/global.tmpl.yaml 应在（身份单点 tpl 源）"
    # 全局 global.yaml 缺 → 默认 tpl 装一份（installed=True·非 fail-safe 空转）
    gy = iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    assert not gy.exists()
    r = sec._ensure_global_yaml_single_point(global_yaml=gy)  # tpl_src=None → 默认路径
    # 1) 缺则装真发生（installed=True·非 fail-safe·默认 tpl 路径正确解析）
    assert r["installed"] is True
    assert r.get("failsafe") is False
    # 2) global.yaml 真落盘（身份单点·内容 == 真实 tpl）
    assert gy.is_file()
    assert gy.read_text(encoding="utf-8") == real_tpl.read_text(encoding="utf-8")


def test_s3_run_repair_business_installs_global_yaml_single_point(iso_home, tmp_path):
    """端到端防空转：run_repair(业务) 缺全局 global.yaml → heal 身份单点真装（默认路径·非空转）。

    全机无 global.yaml → run_repair 业务路径 heal_business 的 _ensure_global_yaml_single_point
    默认 tpl 装一份（身份单点 live·非 dormant·验收 1「身份/规则」）。
    """
    biz = _make_business_project(tmp_path)
    _seed_global_agents(iso_home, {n: (TEMPLATES_AGENTS / f"{n}.md").read_text(encoding="utf-8")
                                   for n in AGENT_NAMES})
    gy = iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    assert not gy.exists()

    run_repair(biz)

    # 全局 global.yaml 身份单点真装（heal 接管·默认 tpl 路径正确·非 fail-safe 空转）
    assert gy.is_file()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
