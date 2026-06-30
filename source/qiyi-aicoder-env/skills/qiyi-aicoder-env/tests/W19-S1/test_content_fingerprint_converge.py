"""W19-S1 — 核心收敛引擎（SHA-256 内容指纹收敛 + is_self_repo 阶段判定 + 遮蔽清理）。

机械绑 contract.yaml acceptance（W19-S1-AC1~AC13）+ uat/W19-S1.md test_id。
权威源：飞书 RFC v0.12《使用态漂移收敛》Step 1
  https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh
  §4.1 自愈分流 + §4.2 内容指纹判定 + §4.3 权威源定位 + §4.5 开发态/使用态语义。

被测：checks/qiyi_env_check.py（扩展非重写 · ⛔ 严禁同名 stub 覆盖已上线函数）。

⛔ 铁律（W15 D1-F）：
- `assert X or Y` 二选一断言禁用；多判据用独立 assert X + assert Y 全断言。
- ✅ `assert x in {...}` 集合断言合法（非 or 二选一）。
- ✅ 跨平台 Path API 不写 "/" 字符串拼接。

约束串：
- stdlib-only（hashlib 标准库），tmp_path 隔离 fake `~/.claude/` + fake plugin 源（不污染 host）。
- 跨平台 Path.home() 零硬编码 / 幂等（已一致 no-op）/ §13 consent 闸（收敛只动使用态副本·全局守闸）。

定稿（Sky 2026-06-02 · RFC §4.2 v0.13）：SHA-256 内容指纹**替换** P2B-S3 版本号比对——
  check_prompts_hook 废 _landed_version_outdated 改 SHA-256 判定（替换验证见 AC13）。
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W19-S1/ → parent.parent.parent = skill root（与 P2B-S3 / W17-S1 同模式）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"
TEMPLATES_PACK = SKILL_ROOT / "templates" / "pack"
CLAUDE_MD_BLOCK_SRC = SKILL_ROOT / "templates" / "claude-md-block.md"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w19s1", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


# 七件套自建 agent（与生产 AGENT_NAMES 同源）
AGENT_NAMES = (
    "qiyi-planner", "qiyi-deployer", "qiyi-generator", "qiyi-evaluator",
    "qiyi-reviewer-codereview", "qiyi-reviewer-adversarial", "qiyi-reviewer-edgecase",
)

# pack 全 9 文件（W25-S2 起含 rfc.tmpl.md·W25-S3 起含 artifact-layout.md·与 templates/pack/ 同源）
PACK_FILES = (
    "artifact-layout.md", "contract.tmpl.yaml", "feishu-sync.md", "flag.tmpl.yaml",
    "rfc-approved.tmpl.ini", "rfc.tmpl.md", "scenario-routing.md", "skill-map.md",
    "uat.tmpl.md",
)


# ─────────────────────────────────────────────────────────────────────────────
# helpers
# ─────────────────────────────────────────────────────────────────────────────

def _sha256(path: Path) -> str:
    """测试侧独立算 SHA-256（与生产实现解耦 · 黄金值不依赖被测代码）。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _agent_md(name: str, version: str, body_marker: str) -> str:
    """造最小合法 agent md（frontmatter 含 version + 可变 body）。"""
    return (
        "---\n"
        f"name: {name}\n"
        f"description: test agent {name}\n"
        "tools: Read, Write\n"
        f"version: {version}\n"
        "model: inherit\n"
        "---\n\n"
        f"# {name} body {body_marker}\n"
    )


