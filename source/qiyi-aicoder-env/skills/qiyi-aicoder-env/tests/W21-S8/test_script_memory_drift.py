"""W21-S8 — 漂移诊断+收敛+源缺失 fail-closed 扩展到脚本/memory 两类。

绑 contract.yaml W21-S8 段（design_points: SCRIPT_DRIFT_NAMES / MEMORY_DRIFT_NAMES /
_detect_drift_by_filename + 复用 check_four_symptoms / repair_four_treatments /
_source_missing_failclosed / _converge_file_to_source）+ acceptance 6 test_id
+ uat/W21-S8.md（AC1-AC6）+ W21-RFC-v0.7.md §1.4/§1.5（脚本/memory「查全局副本跟源一不一样→用源覆盖」）
+ §1.2 基线矩阵（脚本源 templates/scripts/·memory 源 templates/memory/·只认 SCRIPT_DRIFT_NAMES 名单内）。

W27-S4 适配：原唯一分发脚本 sky-rfc-quality-check.py 整族删（源已删·收编 _SCRIPT_ORPHAN_DENYLIST
清残留）→ 生产 SCRIPT_DRIFT_NAMES 清空。脚本类漂移收敛**机制**保留（通用基础设施·将来再分发
脚本即复用）——本文件机制测试改用合成分发脚本名 + monkeypatch 注入 SCRIPT_DRIFT_NAMES 验机制；
名单边界测试改验删除态（rfc 脚本不在收敛名单·在 orphan denylist·二者互斥不双挂）。

设计要点（RFC §1.4/1.5 + S2/S3/W19 框架·扩展非重造）：
  当前 S2 check_four_symptoms / S3 repair_four_treatments 的「漂移」诊断+处置只覆盖 agent 类。
  本 Story 把漂移诊断 + 收敛 + 源缺失 fail-closed 扩展到工具类另两类——
    - 脚本（~/.claude/scripts/ 下分发脚本·源 templates/scripts/·按 SCRIPT_DRIFT_NAMES）
    - memory（~/.claude/memory/feedback_rfc_traps.md·源 templates/memory/）
  复用 W19 _converge_file_to_source（SHA-256 != 源就覆盖）·⛔ 非 W12 install-if-missing 跳过本地改。

铁律：
- ⛔ `assert X or Y` 二选一断言禁用；多判据用独立 assert（W15 D1-F·项目铁律）。
- ✅ in 集合断言（`assert x in {...}`）合法，非 or 二选一。
- ✅ 隔离铁律（最高优先·本轮新增脚本/memory 两真实目录风险）：iso_home（tmp_path + monkeypatch
   HOME + setattr sec.Path.home + delenv SKY_AGENTS_TARGET）·绝不碰真实 ~/.claude/scripts、~/.claude/memory。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，把 checks 目录加入 sys.path 后 import 模块（照抄 W21-S4 范式）
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    MEMORY_DRIFT_NAMES,
    SCRIPT_DRIFT_NAMES,
    _detect_drift_by_filename,
    _source_missing_failclosed,
    check_four_symptoms,
    repair_four_treatments,
)

# 漂移诊断对象的全文件名（测试本地复刻防 import 偶发）。
# W27-S4：SCRIPT_FNAME 改合成分发脚本名（原 sky-rfc-quality-check.py 已删·生产名单空）——
#   机制测试经 script_drift_subject fixture monkeypatch 注入 SCRIPT_DRIFT_NAMES 后跑（机制保留）。
SCRIPT_FNAME = "sky-demo-dist.py"
RETIRED_SCRIPT_FNAME = "sky-rfc-quality-check.py"  # W27-S4 已删·应在 orphan denylist 非收敛名单
VERSION_CHECK_FNAME = "qiyi-version-check.py"  # 开发仓自用·非自愈对象（AC6 边界）
MEMORY_FNAME = "feedback_rfc_traps.md"


# ---------------------------------------------------------------------------
# fixture helpers — 受控目录构造（tmp_path·iso_home·绝不碰真实环境）
# ---------------------------------------------------------------------------

@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """隔离 HOME → tmp_path/home（全局 scripts/memory/agents 全落 tmp·绝不碰真实 ~/.claude）。

    最高优先隔离铁律：S8 涉真实 ~/.claude/scripts、~/.claude/memory——
      ① monkeypatch.setenv HOME（_home() 走 os.environ['HOME']）；
      ② setattr sec.Path.home（双保险·防 Path.home() 旁路读真实家目录）；
      ③ delenv SKY_AGENTS_TARGET（防 agent 落点被环境变量旁路到真实目录·虽 S8 不碰 agent 仍清）。
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


