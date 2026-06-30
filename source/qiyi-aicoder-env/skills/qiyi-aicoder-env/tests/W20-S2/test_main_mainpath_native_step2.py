"""W20-S2-AC9（triage round2 补）— 生产主路径接入 plugin-native 检测（防空转）。

机械绑 dev/contract.yaml W20-S2-AC9（test_id: test_w20_s2_main_mainpath_native_step2_real_delete_not_stubbed）
+ dev/uat/W20-S2.md AC9。⛔ 不解读 RFC 散文，只绑 contract/AC 的可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2（S2 故障驱动治根 · qiyi-aicoder-env 自身开发）
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh

═══════════════════════════════════════════════════════════════════════════════
triage round2 抓到的 round1 缺陷（W19-S1「叶子绿主路径空转」教训重演 · [[main-agent-selfverify-blindspot]]）：
  round1 单元测试（test_production_converge_native_residual.py 10 个）全走「等价内部入口」——
  显式注入 plugin_root 给 repair_prompts_hook → 全绿。但**生产主路径 run_repair 空转**：
  run_repair（qiyi_env_check.py L2230）调 repair_prompts_hook **不传 plugin_root** → 永远 None
  → STAGE_USAGE_STEP1 → _delete_residual_managed_agents 永不被调 → ship 后生产 auto-heal 永不删残留
  → Step2 治根真实环境不生效。注入式单元测试抓不到（独立性盲区）。

本测试 = 真集成测 main()（真主路径·⛔ 非注入 plugin_root 的等价内部入口）：
  - 跑 ec.main()（--mode auto-heal --project-root <tmp>·真主路径 CLI 入口）；
  - main → run_repair（传真实 plugin 根 SKILL_ROOT.parent.parent）→ repair_prompts_hook（plugin_root 接入）
    → _detect_agent_stage 使用态 + 真实 plugin 有原生 agents/ → STAGE_NATIVE_STEP2 → 删残留。
  - 断言残留被删（main 主路径真走 Step2·非靠测试注入）。
═══════════════════════════════════════════════════════════════════════════════

被测对象（checks/qiyi_env_check.py · 扩展非重写 · ⛔ 严禁同名 stub 覆盖既有函数）：
  - main（round2 改：调 run_repair 传真实 plugin 根 SKILL_ROOT.parent.parent）
  - run_repair（round2 改：加 plugin_root 参数·默认 None·传递给 repair_prompts_hook）

mock 边界镜像 contract.api_schemas.qiyi_env_check_cli 全字段（禁省）：
  - args：--mode {check,repair,establish,auto-heal,redetect-project-kind} / --check-only /
    --consent-global-ironlaw / --project-root PATH
  - exit_code：0=全 ok / 1=有缺需关注
  - stage_split_step2 三态：dev_mode / usage_step1_copy_mode / usage_step2_native
  - residual_delete_whitelist：basis（10 agent 名单）/ forbidden（禁泛删 sky-*）/ spared（未知保留）
  - fail_closed：plugin 路径解析失败 → 只报告不删

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据一律拆独立 `assert`。

约束串：stdlib-only / tmp_path 隔离 fake HOME + SKY_AGENTS_TARGET 注入（不污染 host·
  ⛔ 禁动真实 ~/.claude/agents/）/ 跨平台 Path.home() 零硬编码 / fail-closed（路径解析失败只报告）。

【W19 零破坏关键 · 铁律】run_repair 的 plugin_root **默认必须 None**：
  W19 既有测试调 run_repair 不传 plugin_root → None → STAGE_USAGE_STEP1 → Step1 copy → 零破坏；
  ⛔ 禁把 run_repair 默认值改成自动解析真实 plugin_root（会破坏 W19 既有测试：它们使用态 +
  真实 plugin 现有原生 agents/ → 误走 Step2 删残留）。只 main 显式传真实值 → 生产走 Step2。
  本测试同时断言「不传 plugin_root 的 run_repair 仍 Step1」作 W19 零破坏护栏。
"""
from __future__ import annotations

import importlib.util
import inspect
import json
import sys
from pathlib import Path

import pytest

# tests/W20-S2/ → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/·同既有惯例）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"

# ⚠️ 真实 plugin 根 = SKILL_ROOT.parent.parent（脚本所在 plugin 根·开发仓/安装位）。
#   W20-S1 已迁入 10 agent → 真实 plugin 根 agents/ 含原生 sky-*.md（本测试据此验 main 主路径走 Step2）。
REAL_PLUGIN_ROOT = SKILL_ROOT.parent.parent

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w20s2_mainpath", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# 本 skill §12.1 管理的 10 agent 绝对名单（= AGENT_NAMES 7 核心 + 3）。
SEVEN_CORE = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)
# W27-S4 适配：2 个 rfc agent 整族删·镜像名单与生产 MANAGED 删除态同步（含 W27-S2 补的 planner-reviewer）
THREE_EXTRA = ("qiyi-orchestrator", "qiyi-planner-reviewer")
TEN_MANAGED = SEVEN_CORE + THREE_EXTRA


