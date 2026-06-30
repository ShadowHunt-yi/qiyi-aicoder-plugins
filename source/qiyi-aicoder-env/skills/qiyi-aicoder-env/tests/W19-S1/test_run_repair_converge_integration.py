"""W19-S1 — run_repair 主路径接入 SHA-256 收敛（端到端·扩展非重写 converge 叶子）。

机械绑 contract.yaml acceptance（W19-S1-AC1/AC2/AC4/AC6/AC13）+ uat/W19-S1.md：
  本文件验证 **run_repair（= --mode auto-heal 唯一编排路径）接入 converge_***——
  converge_* 叶子已由 test_content_fingerprint_converge.py 单测覆盖；本文件补
  「接入主路径」的端到端契约（叶子绿 ≠ 主路径已接入·防接入缺口）。

权威源：飞书 RFC v0.12《使用态漂移收敛》Step 1
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh
  §4.1 自愈分流（run_repair 先判 is_self_repo）+ §4.2 内容指纹判定（废版本号比对）。

定稿（Sky 2026-06-02 · RFC §4.2 v0.13）：SHA-256 内容指纹**替换** P2B-S3 版本号比对——
  run_repair 的 prompts_hook / pack / CLAUDE.md §3 段三类处理切到 SHA-256 收敛；
  version 相同但内容篡改也收敛（消除版本号比对「version 没变内容改」「version 高内容错」漏检）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y；多判据独立 assert。
约束：stdlib-only / tmp_path 隔离 fake HOME + fake plugin 源（不污染 host）/ 幂等。
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W19-S1/ → parent.parent.parent = skill root
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w19s1_rr", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


AGENT_NAMES = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _install_real_agents(agents_target: Path) -> None:
    """把真实 plugin templates/agents/ 7 个 agent 逐字装入落位（基线：使用态 == 源）。"""
    for n in AGENT_NAMES:
        (agents_target / f"{n}.md").write_text(
            (TEMPLATES_AGENTS / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")


@pytest.fixture
def biz_env(tmp_path, monkeypatch):
    """使用态业务项目隔离环境：fake HOME + SKY_AGENTS_TARGET 注入 + 业务项目根。

    run_repair 默认源 = 真实 AGENTS_TEMPLATE_DIR（plugin 模板·向后兼容默认源解析），
    故落位用真实 7 agent 装基线、再造漂移，验 run_repair 收敛回真实源。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")

    agents_target = iso_home / ".claude" / "agents"
    agents_target.mkdir(parents=True)
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_target))

    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    return {"home": iso_home, "agents_target": agents_target, "biz": biz}


# ═════════════════════════════════════════════════════════════════════════════
# AC13 主路径体现 — run_repair 对 version 相同但内容篡改的 agent → SHA-256 收敛覆盖
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_run_repair_converges_same_version_tampered_agent(biz_env):
    """AC13（主路径）：run_repair（auto-heal）对 version 相同但 body 篡改的落位 agent →
    SHA-256 检测漂移并收敛覆盖（版本号比对会判「相等→跳过」漏检·正是替换要消除的缺口）。

    反例（fail·接入前）：run_repair 仍走 _landed_version_outdated → version 相同跳过 → 篡改永驻。
    """
    agents_target = biz_env["agents_target"]
    biz = biz_env["biz"]
    assert ec.is_self_repo(biz) is False
    _install_real_agents(agents_target)
    # 篡改 qiyi-planner.md：保留 version 行（与源相同），body 加篡改标记（SHA-256 不等）
    src_text = (TEMPLATES_AGENTS / "qiyi-planner.md").read_text(encoding="utf-8")
    tampered = src_text + "\n# RUN_REPAIR_TAMPERED_SAME_VERSION\n"
    (agents_target / "qiyi-planner.md").write_text(tampered, encoding="utf-8")
    # 前置确认：version 相同（版本号比对会漏）但 SHA-256 不等
    assert ec._parse_template_version(tampered) == ec._parse_template_version(src_text)
    assert _sha256(agents_target / "qiyi-planner.md") != _sha256(TEMPLATES_AGENTS / "qiyi-planner.md")

    ec.run_repair(biz)

    # 1) 收敛后 SHA-256 == plugin 源（version 相同但内容漂移被 SHA-256 覆盖）
    assert _sha256(agents_target / "qiyi-planner.md") == _sha256(TEMPLATES_AGENTS / "qiyi-planner.md")
    # 2) 篡改标记消失（真收敛非跳过）
    converged = (agents_target / "qiyi-planner.md").read_text(encoding="utf-8")
    assert "RUN_REPAIR_TAMPERED_SAME_VERSION" not in converged


