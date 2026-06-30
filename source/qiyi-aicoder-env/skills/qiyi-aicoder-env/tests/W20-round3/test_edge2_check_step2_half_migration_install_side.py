"""W20-round3 EDGE-2 — 半迁移安装侧 check Step2 缺 plugin 全 10 校验·消假绿（与簇 D 删除侧对称）。

round2 复检路 3 抓的 round2 簇 A 引入新洞 · 主 agent triage 读码核实后 Sky 拍板 round3 修。
机械绑 dev/contract.yaml W20-S2（stage_split_step2 + residual_delete_whitelist）+ §4.1 Step2 行。
⛔ 不解读 RFC 散文，只绑可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh

═══════════════════════════════════════════════════════════════════════════════
缺陷（半迁移安装侧·check Step2 缺 plugin 全 10 校验·假绿）：
  check_prompts_hook Step2 分支（L840-854）只查残留（residual = MANAGED_AGENT_NAMES 在全局
  agents_dir）·纯净 residual=[] → ok（L846-848）·**不校验 plugin/agents/ 缺哪些 MANAGED 原生**。
  半迁移态（plugin 只迁 7 核心 AGENT_NAMES·未迁 extra（qiyi-orchestrator/qiyi-planner-reviewer·原 rfc 二者 W27-S4 已删）/
  qiyi-orchestrator·_plugin_has_native_agents any() 判 Step2）+ 纯净环境 → 这 3 个 agent 既不在
  plugin（没迁）又不 cp（簇 A Step2 跳过 rfc-agent cp）→ check 报 ok → **agent 消失 + 假绿**。
  簇 D 修了删除侧（半迁移防误删·有替身才删）·安装侧无对称护栏。

修法（check_prompts_hook Step2 分支加 plugin 全 10 在位校验）：
  missing_native = [n for n in MANAGED_AGENT_NAMES if not (plugin_root/"agents"/f"{n}.md").exists()]·
  缺则报 missing（status=missing·detail「plugin 缺原生 {missing_native}·半迁移·迁移未完成·需补
  plugin/agents/」·非 ok·消假绿）。⛔ 不自动 cp（半迁移是发布/开发问题·plugin 原生是发布物·
  人工补 plugin/agents/·不运行时 cp 掩盖）。对称：check Step2 = 查删除侧残留（有残留→删）+
  查安装侧 plugin 缺原生（缺→报 missing）。
═══════════════════════════════════════════════════════════════════════════════

被测对象（checks/qiyi_env_check.py · 扩展非重写 · ⛔ 严禁同名 stub 覆盖既有函数）：
  - check_prompts_hook（EDGE-2 改：Step2 分支加 plugin 全 10 在位校验·半迁移报 missing 非 ok）

mock 边界镜像 contract.api_schemas.qiyi_env_check_cli 全字段（禁省）：
  - args：--mode {check,repair,establish,auto-heal,redetect-project-kind} / --check-only /
    --consent-global-ironlaw / --project-root PATH
  - exit_code：0=全 ok / 1=有缺需关注
  - stage_split_step2 三态：dev_mode / usage_step1_copy_mode / usage_step2_native
  - residual_delete_whitelist：basis（§12.1 10 agent 绝对名单 = AGENT_NAMES 7 + rfc 3）/
    forbidden（禁泛删 sky-*）/ spared（别 skill / 用户自建保留）
  - fail_closed：plugin 路径解析失败 → 只报告不删

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据一律拆独立 `assert`。

约束串：stdlib-only / tmp_path 隔离 fake HOME + SKY_AGENTS_TARGET 注入（host 零接触·
  ⛔ 禁动真实 ~/.claude/）/ 跨平台 Path.home() 零硬编码。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W20-round3/ → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w20r3_edge2", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# 本 skill §12.1 管理的 10 agent 绝对名单（= AGENT_NAMES 7 核心 + 3）。
SEVEN_CORE = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)
# W27-S2 DP13 适配：MANAGED 补 qiyi-planner-reviewer（镜像名单与生产同口径同步·
#   「全迁移」语义 = 全 MANAGED 在位·非固定总数）
# W27-S4 适配：2 个 rfc agent 整族删·extra 镜像 =（orchestrator + planner-reviewer）·
#   半迁移场景「未迁 extra」样本随之换主角（原 rfc 名退出名单）。
THREE_RFC = ("qiyi-orchestrator", "qiyi-planner-reviewer")
TEN_MANAGED = SEVEN_CORE + THREE_RFC


def _seed_native_plugin(plugin_root: Path, agents) -> Path:
    """mock plugin：plugin/agents/ 含 agents 子集的 sky-*.md（其余未迁）。

    返回 plugin 原生 agents/ 目录路径。半迁移 = 传 SEVEN_CORE（缺 rfc-trio）；
    全迁移 = 传 TEN_MANAGED（全 10）。
    """
    native = plugin_root / "agents"
    native.mkdir(parents=True, exist_ok=True)
    for n in agents:
        src = TEMPLATES_AGENTS / f"{n}.md"
        (native / f"{n}.md").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return native


SHIP_GATE_TEMPLATE = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"


def _seed_use_mode(tmp_path, monkeypatch):
    """隔离 fake HOME（host 零接触）+ 使用态业务项目根（is_self_repo=False）。

    返回 (biz_root, agents_dir)：agents_dir = fake ~/.claude/agents/（空·纯净无残留）。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    agents_dir = iso_home / ".claude" / "agents"
    agents_dir.mkdir(parents=True)  # 纯净：空（无残留态）
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False  # 前置：使用态
    return biz, agents_dir