# ─────────────────────────────────────────────────────────────────────────────
# 前置确认 fixture：真实 plugin 根已迁入原生 agents/（W20-S1 已 ship 的前提）
# ─────────────────────────────────────────────────────────────────────────────

def test_w20_s2_real_plugin_root_has_native_agents_precondition():
    """前置确认：真实 plugin 根 SKILL_ROOT.parent.parent/agents/ 已含原生 sky-*.md（W20-S1 迁移完成）。

    本测试是 AC9 主路径 Step2 触发的前提（main 传真实根 → native=True → STAGE_NATIVE_STEP2）。
    若此前置不满足（plugin 根无原生），AC9 主路径不会走 Step2，须先核实 W20-S1 迁移。
    """
    native_dir = REAL_PLUGIN_ROOT / "agents"
    assert native_dir.is_dir(), \
        f"真实 plugin 根 agents/ 应存在（W20-S1 已迁入）：{native_dir}"
    # 真实 plugin 根 agents/ 含原生 sky-*.md（_plugin_has_native_agents 据此判 True）
    assert ec._plugin_has_native_agents(REAL_PLUGIN_ROOT) is True, \
        "真实 plugin 根应被 _plugin_has_native_agents 判定为含原生 agents/（Step2 形态）"


# ═════════════════════════════════════════════════════════════════════════════
# AC9 — 生产主路径接入（防空转 · triage round2 补 · W19-S1 教训）
#   contract W20-S2-AC9 / uat AC9：跑 main()（真主路径·非注入 plugin_root）在使用态 +
#   真实 plugin 有原生 agents/ 时**真删残留** + 走 _delete_residual_managed_agents 精确名单。
#   左移自检前提：round1 run_repair 不传 plugin_root → main 主路径永远 Step1 → 残留不删 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_main_mainpath_native_step2_real_delete_not_stubbed(tmp_path, monkeypatch, capsys):
    """AC9：真 main()（非注入）在使用态 + 真实 plugin 有原生 agents/ → 真删残留（防空转）。

    ⚠️ 测**真主路径** main()——CLI 入口 → main → run_repair（传真实 plugin 根）→ repair_prompts_hook
    → _detect_agent_stage 使用态 + 真实 plugin 原生 → STAGE_NATIVE_STEP2 → _delete_residual_managed_agents。
    ⛔ 非显式注入 plugin_root 的等价内部入口（round1 10 个单元测试用注入·抓不到主路径空转）。

    独立断言（⛔ 禁 assert A or B）：
      1) 残留 qiyi-planner.md 被删（main 主路径真走 Step2·真实 plugin_root 经 main→run_repair→
         repair_prompts_hook 接入·非靠测试注入）
      2) 删除走 _delete_residual_managed_agents 精确名单（回执 deleted 含残留·prompts_hook 项 stage=native_step2）

    反例（fail·round1 空转）：run_repair 不传 plugin_root → main 主路径永远 Step1 → 残留不删 → 红（抓空转）。
    """
    # ── 隔离 fake HOME + SKY_AGENTS_TARGET（host 零接触·禁动真实 ~/.claude/agents/）──
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    # 防 register_global_identity 交互阻塞主路径
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")

    agents_dir = iso_home / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_dir))

    # ── 使用态业务项目根（is_self_repo=False·非开发仓）──
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False  # 前置：使用态

    # ── 使用态 ~/.claude/agents/ 残留本 skill 管理 agent（Step1 时代 cp 的遮蔽副本）──
    (agents_dir / "qiyi-planner.md").write_text(
        "# 残留 qiyi-planner 遮蔽副本（主路径应删之解遮蔽）\n", encoding="utf-8")
    # 别 skill / 用户自建（应保留·验主路径删除走精确名单非泛删）
    (agents_dir / "sky-foo.md").write_text("# 别 skill·应保留\n", encoding="utf-8")
    assert (agents_dir / "qiyi-planner.md").exists()

    # ── 跑真 main()（真主路径 CLI 入口·非注入 plugin_root）──
    #   --mode auto-heal --project-root <tmp>（contract args 全字段：mode + project-root）。
    monkeypatch.setattr(sys, "argv",
                        ["qiyi_env_check.py", "--mode", "auto-heal",
                         "--project-root", str(biz)])
    rc = ec.main()

    # main JSON 回执（从 stdout 解析·确认走 prompts_hook 项 stage/deleted）
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    by_item = {c["item"]: c for c in out["checks"]}

    # 1) 残留 qiyi-planner.md 被删（main 主路径真走 Step2·非注入）
    assert not (agents_dir / "qiyi-planner.md").exists(), \
        "main 主路径应真走 Step2 删残留 qiyi-planner.md（round1 空转则不删·抓主路径空转）"
    # 2) 删除走精确名单（回执 deleted 含残留 + prompts_hook 项 stage=native_step2）
    ph = by_item.get("prompts_hook")
    assert ph is not None, "main checks 应含 prompts_hook 项"
    assert ph.get("stage") == ec.STAGE_NATIVE_STEP2, \
        "main 主路径在使用态 + 真实 plugin 原生时 prompts_hook 项 stage 应为 native_step2（非 Step1 空转）"
    deleted_names = {Path(p).stem for p in ph.get("deleted", [])}
    assert "qiyi-planner" in deleted_names, \
        "prompts_hook 回执 deleted 应含 qiyi-planner（走 _delete_residual_managed_agents 精确名单）"
    # 3) 精确名单非泛删：别 skill sky-foo 保留（main 主路径走精确名单·不误删）
    assert (agents_dir / "sky-foo.md").exists(), \
        "main 主路径删残留应走精确 10 名单·别 skill sky-foo 保留（非泛删 sky-*）"
    # 退出码为 int（main 正常返回·非异常）
    assert isinstance(rc, int)


