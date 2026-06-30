"""W21-S3 — repair 四处置（据 S2 诊断处置·真删/真改文件）。

绑 contract.yaml W21-S3 段（design_points: repair_four_treatments / _sha256_of /
_CONVERGE_ORPHAN_DENYLIST / _clean_plugin_cache / _clean_residual_worktrees
+ acceptance 5 个 test_id）
+ uat/W21-S3.md（AC1-AC5 + 不验项）+ W21-RFC-v0.7.md §1.6（四病症→自愈表）+ §3.2（实测脏数据）。

设计要点（RFC §1.6 自愈列 + §1.7 安全护栏定案）：
  repair 模式 = 据 S2 诊断结果逐病症处置（真删/真改）：
    - 漂移（drift）        → 用源内容覆盖（复用 W19 _converge_file_to_source·SHA-256 收敛·不另写指纹）
    - 废弃残留（orphan）   → 按 denylist 删（复用 W19 _cleanup_orphan_agents·只删 _CONVERGE_ORPHAN_DENYLIST 内）
    - 冗余（redundant）    → 收敛单源（留权威源一份·其余副本删）
    - 堆积（pileup）       → 清 plugin cache 旧版本（_clean_plugin_cache·带 ADV-MAIN-1 双保险）
                             + 清残留 worktree（_clean_residual_worktrees）

铁律（W15 D1-F · 项目铁律 · 真删安全第一）：
- ⛔ `assert X or Y` 二选一断言禁用；多判据用独立 assert（AC2 内删+外留 / AC3 源留+副本删 拆独立 assert）。
- ✅ in 集合断言（`assert x in {...}`）合法，非 or 二选一。
- ✅ 跨平台 Path API·HOME 走 monkeypatch HOME·⛔ 别硬编码 /Users/ 或 /home/。
- ⚠️ 真删高风险：全程 tmp_path mock + monkeypatch HOME 隔离——绝不碰真实 ~/.claude/plugins/cache
     或真实 .claude/worktrees（否则真删开发机 cache/worktree·灾难）。
- ⚠️ AC2 denylist 白名单：只删 _CONVERGE_ORPHAN_DENYLIST 内·外面 sky-* 一律保留（W19 簇B 真自伤教训）。
- ⚠️ AC4 当前版保护：动态读 installed_plugins.json 确认当前安装版·当前版绝不删（⛔ 别硬编码 3.5.0/4.0.0）。
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，把 checks 目录加入 sys.path 后 import 模块
# （照抄 tests/W21-S2/test_check_four_symptoms.py line 32-47 范式）
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    _CONVERGE_ORPHAN_DENYLIST,
    _clean_plugin_cache,
    _clean_residual_worktrees,
    _sha256_of,
    repair_four_treatments,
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


def _write_installed_plugins(home: Path, version: str) -> Path:
    """在隔离 HOME 写 fake installed_plugins.json（ADV-MAIN-1 动态读对象·镜像真实结构）。

    真实形态（实测）：{"version":2,"plugins":{"qiyi-aicoder-env@qiyi-open":[{"version":"x","installPath":"..."}]}}
    """
    import json
    f = home / ".claude" / "plugins" / "installed_plugins.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "version": 2,
        "plugins": {
            "qiyi-aicoder-env@qiyi-open": [
                {
                    "scope": "user",
                    "installPath": str(
                        home / ".claude" / "plugins" / "cache"
                        / "qiyi-open" / "qiyi-aicoder-env" / version),
                    "version": version,
                }
            ]
        },
    }
    f.write_text(json.dumps(data), encoding="utf-8")
    return f


def _seed_plugin_cache(home: Path, versions: list[str]) -> Path:
    """在隔离 HOME 构造 fake plugin cache（多版本号子目录·每个塞个标记文件）。"""
    cache_root = (home / ".claude" / "plugins" / "cache"
                  / "qiyi-open" / "qiyi-aicoder-env")
    for v in versions:
        d = cache_root / v
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"# v{v}\n", encoding="utf-8")
    return cache_root


# ===========================================================================
# AC1 — 漂移处置：处置后副本 SHA-256 == 源（用源内容覆盖·复用 W19 收敛引擎）
# ===========================================================================

def test_w21_s3_treat_drift_converge_to_source_sha256(tmp_path, monkeypatch):
    """AC1：漂移诊断结果（副本内容与源不一致）→ 处置后副本 SHA-256 == 源。

    复用 W19 _converge_file_to_source（SHA-256 内容指纹收敛覆盖·不另写指纹逻辑）。
    隔离：tmp_path 构造源 + 落位·monkeypatch HOME 防误碰真实环境。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    src_dir = _seed_agents_source(tmp_path / "src_agents")
    landed_dir = tmp_path / "iso_HOME" / ".claude" / "agents"
    landed_dir.mkdir(parents=True)

    # 构造漂移：落位副本内容与源不一致（旧/篡改）
    drifted_name = AGENT_NAMES[0]
    _write(landed_dir / f"{drifted_name}.md", "---\nname: STALE\n---\n# 旧的篡改内容\n")
    # 其余 agent 落位 == 源（无漂移·验幂等不动）
    for n in AGENT_NAMES[1:]:
        _write(landed_dir / f"{n}.md", (src_dir / f"{n}.md").read_text(encoding="utf-8"))

    # 处置前确认确实漂移（SHA-256 != 源）
    assert _sha256(landed_dir / f"{drifted_name}.md") != _sha256(src_dir / f"{drifted_name}.md"), (
        "前置构造失败：落位副本本应与源不一致"
    )

    diagnosis = {
        "drift": {"global_agents": [f"{drifted_name}.md"]},
        "orphan_residual": {"global_agents": [], "project_agents": []},
        "redundant": {},
        "pileup": {"cache_old": [], "worktrees": []},
    }
    rep = repair_four_treatments(
        diagnosis,
        global_agents_dir=landed_dir,
        src_agents_dir=src_dir,
    )

    # 处置后副本 SHA-256 == 源（漂移被收敛覆盖）
    assert _sha256(landed_dir / f"{drifted_name}.md") == _sha256(src_dir / f"{drifted_name}.md"), (
        f"漂移处置后副本未收敛到 == 源：{drifted_name}"
    )
    # 回执含被收敛文件（可观测）
    assert any(drifted_name in str(x) for x in rep["drift_converged"]), (
        f"回执未记录漂移收敛：{rep['drift_converged']}"
    )


