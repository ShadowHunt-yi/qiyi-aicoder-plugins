"""W21-S2 — check 四病症扫描（项目级 + 全局级两处·只读诊断）。

绑 contract.yaml W21-S2 段（design_points: check_four_symptoms / _detect_drift /
_detect_orphan_residual / _detect_redundant / _detect_pileup / _global_agents_dir /
AGENT_NAMES + acceptance 6 个 test_id）
+ uat/W21-S2.md（AC1-AC6）+ W21-RFC-v0.7.md §1.6（四病症表）+ §1.2（检测范围）+ §3.2（实测脏数据）。

设计要点（RFC §1.6 + §1.2 定案）：
  check 模式 = 只读诊断·逐类产物（agent/脚本/memory/通用规则/身份/项目模板）查
  **项目级**（项目内 .claude/agents、.sky）+ **全局级**（~/.claude：agents/scripts/memory）两处，
  对照基线诊断四病症：
    - 漂移（drift）        ：副本内容跟源 SHA-256 不一样（复用 W19 _content_drifted）
    - 废弃残留（orphan）   ：源里已无、旧副本还赖着（按 denylist·复用 W19 _CONVERGE_ORPHAN_DENYLIST）
    - 冗余（redundant）    ：同一份东西多处都有副本
    - 堆积（pileup）       ：plugin cache 旧版本 + 残留 worktree（全新逻辑）

铁律（W15 D1-F · 项目铁律）：
- ⛔ `assert X or Y` 二选一断言禁用；多判据用独立 assert（AC1 两处覆盖 + AC4 冗余 拆独立 assert）。
- ✅ in 集合断言（`assert x in {...}`）合法，非 or 二选一。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
- ✅ tmp_path 构造受控目录·不依赖真实 cwd / 真实 ~/.claude。
- ✅ AC6 只读铁律：扫描前后产物文件字节级不变（扫描前记 sha256·扫描后对比相等）。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，把 checks 目录加入 sys.path 后 import 模块
# （照抄 tests/W21-S1/test_dev_repo_marker_three_criteria.py line 29-36 范式）
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    _CONVERGE_ORPHAN_DENYLIST,
    check_four_symptoms,
    _detect_drift,
    _detect_orphan_residual,
    _detect_pileup,
    _detect_redundant,
)


# ---------------------------------------------------------------------------
# fixture helpers — 受控目录构造（tmp_path·不碰真实环境）
# ---------------------------------------------------------------------------

def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _seed_agents_source(src_dir: Path) -> Path:
    """建 7 核心 agent 的 fake 源（templates/agents/sky-*.md·内容唯一可指纹比对）。"""
    src_dir.mkdir(parents=True, exist_ok=True)
    for n in AGENT_NAMES:
        _write(src_dir / f"{n}.md", f"---\nname: {n}\nversion: 1.0.0\n---\n# {n} 源内容\n")
    return src_dir


def _install_agents_equal_source(landed_dir: Path, src_dir: Path) -> None:
    """把源逐字拷入落位目录（基线：副本 == 源·无漂移）。"""
    landed_dir.mkdir(parents=True, exist_ok=True)
    for n in AGENT_NAMES:
        (landed_dir / f"{n}.md").write_text(
            (src_dir / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")


# ═════════════════════════════════════════════════════════════════════════════
# AC1 — 两处覆盖：四病症扫描每类产物都查项目级 + 全局级两处（独立断言两处都被扫）
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s2_scan_covers_project_and_global_two_places(tmp_path, monkeypatch):
    """AC1：check_four_symptoms 扫描覆盖项目级（.claude/agents·.sky）+ 全局级（~/.claude）
    两处——返回的扫描位清单里两处都出现（拆独立断言·⛔ 禁 assert 项目级 or 全局级）。

    反例（fail）：只扫一处（如只扫全局漏项目级，或反之）→ 漂移/残留/冗余检不全。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))

    # 业务项目（is_self_repo=False·无哨兵）
    biz = tmp_path / "sky-policy-review"
    (biz / ".claude" / "agents").mkdir(parents=True)
    (biz / ".sky").mkdir(parents=True)

    src = _seed_agents_source(tmp_path / "plugin_src" / "agents")

    result = check_four_symptoms(biz, src_agents=src)

    # 返回结构含「被扫描位」可观测清单（scanned_scopes），覆盖两处。
    scopes = result["scanned_scopes"]

    # 项目级被扫（独立断言）
    assert "project" in scopes, f"项目级未在扫描位清单：{scopes}"
    # 全局级被扫（独立断言·拆开·非 or 二选一）
    assert "global" in scopes, f"全局级未在扫描位清单：{scopes}"

    # 进一步：项目级扫描位含项目内 .claude/agents（独立断言路径真落到项目内）
    proj_scanned = [str(p) for p in result["project_scanned_paths"]]
    assert any(str(biz / ".claude" / "agents") in p for p in proj_scanned), (
        f"项目级 .claude/agents 未被扫：{proj_scanned}"
    )
    # 全局级扫描位含 ~/.claude/agents（独立断言路径真落到全局·走 _home()）
    glob_scanned = [str(p) for p in result["global_scanned_paths"]]
    assert any(str(iso_home / ".claude" / "agents") in p for p in glob_scanned), (
        f"全局级 ~/.claude/agents 未被扫：{glob_scanned}"
    )


