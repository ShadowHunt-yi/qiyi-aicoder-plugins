"""W20-round2 簇 B（F1）— check 模式 rc=1 误报（check 侧 Step2 语义适配·与簇 A repair 对称）。

Reviewer×3 抓的真问题 · 主 agent triage 读码核实后 Sky 拍板修。
机械绑 dev/contract.yaml W20-S2-AC10（check 侧 Step2 语义适配）+ §4.1 stage_split_step2。
⛔ 不解读 RFC 散文，只绑可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh

═══════════════════════════════════════════════════════════════════════════════
缺陷（round3 不对称遗漏·major-migration-callsite-sweep）：
  run_check（L2226）签名无 plugin_root·L2244 check_prompts_hook 不传·main check-only
  L2533 run_check(pr) 不传 → Step2 使用态 check 走 Step1 语义查「7 agent 在 agents_dir」
  → 报 missing → all_ok=false → rc=1 误报（实际 agent 走 plugin 级正常·应 ok）。
  repair 侧 main L2540 已传 SKILL_ROOT.parent.parent·check 侧漏（check/repair 不对称）。

修法：run_check 加 plugin_root=None（W19 零破坏）+ L2244 check_prompts_hook 传 plugin_root
  + main check-only run_check(pr, plugin_root=SKILL_ROOT.parent.parent)（与 repair 侧同解析点）。
═══════════════════════════════════════════════════════════════════════════════

被测对象（checks/qiyi_env_check.py · 扩展非重写 · ⛔ 严禁同名 stub 覆盖既有函数）：
  - run_check（簇 B 改：加 plugin_root=None·透传 check_prompts_hook）
  - main check-only 分支（簇 B 改：run_check 传真实 plugin 根 SKILL_ROOT.parent.parent）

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
  ⛔ 禁动真实 ~/.claude/·check 模式只读不改）/ 跨平台 Path.home() 零硬编码。
"""
from __future__ import annotations

import importlib.util
import inspect
import json
import sys
from pathlib import Path

import pytest

# tests/W20-round2/ → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
# 真实 plugin 根 = SKILL_ROOT.parent.parent（W20-S1 已迁入 10 agent → 含原生 agents/）
REAL_PLUGIN_ROOT = SKILL_ROOT.parent.parent

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w20r2_clusterB", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


TEMPLATES_PACK = SKILL_ROOT / "templates" / "pack"


