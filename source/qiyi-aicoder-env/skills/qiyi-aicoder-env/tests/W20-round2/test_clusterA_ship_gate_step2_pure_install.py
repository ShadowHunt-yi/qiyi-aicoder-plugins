"""W20-round2 簇 A（HIGH-3）— ship-gate 纯净首装漏装（repair 侧 Step2 解耦）。

Reviewer×3 抓的真问题 · 主 agent triage 读码核实后 Sky 拍板修。
机械绑 dev/contract.yaml W20-S2（stage_split_step2 + repair 编排）+ §4.1。
⛔ 不解读 RFC 散文，只绑可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh

═══════════════════════════════════════════════════════════════════════════════
缺陷（round1 主路径漏装·major-migration-callsite-sweep）：
  qiyi_env_check.run_repair 把 repair_ship_gate（L2390）包在 `if ph["status"] != "ok":`
  （L2386）里。Step2 + 纯净环境（~/.claude/agents/ 无残留）→ check_prompts_hook 返回
  status=ok（无残留=Step2 正确态·L828-830）→ `ph["status"] != "ok"` False → ship-gate
  repair 整块跳过 → ship-gate hook 永不装。破坏「装环境即门禁就绪」契约。

修法（解耦·非删 ph 分支）：repair_ship_gate 从 ph["status"] 解耦——独立无条件调
  （repair_ship_gate 本身幂等：已存在合法 Python 头跳过·缺/corrupted 才装）；agent
  repair 仍按 ph["status"] != "ok" 触发。L2424-2431 else 分支（ph broken 且 agent 齐·
  仅 gate 缺）逻辑不破。
═══════════════════════════════════════════════════════════════════════════════

被测对象（checks/qiyi_env_check.py · 扩展非重写 · ⛔ 严禁同名 stub 覆盖既有函数）：
  - run_repair（簇 A 改：repair_ship_gate 从 ph["status"] 解耦·纯净 Step2 也装 gate）
  - main（经 run_repair 主路径·真实 plugin 根 SKILL_ROOT.parent.parent → Step2）

mock 边界镜像 contract.api_schemas.qiyi_env_check_cli 全字段（禁省）：
  - args：--mode {check,repair,establish,auto-heal,redetect-project-kind} / --check-only /
    --consent-global-ironlaw / --project-root PATH
  - exit_code：0=全 ok / 1=有缺需关注
  - stage_split_step2 三态：dev_mode / usage_step1_copy_mode / usage_step2_native
  - residual_delete_whitelist：basis / forbidden / spared
  - fail_closed：plugin 路径解析失败 → 只报告不删

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据一律拆独立 `assert`。

约束串：stdlib-only / tmp_path 隔离 fake HOME + SKY_AGENTS_TARGET 注入（host 零接触·
  ⛔ 禁动真实 ~/.claude/）/ 跨平台 Path.home() 零硬编码。
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

# tests/W20-round2/ → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/·同既有惯例）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
# 真实 plugin 根 = SKILL_ROOT.parent.parent（W20-S1 已迁入 10 agent → 含原生 agents/）
REAL_PLUGIN_ROOT = SKILL_ROOT.parent.parent
SHIP_GATE_TEMPLATE = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w20r2_clusterA", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


def _seed_use_mode_env(tmp_path, monkeypatch):
    """隔离 fake HOME + SKY_AGENTS_TARGET（host 零接触）+ 使用态业务项目根（is_self_repo=False）。

    返回 (biz_root, agents_dir, gate_path)：
      - biz_root：使用态业务项目根（非开发仓）；
      - agents_dir：fake ~/.claude/agents/（空·纯净 Step2 无残留态）；
      - gate_path：fake ~/.claude/scripts/qiyi-ship-gate.py（首装前不存在）。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")  # 防 register_global_identity 交互阻塞

    agents_dir = iso_home / ".claude" / "agents"
    agents_dir.mkdir(parents=True)  # 纯净：空 agents 目录（Step2 无残留态）
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_dir))

    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False  # 前置：使用态

    gate_path = iso_home / ".claude" / "scripts" / "qiyi-ship-gate.py"
    return biz, agents_dir, gate_path