# ═════════════════════════════════════════════════════════════════════════════
# AC2 主路径体现 — run_repair 遮蔽清理（orphan sky-x.md）接入主路径
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_run_repair_cleans_orphan_agent(biz_env):
    """AC2（主路径·round2 簇B 闭合删除）：run_repair 对落位本 skill 历史废弃 agent
    （denylist 内·sky-agent-watchdog）→ 清理删除·解遮蔽；未知 sky-* 保留·不误删。

    反例（fail·round1 开放删除）：删所有非源清单 sky-* → 误删别 skill/用户 sky- agent
      （round1 路2 抓 qiyi-orchestrator 被 auto-heal 删 = HIGH 真自伤）。
    """
    agents_target = biz_env["agents_target"]
    biz = biz_env["biz"]
    _install_real_agents(agents_target)
    # denylist 内本 skill 历史废弃 agent → 应删（解遮蔽）
    deprecated = agents_target / "sky-agent-watchdog.md"
    deprecated.write_text("# deprecated watchdog clean me\n", encoding="utf-8")
    # denylist 外未知 sky-* agent → 应保留（round2 防误删·别 skill/用户自有）
    unknown = agents_target / "sky-x.md"
    unknown.write_text("# 别 skill / 用户自有 agent · 不该被删\n", encoding="utf-8")

    ec.run_repair(biz)

    # 1) denylist 内废弃 agent 被清理删除（解遮蔽·主路径接入清理动作）
    assert not (agents_target / "sky-agent-watchdog.md").exists()
    # 2) denylist 外未知 sky-* 保留（不误删·round2 簇B 治根）
    assert (agents_target / "sky-x.md").exists()
    # 3) 源清单 7 agent 仍在位（清理不误伤）—— 逐项独立断言
    for n in AGENT_NAMES:
        assert (agents_target / f"{n}.md").exists()


# ═════════════════════════════════════════════════════════════════════════════
# AC9 主路径体现 — run_repair 对 §3 段 body 漂移 → SHA-256 收敛（主路径接入·非仅叶子）
# Evaluator round1 证伪缺口固化：converge_claude_md_section 叶子绿但 run_repair 没接
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_run_repair_converges_claude_md_section(biz_env):
    """AC9（主路径）：run_repair（auto-heal）对 usage-mode 项目 CLAUDE.md §3 段 body 漂移
    （marker 在但内容篡改·_proj_claude_md_ok「研发流程+canonical 在」谓词仍 True 会跳过）
    → SHA-256 收敛到 == 源。

    反例（fail·接入前·Evaluator round1 真集成 probe 证伪）：run_repair §3 段走旧
    repair_claude_md「在就跳过」→ §3 body 漂移永驻（叶子 converge_claude_md_section
    绿但主路径没接·浅集成假绿）。
    """
    biz = biz_env["biz"]
    assert ec.is_self_repo(biz) is False
    block_src = ec.CLAUDE_MD_BLOCK.read_text(encoding="utf-8")
    # §3 块漂移：marker 在但 body 篡改（_proj_claude_md_ok 谓词仍 True → 现状跳过·正是缺口）
    drifted_block = block_src.replace("Generator(TDD)", "RUN_REPAIR_CLAUDE_MD_DRIFT")
    user_own = "# biz CLAUDE.md\n\n## 用户自有段\n\n用户独有内容必须保留\n\n"
    (biz / "CLAUDE.md").write_text(user_own + drifted_block, encoding="utf-8")

    ec.run_repair(biz)

    converged = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    # 1) §3 段收敛到 == 源（漂移字面消失·源字面在）—— 主路径接入证据（独立断言）
    assert "RUN_REPAIR_CLAUDE_MD_DRIFT" not in converged
    assert "Generator(TDD)" in converged
    # 2) §3 段之外用户自有内容保留不丢（独立断言·禁 assert X or Y）
    assert "用户独有内容必须保留" in converged
    assert "## 用户自有段" in converged


