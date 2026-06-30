"""W19-S2 AC3+AC4 — selftest.py 三类漂移收敛校验 + 阶段判定 mock 原生 agents/。

机械绑 contract.yaml acceptance（W19-S2-AC3 / W19-S2-AC4）+ uat/W19-S2.md test_id。
权威源：飞书 RFC v0.12《使用态漂移收敛》Step 1
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh
  §5/§7（selftest「agent 模板位置/指纹校验同步」+「阶段判定 mock 有/无原生 agents/」）。

被测：selftest.py（扩展非重写 · ⛔ 严禁同名 stub 覆盖 c_seven_agents / c_auto_heal_closure）。

⛔ 铁律（W15 D1-F）：
- `assert X or Y` 二选一断言禁用；多判据用独立 assert X + assert Y 全断言。
- ✅ 跨平台 Path API 不写 "/" 字符串拼接。

约束串：
- stdlib-only（hashlib），tmp_path 隔离 fake HOME + fake plugin 源（不污染 host）。
- AC4 仅验「分支识别」（Step2 形态预演），删除动作留 Step2 不实现。
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W19-S2/ → parent.parent.parent = skill root（与 W19-S1 同模式）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
SELFTEST_PY = SKILL_ROOT / "selftest.py"
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"

_spec_st = importlib.util.spec_from_file_location("selftest_w19s2", SELFTEST_PY)
st = importlib.util.module_from_spec(_spec_st)
sys.modules[_spec_st.name] = st
_spec_st.loader.exec_module(st)

# 收敛引擎（W19-S1）——AC3 收敛动作复用生产 converge_agents（不重造收敛逻辑）
_spec_ec = importlib.util.spec_from_file_location("qiyi_env_check_w19s2", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec_ec)
sys.modules[_spec_ec.name] = ec
_spec_ec.loader.exec_module(ec)


SEVEN_AGENTS = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)


# ─────────────────────────────────────────────────────────────────────────────
# helpers
# ─────────────────────────────────────────────────────────────────────────────

def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _seed_real_agents_source(repo: Path) -> Path:
    """在 fake plugin 源 repo 内装真实 7 agent 模板（收敛权威源·黄金基线）。"""
    dst = repo / "templates" / "agents"
    dst.mkdir(parents=True, exist_ok=True)
    for f in TEMPLATES_AGENTS.glob("*.md"):
        (dst / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _install_all_agents(agents_target: Path, src_agents: Path) -> None:
    for n in SEVEN_AGENTS:
        (agents_target / f"{n}.md").write_text(
            (src_agents / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")


# ═════════════════════════════════════════════════════════════════════════════
# AC3 — selftest 三类漂移态（缺/篡改/废弃）→ 调收敛 → 验逐文件 SHA-256 == 源
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s2_selftest_three_drift_types_converge_to_source(tmp_path):
    """AC3：tmp_path 隔离 fake HOME 造三类漂移（缺/篡改/废弃）→ 调收敛 → 逐文件 SHA-256 == 源。

    独立断言（⛔ 禁合并 or）：
      1. 缺件收敛后装回且 SHA-256 == 源
      2. 篡改件收敛后覆盖且 SHA-256 == 源
      3. assert not 废弃 sky-x.md 存在（清理）
    """
    # fake plugin 源 + fake HOME agents 落位（隔离·host 零接触）
    src_root = tmp_path / "plugin_src"
    src_agents = _seed_real_agents_source(src_root)
    agents_target = tmp_path / "iso_HOME" / ".claude" / "agents"
    agents_target.mkdir(parents=True)
    _install_all_agents(agents_target, src_agents)

    # 造三类漂移：
    #   缺 — 删 qiyi-evaluator.md
    missing_agent = agents_target / "qiyi-evaluator.md"
    missing_agent.unlink()
    #   篡改 — qiyi-planner.md 内容改（== 源不成立）
    tampered_agent = agents_target / "qiyi-planner.md"
    tampered_agent.write_text(
        (src_agents / "qiyi-planner.md").read_text(encoding="utf-8") + "\nDRIFT\n",
        encoding="utf-8")
    #   多 — 造废弃 sky-x.md（denylist 内本 skill 历史废弃 agent）
    orphan_agent = agents_target / "sky-agent-watchdog.md"
    orphan_agent.write_text("# deprecated orphan", encoding="utf-8")

    # 调 selftest 三类漂移收敛校验（内部复用 W19-S1 converge_agents）
    result = st.c_three_drift_types_converge(agents_target, src_agents)

    # 1) 缺件收敛后装回且 SHA-256 == 源
    assert _sha256(agents_target / "qiyi-evaluator.md") == _sha256(src_agents / "qiyi-evaluator.md")
    # 2) 篡改件收敛后覆盖且 SHA-256 == 源
    assert _sha256(agents_target / "qiyi-planner.md") == _sha256(src_agents / "qiyi-planner.md")
    # 3) 废弃 sky-x.md 被清理（不再存在）
    assert not orphan_agent.exists()
    # selftest 校验结论自身 pass=True（三类漂移全收敛到 == 源）
    assert result["pass"] is True


# ═════════════════════════════════════════════════════════════════════════════
# AC4 — selftest 阶段判定 mock plugin 有/无原生 agents/ → 断言走对分支
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s2_selftest_stage_judgement_mock_native_agents_dir(tmp_path):
    """AC4：selftest 阶段判定，mock plugin 无/有原生 agents/ → 断言走对分支。

    独立断言：
      1. plugin 无原生 agents/ → 走 Step1 使用态 copy 分支（正确状态=存在且==源）
      2. plugin 有原生 agents/ → 走 Step2 分支判定入口（正确状态=不存在·本 Step1
         仅验分支识别，删除动作留 Step2）

    反例（fail）：阶段不识别 → 两阶段「正确状态相反」混判（§4.1 风险）。
    """
    # mock plugin 无原生 agents/（Step1 使用态 copy 模式）
    plugin_no_native = tmp_path / "plugin_step1"
    plugin_no_native.mkdir()  # 不建 agents/ 子目录

    stage1 = st.c_stage_judgement(plugin_no_native)
    # 1) 无原生 → Step1 使用态 copy 分支
    assert stage1["stage"] == "usage_step1"
    # 正确状态语义 = 存在且 == 源（copy 模式）
    assert stage1["correct_state"] == "exists_and_equals_source"

    # mock plugin 有原生 agents/（Step2 形态预演）
    plugin_native = tmp_path / "plugin_step2"
    (plugin_native / "agents").mkdir(parents=True)

    stage2 = st.c_stage_judgement(plugin_native)
    # 2) 有原生 → Step2 分支判定入口
    assert stage2["stage"] == "native_step2"
    # 正确状态语义 = 不存在（本 Step1 仅识别分支·删除动作留 Step2）
    assert stage2["correct_state"] == "absent"