def _seed_real_agents_source(repo: Path) -> Path:
    """在 fake plugin 源 repo 内装真实 7 agent 模板（收敛权威源·黄金基线）。

    返回 agents 源目录路径（= 收敛源）。
    """
    dst = repo / "templates" / "agents"
    dst.mkdir(parents=True, exist_ok=True)
    for f in TEMPLATES_AGENTS.glob("*.md"):
        (dst / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _seed_real_pack_source(repo: Path) -> Path:
    """在 fake plugin 源 repo 内装真实 pack 7 文件（收敛权威源）。"""
    dst = repo / "templates" / "pack"
    dst.mkdir(parents=True, exist_ok=True)
    for f in TEMPLATES_PACK.iterdir():
        if f.is_file():
            (dst / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    return dst


def _make_self_repo(tmp_path: Path) -> Path:
    """开发态 fixture：满足 is_self_repo() 三判据 AND（basename + qiyi-generator.md + pack/）。"""
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    _seed_real_agents_source(repo)   # 含 qiyi-generator.md 指纹 + pack 源
    _seed_real_pack_source(repo)
    (repo / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵（is_self_repo 新判据 #2/#3）
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    return repo


def _make_biz_project(tmp_path: Path) -> Path:
    """使用态 fixture：普通业务项目（is_self_repo()=False）。"""
    repo = tmp_path / "sky-policy-review"
    repo.mkdir()
    return repo


@pytest.fixture
def usage_env(tmp_path, monkeypatch):
    """使用态完整隔离环境：fake HOME + fake plugin 源 + 业务项目根。

    返回 dict：
      home          : 隔离 fake HOME（~/.claude/）
      agents_target : ~/.claude/agents/（agent 落位/收敛目标·SKY_AGENTS_TARGET 注入）
      src_agents    : fake plugin 源 templates/agents/（收敛权威源）
      src_pack   : fake plugin 源 templates/pack/
      biz           : 业务项目根（is_self_repo=False）
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")

    agents_target = iso_home / ".claude" / "agents"
    agents_target.mkdir(parents=True)
    monkeypatch.setenv("SKY_AGENTS_TARGET", str(agents_target))

    src_root = tmp_path / "plugin_src"
    src_agents = _seed_real_agents_source(src_root)
    src_pack = _seed_real_pack_source(src_root)

    biz = _make_biz_project(tmp_path)
    return {
        "home": iso_home,
        "agents_target": agents_target,
        "src_agents": src_agents,
        "src_pack": src_pack,
        "biz": biz,
    }


def _install_all_agents_at_source(agents_target: Path, src_agents: Path) -> None:
    """把 7 agent 源逐字拷入落位目录（基线：使用态 == 源）。"""
    for n in AGENT_NAMES:
        (agents_target / f"{n}.md").write_text(
            (src_agents / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")


# ═════════════════════════════════════════════════════════════════════════════
# AC1 — 旧（内容篡改）agent → 收敛后逐文件 SHA-256 == 源（旧→覆盖）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_stale_agent_converges_to_source_sha256(usage_env):
    """AC1：使用态 qiyi-planner.md 篡改（与源 SHA-256 不等）→ 收敛覆盖为源。

    反例（fail）：仅「存在即跳过」→ 篡改版永驻（旧版漂移修不掉·RFC ① 根因）。
    """
    agents_target = usage_env["agents_target"]
    src_agents = usage_env["src_agents"]
    # 基线装齐，再篡改 qiyi-planner.md（保持 version 不变·内容 body 改）
    _install_all_agents_at_source(agents_target, src_agents)
    tampered = (src_agents / "qiyi-planner.md").read_text(encoding="utf-8") + "\nTAMPERED DRIFT\n"
    (agents_target / "qiyi-planner.md").write_text(tampered, encoding="utf-8")
    assert _sha256(agents_target / "qiyi-planner.md") != _sha256(src_agents / "qiyi-planner.md")

    result = ec.converge_agents(agents_target=agents_target, src_agents=src_agents)

    # 1) 收敛后 SHA-256 == 源（篡改被覆盖）
    assert _sha256(agents_target / "qiyi-planner.md") == _sha256(src_agents / "qiyi-planner.md")
    # 2) 收敛动作回执标记 stale→覆盖（repaired 含该文件）
    repaired_names = {Path(p).stem for p in result.get("repaired", [])}
    assert "qiyi-planner" in repaired_names


# ═════════════════════════════════════════════════════════════════════════════
# AC2 — 多（造废弃 sky-x.md）→ 遮蔽清理删除多余文件（多→清理）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_orphan_agent_cleaned_up(usage_env):
    """AC2（round2 簇B 闭合删除）：使用态本 skill 历史废弃 agent（denylist 内·sky-agent-watchdog）
    → 清理删除·解遮蔽；未知 sky-*（denylist 外）保留·不误删。

    反例（fail·round1 开放删除）：删所有非源清单 sky-* → 误删别 skill / 用户的 sky- agent
      （round1 路2 抓 qiyi-orchestrator 被删 = HIGH 真自伤）。
    """
    agents_target = usage_env["agents_target"]
    src_agents = usage_env["src_agents"]
    _install_all_agents_at_source(agents_target, src_agents)
    # denylist 内本 skill 历史废弃 agent → 应删（解遮蔽）
    deprecated = agents_target / "sky-agent-watchdog.md"
    deprecated.write_text("# deprecated watchdog (v3.2.0 删)", encoding="utf-8")
    # denylist 外未知 sky-* agent → 应保留（round2 簇B 防误删·别 skill/用户自有）
    unknown = agents_target / "qiyi-orchestrator.md"
    unknown.write_text("# orchestrator 载体（非 7 件套·不该被删）", encoding="utf-8")

    ec.converge_agents(agents_target=agents_target, src_agents=src_agents)

    # 1) denylist 内废弃文件被清理删除（解遮蔽）
    assert not (agents_target / "sky-agent-watchdog.md").exists()
    # 2) denylist 外未知 sky-* 保留（不误删·round2 簇B 治根）
    assert (agents_target / "qiyi-orchestrator.md").exists()
    # 3) 源清单内 7 个 agent 仍在位（清理不误伤合法 agent）—— 逐项独立断言
    for n in AGENT_NAMES:
        assert (agents_target / f"{n}.md").exists()


# ═════════════════════════════════════════════════════════════════════════════
# AC3 — 缺（删一个 agent）→ 收敛装回（缺→装入）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_missing_agent_installed_back(usage_env):
    """AC3：删除使用态 qiyi-generator.md → 收敛装回 + SHA-256 == 源。"""
    agents_target = usage_env["agents_target"]
    src_agents = usage_env["src_agents"]
    _install_all_agents_at_source(agents_target, src_agents)
    (agents_target / "qiyi-generator.md").unlink()
    assert not (agents_target / "qiyi-generator.md").exists()

    ec.converge_agents(agents_target=agents_target, src_agents=src_agents)

    # 1) 缺件装回
    assert (agents_target / "qiyi-generator.md").exists()
    # 2) 装回后 SHA-256 == 源
    assert _sha256(agents_target / "qiyi-generator.md") == _sha256(src_agents / "qiyi-generator.md")


# ═════════════════════════════════════════════════════════════════════════════
# AC4 — 已一致（使用态==源）→ no-op 幂等（不重复写盘）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_already_converged_is_noop_idempotent(usage_env):
    """AC4：使用态全部 agent SHA-256 已 == 源 → 收敛 no-op（repaired 空 + mtime 不变）。

    反例（fail）：每次都重写 → 非幂等。
    """
    agents_target = usage_env["agents_target"]
    src_agents = usage_env["src_agents"]
    _install_all_agents_at_source(agents_target, src_agents)
    # 记录收敛前 mtime（纳秒精度·不重复写盘则不变）
    before_mtime = {n: (agents_target / f"{n}.md").stat().st_mtime_ns for n in AGENT_NAMES}

    result = ec.converge_agents(agents_target=agents_target, src_agents=src_agents)

    # 1) repaired 为空 []（无文件被写）
    assert result.get("repaired", []) == []
    # 2) 各 agent mtime 不变（不重复写盘·幂等）—— 逐项独立断言
    for n in AGENT_NAMES:
        after = (agents_target / f"{n}.md").stat().st_mtime_ns
        assert after == before_mtime[n]


# ═════════════════════════════════════════════════════════════════════════════
# AC5 — 开发态（is_self_repo=True）→ 全面豁免收敛（保护 templates 源·走 dogfood）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_self_repo_dev_mode_exempt_from_converge(tmp_path, monkeypatch):
    """AC5：is_self_repo=True → 收敛全面豁免（不写 templates 源 + pack 自指豁免）。

    反例（fail）：开发态收敛覆盖 templates 源 = 自我复制污染开发仓 git（§4.5 风险）。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")

    repo = _make_self_repo(tmp_path)
    assert ec.is_self_repo(repo) is True

    # 收敛前快照 templates/agents/*.md 字节（保护源·收敛从不写 templates）
    tmpl_agents = repo / "templates" / "agents"
    before_bytes = {p.name: p.read_bytes() for p in tmpl_agents.glob("*.md")}

    result = ec.converge_environment(project_root=repo)

    # 1) 开发态收敛全面豁免（stage 判定为 dev · 不进收敛主体）
    assert result.get("stage") == "dev"
    assert result.get("exempt") is True
    # 2) templates/agents/*.md 字节级不变（保护源）—— 逐文件独立断言
    after_bytes = {p.name: p.read_bytes() for p in tmpl_agents.glob("*.md")}
    assert set(after_bytes.keys()) == set(before_bytes.keys())
    for name, b in before_bytes.items():
        assert after_bytes[name] == b
    # 3) pack 项目级自指豁免（不装 .sky/pack/）
    assert not (repo / ".sky" / "pack").exists()


# ═════════════════════════════════════════════════════════════════════════════
# AC6 — 使用态（is_self_repo=False）→ 进收敛（agent + pack + CLAUDE.md 段）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_usage_mode_enters_converge(usage_env):
    """AC6：is_self_repo=False + 三类对象有漂移 → 进收敛（三类各到 == 源）。"""
    biz = usage_env["biz"]
    agents_target = usage_env["agents_target"]
    src_agents = usage_env["src_agents"]
    src_pack = usage_env["src_pack"]
    assert ec.is_self_repo(biz) is False

    # 三类对象造漂移：agent 缺一个 / pack 缺一个 / CLAUDE.md §3 段漂移
    _install_all_agents_at_source(agents_target, src_agents)
    (agents_target / "qiyi-evaluator.md").unlink()
    # CLAUDE.md §3 段漂移：装一个旧版块（含 marker 但内容不等源）
    block_src = (CLAUDE_MD_BLOCK_SRC.read_text(encoding="utf-8"))
    # 用源里稳定真实字面构造漂移（不绑死阶段号·W19-S3 #16 取消回写后阶段号重排为 6）
    drifted_block = block_src.replace("Deployer 上线", "OLD DRIFTED STAGE")
    (biz / "CLAUDE.md").write_text("# biz project\n\n用户自有内容\n\n" + drifted_block, encoding="utf-8")

    result = ec.converge_environment(
        project_root=biz, agents_target=agents_target,
        src_agents=src_agents, src_pack=src_pack,
        claude_md_block_src=CLAUDE_MD_BLOCK_SRC)

    # 进收敛（stage=usage·非豁免）
    assert result.get("stage") == "usage"
    # 1) agent 收敛已发布版（缺件装回 + 全部 SHA-256 == 源）
    for n in AGENT_NAMES:
        assert (agents_target / f"{n}.md").exists()
        assert _sha256(agents_target / f"{n}.md") == _sha256(src_agents / f"{n}.md")
    # 2) W26-S1 P25/DR1 退役：pack 不装 .sky/pack 副本（原装 SHA-256==源·退役后不装·读 plugin 正本）
    pack_target = biz / ".sky" / "pack"
    assert not pack_target.exists()
    # 3) CLAUDE.md §3 段收敛已发布版（块内容 == 源）
    converged_md = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert "OLD DRIFTED STAGE" not in converged_md
    assert "Deployer 上线" in converged_md


# ═════════════════════════════════════════════════════════════════════════════
# AC7 → W26-S1 P25/DR1 退役：使用态 converge_pack 不装 .sky/pack 副本·清存量（读 plugin 正本）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_pack_seven_files_converge_to_source(usage_env):
    """AC7 → P25/DR1 退役：使用态 .sky/pack/ 存量副本 → converge_pack 清存量（不装·读 plugin 正本）。

    ⚠️ W26-S1 P25/DR1 退役适配（RFC §3.7）：原 AC7 验证「使用态 .sky/pack 篡改/缺失 → converge
    逐文件收敛 SHA-256==源」（装副本契约）·该契约已退役（.sky/pack 副本零消费方·读 plugin 正本）。
    退役后 converge_pack = 清存量（不装）·本测试改验退役语义（逐项独立断言）。
    """
    biz = usage_env["biz"]
    src_pack = usage_env["src_pack"]
    assert ec.is_self_repo(biz) is False
    pack_target = biz / ".sky" / "pack"
    pack_target.mkdir(parents=True)
    # 造存量副本（部分篡改 + 部分缺失·退役后整个 .sky/pack 应被清·不再逐文件收敛）
    for fn in PACK_FILES:
        if fn == "skill-map.md":
            continue  # 缺失
        content = (src_pack / fn).read_text(encoding="utf-8")
        if fn == "flag.tmpl.yaml":
            content = content + "\nTAMPERED\n"  # 篡改
        (pack_target / fn).write_text(content, encoding="utf-8")

    result = ec.converge_pack(project_root=biz, src_pack=src_pack)

    # 断言 1（独立·DR1 清存量）：整个 .sky/pack/ 存量副本被清（退役·不装·读 plugin 正本）
    assert not pack_target.exists()
    # 断言 2（独立·退役态 ok）：converge_pack 回执 status==ok（清存量后无副本=退役正确态）
    assert result["status"] == "ok"
    # 断言 3（独立·清存量回执可审计）：cleaned 含被清的存量文件（DR1 清前 log 回执）
    cleaned_names = {Path(p).name for p in result.get("cleaned", [])}
    assert "contract.tmpl.yaml" in cleaned_names


# ═════════════════════════════════════════════════════════════════════════════
# AC8 — pack 项目级自指豁免「保持」（开发态不装 .sky/pack/·非新增）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_pack_self_repo_exempt_preserved(tmp_path, monkeypatch):
    """AC8：is_self_repo=True → pack 豁免保持（不装 .sky/pack/ + 输出含 self-repo exempt）。"""
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")

    repo = _make_self_repo(tmp_path)
    assert ec.is_self_repo(repo) is True

    result = ec.converge_pack(project_root=repo)

    # 1) 开发仓不装 .sky/pack/（豁免保持）
    assert not (repo / ".sky" / "pack").exists()
    # 2) pack 输出含 self-repo exempt（豁免语义沿用 CHORE-1）
    assert ec.SELF_REPO_EXEMPT_MSG in result.get("status", "")


# ═════════════════════════════════════════════════════════════════════════════
# AC9 — CLAUDE.md §3 段使用态收敛到 == claude-md-block.md 源
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_claude_md_section_converges_to_source(usage_env):
    """AC9：使用态 CLAUDE.md §3 段漂移（与 claude-md-block.md 不等）→ 收敛到 == 源 + 其余段保留。

    反例（fail）：现状「缺补/冲突报」→ 已存在的旧版 §3 段不被收敛修复。
    """
    biz = usage_env["biz"]
    assert ec.is_self_repo(biz) is False
    block_src = CLAUDE_MD_BLOCK_SRC.read_text(encoding="utf-8")
    # 块漂移：marker 在但内容被改（_proj_claude_md_ok 谓词仍 True → 现状会跳过·AC9 反例）
    drifted_block = block_src.replace("Generator(TDD)", "OLD_GENERATOR_DRIFT")
    user_own = "# biz project CLAUDE.md\n\n## 自有段\n\n用户独有内容必须保留\n\n"
    (biz / "CLAUDE.md").write_text(user_own + drifted_block, encoding="utf-8")

    ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    converged = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    # 1) §3 段收敛到 == 源内容（漂移字面消失·源字面在）
    assert "OLD_GENERATOR_DRIFT" not in converged
    assert "Generator(TDD)" in converged
    # 块整体内容 == 源（去除两端空白后块片段存在于收敛结果）
    assert block_src.strip() in converged
    # 2) §3 段之外用户自有内容保留不丢
    assert "用户独有内容必须保留" in converged
    assert "## 自有段" in converged


# ═════════════════════════════════════════════════════════════════════════════
# round2 簇A+E — §3 块 sentinel 双标记边界（块后内容保留 + marker 行锚）+ 原子写
#   round1 路3 HIGH（块后内容截断丢·破坏 AC9）+ 路2 med（非原子写）治根。
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_claude_md_section_preserves_content_after_block(usage_env):
    """round2 簇A（round1 路3 HIGH·破坏 AC9）：§3 块**之后**有用户内容 → 收敛只替换块体、
    块后用户内容保留不丢（sentinel 双标记精确边界·非 marker→EOF 整段吞）。

    反例（fail·round1 marker→EOF）：marker 后整段替换 → 块后用户 §4/§5 永久丢失。
    """
    biz = usage_env["biz"]
    block_src = CLAUDE_MD_BLOCK_SRC.read_text(encoding="utf-8")
    drifted_block = block_src.replace("Generator(TDD)", "OLD_GENERATOR_DRIFT")
    user_before = "# biz CLAUDE.md\n\n## 1 自有前段\n\n块前用户内容\n\n"
    user_after = "\n\n## 9 自有后段\n\n块后用户内容必须保留\n"
    (biz / "CLAUDE.md").write_text(user_before + drifted_block + user_after, encoding="utf-8")

    ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    converged = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    # 1) §3 块收敛到 == 源（漂移消失·源在）—— 逐项独立断言
    assert "OLD_GENERATOR_DRIFT" not in converged
    assert "Generator(TDD)" in converged
    # 2) 块前用户内容保留
    assert "块前用户内容" in converged
    # 3) 块后用户内容保留（簇A 核心·round1 路3 抓的数据丢失）—— 逐项独立断言
    assert "块后用户内容必须保留" in converged
    assert "## 9 自有后段" in converged


def test_w19_s1_claude_md_section_marker_in_user_content_not_misfire(usage_env):
    """round2 簇A（round1 路3 med）：用户内容含旧 marker 字面但非块（行内引用·非行首）→
    不误命中截断（sentinel 优先 + 旧 marker 迁移行锚定）。

    反例（fail·round1 cur.find 子串匹配）：marker 子串命中用户内容 → 从那截断丢内容。
    """
    biz = usage_env["biz"]
    # 用户内容里行内引用 marker 字面（非行首），且无 sentinel 块
    user_md = (
        "# biz CLAUDE.md\n\n## 说明\n\n"
        "参见 `# CLAUDE.md 项目级模板段` 这一节的约定。\n\n"
        "## 自有\n\n用户独有内容不能丢\n"
    )
    (biz / "CLAUDE.md").write_text(user_md, encoding="utf-8")

    ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    converged = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    # 1) 用户原内容全保留（marker 行内引用不被误当块截断）—— 逐项独立断言
    assert "用户独有内容不能丢" in converged
    assert "参见 `# CLAUDE.md 项目级模板段` 这一节的约定。" in converged
    assert "## 自有" in converged
    # 2) §3 块缺补首装 append（无真块 → 装入源块）
    assert "Generator(TDD)" in converged


def test_w19_s1_claude_md_section_legacy_block_migrates_to_sentinel(usage_env):
    """round2 簇A：旧块（无 sentinel·历史装的·只有旧 marker）→ 迁移为带 sentinel 的源块
    （首次收敛迁移·后续走 sentinel 精确替换·迁移后幂等）。
    """
    biz = usage_env["biz"]
    block_src = CLAUDE_MD_BLOCK_SRC.read_text(encoding="utf-8")
    # 构造旧块：取旧 marker 起的正文、去掉 END sentinel（模拟历史无 sentinel 装载）
    legacy_body = block_src[block_src.find(ec._CLAUDE_MD_BLOCK_MARKER):]
    legacy_body = legacy_body.replace(ec._CLAUDE_MD_BLOCK_END_MARK, "").rstrip("\n")
    user_own = "# biz CLAUDE.md\n\n## 自有\n\n用户内容\n\n"
    (biz / "CLAUDE.md").write_text(user_own + legacy_body, encoding="utf-8")

    ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    converged = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    # 1) 迁移后块带 sentinel（BEGIN + END）—— 逐项独立断言
    assert ec._CLAUDE_MD_BLOCK_BEGIN_MARK in converged
    assert ec._CLAUDE_MD_BLOCK_END_MARK in converged
    # 2) 用户内容保留
    assert "用户内容" in converged
    # 3) 迁移后再收敛幂等（== 源·no-op 不写盘）
    before = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)
    after = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert after == before


def test_w19_s1_atomic_write_text_failsafe_no_residue_on_replace_error(usage_env, monkeypatch):
    """round2 簇E（round1 路2 med）：原子写 helper（mkstemp+os.replace）replace 失败 →
    原文件不变 + 无 .tmp 残留（半截损坏防护·复用 _write_global_identity 模式）。

    反例（fail·round1 裸 write_text）：写一半中断 → CLAUDE.md 截断成半截损坏。
    """
    biz = usage_env["biz"]
    target = biz / "CLAUDE.md"
    target.write_text("原内容必须不变\n", encoding="utf-8")

    def _boom(src, dst):
        raise OSError("simulated replace failure")
    monkeypatch.setattr(ec.os, "replace", _boom)

    with pytest.raises(OSError):
        ec._atomic_write_text(target, "新内容")

    # 1) 原文件字节不变（replace 失败·原子性·不留半截）
    assert target.read_text(encoding="utf-8") == "原内容必须不变\n"
    # 2) 无 .tmp 残留（失败清理 tmp）
    assert list(biz.glob("*.tmp")) == []


# ═════════════════════════════════════════════════════════════════════════════
# round3 簇A — sentinel 严格配对（破坏的 sentinel 报 broken 交人工·不 marker→EOF 吞内容）
#   round2 复检路2 抓：半sentinel/END<BEGIN/双BEGIN 落迁移分支吞块后内容（round1 HIGH 复活）。
#   治根：有 BEGIN 则要求唯一有序 BEGIN+END 才精确替换；破坏 → 报 broken（保护>修漂移）。
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_claude_md_section_half_sentinel_reports_broken_not_truncate(usage_env):
    """round3 簇A（round2 复检路2 HIGH）：半 sentinel（BEGIN 在·END 被删）+ 块后用户内容 →
    报 broken 交人工·不 marker→EOF 吞块后内容（消 round1 HIGH 在半 sentinel 路径复活）。

    反例（fail·round2）：end_idx=-1 → 精确替换 False → 落 marker 迁移 marker→EOF 吞 user_after。
    """
    biz = usage_env["biz"]
    block_src = CLAUDE_MD_BLOCK_SRC.read_text(encoding="utf-8")
    # 半 sentinel：保留 BEGIN + 块体，删掉 END sentinel（模拟用户编辑误删尾行）
    half = block_src.replace(ec._CLAUDE_MD_BLOCK_END_MARK, "").rstrip("\n")
    user_after = "\n\n## 9 块后用户段\n\n块后内容绝不能被吞\n"
    original = half + user_after
    (biz / "CLAUDE.md").write_text(original, encoding="utf-8")

    result = ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    # 1) 报 broken 交人工（不自动覆盖·sentinel 配对异常）
    assert result["status"] == "broken"
    # 2) 文件不被改动（broken 不写盘）—— 逐项独立断言
    after = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert after == original
    # 3) 块后用户内容保留（消 HIGH 吞内容）
    assert "块后内容绝不能被吞" in after


def test_w19_s1_claude_md_section_duplicate_end_reports_broken(usage_env):
    """round3 簇A（round2 复检路2 MED·round3 收尾命名澄清）：用户块前引用 END sentinel 字面
    （全文多 END·end_count=2）→ 配对异常 → 报 broken·不迁移吞内容。

    注：实际判据是 end_count!=1（多 END），非位置序——`find(END, begin_idx+)` 已使 end_idx≥begin_idx，
      「单 END 物理早于 BEGIN」在本 sentinel 设计下（BEGIN/END 不同前缀）构造不出。原名 end_before_begin
      易误导维护者，改 duplicate_end（与 duplicate_begin 对称）。
    反例（fail·round2）：精确替换条件不严 → 迁移 marker→EOF 吞内容。
    """
    biz = usage_env["biz"]
    block_src = CLAUDE_MD_BLOCK_SRC.read_text(encoding="utf-8")
    # 用户在块前引用 END 字面（文档说明），后面才是真块（→ 全文 2 个 END）
    user_doc = f"# biz CLAUDE.md\n\n## 说明\n\n块以 `{ec._CLAUDE_MD_BLOCK_END_MARK}` 结尾。\n\n"
    user_after = "\n\n## 自有\n\n块后内容保留\n"
    original = user_doc + block_src.rstrip("\n") + user_after
    (biz / "CLAUDE.md").write_text(original, encoding="utf-8")

    result = ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    # 1) 报 broken（多 END 配对异常）
    assert result["status"] == "broken"
    # 2) 文件不动·用户内容全保留 —— 逐项独立断言
    after = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert after == original
    assert "块后内容保留" in after


def test_w19_s1_claude_md_section_duplicate_begin_reports_broken(usage_env):
    """round3 簇A（round2 复检路2 MED）：用户粘贴含 BEGIN sentinel 字面的说明 + 真块（双 BEGIN）
    → 配对异常 → 报 broken·不吞用户文档内容。

    反例（fail·round2）：find 取首个 BEGIN（用户的）→ 替换用户 BEGIN 到真块 END 吞用户文档。
    """
    biz = usage_env["biz"]
    block_src = CLAUDE_MD_BLOCK_SRC.read_text(encoding="utf-8")
    user_doc = (f"# biz CLAUDE.md\n\n## 说明\n\n自愈块以 `{ec._CLAUDE_MD_BLOCK_BEGIN_MARK}` "
                f"开头。\n\n用户文档内容保留\n\n")
    original = user_doc + block_src.rstrip("\n") + "\n"
    (biz / "CLAUDE.md").write_text(original, encoding="utf-8")

    result = ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    # 1) 报 broken（多 BEGIN 配对异常）
    assert result["status"] == "broken"
    # 2) 文件不动·用户文档内容保留（不被吞）—— 逐项独立断言（round3 收尾 F4·与姊妹 broken 测试对齐）
    after = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert after == original
    assert "用户文档内容保留" in after


def test_w19_s1_claude_md_section_orphan_end_no_begin_reports_broken(usage_env):
    """round3 收尾 F1（复检路3 LOW）：孤 END（无 BEGIN·有 END 残片）→ 报 broken·补 count 矩阵
    盲区（避免 append 后出现 3 sentinel 下次卡 broken·收敛幂等到稳态·与有 BEGIN 半 sentinel 对称）。
    """
    biz = usage_env["biz"]
    # 孤 END：用户内容含 END sentinel 字面·无 BEGIN·无旧 marker
    user_md = (f"# biz CLAUDE.md\n\n## 自有\n\n残留 `{ec._CLAUDE_MD_BLOCK_END_MARK}` 孤 END 片\n\n"
               f"用户内容保留\n")
    (biz / "CLAUDE.md").write_text(user_md, encoding="utf-8")

    result = ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    # 1) 报 broken（孤 END 残片·sentinel 不完整）
    assert result["status"] == "broken"
    # 2) 文件不动·用户内容保留 —— 逐项独立断言
    after = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    assert after == user_md
    assert "用户内容保留" in after


@pytest.mark.xfail(reason="accepted limitation（round3 Sky 拍板）：真旧块(无 sentinel)无可靠结束"
                          "边界，迁移 marker→EOF 丢块后内容一次。触发面=所有 v3.3.0 前存量项目首次"
                          "升级（都无 sentinel·都走迁移分支）·丢失面=其中旧块后有用户内容者（旧块默认"
                          "append 末尾·块后多无内容·仅丢一次·迁移后带 sentinel 后续精确保留）。治根需"
                          "启发式探测边界(块内含 ## 不可靠)。⚠️ 非掩盖·UAT 标注·治根入 backlog。",
                   strict=False)
def test_w19_s1_claude_md_section_legacy_block_after_content_ideally_preserved(usage_env):
    """round3 簇A accepted limitation（round2 复检路1 MED）：真旧块(无 sentinel)后有用户内容·
    理想应保留。当前 marker→EOF 迁移丢一次（xfail 标注·非掩盖）。
    """
    biz = usage_env["biz"]
    block_src = CLAUDE_MD_BLOCK_SRC.read_text(encoding="utf-8")
    # 真旧块：去 BEGIN + END sentinel（仅旧 marker 起的正文·模拟 v3.3.0 历史装载）
    legacy_body = block_src[block_src.find(ec._CLAUDE_MD_BLOCK_MARKER):]
    legacy_body = legacy_body.replace(ec._CLAUDE_MD_BLOCK_END_MARK, "").rstrip("\n")
    user_own = "# biz CLAUDE.md\n\n## 自有\n\n用户内容\n\n"
    (biz / "CLAUDE.md").write_text(
        user_own + legacy_body + "\n\n## 块后\n\n旧块后内容\n", encoding="utf-8")

    ec.converge_claude_md_section(project_root=biz, block_src=CLAUDE_MD_BLOCK_SRC)

    converged = (biz / "CLAUDE.md").read_text(encoding="utf-8")
    # 理想：旧块后内容也保留（当前 xfail·旧块边界不可靠·accepted limitation）
    assert "旧块后内容" in converged


# ═════════════════════════════════════════════════════════════════════════════
# AC10 — 收敛权威源 = SKILL_ROOT/templates/（相对 __file__·非 CLAUDE_PLUGIN_ROOT）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_converge_source_is_skill_root_relative_to_file(monkeypatch):
    """AC10：收敛源解析为运行脚本所在 SKILL_ROOT/templates/，不依赖 CLAUDE_PLUGIN_ROOT 环境变量。"""
    # 1) 收敛源解析为运行脚本所在 SKILL_ROOT/templates/（相对 __file__）
    resolved = ec.converge_source_root()
    expected = Path(ec.__file__).resolve().parent.parent / "templates"
    assert resolved == expected
    # SKILL_ROOT 即脚本上级目录（§4.3 源相对脚本自身位置）
    assert ec.SKILL_ROOT == Path(ec.__file__).resolve().parent.parent

    # 2) 不依赖 CLAUDE_PLUGIN_ROOT 环境变量定位源（设了一个假值也不改变解析结果）
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", "/nonexistent/fake/plugin/root")
    resolved_after = ec.converge_source_root()
    assert resolved_after == expected
    assert "/nonexistent/fake/plugin/root" not in str(resolved_after)


# ═════════════════════════════════════════════════════════════════════════════
# AC11 — 模板源解析异常 → fail-safe 不执行覆盖（保护 > 修漂移）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_source_resolve_error_failsafe_no_overwrite(usage_env):
    """AC11：模板源不可读/缺失 → fail-safe 不覆盖 + 使用态副本字节级不变。

    反例（fail）：源解析失败仍覆盖 → 拿坏源覆盖好副本。
    """
    biz = usage_env["biz"]
    agents_target = usage_env["agents_target"]
    src_agents = usage_env["src_agents"]
    # 使用态先装一份现有 agent（待保护的好副本）
    _install_all_agents_at_source(agents_target, src_agents)
    before_bytes = {n: (agents_target / f"{n}.md").read_bytes() for n in AGENT_NAMES}

    # 源目录不存在（模拟解析异常）
    bad_src = biz / "nonexistent_templates_agents"
    assert not bad_src.exists()
    result = ec.converge_agents(agents_target=agents_target, src_agents=bad_src)

    # 1) 不执行任何覆盖（保护 > 修漂移·fail-safe 标记）
    assert result.get("failsafe") is True
    assert result.get("repaired", []) == []
    # 2) 使用态副本字节级不变（源异常时不破坏现有使用态）—— 逐文件独立断言
    for n in AGENT_NAMES:
        assert (agents_target / f"{n}.md").read_bytes() == before_bytes[n]


# ═════════════════════════════════════════════════════════════════════════════
# AC12 — 扩展非重写 + 跨平台 Path.home() 零硬编码沿用（向后兼容）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_extends_not_stubs_and_no_hardcoded_home():
    """AC12：既有 check/repair 函数签名向后兼容（扩展非重写）+ 收敛逻辑无硬编码 HOME。"""
    # 1) 既有 check/repair 函数仍在位且可调用（扩展非重写·未被同名 stub 覆盖）
    #    逐函数独立断言（每个既有上线函数仍 callable）
    assert callable(ec.check_prompts_hook)
    assert callable(ec.repair_prompts_hook)
    assert callable(ec.check_pack)
    assert callable(ec.repair_pack)
    assert callable(ec.repair_claude_md)
    assert callable(ec.run_repair)
    assert callable(ec.is_self_repo)
    # 新增收敛函数也在位
    assert callable(ec.converge_environment)
    assert callable(ec.converge_agents)
    assert callable(ec.converge_pack)
    assert callable(ec.converge_claude_md_section)

    # 2) 收敛逻辑无硬编码 HOME 路径（源码 grep 无 /Users/ /home/ 字面·走 _home()/Path.home()）
    src = ENV_CHECK_PY.read_text(encoding="utf-8")
    # 逐 pattern 独立断言（禁 or）
    assert "/Users/" not in src
    assert "/home/" not in src
    # 收敛仍走运行时 HOME 解析（_home() helper 在位）
    assert "_home()" in src
    assert "def _home(" in src


# ═════════════════════════════════════════════════════════════════════════════
# AC13 — version 与源相同但内容篡改 → SHA-256 检测漂移并收敛（替换验证·版本号比对会漏）
# ═════════════════════════════════════════════════════════════════════════════
def test_w19_s1_same_version_tampered_content_still_converges_sha256(usage_env):
    """AC13（替换核心动机）：version 字段与源**相同**但 body 篡改（SHA-256 不等）→ 收敛覆盖。

    反例（fail）：仍用版本号比对 → version 相同即跳过 → 篡改内容永驻（版本号比对漏检）。
    这是 SHA-256 **替换** _landed_version_outdated 要消除的缺口。
    """
    agents_target = usage_env["agents_target"]
    src_agents = usage_env["src_agents"]
    _install_all_agents_at_source(agents_target, src_agents)

    # 取源 qiyi-planner.md 的 version 字段，造一个 version 完全相同但 body 篡改的落位文件
    src_text = (src_agents / "qiyi-planner.md").read_text(encoding="utf-8")
    src_version = ec._parse_template_version(src_text)
    # 前置：源 agent version 解析为 (X,Y,Z) 三元组（AC13「version 相同」场景成立基础·非 is-not-None 浅断言）
    assert isinstance(src_version, tuple), "源 agent version 应解析为元组（AC13 前置）"
    assert len(src_version) == 3, "源 agent version 应为 (X,Y,Z) 三元组（AC13 前置）"
    # body 篡改但 version 行原样保留（关键：version 相同·SHA-256 不同）
    tampered = src_text + "\n# SAME VERSION BUT TAMPERED BODY\n"
    (agents_target / "qiyi-planner.md").write_text(tampered, encoding="utf-8")
    landed_version = ec._parse_template_version(tampered)
    # 前置确认场景成立：version 相同 + SHA-256 不同（版本号比对会判「相等→跳过」漏检）
    assert landed_version == src_version
    assert _sha256(agents_target / "qiyi-planner.md") != _sha256(src_agents / "qiyi-planner.md")
    # 前置确认：旧版本号比对此 case 会漏（_landed_version_outdated 返回 False = 不覆盖）
    assert ec._content_drifted(agents_target / "qiyi-planner.md", src_agents / "qiyi-planner.md") is True

    ec.converge_agents(agents_target=agents_target, src_agents=src_agents)

    # 1) 收敛后 SHA-256 == 源（version 相同但内容漂移被 SHA-256 检测并覆盖）
    assert _sha256(agents_target / "qiyi-planner.md") == _sha256(src_agents / "qiyi-planner.md")
    # 2) 篡改 body 标记消失（被源覆盖·确认真收敛而非跳过）
    converged = (agents_target / "qiyi-planner.md").read_text(encoding="utf-8")
    assert "SAME VERSION BUT TAMPERED BODY" not in converged
