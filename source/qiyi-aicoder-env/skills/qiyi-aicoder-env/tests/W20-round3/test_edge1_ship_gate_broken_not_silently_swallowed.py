"""W20-round3 EDGE-1 — ship-gate broken 静默吞·消假绿（round2 簇 A 引入的新洞）。

round2 复检路 3 抓的 round2 簇 A 引入新洞 · 主 agent triage 读码核实后 Sky 拍板 round3 修。
机械绑 dev/contract.yaml W20-S2（stage_split_step2 + fail_closed）+ §8 风险表 fail-closed 精神。
⛔ 不解读 RFC 散文，只绑可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh

═══════════════════════════════════════════════════════════════════════════════
缺陷（round2 簇 A 引入·broken 静默吞·消假绿）：
  run_repair（L2428）无条件 `sg = repair_ship_gate(...)`。纯净 Step2 ok 态（ph["status"]=="ok"·
  ~/.claude/agents/ 无残留 = Step2 正确态·check_prompts_hook 返回 ok）+ ship-gate 模板缺失
  （sg = repair_ship_gate 返回 status=broken·无 repaired 键·L1362-1364）→
    L2429 `if ph["status"] != "ok"` False（跳过修复块）→
    L2475 `elif sg.get("repaired") and "repaired" not in ph`：sg.get("repaired")=None → elif False
    → sg(broken) **丢弃**·既不并入 ph 也不触发任何信号 →
    L2486 results.append(ph) 只 ph(ok) → all_ok=all(status==ok)=True → **假绿**
    （ship-gate hook 没装·门禁地基缺失·但 main rc=0 无任何异常信号）。

修法（L2471-2478 区补 broken 分支·归并进 prompts_hook 维度不新增 check 项）：
  纯净 ok 态 sg["status"]=="broken" 时把 broken 信号合并进 ph——ph 降为 broken status +
  detail 追加 sg broken 信号 + repairable=False → all_ok 捕获 broken → all_ok=False
  （fail-closed 红灯·非静默·与「模板缺失 broken」同模式·用户看到 ship-gate 装不了的异常信号）。
  ⚠️ 零破坏：ph!=ok 路径（L2429-2470）+ sg.repaired 正常并入（L2475-2478）行为不变·只补 broken 分支。
═══════════════════════════════════════════════════════════════════════════════

被测对象（checks/qiyi_env_check.py · 扩展非重写 · ⛔ 严禁同名 stub 覆盖既有函数）：
  - run_repair（EDGE-1 改：纯净 Step2 ok 态 sg broken 不静默吞·并入 ph → all_ok=False）
  - main（经 run_repair 主路径·真实 plugin 根 → Step2·sg broken → rc=1 非假绿 rc=0）

mock 边界镜像 contract.api_schemas.qiyi_env_check_cli 全字段（禁省）：
  - args：--mode {check,repair,establish,auto-heal,redetect-project-kind} / --check-only /
    --consent-global-ironlaw / --project-root PATH
  - exit_code：0=全 ok / 1=有缺需关注（本测试核心：broken → 1 非假绿 0）
  - stage_split_step2 三态：dev_mode / usage_step1_copy_mode / usage_step2_native
  - residual_delete_whitelist：basis / forbidden / spared
  - fail_closed：plugin 路径解析失败 → 只报告不删（本测试同精神：broken 不静默·红灯）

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

# tests/W20-round3/ → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/·同既有惯例）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
# 真实 plugin 根 = SKILL_ROOT.parent.parent（W20-S1 已迁入 10 agent → 含原生 agents/·STAGE_NATIVE_STEP2）
REAL_PLUGIN_ROOT = SKILL_ROOT.parent.parent

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w20r3_edge1", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


def _seed_pure_step2_env(tmp_path, monkeypatch):
    """隔离 fake HOME + SKY_AGENTS_TARGET（host 零接触）+ 使用态业务项目根（is_self_repo=False）。

    纯净 Step2 形态：agents_dir 空（无残留 = Step2 正确态·check_prompts_hook 返回 ok）。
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