@pytest.fixture
def script_drift_subject(monkeypatch):
    """W27-S4：注入合成分发脚本名到生产 SCRIPT_DRIFT_NAMES（生产名单已清空·机制保留验证用）。

    check_four_symptoms / repair_four_treatments / heal_* 运行期读模块全局 SCRIPT_DRIFT_NAMES——
    monkeypatch.setattr(sec, ...) 对其可见；测试结束自动还原（不污染其余用例）。
    """
    monkeypatch.setattr(sec, "SCRIPT_DRIFT_NAMES", (SCRIPT_FNAME,))


def _seed_script_source(tmp_path: Path, content: str = "SCRIPT-SRC\n") -> Path:
    """造脚本源目录 templates/scripts/·写名单内分发脚本（= 权威源）。返回源目录。"""
    src = tmp_path / "templates" / "scripts"
    src.mkdir(parents=True, exist_ok=True)
    (src / SCRIPT_FNAME).write_text(content, encoding="utf-8")
    return src


def _seed_memory_source(tmp_path: Path, content: str = "MEMORY-SRC\n") -> Path:
    """造 memory 源目录 templates/memory/·写 feedback_rfc_traps.md（= 权威源）。返回源目录。"""
    src = tmp_path / "templates" / "memory"
    src.mkdir(parents=True, exist_ok=True)
    (src / MEMORY_FNAME).write_text(content, encoding="utf-8")
    return src


def _seed_global_script(home: Path, content: str) -> Path:
    """造全局脚本副本 ~/.claude/scripts/{SCRIPT_FNAME}。返回副本路径。"""
    d = home / ".claude" / "scripts"
    d.mkdir(parents=True, exist_ok=True)
    p = d / SCRIPT_FNAME
    p.write_text(content, encoding="utf-8")
    return p


def _seed_global_memory(home: Path, content: str) -> Path:
    """造全局 memory 副本 ~/.claude/memory/feedback_rfc_traps.md。返回副本路径。"""
    d = home / ".claude" / "memory"
    d.mkdir(parents=True, exist_ok=True)
    p = d / MEMORY_FNAME
    p.write_text(content, encoding="utf-8")
    return p


def _sha256(path: Path) -> str:
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# ═════════════════════════════════════════════════════════════════════════════
# 边界常量自检：SCRIPT_DRIFT_NAMES 删除态边界（W27-S4·RFC §1.2·AC6 前置）
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s8_drift_name_lists_well_formed():
    """SCRIPT_DRIFT_NAMES / MEMORY_DRIFT_NAMES 名单边界（独立断言·AC1/AC2/AC6 锚·W27-S4 删除态）。"""
    # 断言 1（W27-S4）：原唯一分发脚本已除名（源已删·无源可收敛·残留走 orphan denylist 清）
    assert RETIRED_SCRIPT_FNAME not in SCRIPT_DRIFT_NAMES
    # 断言 2（W27-S4）：退役脚本在 orphan denylist（清残留）·与收敛名单互斥不双挂
    assert RETIRED_SCRIPT_FNAME in sec._SCRIPT_ORPHAN_DENYLIST
    # 断言 3：脚本名单 ⛔ 不含 qiyi-version-check.py（开发仓自用·非分发·非自愈对象·RFC §1.2 边界）
    assert VERSION_CHECK_FNAME not in SCRIPT_DRIFT_NAMES
    # 断言 4：memory 名单含 feedback_rfc_traps.md（memory 基线恒 1 个·不随 W27-S4 删除）
    assert MEMORY_FNAME in MEMORY_DRIFT_NAMES