# ═════════════════════════════════════════════════════════════════════════════
# AC2 — 漂移识别：副本内容与源 SHA-256 不一致 → 诊断为「漂移」
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s2_detect_drift_by_sha256_mismatch(tmp_path):
    """AC2：使用态副本内容被篡改（与源 SHA-256 不等）→ _detect_drift 报该文件漂移。

    反例（fail）：只判 .exists() 不比内容 → 篡改版漏检（W19 ① 根因·SHA-256 才抓得到）。
    """
    src = _seed_agents_source(tmp_path / "src" / "agents")
    landed = tmp_path / "landed" / "agents"
    _install_agents_equal_source(landed, src)

    # 篡改一个副本（内容变·SHA-256 不等源）
    (landed / "qiyi-planner.md").write_text("# TAMPERED 篡改内容\n", encoding="utf-8")

    drifted = _detect_drift(landed, src, AGENT_NAMES)

    # qiyi-planner 被诊断为漂移
    assert "qiyi-planner.md" in drifted, f"篡改副本未被诊断漂移：{drifted}"
    # 未篡改的 qiyi-deployer 不在漂移清单（独立断言·SHA-256 相等不误报）
    assert "qiyi-deployer.md" not in drifted, f"未篡改副本被误报漂移：{drifted}"


def test_w21_s2_detect_drift_uses_w19_content_drifted_predicate(tmp_path):
    """AC2 补充：_detect_drift 复用 W19 _content_drifted 谓词（不重造 SHA-256 比对）。

    缺件（副本不存在但源在）→ _content_drifted 视为漂移（待装）→ 该文件入漂移清单。
    """
    src = _seed_agents_source(tmp_path / "src" / "agents")
    landed = tmp_path / "landed" / "agents"
    landed.mkdir(parents=True)
    # 只装 6 个·qiyi-evaluator 缺（缺件）
    for n in AGENT_NAMES:
        if n == "qiyi-evaluator":
            continue
        (landed / f"{n}.md").write_text(
            (src / f"{n}.md").read_text(encoding="utf-8"), encoding="utf-8")

    drifted = _detect_drift(landed, src, AGENT_NAMES)
    # 缺件视为漂移（_content_drifted 语义：落位缺失但源在 → True）
    assert "qiyi-evaluator.md" in drifted, f"缺件未被 _content_drifted 判漂移：{drifted}"


# ═════════════════════════════════════════════════════════════════════════════
# AC3 — 废弃残留识别：源里已无、旧副本还赖着（denylist 内）→ 诊断为「废弃残留」
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s2_detect_orphan_residual_source_gone(tmp_path):
    """AC3：denylist 内的废弃 agent（sky-agent-watchdog·P2-a 已删源）旧副本还在
    → _detect_orphan_residual 报废弃残留。

    反例（fail）：源已无却不识别 → 死链 agent 永驻（P2-a 治理回潮）。
    """
    target = tmp_path / "agents"
    target.mkdir(parents=True)
    # denylist 内的废弃 agent 旧副本赖着（sky-agent-watchdog 在 _CONVERGE_ORPHAN_DENYLIST）
    (target / "sky-agent-watchdog.md").write_text("# 废弃死链 agent\n", encoding="utf-8")
    # 一个未废弃的合法 agent（不该被报残留）
    (target / "qiyi-planner.md").write_text("# 合法 agent\n", encoding="utf-8")

    residual = _detect_orphan_residual(target)

    # denylist 内废弃残留被识别
    assert "sky-agent-watchdog.md" in residual, f"denylist 废弃残留未识别：{residual}"
    # denylist 外的合法 agent 绝不被报残留（独立断言·防泛删 sky-*·W19 簇B 铁律）
    assert "qiyi-planner.md" not in residual, f"denylist 外合法 agent 被误报残留：{residual}"


