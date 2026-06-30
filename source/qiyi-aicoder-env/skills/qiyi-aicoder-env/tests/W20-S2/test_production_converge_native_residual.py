"""W20-S2 — 生产收敛治根（删 cp 逻辑 + 加 plugin-native 删残留解遮蔽分支）。

机械绑 dev/contract.yaml W20-S2 段（design_points W20-S2-D1~D5 + acceptance AC1~AC8）
+ dev/uat/W20-S2.md test_id。⛔ 不解读 RFC 散文，只绑 contract/AC 的可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2（S2 故障驱动治根 · qiyi-aicoder-env 自身开发）
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh

被测对象（checks/qiyi_env_check.py · 扩展非重写 · ⛔ 严禁同名 stub 覆盖既有函数）：
  - repair_prompts_hook（D4·改后 cp 逻辑移出本函数体·派发阶段分流）
  - _detect_agent_stage / _plugin_has_native_agents（D1·plugin-native 阶段检测·新增）
  - _delete_residual_managed_agents（D2·Step2 删残留解遮蔽·新增）
  - MANAGED_AGENT_NAMES（D3·本 skill 精确 10 agent 删除白名单·扩 AGENT_NAMES 含 sky-rfc-*/orchestrator）
  - STAGE_DEV / STAGE_USAGE_STEP1 / STAGE_NATIVE_STEP2 / STAGE_UNCERTAIN（stage_split_step2 三态 + fail-closed）

mock 边界镜像 contract.api_schemas.qiyi_env_check_cli 全字段（禁省）：
  - stage_split_step2 三态：dev_mode / usage_step1_copy_mode / usage_step2_native
  - residual_delete_whitelist：basis（10 agent 名单）/ forbidden（禁泛删 sky-*）/ spared（未知保留）
  - fail_closed：plugin 路径解析失败 → 只报告不删

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据 / 多文件一律拆独立 `assert`（AC4 四类各独立 assert·禁 or 合并）。

约束串：stdlib-only / tmp_path 隔离 fake HOME + mock plugin 有/无原生 agents/（不污染 host·
  ⛔ 禁动真实 ~/.claude/agents/）/ 幂等（无残留 no-op）/ 跨平台 Path.home() 零硬编码 /
  fail-closed（路径解析失败只报告）。

【架构关键 · 须 Sky 知情（见 Generator 报告异常）】：
  既有 W1-W19 测试（test_repair_prompts_hook_orphan_cleanup / test_version_compare_overwrite /
  test_run_repair_converge_integration 等）直接调 repair_prompts_hook / run_repair 但**不注入
  plugin_root**，且断言「7 agent 装齐」「qiyi-orchestrator 保留」「agent 升级覆盖」（Step1 copy 语义）。
  真实 plugin 根 agents/ 已被 W20-S1 迁入 10 agent → 若默认据真实 SKILL_ROOT.parent.parent 判
  native=True，既有测试会全进 Step2 删残留（删 7 agent + qiyi-orchestrator）→ 大面积破坏 AC8。
  ∴ plugin-native 检测设计：plugin_root=None（默认·含生产 main + 既有测试）→ 沿用 Step1 旧行为
  （向后兼容·AC8 既有测试零破坏）；显式注入 plugin_root（指向有/无原生 agents/ 的根）才进
  plugin-native 阶段分流（本 W20-S2 测试用此「等价内部入口」mock 有/无原生·UAT AC1「等价内部入口」）。
  生产侧真删残留由 W20-S3（release_e2e_verify Step2 真断言）+ Deployer 外部干净环境手动 gate
  （contract orchestration L356-357 · W20-MANUAL-AC1）保证·非单元测试驱动（CLAUDE.md §5.1 C 块铁律）。
"""
from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path

import pytest

