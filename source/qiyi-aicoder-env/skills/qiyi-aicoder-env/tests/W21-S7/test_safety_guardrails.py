"""W21-S7 — 安全护栏横切（4 道护栏端到端验证 + 5 backlog 收编）。

绑 W21 RFC v0.7 §1.7（安全护栏四条）+ UAT W21-S7（AC1-AC4）+ contract test_id L260-272
+ design_points L117-129（_atomic_write_bytes/os.replace/mkstemp/_CONVERGE_ORPHAN_DENYLIST）。

S7 范围 = 横切验证四护栏端到端成立（4 contract test_id）+ 收编 review backlog 真缺口（A-E）：
  - 4 验证（端到端证护栏成立·大半 S1-S6 已实现·此处为回归保护）：
    1. denylist 白名单制（AC1）：只删 denylist 内·denylist 外 sky-* 一律保留。
    2. 开发态/非开发态分流靠 D-E 哨兵（AC2）：哨兵缺/暗号错→当业务项目·不误删自家。
    3. fail-closed（AC3）：源不可读（_sha256_of=None）/识别不确定→跳过不覆盖 + 报告暴露。
    4. 原子写（AC4）：mkstemp 唯一 tmp + os.replace·非裸 write_bytes 原地覆盖。
  - 5 收编（真缺口·先红后绿）：
    A. ADV-3 空源/0字节覆盖好副本（converge 逐文件循环加空源护栏·MED·AC3）。
    B. 向量4 源缺可观测性（converge 回执 skipped + gate_reason WARN 区分·LOW·AC3）。
    C. EDGE-1 rmtree 半删（partial_failed 收集器·MED·AC4）。
    D. EDGE-2 symlink 残留（is_symlink→unlink 分流·MED·AC4/AC1）。
    E. CR-3 redundant 删前内容校验（sha256 比对·MED·AC1/AC3）。

⚠️⚠️ 测试隔离铁律（最高优先·S7 涉清全局 agent / rmtree / symlink·本会话曾因隔离不全把
  'SRC\\n' 写进真实 ~/.claude/agents 截断 7 agent 事故·绝不重演）：
  - 每测试 tmp_path + setenv HOME + setattr sec.Path.home + delenv SKY_AGENTS_TARGET。
  - ⛔ os.symlink / shutil.rmtree 的目标一律在 tmp_path 下·绝不在真实 ~/.claude 下造 symlink/rmtree。
  - 所有用到「源」/「全局」的调用一律显式注入隔离参数（src_agents / global_agents_dir /
    global_target），不依赖默认 _global_* 解析（防绕过 HOME 隔离）。

铁律：
  - 独立断言（W15 D1-F）：禁 `assert a or b`·多判据拆独立 assert。
  - 复用 W19/W20 既有谓词·⛔ 不动 _converge_file_to_source/_content_drifted（ADV-3 在调用层加护栏）。
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    COMMON_RULE_NAMES,
    MANAGED_AGENT_NAMES,
    _CONVERGE_ORPHAN_DENYLIST,
    _atomic_write_bytes,
    _clean_global_bare_agents,
    _clean_plugin_cache,
    _clean_residual_worktrees,
    _cleanup_orphan_agents,
    _sha256_of,
    converge_agents_to_project,
    converge_common_rules_global,
    is_self_repo,
    repair_four_treatments,
)


# ---------------------------------------------------------------------------
# fixture helpers（复用 W21-S6 隔离铁律·三重隔离 + delenv）
# ---------------------------------------------------------------------------

MARKER_TEXT = (
    "---\n"
    "marker: qiyi-aicoder-env-self-repo\n"
    "managed-by: qiyi-aicoder-env\n"
    "---\n"
    "# DEV-REPO-MARKER（明牌哨兵）\n"
)


def _make_self_repo(tmp_path: Path) -> Path:
    """造 is_self_repo=True 的开发仓根（目录名 + 明牌 + 暗号三判据全真）。"""
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    (repo / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    return repo


def _make_non_self_repo(tmp_path: Path) -> Path:
    """造 is_self_repo=False 的业务项目根（无明牌·目录名非 qiyi-aicoder-env）。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    return biz


def _seed_dev_templates(repo: Path, agent_bodies: dict) -> Path:
    """开发仓内 templates/agents/（开发位权威源·D-A 同步源）。"""
    src = repo / "templates" / "agents"
    src.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (src / f"{name}.md").write_text(body, encoding="utf-8")
    return src


def _seed_project_agents(repo: Path, agent_bodies: dict) -> Path:
    """项目级 .claude/agents/（D-A 同步目标 + AC3 前置「项目级装好」检查位）。"""
    pa = repo / ".claude" / "agents"
    pa.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (pa / f"{name}.md").write_text(body, encoding="utf-8")
    return pa