# ═════════════════════════════════════════════════════════════════════════════
# W19 零破坏护栏 — run_repair 不传 plugin_root → 默认 None → Step1（铁律）
#   ⛔ 禁把 run_repair 默认值改成自动解析真实 plugin_root（会误走 Step2 破坏 W19 既有测试）。
#   本测试锁死「run_repair 默认 None → 使用态走 Step1 copy·不删残留」，作 round2 改动护栏。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_run_repair_default_plugin_root_none_stays_step1(tmp_path, monkeypatch):
    """W19 零破坏护栏：run_repair 不传 plugin_root（默认 None）→ 使用态走 Step1 copy → 不删残留。

    ⚠️ 与 AC9 主路径对照——AC9 经 main 传真实 plugin 根走 Step2；本测试不传 plugin_root（W19 既有
    测试同款调法）→ 默认 None → STAGE_USAGE_STEP1 → Step1 copy 模式 → 残留（Step1 正确副本）不被删。

    独立断言（⛔ 禁 assert A or B）：
      1) run_repair 签名含 plugin_root 参数且默认 None（铁律·零破坏关键）
      2) 不传 plugin_root 时 prompts_hook 项 stage=usage_step1（非 native_step2·不误走 Step2）
      3) 使用态 Step1 正确副本（==源的 qiyi-planner）不被删（Step1 copy 模式·非 Step2 删残留）

    反例（fail·默认改成自动解析）：run_repair 默认据真实 SKILL_ROOT.parent.parent 判 native=True
      → 使用态误走 Step2 删残留 → 断言 2/3 红（W19 既有「7 agent 装齐」断言同此破坏）。
    """
    # 1) run_repair 签名含 plugin_root 且默认 None（铁律·静态断言）
    sig = inspect.signature(ec.run_repair)
    assert "plugin_root" in sig.parameters, \
        "run_repair 应加 plugin_root 参数（round2 主路径接入）"
    assert sig.parameters["plugin_root"].default is None, \
        "run_repair 的 plugin_root 默认必须 None（W19 零破坏铁律·⛔ 禁自动解析真实 plugin_root）"

    # ── 隔离 fake HOME + SKY_AGENTS_TARGET ──
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")
    agents_dir = iso_home / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_dir))

    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False

    # 使用态 Step1 正确副本（==源·Step1 copy 模式不该删它·只有误走 Step2 才会删）
    (agents_dir / "qiyi-planner.md").write_text(
        (TEMPLATES_AGENTS / "qiyi-planner.md").read_text(encoding="utf-8"), encoding="utf-8")

    # 不传 plugin_root（W19 既有测试同款调法）→ 默认 None → Step1
    results = ec.run_repair(biz)
    by_item = {r["item"]: r for r in results}
    ph = by_item.get("prompts_hook")
    assert ph is not None, "run_repair 结果应含 prompts_hook 项"

    # 2) 不传 plugin_root → stage=usage_step1（非 native_step2·不误走 Step2）
    assert ph.get("stage") == ec.STAGE_USAGE_STEP1, \
        "run_repair 不传 plugin_root（默认 None）使用态应走 STAGE_USAGE_STEP1（非误走 Step2·W19 零破坏）"
    # 3) Step1 正确副本不被删（Step1 copy 模式·deleted 不含 qiyi-planner）
    deleted_names = {Path(p).stem for p in ph.get("deleted", [])}
    assert "qiyi-planner" not in deleted_names, \
        "run_repair 默认 None 走 Step1·不删 Step1 正确副本 qiyi-planner（误走 Step2 才删·W19 零破坏）"
    assert (agents_dir / "qiyi-planner.md").exists(), \
        "run_repair 默认 None 使用态 Step1 正确副本 qiyi-planner 应保留（非 Step2 删残留）"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