# tests/W20-S2/ → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/·同既有惯例）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w20s2", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# 本 skill §12.1 管理的 10 agent 绝对名单（= AGENT_NAMES 7 核心 + 3）。
# AC4 删除白名单基线（contract residual_delete_whitelist.basis）。
SEVEN_CORE = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)
# W27-S2 DP13 适配：MANAGED 补 qiyi-planner-reviewer（W24 新增 agent 漏管·
#   本测试镜像名单与生产同口径同步·硬编码总数即 DP13 要治的反模式）
# W27-S4 适配：2 个 rfc agent 整族删·从镜像名单除名（与生产 MANAGED 删除态同步·现 9）
THREE_EXTRA = ("qiyi-orchestrator", "qiyi-planner-reviewer")
TEN_MANAGED = SEVEN_CORE + THREE_EXTRA


# ─────────────────────────────────────────────────────────────────────────────
# fixtures
# ─────────────────────────────────────────────────────────────────────────────

def _seed_plugin_native_agents(plugin_root: Path) -> Path:
    """mock plugin 含原生 agents/（Step2 后形态·plugin 根直挂 agents/sky-*.md）。

    返回 plugin 原生 agents/ 目录路径。逐字复制真实 templates 10 agent 作 plugin 原生形态。
    """
    native = plugin_root / "agents"
    native.mkdir(parents=True, exist_ok=True)
    for f in TEMPLATES_AGENTS.glob("*.md"):
        (native / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    return native


def _make_plugin_root_without_native(plugin_root: Path) -> Path:
    """mock plugin **无**原生 agents/（Step1 copy 模式·未迁移业务项目形态）。

    只造 plugin 根的 skill 子结构（含 templates 但不含 plugin 根 agents/），返回 plugin 根。
    """
    # plugin 根存在但无 agents/ 目录（Step1 copy 模式）
    plugin_root.mkdir(parents=True, exist_ok=True)
    # 不创建 plugin_root/agents → _plugin_has_native_agents 应判 False
    return plugin_root


@pytest.fixture
def biz_home(tmp_path, monkeypatch):
    """使用态业务项目隔离环境：fake HOME + SKY_AGENTS_TARGET 注入 + 业务项目根（is_self_repo=False）。

    ⛔ 不污染 host：HOME 指向 tmp_path/iso_HOME，agents 目录全在 tmp 内（禁动真实 ~/.claude/agents/）。
    返回 dict：home / agents_dir（~/.claude/agents/·残留所在）/ biz（使用态业务项目根）。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")

    agents_dir = iso_home / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_dir))

    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    # 前置确认：使用态（is_self_repo=False·非开发仓）
    assert ec.is_self_repo(biz) is False
    return {"home": iso_home, "agents_dir": agents_dir, "biz": biz}


# ═════════════════════════════════════════════════════════════════════════════
# AC1 — plugin 有原生 agents/ + 残留 → 删除残留解遮蔽（残留→删除）
#   contract W20-S2-AC1 / uat AC1：mock plugin 含原生 agents/ + ~/.claude/agents/qiyi-planner.md
#   残留（本 skill 管理 agent·is_self_repo=False）→ 自愈删除残留解遮蔽。
#   左移自检前提：现状生产无 plugin-native 删残留分支 → 残留不被删 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_native_agents_present_residual_deleted_unmask(biz_home, tmp_path):
    """AC1：plugin 有原生 agents/（mock）+ 残留 qiyi-planner.md → 删除残留解遮蔽（残留→删除）。

    反例（fail）：plugin 原生后仍 cp/保留 ~/.claude/agents/sky-*.md → 全局副本遮蔽 plugin 级。
    """
    agents_dir = biz_home["agents_dir"]
    biz = biz_home["biz"]
    plugin_root = tmp_path / "plugin_with_native"
    _seed_plugin_native_agents(plugin_root)  # mock plugin 含原生 agents/

    # 使用态 ~/.claude/agents/ 残留本 skill 管理 agent（Step1 时代 cp 的遮蔽副本）
    (agents_dir / "qiyi-planner.md").write_text("# 残留 qiyi-planner 遮蔽副本\n", encoding="utf-8")
    assert (agents_dir / "qiyi-planner.md").exists()

    rep = ec.repair_prompts_hook(biz, agents_target=agents_dir,
                                 templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)

    # 1) 本 skill 管理 agent 残留 → 删除（解遮蔽）
    assert not (agents_dir / "qiyi-planner.md").exists()
    # 2) 删除动作回执标记 residual→deleted（deleted 含该文件）
    deleted_names = {Path(p).stem for p in rep.get("deleted", [])}
    assert "qiyi-planner" in deleted_names


# ═════════════════════════════════════════════════════════════════════════════
# AC2 — plugin 有原生 agents/ + 无残留 → OK 走 plugin 级（noop）
#   contract W20-S2-AC2 / uat AC2。左移自检前提：无 Step2 noop 分支 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_native_agents_present_no_residual_ok_noop(biz_home, tmp_path):
    """AC2：plugin 有原生 agents/ + ~/.claude/agents/ 无本 skill 残留 → OK 走 plugin 级（不动手·noop）。"""
    agents_dir = biz_home["agents_dir"]
    biz = biz_home["biz"]
    plugin_root = tmp_path / "plugin_with_native"
    _seed_plugin_native_agents(plugin_root)
    # ~/.claude/agents/ 无本 skill 管理 agent 残留（noop 前置）
    assert list(agents_dir.glob("*.md")) == []

    rep = ec.repair_prompts_hook(biz, agents_target=agents_dir,
                                 templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)

    # 1) 删除回执为空 []（无文件被删·无残留）
    assert rep.get("deleted", []) == []
    # 2) 结果状态 ok（走 plugin 级·不动手）
    assert rep["status"] == "ok"


# ═════════════════════════════════════════════════════════════════════════════
# AC3 — plugin 无原生 agents/（Step1 copy 模式）→ 仍走 Step1 旧覆盖/缺装入/多清理
#   contract W20-S2-AC3 / uat AC3。左移自检前提：无阶段分流 → 默认行为不区分 → RED
#   （新增 stage 字段 + Step1 分支不触发 deleted）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_no_native_agents_falls_to_step1_copy_mode(biz_home, tmp_path):
    """AC3：plugin 无原生 agents/（Step1 copy 模式·mock）+ 使用态有漂移 → 走 Step1 旧覆盖/缺装入/多清理。

    反例（fail）：plugin 无原生却进 Step2 删除 → 把 copy 模式正确副本误删（阶段误判）。
    """
    agents_dir = biz_home["agents_dir"]
    biz = biz_home["biz"]
    plugin_root = tmp_path / "plugin_no_native"
    _make_plugin_root_without_native(plugin_root)  # mock plugin 无原生 agents/
    assert not (plugin_root / "agents").exists()

    # 使用态有漂移：缺一个 agent（缺→装入）+ 一个已存在（不删·copy 模式正确副本）
    (agents_dir / "qiyi-planner.md").write_text(
        (TEMPLATES_AGENTS / "qiyi-planner.md").read_text(encoding="utf-8"), encoding="utf-8")

    rep = ec.repair_prompts_hook(biz, agents_target=agents_dir,
                                 templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)

    # 1) 走 Step1 copy 模式分支（旧→覆盖 / 缺→装入 / 多→清理·保留 W19 现状）：
    #    缺件 qiyi-evaluator 被装入（copy 模式装齐 7 核心·验 Step1 装入行为）
    assert (agents_dir / "qiyi-evaluator.md").exists()
    # 2) 不触发 Step2 删残留分支（plugin 无原生 → 无 deleted 回执·copy 模式正确副本不被删）
    assert rep.get("deleted", []) == []


# ═════════════════════════════════════════════════════════════════════════════
# AC4 — 删残留用本 skill 精确名单非泛删 sky-*（防误删别 skill / 用户自建 · C3 约束 1）
#   ⚠️ 本 AC = task W20 特定约束 1① · C3 约束 1（须 Sky 知情·见 Planner 报告警告 #1）。
#   contract W20-S2-AC4 / uat AC4：mock plugin 含原生 agents/ + ~/.claude/agents/ 造四类：
#     ① 本 skill AGENT_NAMES 内（qiyi-planner·应删）
#     ② 本 skill AGENT_NAMES **外**但 §12.1 名单内（qiyi-orchestrator·最易漏删·应删）
#     ③ 别 skill sky- agent（sky-foo·应保留）
#     ④ 用户自建非本 skill（sky-myown·应保留）
#   左移自检前提：无 Step2 删残留分支 + 名单不全（仅 AGENT_NAMES 7）→ RED
#   （断言 1 残留不删红 / 断言 2 qiyi-orchestrator 漏删红）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_residual_delete_uses_managed_whitelist_not_sky_prefix(biz_home, tmp_path):
    """AC4（C3 约束 1）：删残留用本 skill 精确 10 名单（含 qiyi-orchestrator），非泛删 sky-*。

    四类各独立 assert（⛔ 禁 assert A or B）：
      1) qiyi-planner（AGENT_NAMES 内）→ 删
      2) qiyi-orchestrator（AGENT_NAMES **外**·§12.1 内·最易漏删）→ **也删**
      3) sky-foo（别 skill）→ 留
      4) sky-myown（用户自建）→ 留

    反例（fail·泛删）：删所有 sky-* → 误删 sky-foo / sky-myown。
    反例（fail·名单不全）：删除名单仅 AGENT_NAMES(7) → 漏删 qiyi-orchestrator/rfc-* → 断言 2 抓。
    """
    agents_dir = biz_home["agents_dir"]
    biz = biz_home["biz"]
    plugin_root = tmp_path / "plugin_with_native"
    _seed_plugin_native_agents(plugin_root)

    # 四类残留（contract residual_delete_whitelist：basis 内应删 / forbidden·spared 应留）
    (agents_dir / "qiyi-planner.md").write_text("# 本 skill AGENT_NAMES 内残留\n", encoding="utf-8")
    (agents_dir / "qiyi-orchestrator.md").write_text(
        "# 本 skill §12.1 内·AGENT_NAMES 外残留（最易漏删）\n", encoding="utf-8")
    (agents_dir / "sky-foo.md").write_text("# 别 skill 的 sky- agent（非本 skill）\n", encoding="utf-8")
    (agents_dir / "sky-myown.md").write_text("# 用户自建非本 skill agent\n", encoding="utf-8")

    ec.repair_prompts_hook(biz, agents_target=agents_dir,
                           templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)

    # 1) 本 skill AGENT_NAMES 内残留 → 删除（解遮蔽）
    assert not (agents_dir / "qiyi-planner.md").exists(), \
        "qiyi-planner（AGENT_NAMES 内）残留应被删除解遮蔽"
    # 2) 本 skill AGENT_NAMES **外**·§12.1 内残留 → **也删除**（防只用 7 名单漏删 orchestrator/rfc-*）
    assert not (agents_dir / "qiyi-orchestrator.md").exists(), \
        "qiyi-orchestrator（§12.1 内·AGENT_NAMES 外）残留应**也**被删除（删除名单须含 3 个补充·非仅 7）"
    # 3) 别 skill sky- agent → 保留（不误删·非本 skill 名单）
    assert (agents_dir / "sky-foo.md").exists(), \
        "sky-foo（别 skill）应保留（禁泛删 sky-* 前缀·误伤别 skill）"
    # 4) 用户自建非本 skill sky- agent → 保留（不误删）
    assert (agents_dir / "sky-myown.md").exists(), \
        "sky-myown（用户自建）应保留（禁泛删 sky-* 前缀·误伤用户自建）"


# ═════════════════════════════════════════════════════════════════════════════
# AC5 — cp 到 ~/.claude/agents 逻辑已删（Step2 后不再 cp）
#   contract W20-S2-AC5 / uat AC5：
#     条 1 grep 静态断言 repair_prompts_hook **函数体源码**无 cp（write 模板内容到 agents）逻辑；
#     条 2 行为断言 Step2 plugin 原生分支时不向 ~/.claude/agents/ 写入 agent 文件。
#   左移自检前提：现状 repair_prompts_hook 函数体含 dst.write_text(srcs[n]) cp 主体 → 条 1 RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_cp_to_home_agents_logic_removed(biz_home, tmp_path):
    """AC5：repair_prompts_hook cp（copy 写 ~/.claude/agents）逻辑已删（Step2 后不再 cp）。

    条 1（静态）：repair_prompts_hook 函数体源码无「把模板内容 write 到 agents target」的 cp 语句
      （cp 主体移出本函数体到 Step1 专属函数·grep 函数体切片·非全文件）。
    条 2（行为）：Step2 plugin 原生分支跑完 → ~/.claude/agents/ 未被写入任何 agent 文件（不再 cp）。

    反例（fail）：cp 逻辑残留 → Step2 后仍 cp 制造遮蔽副本（治根不彻底）。
    """
    # 条 1：repair_prompts_hook 函数体源码静态断言无 cp（装模板到 agents）逻辑
    src = inspect.getsource(ec.repair_prompts_hook)
    # cp 主体特征 = 把 srcs[n]（模板内容）write_text 到落位 agents（D4「该函数行为转为不再 cp」）。
    # 现状 L866/L872 `dst.write_text(srcs[n], ...)` 即 cp 主体 → 改后须移出本函数体。
    assert "srcs[n]" not in src, \
        "repair_prompts_hook 函数体仍含 srcs[n]（模板内容 cp 装入 agents 主体·D4 须移出·改残留删除分发）"
    # 通用 copy API 字面（shutil.copy/copytree/copyfile）也不应在本函数体内写 agents
    assert "copytree" not in src, "repair_prompts_hook 函数体不应含 copytree（cp 逻辑已删）"
    assert "copyfile" not in src, "repair_prompts_hook 函数体不应含 copyfile（cp 逻辑已删）"

    # 条 2（行为）：Step2 plugin 原生分支不向 ~/.claude/agents/ 写入 agent 文件
    agents_dir = biz_home["agents_dir"]
    biz = biz_home["biz"]
    plugin_root = tmp_path / "plugin_with_native"
    _seed_plugin_native_agents(plugin_root)
    assert list(agents_dir.glob("*.md")) == []  # 前置：agents 目录空

    ec.repair_prompts_hook(biz, agents_target=agents_dir,
                           templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)

    # Step2 跑完 ~/.claude/agents/ 仍无任何被写入的 agent（不再 cp·plugin 级生效）
    assert list(agents_dir.glob("*.md")) == [], \
        "Step2 plugin 原生分支不应向 ~/.claude/agents/ 写入 agent 文件（不再 cp·治根）"


# ═════════════════════════════════════════════════════════════════════════════
# AC6 — plugin 路径解析失败 → fail-closed 只报告不动手（阶段误判保护）
#   contract W20-S2-AC6 / uat AC6：plugin 路径解析失败 / 阶段判定不确定 → 只报告不删除。
#   左移自检前提：无 fail-closed 守卫 → 解析失败时行为不确定 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_plugin_path_resolve_fail_failclosed_no_delete(biz_home, tmp_path):
    """AC6：plugin 路径解析失败 → fail-closed 只报告不动手（不删任何 ~/.claude/agents/ 文件）。

    fixture：plugin 路径解析失败（plugin_root 指向不存在/不可定位的路径·阶段判定不确定）。
    独立断言（⛔ 禁 assert A or B）：
      1) 不删除任何 ~/.claude/agents/ 文件（fail-closed·保护 > 修漂移）
      2) 使用态 ~/.claude/agents/sky-*.md 字节级不变（阶段误判不破坏现有副本）

    反例（fail）：解析失败仍删 → plugin 没加载 + 全局副本被删 = agent 全没。
    """
    agents_dir = biz_home["agents_dir"]
    biz = biz_home["biz"]
    # plugin 路径解析失败：plugin_root 指向不存在路径（既无 agents/ 也无法判定阶段）
    bad_plugin_root = tmp_path / "nonexistent_plugin_root_xyz"
    assert not bad_plugin_root.exists()

    # 预置使用态残留（含本 skill 管理 agent·验 fail-closed 不删它）
    residual_planner = agents_dir / "qiyi-planner.md"
    residual_orch = agents_dir / "qiyi-orchestrator.md"
    residual_planner.write_text("# 残留 planner·fail-closed 不该删\n", encoding="utf-8")
    residual_orch.write_text("# 残留 orchestrator·fail-closed 不该删\n", encoding="utf-8")
    before_planner = residual_planner.read_bytes()
    before_orch = residual_orch.read_bytes()

    rep = ec.repair_prompts_hook(biz, agents_target=agents_dir,
                                 templates_root=TEMPLATES_AGENTS, plugin_root=bad_plugin_root)

    # 1) 不删除任何 ~/.claude/agents/ 文件（fail-closed 只报告不动手）
    assert rep.get("deleted", []) == [], "fail-closed：plugin 路径解析失败时不删除任何 agent"
    assert residual_planner.exists(), "fail-closed：本 skill 管理残留不被删（解析失败保护）"
    assert residual_orch.exists(), "fail-closed：qiyi-orchestrator 残留不被删（解析失败保护）"
    # 2) 使用态 agent 字节级不变（阶段误判不破坏现有副本）—— 逐文件独立断言
    assert residual_planner.read_bytes() == before_planner, "fail-closed：qiyi-planner 字节级不变"
    assert residual_orch.read_bytes() == before_orch, "fail-closed：qiyi-orchestrator 字节级不变"
    # 3) 回执含 fail-closed 标记（只报告·阶段误判保护语义可观测）
    assert rep.get("stage") == ec.STAGE_UNCERTAIN, \
        "解析失败回执 stage 应为 STAGE_UNCERTAIN（fail-closed 只报告不动手）"


# ═════════════════════════════════════════════════════════════════════════════
# AC7 — 先判 is_self_repo 开发态豁免 再判 plugin-native（开发态不进 Step2 删除）
#   contract W20-S2-AC7 / uat AC7：is_self_repo(project_root)=True（开发态）+ mock plugin 含原生 agents/。
#   左移自检前提：无「先判开发态再判 native」分流 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_self_repo_dev_mode_exempt_before_native_branch(biz_home, tmp_path, monkeypatch):
    """AC7：开发态（is_self_repo=True）先豁免（不进 Step2 删残留分支·§4.1 先判开发态再进使用态表）。

    独立断言（⛔ 禁 assert A or B）：
      1) 开发态全面豁免（stage=dev·不进 Step2 删残留分支）
      2) 不删除任何 ~/.claude/agents/ 文件（开发态豁免保护·走 dogfood）

    反例（fail）：开发态也进 Step2 删除 → 开发仓自身 agent 被误删（违 §4.1 先判 is_self_repo）。
    """
    agents_dir = biz_home["agents_dir"]
    plugin_root = tmp_path / "plugin_with_native"
    _seed_plugin_native_agents(plugin_root)

    # 造开发态项目根（三判据满足：basename + DEV-REPO-MARKER.md 明牌 + 暗号·W21-S1）
    dev_root = tmp_path / "qiyi-aicoder-env"
    (dev_root / "templates" / "agents").mkdir(parents=True)
    (dev_root / "templates" / "agents" / "qiyi-generator.md").write_text("# gen\n", encoding="utf-8")
    (dev_root / "templates" / "pack").mkdir(parents=True)
    (dev_root / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    assert ec.is_self_repo(dev_root) is True  # 前置：确为开发态

    # 预置残留（开发态豁免不该删它·走 dogfood）
    residual = agents_dir / "qiyi-planner.md"
    residual.write_text("# 开发态残留·豁免不该删\n", encoding="utf-8")

    rep = ec.repair_prompts_hook(dev_root, agents_target=agents_dir,
                                 templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)

    # 1) 开发态全面豁免（stage=dev·不进 Step2 删残留分支）
    assert rep.get("stage") == ec.STAGE_DEV, \
        "开发态（is_self_repo=True）应识别为 STAGE_DEV（先判开发态再判 native·§4.1）"
    # 2) 不删除任何 ~/.claude/agents/ 文件（开发态豁免保护）
    assert rep.get("deleted", []) == [], "开发态豁免：不进 Step2 删残留（走 dogfood）"
    assert residual.exists(), "开发态豁免：残留不被删（保护 templates 源·走 dogfood）"


# ═════════════════════════════════════════════════════════════════════════════
# AC8 — 扩展非重写 + 跨平台 Path.home() 零硬编码沿用（向后兼容）
#   contract W20-S2-AC8 / uat AC8：既有 check/repair/converge 函数向后兼容（W1-W19 测试仍绿）+
#   Step2 新增删残留代码无硬编码 HOME 路径。
#   左移自检前提：MANAGED_AGENT_NAMES / _delete_residual_managed_agents 等新符号未定义 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_extends_not_stubs_and_no_hardcoded_home():
    """AC8：扩展非重写既有 check/repair/converge 函数（callable 保留）+ Step2 新增代码无硬编码 HOME。

    独立断言（⛔ 禁 assert A or B）：
      1) 既有函数签名向后兼容（callable 保留·非被同名 stub 覆盖）—— 逐项独立 assert
      2) Step2 新增删残留 / 阶段检测代码无硬编码 HOME 路径（无 /Users/ /home/ 字面·走 _home()/Path.home()）
    """
    # 1) 既有 check/repair/converge 函数保留 callable（扩展非重写·非 stub 覆盖）—— 逐项独立 assert
    assert callable(ec.is_self_repo)
    assert callable(ec._content_drifted)
    assert callable(ec.converge_agents)
    assert callable(ec._cleanup_orphan_agents)
    assert callable(ec.converge_environment)
    assert callable(ec.repair_prompts_hook)
    assert callable(ec.check_prompts_hook)
    assert callable(ec.run_repair)
    # 既有精确名单常量保留（AGENT_NAMES 7·非被改名/删除）
    assert tuple(ec.AGENT_NAMES) == SEVEN_CORE
    assert isinstance(ec._CONVERGE_ORPHAN_DENYLIST, frozenset)

    # W20-S2 新增符号存在（扩展·plugin-native 阶段检测 + 删残留 + 精确 10 名单 + 三态常量）
    assert callable(ec._detect_agent_stage)
    assert callable(ec._delete_residual_managed_agents)
    # 精确受管名单 = AGENT_NAMES(7) + extra（contract residual_delete_whitelist.basis·
    #   W27-S2 DP13 补 qiyi-planner-reviewer）
    assert set(ec.MANAGED_AGENT_NAMES) == set(TEN_MANAGED), \
        ("MANAGED_AGENT_NAMES 须 = 受管 agent 绝对名单（AGENT_NAMES 7 + orchestrator + "
         "planner-reviewer[W27-S2 DP13]·2 个 rfc 已 W27-S4 整族删）")
    # 三态常量 + fail-closed 哨兵（stage_split_step2 三态·镜像 contract）
    assert ec.STAGE_DEV != ec.STAGE_USAGE_STEP1
    assert ec.STAGE_USAGE_STEP1 != ec.STAGE_NATIVE_STEP2
    assert ec.STAGE_NATIVE_STEP2 != ec.STAGE_UNCERTAIN

    # 2) Step2 新增删残留 / 阶段检测代码无硬编码 HOME 路径（走 _home()/Path.home()·跨平台）
    for fn in (ec._detect_agent_stage, ec._delete_residual_managed_agents):
        src = inspect.getsource(fn)
        assert "/Users/" not in src, f"{fn.__name__} 不应含硬编码 macOS HOME 路径 /Users/"
        assert "/home/" not in src, f"{fn.__name__} 不应含硬编码 Linux HOME 路径 /home/"


# ═════════════════════════════════════════════════════════════════════════════
# 补强 — plugin-native 检测函数单测（D1·_plugin_has_native_agents 有/无原生形态识别）
#   叶子级直接验检测函数（与 release_e2e_verify._detect_plugin_agent_stage 同口径·plugin 根含 agents/）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_detect_agent_stage_native_vs_step1_vs_dev_vs_uncertain(tmp_path, monkeypatch):
    """D1/stage_split_step2 三态 + fail-closed：_detect_agent_stage 据 is_self_repo + plugin 原生分流。

    四态各独立 assert（⛔ 禁 assert A or B），镜像 contract stage_split_step2 + fail_closed：
      - dev_mode：is_self_repo=True → STAGE_DEV
      - usage_step2_native：is_self_repo=False + plugin 有原生 agents/ → STAGE_NATIVE_STEP2
      - usage_step1_copy_mode：is_self_repo=False + plugin 无原生 agents/ → STAGE_USAGE_STEP1
      - fail_closed：plugin 路径解析失败 → STAGE_UNCERTAIN（只报告不动手）
    """
    monkeypatch.setenv("HOME", str(tmp_path / "iso_HOME"))
    # 使用态业务项目根
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    # 开发态项目根
    dev_root = tmp_path / "qiyi-aicoder-env"
    (dev_root / "templates" / "agents").mkdir(parents=True)
    (dev_root / "templates" / "agents" / "qiyi-generator.md").write_text("# gen\n", encoding="utf-8")
    (dev_root / "templates" / "pack").mkdir(parents=True)
    (dev_root / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    # plugin 有原生 agents/
    plugin_native = tmp_path / "plugin_native"
    _seed_plugin_native_agents(plugin_native)
    # plugin 无原生 agents/
    plugin_no_native = tmp_path / "plugin_no_native"
    plugin_no_native.mkdir()
    # plugin 路径解析失败
    plugin_bad = tmp_path / "nonexistent_xyz"

    # dev_mode：开发态 → STAGE_DEV（先判 is_self_repo·与 plugin 原生无关）
    assert ec._detect_agent_stage(dev_root, plugin_root=plugin_native) == ec.STAGE_DEV
    # usage_step2_native：使用态 + plugin 有原生 → STAGE_NATIVE_STEP2
    assert ec._detect_agent_stage(biz, plugin_root=plugin_native) == ec.STAGE_NATIVE_STEP2
    # usage_step1_copy_mode：使用态 + plugin 无原生 → STAGE_USAGE_STEP1
    assert ec._detect_agent_stage(biz, plugin_root=plugin_no_native) == ec.STAGE_USAGE_STEP1
    # fail_closed：plugin 路径解析失败 → STAGE_UNCERTAIN
    assert ec._detect_agent_stage(biz, plugin_root=plugin_bad) == ec.STAGE_UNCERTAIN


def test_w20_s2_delete_residual_managed_agents_whitelist_precise(tmp_path):
    """D2/D3·residual_delete_whitelist：_delete_residual_managed_agents 只删 10 名单·未知 sky-* 保留。

    叶子级直接验删残留函数（与 AC4 同语义·四类各独立 assert·禁 or 合并）。
    """
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    # 10 名单全造（应全删）+ 别 skill + 用户自建（应留）
    for n in TEN_MANAGED:
        (agents_dir / f"{n}.md").write_text(f"# {n} 残留\n", encoding="utf-8")
    (agents_dir / "sky-foo.md").write_text("# 别 skill\n", encoding="utf-8")
    (agents_dir / "sky-myown.md").write_text("# 用户自建\n", encoding="utf-8")

    deleted = ec._delete_residual_managed_agents(agents_dir)

    # 1) 10 名单残留全删（逐项独立 assert·含 qiyi-orchestrator/rfc-*）
    for n in TEN_MANAGED:
        assert not (agents_dir / f"{n}.md").exists(), f"{n}（§12.1 内）残留应被删除"
    # 2) 别 skill sky-foo 保留（禁泛删·独立 assert）
    assert (agents_dir / "sky-foo.md").exists()
    # 3) 用户自建 sky-myown 保留（禁泛删·独立 assert）
    assert (agents_dir / "sky-myown.md").exists()
    # 4) 删除回执含 10 名单全部（deleted 粒度可观测）
    deleted_names = {Path(p).stem for p in deleted}
    for n in TEN_MANAGED:
        assert n in deleted_names, f"deleted 回执应含 {n}"
    assert "sky-foo" not in deleted_names
    assert "sky-myown" not in deleted_names