def test_w21_s2_detect_orphan_residual_reuses_w19_denylist(tmp_path):
    """AC3 补充：_detect_orphan_residual 默认复用 W19 _CONVERGE_ORPHAN_DENYLIST
    （不重造废弃名单·sky-agent-watchdog 必在内）。
    """
    # 复用契约：默认 denylist == W19 既有闭合 denylist
    assert "sky-agent-watchdog" in _CONVERGE_ORPHAN_DENYLIST

    target = tmp_path / "agents"
    target.mkdir(parents=True)
    # 不显式传 denylist → 默认走 _CONVERGE_ORPHAN_DENYLIST
    (target / "sky-agent-watchdog.md").write_text("# x\n", encoding="utf-8")
    residual = _detect_orphan_residual(target)
    assert "sky-agent-watchdog.md" in residual


# ═════════════════════════════════════════════════════════════════════════════
# AC4 — 冗余识别：同一份东西在多处都有副本 → 诊断为「冗余」
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s2_detect_redundant_multi_copies(tmp_path):
    """AC4：同一文件（如 feedback_rfc_traps.md）在项目级 + 全局级两处都有副本
    → _detect_redundant 报冗余（返回含副本的多个位置·>1 即冗余）。

    拆独立断言（两处副本各自被列出·⛔ 禁 assert 处A or 处B）。
    """
    name = "feedback_rfc_traps.md"
    proj_dir = tmp_path / "proj" / ".sky" / "memory"
    glob_dir = tmp_path / "iso_HOME" / ".claude" / "memory"
    _write(proj_dir / name, "# memory 副本（项目级）\n")
    _write(glob_dir / name, "# memory 副本（全局级）\n")

    copies = _detect_redundant(name, [proj_dir, glob_dir])

    # 冗余 = 多处都有副本（>1 处）
    assert len(copies) > 1, f"同名多处副本未判冗余：{copies}"
    copies_str = [str(p) for p in copies]
    # 项目级副本被列出（独立断言）
    assert any(str(proj_dir / name) == p for p in copies_str), (
        f"项目级副本未在冗余清单：{copies_str}"
    )
    # 全局级副本被列出（独立断言·拆开·非 or）
    assert any(str(glob_dir / name) == p for p in copies_str), (
        f"全局级副本未在冗余清单：{copies_str}"
    )


def test_w21_s2_detect_redundant_single_copy_not_flagged(tmp_path):
    """AC4 补充：只有一处副本 → 不算冗余（单源是健康状态·不误报）。"""
    name = "feedback_rfc_traps.md"
    only_dir = tmp_path / "iso_HOME" / ".claude" / "memory"
    empty_dir = tmp_path / "proj" / ".sky" / "memory"
    empty_dir.mkdir(parents=True)
    _write(only_dir / name, "# 唯一一份\n")

    copies = _detect_redundant(name, [only_dir, empty_dir])
    # 只有一处有副本 → 不算冗余（len <= 1）
    assert len(copies) <= 1, f"单副本被误报冗余：{copies}"


# ═════════════════════════════════════════════════════════════════════════════
# AC5 — 堆积识别：plugin cache 旧版本 + 残留 worktree → 诊断为「堆积」
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s2_detect_pileup_old_cache_and_worktree(tmp_path):
    """AC5：plugin cache 多版本目录（旧版本）+ 残留 .claude/worktrees/agent-*
    → _detect_pileup 报两类堆积（独立断言 cache 堆积 + worktree 堆积各自被列出）。

    实测形态（RFC §3.2）：
      - cache：~/.claude/plugins/cache/qiyi-open/qiyi-aicoder-env/{2.5.0~3.5.0} 多版本目录
      - worktree：<project>/.claude/worktrees/agent-* 残留
    """
    # 构造 fake plugin cache（多个版本号子目录·当前版 3.5.0）
    cache_root = tmp_path / "plugins" / "cache" / "qiyi-open" / "qiyi-aicoder-env"
    for v in ["2.7.0", "2.8.0", "3.4.0", "3.5.0"]:
        (cache_root / v).mkdir(parents=True)
    # 构造 fake 残留 worktree
    worktrees_root = tmp_path / "proj" / ".claude" / "worktrees"
    (worktrees_root / "agent-a1f7d06ed121c5298").mkdir(parents=True)
    (worktrees_root / "agent-aa3a57fd3dd93910e").mkdir(parents=True)

    result = _detect_pileup(
        plugin_cache_root=cache_root,
        worktrees_root=worktrees_root,
        current_version="3.5.0",
    )

    cache_old = [str(p) for p in result["cache_old"]]
    worktrees = [str(p) for p in result["worktrees"]]

    # plugin cache 旧版本被诊断堆积（独立断言·当前版 3.5.0 排除·旧 3 个在）
    assert len(cache_old) == 3, f"cache 旧版本堆积数不对（期望 3 旧版）：{cache_old}"
    assert any("2.7.0" in p for p in cache_old), f"旧版 2.7.0 未列堆积：{cache_old}"
    # 当前版本不算堆积（独立断言·保护当前版·S3 清理时不删）
    assert not any(p.endswith("3.5.0") for p in cache_old), (
        f"当前版本 3.5.0 被误判堆积：{cache_old}"
    )

    # 残留 worktree 被诊断堆积（独立断言·拆开·非 or cache）
    assert len(worktrees) == 2, f"残留 worktree 堆积数不对（期望 2）：{worktrees}"
    assert any("agent-a1f7d06ed121c5298" in p for p in worktrees), (
        f"残留 worktree 未列堆积：{worktrees}"
    )