def _install_real_ship_gate(agents_dir):
    """W22-S1 适配：装真实 ship-gate 到 fake ~/.claude/scripts/（隔离 ship-gate 维度噪声）。

    W22-S1（F3-B）让 check_prompts_hook 三分支均补查 ship-gate（消失明）。本文件「全迁移→ok」
    护栏的意图是 **agent 维度** ok·与 ship-gate 维度正交——故装真实 ship-gate 让 ship-gate 维度
    也 ok·隔离出 agent 维度断言（非削弱护栏·只补足 ship-gate 前提）。agents_dir = fake
    ~/.claude/agents/·其父父 = fake HOME（_ship_gate() = HOME/.claude/scripts/qiyi-ship-gate.py）。
    """
    scripts = agents_dir.parent / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    gate = scripts / "qiyi-ship-gate.py"
    gate.write_text(SHIP_GATE_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    return gate


# ═════════════════════════════════════════════════════════════════════════════
# EDGE-2 核心 — 半迁移（plugin 只迁 7 核心·缺 extra）+ 纯净 → check Step2 报 missing 非 ok
#   左移自检前提：现状 Step2 分支只查 residual·residual=[]→ok·不校验 plugin 缺原生 → RED
#   （assert status=missing 失败·实际 ok·agent 消失却假绿）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round3_edge2_half_migration_pure_env_check_reports_missing_not_ok(
        tmp_path, monkeypatch):
    """EDGE-2：半迁移（plugin/agents/ 只 7 核心·缺 extra）+ 纯净全局 → check_prompts_hook 报 missing。

    前置形态：使用态 + plugin 半迁移（_plugin_has_native_agents any()=True → STAGE_NATIVE_STEP2）
    + ~/.claude/agents/ 空（residual=[]·删除侧无残留）+ plugin 缺 extra 原生（安装侧未完成）。

    独立断言（⛔ 禁 assert A or B）：
      1) status == "missing"（半迁移安装侧未完成·非 ok 假绿·plugin 缺原生须报）
      2) detail 含「plugin」字样（指明 plugin 缺原生·非全局残留问题）
      3) detail 含未迁的 qiyi-planner-reviewer 名（缺原生名单可观测·人工据此补 plugin/agents/）
      4) detail 含未迁的 qiyi-orchestrator 名（缺原生名单可观测·逐项·非泛指）

    反例（fail·round2 簇 A 引入）：Step2 只查 residual·residual=[]→ok → 断言 1 红
      （status=ok 非 missing）→ 3 个 rfc agent 既没迁 plugin 又没 cp·消失却假绿。
    """
    biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    plugin_root = tmp_path / "plugin_half"
    _seed_native_plugin(plugin_root, SEVEN_CORE)  # 半迁移：只迁 7 核心·缺 extra

    # 前置：plugin 确实半迁移（any 判 Step2·但缺 extra 原生）
    assert ec._plugin_has_native_agents(plugin_root) is True  # any()=True（有 7 个）
    for n in THREE_RFC:
        assert not (plugin_root / "agents" / f"{n}.md").exists()  # 确缺 extra 原生

    r = ec.check_prompts_hook(biz, agents_dir=agents_dir, plugin_root=plugin_root)

    # 1) status missing（安装侧未完成·非 ok 假绿）
    assert r["status"] == "missing", (
        "半迁移（plugin 缺 rfc-trio 原生）+ 纯净全局应报 missing"
        f"（round2 簇 A：Step2 只查 residual·residual=[]→ok 假绿·agent 消失）·实际 {r['status']}"
    )
    # 2) detail 含 plugin（指明 plugin 缺原生·非全局残留）
    assert "plugin" in r["detail"], (
        f"detail 应含 plugin 字样（指明 plugin 缺原生·非全局残留）·实际 detail={r['detail']!r}"
    )
    # 3) detail 含未迁的 qiyi-planner-reviewer 名（可观测·逐项）
    assert "qiyi-planner-reviewer" in r["detail"], (
        f"detail 应含未迁的 qiyi-planner-reviewer（缺原生名单可观测·据此补 plugin/agents/）·实际 {r['detail']!r}"
    )
    # 4) detail 含未迁的 qiyi-orchestrator 名（可观测·逐项）
    assert "qiyi-orchestrator" in r["detail"], (
        f"detail 应含未迁的 qiyi-orchestrator（缺原生名单可观测·逐项·非泛指）·实际 {r['detail']!r}"
    )


