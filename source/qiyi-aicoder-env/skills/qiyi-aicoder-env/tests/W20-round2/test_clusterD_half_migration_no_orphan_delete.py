"""W20-round2 簇 D（HIGH-2）— 半迁移误删护栏（逐 agent 配对校验·有替身才删）。

Reviewer×3 抓的真问题 · 主 agent triage 读码核实后 Sky 拍板修。
机械绑 dev/contract.yaml residual_delete_whitelist + §8 风险（半迁移态）。
⛔ 不解读 RFC 散文，只绑可执行语义。

权威源：飞书 RFC v0.13《使用态漂移收敛》Step 2
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh

═══════════════════════════════════════════════════════════════════════════════
缺陷（半迁移误删·major-migration-callsite-sweep）：
  _plugin_has_native_agents（L411）用 any()（plugin 有任一 sky-*.md 即判 True）+
  _delete_residual_managed_agents（L465）**无条件删全 10 名单**·删前不校验 plugin 是否
  有该 agent 原生副本 → 半迁移态（plugin/agents/ 只 5 个 sky-*.md）触发 STAGE_NATIVE_STEP2
  → 删全局 10 → **未迁移的 5 个 agent 全局副本消失**（plugin 无原生 + 全局被删 = agent 全没）。

修法（逐 agent 配对校验·有替身才删）：_delete_residual_managed_agents 加 plugin_root 参数
  （默认 None = 保持旧全删·W19 零破坏：既有 test_w20_s2_delete_residual_managed_agents_whitelist_precise
  + selftest 直调不传 → 全删不变）；plugin_root 给定时只删「plugin/agents/{name}.md 存在」的
  agent 全局残留（有替身才删·无替身保留防消失）。生产 repair_prompts_hook 调用点传 plugin_root
  → 半迁移护栏在生产真生效（既有 W20-S2 测试 mock plugin 含全 10 原生 → 全删不变·零破坏）。
═══════════════════════════════════════════════════════════════════════════════

被测对象（checks/qiyi_env_check.py · 扩展非重写 · ⛔ 严禁同名 stub 覆盖既有函数）：
  - _delete_residual_managed_agents（簇 D 改：加 plugin_root·逐 agent 配对校验·有替身才删）
  - repair_prompts_hook（簇 D 改：L1091 调 _delete_residual_managed_agents 传 plugin_root）

mock 边界镜像 contract.api_schemas.qiyi_env_check_cli.residual_delete_whitelist 全字段（禁省）：
  - basis：受管 agent 绝对名单（AGENT_NAMES 7 + orchestrator + planner-reviewer·W27-S4 删 2 rfc 后 9）
  - forbidden：禁泛删 sky-* 前缀（别 skill / 用户自建保留）
  - spared：未知 sky-* / 别 skill / 用户自建一律保留不删
  + 簇 D 扩展：半迁移态 plugin 无该 agent 原生副本 → 该 agent 全局残留保留（无替身不删·防消失）

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据一律拆独立 `assert`。

约束串：stdlib-only / tmp_path 隔离 fake HOME + SKY_AGENTS_TARGET 注入（host 零接触·
  ⛔ 禁动真实 ~/.claude/）/ 跨平台 Path.home() 零硬编码。
"""
from __future__ import annotations

import importlib.util
import inspect
import sys
from pathlib import Path

import pytest

# tests/W20-round2/ → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w20r2_clusterD", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# 本 skill 管理的受管 agent 绝对名单（= AGENT_NAMES 7 核心 + extra）。
# W27-S4 适配：2 个 rfc agent 整族删·镜像名单与生产 MANAGED 删除态同步（现 9·
#   半迁移「未迁」样本同步改用现役受管 agent·原 rfc 名退出名单）。
SEVEN_CORE = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)
THREE_EXTRA = ("qiyi-orchestrator", "qiyi-planner-reviewer")
TEN_MANAGED = SEVEN_CORE + THREE_EXTRA

# 半迁移：plugin 只迁了这 5 个（有原生副本·有替身→可删全局残留）
MIGRATED_5 = ("qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
              "qiyi-reviewer-codereview")
# 未迁移：plugin 无原生副本（无替身→全局残留须保留·防消失·W27-S4 后 4 个）
UNMIGRATED_5 = ("qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
                "qiyi-orchestrator", "qiyi-planner-reviewer")


def _seed_half_migrated_plugin(plugin_root: Path, migrated) -> Path:
    """mock 半迁移 plugin：plugin/agents/ 只含 migrated 子集的 sky-*.md（其余未迁）。

    返回 plugin 原生 agents/ 目录路径。
    """
    native = plugin_root / "agents"
    native.mkdir(parents=True, exist_ok=True)
    for n in migrated:
        src = TEMPLATES_AGENTS / f"{n}.md"
        (native / f"{n}.md").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return native