# ═════════════════════════════════════════════════════════════════════════════
# AC1 — 脚本类漂移诊断：全局脚本副本 SHA-256 != 源 → check 诊断为漂移（按全文件名比对）
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s8_detect_script_drift_by_sha256(tmp_path, iso_home, script_drift_subject):
    """AC1：脚本全局副本（~/.claude/scripts/ 下名单内分发脚本）内容 vs 源
    （templates/scripts/）SHA-256 不一致 → check_four_symptoms 诊断为漂移。

    独立断言：按**全文件名**比对（.py 全名·非 {name}.md 拼接）。
    """
    biz = tmp_path / "sky-policy-review"  # 业务项目（无哨兵·is_self_repo=False）
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    script_src = _seed_script_source(tmp_path, "SCRIPT-SRC\n")
    mem_src = _seed_memory_source(tmp_path, "MEMORY-SRC\n")
    # 全局脚本副本漂移（内容 != 源）
    _seed_global_script(iso_home, "SCRIPT-DRIFTED\n")
    # 全局 memory 副本与源一致（隔离变量·只验脚本漂移）
    _seed_global_memory(iso_home, "MEMORY-SRC\n")

    diag = check_four_symptoms(
        biz, src_agents=agent_src,
        src_scripts=script_src, src_memory=mem_src)

    # 断言 1：脚本类漂移诊断结果存在（drift 区有 scripts 子类·扩展非破坏 global_agents）
    assert SCRIPT_FNAME in diag["drift"]["scripts"]
    # 断言 2：诊断按全文件名（.py 全名·非 {name}.md）——{脚本名}.md 这种拼接产物不应出现
    assert f"{SCRIPT_FNAME}.md" not in diag["drift"]["scripts"]
    # 断言 3：未漂移的脚本不进清单（这里全局 memory 一致·memory 不进脚本漂移清单）
    assert MEMORY_FNAME not in diag["drift"]["scripts"]


def test_w21_s8_detect_drift_by_filename_helper(tmp_path):
    """AC1 锚谓词：_detect_drift_by_filename 接全文件名比对（脚本 .py·非 {name}.md）。"""
    src = tmp_path / "src"
    src.mkdir()
    (src / SCRIPT_FNAME).write_text("SRC\n", encoding="utf-8")
    landed = tmp_path / "landed"
    landed.mkdir()
    (landed / SCRIPT_FNAME).write_text("DRIFTED\n", encoding="utf-8")  # != 源

    out = _detect_drift_by_filename(landed, src, [SCRIPT_FNAME])

    # 断言 1：漂移（副本 != 源）按全文件名进清单
    assert SCRIPT_FNAME in out
    # 断言 2：返回的就是全文件名本身（.py·非 {name}.md 拼接）
    assert all(name == SCRIPT_FNAME for name in out)


# ═════════════════════════════════════════════════════════════════════════════
# AC2 — memory 类内容漂移诊断：全局 memory 副本 SHA-256 != 源 → 诊断为「内容漂移」
#   （区别于既有冗余两副本诊断·两者并存不互斥）
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s8_detect_memory_content_drift_by_sha256(tmp_path, iso_home):
    """AC2：memory 全局副本（~/.claude/memory/feedback_rfc_traps.md）vs 源
    （templates/memory/）SHA-256 不一致 → 诊断为「内容漂移」。

    独立断言：是「内容漂移」诊断（drift 区·区别于既有 redundant 两副本诊断·并存不互斥）。
    """
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    script_src = _seed_script_source(tmp_path, "SCRIPT-SRC\n")
    mem_src = _seed_memory_source(tmp_path, "MEMORY-SRC\n")
    # 全局 memory 副本漂移（内容 != 源）
    _seed_global_memory(iso_home, "MEMORY-DRIFTED\n")
    # 全局脚本副本一致（隔离变量·只验 memory 漂移）
    _seed_global_script(iso_home, "SCRIPT-SRC\n")

    diag = check_four_symptoms(
        biz, src_agents=agent_src,
        src_scripts=script_src, src_memory=mem_src)

    # 断言 1：memory 内容漂移诊断结果存在（drift 区有 memory 子类·内容漂移·非 redundant）
    assert MEMORY_FNAME in diag["drift"]["memory"]
    # 断言 2：这是 drift（内容漂移）诊断·与既有 redundant 诊断区是两个独立区（并存不互斥）
    assert "memory" in diag["drift"]
    assert "redundant" in diag  # redundant 诊断区仍在·两者并存
    # 断言 3：脚本副本一致 → 不进 memory 漂移清单（隔离·内容漂移只认真漂的）
    assert SCRIPT_FNAME not in diag["drift"]["memory"]


