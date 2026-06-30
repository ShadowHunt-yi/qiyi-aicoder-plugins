"""W19-S1 — repair_prompts_hook 补「多→清理」收敛动作（agent 收敛三动作完整化）。

机械绑 contract.yaml W19-S1-AC2（多→清理遮蔽）+ content_fingerprint_converge.converge_actions。

round2 簇B 治根（round1 路2 high 真自伤）：orphan 清理从「开放删除」（删所有非
  AGENT_NAMES 源清单的 sky-*）收窄为「闭合删除 denylist」（只删本 skill 历史分发过、
  现已废弃的 agent，如 sky-agent-watchdog）。`sky-` 前缀是 Sky 全生态共享命名空间
  （sky-private-suite / 其他 sky- skill / 用户自有 sky- agent），开放删除会误删别 skill
  的合法 agent（round1 抓 qiyi-orchestrator 被 auto-heal 静默删 = HIGH 真 prod 自伤）。

权威源：飞书 RFC v0.12 Step 1 §4.1（自愈三动作：旧→覆盖 / 缺→装入 / 多→清理）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y；多判据独立 assert。
约束：stdlib-only / tmp_path 隔离 / 不误伤合法 agent + W12 件套（sky-rfc-*）+ 未知 sky-*。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w19s1_orphan", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)

AGENT_NAMES = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)

# round2 簇B：denylist 内的本 skill 历史废弃 agent（应被清理）。
DEPRECATED_IN_DENYLIST = "sky-agent-watchdog"  # v2.5.0(W11) 引入 · v3.2.0(P2-a) 删死链废弃


@pytest.fixture
def landed(tmp_path):
    """落位目录（agents_target 注入隔离·不污染 host）。"""
    d = tmp_path / "landed_agents"
    d.mkdir(parents=True)
    return d


def test_w19_s1_repair_prompts_hook_cleans_deprecated_agent(landed):
    """AC2（repair 主体·round2 簇B 闭合删除）：落位本 skill 历史废弃 agent（denylist 内·
    sky-agent-watchdog）→ 清理删除·解遮蔽。

    反例（fail·接入前）：repair_prompts_hook 仅 install/skip → 废弃 agent 残留遮蔽。
    """
    orphan = landed / f"{DEPRECATED_IN_DENYLIST}.md"
    orphan.write_text("# deprecated watchdog agent\n", encoding="utf-8")
    assert orphan.exists()

    rep = ec.repair_prompts_hook(landed.parent, agents_target=landed,
                                 templates_root=TEMPLATES_AGENTS)

    # 1) denylist 内废弃 agent 被清理删除（多→清理·解遮蔽）
    assert not (landed / f"{DEPRECATED_IN_DENYLIST}.md").exists()
    # 2) 清理回执可观测（cleaned 含该废弃 agent 路径）
    cleaned_names = {Path(p).stem for p in rep.get("cleaned", [])}
    assert DEPRECATED_IN_DENYLIST in cleaned_names
    # 3) 7 个合法 agent 装齐（清理不阻装入）—— 逐项独立断言
    for n in AGENT_NAMES:
        assert (landed / f"{n}.md").exists()


def test_w19_s1_orphan_cleanup_spares_unknown_sky_agents(landed):
    """round2 簇B 治根（round1 路2 HIGH 真自伤）：未知 sky-* agent（别 skill / 用户自有 /
    qiyi-orchestrator）不在 denylist → 一律保留·绝不误删。

    反例（fail·round1 开放删除）：删所有非源清单 sky-* → qiyi-orchestrator 等被静默 unlink
      （Sky 自己环境 + marketplace 用户机的其他 sky- skill agent 自伤）。
    """
    # 未知 sky-* agent（denylist 外）：qiyi-orchestrator（本 skill 在用·非 7 件套·不该被删）
    #   + sky-x（假想别 skill / 用户自有 agent）
    (landed / "qiyi-orchestrator.md").write_text("# orchestrator prompt 载体\n", encoding="utf-8")
    (landed / "sky-x.md").write_text("# 别 skill / 用户自有的 agent\n", encoding="utf-8")

    rep = ec.repair_prompts_hook(landed.parent, agents_target=landed,
                                 templates_root=TEMPLATES_AGENTS)

    # 未知 sky-* 一律保留（不在 denylist·不误删）—— 逐项独立断言
    assert (landed / "qiyi-orchestrator.md").exists()
    assert (landed / "sky-x.md").exists()
    # cleaned 不含未知 sky-* —— 逐项独立断言
    cleaned_names = {Path(p).stem for p in rep.get("cleaned", [])}
    assert "qiyi-orchestrator" not in cleaned_names
    assert "sky-x" not in cleaned_names


def test_w19_s1_repair_prompts_hook_orphan_cleanup_spares_rfc_kit(landed):
    """denylist 内废弃 agent 真删（W27-S4 适配：sky-rfc-* 已整族删并收编 denylist）。

    原 W19 语义「sky-rfc-* 是在用件套·不在 denylist·清理须保留」——W27-S4 把两 agent
    整族删除并收编 _CONVERGE_ORPHAN_DENYLIST 后语义反转：存量 sky-rfc-* 残留**应被清**
    （兑现「废弃 agent 旧名入 denylist」增量维护契约）。denylist 外保护语义由
    test_w19_s1_orphan_cleanup_spares_unknown_sky_agents 继续守（sky-x 等不误删）。
    """
    (landed / "sky-rfc-reviewer.md").write_text("# rfc reviewer kit\n", encoding="utf-8")
    (landed / "sky-rfc-risk-checker.md").write_text("# rfc risk kit\n", encoding="utf-8")
    # denylist 内真废弃 agent（应删）
    (landed / f"{DEPRECATED_IN_DENYLIST}.md").write_text("# deprecated watchdog\n", encoding="utf-8")

    ec.repair_prompts_hook(landed.parent, agents_target=landed,
                           templates_root=TEMPLATES_AGENTS)

    # W27-S4：sky-rfc-* 已收编 denylist → 存量残留被清（逐项独立断言）
    assert not (landed / "sky-rfc-reviewer.md").exists()
    assert not (landed / "sky-rfc-risk-checker.md").exists()
    # denylist 内既有废弃 agent 仍被清理
    assert not (landed / f"{DEPRECATED_IN_DENYLIST}.md").exists()


def test_w19_s1_repair_prompts_hook_no_orphan_is_clean_noop(landed):
    """无 denylist 废弃 agent 时清理 no-op：cleaned 为空 + 7 agent 装齐（不误删·向后兼容）。"""
    rep = ec.repair_prompts_hook(landed.parent, agents_target=landed,
                                 templates_root=TEMPLATES_AGENTS)

    # cleaned 为空（无 denylist 废弃 agent 可清）
    assert rep.get("cleaned", []) == []
    # 7 agent 装齐（既有 install 行为不变）—— 逐项独立断言
    for n in AGENT_NAMES:
        assert (landed / f"{n}.md").exists()