# ===========================================================================
# AC2 — 废弃残留处置：只删 denylist 内·denylist 外 sky-* 一律保留
# ===========================================================================

def test_w21_s3_treat_orphan_delete_by_denylist_only(tmp_path, monkeypatch):
    """AC2：废弃残留处置只删 _CONVERGE_ORPHAN_DENYLIST 内本 skill 历史废弃 agent。

    独立断言（W15 D1-F·拆两条不 or）：
      - denylist 内（sky-agent-watchdog）的废弃残留被删；
      - denylist 外的活 sky-*（qiyi-generator / qiyi-orchestrator / 别 skill sky-foo / 用户自建 sky-myown）一律保留。
    复用 W19 _cleanup_orphan_agents（denylist 白名单制·绝不泛删 sky-*）。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    target = tmp_path / "iso_HOME" / ".claude" / "agents"
    target.mkdir(parents=True)

    # denylist 内废弃 agent（应被删）
    denylist_names = sorted(_CONVERGE_ORPHAN_DENYLIST)
    assert denylist_names, "前置：denylist 不应为空（至少含 sky-agent-watchdog）"
    for n in denylist_names:
        _write(target / f"{n}.md", f"# 废弃 {n}\n")

    # denylist 外的 sky-*（活 agent + 别 skill + 用户自建·一律应保留）
    outsiders = ["qiyi-generator", "qiyi-orchestrator", "sky-foo", "sky-myown"]
    for n in outsiders:
        assert n not in _CONVERGE_ORPHAN_DENYLIST, f"前置：{n} 不应在 denylist 内"
        _write(target / f"{n}.md", f"# 活 agent {n}\n")

    diagnosis = {
        "drift": {"global_agents": []},
        "orphan_residual": {"global_agents": denylist_names, "project_agents": []},
        "redundant": {},
        "pileup": {"cache_old": [], "worktrees": []},
    }
    rep = repair_four_treatments(diagnosis, global_agents_dir=target)

    # 独立断言①：denylist 内被删
    for n in denylist_names:
        assert not (target / f"{n}.md").exists(), (
            f"denylist 内废弃残留未被删：{n}"
        )
    # 独立断言②：denylist 外一律保留（W19 簇B 真自伤教训·绝不泛删 sky-*）
    for n in outsiders:
        assert (target / f"{n}.md").exists(), (
            f"denylist 外 sky-* 被误删（自伤！）：{n}"
        )
    # 回执记录被删（可观测）
    assert any("sky-agent-watchdog" in str(x) for x in rep["orphan_deleted"]), (
        f"回执未记录废弃残留删除：{rep['orphan_deleted']}"
    )


# ===========================================================================
# AC3 — 冗余处置：处置后只留权威源一份·其余副本被删（独立断言源留 + 副本删）
# ===========================================================================

def test_w21_s3_treat_redundant_keep_single_source(tmp_path, monkeypatch):
    """AC3（round2·ADV-1/CR-2/ADV-2 端到端真实顺序驱动）：冗余处置后只留基线权威·删冗余副本。

    ⚠️ round2 整改要点（ADV-2 suggestion）：旧版手工构造 `redundant={name:[全局, 项目级]}`·
      人工把权威置首掩盖了 check_four_symptoms→repair 的真实顺序行为（ADV-1/CR-2 删源方向反）。
      本版**端到端串 check_four_symptoms→repair_four_treatments**·用真实诊断顺序驱动处置。

    RFC §1.2 基线：memory（feedback_rfc_traps）落点**恒为全局 ~/.claude/memory/**
      （项目级 .sky/memory/ 副本才是该删的冗余·与 is_self_repo 无关）。

    独立断言（W15 D1-F·两条分开断·禁 a or b）：
      - 全局 ~/.claude/memory/ 基线权威**被留**（绝不删基线权威·ADV-1 核心）；
      - 项目级 .sky/memory/ 冗余副本**被删**（收敛单源）。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    name = "feedback_rfc_traps.md"
    # 基线权威 = 全局 ~/.claude/memory（RFC §1.2 恒定落点·应留）
    # ⚠️ W21-S7 收编-E（CR-3 删前 sha256 比对）后：真实冗余副本 = 「同一份东西的 copy」字节一致
    #   （RFC §1.2 冗余定义）。两处 seed **相同内容**（旧用不同内容仅为测试辨认手法·非真实不变量·
    #   CR-3 findings 已点破）→ 删前内容校验通过 → 真冗余正常删（keep/delete/删源方向断言不变）。
    redundant_content = "# feedback_rfc_traps 冗余内容（全局权威与项目级副本同源·字节一致）\n"
    global_authoritative = iso_home / ".claude" / "memory" / name
    _write(global_authoritative, redundant_content)
    # 冗余副本 = 项目级 .sky/memory（== 权威源·真冗余·应删）
    proj_redundant = tmp_path / "proj" / ".sky" / "memory" / name
    _write(proj_redundant, redundant_content)

    # 端到端：fake agent 源 + 空全局 agent 目标（drift/orphan 不触发·只触发 redundant）
    src_agents = _seed_agents_source(tmp_path / "src_agents")
    empty_global_agents = iso_home / ".claude" / "agents"
    empty_global_agents.mkdir(parents=True)

    # ① 真实诊断（check_four_symptoms 据 §1.2 顺序探测·不手工摆顺序）
    diagnosis = sec.check_four_symptoms(
        project_root=tmp_path / "proj",
        src_agents=src_agents,
        agents_target=empty_global_agents,
    )
    # 前置：诊断确实把两处副本都识别为冗余（端到端真触发）
    assert name in diagnosis["redundant"], (
        f"前置：check_four_symptoms 应诊断出 {name} 冗余：{diagnosis['redundant']}"
    )
    assert len(diagnosis["redundant"][name]) == 2, (
        f"前置：应识别 2 处副本（全局+项目级）：{diagnosis['redundant'][name]}"
    )

    # ② 据真实诊断处置（顺序由 check_four_symptoms 决定·暴露 copies[0] 真行为）
    rep = repair_four_treatments(
        diagnosis,
        global_agents_dir=empty_global_agents,
        src_agents_dir=src_agents,
    )

    # 独立断言①：全局基线权威保留（ADV-1 核心·绝不删基线权威）
    assert global_authoritative.exists(), (
        f"全局基线权威被误删（ADV-1 删源方向反！）：{global_authoritative}"
    )
    # 独立断言②：项目级冗余副本被删（收敛单源）
    assert not proj_redundant.exists(), f"项目级冗余副本未被删：{proj_redundant}"
    # 回执记录被删项目级冗余副本（可观测）
    assert any(str(proj_redundant) in str(x) for x in rep["redundant_removed"]), (
        f"回执未记录项目级冗余副本删除：{rep['redundant_removed']}"
    )


# ===========================================================================
# AC4 — 堆积处置之 plugin cache：清旧版本·当前版保留（ADV-MAIN-1 双保险）
# ===========================================================================

def test_w21_s3_treat_pileup_clean_plugin_cache(tmp_path, monkeypatch):
    """AC4：堆积处置清掉 plugin cache 旧版本·当前安装版保留。

    §3.2 实测素材：10 个旧版本（2.5.0.2~3.5.0）。本测构造同形态·当前版动态读 installed。
    ADV-MAIN-1 双保险：当前版**动态读 installed_plugins.json**确认（⛔ 不硬编码 3.5.0/4.0.0）·当前版绝不删。
    独立断言：旧版被清 + 当前版保留（拆两条·禁 or）。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    # §3.2 实测形态：10 版本目录（含当前版 3.5.0）
    versions = ["2.5.0.2", "2.7.0", "2.7.1", "2.8.0", "3.0.1",
                "3.1.0", "3.2.0", "3.3.0", "3.4.0", "3.5.0"]
    current = "3.5.0"
    cache_root = _seed_plugin_cache(iso_home, versions)
    # ADV-MAIN-1 双保险②：写 fake installed（当前版 = 3.5.0·动态读源·非硬编码）
    _write_installed_plugins(iso_home, current)

    diagnosis = {
        "drift": {"global_agents": []},
        "orphan_residual": {"global_agents": [], "project_agents": []},
        "redundant": {},
        "pileup": {
            "cache_old": [str(cache_root / v) for v in versions],
            "worktrees": [],
        },
    }
    rep = repair_four_treatments(diagnosis)

    # 独立断言①：当前版保留（ADV-MAIN-1 核心·绝不删当前版）
    assert (cache_root / current).is_dir(), (
        f"当前安装版被误删（ADV-MAIN-1 灾难！）：{current}"
    )
    # 独立断言②：旧版本全被清（9 个旧版·2.5.0.2~3.4.0）
    old_versions = [v for v in versions if v != current]
    for v in old_versions:
        assert not (cache_root / v).exists(), f"旧版本 cache 未被清：{v}"
    # 回执记录清理数（可观测·9 个旧版）
    assert len(rep["cache_cleaned"]) == len(old_versions), (
        f"cache 清理数不对（期望 {len(old_versions)} 旧版）：{rep['cache_cleaned']}"
    )


# ===========================================================================
# AC5 — 堆积处置之 worktree：清残留 .claude/worktrees/agent-*
# ===========================================================================

def test_w21_s3_treat_pileup_clean_residual_worktrees(tmp_path, monkeypatch):
    """AC5：堆积处置清掉残留 .claude/worktrees/agent-* worktree（§3.2 实测 2 个）。

    隔离：tmp_path 构造 fake worktree 目录（含子文件·验整目录删干净）·绝不碰真实 .claude/worktrees。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    worktrees_root = tmp_path / "proj" / ".claude" / "worktrees"
    # §3.2 实测 2 个残留 worktree（含子文件·验非空目录也能删干净）
    wt_names = ["agent-a1f7d06ed121c5298", "agent-aa3a57fd3dd93910e"]
    for n in wt_names:
        d = worktrees_root / n
        (d / "checks").mkdir(parents=True)
        (d / "checks" / "x.py").write_text("# residual\n", encoding="utf-8")

    diagnosis = {
        "drift": {"global_agents": []},
        "orphan_residual": {"global_agents": [], "project_agents": []},
        "redundant": {},
        "pileup": {
            "cache_old": [],
            "worktrees": [str(worktrees_root / n) for n in wt_names],
        },
    }
    rep = repair_four_treatments(diagnosis)

    # 残留 worktree 整目录被清干净（含子文件）
    for n in wt_names:
        assert not (worktrees_root / n).exists(), f"残留 worktree 未被清：{n}"
    # 回执记录清理（可观测·2 个）
    assert len(rep["worktrees_cleaned"]) == len(wt_names), (
        f"worktree 清理数不对（期望 {len(wt_names)}）：{rep['worktrees_cleaned']}"
    )