# ═════════════════════════════════════════════════════════════════════════════
# AC3 — 脚本/memory 漂移收敛：repair 处置后 脚本副本==源 且 memory 副本==源（两条分开断·禁 or）
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s8_treat_script_and_memory_drift_converge_to_source(tmp_path, iso_home, script_drift_subject):
    """AC3：repair_four_treatments 处置后 脚本副本 SHA-256 == 源 **且** memory 副本 == 源。

    独立断言：脚本副本==源 + memory 副本==源（两条分开断·禁 or 二选一）。
    复用 W19 _converge_file_to_source 用源覆盖（非 W12 install-if-missing 跳过本地改）。
    """
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    script_src = _seed_script_source(tmp_path, "SCRIPT-SRC-AUTHORITY\n")
    mem_src = _seed_memory_source(tmp_path, "MEMORY-SRC-AUTHORITY\n")
    # 全局两副本都漂移（内容 != 源·待收敛覆盖）
    script_landed = _seed_global_script(iso_home, "SCRIPT-DRIFTED-LOCAL\n")
    mem_landed = _seed_global_memory(iso_home, "MEMORY-DRIFTED-LOCAL\n")

    diag = check_four_symptoms(
        biz, src_agents=agent_src,
        src_scripts=script_src, src_memory=mem_src)
    treat = repair_four_treatments(
        diag,
        src_scripts=script_src, src_memory=mem_src)

    # 断言 1（独立·禁 or）：脚本全局副本收敛后 SHA-256 == 源（用源覆盖·非跳过）
    assert _sha256(script_landed) == _sha256(script_src / SCRIPT_FNAME)
    # 断言 2（独立·禁 or）：memory 全局副本收敛后 SHA-256 == 源（用源覆盖·非跳过）
    assert _sha256(mem_landed) == _sha256(mem_src / MEMORY_FNAME)
    # 断言 3：处置回执暴露脚本被收敛（可观测·真写盘）
    assert str(script_landed) in treat["script_drift_converged"]
    # 断言 4：处置回执暴露 memory 被收敛（可观测·真写盘）
    assert str(mem_landed) in treat["memory_drift_converged"]


def test_w21_s8_converge_overwrites_not_skip_local_edit(tmp_path, iso_home, script_drift_subject):
    """AC3 治根：脚本/memory 走 W19 覆盖语义（!= 源就覆盖）·⛔ 非 W12 install-if-missing 跳过本地改。

    W12 既有 repair_rfc_* 对「字节不一致但合法」跳过不覆盖（护本地手改）——与漂移收敛语义相反。
    本测试确认 S8 收敛对本地手改的副本**用源覆盖**（不沿用 W12 跳过逻辑）。
    """
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    script_src = _seed_script_source(tmp_path, "OFFICIAL-SOURCE\n")
    mem_src = _seed_memory_source(tmp_path, "OFFICIAL-MEMORY\n")
    # 本地手改（非空·合法·W12 会跳过·S8 必须覆盖）
    script_landed = _seed_global_script(iso_home, "LOCAL-HAND-EDIT-LOOKS-VALID\n")
    mem_landed = _seed_global_memory(iso_home, "LOCAL-MEMORY-HAND-EDIT\n")

    diag = check_four_symptoms(
        biz, src_agents=agent_src, src_scripts=script_src, src_memory=mem_src)
    repair_four_treatments(diag, src_scripts=script_src, src_memory=mem_src)

    # 断言 1：脚本本地手改被源覆盖（内容 == 官方源·非保留本地手改）
    assert script_landed.read_text(encoding="utf-8") == "OFFICIAL-SOURCE\n"
    # 断言 2：memory 本地手改被源覆盖（内容 == 官方源）
    assert mem_landed.read_text(encoding="utf-8") == "OFFICIAL-MEMORY\n"


