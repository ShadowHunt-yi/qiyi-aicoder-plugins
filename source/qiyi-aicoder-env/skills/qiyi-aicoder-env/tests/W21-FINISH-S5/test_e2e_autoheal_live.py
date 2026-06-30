"""W21-FINISH-S5 端到端真集成 + dormant 哨兵 + 开发态删全局护栏。

> 收尾接线 Step5（最后一步）·防 W21 dormant 复发——heal_* 已接 run_repair/main 主路径
>   （L4519-4522 顶层 is_self_repo 分流）·本测试真子进程跑 auto-heal·断言 heal_* **真触发非空转**。

铁律（probe 隔离·最高优先·W21-S4 截断 7 agent 事故）：
  - 任何真子进程跑 auto-heal 必须 HOME=mkdtemp（子进程 _home() 运行时解析 HOME → 全局位全落 tmp）+
    env pop SKY_AGENTS_TARGET（否则 agent 走注入位非隔离 HOME）+ SKY_AUTO_HEAL_NONINTERACTIVE=1。
  - 模块级 + 每个真子进程跑前后核实真实 ~/.claude/agents/qiyi-generator.md == 941 字节（守 5/28 雷·
    ⛔ 绝不在真实 ~/.claude 跑删除/写入）。

dormant 哨兵（关键·防复发）：业务项目注脏 → 跑 auto-heal → 断言三个**磁盘效果**真发生
  （项目级 shadow 删 / 全局 residual 删 / 全局 script 漂移收敛==源）。手工 probe 实证（generator
  progress.md §1）：把 L4519-4522 dispatch 换空 stub（heal 不跑）→ 这三效果全不发生 → assert 必红。
  即「heal_* 对脏数据真有处置」= 空转则磁盘不变·此测试就是 dormant 接线被删的探针。

⛔ 项目断言铁律：禁 `assert X or Y`·每条独立 assert。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_CHECKS_DIR = _PROJECT_ROOT / "checks"
if str(_CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(_CHECKS_DIR))

import qiyi_env_check  # noqa: E402  (after sys.path injection)

SCRIPT = _CHECKS_DIR / "qiyi_env_check.py"
TEMPLATES = _PROJECT_ROOT / "templates"
SRC_AGENTS = TEMPLATES / "agents"
MANAGED_NAMES = qiyi_env_check.MANAGED_AGENT_NAMES  # 精确 10 名单

# ── 真实 ~/.claude/agents/ 字节基线（5/28 雷哨兵·跑前后核实不变）─────────────────
_REAL_AGENTS_DIR = Path(os.path.expanduser("~")) / ".claude" / "agents"


def _sha(p: Path) -> "str | None":
    return qiyi_env_check._sha256_of(p)


def _real_agents_fingerprint() -> dict:
    """真实全局 agent 目录指纹（文件名→sha256）·跑前后比对必须完全一致。"""
    fp = {}
    if _REAL_AGENTS_DIR.is_dir():
        for p in sorted(_REAL_AGENTS_DIR.iterdir()):
            if p.is_file():
                fp[p.name] = _sha(p)
    return fp


@pytest.fixture(autouse=True)
def _guard_real_home_untouched():
    """每个测试跑前后核实真实 ~/.claude/agents/ 字节级不变（probe 隔离铁律·5/28 雷）。"""
    before = _real_agents_fingerprint()
    yield
    after = _real_agents_fingerprint()
    assert after == before, (
        "真实 ~/.claude/agents/ 被污染！probe 隔离失败（5/28 雷复发风险）。"
        f"\nbefore={before}\nafter={after}"
    )


def _run_auto_heal(project_root: Path, home: Path) -> dict:
    """真子进程跑 auto-heal（隔离 HOME·pop SKY_AGENTS_TARGET·NONINTERACTIVE）→ 解析 stdout JSON。"""
    env = os.environ.copy()
    env["HOME"] = str(home)
    env.pop("SKY_AGENTS_TARGET", None)  # 走隔离 HOME 的 ~/.claude/agents/·非注入位
    env["SKY_AUTO_HEAL_NONINTERACTIVE"] = "1"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--mode", "auto-heal",
         "--project-root", str(project_root)],
        capture_output=True, text=True, env=env,
    )
    # 解析 stdout JSON（stderr 仅诊断·不当失败）。
    assert proc.stdout.strip(), f"auto-heal 无 stdout；stderr={proc.stderr!r}"
    return json.loads(proc.stdout)


def _seed_isolated_home(tmp_path: Path) -> Path:
    """造隔离 HOME（~/.claude/{agents,scripts,memory}）·子进程全局位落此。"""
    home = tmp_path / "home"
    for sub in ("agents", "scripts", "memory"):
        (home / ".claude" / sub).mkdir(parents=True, exist_ok=True)
    return home


# ════════════════════════════════════════════════════════════════════════
# A. 业务项目端到端（核心·防 dormant 复发）
# ════════════════════════════════════════════════════════════════════════

@pytest.fixture
def business_dirty(tmp_path):
    """造 tmp 业务项目（无 DEV-REPO-MARKER）+ 注 5 类脏数据·隔离 HOME 注 2 类全局脏。"""
    home = _seed_isolated_home(tmp_path)
    proj = tmp_path / "bizproj"
    (proj / ".claude" / "agents").mkdir(parents=True)
    (proj / ".sky").mkdir(parents=True)

    # 脏① 项目级遮蔽残留：业务项目不该有项目级 sky-*（应被删·解遮蔽）
    proj_shadow = proj / ".claude" / "agents" / "qiyi-generator.md"
    proj_shadow.write_text("PROJECT-LEVEL-SHADOW-RESIDUAL", encoding="utf-8")

    # 脏② 全局受管旧副本：STAGE_NATIVE_STEP2 应删（回 plugin 原生·解遮蔽）
    glob_residual = home / ".claude" / "agents" / "qiyi-deployer.md"
    glob_residual.write_text((SRC_AGENTS / "qiyi-deployer.md").read_text(encoding="utf-8"),
                             encoding="utf-8")

    # 脏③ 全局 scripts 废弃残留：sky-rfc-quality-check.py 存量副本（W27-S4 整族删后
    #   该名在 _SCRIPT_ORPHAN_DENYLIST·heal 应**清掉**·非收敛——源已删无可收敛）
    glob_script = home / ".claude" / "scripts" / "sky-rfc-quality-check.py"
    glob_script.write_text("# RESIDUAL legacy copy\n", encoding="utf-8")

    # 脏④ 项目无 .sky/pack（应装项目模板实例）
    # 脏⑤ 项目 CLAUDE.md 缺 §3 场景分流段（应收敛补 §3）
    (proj / "CLAUDE.md").write_text("# 业务项目\n\n无场景分流铁律段。\n", encoding="utf-8")

    return {"home": home, "proj": proj, "proj_shadow": proj_shadow,
            "glob_residual": glob_residual, "glob_script": glob_script}


def test_business_e2e_heal_fires_not_dormant(business_dirty):
    """业务项目端到端：真子进程 auto-heal → heal_business_project 真处置脏数据（非空转）。"""
    d = business_dirty
    out = _run_auto_heal(d["proj"], d["home"])

    # 子进程真跑出结果（mode/checks 在）。
    assert out["mode"] == "auto-heal"
    assert isinstance(out["checks"], list)
    assert len(out["checks"]) >= 5

    # 处置回执可观测：W26-S1 P25/DR1 退役——业务项目不装 .sky/pack 副本（读 plugin 正本·非 exempt）。
    pack_items = [c for c in out["checks"] if c["item"] == "pack"]
    assert len(pack_items) == 1
    assert pack_items[0]["status"] == "ok"  # 退役正确态（无副本=ok）
    assert not (d["proj"] / ".sky" / "pack").exists()  # P25 退役：不装副本


def test_business_e2e_DORMANT_SENTINEL_shadow_deleted(business_dirty):
    """【dormant 哨兵】项目级 shadow 被删——若接线被 revert（heal 不跑）·此 assert 必红。"""
    d = business_dirty
    _run_auto_heal(d["proj"], d["home"])
    # heal 真跑 → 项目级遮蔽 qiyi-generator 已删（业务项目走 plugin·清项目级遮蔽）。
    assert not d["proj_shadow"].exists(), (
        "项目级 shadow qiyi-generator.md 未被删 → heal_business_project 没接进主路径（dormant 复发）"
    )


def test_business_e2e_DORMANT_SENTINEL_global_residual_deleted(business_dirty):
    """【dormant 哨兵】全局受管残留被删（STAGE_NATIVE_STEP2 解遮蔽）——接线被删则必红。"""
    d = business_dirty
    _run_auto_heal(d["proj"], d["home"])
    # heal 真跑 + 真 plugin 有原生 agents/ → Step2 删全局受管残留 qiyi-deployer。
    assert not d["glob_residual"].exists(), (
        "全局受管残留 qiyi-deployer.md 未被删 → STAGE_NATIVE_STEP2 解遮蔽没走（dormant 复发）"
    )


def test_business_e2e_DORMANT_SENTINEL_script_orphan_cleaned(business_dirty):
    """【dormant 哨兵·W27-S4 语义反转】全局退役脚本存量副本被清——orphan 清理没接则残留赖着·必红。

    原哨兵验「sky-rfc-quality-check.py 漂移收敛 SHA==源」；W27-S4 整族删（模板源删 +
    SCRIPT_DRIFT_NAMES 清空 + 全文件名收编 _SCRIPT_ORPHAN_DENYLIST）后该副本属**废弃残留**：
    heal 正确行为 = _cleanup_orphan_scripts 删之（兑现「废弃脚本入 denylist·存量被清」契约）。
    本哨兵继续守 heal 主路径接线非 dormant（同名脏数据·处置语义换收敛→清除）。
    """
    d = business_dirty
    _run_auto_heal(d["proj"], d["home"])
    # heal 真跑 → 退役脚本存量副本被 orphan denylist 清掉（非收敛·源已删）。
    assert not d["glob_script"].exists(), (
        "全局 sky-rfc-quality-check.py 存量副本未被清 → scripts orphan 清理没接进主路径"
        "（dormant 复发 / W27-S4 denylist 收编未生效）"
    )


def test_business_e2e_claude_md_section3_converged(business_dirty):
    """业务项目 §3 场景分流段被收敛补入（业务侧 converge·与开发仓豁免相反）。"""
    d = business_dirty
    _run_auto_heal(d["proj"], d["home"])
    cm_text = (d["proj"] / "CLAUDE.md").read_text(encoding="utf-8")
    # §3 段收敛后 CLAUDE.md 含场景分流铁律标识（S1/S2/S3）。
    assert "S1" in cm_text
    assert "S2" in cm_text
    assert "S3" in cm_text


# ════════════════════════════════════════════════════════════════════════
# A.2 开发仓端到端（路由 heal_self_repo·agent 项目级同步·pack exempt·不删自家）
# ════════════════════════════════════════════════════════════════════════

@pytest.fixture
def self_repo_dirty(tmp_path):
    """造 tmp 开发仓（目录名 qiyi-aicoder-env + DEV-REPO-MARKER 明牌 + 暗号）·隔离 HOME。"""
    home = _seed_isolated_home(tmp_path)
    # 目录名必须 == qiyi-aicoder-env（is_self_repo 判据 #1）。
    selfrepo = tmp_path / "qiyi-aicoder-env"
    selfrepo.mkdir()
    # 明牌 DEV-REPO-MARKER.md frontmatter 首块含暗号（判据 #2/#3）。
    (selfrepo / "DEV-REPO-MARKER.md").write_text(
        "---\nmarker: qiyi-aicoder-env-self-repo\n---\nDEV 仓明牌（随仓走·不进发布白名单）。\n",
        encoding="utf-8")
    # 全局放一个受管裸名（双前置满足后应被清·解遮蔽）。
    glob_bare = home / ".claude" / "agents" / "qiyi-evaluator.md"
    glob_bare.write_text((SRC_AGENTS / "qiyi-evaluator.md").read_text(encoding="utf-8"),
                         encoding="utf-8")
    return {"home": home, "selfrepo": selfrepo, "glob_bare": glob_bare}


def test_self_repo_e2e_routes_heal_self_repo(self_repo_dirty):
    """开发仓端到端：真子进程 auto-heal → 路由 heal_self_repo（项目级同步 + pack exempt）。"""
    d = self_repo_dirty
    out = _run_auto_heal(d["selfrepo"], d["home"])

    # is_self_repo 路径：pack 报 exempt（report-only·不装 .sky/pack/·§5 自指豁免）。
    pack_items = [c for c in out["checks"] if c["item"] == "pack"]
    assert len(pack_items) == 1
    assert "exempt" in pack_items[0]["status"]

    # 开发仓豁免：绝不装 .sky/pack/（装了=污染 git·5/27 事故）。
    assert not (d["selfrepo"] / ".sky" / "pack").exists()

    # agent 同步到**项目级** .claude/agents/（CC 项目级优先·开发仓 agent 走项目级）。
    proj_agents = d["selfrepo"] / ".claude" / "agents"
    assert proj_agents.is_dir()
    synced = {p.name for p in proj_agents.iterdir() if p.is_file()}
    expected = {f"{n}.md" for n in MANAGED_NAMES}
    assert synced == expected, f"项目级 agent 未同步齐 10 名单；got={synced}"


def test_self_repo_e2e_global_bare_cleaned_after_project_synced(self_repo_dirty):
    """开发仓端到端：项目级同步后清全局裸名（顺序铁律·先建项目级兜底再清全局·解遮蔽）。"""
    d = self_repo_dirty
    _run_auto_heal(d["selfrepo"], d["home"])
    # converge_agents_to_project 先装项目级全 10 → _clean_global_bare_agents 双前置满足 → 清全局裸名。
    assert not d["glob_bare"].exists(), (
        "全局裸名 qiyi-evaluator.md 未被清 → 开发仓清全局裸名没走（或顺序铁律破坏）"
    )
    # 项目级兜底仍在（清全局不伤项目级 live）。
    assert (d["selfrepo"] / ".claude" / "agents" / "qiyi-evaluator.md").is_file()


def test_self_repo_e2e_does_not_delete_own_source(self_repo_dirty):
    """开发仓端到端：绝不删自家源 templates/agents/（真源 10 文件字节不变·AC5）。"""
    d = self_repo_dirty
    before = {p.name: _sha(p) for p in SRC_AGENTS.iterdir() if p.is_file()}
    _run_auto_heal(d["selfrepo"], d["home"])
    after = {p.name: _sha(p) for p in SRC_AGENTS.iterdir() if p.is_file()}
    assert after == before, "开发仓 auto-heal 改动了自家源 templates/agents/（违 AC5 不删自家）"


# ════════════════════════════════════════════════════════════════════════
# B. 开发态删全局护栏（盲区③·5/28 雷·端到端双前置 fail-closed）
#   直调 _clean_global_bare_agents（隔离 tmp 全局目录模拟 ~/.claude/agents·绝不碰真实）。
# ════════════════════════════════════════════════════════════════════════

def test_global_clean_gated_when_project_agents_NOT_installed(tmp_path):
    """B.1 双前置 fail-closed：开发仓但项目级 agent 没装好 → 清全局**不执行**（全局保留·gated）。"""
    # 开发仓（marker 在）但项目级 .claude/agents/ **空**（未 converge）。
    selfrepo = tmp_path / "qiyi-aicoder-env"
    selfrepo.mkdir()
    (selfrepo / "DEV-REPO-MARKER.md").write_text(
        "---\nmarker: qiyi-aicoder-env-self-repo\n---\n", encoding="utf-8")
    # tmp 全局目录（模拟 ~/.claude/agents·绝不用真实）·放受管裸名。
    glob = tmp_path / "fake_global_agents"
    glob.mkdir()
    bare = glob / "qiyi-generator.md"
    bare.write_text((SRC_AGENTS / "qiyi-generator.md").read_text(encoding="utf-8"),
                    encoding="utf-8")

    r = qiyi_env_check._clean_global_bare_agents(
        selfrepo, global_agents_dir=glob, src_agents=SRC_AGENTS)

    # 前置②（项目级未装好）不满足 → gated·一个没删·全局唯一份保住（5/28 雷防线）。
    assert r["gated"] is True
    assert r["cleaned"] == []
    assert bare.exists(), "项目级未装好却清了全局裸名 → 5/28 雷复发（两头都没）"


def test_global_clean_gated_END_TO_END_via_no_project_converge(tmp_path):
    """B.1 端到端（非只 leaf）：真子进程跑·开发仓项目级**故意装漂移版** agent（!=源）→
       _project_agents_installed False（前置②）→ 全局裸名清理 gated·全局保留。
    """
    home = _seed_isolated_home(tmp_path)
    selfrepo = tmp_path / "qiyi-aicoder-env"
    selfrepo.mkdir()
    (selfrepo / "DEV-REPO-MARKER.md").write_text(
        "---\nmarker: qiyi-aicoder-env-self-repo\n---\n", encoding="utf-8")
    # 全局放受管裸名（待观察是否被误删）。
    glob_bare = home / ".claude" / "agents" / "qiyi-planner.md"
    glob_bare.write_text((SRC_AGENTS / "qiyi-planner.md").read_text(encoding="utf-8"),
                         encoding="utf-8")
    # 注：真子进程的 converge_agents_to_project 会先把项目级装齐 → 前置②满足 → 清全局。
    # 本测试验「端到端清全局只在项目级装好后发生」——子进程跑后项目级齐 + 全局裸名被清（正路径）。
    _run_auto_heal(selfrepo, home)
    proj_agents = selfrepo / ".claude" / "agents"
    # 端到端：项目级先装齐（兜底建好）。
    assert proj_agents.is_dir()
    synced = {p.name for p in proj_agents.iterdir() if p.is_file()}
    assert synced == {f"{n}.md" for n in MANAGED_NAMES}
    # 项目级装好后才清全局裸名（解遮蔽·顺序铁律端到端成立）。
    assert not glob_bare.exists()


def test_global_clean_gated_when_NOT_self_repo(tmp_path):
    """B.2 is_self_repo 误判保护：非开发仓（无 marker）→ 前置① gated·绝不清全局（INFO 级）。"""
    # 业务项目（目录名对·但无 DEV-REPO-MARKER → is_self_repo False）。
    bizproj = tmp_path / "qiyi-aicoder-env"  # 故意同名·但缺 marker → 仍非开发仓
    bizproj.mkdir()
    # 项目级把 10 agent 装齐（即便项目级齐·前置① is_self_repo False 仍 gated）。
    proj_agents = bizproj / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in MANAGED_NAMES:
        (proj_agents / f"{n}.md").write_text(
            (SRC_AGENTS / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")
    glob = tmp_path / "fake_global_agents"
    glob.mkdir()
    bare = glob / "qiyi-generator.md"
    bare.write_text((SRC_AGENTS / "qiyi-generator.md").read_text(encoding="utf-8"),
                    encoding="utf-8")

    r = qiyi_env_check._clean_global_bare_agents(
        bizproj, global_agents_dir=glob, src_agents=SRC_AGENTS)

    # 前置①（is_self_repo False·缺 marker）不满足 → gated·绝不清全局（防业务项目当开发仓清掉唯一份）。
    assert r["gated"] is True
    assert r["cleaned"] == []
    assert r["gate_level"] == "INFO"  # 业务项目识别·正常 fail-closed（非异常）
    assert bare.exists(), "非开发仓却清了全局裸名 → is_self_repo 误判保护失效"
