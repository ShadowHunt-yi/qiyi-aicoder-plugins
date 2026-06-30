"""W21-FINISH-S2 — heal_business_project 串入 §1.5 身份 + 通用规则 + §3 段收敛。

收尾接线 Step 2：把 heal_business_project（业务项目自愈编排·is_self_repo=False 分支）补成
RFC §1.5 画的完整样子——在 agent 删除之后、与 converge_pack 一并的基线收敛区，串入身份单点 +
通用规则 + **§3 段收敛**。**仍是 leaf·不接 run_repair/main 主路径**（顶层接线归 Step3）。
对称 Step1 的 heal_self_repo（但业务项目语义）。

串入内容（位置在 agent 删除之后、与 converge_pack 一并的基线收敛区）:
  1. _ensure_global_yaml_single_point(...) — 全局 global.yaml 身份单点（缺则装·在则不动·D-B）。
  2. converge_common_rules_global(...) — 3 通用规则收敛全局单点（D-C）。
  3. converge_claude_md_section(pr, block_src=...) — **业务项目 CLAUDE.md §3 段收敛**
     （⚠️ 关键差异：业务项目**要收敛** §3·与 heal_self_repo 开发仓豁免**相反**·业务项目
     CLAUDE.md 是 skill 装的·该收敛到 plugin 源·RFC §1.5「项目模板/规则随 plugin 源」）。
  4. _clean_project_user_yaml(pr) — 清项目级 .sky/user.yaml 身份残留（D-B·设计判断=做·
     见 progress.md 诚实标注：D-B 身份纯全局一致·业务项目是 user.yaml 残留主来源）。

返回 dict 扩展键（别撞已有）:
  global_yaml_ensured / common_rules_converged / claude_md_converged / user_yaml_cleaned。
  changed 口径纳入新动作；既有键（treatment/treatment_business/pack/source_missing_*）不破。

铁律:
- ⛔ `assert X or Y` 二选一断言禁用；多判据独立 assert（W15 D1-F）。
- ✅ `assert x in {...}` 集合断言合法。
- ✅ iso_home 隔离（照抄 W21-S5/S6）：monkeypatch HOME + setattr sec.Path.home + delenv
   SKY_AGENTS_TARGET·绝不碰真实 ~/.claude/agents、~/.claude/qiyi-aicoder-env。
- ✅ 跨平台 Path API·HOME 走 _home()·⛔ 别硬编码 /Users/ 或 /home/。
- ✅ 所有用到「源」/「全局」一律显式注入隔离参数（防绕过 HOME 隔离写真实环境）。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，把 checks 目录加入 sys.path 后 import 模块（照抄 W21-S5/S6 范式）
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    MANAGED_AGENT_NAMES,
    heal_business_project,
)

# D-C 三个通用规则文件名（contract L113-115·内容全项目相同）
COMMON_RULES = ("scenario-routing.md", "skill-map.md", "feishu-sync.md")


# ---------------------------------------------------------------------------
# fixture helpers — 受控目录构造（tmp_path·iso_home·绝不碰真实环境）
# ---------------------------------------------------------------------------


@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """隔离 HOME → tmp_path/home（三重隔离·绝不碰真实 ~/.claude）。

    照抄 W21-S5/S6 iso_home：① setenv HOME；② setattr sec.Path.home（双保险·_home() 兜底也走
    tmp）；③ delenv SKY_AGENTS_TARGET（防 _global_agents_dir 走环境变量绕过 HOME 隔离写真实）。
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