def test_w20_round3_edge2_half_migration_missing_is_repairable(tmp_path, monkeypatch):
    """EDGE-2 链路：半迁移报的 missing 须 repairable=True（与现有 Step2 残留 missing 一致）。

    扫调用点依据：run_repair L2429 `if ph!=ok` True → L2430 `if ph["repairable"]` → repair 分支。
    若 repairable=False 会落 L2462 else（仅 ship-gate 缺路径）·语义错位。半迁移 missing 须走
    repair 分支（repair Step2 删残留不 cp → 复检仍 missing → ph missing → all_ok=False 报「需补 plugin」）。

    独立断言（⛔ 禁 assert A or B）：
      1) status == "missing"（半迁移安装侧未完成）
      2) repairable is True（走 run_repair repair 分支·非 ship-gate-only else 分支）
    """
    biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    plugin_root = tmp_path / "plugin_half"
    _seed_native_plugin(plugin_root, SEVEN_CORE)

    r = ec.check_prompts_hook(biz, agents_dir=agents_dir, plugin_root=plugin_root)

    # 1) status missing
    assert r["status"] == "missing", f"半迁移应报 missing·实际 {r['status']}"
    # 2) repairable True（走 repair 分支·与现有 Step2 残留 missing 一致）
    assert r["repairable"] is True, (
        "半迁移 missing 须 repairable=True（run_repair 据此走 repair 分支·复检仍 missing→all_ok=False 报需补 plugin）"
    )