def _force_ship_gate_template_missing(tmp_path, monkeypatch):
    """monkeypatch 模块级 SHIP_GATE_TEMPLATE 指向不存在路径 → repair_ship_gate 返回 broken。

    run_repair L2428 调 repair_ship_gate(gate_target=...) 不传 template_src → 用模块级
    SHIP_GATE_TEMPLATE（L900）。指向缺失路径 → repair_ship_gate L1360 `if not tmpl.exists()`
    → 返回 _item("prompts_hook", "broken", ...·repairable=False·无 repaired 键·L1362-1364)。
    模拟「skill 发布集不完整·ship-gate 模板缺失」真实异常态。
    """
    missing_tmpl = tmp_path / "nonexistent" / "qiyi-ship-gate.py"
    assert not missing_tmpl.exists()  # 前置：模板确缺
    monkeypatch.setattr(ec, "SHIP_GATE_TEMPLATE", missing_tmpl)
    return missing_tmpl


# ═════════════════════════════════════════════════════════════════════════════
# EDGE-1 — 纯净 Step2 ok 态 + ship-gate 模板缺失（broken）→ broken 不静默吞·all_ok=False
#   左移自检前提：现状 L2475 `elif sg.get("repaired") and ...`：sg broken 无 repaired 键
#   → elif False → sg 丢弃 → results 只 ph(ok) → all_ok=True → RED（assert all_ok=False 失败）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round3_edge1_pure_step2_ship_gate_broken_surfaces_in_run_repair(
        tmp_path, monkeypatch):
    """EDGE-1：纯净 Step2（agents 空·ph=ok）+ ship-gate broken（模板缺）→ broken 信号浮出 results。

    前置形态：使用态 + 真实 plugin 有原生 agents/（STAGE_NATIVE_STEP2）+ ~/.claude/agents/ 空
    （Step2 正确态·check_prompts_hook 返回 ok）+ ship-gate 模板缺失（repair_ship_gate 返回 broken）。

    独立断言（⛔ 禁 assert A or B）：
      1) prompts_hook 项 status == "broken"（broken 信号浮出·非被静默吞为 ok）
      2) all(status == "ok" for ...) == False（消假绿·any broken → all_ok False·与 main rc=1 同源）
      3) prompts_hook detail 含 ship-gate 模板缺失/broken 异常信号（用户可见装不了的原因）

    反例（fail·round2 簇 A 引入）：L2475 elif sg.get("repaired") None → sg broken 丢弃
      → results 只 ph(ok) → 断言 1 红（status=ok 非 broken）·断言 2 红（all_ok=True 假绿）。
    """
    biz, agents_dir, gate_path = _seed_pure_step2_env(tmp_path, monkeypatch)
    _force_ship_gate_template_missing(tmp_path, monkeypatch)

    # 经 run_repair 主路径（传真实 plugin 根 → Step2）·纯净 ph=ok·sg broken（模板缺）
    results = ec.run_repair(biz, plugin_root=REAL_PLUGIN_ROOT)
    by_item = {r["item"]: r for r in results}

    ph = by_item.get("prompts_hook")
    assert ph is not None, "run_repair 结果应含 prompts_hook 项"

    # 1) broken 信号浮出（非静默吞为 ok）
    assert ph["status"] == "broken", (
        "纯净 Step2 + ship-gate 模板缺失（broken）应让 prompts_hook 项 status=broken"
        f"（round2 簇 A：sg broken 无 repaired 键 → L2475 elif False → 丢弃 → 假报 ok）·实际 {ph['status']}"
    )
    # 2) 消假绿：any broken → all_ok False（与 main rc=1 同源 all(status==ok)）
    all_ok = all(r["status"] == "ok" for r in results)
    assert all_ok is False, (
        "ship-gate broken（地基门禁装不了）应让 all_ok=False（消假绿·fail-closed 红灯）"
        "·round2 簇 A 丢弃 broken → all_ok=True 假绿（地基缺失却无信号）"
    )
    # 3) detail 含 ship-gate 装不了的异常信号（用户可见原因）
    assert "ship-gate" in ph["detail"], (
        f"prompts_hook detail 应含 ship-gate 异常信号（用户可见装不了原因）·实际 detail={ph['detail']!r}"
    )