# ═════════════════════════════════════════════════════════════════════════════
# 簇 D 叶子级 — _delete_residual_managed_agents 半迁移逐 agent 配对（有替身才删）
#   左移自检前提：现状无条件删全 10·不校验 plugin 替身 → 未迁 5 个全局残留被删 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round2_clusterD_delete_only_agents_with_plugin_native_counterpart(tmp_path):
    """簇 D：半迁移态 _delete_residual_managed_agents(plugin_root) 只删有 plugin 替身的 agent。

    前置：~/.claude/agents/ 有全 10 名单残留 + plugin/agents/ 只迁 5（MIGRATED_5）。
    独立断言（⛔ 禁 assert A or B）：
      1) 迁移的 5 个全局残留被删（有 plugin 替身·删之解遮蔽·逐项独立 assert）
      2) 未迁的 5 个全局残留保留（无 plugin 替身·删了 = agent 全没·逐项独立 assert）
      3) deleted 回执只含迁移的 5（粒度可观测·不含未迁 5）

    反例（fail·round1）：无条件删全 10 → 未迁 5 个被删 → 断言 2 红（抓半迁移 agent 消失）。
    """
    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    for n in TEN_MANAGED:
        (agents_dir / f"{n}.md").write_text(f"# {n} 残留\n", encoding="utf-8")
    plugin_root = tmp_path / "plugin_half"
    _seed_half_migrated_plugin(plugin_root, MIGRATED_5)

    deleted = ec._delete_residual_managed_agents(agents_dir, plugin_root=plugin_root)

    # 1) 迁移的 5 个有替身 → 删（逐项独立 assert）
    for n in MIGRATED_5:
        assert not (agents_dir / f"{n}.md").exists(), (
            f"{n} 有 plugin 替身·全局残留应被删解遮蔽"
        )
    # 2) 未迁的 5 个无替身 → 保留（删了 = agent 全没·逐项独立 assert）
    for n in UNMIGRATED_5:
        assert (agents_dir / f"{n}.md").exists(), (
            f"{n} 无 plugin 替身（plugin/agents/ 未迁）·全局残留须保留（删了=agent 消失·半迁移护栏）"
        )
    # 3) deleted 回执只含迁移 5（不含未迁 5）
    deleted_names = {Path(p).stem for p in deleted}
    for n in MIGRATED_5:
        assert n in deleted_names, f"deleted 回执应含迁移的 {n}"
    for n in UNMIGRATED_5:
        assert n not in deleted_names, f"deleted 回执不应含未迁的 {n}（无替身不删）"


def test_w20_round2_clusterD_default_none_still_deletes_all_ten(tmp_path):
    """护栏（W19 零破坏）：_delete_residual_managed_agents 不传 plugin_root（默认 None）→ 仍全删 10。

    ⚠️ 默认 None 保持旧全删行为——既有 test_w20_s2_delete_residual_managed_agents_whitelist_precise
    + selftest 直调不传 plugin_root → 全删 10 不变（零破坏）。半迁移护栏仅在显式传 plugin_root 时激活。

    独立断言（⛔ 禁 assert A or B）：
      1) plugin_root 默认 None（签名铁律）
      2) 不传 plugin_root → 10 名单全删（旧行为·逐项独立 assert）
      3) 别 skill / 用户自建仍保留（精确名单非泛删·零破坏）
    """
    sig = inspect.signature(ec._delete_residual_managed_agents)
    # 1) 签名含 plugin_root 且默认 None
    assert "plugin_root" in sig.parameters, "_delete_residual_managed_agents 应加 plugin_root 参数（半迁移护栏）"
    assert sig.parameters["plugin_root"].default is None, (
        "_delete_residual_managed_agents 的 plugin_root 默认必须 None（W19 零破坏·旧全删行为）"
    )

    agents_dir = tmp_path / "agents"
    agents_dir.mkdir()
    for n in TEN_MANAGED:
        (agents_dir / f"{n}.md").write_text(f"# {n} 残留\n", encoding="utf-8")
    (agents_dir / "sky-foo.md").write_text("# 别 skill\n", encoding="utf-8")
    (agents_dir / "sky-myown.md").write_text("# 用户自建\n", encoding="utf-8")

    deleted = ec._delete_residual_managed_agents(agents_dir)  # 不传 plugin_root → 默认 None

    # 2) 10 名单全删（默认 None 旧行为·逐项独立 assert）
    for n in TEN_MANAGED:
        assert not (agents_dir / f"{n}.md").exists(), f"{n}（默认 None 全删）残留应被删"
    # 3) 别 skill / 用户自建保留（精确名单非泛删）
    assert (agents_dir / "sky-foo.md").exists(), "别 skill sky-foo 保留（非泛删 sky-*）"
    assert (agents_dir / "sky-myown.md").exists(), "用户自建 sky-myown 保留（非泛删 sky-*）"


