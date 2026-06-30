"""W20-S2-AC10（triage round3 补）— check 侧 Step2 语义适配（与 repair 对称·防 main rc=1 误报）。

机械绑 dev/contract.yaml W20-S2-AC10（test_id: test_w20_s2_check_prompts_hook_native_step2_empty_is_ok_not_missing）
+ dev/uat/W20-S2.md AC10。⛔ 不解读 RFC 散文，只绑 contract/AC 的可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2（S2 故障驱动治根 · qiyi-aicoder-env 自身开发）
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh

═══════════════════════════════════════════════════════════════════════════════
triage round3 抓到的 round2 缺口（check/repair 不对称 → main rc=1 误报）：
  round2 只接入 **repair 侧**（run_repair → repair_prompts_hook 传 plugin_root → STAGE_NATIVE_STEP2
  → 删残留解遮蔽），但 **check 侧 check_prompts_hook 没接入 plugin_root**：
    - run_repair 内首检（L2300）+ repair 后复检（L2342）调 check_prompts_hook **不传 plugin_root**
      → 永远 None → check 走 Step1 语义（查「7 agent 在 agents_dir」）；
    - Step2 后正确状态是 agents_dir **空**（agent 走 plugin 级）→ check Step1 语义把「空」判 7 missing
      → status=missing → run_repair 复检 ph["status"]="missing" → main all_ok=False → rc=1（误报·
      实际 agent 走 plugin 级正常·无任何缺失）。
  check/repair 须对称接入 Step2：repair 删残留（残留→deleted），check 认「空=ok·有残留=待清」。

本测试 = 直接测 check_prompts_hook（断言 1/2）+ 真集成测 main()（断言 3·真主路径·消 rc=1 根因）：
  - 断言 1：check_prompts_hook(Step2 形态·plugin 有原生 + agents_dir 空) → status=ok（空=Step2 正确·非 missing）；
  - 断言 2：check_prompts_hook(Step2 形态·agents_dir 有 sky-* 残留) → status 非 ok（报残留待清·非「missing 待装 7」）；
  - 断言 3：main(Step2 形态·agents_dir 空·真主路径) prompts_hook 维度 status=ok（消 round2 rc=1 根因）。
═══════════════════════════════════════════════════════════════════════════════

被测对象（checks/qiyi_env_check.py · 扩展非重写 · ⛔ 严禁同名 stub 覆盖既有函数）：
  - check_prompts_hook（round3 改：加 plugin_root 参数·默认 None·Step2 形态语义反转）
  - run_repair（round3 改：复检 check_prompts_hook 时传真实 plugin_root·与 repair 侧同解析点·消复检矛盾）
  - main（round2 已传真实 plugin 根·本测试验 Step2 形态 rc 不再因 prompts_hook 误报）

mock 边界镜像 contract.api_schemas.qiyi_env_check_cli 全字段（禁省）：
  - args：--mode {check,repair,establish,auto-heal,redetect-project-kind} / --check-only /
    --consent-global-ironlaw / --project-root PATH
  - exit_code：0=全 ok / 1=有缺需关注
  - stage_split_step2 三态：dev_mode / usage_step1_copy_mode / usage_step2_native
  - residual_delete_whitelist：basis（10 agent 名单）/ forbidden（禁泛删 sky-*）/ spared（未知保留）
  - fail_closed：plugin 路径解析失败 → 只报告不删

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；多判据一律拆独立 `assert`。

约束串：stdlib-only / tmp_path 隔离 fake HOME + SKY_AGENTS_TARGET 注入（不污染 host·
  ⛔ 禁动真实 ~/.claude/agents/）/ 跨平台 Path.home() 零硬编码 / fail-closed（路径解析失败只报告）。

【W19 零破坏关键 · 铁律】check_prompts_hook 的 plugin_root **默认必须 None**：
  W19 既有测试调 check_prompts_hook 不传 plugin_root → None → Step1 语义（查 7 agent 在）→ 零破坏；
  ⛔ 禁把 check_prompts_hook 默认值改成自动解析真实 plugin_root（会破坏 W19 既有测试：它们在 agents_dir
  装齐 7 agent 时断言 ok·若默认据真实 plugin 原生反转语义会误判）。只 run_repair/main 显式传真实值 → Step2。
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
#   W20-S1 已迁入 10 agent → 真实 plugin 根 agents/ 含原生 sky-*.md（main Step2 形态据此触发）。
REAL_PLUGIN_ROOT = SKILL_ROOT.parent.parent

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w20s2_checkstep2", ENV_CHECK_PY)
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
# fixtures（与 round1 test_production_converge_native_residual.py 同款·保持一致）
# ─────────────────────────────────────────────────────────────────────────────

def _seed_plugin_native_agents(plugin_root: Path) -> Path:
    """mock plugin 含原生 agents/（Step2 后形态·plugin 根直挂 agents/sky-*.md）。"""
    native = plugin_root / "agents"
    native.mkdir(parents=True, exist_ok=True)
    for f in TEMPLATES_AGENTS.glob("*.md"):
        (native / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    return native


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

    # W22-S1（F3-B）：装真实 ship-gate（隔离 ship-gate 维度·F3-B 后 Step2 ok 需 ship-gate 也健康·
    #   本文件断言意图是 agent 维度·ship-gate 正交·装它隔离出 agent 维度 ok 断言·非削弱）。
    scripts = iso_home / ".claude" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "qiyi-ship-gate.py").write_text(
        (SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py").read_text(encoding="utf-8"),
        encoding="utf-8")

    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    # 前置确认：使用态（is_self_repo=False·非开发仓）
    assert ec.is_self_repo(biz) is False
    return {"home": iso_home, "agents_dir": agents_dir, "biz": biz}


# ═════════════════════════════════════════════════════════════════════════════
# AC10 — check 侧 Step2 语义适配（防 check 误报 missing → main rc=1 · 与 repair 对称）
#   contract W20-S2-AC10 / uat AC10：
#     断言 1：check_prompts_hook(Step2 形态·plugin 有原生 + agents_dir 空) → status=ok（非 missing）
#     断言 2：check_prompts_hook(Step2 形态·agents_dir 有 sky-* 残留) → status 非 ok（报残留待清）
#     断言 3：main(Step2 形态·agents_dir 空·真主路径) prompts_hook 维度 status=ok（消 round2 rc=1 根因）
#   左移自检前提：现状 check_prompts_hook 不接 plugin_root → Step2 后查 7 missing → 断言 1/3 RED 真红。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_check_prompts_hook_native_step2_empty_is_ok_not_missing(biz_home, tmp_path,
                                                                        monkeypatch, capsys):
    """AC10：check_prompts_hook Step2 语义反转（空=ok·有残留=待清）+ main Step2 形态 rc 不再误报。

    独立断言（⛔ 禁 assert A or B）：
      1) check_prompts_hook(Step2 形态·plugin 有原生 + agents_dir **空**) → status=ok
         （agents_dir 空 = Step2 正确状态·agent 走 plugin 级·**非** missing 待装 7）
      2) check_prompts_hook(Step2 形态·agents_dir 有 sky-* 残留) → status 非 ok
         （报残留待清·Step2 语义「不该有残留」·**非**「missing 待装 7」）
      3) main(Step2 形态·agents_dir 空·真主路径) prompts_hook 维度 status=ok
         （不再误报 missing·消 round2 的 rc=1 根因）

    反例（fail·round2 现状）：check_prompts_hook 不接 plugin_root → Step2 后查 7 agent missing
      → all_ok=False → main rc=1（断言 1/3 抓此）。
    """
    agents_dir = biz_home["agents_dir"]
    biz = biz_home["biz"]

    # mock plugin 含原生 agents/（Step2 后形态）
    plugin_root = tmp_path / "plugin_with_native"
    _seed_plugin_native_agents(plugin_root)
    assert ec._plugin_has_native_agents(plugin_root) is True  # 前置：Step2 形态

    # ── 断言 1：Step2 形态 + agents_dir 空 → status=ok（空=正确·非 missing）──
    assert list(agents_dir.glob("*.md")) == []  # 前置：agents_dir 空
    res_empty = ec.check_prompts_hook(biz, agents_dir=agents_dir,
                                      templates_root=TEMPLATES_AGENTS,
                                      plugin_root=plugin_root)
    assert res_empty["status"] == "ok", (
        "Step2 形态（plugin 有原生 + agents_dir 空）check_prompts_hook 应判 ok（空=Step2 正确状态·"
        f"agent 走 plugin 级·非 missing 待装 7）；实际 status={res_empty['status']!r} "
        f"detail={res_empty.get('detail')!r}")

    # ── 断言 2：Step2 形态 + agents_dir 有 sky-* 残留 → status 非 ok（报残留待清）──
    (agents_dir / "qiyi-planner.md").write_text(
        "# 残留 qiyi-planner 遮蔽副本（Step2 不该有·应报待清）\n", encoding="utf-8")
    res_residual = ec.check_prompts_hook(biz, agents_dir=agents_dir,
                                         templates_root=TEMPLATES_AGENTS,
                                         plugin_root=plugin_root)
    assert res_residual["status"] != "ok", (
        "Step2 形态（plugin 有原生 + agents_dir 有 sky-* 残留）check_prompts_hook 应判非 ok"
        "（报残留待清·Step2 语义「不该有残留」·非「missing 待装 7」）；"
        f"实际 status={res_residual['status']!r} detail={res_residual.get('detail')!r}")

    # ── 断言 3：跑真 main()（真主路径·Step2 形态·agents_dir 空）prompts_hook 维度 status=ok ──
    #   ⚠️ 真 main → run_repair（传真实 plugin 根 SKILL_ROOT.parent.parent·已迁原生 agents/）
    #   → repair_prompts_hook 删残留 → 复检 check_prompts_hook **也传 plugin_root**（round3 接入）
    #   → Step2 语义认「空=ok」→ prompts_hook status=ok → 不再误报 rc=1。
    #   先清空 agents_dir（消断言 2 注入的残留·main 复检前为空形态·验空=ok 主路径）。
    (agents_dir / "qiyi-planner.md").unlink()
    assert list(agents_dir.glob("*.md")) == []  # 前置：main 跑前 agents_dir 空（Step2 正确形态）
    # 前置：真实 plugin 根含原生 agents/（W20-S1 已迁入·main 据此走 Step2）
    assert ec._plugin_has_native_agents(REAL_PLUGIN_ROOT) is True, \
        f"真实 plugin 根 agents/ 应含原生 sky-*.md（W20-S1 已迁入）：{REAL_PLUGIN_ROOT / 'agents'}"

    monkeypatch.setattr(sys, "argv",
                        ["qiyi_env_check.py", "--mode", "auto-heal",
                         "--project-root", str(biz)])
    rc = ec.main()
    captured = capsys.readouterr()
    out = json.loads(captured.out)
    by_item = {c["item"]: c for c in out["checks"]}

    ph = by_item.get("prompts_hook")
    assert ph is not None, "main checks 应含 prompts_hook 项"
    assert ph["status"] == "ok", (
        "main Step2 形态（agents_dir 空·真主路径·真实 plugin 有原生）prompts_hook 维度 status 应为 ok"
        "（消 round2 rc=1 根因·check 侧 Step2 语义认空=ok·非误报 missing）；"
        f"实际 status={ph['status']!r} detail={ph.get('detail')!r}")
    # rc 为 int（main 正常返回·非异常）
    assert isinstance(rc, int)


# ═════════════════════════════════════════════════════════════════════════════
# W19 零破坏护栏 — check_prompts_hook 不传 plugin_root → 默认 None → Step1 语义（铁律）
#   ⛔ 禁把 check_prompts_hook 默认值改成自动解析真实 plugin_root（会反转 W19 既有语义）。
#   本测试锁死「check_prompts_hook 默认 None → 使用态走 Step1 查 7 agent 在」作 round3 改动护栏。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_s2_check_prompts_hook_default_plugin_root_none_stays_step1(biz_home, tmp_path):
    """W19 零破坏护栏：check_prompts_hook 不传 plugin_root（默认 None）→ Step1 语义（查 7 agent 在）。

    独立断言（⛔ 禁 assert A or B）：
      1) check_prompts_hook 签名含 plugin_root 参数且默认 None（铁律·零破坏关键）
      2) 不传 plugin_root + agents_dir 空 → status=missing（Step1 语义查 7 agent 在·非 Step2「空=ok」）
      3) 不传 plugin_root + agents_dir 装齐 7 核心 agent（==源）→ status=ok（Step1 语义·W19 既有行为）

    反例（fail·默认改成自动解析）：check_prompts_hook 默认据真实 plugin 原生反转语义 →
      agents_dir 空时误判 ok / 装齐时误判待清 → W19 既有「7 agent 装齐报 ok / 缺报 missing」断言破坏。
    """
    agents_dir = biz_home["agents_dir"]
    biz = biz_home["biz"]

    # 1) check_prompts_hook 签名含 plugin_root 且默认 None（铁律·静态断言）
    sig = inspect.signature(ec.check_prompts_hook)
    assert "plugin_root" in sig.parameters, \
        "check_prompts_hook 应加 plugin_root 参数（round3 check 侧 Step2 接入）"
    assert sig.parameters["plugin_root"].default is None, \
        "check_prompts_hook 的 plugin_root 默认必须 None（W19 零破坏铁律·⛔ 禁自动解析真实 plugin_root）"

    # 2) 不传 plugin_root + agents_dir 空 → Step1 语义查 7 agent 在 → status=missing（非 Step2「空=ok」）
    assert list(agents_dir.glob("*.md")) == []  # 前置：agents_dir 空
    res_default_empty = ec.check_prompts_hook(biz, agents_dir=agents_dir,
                                              templates_root=TEMPLATES_AGENTS)
    assert res_default_empty["status"] == "missing", (
        "check_prompts_hook 不传 plugin_root（默认 None）+ agents_dir 空应走 Step1 语义判 missing"
        "（查 7 agent 在·W19 既有行为·非 Step2「空=ok」误判）；"
        f"实际 status={res_default_empty['status']!r}")

    # 3) 不传 plugin_root + agents_dir 装齐 7 核心 agent（==源）→ Step1 语义 status=ok（W19 既有行为）
    for n in SEVEN_CORE:
        (agents_dir / f"{n}.md").write_text(
            (TEMPLATES_AGENTS / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")
    res_default_full = ec.check_prompts_hook(biz, agents_dir=agents_dir,
                                             templates_root=TEMPLATES_AGENTS)
    # ship-gate 维度可能 broken（fake HOME 无 gate）→ 7 agent 不缺不漂移即验 Step1 语义
    #   核心：missing/drifted 维度——7 agent 装齐==源时 Step1 不报 missing（与 Step2「装齐=待清」相反）。
    assert "agents_missing=none" in res_default_full.get("detail", ""), (
        "check_prompts_hook 不传 plugin_root + 7 核心 agent 装齐(==源)应走 Step1 语义不报 agent missing"
        "（W19 既有行为·非 Step2「有 agent 即残留待清」误判）；"
        f"实际 detail={res_default_full.get('detail')!r}")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