def _make_business_project(tmp_path: Path) -> Path:
    """造一个被 is_self_repo 认定为 False 的业务项目根（无明牌 + 目录名非 qiyi-aicoder-env）。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    return biz


def _seed_plugin_install(tmp_path: Path, agent_bodies: dict) -> Path:
    """造 plugin 安装位（业务项目的权威源）：plugin_root/agents/sky-*.md。

    返回 plugin_root（plugin 安装根·其下 agents/ 为原生 agent 目录·_plugin_has_native_agents 看它）。
    """
    plugin_root = tmp_path / "plugin_install"
    native = plugin_root / "agents"
    native.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (native / f"{name}.md").write_text(body, encoding="utf-8")
    return plugin_root


def _seed_global_agents(home: Path, agent_bodies: dict) -> Path:
    """造全局 ~/.claude/agents/ 副本（check 全局扫描位 + 业务项目删旧副本目标·AC3）。"""
    g = home / ".claude" / "agents"
    g.mkdir(parents=True, exist_ok=True)
    for name, body in agent_bodies.items():
        (g / f"{name}.md").write_text(body, encoding="utf-8")
    return g


def _seed_common_rules_src(tmp_path: Path) -> Path:
    """造通用规则源（3 个·各自独特内容·便于逐字节核对收敛 == 源）。"""
    src = tmp_path / "src_common_rules"
    src.mkdir(parents=True, exist_ok=True)
    for fn in COMMON_RULES:
        (src / fn).write_text(f"RULE-SRC-{fn}\n", encoding="utf-8")
    return src


def _global_yaml_tpl(tmp_path: Path) -> Path:
    tpl = tmp_path / "global.tmpl.yaml"
    tpl.write_text('display_name: ""\nfeishu_open_id: ""\n', encoding="utf-8")
    return tpl


def _claude_md_block_src(tmp_path: Path) -> Path:
    """造业务项目 §3 段收敛源（claude-md-block.md·带 sentinel BEGIN..END·收敛精确替换 of）。"""
    block = tmp_path / "claude-md-block.md"
    block.write_text(
        f"{sec._CLAUDE_MD_BLOCK_BEGIN_MARK} · 勿手改 -->\n"
        "# CLAUDE.md 项目级模板段（装入目标项目 CLAUDE.md）\n\n"
        "## 3. 研发流程（canonical·PLUGIN-SOURCE-SECTION-3）\n\n"
        "BMAD → 飞书 RFC → Planner → Generator(TDD) → Evaluator+Reviewer → Deployer → 复盘\n\n"
        f"{sec._CLAUDE_MD_BLOCK_END_MARK}\n",
        encoding="utf-8")
    return block


def _empty_src_dir(tmp_path: Path, name: str) -> Path:
    """造空源目录（占位·本用例不验该类收敛细节·隔离变量·与 Step1 一致）。"""
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def _common_args(tmp_path, iso_home, plugin_root):
    """heal_business_project 通用注入参数（全隔离·身份/通用规则/§3 源全注入 tmp）。

    plugin_root 给定 + 有原生 agents/ → 业务项目 agent 删除路径有兜底（ADV-1 fail-closed 不触发）。
    """
    plugin_agents = plugin_root / "agents"
    return dict(
        src_agents=plugin_agents,
        agents_target=iso_home / ".claude" / "agents",
        plugin_root=plugin_root,
        src_scripts=_empty_src_dir(tmp_path, "tpl_scripts_empty"),
        src_memory=_empty_src_dir(tmp_path, "tpl_memory_empty"),
        scripts_target=iso_home / ".claude" / "scripts",
        memory_target=iso_home / ".claude" / "memory",
        # S6 基线收敛注入（身份 / 通用规则 / §3 源·全隔离 tmp·防写真实）
        global_yaml_target=iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml",
        global_yaml_tpl=_global_yaml_tpl(tmp_path),
        common_rules_target=iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules",
        src_common_rules=_seed_common_rules_src(tmp_path),
        claude_md_block_src=_claude_md_block_src(tmp_path),
    )


# ═════════════════════════════════════════════════════════════════════════════
# 1 — 身份：全局 global.yaml 缺则装（从 tpl 源·D-B 身份单点）
# ═════════════════════════════════════════════════════════════════════════════

def test_s6biz_global_yaml_installed_when_missing(tmp_path, iso_home):
    """D-B 身份单点·缺则装：业务项目跑 heal_business_project → 全局 global.yaml 缺 → 装（从 tpl）。"""
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    gy = args["global_yaml_target"]
    assert not gy.exists()  # 前置：全局身份单点缺失（待装）

    out = heal_business_project(biz, **args)

    # 断言 1（独立·缺则装）：global.yaml 现已存在
    assert gy.is_file()
    # 断言 2（独立·回执标明已装）：global_yaml_ensured.installed=True
    assert out["global_yaml_ensured"]["installed"] is True
    # 断言 3（独立·内容==tpl 源·逐字节）：装入内容 == tpl
    assert gy.read_text(encoding="utf-8") == args["global_yaml_tpl"].read_text(encoding="utf-8")


def test_s6biz_global_yaml_present_not_overwritten(tmp_path, iso_home):
    """D-B 身份单点·在则不动：全局 global.yaml 已存在 → 不覆盖（保用户已填身份·字节不变）。"""
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    gy = args["global_yaml_target"]
    gy.parent.mkdir(parents=True, exist_ok=True)
    gy.write_text("display_name: 已有用户\nfeishu_open_id: ou_existing\n", encoding="utf-8")
    before = gy.read_bytes()

    out = heal_business_project(biz, **args)

    # 断言 1（独立·在则不动·字节不变）：已有 global.yaml 内容未被覆盖
    assert gy.read_bytes() == before
    # 断言 2（独立·回执标明未装）：installed=False（已在位·幂等）
    assert out["global_yaml_ensured"]["installed"] is False


# ═════════════════════════════════════════════════════════════════════════════
# 2 — 通用规则：3 个通用规则收敛全局单点（== 源）
# ═════════════════════════════════════════════════════════════════════════════

def test_s6biz_common_rules_converge_global(tmp_path, iso_home):
    """D-C：3 通用规则（scenario-routing/skill-map/feishu-sync）收敛全局单点（内容==源·缺装+漂移覆盖）。"""
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    gdir = args["common_rules_target"]
    src_rules = args["src_common_rules"]
    # 全局单点：缺 2 个 + 1 个漂移（待收敛·== 源）
    gdir.mkdir(parents=True, exist_ok=True)
    (gdir / "scenario-routing.md").write_text("OLD-DRIFT\n", encoding="utf-8")

    out = heal_business_project(biz, **args)

    # 断言 1（独立·3 个齐）：3 个通用规则在全局单点都存在
    for fn in COMMON_RULES:
        assert (gdir / fn).is_file()
    # 断言 2（独立·内容==源·逐字节）：3 个全局内容 == 源
    for fn in COMMON_RULES:
        assert (gdir / fn).read_text(encoding="utf-8") == (src_rules / fn).read_text(encoding="utf-8")
    # 断言 3（独立·回执含装入/覆盖）：缺的 2 + 漂移的 1 进 common_rules_converged.repaired
    assert str(gdir / "skill-map.md") in out["common_rules_converged"]["repaired"]
    assert str(gdir / "feishu-sync.md") in out["common_rules_converged"]["repaired"]
    assert str(gdir / "scenario-routing.md") in out["common_rules_converged"]["repaired"]


# ═════════════════════════════════════════════════════════════════════════════
# 3 — §3 收敛（关键差异·与 heal_self_repo 豁免相反）：业务项目 CLAUDE.md §3 段**被收敛**到源
# ═════════════════════════════════════════════════════════════════════════════

def test_s6biz_claude_md_section_converged_not_exempt(tmp_path, iso_home):
    """⚠️ 核心差异：业务项目 CLAUDE.md §3 段**被收敛**到源（与 heal_self_repo 开发仓豁免**相反**）。

    造一个带旧 §3 sentinel 块的业务项目 CLAUDE.md（块内是旧漂移内容 + 块外用户内容）→ 跑后：
      ① §3 sentinel 块内被替换为 plugin 源块（块内 == 源·PLUGIN-SOURCE-SECTION-3 标记进入）；
      ② 块外用户自有内容保留（sentinel 精确替换·块前 prefix + 块后 suffix 不丢）；
      ③ 回执标 claude_md_converged.repaired（已收敛·非 exempt）。
    这是业务项目 vs 开发仓的**核心区别**——业务项目 CLAUDE.md 是 skill 装的·该收敛到 plugin 源。
    """
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    # 造业务项目 CLAUDE.md：块外用户内容 + 带 sentinel 的旧 §3 漂移块（待收敛 == 源）
    claude_md = biz / "CLAUDE.md"
    claude_md.write_text(
        "# 业务项目 CLAUDE.md\n\n"
        "## 用户自有章节（块前·绝不该丢）USER-PREFIX-MARKER\n\n"
        f"{sec._CLAUDE_MD_BLOCK_BEGIN_MARK} · 勿手改 -->\n"
        "# CLAUDE.md 项目级模板段（装入目标项目 CLAUDE.md）\n\n"
        "## 3. 旧版漂移 §3（OLD-DRIFT-SECTION-3·该被源替换）\n\n"
        "这是旧版块内容·和 plugin 源不一样\n\n"
        f"{sec._CLAUDE_MD_BLOCK_END_MARK}\n\n"
        "## 用户自有章节（块后·绝不该丢）USER-SUFFIX-MARKER\n",
        encoding="utf-8")

    out = heal_business_project(biz, **args)

    text_after = claude_md.read_text(encoding="utf-8")
    block_src_text = args["claude_md_block_src"].read_text(encoding="utf-8")
    # 断言 1（独立·核心差异·§3 被收敛）：plugin 源块标记进入（块内 == 源·非豁免）
    assert "PLUGIN-SOURCE-SECTION-3" in text_after
    # 断言 2（独立·旧块内容被替换掉）：旧漂移 §3 标记已不在（确实被源替换·非保留旧块）
    assert "OLD-DRIFT-SECTION-3" not in text_after
    # 断言 3（独立·块外 prefix 保留）：sentinel 精确替换·块前用户内容不丢
    assert "USER-PREFIX-MARKER" in text_after
    # 断言 4（独立·块外 suffix 保留）：块后用户内容不丢
    assert "USER-SUFFIX-MARKER" in text_after
    # 断言 5（独立·收敛后 == 源段）：BEGIN..END 之间精确 == 源块（逐字节核源）
    src_body = block_src_text.rstrip("\n")
    bi = text_after.find(sec._CLAUDE_MD_BLOCK_BEGIN_MARK)
    ei = text_after.find(sec._CLAUDE_MD_BLOCK_END_MARK, bi) + len(sec._CLAUDE_MD_BLOCK_END_MARK)
    assert text_after[bi:ei] == src_body
    # 断言 6（独立·回执标 converged·非 exempt）：claude_md_converged.repaired 含被收敛 CLAUDE.md
    assert str(claude_md) in str(out["claude_md_converged"].get("repaired", ""))
    # 断言 7（独立·语义反·非开发仓豁免）：业务项目分支不带 claude_md_exempt 豁免回执
    #   （heal_self_repo 才有 exempt·业务项目是收敛·硬区分两类语义·防误把豁免搬来）
    assert out.get("claude_md_exempt") is None


def test_s6biz_claude_md_section_installed_when_missing(tmp_path, iso_home):
    """§3 缺补：业务项目 CLAUDE.md 无 §3 块（首装态）→ append 源块（缺补·带 sentinel）。"""
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    # 业务项目 CLAUDE.md 只有用户内容·无 §3 块（首次升级·待 append 源块）
    claude_md = biz / "CLAUDE.md"
    claude_md.write_text("# 业务项目 CLAUDE.md\n\n## 用户章节 USER-ONLY-MARKER\n", encoding="utf-8")

    out = heal_business_project(biz, **args)

    text_after = claude_md.read_text(encoding="utf-8")
    # 断言 1（独立·源块被装入）：plugin 源 §3 标记 append 进来
    assert "PLUGIN-SOURCE-SECTION-3" in text_after
    # 断言 2（独立·用户内容保留）：原有用户章节不丢
    assert "USER-ONLY-MARKER" in text_after
    # 断言 3（独立·带 sentinel）：append 的块带 sentinel BEGIN（后续可精确替换）
    assert sec._CLAUDE_MD_BLOCK_BEGIN_MARK in text_after
    # 断言 4（独立·回执标 converged）：claude_md_converged.repaired 含被装入 CLAUDE.md
    assert str(claude_md) in str(out["claude_md_converged"].get("repaired", ""))


# ═════════════════════════════════════════════════════════════════════════════
# 4 — 身份残留（设计判断=做）：业务项目项目级 .sky/user.yaml 残留被清（D-B 身份纯全局）
# ═════════════════════════════════════════════════════════════════════════════

def test_s6biz_project_user_yaml_residual_cleaned(tmp_path, iso_home):
    """D-B 设计判断=做（progress.md 诚实标注）：业务项目项目级 .sky/user.yaml 身份残留被清。

    业务项目恰是 .sky/user.yaml 残留主来源（旧版本 skill 装过项目级身份·已废止 FR54）→ 清之
    （身份纯全局单点·对齐 heal_self_repo 同样清·两类项目身份收敛对称）。
    """
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    # 项目级身份残留（旧版废止的项目级登记·待清·身份只留全局一份）
    uy = sec._user_yaml_path(biz)
    uy.parent.mkdir(parents=True, exist_ok=True)
    uy.write_text("display_name: 残留身份\nfeishu_open_id: ou_xxxxxx\n", encoding="utf-8")

    out = heal_business_project(biz, **args)

    # 断言 1（独立·项目级残留被清）：.sky/user.yaml 不再存在
    assert not uy.exists()
    # 断言 2（独立·回执标明被删·设计判断=做）：user_yaml_cleaned.cleaned 含被删路径
    assert str(uy) in out["user_yaml_cleaned"]["cleaned"]


def test_s6biz_project_user_yaml_noop_when_absent(tmp_path, iso_home):
    """D-B 幂等：业务项目无 .sky/user.yaml 残留 → no-op（cleaned 空·不崩·身份单点已成立）。"""
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    assert not sec._user_yaml_path(biz).exists()  # 前置：无残留

    out = heal_business_project(biz, **args)

    # 断言 1（独立·无残留 no-op）：user_yaml_cleaned.cleaned 为空（无东西可清·幂等）
    assert out["user_yaml_cleaned"]["cleaned"] == []


# ═════════════════════════════════════════════════════════════════════════════
# 5 — 守骨架：既有 agent 删除（项目级+全局级·ADV-1 fail-closed）+ converge_pack +
#   Step0 scripts/memory 收敛 行为不破；新增参数默认 None 零破坏
# ═════════════════════════════════════════════════════════════════════════════

def test_s6biz_preserves_agent_deletion_and_pack(tmp_path, iso_home):
    """守骨架：S6 串入后·既有 agent 删除（项目级+全局级·有 plugin 兜底→正常删）+ converge_pack
    缺装 行为不破（回执键齐全·语义不变）。"""
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    # 项目级 + 全局 sky-* 遮蔽残留（有 plugin 原生兜底·该被删回 plugin 原生）
    proj_agents = biz / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (proj_agents / f"{n}.md").write_text("PROJ-SHADOW\n", encoding="utf-8")
    glob_agents = _seed_global_agents(iso_home, {n: "GLOBAL-OLD\n" for n in MANAGED_AGENT_NAMES})
    # plugin 内 pack 源（W26 退役后业务项目不据此装副本·读 plugin 正本·此处先造存量副本验 DR1 清）
    src_pack = plugin_root / "pack"
    src_pack.mkdir(parents=True)
    (src_pack / "contract.yaml").write_text("schema: v1\n", encoding="utf-8")
    args["src_pack"] = src_pack
    # 造业务项目 .sky/pack 存量副本（退役后应被 DR1 清·不该有副本）
    stale_pack = biz / ".sky" / "pack"
    stale_pack.mkdir(parents=True)
    (stale_pack / "contract.yaml").write_text("stale\n", encoding="utf-8")

    out = heal_business_project(biz, **args)

    # 断言 1（独立·项目级删除不破）：项目级遮蔽残留被删（有兜底·逐项独立 assert）
    for n in MANAGED_AGENT_NAMES:
        assert not (proj_agents / f"{n}.md").exists()
    # 断言 2（独立·全局删除不破）：全局旧副本被删（回 plugin 原生·逐项独立 assert）
    for n in MANAGED_AGENT_NAMES:
        assert not (glob_agents / f"{n}.md").exists()
    # 断言 3（独立·agent 处置未跳过）：有 plugin 兜底·fail-closed 不触发（正常删）
    assert out["treatment_business"]["agent_treatment_skipped"] is False
    # 断言 4（独立·W26-S1 P25/DR1 退役）：业务项目 .sky/pack 存量副本被清（不装·读 plugin 正本）
    assert out["pack"]["status"] == "ok"
    assert not stale_pack.exists()
    # 断言 5（独立·is_self_repo=False 分支成立）：走业务项目自愈分支（非空壳·非开发仓）
    assert out["is_self_repo"] is False
    assert out["not_business"] is False


def test_s6biz_no_backstop_installs_global_and_s6_still_runs(tmp_path, iso_home):
    """守骨架·Sky 方案 D（W21-FINISH-S3 契约修正）：plugin_root=None（无兜底）→ 全局 agent **先装非删**
    + S6 基线收敛仍跑（两者正交）。

    【契约变更·诚实标注（W21-FINISH-S3·Sky 方案 D·飞书 MJZ2w0fdPimEc6knuppcQPQYnAb）】：
      原 ADV-1「无兜底零动作 fail-closed」（agent 一个不删·agent_treatment_skipped=True）与 W19
      「使用态漂移就地收敛」硬冲突（run_repair 业务 plugin_root=None 主路径必须装 agent）。改为
      「先装兜底再清」——无兜底时全局 agent 走四态壳 Step1 copy **装/覆盖**（先装·绝不删全局·
      地雷根除）；agent_treatment_skipped 仅 STAGE_UNCERTAIN（解析失败）才 True·STAGE_USAGE_STEP1
      （plugin_root=None）= False。S6 基线收敛照常跑（正交·不受 agent 影响）。
    """
    biz = _make_business_project(tmp_path)
    # 全局有全 7 核心 agent 真实源副本（基线·四态壳 Step1 == 源 no-op·装而非删）
    glob_agents = _seed_global_agents(
        iso_home, {n: (sec.SKILL_ROOT / "templates" / "agents" / f"{n}.md")
                   .read_text(encoding="utf-8") for n in AGENT_NAMES})
    gy = iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    out = heal_business_project(
        biz,
        # src_agents 不传 → 走默认真实 templates/agents（Step1 copy 源·全局 == 源 no-op）
        agents_target=iso_home / ".claude" / "agents",
        # plugin_root 不传 → None → STAGE_USAGE_STEP1（无兜底·四态壳 Step1 装而非删）
        global_yaml_target=gy,
        global_yaml_tpl=_global_yaml_tpl(tmp_path),
        common_rules_target=iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules",
        src_common_rules=_seed_common_rules_src(tmp_path),
        claude_md_block_src=_claude_md_block_src(tmp_path))

    # 断言 1（独立·先装非删·绝不删全局·地雷根除）：全局 7 核心副本一个都没被删
    for n in AGENT_NAMES:
        assert (glob_agents / f"{n}.md").exists()
    # 断言 2（独立·agent 处置未整体跳过·Sky 方案 D 先装非零动作）：agent_treatment_skipped=False
    #   （STAGE_USAGE_STEP1·plugin_root=None·先装·非 STAGE_UNCERTAIN 解析失败）
    assert out["treatment_business"]["agent_treatment_skipped"] is False
    # 断言 3（独立·S6 仍跑·正交于 agent 处置）：身份单点照样装（global.yaml 缺则装）
    assert out["global_yaml_ensured"]["installed"] is True
    assert gy.is_file()
    # 断言 4（独立·S6 通用规则仍收敛）：3 通用规则收敛回执非空（不被 agent 处置拖累）
    assert out["common_rules_converged"]["repaired"] != []


def test_s6biz_default_params_none_no_break(tmp_path, iso_home):
    """守骨架（零破坏）：S6 新增参数默认 None → 不传时走既有默认·heal_business_project 仍正常返回
    （不抛·向后兼容·结构完整含 S6 新键）。

    生产调用不传 S6 参数（走默认·iso_home 隔离到 tmp 的 ~/.claude + 真实 templates 只读源）·
    验默认路径分支不崩 + S6 回执结构完整。
    """
    biz = _make_business_project(tmp_path)
    # 不传任何 S6 参数（全走默认·iso_home 隔离全局位·真实 templates 作只读源）
    out = heal_business_project(biz)

    # 断言 1（独立·S6 新键齐）：4 个 S6 扩展键都在返回结构里
    assert "global_yaml_ensured" in out
    assert "common_rules_converged" in out
    assert "claude_md_converged" in out
    assert "user_yaml_cleaned" in out
    # 断言 2（独立·既有键不破）：Step0/骨架既有键仍在
    assert "treatment" in out
    assert "treatment_business" in out
    assert "pack" in out
    assert "changed" in out
    assert "source_missing_scripts" in out
    assert "source_missing_memory" in out
    # 断言 3（独立·业务项目分支成立）：默认参数下仍走 is_self_repo=False 分支
    assert out["is_self_repo"] is False


# ═════════════════════════════════════════════════════════════════════════════
# 6 — changed 口径：S6 真动手纳入 changed
# ═════════════════════════════════════════════════════════════════════════════

def test_s6biz_changed_reflects_s6_action(tmp_path, iso_home):
    """changed 口径纳入 S6 真动手：S6 有收敛/清理动作（装 global.yaml / 收敛通用规则 / 收敛 §3 /
    清项目级身份任一非空）→ changed=True。"""
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    args = _common_args(tmp_path, iso_home, plugin_root)
    # 全局 global.yaml 缺（装会动手）+ 通用规则缺（收敛会动手）+ §3 块装入（收敛会动手）
    claude_md = biz / "CLAUDE.md"
    claude_md.write_text("# 业务项目\n\n## 用户章节\n", encoding="utf-8")

    out = heal_business_project(biz, **args)

    # 断言 1（独立·S6 真动手→changed）：changed=True（装 global.yaml + 收敛规则 + 收敛 §3）
    assert out["changed"] is True
    # 断言 2（独立·global.yaml 确有装入）：global_yaml_ensured.installed=True
    assert out["global_yaml_ensured"]["installed"] is True
    # 断言 3（独立·通用规则确有收敛）：common_rules_converged.repaired 非空
    assert out["common_rules_converged"]["repaired"] != []


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