# ═════════════════════════════════════════════════════════════════════════════
# 簇 D 生产主路径 — repair_prompts_hook 半迁移态护栏在生产真生效（防主路径空转）
#   生产 L1091 调 _delete_residual_managed_agents 须传 plugin_root → 半迁移护栏激活。
#   左移自检前提：现状 L1091 不传 plugin_root → 全删 10 → 未迁 5 消失 → RED。
# ═════════════════════════════════════════════════════════════════════════════
def test_w20_round2_clusterD_repair_prompts_hook_half_migration_spares_unmigrated(tmp_path, monkeypatch):
    """簇 D 生产主路径：repair_prompts_hook 半迁移态——只删有替身的 agent，未迁 agent 全局副本保留。

    ⚠️ 经生产 repair_prompts_hook（非直调叶子）·验生产 L1091 调删除引擎传 plugin_root（护栏真接入）。

    独立断言（⛔ 禁 assert A or B）：
      1) 迁移的 qiyi-planner 全局残留被删（有 plugin 替身）
      2) 未迁的 qiyi-orchestrator 全局副本保留（无 plugin 替身·防消失·半迁移护栏生产生效）
      3) 未迁的 qiyi-reviewer-edgecase 全局副本保留（同上·多点验护栏）
      4) deleted 回执不含未迁 agent（生产删除走配对校验）

    反例（fail·round1 生产）：L1091 不传 plugin_root → 全删 10 → 未迁 agent 消失 → 断言 2/3 红。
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
    assert ec.is_self_repo(biz) is False  # 使用态

    # 全 10 名单全局残留（半迁移时未迁 agent 仍可能有 Step1 时代遗留副本）
    for n in TEN_MANAGED:
        (agents_dir / f"{n}.md").write_text(f"# {n} 残留\n", encoding="utf-8")

    # 半迁移 plugin：只迁 5（含 qiyi-planner·不含 qiyi-orchestrator/qiyi-reviewer-edgecase）
    plugin_root = tmp_path / "plugin_half"
    _seed_half_migrated_plugin(plugin_root, MIGRATED_5)
    assert ec._plugin_has_native_agents(plugin_root) is True  # 前置：至少一个原生 → 进 Step2

    rep = ec.repair_prompts_hook(biz, agents_target=agents_dir,
                                 templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)
    deleted_names = {Path(p).stem for p in rep.get("deleted", [])}

    # 1) 迁移的 qiyi-planner 残留被删（有替身）
    assert not (agents_dir / "qiyi-planner.md").exists(), (
        "迁移的 qiyi-planner（有 plugin 替身）全局残留应被删解遮蔽"
    )
    # 2) 未迁的 qiyi-orchestrator 保留（无替身·删了=消失·护栏生产生效）
    assert (agents_dir / "qiyi-orchestrator.md").exists(), (
        "未迁的 qiyi-orchestrator（plugin 无替身）全局副本须保留（半迁移护栏·生产 L1091 须传 plugin_root）"
    )
    # 3) 未迁的 qiyi-reviewer-edgecase 保留（多点验护栏）
    assert (agents_dir / "qiyi-reviewer-edgecase.md").exists(), (
        "未迁的 qiyi-reviewer-edgecase（plugin 无替身）全局副本须保留（半迁移护栏）"
    )
    # 4) deleted 回执不含未迁 agent
    assert "qiyi-orchestrator" not in deleted_names, "deleted 回执不应含未迁 qiyi-orchestrator（无替身不删）"
    assert "qiyi-reviewer-edgecase" not in deleted_names, "deleted 回执不应含未迁 qiyi-reviewer-edgecase"


def test_w20_round2_clusterD_full_migration_still_deletes_all_residual(tmp_path, monkeypatch):
    """护栏（零破坏）：全迁移态（plugin 含全 10 原生）repair_prompts_hook 仍删全 10 残留。

    ⚠️ 与既有 W20-S2 测试一致——mock plugin 含全 10 原生 → 全删不变（半迁移护栏不误伤全迁移）。

    独立断言（⛔ 禁 assert A or B）：
      1) qiyi-planner 残留被删（全迁移有替身）
      2) qiyi-orchestrator 残留被删（全迁移有替身·非半迁移保留态）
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

    for n in TEN_MANAGED:
        (agents_dir / f"{n}.md").write_text(f"# {n} 残留\n", encoding="utf-8")
    # 全迁移：plugin 含全 10 原生
    plugin_root = tmp_path / "plugin_full"
    _seed_half_migrated_plugin(plugin_root, TEN_MANAGED)

    ec.repair_prompts_hook(biz, agents_target=agents_dir,
                           templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)

    # 1) qiyi-planner 删（全迁移有替身）
    assert not (agents_dir / "qiyi-planner.md").exists(), "全迁移 qiyi-planner 残留应被删"
    # 2) qiyi-orchestrator 删（全迁移有替身·非半迁移保留）
    assert not (agents_dir / "qiyi-orchestrator.md").exists(), (
        "全迁移 qiyi-orchestrator 残留应被删（全迁移有替身·护栏不误伤全迁移）"
    )


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