# ═════════════════════════════════════════════════════════════════════════════
# AC1 主路径体现 — run_repair 对篡改 agent SHA-256 收敛覆盖 + prompts_hook 项真复检 ok
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_run_repair_converges_stale_agent_and_prompts_hook_ok(biz_env):
    """AC1（主路径）：run_repair 对内容篡改 agent → 覆盖为源 + prompts_hook 项真复检 status=ok。"""
    agents_target = biz_env["agents_target"]
    biz = biz_env["biz"]
    _install_real_agents(agents_target)
    src_text = (TEMPLATES_AGENTS / "qiyi-generator.md").read_text(encoding="utf-8")
    (agents_target / "qiyi-generator.md").write_text(src_text + "\nSTALE DRIFT\n", encoding="utf-8")

    results = ec.run_repair(biz)

    # 1) 篡改 agent 收敛后 SHA-256 == 源
    assert _sha256(agents_target / "qiyi-generator.md") == _sha256(TEMPLATES_AGENTS / "qiyi-generator.md")
    # 2) run_repair 结果含 prompts_hook 项 + 真复检 status=ok（收敛后无漂移）
    ph_items = [r for r in results if r["item"] == "prompts_hook"]
    assert len(ph_items) == 1
    assert ph_items[0]["status"] == "ok"


# ═════════════════════════════════════════════════════════════════════════════
# AC4 主路径体现 — run_repair 已一致时 prompts_hook no-op（agent mtime 不变·幂等）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_run_repair_noop_when_already_converged(biz_env):
    """AC4（主路径）：落位全部 agent SHA-256 已 == 源 → run_repair 不重复写盘（mtime 不变）。"""
    agents_target = biz_env["agents_target"]
    biz = biz_env["biz"]
    _install_real_agents(agents_target)
    before_mtime = {n: (agents_target / f"{n}.md").stat().st_mtime_ns for n in AGENT_NAMES}

    ec.run_repair(biz)

    # 各 agent mtime 不变（已一致 no-op·不重复写盘·幂等）—— 逐项独立断言
    for n in AGENT_NAMES:
        after = (agents_target / f"{n}.md").stat().st_mtime_ns
        assert after == before_mtime[n], f"{n} 已一致时不应被重写（幂等 no-op）"


# ═════════════════════════════════════════════════════════════════════════════
# AC6 主路径体现 — run_repair 缺件装回（缺→装入·主路径接入）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_run_repair_installs_missing_agent(biz_env):
    """AC6（主路径）：run_repair 对缺失 agent → 收敛装回 + SHA-256 == 源。"""
    agents_target = biz_env["agents_target"]
    biz = biz_env["biz"]
    _install_real_agents(agents_target)
    (agents_target / "qiyi-evaluator.md").unlink()
    assert not (agents_target / "qiyi-evaluator.md").exists()

    ec.run_repair(biz)

    # 1) 缺件装回
    assert (agents_target / "qiyi-evaluator.md").exists()
    # 2) 装回后 SHA-256 == 源
    assert _sha256(agents_target / "qiyi-evaluator.md") == _sha256(TEMPLATES_AGENTS / "qiyi-evaluator.md")


# ═════════════════════════════════════════════════════════════════════════════
# round3 收尾 F3（round2 路3 parse-fail 漏查补全）— run_repair §3 broken 端到端传播
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_run_repair_broken_sentinel_propagates_not_overwrite(biz_env):
    """round3 收尾 F3：usage-mode §3 半 sentinel → run_repair 传播 broken（不被弱谓词
    check_claude_md 覆成 ok）+ 文件不动（块后内容保留）+ 不阻塞后续维度（prompts_hook/pack）。

    锁 round3 核心治根契约：converge broken → run_repair cm=cc 传播到 results（注释专门强调
    的不变式·此前无测试守）。
    """
    biz = biz_env["biz"]
    block_src = (SKILL_ROOT / "templates" / "claude-md-block.md").read_text(encoding="utf-8")
    # 半 sentinel：删 END·留 BEGIN + 块体（模拟用户编辑误删尾行）
    half = block_src.replace(ec._CLAUDE_MD_BLOCK_END_MARK, "").rstrip("\n")
    user_after = "\n\n## 块后\n\n块后内容保留\n"
    original = half + user_after
    (biz / "CLAUDE.md").write_text(original, encoding="utf-8")

    results = ec.run_repair(biz)

    # 1) CLAUDE.md 项 status broken（传播·不被弱谓词 check_claude_md 覆成 ok）
    cm = [r for r in results if r["item"] == "CLAUDE.md"][0]
    assert cm["status"] == "broken"
    # 2) 文件不动·块后内容保留（broken 不写盘）
    after = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert "块后内容保留" in after
    # 3) 不阻塞后续维度（prompts_hook + pack 仍在 results·继续执行）—— 逐项独立断言
    items = {r["item"] for r in results}
    assert "prompts_hook" in items
    assert "pack" in items