def test_w20_round3_edge1_pure_step2_ship_gate_broken_main_rc_nonzero(
        tmp_path, monkeypatch, capsys):
    """EDGE-1 主路径闭环：真 main()（--mode auto-heal）纯净 Step2 + ship-gate broken → rc=1 非假绿 0。

    ⚠️ 测真主路径 main → run_repair（传真实 plugin 根）→ sg broken 不静默吞 → all_ok=False → rc=1。
    （round2 簇 A：sg broken 丢弃 → main checks 只 ph(ok) → all_ok=True → rc=0 假绿·地基缺失无信号）。

    独立断言（⛔ 禁 assert A or B）：
      1) main 退出码 == 1（broken → 1·非假绿 0·exit_code 契约：1=有缺需关注）
      2) out["all_ok"] == False（消假绿·json 回执也反映 broken）
      3) main checks 的 prompts_hook 项 status == "broken"（端到端·非靠注入·真主路径浮出）
    """
    biz, agents_dir, gate_path = _seed_pure_step2_env(tmp_path, monkeypatch)
    _force_ship_gate_template_missing(tmp_path, monkeypatch)

    monkeypatch.setattr(sys, "argv",
                        ["qiyi_env_check.py", "--mode", "auto-heal",
                         "--project-root", str(biz)])
    rc = ec.main()
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    by_item = {c["item"]: c for c in out["checks"]}

    # 1) rc == 1（broken → 有缺需关注·非假绿 0）
    assert rc == 1, (
        "main 纯净 Step2 + ship-gate broken 主路径应 rc=1（exit_code 契约 1=有缺需关注）"
        "·round2 簇 A 丢弃 broken → rc=0 假绿（地基门禁缺失却退 0）"
    )
    # 2) all_ok == False（json 回执反映 broken）
    assert out["all_ok"] is False, (
        "main json 回执 all_ok 应 False（ship-gate broken·消假绿）"
    )
    # 3) prompts_hook 项 status == broken（端到端真主路径浮出·非注入）
    ph = by_item.get("prompts_hook")
    assert ph is not None, "main checks 应含 prompts_hook 项"
    assert ph["status"] == "broken", (
        f"main checks prompts_hook 应 broken（端到端·sg broken 真主路径浮出）·实际 {ph['status']}"
    )


# ═════════════════════════════════════════════════════════════════════════════
# EDGE-1 护栏 — 修法零破坏：既有「sg.repaired 正常并入」「ph!=ok 路径」行为不变
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round3_edge1_pure_step2_ship_gate_repaired_still_merges_unchanged(
        tmp_path, monkeypatch):
    """护栏：纯净 Step2 ok 态 + ship-gate 真落位（sg.repaired 有值）→ repaired 仍并入 ph（不破坏既有）。

    EDGE-1 只补 broken 分支·L2475-2478「sg.repaired and repaired not in ph → 并入」既有路径不变。
    前置：模板**存在**（默认 SHIP_GATE_TEMPLATE 真实·不 monkeypatch 缺失）+ gate 缺 → repair_ship_gate
    真落位 → sg["repaired"] 有值 → 纯净 ok 态 ph 补 sg["repaired"]（既有 W20-round2 簇 A 行为）。

    独立断言（⛔ 禁 assert A or B）：
      1) prompts_hook 项 status == "ok"（纯净 Step2 正确态·ship-gate 落位后仍 ok·非误判 broken）
      2) prompts_hook 项含 repaired 键（sg.repaired 并入 ph·既有 L2476 行为不变）
      3) ship-gate hook 被装（gate 文件 exists·repair_ship_gate 真落位）
    """
    biz, agents_dir, gate_path = _seed_pure_step2_env(tmp_path, monkeypatch)
    assert not gate_path.exists()  # 前置：gate 缺·模板存在（不 monkeypatch 缺失）→ 真落位

    results = ec.run_repair(biz, plugin_root=REAL_PLUGIN_ROOT)
    by_item = {r["item"]: r for r in results}
    ph = by_item.get("prompts_hook")
    assert ph is not None, "run_repair 结果应含 prompts_hook 项"

    # 1) status ok（纯净 Step2·ship-gate 真落位后仍 ok·非误判 broken）
    assert ph["status"] == "ok", (
        f"纯净 Step2 + ship-gate 真落位应仍 ok（模板存在·非 broken）·实际 {ph['status']}"
    )
    # 2) repaired 并入 ph（既有 L2476 行为不变·EDGE-1 不破坏）
    assert "repaired" in ph, (
        "ship-gate 真落位（sg.repaired）应并入 ph 的 repaired 键（既有簇 A 行为·EDGE-1 零破坏）"
    )
    # 3) gate 被装
    assert gate_path.exists(), "ship-gate hook 应被装（repair_ship_gate 真落位）"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