# ═════════════════════════════════════════════════════════════════════════════
# EDGE-2 护栏 — 全迁移（plugin 全 10）零破坏：missing_native=[]→仍 ok（既有 W20-S2 不变）
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round3_edge2_full_migration_pure_env_still_ok_zero_break(tmp_path, monkeypatch):
    """护栏：全迁移（plugin/agents/ 全 10）+ 纯净全局 → missing_native=[] → 仍 ok（W19/W20-S2 零破坏）。

    既有 W20-S2 测试 mock plugin 全 10 原生 → missing_native=[] → 仍 ok·EDGE-2 不破坏。

    独立断言（⛔ 禁 assert A or B）：
      1) status == "ok"（全 10 在位·纯净·Step2 正确态·EDGE-2 加校验不误伤全迁移）
      2) detail 含 native_step2 标识（确认走 Step2 分支·非 Step1 空转）
    """
    biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    plugin_root = tmp_path / "plugin_full"
    _seed_native_plugin(plugin_root, TEN_MANAGED)  # 全迁移：全 10
    _install_real_ship_gate(agents_dir)  # W22-S1：装 ship-gate·隔离 ship-gate 维度（agent 维度 ok 断言）

    # 前置：plugin 全 10 原生在位
    for n in TEN_MANAGED:
        assert (plugin_root / "agents" / f"{n}.md").exists()

    r = ec.check_prompts_hook(biz, agents_dir=agents_dir, plugin_root=plugin_root)

    # 1) status ok（全 10 在位·纯净·Step2 正确态·零破坏）
    assert r["status"] == "ok", (
        f"全迁移（plugin 全 10）+ 纯净应仍 ok（missing_native=[]·EDGE-2 零破坏）·实际 {r['status']}"
    )
    # 2) detail 含 Step2 标识（走对分支）
    assert ec.STAGE_NATIVE_STEP2 in r["detail"], (
        f"全迁移 detail 应含 native_step2 标识（确认走 Step2 分支）·实际 {r['detail']!r}"
    )


def test_w20_round3_edge2_full_migration_with_residual_still_missing_unchanged(
        tmp_path, monkeypatch):
    """护栏：全迁移 + 全局有残留 → 仍报 missing 删残留（EDGE-2 不破坏既有删除侧 W20-S2-AC1）。

    EDGE-2 加安装侧校验·删除侧（有残留→missing 待清）行为不变。

    独立断言（⛔ 禁 assert A or B）：
      1) status == "missing"（有残留遮蔽 plugin 级·删除侧报待清·既有行为）
      2) detail 含残留的 qiyi-planner（删除侧残留名单可观测·既有行为）
    """
    biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    plugin_root = tmp_path / "plugin_full"
    _seed_native_plugin(plugin_root, TEN_MANAGED)
    # 注入全局残留（删除侧应报待清）
    (agents_dir / "qiyi-planner.md").write_text("# 残留遮蔽副本\n", encoding="utf-8")

    r = ec.check_prompts_hook(biz, agents_dir=agents_dir, plugin_root=plugin_root)

    # 1) status missing（删除侧残留报待清·既有 W20-S2-AC1 行为）
    assert r["status"] == "missing", (
        f"全迁移 + 全局残留应报 missing（删除侧待清·既有行为）·实际 {r['status']}"
    )
    # 2) detail 含残留 qiyi-planner（删除侧名单可观测）
    assert "qiyi-planner" in r["detail"], (
        f"detail 应含残留 qiyi-planner（删除侧残留名单·既有行为）·实际 {r['detail']!r}"
    )


def test_w20_round3_edge2_step1_default_plugin_root_none_unchanged(tmp_path, monkeypatch):
    """护栏：plugin_root=None 默认（Step1·含 run_check + W19 既有调法）→ 不进 Step2 分支·零破坏。

    EDGE-2 加的校验只在 STAGE_NATIVE_STEP2 分支内·plugin_root=None → STAGE_USAGE_STEP1 → 走
    下方 Step1 旧逻辑（查 7 agent 在·字节级不变·W19 零破坏铁律）。

    独立断言（⛔ 禁 assert A or B）：
      1) status == "missing"（Step1·纯净空 agents_dir·7 agent 全缺 → 装入·既有行为）
      2) detail 含 agents_missing（Step1 旧逻辑标识·非 native_step2·确认未进 Step2 分支）
    """
    biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    # 不传 plugin_root（默认 None → STAGE_USAGE_STEP1 → Step1 旧逻辑）

    r = ec.check_prompts_hook(biz, agents_dir=agents_dir)  # plugin_root 默认 None

    # 1) status missing（Step1 纯净空·7 agent 缺·既有行为）
    assert r["status"] == "missing", (
        f"plugin_root=None 默认（Step1）纯净空 agents_dir 应 missing（7 agent 缺·既有行为）·实际 {r['status']}"
    )
    # 2) detail 含 agents_missing（Step1 标识·确认未进 Step2 分支·W19 零破坏）
    assert "agents_missing" in r["detail"], (
        f"plugin_root=None 应走 Step1 旧逻辑（detail 含 agents_missing·非 native_step2）·实际 {r['detail']!r}"
    )


