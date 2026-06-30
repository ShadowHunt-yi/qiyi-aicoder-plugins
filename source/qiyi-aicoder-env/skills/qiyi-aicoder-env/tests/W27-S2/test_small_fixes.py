"""W27-S2 — 小修批：M2 异常捕获 / M3 P11 哨兵真守护 / A1-14 check_pack 包护 /
MANAGED_AGENT_NAMES 补第 11 个。

机械绑 dev/W27/contract.yaml W27-S2-DP7/DP8/DP9/DP13 + AC-S2-6/7/8/12 + uat/W27-S2.md。

⛔ 铁律：禁 assert X or Y；⛔ MANAGED 总数禁硬编码 11（S4 删 2 个 agent 后名单变 9·
断成员存在与无重复即可）。
隔离：tmp_path + monkeypatch HOME 三重隔离（setenv HOME + setattr Path.home +
delenv SKY_AGENTS_TARGET）·绝不碰真实 ~/.claude/agents/。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
CHECKS_DIR = SKILL_ROOT / "checks"
W21S6_TEST = SKILL_ROOT / "tests" / "W21-S6" / "test_baseline_converge.py"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402

MARKER_TEXT = (
    "---\n"
    "marker: qiyi-aicoder-env-self-repo\n"
    "managed-by: qiyi-aicoder-env\n"
    "---\n"
    "# DEV-REPO-MARKER（明牌哨兵）\n"
)


@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """三重隔离 HOME（setenv + setattr Path.home + delenv SKY_AGENTS_TARGET）。"""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


# ═════════════ AC-S2-6：DP7 M2 _installed_plugin_version 捕获 (OSError, ValueError) ═════════════

def test_installed_plugin_version_tolerates_corrupt_json(tmp_path, monkeypatch, iso_home):
    """AC-S2-6：验 M2——installed_plugins.json 损坏（非法 JSON/结构错型）时
    _installed_plugin_version 不抛异常·auto-heal 不炸（独立断言 OSError 路径 +
    ValueError 路径各自被捕获·禁 or）。"""
    inst = iso_home / ".claude" / "plugins" / "installed_plugins.json"
    inst.parent.mkdir(parents=True, exist_ok=True)

    # ── 路径 1（OSError）：文件缺失 → None（fail-closed·不抛）──
    assert not inst.exists()
    assert sec._installed_plugin_version() is None, (
        "M2/OSError 路径：installed_plugins.json 缺失应返 None（fail-closed）")

    # ── 路径 2（ValueError 之 JSONDecodeError）：非法 JSON → None（不抛）──
    inst.write_text("{corrupt json!!", encoding="utf-8")
    assert sec._installed_plugin_version() is None, (
        "M2/ValueError 路径：非法 JSON 应返 None（json.JSONDecodeError ⊂ ValueError）")

    # ── 路径 3（ValueError 之 UnicodeDecodeError）：非法 UTF-8 字节 → None（不抛不炸）──
    inst.write_bytes(b"\xff\xfe\x00bad bytes not utf8")
    result = sec._installed_plugin_version()  # 修复前：UnicodeDecodeError 穿透崩
    assert result is None, (
        "M2：非法 UTF-8 字节（UnicodeDecodeError ⊂ ValueError）应返 None"
        "（捕获改 (OSError, ValueError) 一行治根·损坏文件不炸 auto-heal）")

    # ── auto-heal 链路不炸：scan_plugin_cache_versions(do_heal) 内部调它·全程不抛 ──
    cache = iso_home / ".claude" / "plugins" / "cache" / "qiyi-open" / "sky-x"
    (cache / "1.0.0").mkdir(parents=True)
    healed = sec.scan_plugin_cache_versions(do_heal=True)  # 修复前此处穿透崩
    # fail-closed：当前版读不到 → 一个都不删（保护）
    assert (cache / "1.0.0").is_dir(), (
        "M2：installed 损坏 → fail-closed 不删任何 cache（保护 > 清理·heal 不炸）")


# ═════════════ AC-S2-7：DP8 M3 P11 哨兵真守护 ═════════════

def test_w21s6_sentinel_real_guard(tmp_path, iso_home):
    """AC-S2-7：验 M3 哨兵真守护——fake_home 装已知 agent → 真跑 S6 清理 → 断言不该动的
    文件字节不变（独立断言清理真跑 + 该删的删 + 不该动的字节逐一不变·禁 or）。"""
    # ── 造开发仓 + 源 + 项目级装齐（S6-2 双前置放行条件）──
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    (repo / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    src = repo / "templates" / "agents"
    src.mkdir(parents=True)
    for n in sec.MANAGED_AGENT_NAMES:
        (src / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")
    sec.converge_agents_to_project(repo, src_agents=src)  # 项目级全 MANAGED 兜底

    # ── fake_home 装已知 agent：MANAGED 裸名旧份（该删）+ 非 MANAGED（不该动）──
    glob_agents = iso_home / ".claude" / "agents"
    glob_agents.mkdir(parents=True)
    for n in sec.MANAGED_AGENT_NAMES:
        (glob_agents / f"{n}.md").write_text("STALE-GLOBAL\n", encoding="utf-8")
    untouched = {
        "sky-user-own.md": "user's own sky-prefixed agent\n",      # 用户自建 sky-*
        "other-skill-agent.md": "another skill's agent\n",          # 别 skill 的 agent
    }
    for fn, body in untouched.items():
        (glob_agents / fn).write_text(body, encoding="utf-8")
    untouched_bytes = {fn: (glob_agents / fn).read_bytes() for fn in untouched}

    # ── 真跑 S6 清理（非摆设断言——双前置满足 → 真删全局裸名）──
    result = sec._clean_global_bare_agents(repo, global_agents_dir=glob_agents, src_agents=src)

    # ── 断言 1（清理真跑）：gated=False + cleaned 非空（删真发生）──
    assert result["gated"] is False, "M3：双前置满足必须放行真清理（gated=False·非摆设）"
    assert result["cleaned"], "M3：清理回执 cleaned 必须非空（删真发生·真守护非恒真）"
    # ── 断言 2（该删的删）：MANAGED 裸名全局副本逐一消失 ──
    for n in sec.MANAGED_AGENT_NAMES:
        assert not (glob_agents / f"{n}.md").exists(), (
            f"M3：MANAGED 裸名 {n}.md 应被 S6 清理删除（解遮蔽）")
    # ── 断言 3（不该动的字节逐一不变·真守护核心）──
    for fn in untouched:
        assert (glob_agents / fn).exists(), (
            f"M3 真守护：非 MANAGED 文件 {fn} 绝不能被删（精确名单·非泛删 sky-*）")
        assert (glob_agents / fn).read_bytes() == untouched_bytes[fn], (
            f"M3 真守护：非 MANAGED 文件 {fn} 字节必须逐一不变（不该动的零触碰）")


def test_w21s6_sentinel_source_upgraded_to_real_guard():
    """DP8 锚配套（元断言）：tests/W21-S6/ 哨兵本体已改「真守护」——docstring 含「真守护」
    关键词 + 哨兵真调 S6 清理函数（非只写文件断自己字节的摆设）（独立断言）。"""
    src = W21S6_TEST.read_text(encoding="utf-8")
    # ── 断言 1（DP8 锚）：文件含「真守护」关键词 ──
    assert "真守护" in src, (
        "DP8：W21-S6 哨兵 docstring 须含「真守护」（M3 改造锚·命名契约）")
    # ── 断言 2：哨兵真跑 S6 清理（调 _clean_global_bare_agents·非摆设）──
    sentinel_start = src.find("def test_w21_s6_sentinel")
    assert sentinel_start != -1, (
        "DP8：W21-S6 须有 test_w21_s6_sentinel* 真守护哨兵函数（替代旧摆设哨兵）")
    sentinel_body = src[sentinel_start:]
    next_def = sentinel_body.find("\ndef ", 1)
    if next_def != -1:
        sentinel_body = sentinel_body[:next_def]
    assert "_clean_global_bare_agents" in sentinel_body, (
        "DP8：真守护哨兵必须真跑 S6 清理（_clean_global_bare_agents）·非只写文件断自己字节")


# ═════════════ AC-S2-8：DP9 A1-14 check_pack 普通文件包护 ═════════════

def test_check_pack_plain_file_no_crash(tmp_path):
    """AC-S2-8：验 A1-14——.sky/pack 为普通文件（非目录）时 check_pack 不崩·
    报异常态而非 traceback（独立断言不抛 + 状态可读）。"""
    biz = tmp_path / "biz-proj"
    (biz / ".sky").mkdir(parents=True)
    (biz / ".sky" / "pack").write_text("I am a plain file, not a dir\n", encoding="utf-8")

    result = sec.check_pack(biz)  # 修复前：iterdir() 对普通文件抛 NotADirectoryError 崩

    # ── 断言 1：不抛（上一行没炸即过半）+ 返回标准 _item dict ──
    assert isinstance(result, dict), "A1-14：check_pack 必须返回 dict（不崩不抛）"
    # ── 断言 2：状态可读（异常形态被报出·非静默 ok）──
    assert result.get("status") != "ok", (
        "A1-14：.sky/pack 为普通文件是异常形态·不得报 ok（状态可读暴露）")
    assert result.get("detail"), "A1-14：异常形态必须有可读 detail（非裸 traceback）"


# ═════════════ AC-S2-12：DP13 MANAGED_AGENT_NAMES 补第 11 个 ═════════════

def test_managed_agent_names_includes_planner_reviewer():
    """AC-S2-12：验 MANAGED_AGENT_NAMES 含 qiyi-planner-reviewer（独立断言成员存在 +
    名单无重复·⛔ 总数禁硬编码 11——S4 删 2 个 agent 后名单变 9·硬编码断言必断）。"""
    # ── 断言 1：成员存在（SHA 收敛/全局清理/删遮蔽不再对它全盲）──
    assert "qiyi-planner-reviewer" in sec.MANAGED_AGENT_NAMES, (
        "DP13：MANAGED_AGENT_NAMES 必须含 qiyi-planner-reviewer"
        "（W24 新增 agent 漏管·与 5/28 误删事故同型——名单外 agent 收敛/清理全盲）")
    # ── 断言 2：名单无重复（tuple 拼接不重不漏）──
    assert len(set(sec.MANAGED_AGENT_NAMES)) == len(sec.MANAGED_AGENT_NAMES), (
        "DP13：MANAGED_AGENT_NAMES 不得有重复成员")
    # ── 断言 3：核心 7 AGENT_NAMES 仍全员在内（补员不挤掉既有）──
    for n in sec.AGENT_NAMES:
        assert n in sec.MANAGED_AGENT_NAMES, f"DP13：核心 agent {n} 必须仍在 MANAGED 名单"