def _seed_step2_check_env(tmp_path, monkeypatch, fully_green=False):
    """隔离 fake HOME + SKY_AGENTS_TARGET（空 agents·Step2 纯净态）+ 使用态业务项目根。

    fully_green=True 时把 check 其它 5 项（CLAUDE.md / BMAD / pack / dev_skeleton /
    global_identity）一并播种到 ok，使 rc==0 成为「prompts_hook 不再误报 missing」的真实
    端到端证明（rc 反映整环境 all_ok·非单 prompts_hook）；fully_green=False 仅最小隔离
    （用于只断言 prompts_hook 维度的反例/护栏测试）。

    返回 (biz_root, agents_dir)：agents_dir 为空（Step2 正确态·无本 skill 残留）。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")
    agents_dir = iso_home / ".claude" / "agents"
    agents_dir.mkdir(parents=True)  # 空（Step2 无残留正确态）
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_dir))
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False  # 前置：使用态

    if fully_green:
        # ① 全局 CLAUDE.md 含「场景分流」（check_claude_md global_ok）
        (iso_home / ".claude" / "CLAUDE.md").write_text(
            "# 用户全局\n## 场景分流 铁律段\n", encoding="utf-8")
        # ② 项目 CLAUDE.md 含 §3 封条块==源（check_claude_md 业务项目侧改封条块判据·bugfix #1·
        #    对齐 converge 覆盖收敛·真实业务项目 §3 是 converge 装的带封条·非手拼关键词）
        _cmd_block = (SKILL_ROOT / "templates" / "claude-md-block.md").read_text(
            encoding="utf-8").rstrip("\n")
        (biz / "CLAUDE.md").write_text(
            "# 项目\n\n" + _cmd_block + "\n", encoding="utf-8")
        # F4 加固（对抗评审）：前置断言封条块==源（synced）·源块被破坏时失败定位到 fixture
        #   而非污染下方 prompts_hook 的 rc==0 断言（消隐式耦合误导性失败）
        assert ec._claude_md_section_synced(biz) == "synced"
        # ③ fake BMAD skill（check_bmad ok·第三方不自动装·播种探测 ok）
        bmad = iso_home / ".claude" / "skills" / "bmad-create-prd"
        bmad.mkdir(parents=True, exist_ok=True)
        (bmad / "SKILL.md").write_text("# fake bmad skill", encoding="utf-8")
        # ④ pack：W26-S1 P25/DR1 退役——业务项目正确态 = **无 .sky/pack/ 副本**（读 plugin 正本）。
        #   退役前是「装 .sky/pack 字节级==templates/pack 让 check ok」·退役后「不装副本=check ok」。
        #   不建 biz/.sky/pack（check_pack 业务项目无存量副本 → ok·退役正确态）。
        # ⑤ dev/ 骨架（check_dev_skeleton ok·staging/rfc-preview/subagent-share 三子目录）
        for sub in ("staging", "rfc-preview", "subagent-share"):
            (biz / "dev" / sub).mkdir(parents=True, exist_ok=True)
        # ⑥ W22-S1（F3-B）：装真实 ship-gate（check 模式不 repair·F3-B 后 prompts_hook ok 需 ship-gate
        #    健康·否则 _merge_ship_gate_into 降级 broken → rc=1·补齐 fully_green 第 6 维度）
        scripts = iso_home / ".claude" / "scripts"
        scripts.mkdir(parents=True, exist_ok=True)
        (scripts / "qiyi-ship-gate.py").write_text(
            (SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py").read_text(encoding="utf-8"),
            encoding="utf-8")
        # global_identity 软项恒 ok（无需播种）
    return biz, agents_dir


# ═════════════════════════════════════════════════════════════════════════════
# 簇 B — main --mode check 在 Step2 纯净态 → prompts_hook ok + rc=0（非 missing + rc=1）
#   左移自检前提：run_check 不传 plugin_root → check_prompts_hook None → STAGE_USAGE_STEP1
#   → 查 7 missing → status=missing → all_ok=false → rc=1 → RED（assert rc==0 失败）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round2_clusterB_check_mode_step2_empty_agents_is_ok_rc0(tmp_path, monkeypatch, capsys):
    """簇 B：main --mode check 在 Step2（agents 空·plugin 有原生）→ prompts_hook ok + rc=0。

    独立断言（⛔ 禁 assert A or B）：
      1) prompts_hook 项 status=ok（Step2 无残留=正确态·非 Step1「查 7 missing」误报）
      2) main 退出码 rc=0（消 round2 check 侧 rc=1 误报根因）
      3) prompts_hook detail 含 native_step2 标识（确认 check 侧走对 Step2 分支·非空转 Step1）

    反例（fail·round1 check 侧）：run_check 不传 plugin_root → STAGE_USAGE_STEP1 → 查 7 missing
      → status=missing → rc=1 → 断言 1/2 红（抓 check 侧 Step2 误报根因）。

    ⚠️ fully_green 播种其它 5 项 check 到 ok，使 rc==0 成为「prompts_hook 不再误报」的真实
    端到端证明（rc 反映整环境 all_ok）；改前即便其它 5 项全绿·prompts_hook 误报 missing 仍 rc=1。
    """
    biz, agents_dir = _seed_step2_check_env(tmp_path, monkeypatch, fully_green=True)

    monkeypatch.setattr(sys, "argv",
                        ["qiyi_env_check.py", "--mode", "check",
                         "--project-root", str(biz)])
    rc = ec.main()
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    by_item = {c["item"]: c for c in out["checks"]}

    ph = by_item.get("prompts_hook")
    assert ph is not None, "main check checks 应含 prompts_hook 项"
    # 1) Step2 无残留 → status=ok（非 Step1 查 7 missing）
    assert ph["status"] == "ok", (
        f"Step2 纯净（agents 空）check 模式 prompts_hook 应 ok（无残留=正确态）·实际 {ph['status']}"
        "（round1 check 侧不传 plugin_root → Step1 查 7 missing → missing 误报）"
    )
    # 2) rc=0（消 check 侧 rc=1 误报根因）
    assert rc == 0, (
        f"Step2 纯净 check 模式 main rc 应为 0·实际 {rc}（round1 check 侧 Step1 语义 → missing → rc=1 误报）"
    )
    # 3) detail 含 native_step2 标识（确认 check 侧走对 Step2 分支）
    assert ec.STAGE_NATIVE_STEP2 in ph["detail"], (
        "check 模式 Step2 形态 prompts_hook detail 应含 native_step2 标识（确认 check 侧走对分支·非 Step1 空转）"
    )


def test_w20_round2_clusterB_check_mode_step2_with_residual_reports_missing(tmp_path, monkeypatch, capsys):
    """簇 B 反例闭合：main --mode check 在 Step2 但 agents 有残留 → 报 missing（check 只读·不删）。

    Step2 形态有残留 = 遮蔽 plugin 级 → check 报 missing（待清·repairable）；但 check 模式
    零写入——不删残留（残留仍在·只报不动手·与 run_check「零写入」铁律一致）。

    独立断言（⛔ 禁 assert A or B）：
      1) prompts_hook status=missing（残留遮蔽 → 报待清）
      2) 残留文件仍在（check 模式零写入·不删·只报）
      3) main rc=1（有缺需关注）
    """
    biz, agents_dir = _seed_step2_check_env(tmp_path, monkeypatch)
    (agents_dir / "qiyi-planner.md").write_text("# 残留遮蔽副本\n", encoding="utf-8")

    monkeypatch.setattr(sys, "argv",
                        ["qiyi_env_check.py", "--mode", "check",
                         "--project-root", str(biz)])
    rc = ec.main()
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    by_item = {c["item"]: c for c in out["checks"]}
    ph = by_item.get("prompts_hook")
    assert ph is not None, "main check checks 应含 prompts_hook 项"

    # 1) 残留遮蔽 → status=missing（待清）
    assert ph["status"] == "missing", (
        f"Step2 有残留 check 应报 missing（遮蔽 plugin 级·待清）·实际 {ph['status']}"
    )
    # 2) check 模式零写入（残留不删·只报）
    assert (agents_dir / "qiyi-planner.md").exists(), (
        "check 模式零写入：残留 qiyi-planner.md 应仍在（只报不删·与 run_check 只读铁律一致）"
    )
    # 3) rc=1
    assert rc == 1, f"Step2 有残留 check 模式 main rc 应为 1（有缺需关注）·实际 {rc}"


# ═════════════════════════════════════════════════════════════════════════════
# 簇 B 护栏 — run_check 签名 + W19 零破坏（不传 plugin_root → Step1·既有 check 行为不变）
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round2_clusterB_run_check_signature_has_plugin_root_default_none():
    """护栏：run_check 签名含 plugin_root 参数且默认 None（W19 零破坏铁律·与 repair 侧对称）。

    独立断言（⛔ 禁 assert A or B）：
      1) run_check 签名含 plugin_root 参数
      2) plugin_root 默认为 None（W19 既有 run_check(pr) 调法不传 → Step1·零破坏）
    """
    sig = inspect.signature(ec.run_check)
    assert "plugin_root" in sig.parameters, (
        "run_check 应加 plugin_root 参数（簇 B check 侧 Step2 适配·与 run_repair 对称）"
    )
    assert sig.parameters["plugin_root"].default is None, (
        "run_check 的 plugin_root 默认必须 None（W19 零破坏铁律·既有 run_check(pr) 不传 → Step1）"
    )


def test_w20_round2_clusterB_run_check_default_none_use_mode_step1(tmp_path, monkeypatch):
    """护栏：run_check 不传 plugin_root（默认 None）→ 使用态走 Step1 语义（查 7 missing·W19 零破坏）。

    ⚠️ 与 main 主路径对照——main check-only 传真实 plugin 根走 Step2；本测试不传 plugin_root
    （W19 既有 run_check(pr) 同款调法）→ 默认 None → STAGE_USAGE_STEP1 → 查 7 agent missing
    （agents 空 → missing）。锁死「默认 None → Step1」作护栏（⛔ 禁默认自动解析真实 plugin_root）。

    独立断言（⛔ 禁 assert A or B）：
      1) 不传 plugin_root（默认 None）使用态 Step1 语义 → agents 空 → prompts_hook status=missing
      2) detail 不含 native_step2 标识（确认走 Step1 非 Step2·默认 None 不误走 Step2）
    """
    biz, agents_dir = _seed_step2_check_env(tmp_path, monkeypatch)

    # 不传 plugin_root（W19 既有 run_check(pr) 同款调法）→ 默认 None → Step1
    results = ec.run_check(biz)
    by_item = {r["item"]: r for r in results}
    ph = by_item.get("prompts_hook")
    assert ph is not None, "run_check 结果应含 prompts_hook 项"

    # 1) 默认 None → Step1 语义 → agents 空 → missing（W19 既有行为·零破坏）
    assert ph["status"] == "missing", (
        f"run_check 不传 plugin_root（默认 None）使用态走 Step1·agents 空 → missing·实际 {ph['status']}"
        "（W19 零破坏：默认 None 仍 Step1 查 7 missing）"
    )
    # 2) 不含 native_step2 标识（确认默认 None 走 Step1·不误走 Step2）
    assert ec.STAGE_NATIVE_STEP2 not in ph["detail"], (
        "run_check 默认 None 应走 Step1（detail 不含 native_step2 标识）·⛔ 禁默认自动解析真实 plugin_root"
    )


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