# ═════════════════════════════════════════════════════════════════════════════
# 簇 A — 纯净 Step2（~/.claude/agents/ 无残留·check_prompts_hook ok）→ ship-gate 仍被装
#   左移自检前提：现状 repair_ship_gate 包在 if ph["status"] != "ok" 内·纯净 Step2 ph=ok
#   → 跳过 ship-gate repair → gate 不装 → RED（assert gate.exists() 失败）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round2_clusterA_pure_step2_no_residual_ship_gate_installed_via_run_repair(
        tmp_path, monkeypatch):
    """簇 A：纯净 Step2（agents 空·无残留）经 run_repair → ship-gate hook 被装（解耦 ph["status"]）。

    前置形态：使用态 + 真实 plugin 有原生 agents/（STAGE_NATIVE_STEP2）+ ~/.claude/agents/ 空
    （Step2 正确态·check_prompts_hook 返回 status=ok）+ ~/.claude/scripts/qiyi-ship-gate.py 缺。

    独立断言（⛔ 禁 assert A or B）：
      1) ship-gate hook 被装（gate 文件 exists·纯净 Step2 不再跳过 ship-gate repair）
      2) 装的 gate 内容 == 发布集精简版模板（repair_ship_gate 落位源·非空壳）
      3) prompts_hook 项 stage=native_step2（确认确实走 Step2·非 Step1 空转误判）

    反例（fail·round1）：repair_ship_gate 包在 if ph["status"]!="ok" 内 → 纯净 Step2 ph=ok
      → ship-gate repair 跳过 → gate 不存在 → 断言 1 红（抓「装环境即门禁就绪」契约破坏）。
    """
    biz, agents_dir, gate_path = _seed_use_mode_env(tmp_path, monkeypatch)
    assert not gate_path.exists()  # 前置：首装前 gate 缺

    # 经 run_repair 主路径（传真实 plugin 根 → Step2）·gate_target=None → _ship_gate() 走 fake HOME
    results = ec.run_repair(biz, plugin_root=REAL_PLUGIN_ROOT)
    by_item = {r["item"]: r for r in results}

    # 1) ship-gate hook 被装（纯净 Step2 不再跳过 ship-gate repair·契约：装环境即门禁就绪）
    assert gate_path.exists(), (
        "纯净 Step2（agents 空·check_prompts_hook ok）应仍装 ship-gate hook"
        f"（round1 包在 if ph!=ok 内则跳过·gate 缺·破坏门禁就绪契约）：{gate_path}"
    )
    # 2) 装的 gate == 发布集精简版模板（落位源·非空壳）
    assert gate_path.read_bytes() == SHIP_GATE_TEMPLATE.read_bytes(), (
        "装的 ship-gate 应字节级 == 发布集精简版模板（repair_ship_gate 落位源）"
    )
    # 3) prompts_hook 走 Step2（确认形态·非 Step1 空转）。
    #   纯净 ok 态 ph 来自初检 check_prompts_hook（Step2 分支·无残留=ok），其 detail 含
    #   stage=native_step2 标识（L826）；不另起 repair → 无独立 stage 键（既有 check 回执形状）。
    #   ∴ 以 detail 的 Step2 标识确认走对分支（不为满足测试给 check 加 stage 键改回执形状）。
    ph = by_item.get("prompts_hook")
    assert ph is not None, "run_repair 结果应含 prompts_hook 项"
    assert ec.STAGE_NATIVE_STEP2 in ph["detail"], (
        "纯净 Step2 prompts_hook detail 应含 native_step2 标识（确认确实走 Step2 分支·非 Step1 空转）"
    )


