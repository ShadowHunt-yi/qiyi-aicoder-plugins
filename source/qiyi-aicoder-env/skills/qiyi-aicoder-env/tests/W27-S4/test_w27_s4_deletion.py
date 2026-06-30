"""W27-S4 — 删除批（DR2=A·零调用=零回归面·W12 RFC 评估族整族删 + release_e2e_verify 删）。

机械绑 dev/W27/contract.yaml（W27-S4-DP1..DP4 + AC-S4-1/2/3）+ dev/W27/stories.yaml W27-S4
+ dev/W27/uat/W27-S4.md。⛔ 不解读 RFC 散文，只绑 contract/AC 可执行语义。

删除类 TDD 形态（锚纪律·contract 头注）：
  - 验收锚指**交付态存在物**（denylist 收编新增项）·⛔ 不以「sky-rfc-reviewer 文件存在」为锚
    ——交付态它已被删；
  - 被删物用 absence 断言（三副本路径不存在 / 全仓无活引用 / SKILL.md 无选项 5）。

删除范围（UAT §验收项）：
  - W12 RFC 评估族：sky-rfc-reviewer + sky-rfc-risk-checker 两 agent **三副本全删**
    （templates/agents/ 源 + plugin 根 agents/ + 项目级 .claude/agents/）
    + templates/scripts/sky-rfc-quality-check.py + SKILL.md §2.1 选项 5 删行；
  - checks/release_e2e_verify.py（bump.sh 0 引用·六次 ship 零真跑·断言已与生产相反·H2 闭环）；
  - 收编：两 agent 名 → _CONVERGE_ORPHAN_DENYLIST·脚本全文件名 → _SCRIPT_ORPHAN_DENYLIST
    （兑现 qiyi_env_check :438「将来废弃某 agent 把旧名加入本 denylist」增量维护契约）；
  - 同步：MANAGED_AGENT_NAMES 删 2 个（11→9·⛔ 不双挂 denylist）+ selftest 名单同步
    + SCRIPT_DRIFT_NAMES 除名（脚本源已删·漂移收敛对象清空·残留清理走 orphan denylist）。

保留边界（⛔ 别误删·历史记述类保留）：
  - templates/memory/feedback_rfc_traps.md（memory 不在删除清单·MEMORY_DRIFT_NAMES 继续）；
  - qiyi-planner-reviewer（W27-S2 DP13 刚补·MANAGED 第 9 个成员）；
  - qiyi-planner-reviewer.md / dev/ 历史工件里的 W12 范式 lineage 记述（历史记述·非活引用）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一断言·逐项独立 assert。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

# tests/W27-S4/ → parent.parent.parent = code-root skills/qiyi-aicoder-env/（既有惯例锚点）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
PLUGIN_ROOT = SKILL_ROOT.parent.parent          # plugin 根（agents/ 使用态加载位）
PROJECT_ROOT = PLUGIN_ROOT                       # 项目根 == plugin 根（开发仓布局）
CHECKS_DIR = SKILL_ROOT / "checks"

if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ═════════════════════════════════════════════════════════════════════════════
# AC-S4-1 — denylist 收编（交付态存在物锚·DP1/DP2/DP3/DP4）
# ═════════════════════════════════════════════════════════════════════════════

def test_rfc_family_denylist_enrolled():
    """AC-S4-1：_CONVERGE_ORPHAN_DENYLIST 含两 agent 名 + _SCRIPT_ORPHAN_DENYLIST 含脚本全文件名。

    兑现 :438 增量维护契约——废弃 agent 旧名入 denylist·auto-heal 对存量环境残留可清。
    逐项独立断言（⛔ 禁 or）。
    """
    # 断言 1（DP1）：agent denylist 含 sky-rfc-reviewer
    assert "sky-rfc-reviewer" in sec._CONVERGE_ORPHAN_DENYLIST
    # 断言 2（DP2）：agent denylist 含 sky-rfc-risk-checker
    assert "sky-rfc-risk-checker" in sec._CONVERGE_ORPHAN_DENYLIST
    # 断言 3（DP3）：script denylist 含全文件名（带 .py·不拼接）
    assert "sky-rfc-quality-check.py" in sec._SCRIPT_ORPHAN_DENYLIST
    # 断言 4（守界）：既有废弃成员仍在（增量维护·非重置名单）
    assert "sky-agent-watchdog" in sec._CONVERGE_ORPHAN_DENYLIST
    assert "sky-agent-watchdog.py" in sec._SCRIPT_ORPHAN_DENYLIST
    assert "qiyi-planner-gate.py" in sec._SCRIPT_ORPHAN_DENYLIST


def test_enrolled_agent_orphans_cleaned_by_engine(tmp_path):
    """AC-S4-1 行为验证：收编后存量环境残留被清理引擎真清（非只挂名单）。

    临时造 fake agents 目录残留两 agent → _cleanup_orphan_agents 真删 + 回执可观测；
    denylist 外（qiyi-planner-reviewer 受管 / sky-foo 别 skill）不动（逐项独立断言）。
    """
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    (agents_dir / "sky-rfc-reviewer.md").write_text("# 存量残留\n", encoding="utf-8")
    (agents_dir / "sky-rfc-risk-checker.md").write_text("# 存量残留\n", encoding="utf-8")
    (agents_dir / "qiyi-planner-reviewer.md").write_text("# 受管非废弃\n", encoding="utf-8")
    (agents_dir / "sky-foo.md").write_text("# 别 skill\n", encoding="utf-8")

    cleaned = sec._cleanup_orphan_agents(agents_dir)

    # 断言 1/2：两废弃 agent 残留被删（独立）
    assert not (agents_dir / "sky-rfc-reviewer.md").exists()
    assert not (agents_dir / "sky-rfc-risk-checker.md").exists()
    # 断言 3/4：受管 agent / 别 skill 不被误删（denylist 闭合·非泛删）
    assert (agents_dir / "qiyi-planner-reviewer.md").exists()
    assert (agents_dir / "sky-foo.md").exists()
    # 断言 5：回执含两被删路径（粒度可观测）
    cleaned_names = {Path(p).name for p in cleaned}
    assert "sky-rfc-reviewer.md" in cleaned_names
    assert "sky-rfc-risk-checker.md" in cleaned_names


def test_enrolled_script_orphan_cleaned_by_engine(tmp_path):
    """AC-S4-1 行为验证（脚本）：~/.claude/scripts/ 存量 sky-rfc-quality-check.py 被清。

    denylist 外 qiyi-version-check.py（开发仓自用）不动（逐项独立断言）。
    """
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "sky-rfc-quality-check.py").write_text("# 存量副本\n", encoding="utf-8")
    (scripts_dir / "qiyi-version-check.py").write_text("# 自用保留\n", encoding="utf-8")

    cleaned = sec._cleanup_orphan_scripts(scripts_dir)

    # 断言 1：废弃脚本残留被删
    assert not (scripts_dir / "sky-rfc-quality-check.py").exists()
    # 断言 2：denylist 外脚本保留（非泛删 sky-*.py）
    assert (scripts_dir / "qiyi-version-check.py").exists()
    # 断言 3：回执含被删路径
    assert any(Path(p).name == "sky-rfc-quality-check.py" for p in cleaned)


def test_script_removed_from_drift_names():
    """DP3 配套：SCRIPT_DRIFT_NAMES 不再含 sky-rfc-quality-check.py（源已删·收敛对象除名）。

    残留处置走 _SCRIPT_ORPHAN_DENYLIST（清）·非 SCRIPT_DRIFT_NAMES（收敛==源）——
    二者语义相反·同名双挂 = 又清又装矛盾。memory 名单不受影响（feedback_rfc_traps.md 保留）。
    """
    # 断言 1：脚本漂移收敛名单已除名（源已删·无源可收敛）
    assert "sky-rfc-quality-check.py" not in sec.SCRIPT_DRIFT_NAMES
    # 断言 2：与 orphan denylist 无双挂矛盾（清 vs 收敛装回 互斥）
    for fname in sec.SCRIPT_DRIFT_NAMES:
        assert fname not in sec._SCRIPT_ORPHAN_DENYLIST
    # 断言 3：memory 漂移名单不受波及（feedback_rfc_traps.md 不在删除清单）
    assert "feedback_rfc_traps.md" in sec.MEMORY_DRIFT_NAMES


# ═════════════════════════════════════════════════════════════════════════════
# AC-S4-2 — 整族删（被删物 absence·三副本 + 脚本 + release_e2e_verify）
# ═════════════════════════════════════════════════════════════════════════════

def test_rfc_family_artifacts_deleted():
    """AC-S4-2：四文件均不存在 + 两 agent 三副本全删（逐项独立断言·⛔ 禁 or）。"""
    # 断言 1-2：templates/agents/ 源副本删
    assert not (SKILL_ROOT / "templates" / "agents" / "sky-rfc-reviewer.md").exists()
    assert not (SKILL_ROOT / "templates" / "agents" / "sky-rfc-risk-checker.md").exists()
    # 断言 3-4：plugin 根 agents/ 使用态副本删（三副本之二）
    assert not (PLUGIN_ROOT / "agents" / "sky-rfc-reviewer.md").exists()
    assert not (PLUGIN_ROOT / "agents" / "sky-rfc-risk-checker.md").exists()
    # 断言 5-6：项目级 .claude/agents/ 副本删（三副本之三）
    assert not (PROJECT_ROOT / ".claude" / "agents" / "sky-rfc-reviewer.md").exists()
    assert not (PROJECT_ROOT / ".claude" / "agents" / "sky-rfc-risk-checker.md").exists()
    # 断言 7：A 层脚本删
    assert not (SKILL_ROOT / "templates" / "scripts" / "sky-rfc-quality-check.py").exists()
    # 断言 8：release_e2e_verify.py 删（H2 闭环）
    assert not (CHECKS_DIR / "release_e2e_verify.py").exists()


def test_memory_template_retained():
    """守界：templates/memory/feedback_rfc_traps.md **保留**（不在删除清单·MEMORY_DRIFT 继续管）。"""
    assert (SKILL_ROOT / "templates" / "memory" / "feedback_rfc_traps.md").is_file()


# ═════════════════════════════════════════════════════════════════════════════
# AC-S4-3 — 名单/selftest/SKILL.md 同步（删除态一致·无死引用）
# ═════════════════════════════════════════════════════════════════════════════

def test_managed_selftest_skillmd_synced_after_removal():
    """AC-S4-3：MANAGED 名单 / selftest / SKILL.md 对删除态同步（逐项独立断言·⛔ 禁 or）。"""
    managed = set(sec.MANAGED_AGENT_NAMES)
    # 断言 1-2：MANAGED 无两被删 agent（删除态）
    assert "sky-rfc-reviewer" not in managed
    assert "sky-rfc-risk-checker" not in managed
    # 断言 3：与 denylist 无双挂矛盾（受管=保护 vs denylist=清除 互斥）
    assert managed.isdisjoint(sec._CONVERGE_ORPHAN_DENYLIST)
    # 断言 4-5：第 8/9 个成员仍在（orchestrator + W27-S2 刚补的 planner-reviewer·别误删）
    assert "qiyi-orchestrator" in managed
    assert "qiyi-planner-reviewer" in managed
    # 断言 6：名单 = 7 核心 + 2（共 9·无重复）
    assert set(sec.AGENT_NAMES) <= managed
    assert len(sec.MANAGED_AGENT_NAMES) == len(managed)  # 无重复
    assert len(managed) == 9

    # selftest 同步（删除态·无 sky-rfc-* 死引用）
    selftest_path = SKILL_ROOT / "selftest.py"
    st_src = selftest_path.read_text(encoding="utf-8")
    # 断言 7-8：selftest 源内无两 agent 名死引用（名单/注释全清）
    assert "sky-rfc-reviewer" not in st_src
    assert "sky-rfc-risk-checker" not in st_src
    st = _load_module(selftest_path, "_w27s4_selftest")
    # 断言 9：selftest agent 全集名单 == 生产 MANAGED（同源镜像·删除态一致）
    assert set(st.AGENTS_MANAGED) == managed
    # 断言 10：selftest agent 全集校验真跑 pass（templates/agents/ 9 个齐 + frontmatter 合法）
    result = st.c_seven_agents()
    assert result["pass"] is True, f"selftest agent 全集校验应 pass·实际 {result['detail']}"
    assert "checked=9" in result["detail"]

    # SKILL.md §2.1 选项 5 删行（手册最终状态·D4 纪律：无过渡叙事·无死引用）
    skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
    # 断言 11：菜单无「跑 RFC 评估」行
    assert "跑 RFC 评估" not in skill_md
    # 断言 12-14：SKILL.md 无三件被删物任何引用（用户手册只描述最终状态）
    assert "sky-rfc-quality-check" not in skill_md
    assert "sky-rfc-reviewer" not in skill_md
    assert "sky-rfc-risk-checker" not in skill_md


def test_no_live_references_in_product_code():
    """全仓活引用清理（编排引用删/改·历史记述保留·contract S4-DP3「清光在用字样」）。

    范围 = 产品面活引用位（⛔ 不扫 dev/ 历史工件 + qiyi-planner-reviewer lineage 记述——
    历史记述类按任务判定保留）。逐项独立断言。
    """
    env_src = (CHECKS_DIR / "qiyi_env_check.py").read_text(encoding="utf-8")
    # 断言 1-3：W12 repair 函数整删（活引用·指向已删模板）
    assert "def repair_rfc_reviewer(" not in env_src
    assert "def repair_rfc_risk_checker(" not in env_src
    assert "def repair_rfc_quality_check(" not in env_src
    # 断言 4-6：W12 模板路径常量删（指向已删文件）
    assert "RFC_REVIEWER_TEMPLATE" not in env_src
    assert "RFC_RISK_CHECKER_TEMPLATE" not in env_src
    assert "RFC_QUALITY_CHECK_TEMPLATE" not in env_src
    # 断言 7（DP3 点名）：「在用 sky-rfc-quality-check.py」定性字样全反转（:451/:637/:781 等）
    assert "在用 sky-rfc-quality-check.py" not in env_src
    assert "sky-rfc-quality-check.py 在用" not in env_src

    # 断言 8：orchestrator 提示词三副本无 W12 评估 dispatch 段（活编排引用删）
    for copy_path in (
        SKILL_ROOT / "templates" / "agents" / "qiyi-orchestrator.md",
        PLUGIN_ROOT / "agents" / "qiyi-orchestrator.md",
        PROJECT_ROOT / ".claude" / "agents" / "qiyi-orchestrator.md",
    ):
        orch = copy_path.read_text(encoding="utf-8")
        assert "W12 半自动 RFC 评估触发链路" not in orch, f"{copy_path} 仍含 W12 dispatch 段"
        assert "sky-rfc-quality-check.py" not in orch, f"{copy_path} 仍含已删脚本调用"
        assert "sky-rfc-risk-checker" not in orch, f"{copy_path} 仍含已删 B 层 agent 引用"

    # 断言 9：marketplace_publish_gate 不再委托已删 release_e2e_verify（活依赖改自含）
    gate_src = (CHECKS_DIR / "marketplace_publish_gate.py").read_text(encoding="utf-8")
    assert "release_e2e_verify" not in gate_src


def test_orchestrator_three_copies_byte_identical():
    """agent 三副本同步纪律：删段后 qiyi-orchestrator.md 三处字节级一致（改源必同步两副本）。"""
    tmpl = (SKILL_ROOT / "templates" / "agents" / "qiyi-orchestrator.md").read_bytes()
    plugin = (PLUGIN_ROOT / "agents" / "qiyi-orchestrator.md").read_bytes()
    proj = (PROJECT_ROOT / ".claude" / "agents" / "qiyi-orchestrator.md").read_bytes()
    # 断言 1：plugin 根副本 == templates 源
    assert plugin == tmpl
    # 断言 2：项目级副本 == templates 源
    assert proj == tmpl