def test_w21_s2_detect_pileup_no_pileup_clean_env(tmp_path):
    """AC5 补充：cache 只有当前版本 + 无残留 worktree → 不报堆积（干净环境不误报）。"""
    cache_root = tmp_path / "cache" / "qiyi-aicoder-env"
    (cache_root / "4.0.0").mkdir(parents=True)
    worktrees_root = tmp_path / "proj" / ".claude" / "worktrees"
    worktrees_root.mkdir(parents=True)  # 空目录·无 agent-*

    result = _detect_pileup(
        plugin_cache_root=cache_root,
        worktrees_root=worktrees_root,
        current_version="4.0.0",
    )
    # 当前版本不算旧·无残留 worktree
    assert result["cache_old"] == [], f"干净 cache 被误报堆积：{result['cache_old']}"
    assert result["worktrees"] == [], f"无残留 worktree 被误报：{result['worktrees']}"


def test_w21_s2_detect_pileup_missing_dirs_no_crash(tmp_path):
    """AC5 补充：cache / worktrees 目录不存在 → 不崩溃·返回空堆积（fail-safe）。"""
    result = _detect_pileup(
        plugin_cache_root=tmp_path / "nonexist_cache",
        worktrees_root=tmp_path / "nonexist_worktrees",
        current_version="4.0.0",
    )
    assert result["cache_old"] == []
    assert result["worktrees"] == []


# ═════════════════════════════════════════════════════════════════════════════
# AC6 — 只读铁律（S2 核心）：check 模式只诊断不动手·扫描前后产物文件字节级不变
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s2_check_mode_zero_write(tmp_path, monkeypatch):
    """AC6：check_four_symptoms 全程零写入——扫描前记录所有产物文件 SHA-256，
    扫描后逐一对比相等（字节级不变·绝不动文件·S2 核心铁律）。

    覆盖四病症全场景（漂移 + 残留 + 冗余 + 堆积）确保哪条诊断分支都不写盘。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude" / "agents").mkdir(parents=True)
    (iso_home / ".claude" / "memory").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))

    # 业务项目（is_self_repo=False）
    biz = tmp_path / "sky-policy-review"
    (biz / ".claude" / "agents").mkdir(parents=True)
    (biz / ".sky" / "memory").mkdir(parents=True)

    src = _seed_agents_source(tmp_path / "plugin_src" / "agents")
    _install_agents_equal_source(iso_home / ".claude" / "agents", src)

    # 埋四病症素材：
    # 漂移——篡改一个全局副本
    (iso_home / ".claude" / "agents" / "qiyi-planner.md").write_text(
        "# TAMPERED\n", encoding="utf-8")
    # 废弃残留——denylist 内死链 agent 副本
    (iso_home / ".claude" / "agents" / "sky-agent-watchdog.md").write_text(
        "# watchdog 残留\n", encoding="utf-8")
    # 冗余——同名 memory 两处副本
    _write(iso_home / ".claude" / "memory" / "feedback_rfc_traps.md", "# 全局副本\n")
    _write(biz / ".sky" / "memory" / "feedback_rfc_traps.md", "# 项目副本\n")

    # 快照：扫描前所有产物文件的 SHA-256（递归收集 biz + iso_home 下全部文件）
    def _snapshot(root: Path) -> dict:
        return {
            str(p): _sha256(p)
            for p in sorted(root.rglob("*"))
            if p.is_file()
        }

    before = {}
    before.update(_snapshot(biz))
    before.update(_snapshot(iso_home))

    # 跑扫描（check 模式·只诊断）
    result = check_four_symptoms(biz, src_agents=src)

    after = {}
    after.update(_snapshot(biz))
    after.update(_snapshot(iso_home))

    # 文件集合不变（独立断言：无新增·无删除文件）
    assert set(before.keys()) == set(after.keys()), (
        f"扫描动了文件集合（增/删）·新增={set(after)-set(before)}·删除={set(before)-set(after)}"
    )
    # 每个文件 SHA-256 字节级不变（独立断言：无内容改写）
    for path, digest in before.items():
        assert after[path] == digest, f"扫描改写了文件内容（违只读铁律）：{path}"

    # 扫描确实做了诊断（结果非空·证明零写入不是因为没跑）
    assert "scanned_scopes" in result