def test_w20_round2_clusterA_pure_step2_ship_gate_installed_via_main(tmp_path, monkeypatch, capsys):
    """簇 A 主路径闭环：真 main()（--mode auto-heal）纯净 Step2 → ship-gate 被装（端到端非注入）。

    ⚠️ 测真主路径 main → run_repair（传真实 plugin 根）→ repair_ship_gate 无条件装。

    独立断言（⛔ 禁 assert A or B）：
      1) gate 被装（main 主路径真装·非靠测试注入）
      2) main checks 的 prompts_hook 项 status=ok（Step2 纯净·无残留=ok）
      3) main 退出码为 int（正常返回·非异常）
    """
    biz, agents_dir, gate_path = _seed_use_mode_env(tmp_path, monkeypatch)
    assert not gate_path.exists()

    monkeypatch.setattr(sys, "argv",
                        ["qiyi_env_check.py", "--mode", "auto-heal",
                         "--project-root", str(biz)])
    rc = ec.main()
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    by_item = {c["item"]: c for c in out["checks"]}

    # 1) gate 被装（main 主路径·纯净 Step2 不跳过 ship-gate repair）
    assert gate_path.exists(), (
        "main 纯净 Step2 主路径应装 ship-gate hook（round1 跳过则 gate 缺）"
    )
    # 2) prompts_hook 项 status=ok（Step2 纯净·无残留）
    ph = by_item.get("prompts_hook")
    assert ph is not None, "main checks 应含 prompts_hook 项"
    assert ph["status"] == "ok", (
        f"纯净 Step2 prompts_hook 应 ok（无残留=Step2 正确态）·实际 {ph['status']}"
    )
    # 3) 退出码为 int
    assert isinstance(rc, int)


# ═════════════════════════════════════════════════════════════════════════════
# 簇 A 护栏 — 解耦后既有「残留 Step2」「Step1」路径仍各自正确（不被解耦破坏）
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round2_clusterA_step2_with_residual_still_deletes_and_installs_gate(
        tmp_path, monkeypatch):
    """护栏：Step2 有残留（ph!=ok）时——残留仍被删 + ship-gate 仍被装（解耦不丢原行为）。

    独立断言（⛔ 禁 assert A or B）：
      1) 残留 qiyi-planner.md 被删（Step2 删残留分支仍生效·ph["repairable"] 路径不破）
      2) ship-gate 仍被装（解耦后无条件装·有残留态也装）
    """
    biz, agents_dir, gate_path = _seed_use_mode_env(tmp_path, monkeypatch)
    # 注入残留（Step2 应删·ph 转 missing → ph["status"]!=ok）
    (agents_dir / "qiyi-planner.md").write_text("# 残留遮蔽副本\n", encoding="utf-8")

    results = ec.run_repair(biz, plugin_root=REAL_PLUGIN_ROOT)

    # 1) 残留被删（Step2 删残留分支生效）
    assert not (agents_dir / "qiyi-planner.md").exists(), (
        "Step2 有残留时 qiyi-planner.md 残留应被删（解耦不破坏删残留分支）"
    )
    # 2) ship-gate 仍被装
    assert gate_path.exists(), "Step2 有残留态 ship-gate 仍应被装（解耦后无条件装）"


def test_w20_round2_clusterA_step1_use_mode_still_installs_gate(tmp_path, monkeypatch):
    """护栏：Step1 使用态（不传 plugin_root → 默认 None → STAGE_USAGE_STEP1）ship-gate 仍被装。

    W19 零破坏：run_repair 不传 plugin_root → 走 Step1 copy → agent 装入（ph 可能 missing 后修）
    → ship-gate 一并装。验解耦在 Step1 路径同样保证装 gate（既有行为不丢）。

    独立断言（⛔ 禁 assert A or B）：
      1) Step1 分流（prompts_hook stage=usage_step1·不传 plugin_root 默认 None）
      2) ship-gate 被装（Step1 路径 ship-gate 装入不丢）
    """
    biz, agents_dir, gate_path = _seed_use_mode_env(tmp_path, monkeypatch)

    results = ec.run_repair(biz)  # 不传 plugin_root → 默认 None → Step1
    by_item = {r["item"]: r for r in results}
    ph = by_item.get("prompts_hook")
    assert ph is not None, "run_repair 结果应含 prompts_hook 项"

    # 1) Step1 分流（默认 None·W19 零破坏）
    assert ph.get("stage") == ec.STAGE_USAGE_STEP1, (
        "不传 plugin_root（默认 None）使用态应走 STAGE_USAGE_STEP1（W19 零破坏）"
    )
    # 2) ship-gate 被装（Step1 路径同样装 gate）
    assert gate_path.exists(), "Step1 使用态 ship-gate 应被装（解耦不丢既有装入行为）"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