# ═════════════════════════════════════════════════════════════════════════════
# AC4 — 脚本源缺失 fail-closed：脚本源丢 → 跳过不瞎补 + 健康报告标红（两条分开断）
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s8_script_source_missing_fail_closed_red(tmp_path):
    """AC4：脚本源（templates/scripts/ 下名单内分发脚本）丢失 → 跳过不瞎补 + 标红。

    独立断言：跳过（不进 filtered_drift·不拿空/无源覆盖好副本）+ 标红（red=True + 报告文案）
    两条分开断·扩 _source_missing_failclosed 覆盖脚本类·CR-1。
    """
    # 脚本源目录存在但源文件缺（造空 scripts 目录·不写脚本文件）
    src = tmp_path / "templates" / "scripts"
    src.mkdir(parents=True)
    # 诊断清单含脚本漂移（全局副本被诊断漂移·但源已缺）
    diagnosis = {"drift": {"scripts": [SCRIPT_FNAME]}}

    out = _source_missing_failclosed(
        diagnosis, src,
        expected_names=[SCRIPT_FNAME],
        drift_key="scripts",
        names_are_filenames=True)

    # 断言 1：源缺失项被识别（名单内分发脚本进 missing·源损坏）
    assert SCRIPT_FNAME in out["missing"]
    # 断言 2（独立·跳过不瞎补）：源缺失项剔出 filtered_drift（不交 repair·防拿空源覆盖好副本）
    assert SCRIPT_FNAME not in out["filtered_drift"]
    # 断言 3（独立·标红）：red 标记为 True（健康报告标红口径）
    assert out["red"] is True
    # 断言 4（独立·标红文案）：报告含「源缺失」+「需人工补」
    assert "源缺失" in out["report"]
    assert "需人工补" in out["report"]


# ═════════════════════════════════════════════════════════════════════════════
# AC5 — memory 源缺失 fail-closed：memory 源丢 → 跳过不瞎补 + 健康报告标红（两条分开断）
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s8_memory_source_missing_fail_closed_red(tmp_path):
    """AC5：memory 源（templates/memory/feedback_rfc_traps.md）丢失 → 跳过不瞎补 + 标红。

    独立断言：跳过（不进 filtered_drift）+ 标红（red=True + 报告文案）两条分开断·
    扩 _source_missing_failclosed 覆盖 memory 类·CR-1。
    """
    # memory 源目录存在但源文件缺（造空 memory 目录·不写 feedback_rfc_traps.md）
    src = tmp_path / "templates" / "memory"
    src.mkdir(parents=True)
    diagnosis = {"drift": {"memory": [MEMORY_FNAME]}}

    out = _source_missing_failclosed(
        diagnosis, src,
        expected_names=[MEMORY_FNAME],
        drift_key="memory",
        names_are_filenames=True)

    # 断言 1：源缺失项被识别（feedback_rfc_traps.md 进 missing）
    assert MEMORY_FNAME in out["missing"]
    # 断言 2（独立·跳过不瞎补）：源缺失项剔出 filtered_drift（不交 repair·防拿空源覆盖好副本）
    assert MEMORY_FNAME not in out["filtered_drift"]
    # 断言 3（独立·标红）：red=True
    assert out["red"] is True
    # 断言 4（独立·标红文案）：报告含「源缺失」+「需人工补」
    assert "源缺失" in out["report"]
    assert "需人工补" in out["report"]


def test_w21_s8_source_missing_filename_mode_present_no_red(tmp_path):
    """AC4/AC5 反例：源在（全文件名模式）→ 无源缺失 + filtered_drift 保留 + red=False。"""
    src = tmp_path / "templates" / "scripts"
    src.mkdir(parents=True)
    (src / SCRIPT_FNAME).write_text("SRC\n", encoding="utf-8")  # 源存在
    diagnosis = {"drift": {"scripts": [SCRIPT_FNAME]}}

    out = _source_missing_failclosed(
        diagnosis, src, expected_names=[SCRIPT_FNAME],
        drift_key="scripts", names_are_filenames=True)

    # 断言 1：源在 → missing 为空
    assert out["missing"] == []
    # 断言 2：源在 → filtered_drift 保留该项（交 repair 收敛·有源可依）
    assert SCRIPT_FNAME in out["filtered_drift"]
    # 断言 3：无源缺失 → red=False（健康）
    assert out["red"] is False