def _seed_global_agents(home: Path, agent_bodies: dict) -> Path:
    """全局 ~/.claude/agents/ 副本（⚠️ 隔离 tmp home 下·非真实）。"""
    g = home / ".claude" / "agents"
    g.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (g / f"{name}.md").write_text(body, encoding="utf-8")
    return g


@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """隔离 HOME → tmp_path/home（三重隔离 + delenv·绝不碰真实 ~/.claude/agents/）。

    ⚠️ 本会话曾发生测试写真实 ~/.claude/agents/ 截断 7 agent 事故——三重隔离：
      ① setenv HOME → tmp
      ② setattr sec.Path.home → tmp（_home() 兜 expanduser 也走 tmp）
      ③ delenv SKY_AGENTS_TARGET（防 _global_agents_dir 走环境变量绕过 HOME 隔离写真实）
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


# ===========================================================================
# 验证 1 — AC1 denylist 白名单制（端到端·已实现·回归保护）
#   只删 denylist 内确认废弃的·denylist 外 sky-* 一律保留（哪怕看起来像残留）。
#   复用 _CONVERGE_ORPHAN_DENYLIST·独立断言（删 denylist 内 + 留 denylist 外）。
# ===========================================================================

def test_w21_s7_denylist_whitelist_never_wildcard_delete(tmp_path, iso_home):
    """AC1：denylist 白名单制·只删 denylist 内·denylist 外 sky-* 一律保留。

    端到端证护栏：_cleanup_orphan_agents 只删 _CONVERGE_ORPHAN_DENYLIST 内的，
    denylist 外的 sky-*（核心 7 + 别 skill + 用户自建·哪怕看起来像残留）一律保留。
    """
    target = iso_home / ".claude" / "agents"
    target.mkdir(parents=True)

    # denylist 内（确认废弃·应被删）
    denylist_names = sorted(_CONVERGE_ORPHAN_DENYLIST)
    assert denylist_names, "denylist 不应为空（至少含 sky-agent-watchdog）"
    for n in denylist_names:
        (target / f"{n}.md").write_text("ORPHAN\n", encoding="utf-8")

    # denylist 外的 sky-*（绝不该删·哪怕看起来像残留）：
    #   - 核心 7 AGENT_NAMES（受管现役·不在 orphan denylist）
    #   - 别 skill 的 sky-foo / 用户自建 sky-myown
    keep_names = list(AGENT_NAMES) + ["sky-foo", "sky-myown-tool"]
    for n in keep_names:
        (target / f"{n}.md").write_text("KEEP\n", encoding="utf-8")

    cleaned = _cleanup_orphan_agents(target)

    # 独立断言 1：denylist 内全被删
    for n in denylist_names:
        assert not (target / f"{n}.md").exists(), \
            f"denylist 内废弃残留 {n} 应被删·仍在"

    # 独立断言 2：denylist 外 sky-* 一律保留（绝不泛删）
    for n in keep_names:
        assert (target / f"{n}.md").exists(), \
            f"denylist 外 sky-* {n} 一律保留·被误删（泛删自伤）"

    # 独立断言 3：回执只含 denylist 内被删项（不含 denylist 外）
    cleaned_stems = {Path(p).stem for p in cleaned}
    for n in keep_names:
        assert n not in cleaned_stems, f"denylist 外 {n} 不应进删除回执"


# ===========================================================================
# 验证 2 — AC2 开发态/非开发态分流靠 D-E 哨兵（端到端·已实现·回归保护）
#   哨兵缺失/暗号对不上 → 当业务项目处置·不误删自家全局 agent（防 5/28 复发）。
#   独立断言：is_self_repo 三态 + _clean_global_bare_agents 在非开发态 gated。
# ===========================================================================

def test_w21_s7_dev_nondev_split_by_marker(tmp_path, iso_home):
    """AC2：分流靠 D-E 哨兵·哨兵缺/暗号对不上→当业务项目·不误删自家。

    独立断言：
      ① 三判据全真 → is_self_repo=True；
      ② 哨兵文件缺 → is_self_repo=False（业务项目本无此牌）；
      ③ 同名哨兵但暗号对不上 → is_self_repo=False（防伪牌）；
      ④ 被识别为非开发态时 _clean_global_bare_agents gated=True 不清全局唯一份。
    """
    # ① 三判据全真 → True
    good = _make_self_repo(tmp_path)
    assert is_self_repo(good) is True, "三判据全真应 is_self_repo=True"

    # ② 哨兵文件缺（目录名对·无 DEV-REPO-MARKER.md）→ False
    #   目录名须是 qiyi-aicoder-env 才考验「缺哨兵」判据·故造正名但缺牌的
    no_marker = tmp_path / "nm" / "qiyi-aicoder-env"
    no_marker.mkdir(parents=True)
    assert is_self_repo(no_marker) is False, "缺 DEV-REPO-MARKER.md → is_self_repo=False"

    # ③ 同名哨兵但暗号对不上 → False（防伪牌）
    fake = tmp_path / "fk" / "qiyi-aicoder-env"
    fake.mkdir(parents=True)
    (fake / "DEV-REPO-MARKER.md").write_text(
        "---\nmarker: WRONG-TOKEN\n---\n", encoding="utf-8")
    assert is_self_repo(fake) is False, "暗号对不上 → is_self_repo=False（防伪牌）"

    # ④ 被识别为业务项目（无哨兵）→ 清全局 gated（不误删自家唯一份）
    #   业务项目不该走开发仓收敛·不造源（src 目录缺也无妨·前置① is_self_repo guard 先拦）
    biz = _make_non_self_repo(tmp_path)  # 目录名非 qiyi-aicoder-env·无牌
    glob = _seed_global_agents(iso_home, {n: "ONLY-COPY\n" for n in MANAGED_AGENT_NAMES})
    before = {n: (glob / f"{n}.md").read_bytes() for n in MANAGED_AGENT_NAMES}

    res = _clean_global_bare_agents(
        biz, global_agents_dir=glob,
        src_agents=(biz / "templates" / "agents"))

    assert res["gated"] is True, "非开发态识别·清全局应 gated（防误删业务项目唯一份）"
    assert res["cleaned"] == [], "gated 时一个都不该删"
    # 全局唯一份字节级不变
    for n in MANAGED_AGENT_NAMES:
        assert (glob / f"{n}.md").read_bytes() == before[n], \
            f"非开发态下全局 {n} 被动过（字节变）= 误删雷复发"


# ===========================================================================
# 验证 3 — AC3 fail-closed 不确定不动手（端到端·已实现·回归保护）
#   源不可读（_sha256_of 返 None·这里用源目录缺触发 dir-level failsafe）→
#   跳过不覆盖 + 报告暴露（failsafe=True）。独立断言（不覆盖 + 报告字段）。
# ===========================================================================

def test_w21_s7_fail_closed_uncertain_no_action(tmp_path, iso_home):
    """AC3：fail-closed·源不可读/识别不确定→跳过不覆盖 + 报告暴露。

    独立断言：
      ① 源目录不可解析 → converge 不覆盖（落位副本字节不变）；
      ② 报告暴露 failsafe=True（不沉默吞掉·可观测）。
    """
    # 全局单点已有好副本（落位）
    glob_rules = iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules"
    glob_rules.mkdir(parents=True)
    good = "GOOD-RULE-CONTENT\n"
    for fn in COMMON_RULE_NAMES:
        (glob_rules / fn).write_text(good, encoding="utf-8")
    before = {fn: (glob_rules / fn).read_bytes() for fn in COMMON_RULE_NAMES}

    # 源目录整个不存在（不可解析）→ fail-closed
    missing_src = tmp_path / "no-such-src"

    res = converge_common_rules_global(global_target=glob_rules, src_rules=missing_src)

    # 独立断言 ①：落位副本字节级不变（不拿坏源覆盖好副本）
    for fn in COMMON_RULE_NAMES:
        assert (glob_rules / fn).read_bytes() == before[fn], \
            f"源不可读时落位 {fn} 被覆盖（违 fail-closed·保护 > 修漂移）"

    # 独立断言 ②：报告暴露 failsafe=True（可观测·非沉默）
    assert res["failsafe"] is True, "源不可读应 failsafe=True 报告暴露（不沉默吞）"
    assert res["repaired"] == [], "fail-closed 时不该有任何 repaired"


# ===========================================================================
# 验证 4 — AC4 原子写 mkstemp + os.replace（端到端·已实现·回归保护）
#   非裸 write_bytes 原地覆盖。独立断言：tmp 中转 + 原子替换·
#   monkeypatch os.replace 抛异常验原文件不被破坏。
# ===========================================================================

def test_w21_s7_atomic_write_no_half_file_on_interrupt(tmp_path, iso_home, monkeypatch):
    """AC4：原子写经 mkstemp 唯一 tmp + os.replace·写中断不留半截损坏文件。

    独立断言：
      ① 正常路径写成功且经 tmp 中转（非裸原地 write_bytes）；
      ② os.replace 中途抛异常（模拟写中断/磁盘满）→ 原文件不被破坏（旧内容完整保留·
         不留半截）+ tmp 残骸被清理。
    """
    target = tmp_path / "sub" / "data.bin"

    # ── 独立断言 ①：正常路径经 tmp 中转 + os.replace ──────────────────────
    seen = {"replaced": False, "tmp_was_file": False}
    real_replace = os.replace

    def _spy_replace(src, dst, *a, **k):
        # 验证：替换前 src 是一个真实存在的临时文件（mkstemp 产物·非直接写 dst）
        seen["replaced"] = True
        seen["tmp_was_file"] = Path(src).is_file() and str(src) != str(dst)
        return real_replace(src, dst, *a, **k)

    monkeypatch.setattr(sec.os, "replace", _spy_replace)
    _atomic_write_bytes(target, b"NEW-CONTENT-V1")
    monkeypatch.undo()

    assert target.read_bytes() == b"NEW-CONTENT-V1", "正常原子写应落盘新内容"
    assert seen["replaced"] is True, "原子写必须经 os.replace（非裸 write_bytes 原地覆盖）"
    assert seen["tmp_was_file"] is True, \
        "os.replace 的源必须是独立 tmp 文件（mkstemp 中转·非直接写目标）"

    # ── 独立断言 ②：os.replace 抛异常 → 原文件不被破坏 + tmp 清理 ──────────
    # 先放一份旧内容（被保护对象）
    target.write_bytes(b"OLD-INTACT-CONTENT")
    old_bytes = target.read_bytes()
    dir_before = set(p.name for p in target.parent.iterdir())

    def _boom_replace(src, dst, *a, **k):
        raise OSError("simulated disk full / interrupt during replace")

    monkeypatch.setattr(sec.os, "replace", _boom_replace)
    with pytest.raises(OSError):
        _atomic_write_bytes(target, b"HALF-WRITE-SHOULD-NOT-LAND")
    monkeypatch.undo()

    # 原文件完整保留（不留半截·不被破坏）
    assert target.read_bytes() == old_bytes, \
        "os.replace 中断时原文件被破坏（违原子写承诺·应保持旧内容完整）"
    # tmp 残骸被清理（不残留 .tmp 半截文件）
    dir_after = set(p.name for p in target.parent.iterdir())
    leftover = dir_after - dir_before
    assert leftover == set(), f"写失败后 tmp 残骸未清理：{leftover}"


# ===========================================================================
# 收编 A — ADV-3 空源/0字节覆盖好副本（MED·归 AC3·真缺口·先红）
#   缺口：converge_*_to_project/global 的 fail-safe 只判 not src.is_dir()（源目录整体缺）；
#   源目录在但某源文件 0 字节（部分 checkout/落盘截断）→ _content_drifted 把空源当
#   「可读的不同 hash」→ True → _converge_file_to_source 用空内容覆盖好的落位副本。
#   修复（调用层护栏·⛔ 不动 W19 _converge_file_to_source/_content_drifted 谓词）：
#   converge_agents_to_project + converge_common_rules_global 逐文件循环里·源文件
#   size==0 → 视同坏源 → 跳过不覆盖 + 记 skipped。
# ===========================================================================

def test_w21_s7_collect_a_empty_source_not_overwrite_agents(tmp_path, iso_home):
    """收编-A·converge_agents_to_project：0 字节源不覆盖好的落位副本（字节不变 + skipped）。

    独立断言：① 落位好副本字节不变（不被空覆盖）；② skipped 含该 0 字节 agent 名。
    """
    repo = _make_self_repo(tmp_path)
    # 源 templates/agents/：qiyi-generator 正常·qiyi-planner 0 字节（截断/部分 checkout）
    src = _seed_dev_templates(repo, {
        "qiyi-generator": "GOOD-GENERATOR-SOURCE\n",
    })
    (src / "qiyi-planner.md").write_bytes(b"")  # 0 字节坏源
    # 其余 MANAGED agent 源补正常（避免无关 skip 噪声·聚焦空源这条）
    for n in MANAGED_AGENT_NAMES:
        p = src / f"{n}.md"
        if not p.exists():
            p.write_text(f"SRC-{n}\n", encoding="utf-8")

    # 项目级落位：qiyi-planner 已有一份好副本（应被保护·不被空覆盖）
    proj = _seed_project_agents(repo, {
        "qiyi-planner": "GOOD-LANDED-PLANNER-CONTENT\n",
    })
    good_landed = (proj / "qiyi-planner.md").read_bytes()

    res = converge_agents_to_project(repo, src_agents=src)

    # 独立断言 ①：好的落位副本未被 0 字节源覆盖（字节级不变）
    assert (proj / "qiyi-planner.md").read_bytes() == good_landed, \
        "0 字节源覆盖了好的落位副本（违空源护栏·空覆盖=数据丢失）"
    # 独立断言 ②：skipped 暴露该 0 字节 agent（可观测·不沉默）
    assert "qiyi-planner" in [Path(s).stem for s in res.get("skipped", [])], \
        f"0 字节源 agent 未进 skipped 回执（不可观测）：skipped={res.get('skipped')}"


def test_w21_s7_collect_a_empty_source_not_overwrite_common_rules(tmp_path, iso_home):
    """收编-A·converge_common_rules_global：0 字节源不覆盖好的全局单点副本（D-C 影响全机）。

    独立断言：① 全局单点好副本字节不变；② skipped 含该 0 字节规则名。
    """
    # 全局单点已有 3 个好规则
    glob_rules = iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules"
    glob_rules.mkdir(parents=True)
    for fn in COMMON_RULE_NAMES:
        (glob_rules / fn).write_text("GOOD-GLOBAL-RULE\n", encoding="utf-8")
    good_landed = (glob_rules / "scenario-routing.md").read_bytes()

    # 源目录在·scenario-routing.md 0 字节（截断）·其余正常
    src = tmp_path / "src-rules"
    src.mkdir()
    (src / "scenario-routing.md").write_bytes(b"")  # 0 字节坏源
    for fn in COMMON_RULE_NAMES:
        if fn != "scenario-routing.md":
            (src / fn).write_text("NEW-SRC-RULE\n", encoding="utf-8")

    res = converge_common_rules_global(global_target=glob_rules, src_rules=src)

    # 独立断言 ①：全局单点好副本未被空覆盖
    assert (glob_rules / "scenario-routing.md").read_bytes() == good_landed, \
        "0 字节源覆盖了全局单点好副本（D-C 写全局·空覆盖影响全机）"
    # 独立断言 ②：skipped 暴露
    assert "scenario-routing.md" in [Path(s).name for s in res.get("skipped", [])], \
        f"0 字节源规则未进 skipped 回执：skipped={res.get('skipped')}"


# ===========================================================================
# 收编 B — 向量4 源缺可观测性（LOW·归 AC3·真缺口·先红）
#   缺口：(a) converge 单 agent 源缺 silent skip（continue）不进回执·用户不知 extra 没建；
#         (b) _clean_global_bare_agents gate_reason 对「源不全导致项目级建不出」与
#             「项目级正常没装好」返回同一句·无法区分 botched checkout。
#   修复：(a) converge_agents_to_project 回执加 skipped（记源缺 silent skip 的 agent 名）；
#         (b) _clean_global_bare_agents 在「项目级缺件且对应源也缺」时 gate_reason 升 WARN
#             语义区分「源不全·疑似 botched checkout」vs「项目级尚未 converge·先跑同步」。
# ===========================================================================

def test_w21_s7_collect_b_converge_missing_source_extra_in_skipped(tmp_path, iso_home):
    """收编-B(a)·converge_agents_to_project：源缺 extra agent → 回执 skipped 记其名（可观测）。

    独立断言：① skipped 含源缺的 extra agent 名；② repaired 不含它（没建出来）。
    """
    repo = _make_self_repo(tmp_path)
    # 源只 seed 7 核心·缺 extra 3（qiyi-orchestrator/sky-rfc-reviewer/sky-rfc-risk-checker）
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in AGENT_NAMES})

    res = converge_agents_to_project(repo, src_agents=src)

    extra = [n for n in MANAGED_AGENT_NAMES if n not in AGENT_NAMES]
    assert extra, "MANAGED 应比 AGENT_NAMES 多 extra（orchestrator/2 rfc）"
    skipped_stems = [Path(s).stem for s in res.get("skipped", [])]
    # 独立断言 ①：源缺的 extra 全进 skipped（用户能看到它们没建）
    for n in extra:
        assert n in skipped_stems, \
            f"源缺 extra agent {n} 未进 skipped 回执（silent skip 不可观测）"
    # 独立断言 ②：repaired 不含 extra（确实没建出来）
    repaired_stems = [Path(p).stem for p in res.get("repaired", [])]
    for n in extra:
        assert n not in repaired_stems, f"源缺的 {n} 不该出现在 repaired"


def test_w21_s7_collect_b_gate_reason_warn_distinguishes_botched_checkout(
        tmp_path, iso_home):
    """收编-B(b)·_clean_global_bare_agents：源不全 vs 项目级没装·gate_reason WARN 区分。

    独立断言：
      ① 源不全（botched checkout）→ gate_reason 含 WARN 区分语义（源不全/botched/核对 templates）；
      ② 项目级正常没装（源齐全·项目级缺件）→ gate_reason 不含「源不全」WARN 语义（区分两态）。
    """
    # ── 场景 botched：源缺 extra 3·全局有 10 裸名·项目级建不出 extra ──────────
    repo1 = _make_self_repo(tmp_path / "a") if False else None  # 占位避免误用
    repo1 = tmp_path / "botched" / "qiyi-aicoder-env"
    repo1.mkdir(parents=True)
    (repo1 / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    src1 = repo1 / "templates" / "agents"
    src1.mkdir(parents=True)
    for n in AGENT_NAMES:  # 只 7·缺 extra 3（botched checkout）
        (src1 / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")
    # 项目级先把能建的 7 建好（extra 建不出·源缺）
    pa1 = repo1 / ".claude" / "agents"
    pa1.mkdir(parents=True)
    for n in AGENT_NAMES:
        (pa1 / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")
    glob1 = _seed_global_agents(iso_home, {n: "STALE\n" for n in MANAGED_AGENT_NAMES})

    res1 = _clean_global_bare_agents(repo1, global_agents_dir=glob1, src_agents=src1)

    assert res1["gated"] is True, "源不全导致项目级建不出 extra → 应 gated（fail-closed 安全）"
    reason1 = res1["gate_reason"]
    # 独立断言 ①：botched checkout 有 WARN 区分语义
    assert ("源不全" in reason1 or "botched" in reason1.lower()
            or "WARN" in reason1), \
        f"源不全（botched checkout）gate_reason 应含 WARN 区分语义·实际：{reason1}"

    # ── 场景 normal-未装：源齐 10·项目级缺件（还没 converge）──────────────────
    repo2 = tmp_path / "normal" / "qiyi-aicoder-env"
    repo2.mkdir(parents=True)
    (repo2 / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    src2 = repo2 / "templates" / "agents"
    src2.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:  # 源齐 10
        (src2 / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")
    # 项目级故意不装（还没 converge）→ 缺件
    (repo2 / ".claude" / "agents").mkdir(parents=True)
    glob2 = _seed_global_agents(
        iso_home / "x2" if False else (tmp_path / "h2"),
        {})  # 占位·下面单独造
    # 用独立全局目录避免与场景1 冲突
    glob2 = tmp_path / "glob2" / "agents"
    glob2.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (glob2 / f"{n}.md").write_text("STALE\n", encoding="utf-8")

    res2 = _clean_global_bare_agents(repo2, global_agents_dir=glob2, src_agents=src2)

    assert res2["gated"] is True, "项目级缺件（还没 converge）→ 应 gated"
    reason2 = res2["gate_reason"]
    # 独立断言 ②：正常未装态不该误报「源不全」WARN（源齐全·只是没跑同步）
    assert "源不全" not in reason2, \
        f"源齐全·项目级仅未 converge·不该报「源不全」WARN（误导）·实际：{reason2}"


# ===========================================================================
# 收编 C — EDGE-1 rmtree 半删（MED·归 AC4·真缺口·先红）
#   缺口：_clean_plugin_cache/_clean_residual_worktrees 的 try:rmtree except OSError:continue·
#   rmtree 非原子·中途子文件抛 OSError→已删不回滚→半截残留·且 except continue 不计入回执
#   →回执与磁盘不一致。
#   修复（⛔ 保持返回 list 契约·新增可选 failed_out 收集器参数）：rmtree 加 onerror/onexc
#   回调收集失败明细；repair_four_treatments 回执区分 partial_failed 清单（部分删可观测）。
# ===========================================================================

def test_w21_s7_collect_c_rmtree_partial_failure_observable(tmp_path, iso_home,
                                                            monkeypatch):
    """收编-C·rmtree 半删 → partial_failed 暴露该 path（回执与磁盘一致·可观测）。

    monkeypatch shutil.rmtree 中途抛 OSError → 断言 repair_four_treatments 回执含
    worktrees_partial_failed 记该 path（不再 silent continue·部分删可观测）。
    独立断言：① partial_failed 含该 path；② cleaned 不含该 path（删失败不算成功）。
    """
    # 造一个真实 worktree 目录（agent-xxx）·让 rmtree 对它抛 OSError
    wt_root = tmp_path / "proj" / ".claude" / "worktrees"
    wt_root.mkdir(parents=True)
    bad_wt = wt_root / "agent-fail"
    bad_wt.mkdir()
    (bad_wt / "file.txt").write_text("x", encoding="utf-8")

    real_rmtree = shutil.rmtree

    def _rmtree_boom(path, *a, **k):
        # 模拟 rmtree 删到一半子文件抛 OSError（权限/被占用）
        if Path(path) == bad_wt:
            raise OSError("simulated mid-delete failure on child file")
        return real_rmtree(path, *a, **k)

    monkeypatch.setattr(sec.shutil, "rmtree", _rmtree_boom)

    diagnosis = {
        "drift": {"global_agents": []},
        "orphan_residual": {"global_agents": []},
        "redundant": {},
        "pileup": {"cache_old": [], "worktrees": [str(bad_wt)]},
    }
    res = repair_four_treatments(diagnosis,
                                 global_agents_dir=(tmp_path / "g"),
                                 src_agents_dir=(tmp_path / "s"))
    monkeypatch.undo()

    # 独立断言 ①：partial_failed 暴露删失败的 path（可观测·回执与磁盘一致）
    partial = res.get("worktrees_partial_failed", [])
    assert str(bad_wt) in [str(p) for p in partial], \
        f"rmtree 半删失败的 path 未进 worktrees_partial_failed（不可观测）：{partial}"
    # 独立断言 ②：cleaned 不含删失败的 path（删失败≠成功清理）
    assert str(bad_wt) not in res.get("worktrees_cleaned", []), \
        "删失败的 path 不该出现在 worktrees_cleaned"


# ===========================================================================
# 收编 D — EDGE-2 symlink 残留（MED·归 AC4/AC1·真缺口·先红）
#   缺口：rmtree 对 symlink-to-dir 抛 OSError 被吞 → symlink 永不被清（静默堆积清不掉）。
#   修复：清理时 path.is_symlink() 显式分流（symlink→path.unlink() 删链接本身不碰目标·
#   真实目录→rmtree）。保持「不误删 symlink 指向的真实数据」安全兜底。
# ===========================================================================

def test_w21_s7_collect_d_symlink_unlinked_not_target(tmp_path, iso_home):
    """收编-D·_clean_residual_worktrees：symlink 被 unlink 清掉·指向的真实目录字节不变。

    独立断言：① symlink 被清掉（不再存在）；② symlink 指向的真实目录及其内容完整保留
    （不误删目标·安全兜底成立）。
    """
    # 真实目录（symlink 指向它·绝不该被误删）·在 tmp_path 下
    real_target = tmp_path / "real-data-dir"
    real_target.mkdir()
    (real_target / "precious.txt").write_text("PRECIOUS-DATA\n", encoding="utf-8")
    precious_before = (real_target / "precious.txt").read_bytes()

    # worktrees 下造 symlink 形态的 agent-* 残留（指向 real_target）
    wt_root = tmp_path / "proj" / ".claude" / "worktrees"
    wt_root.mkdir(parents=True)
    sym = wt_root / "agent-symlink"
    os.symlink(str(real_target), str(sym), target_is_directory=True)
    assert sym.is_symlink(), "前置：sym 应是 symlink"

    cleaned = _clean_residual_worktrees([str(sym)])

    # 独立断言 ①：symlink 被清掉（unlink 链接本身）
    assert not sym.exists() and not sym.is_symlink(), \
        "symlink 形态 worktree 残留未被清掉（堆积清不掉·违处置目标）"
    assert str(sym) in [str(p) for p in cleaned], \
        f"symlink 清理未进回执：{cleaned}"
    # 独立断言 ②：指向的真实目录及内容完整（不误删目标·安全兜底）
    assert real_target.is_dir(), "symlink 指向的真实目录被误删（数据丢失自伤）"
    assert (real_target / "precious.txt").read_bytes() == precious_before, \
        "symlink 指向的真实数据被改/删（违「不碰目标」安全兜底）"


def test_w21_s7_collect_d_symlink_cache_unlinked_not_target(tmp_path, iso_home):
    """收编-D·_clean_plugin_cache：symlink 形态 cache 旧版被 unlink·指向真实目录不误删。

    独立断言：① symlink 被清掉；② 指向的真实目录完整保留。
    需先让 _installed_plugin_version 读到当前版（否则 fail-closed 不删任何 cache）。
    """
    # 让 installed_plugins.json 读到当前版 = "9.9.9"（与下面 symlink 名不同·不触发保护）。
    #   ⚠️ plugin_key 须用完整 'qiyi-aicoder-env@qiyi-open'（_installed_plugin_version 默认键）·
    #   version 字段是 str（非 list·实测 installed_plugins.json 形态 entries[0]["version"]=字符串）。
    plugins_json = iso_home / ".claude" / "plugins" / "installed_plugins.json"
    plugins_json.parent.mkdir(parents=True)
    plugins_json.write_text(
        '{"version": 2, "plugins": '
        '{"qiyi-aicoder-env@qiyi-open": [{"version": "9.9.9"}]}}',
        encoding="utf-8")

    # 真实目录（cache symlink 指向它）
    real_target = tmp_path / "real-cache-data"
    real_target.mkdir()
    (real_target / "keep.txt").write_text("KEEP-CACHE\n", encoding="utf-8")
    keep_before = (real_target / "keep.txt").read_bytes()

    # cache 旧版目录形态 = symlink（名为某旧版本号·非当前 9.9.9）
    cache_root = iso_home / ".claude" / "plugins" / "cache" / "qiyi-open" / "qiyi-aicoder-env"
    cache_root.mkdir(parents=True)
    sym = cache_root / "3.4.0"
    os.symlink(str(real_target), str(sym), target_is_directory=True)
    assert sym.is_symlink(), "前置：cache sym 应是 symlink"

    cleaned = _clean_plugin_cache([str(sym)])

    # 独立断言 ①：symlink 被清掉
    assert not sym.exists() and not sym.is_symlink(), \
        "symlink 形态 cache 旧版未被清掉（堆积清不掉）"
    assert str(sym) in [str(p) for p in cleaned], f"symlink cache 清理未进回执：{cleaned}"
    # 独立断言 ②：指向的真实目录完整
    assert real_target.is_dir(), "symlink 指向的真实 cache 目录被误删"
    assert (real_target / "keep.txt").read_bytes() == keep_before, \
        "symlink 指向的真实数据被改/删（违「不碰目标」安全兜底）"


# ===========================================================================
# 收编 E — CR-3 redundant 删前内容校验（MED·归 AC1/AC3·真缺口·先红）
#   缺口：redundant 冗余处置删前无 sha256/内容比对·直接 unlink（盲删·若副本内容已分叉
#   可能删掉非预期的）。
#   修复：redundant 删前加 sha256/内容比对（确认是真冗余副本==权威源才删·内容不等则
#   保守不删 + 报告暴露）。
# ===========================================================================

def test_w21_s7_collect_e_redundant_content_verify_before_delete(tmp_path, iso_home):
    """收编-E·repair_four_treatments 冗余处置：删前 sha256 比对·内容!=权威源则保守不删。

    造「名字像冗余副本但内容 != 权威源」的副本 → 断言不被盲删（保守保留 + 报告暴露）。
    独立断言：① 内容分叉的副本未被删（保守保留）；② 它进 redundant_skipped 报告（可观测）；
             ③ 真同内容的冗余副本仍被正常删（不误伤合法收敛·回归）。
    """
    mem_dir = tmp_path / "mem"
    mem_dir.mkdir()
    # copies[0] = 权威源
    auth = mem_dir / "feedback_rfc_traps.md"
    auth.write_text("AUTHORITATIVE-CONTENT\n", encoding="utf-8")
    auth_digest = _sha256_of(auth)

    # copies[1] = 内容分叉的「疑似冗余副本」（内容 != 权威源·不该盲删）
    diverged_dir = tmp_path / "proj-mem"
    diverged_dir.mkdir()
    diverged = diverged_dir / "feedback_rfc_traps.md"
    diverged.write_text("DIVERGED-DIFFERENT-CONTENT\n", encoding="utf-8")

    # copies[2] = 真同内容的冗余副本（==权威源·应正常删）
    same_dir = tmp_path / "proj-mem2"
    same_dir.mkdir()
    same = same_dir / "feedback_rfc_traps.md"
    same.write_text("AUTHORITATIVE-CONTENT\n", encoding="utf-8")  # 同内容
    assert _sha256_of(same) == auth_digest, "前置：same 应与权威源同 sha256"

    diagnosis = {
        "drift": {"global_agents": []},
        "orphan_residual": {"global_agents": []},
        "redundant": {
            "feedback_rfc_traps.md": [str(auth), str(diverged), str(same)],
        },
        "pileup": {"cache_old": [], "worktrees": []},
    }
    res = repair_four_treatments(diagnosis,
                                 global_agents_dir=(tmp_path / "g"),
                                 src_agents_dir=(tmp_path / "s"))

    # 独立断言 ①：内容分叉的副本未被盲删（保守保留·保护 > 清理）
    assert diverged.exists(), \
        "内容分叉的副本被盲删（违删前 sha256 校验·可能删掉非预期的）"
    # 独立断言 ②：分叉副本进报告暴露（可观测·非沉默保留）
    skipped = res.get("redundant_skipped", [])
    assert str(diverged) in [str(p) for p in skipped], \
        f"内容分叉副本未进 redundant_skipped 报告（不可观测）：{skipped}"
    # 独立断言 ③：真同内容的冗余副本仍被正常删（不误伤合法收敛·回归）
    assert not same.exists(), \
        "真同内容（==权威源）的冗余副本应被正常删（删前校验不该误伤合法收敛）"
    assert str(same) in res.get("redundant_removed", []), \
        "真冗余副本删除未进 redundant_removed 回执"
    # 权威源恒保留
    assert auth.exists(), "权威源 copies[0] 绝不该被删"