# ═════════════════════════════════════════════════════════════════════════════
# EDGE-2 扫调用点（check/repair 半迁移一致性·真集成 run_repair 主路径不崩·报需补 plugin）
#   依据任务扫调用点①：半迁移态 check 报 missing → run_repair 进 repairable 分支 →
#   repair Step2 只删残留不 cp → 复检仍 missing（plugin 还缺）→ ph missing → all_ok=False
#   报「需补 plugin」（不崩·报清楚）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round3_edge2_half_migration_run_repair_mainpath_reports_need_plugin_no_crash(
        tmp_path, monkeypatch):
    """EDGE-2 扫调用点：半迁移态经 run_repair 主路径 → all_ok=False 报「需补 plugin」·不崩。

    扫调用点①真集成：check 报 missing（EDGE-2）→ run_repair L2429 ph!=ok → L2430 repairable
    → repair_prompts_hook Step2（半迁移·删残留不 cp·返回 ok）→ L2440 真复检 check（plugin 还缺
    rfc-trio → 仍 missing·EDGE-2）→ ph=missing → 复检 stage/deleted 回填 → results.append(ph)。
    全链路不崩 + ph status=missing（报清楚需补 plugin·非静默假绿）。

    隔离 fake HOME + SKY_AGENTS_TARGET（host 零接触）；plugin_root 注入半迁移 plugin。

    独立断言（⛔ 禁 assert A or B）：
      1) run_repair 正常返回 list（不抛异常·不崩）
      2) prompts_hook 项 status == "missing"（复检仍 missing·plugin 缺 rfc-trio·报清楚）
      3) all(status==ok for ...) == False（消假绿·半迁移未完成应 all_ok False → main rc=1）
      4) prompts_hook detail 含 plugin 缺原生信号（指明需补 plugin/agents/·人工据此动作）
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")  # 防身份登记交互阻塞
    agents_dir = iso_home / ".claude" / "agents"
    agents_dir.mkdir(parents=True)  # 纯净空（删除侧无残留）
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_dir))
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False  # 前置：使用态

    plugin_root = tmp_path / "plugin_half"
    _seed_native_plugin(plugin_root, SEVEN_CORE)  # 半迁移：只迁 7 核心·缺 extra

    # run_repair 主路径（传半迁移 plugin_root → Step2·check 报 missing → repair 删残留不 cp → 复检仍 missing）
    results = ec.run_repair(biz, plugin_root=plugin_root)

    # 1) 正常返回 list（不崩）
    assert isinstance(results, list), "run_repair 半迁移态应正常返回 list（不崩）"
    by_item = {r["item"]: r for r in results}
    ph = by_item.get("prompts_hook")
    assert ph is not None, "run_repair 结果应含 prompts_hook 项"

    # 2) status missing（复检仍 missing·plugin 缺 rfc-trio·报清楚）
    assert ph["status"] == "missing", (
        f"半迁移态主路径 prompts_hook 应 missing（复检仍缺 rfc-trio·报需补 plugin）·实际 {ph['status']}"
    )
    # 3) all_ok False（消假绿·半迁移未完成）
    all_ok = all(r["status"] == "ok" for r in results)
    assert all_ok is False, (
        "半迁移态（plugin 缺 rfc-trio·未完成）应 all_ok=False（消假绿·main rc=1 报需补 plugin）"
    )
    # 4) detail 含 plugin 缺原生信号（人工据此补 plugin/agents/）
    assert "plugin" in ph["detail"], (
        f"prompts_hook detail 应含 plugin 缺原生信号（指明需补 plugin/agents/）·实际 detail={ph['detail']!r}"
    )


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
