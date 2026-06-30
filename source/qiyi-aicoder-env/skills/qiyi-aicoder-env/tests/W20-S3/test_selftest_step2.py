"""W20-S3 AC3+AC4+AC5 — selftest.py Step2 适配（c_stage_judgement 真删除验证 +
双位置指纹 + c_auto_heal_closure Step2-aware）。

机械绑 dev/contract.yaml acceptance（W20-S3-AC3 / W20-S3-AC4 / W20-S3-AC5）+ dev/uat/W20-S3.md test_id。
⛔ 不解读 RFC 散文，只绑 contract/AC 的可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2（S2 故障驱动治根 · qiyi-aicoder-env 自身开发）
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh
  §5 影响面（selftest「agent 模板位置/指纹校验同步·Step2 后读 plugin 根 agents/ + 保留 templates/agents/ 指纹」）+
  §7 测试计划（阶段判定 mock plugin 有/无原生 agents/ → 断言走对分支·有原生时残留删除分支被验）+
  §4.3/§4.6.1（双位置·决策 #11 templates 留作指纹基线）。

被测：selftest.py（扩展非重写 · ⛔ 严禁同名 stub 覆盖既有 c_seven_agents / c_auto_heal_closure /
  c_stage_judgement / c_three_drift_types_converge）。

W20-S3 真差量（contract W20-S3-D3/D4/D5）：
  - c_stage_judgement（D3）：W19-S2「删除动作明确留 Step2 不实现」→ Step2 转真删除验证（mock plugin
    有原生 + 残留 → 验残留被删 + plugin 根 agents/ 在位）。复用生产 _delete_residual_managed_agents（不重造）。
  - 双位置指纹（D4）：plugin 根 source/qiyi-aicoder-env/agents/ + 保留 templates/agents/ 双位置 SHA-256 一致
    （10 个各独立 assert）。
  - c_auto_heal_closure（D5·triage round3）：现状 ok_agents = all((agents_target/f"{n}.md").exists())
    是 Step1 闭环语义；round2 后 main 走 Step2（plugin 有原生→不 cp→删残留）→ ok_agents 落空 →
    selftest all_pass=False。改 Step2-aware：plugin 有原生时闭环验「agents_target 空 + plugin 原生在位」=pass；
    Step1（plugin 无原生）仍验 copy 闭环（向后兼容）。

mock 边界镜像 contract.api_schemas 全字段（禁省·反模式 4）：
  release_e2e_stage_assert_step2：
    - carrier：checks/release_e2e_verify.py（本文件不涉·归 test_release_verify_step2.py AC1/AC2）
    - stage_native_step2_assert：plugin 含原生 agents/ → 正确状态 = ~/.claude/agents/sky-*.md 不存在
    - stage_usage_step1_assert：plugin 无原生 agents/ → 正确状态 = ~/.claude/agents/sky-*.md 存在且 == 源
    - dual_location_fingerprint：selftest 校验 plugin 根 source/qiyi-aicoder-env/agents/ + 保留 templates/agents/
      双位置指纹（§4.3/§4.6.1 · 决策 #11 templates 留作指纹基线）★ 本文件 AC4 核心
  qiyi_env_check_cli.stage_split_step2：
    - dev_mode：is_self_repo=True → 全面豁免收敛（保护 templates 源·走 dogfood）·不进 Step2 删残留
    - usage_step1_copy_mode：is_self_repo=False + plugin 无原生 → Step1 copy（正确状态=存在且==源·保留现状）
    - usage_step2_native：is_self_repo=False + plugin 有原生 → Step2 治根（正确状态=不存在·残留→删除解遮蔽）
  qiyi_env_check_cli.residual_delete_whitelist：
    - basis：本 skill 受管 agent 绝对名单 = AGENT_NAMES(7) + orchestrator + planner-reviewer（W27-S4 删 2 rfc 后 9）
    - forbidden：⛔ 禁泛删 sky-*（~/.claude/agents/ 共享目录·泛删误伤别 skill / 用户自建 sky-foo）
    - spared：未知 sky-* / 别 skill sky- agent / 用户自建 → 一律保留不删
  qiyi_env_check_cli.fail_closed：
    - rule：plugin 路径解析失败 / 阶段判定不确定 → 只报告不删除任何 ~/.claude/agents/ 文件（保护 > 修漂移）

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据一律拆独立 `assert X` + `assert Y` 全断言。

约束串：stdlib-only（hashlib），tmp_path 隔离 fake HOME + fake plugin（不污染 host·
  ⛔ 禁动真实 ~/.claude/agents/）/ 跨平台 Path API 不写 "/" 字符串拼接 / 跨设备 LF+UTF-8。

【关键 · round3 c_auto_heal_closure 真集成依赖】
  AC5 测真 c_auto_heal_closure（subprocess 真跑生产 qiyi_env_check.py --mode auto-heal）。
  生产 main 传真实 plugin 根 SKILL_ROOT.parent.parent；W20-S1 已迁入 10 agent →
  真实 plugin 根 agents/ 含原生 → main 主路径走 STAGE_NATIVE_STEP2（不 cp·删残留）。
  c_auto_heal_closure 须 Step2-aware：plugin 有原生 → 验「agents_target 空 + plugin 原生在位」=pass。
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W20-S3/ → parent.parent.parent = SKILL_ROOT（= code-root skills/qiyi-aicoder-env/·同既有惯例）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
SELFTEST_PY = SKILL_ROOT / "selftest.py"
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"

# PLUGIN_ROOT = code-root 上一级 = source/qiyi-aicoder-env/（§4.6.1 ★·plugin 根·W20-S1 迁入位）。
#   与 tests/W20-S1 同锚点：SKILL_ROOT = source/qiyi-aicoder-env/skills/qiyi-aicoder-env → 上两级 = plugin 根。
PLUGIN_ROOT = SKILL_ROOT.parent.parent
PLUGIN_AGENTS = PLUGIN_ROOT / "agents"

_spec_st = importlib.util.spec_from_file_location("selftest_w20s3", SELFTEST_PY)
st = importlib.util.module_from_spec(_spec_st)
sys.modules[_spec_st.name] = st
_spec_st.loader.exec_module(st)

# 生产收敛引擎（W20-S2 _delete_residual_managed_agents·AC3 删除动作复用·不重造）
_spec_ec = importlib.util.spec_from_file_location("qiyi_env_check_w20s3", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec_ec)
sys.modules[_spec_ec.name] = ec
_spec_ec.loader.exec_module(ec)


# 受管 agent 指纹清单（绝对名单·与 tests/W20-S1 TEN_AGENTS 同源·禁泛 glob 漏一个）。
# W27-S4：2 个 rfc agent 整族删 → 名单同步删除态 + 补 qiyi-planner-reviewer（现 9·名取自历史）。
TEN_AGENTS = (
    "qiyi-orchestrator",
    "qiyi-planner",
    "qiyi-generator",
    "qiyi-evaluator",
    "qiyi-reviewer-codereview",
    "qiyi-reviewer-adversarial",
    "qiyi-reviewer-edgecase",
    "qiyi-deployer",
    "qiyi-planner-reviewer",
)


# ─────────────────────────────────────────────────────────────────────────────
# helpers
# ─────────────────────────────────────────────────────────────────────────────

def _sha256(path: Path) -> str:
    """测试侧独立算 SHA-256（与被测代码解耦·黄金值不依赖生产实现）。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _seed_native_plugin(pkg: Path) -> Path:
    """在 fake plugin 根建原生 agents/（Step2 形态·plugin 根直挂 agents/sky-*.md·10 个真源）。

    返回 fake plugin 根原生 agents/ 目录路径（_plugin_has_native_agents 据此判 native）。
    """
    native = pkg / "agents"
    native.mkdir(parents=True, exist_ok=True)
    for f in TEMPLATES_AGENTS.glob("*.md"):
        (native / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    return native


def _seed_residual_in_home(agents_target: Path, names) -> None:
    """在 fake ~/.claude/agents/ 造本 skill 管理 agent 残留（Step1 时代 cp 的遮蔽副本）。"""
    agents_target.mkdir(parents=True, exist_ok=True)
    for n in names:
        (agents_target / f"{n}.md").write_text(
            f"# 残留 {n} 遮蔽副本（Step2 应删之解遮蔽）\n", encoding="utf-8")


# ═════════════════════════════════════════════════════════════════════════════
# AC3 — selftest c_stage_judgement Step2 从「不实现」转真删除验证
#   contract W20-S3-AC3 / uat AC3：fixture mock plugin 含原生 agents/ + 使用态 ~/.claude/agents/
#   造本 skill 残留 → 跑 c_stage_judgement Step2 路径 → ① stage=native_step2 + correct_state=absent
#   ② 残留被删后 ~/.claude/agents/sky-*.md 不存在 ③ plugin 根 agents/sky-*.md 在位。
#   左移自检前提：现状 c_stage_judgement 仅返回 {stage, correct_state}（识别·W19-S2）不做删除验证 →
#     给 agents_target 时未删残留 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s3_selftest_stage_judgement_step2_real_delete_verify(tmp_path):
    """AC3：c_stage_judgement Step2 转真删除验证（mock plugin 原生 + 残留 → 验残留被删·plugin 根在位）。

    前置：mock plugin 含原生 agents/ + 使用态 ~/.claude/agents/ 造本 skill 残留。
    独立断言（⛔ 禁 assert A or B）：
      1) c_stage_judgement 识别 stage=native_step2 + correct_state=absent（阶段识别·沿用 W19-S2）
      2) Step2 真删除验证：残留被删后 ~/.claude/agents/sky-*.md 不存在（从 W19-S2「不实现」转真验证）
      3) plugin 根 source/qiyi-aicoder-env/agents/sky-*.md 在位（plugin 级生效·删残留不误删 plugin 原生）

    反例（fail·现状）：c_stage_judgement 仍仅识别分支不做删除验证（W19-S2 状态·治根后无人验删除）。
    """
    # mock plugin 根含原生 agents/（Step2 形态·plugin 级生效源）
    plugin = tmp_path / "plugin_native"
    plugin.mkdir()
    _seed_native_plugin(plugin)
    # 使用态 ~/.claude/agents/ 造本 skill 残留（遮蔽 plugin 级·Step2 应删之）
    agents_target = tmp_path / "iso_HOME" / ".claude" / "agents"
    # W27-S4 适配：残留样本全取自现 MANAGED（rfc 已除名·_delete_residual_managed_agents 只删受管）
    residual_names = ("qiyi-planner", "qiyi-orchestrator", "qiyi-planner-reviewer")
    _seed_residual_in_home(agents_target, residual_names)
    for n in residual_names:
        assert (agents_target / f"{n}.md").exists(), f"前置：残留 {n} 应先在位"

    # 跑 c_stage_judgement Step2 路径（注入 mock plugin + 残留 agents_target·验删除）
    result = st.c_stage_judgement(release_pkg=plugin, agents_target=agents_target)

    # 1) 阶段识别（stage=native_step2 + correct_state=absent·沿用 W19-S2 识别）
    assert result["stage"] == st._STAGE_NATIVE_STEP2
    assert result["correct_state"] == "absent"
    # 2) Step2 真删除验证：残留被删后逐个不存在（10 名单含的残留全删·非抽样）
    for n in residual_names:
        assert not (agents_target / f"{n}.md").exists(), \
            f"Step2 真删除验证：残留 {n} 应被删解遮蔽（W19-S2「不实现」→ W20 真验证）"
    # 3) plugin 根原生 agents/sky-*.md 在位（删残留不误删 plugin 原生·plugin 级生效）
    for n in TEN_AGENTS:
        assert (plugin / "agents" / f"{n}.md").exists(), \
            f"plugin 根原生 {n}.md 应在位（删 ~/.claude/agents/ 残留不误删 plugin 原生）"


def test_w20_s3_selftest_stage_judgement_step2_residue_deleted_uses_managed_whitelist(tmp_path):
    """AC3 补（residual_delete_whitelist·C3 约束 1）：Step2 删残留走精确 10 名单·非泛删 sky-*。

    fixture：使用态既有本 skill 管理残留（应删），又有别 skill / 用户自建 sky-*（应保留）。
    独立断言（⛔ 禁 assert A or B）：
      1) 本 skill 管理残留（qiyi-planner·MANAGED_AGENT_NAMES 内）被删
      2) 别 skill / 用户自建 sky-foo（非 MANAGED）保留不删（spared·非泛删 sky-*）
      3) plugin 根原生在位（删残留不误删 plugin 原生）
    """
    plugin = tmp_path / "plugin_native"
    plugin.mkdir()
    _seed_native_plugin(plugin)
    agents_target = tmp_path / "iso_HOME" / ".claude" / "agents"
    agents_target.mkdir(parents=True)
    # 本 skill 管理残留（应删·MANAGED_AGENT_NAMES 内）
    (agents_target / "qiyi-planner.md").write_text("# 残留\n", encoding="utf-8")
    # 别 skill / 用户自建（应保留·非泛删 sky-*·spared）
    (agents_target / "sky-foo.md").write_text("# 别 skill·应保留\n", encoding="utf-8")

    st.c_stage_judgement(release_pkg=plugin, agents_target=agents_target)

    # 1) 本 skill 管理残留被删（精确名单）
    assert not (agents_target / "qiyi-planner.md").exists(), \
        "本 skill 管理残留 qiyi-planner 应被删（MANAGED_AGENT_NAMES 精确名单）"
    # 2) 别 skill / 用户自建保留（非泛删 sky-*·spared）
    assert (agents_target / "sky-foo.md").exists(), \
        "别 skill sky-foo 应保留不删（C3 约束 1·非泛删 sky-* 前缀）"
    # 3) plugin 根原生在位
    assert (plugin / "agents" / "qiyi-planner.md").exists(), \
        "plugin 根原生 qiyi-planner 在位（删 ~/.claude/agents/ 残留不误删 plugin 原生）"


def test_w20_s3_selftest_stage_judgement_step1_no_native_backward_compat(tmp_path):
    """AC3 向后兼容（stage_split_step2.usage_step1_copy_mode）：plugin 无原生 → Step1 识别·不删。

    W19-S2 零破坏护栏：mock plugin 无原生 agents/ → c_stage_judgement 仍返回 usage_step1 +
    correct_state=exists_and_equals_source（不进 Step2 删残留分支·向后兼容）。
    独立断言（⛔ 禁 assert A or B）：
      1) stage=usage_step1（plugin 无原生·Step1 copy 模式）
      2) correct_state=exists_and_equals_source（Step1 正确状态·存在且==源）
      3) 注入的 agents_target 残留不被删（Step1 不删残留·向后兼容·plugin 无原生不进 Step2）
    """
    plugin = tmp_path / "plugin_no_native"
    plugin.mkdir()  # 无 agents/ 子目录（Step1 形态）
    agents_target = tmp_path / "iso_HOME" / ".claude" / "agents"
    agents_target.mkdir(parents=True)
    (agents_target / "qiyi-planner.md").write_text("# Step1 残留·不应删\n", encoding="utf-8")

    result = st.c_stage_judgement(release_pkg=plugin, agents_target=agents_target)

    # 1) stage=usage_step1（plugin 无原生）
    assert result["stage"] == st._STAGE_USAGE_STEP1
    # 2) correct_state=exists_and_equals_source（Step1 正确状态）
    assert result["correct_state"] == "exists_and_equals_source"
    # 3) Step1 不删残留（plugin 无原生不进 Step2·向后兼容零破坏）
    assert (agents_target / "qiyi-planner.md").exists(), \
        "Step1（plugin 无原生）不进 Step2 删残留分支（向后兼容·W19-S2 零破坏）"


# ═════════════════════════════════════════════════════════════════════════════
# AC4 — selftest 校验 plugin 根 agents/ 与保留 templates/agents/ 双位置指纹
#   contract W20-S3-AC4 / uat AC4：① plugin 根 agents/sky-*.md 10 个在位 ② templates/agents/sky-*.md
#   10 个在位 ③ 双位置同名 agent SHA-256 一致（各独立 assert·决策 #11 指纹基线）。
#   左移自检前提：现状 selftest 无「双位置指纹校验」函数 → 调 c_dual_location_fingerprint → AttributeError
#     RED（函数不存在）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s3_selftest_dual_location_fingerprint_plugin_and_templates():
    """AC4：selftest 校验 plugin 根 agents/ + 保留 templates/agents/ 双位置指纹（决策 #11）。

    核实真仓双位置（只读·host 零接触·不动真仓内容）：
      plugin 根 source/qiyi-aicoder-env/agents/（W20-S1 迁入位）+ templates/agents/（保留指纹·决策 #11）。
    独立断言（⛔ 禁 assert A or B·参数化 = 各位置/各文件独立 case）见下三个参数化 test。

    本 case = selftest c_dual_location_fingerprint 整体 pass=True（聚合校验函数存在且通过·主自检入口依据）。
    反例（fail）：仅校验单位置 → plugin 根迁移漂移 / templates 指纹失效未被 selftest 抓到。
    """
    result = st.c_dual_location_fingerprint()
    assert result["pass"] is True, \
        f"双位置指纹校验应通过（plugin 根 == templates 各文件 SHA-256 一致）：{result['detail']}"


@pytest.mark.parametrize("agent_name", TEN_AGENTS)
def test_w20_s3_dual_location_plugin_root_agent_present(agent_name: str):
    """AC4 ①：plugin 根 source/qiyi-aicoder-env/agents/sky-*.md 10 个在位（各独立 assert·迁入位校验）。"""
    assert (PLUGIN_AGENTS / f"{agent_name}.md").is_file(), \
        f"plugin 根 agents/{agent_name}.md 应在位（W20-S1 迁入位·决策 #11）"


@pytest.mark.parametrize("agent_name", TEN_AGENTS)
def test_w20_s3_dual_location_templates_agent_present(agent_name: str):
    """AC4 ②：templates/agents/sky-*.md 10 个在位（各独立 assert·保留指纹基线·决策 #11）。"""
    assert (TEMPLATES_AGENTS / f"{agent_name}.md").is_file(), \
        f"templates/agents/{agent_name}.md 应在位（保留指纹基线·决策 #11·非删 templates）"


@pytest.mark.parametrize("agent_name", TEN_AGENTS)
def test_w20_s3_dual_location_fingerprint_sha256_equal(agent_name: str):
    """AC4 ③：双位置同名 agent SHA-256 一致（各独立 assert·plugin 根 == templates 指纹基线·决策 #11）。"""
    plugin_digest = _sha256(PLUGIN_AGENTS / f"{agent_name}.md")
    templates_digest = _sha256(TEMPLATES_AGENTS / f"{agent_name}.md")
    assert plugin_digest == templates_digest, \
        (f"{agent_name} 双位置 SHA-256 应一致（plugin 根迁移漂移 / templates 指纹失效）："
         f"plugin={plugin_digest} templates={templates_digest}")


# ═════════════════════════════════════════════════════════════════════════════
# AC5 — selftest c_auto_heal_closure Step2 语义适配（防 Step2 后 ok_agents 落空 · triage round3）
#   contract W20-S3-AC5 / uat AC5：c_auto_heal_closure 真集成（subprocess 真跑生产 auto-heal）。
#   开发仓 SKILL_ROOT.parent.parent plugin 根已有原生 agents/（W20-S1 迁入）→ main auto-heal 走 Step2。
#   ① Step2 形态闭环 = agents_target 无 sky-* 残留（不再 cp·非 ok_agents 期望装齐）
#   ② plugin 根原生 agents/sky-*.md 在位（Step2 闭环正确状态另一半·agent 走 plugin 级可用）
#   ③ c_auto_heal_closure 整体 pass=True（Step2 闭环达成·消 selftest all_pass=False）
#   左移自检前提：现状 ok_agents = all((agents_target/f"{n}.md").exists()) 是 Step1 语义 →
#     Step2 后 main 不 cp → ok_agents 落空 → c_auto_heal_closure pass=False → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s3_real_plugin_root_has_native_agents_precondition():
    """AC5 前置确认：真实 plugin 根 SKILL_ROOT.parent.parent/agents/ 含原生（W20-S1 迁移完成）。

    本测试是 AC5 c_auto_heal_closure 走 Step2 的前提（main 传真实根 → native=True → STAGE_NATIVE_STEP2）。
    独立断言（⛔ 禁 assert A or B）：
      1) plugin 根 agents/ 目录存在（W20-S1 迁入）
      2) _plugin_has_native_agents 判真实 plugin 根为 native（Step2 形态）
    """
    assert PLUGIN_AGENTS.is_dir(), \
        f"真实 plugin 根 agents/ 应存在（W20-S1 已迁入）：{PLUGIN_AGENTS}"
    assert ec._plugin_has_native_agents(PLUGIN_ROOT) is True, \
        "真实 plugin 根应被 _plugin_has_native_agents 判为含原生 agents/（Step2 形态·AC5 前提）"


def test_w20_s3_selftest_auto_heal_closure_step2_aware():
    """AC5：c_auto_heal_closure Step2-aware（plugin 有原生→验 agents_target 空 + plugin 原生在位·pass=True）。

    ⚠️ 真集成：c_auto_heal_closure 内 subprocess 真跑生产 qiyi_env_check.py --mode auto-heal；
    生产 main 传真实 plugin 根（SKILL_ROOT.parent.parent·W20-S1 已迁入原生）→ 走 STAGE_NATIVE_STEP2
    （不 cp·删残留）→ agents_target 留空。

    独立断言（⛔ 禁 assert A or B）：
      1) c_auto_heal_closure 整体 pass=True（Step2 闭环达成·消 round3 selftest all_pass=False）
      2) detail 显式标记走 Step2 形态闭环（stage/native 可观测·非 Step1 ok_agents 落空误报）

    反例（fail·round3 现状）：c_auto_heal_closure 仍 Step1 语义 ok_agents = all(...exists()) →
      Step2 后 main 不 cp → agents_target 空 → ok_agents 落空 → pass=False（治根后误报闭环失败）。
    """
    result = st.c_auto_heal_closure()

    # 1) Step2 闭环达成 → pass=True（消 round3 selftest all_pass=False 根因）
    assert result["pass"] is True, \
        (f"c_auto_heal_closure 在 Step2 形态（真实 plugin 有原生）应 pass=True："
         f"plugin 有原生→main 不 cp→验 agents_target 空 + plugin 原生在位（非 Step1 ok_agents 装齐）。"
         f"detail={result['detail']}")
    # 2) detail 显式标记走 native_step2 形态闭环（单一确定性标记·可观测·防 Step1 语义偷偷复活）
    assert st._STAGE_NATIVE_STEP2 in result["detail"], \
        f"c_auto_heal_closure detail 应标记 {st._STAGE_NATIVE_STEP2} 闭环形态（可观测）：{result['detail']}"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