# ═════════════════════════════════════════════════════════════════════════════
# AC6 — 边界·开发仓自用脚本不碰：脚本类漂移诊断/收敛只认 SCRIPT_DRIFT_NAMES 名单内
#   qiyi-version-check.py（开发仓自用·不分发）即使全局副本与源不一致也不入诊断/不收敛
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s8_version_check_script_excluded_from_drift(tmp_path, iso_home, script_drift_subject):
    """AC6：脚本类漂移诊断/收敛只认 SCRIPT_DRIFT_NAMES 名单内·qiyi-version-check.py
    即使全局副本与源不一致也不入诊断清单·不收敛（RFC §1.2 开发仓自用脚本边界）。

    独立断言：version-check 既不诊断（不入 drift.scripts）也不收敛（不进 script_drift_converged）。
    """
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    # 脚本源目录同时含两个脚本（名单内分发脚本 + 名单外 qiyi-version-check.py）
    script_src = tmp_path / "templates" / "scripts"
    script_src.mkdir(parents=True)
    (script_src / SCRIPT_FNAME).write_text("RFC-SRC\n", encoding="utf-8")
    (script_src / VERSION_CHECK_FNAME).write_text("VERSION-SRC\n", encoding="utf-8")
    mem_src = _seed_memory_source(tmp_path, "MEMORY-SRC\n")
    # 全局两脚本副本都与源不一致（rfc-quality 漂移·version-check 也"漂移"但应被边界排除）
    sd = iso_home / ".claude" / "scripts"
    sd.mkdir(parents=True)
    (sd / SCRIPT_FNAME).write_text("RFC-DRIFTED\n", encoding="utf-8")
    version_landed = sd / VERSION_CHECK_FNAME
    version_landed.write_text("VERSION-DRIFTED\n", encoding="utf-8")
    _seed_global_memory(iso_home, "MEMORY-SRC\n")

    diag = check_four_symptoms(
        biz, src_agents=agent_src, src_scripts=script_src, src_memory=mem_src)
    treat = repair_four_treatments(diag, src_scripts=script_src, src_memory=mem_src)

    # 断言 1：名单内分发脚本进漂移诊断（自愈对象·确认诊断链路活）
    assert SCRIPT_FNAME in diag["drift"]["scripts"]
    # 断言 2（独立·边界）：qiyi-version-check.py 不入漂移诊断清单（开发仓自用·非自愈对象）
    assert VERSION_CHECK_FNAME not in diag["drift"]["scripts"]
    # 断言 3（独立·边界）：qiyi-version-check.py 不被收敛（不进收敛回执·副本字节不变）
    assert str(version_landed) not in treat["script_drift_converged"]
    # 断言 4（独立·边界）：version-check 全局副本字节级未被动（内容 == 原漂移内容·未被源覆盖）
    assert version_landed.read_text(encoding="utf-8") == "VERSION-DRIFTED\n"


# ═════════════════════════════════════════════════════════════════════════════
# 守骨架回归：agent 类既有诊断/处置字段在扩展后必须仍存在（扩展非破坏）
# ═════════════════════════════════════════════════════════════════════════════

def test_w21_s8_agent_drift_keys_intact_after_extension(tmp_path, iso_home):
    """守骨架：扩展脚本/memory 后·agent 类既有 drift.global_agents / treatment.drift_converged
    诊断/处置字段仍在（扩展非破坏·additive·agent 行为不破）。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    agent_src = tmp_path / "plugin_src" / "agents"
    agent_src.mkdir(parents=True)
    for n in AGENT_NAMES:
        (agent_src / f"{n}.md").write_text("AGENT-SRC\n", encoding="utf-8")
    script_src = _seed_script_source(tmp_path, "SCRIPT-SRC\n")
    mem_src = _seed_memory_source(tmp_path, "MEMORY-SRC\n")

    diag = check_four_symptoms(
        biz, src_agents=agent_src, src_scripts=script_src, src_memory=mem_src)
    treat = repair_four_treatments(
        diag, src_agents_dir=agent_src, src_scripts=script_src, src_memory=mem_src)

    # 断言 1：agent 漂移既有键仍在（global_agents·扩展非破坏）
    assert "global_agents" in diag["drift"]
    # 断言 2：脚本/memory 新键并列加入（不替换 global_agents）
    assert "scripts" in diag["drift"]
    assert "memory" in diag["drift"]
    # 断言 3：处置回执 agent 既有键仍在（drift_converged·扩展非破坏）
    assert "drift_converged" in treat
