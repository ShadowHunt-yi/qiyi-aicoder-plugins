"""W21-S6 — D-A/D-B/D-C 基线收敛（开发仓侧·6 AC）。

绑 W21 RFC v0.7 §1.2 基线矩阵 + §2 决策 D-A/D-B/D-C + §3.1 决策追溯（并自 W18）
+ UAT W21-S6（6 AC）+ contract design_points L100-115 + test_id L243-258。

S6 范围（开发仓侧·新建函数·独立·不接 run_repair/main 主路径·与 S4/S5 对称）：
  - D-A `converge_agents_to_project`：agent 从仓内 templates/agents/ 同步到项目级
    .claude/agents/（CC 项目级优先·复用 W19 `_converge_file_to_source` SHA-256）。
  - D-A `_clean_global_bare_agents`：清全局 ~/.claude/agents/ 本 skill 管理 agent 裸名
    副本（复用 W20 `_delete_residual_managed_agents` 精确 MANAGED_AGENT_NAMES 名单·
    ⛔ 非泛删别 skill/用户 sky-*）·**受 AC3 fail-closed 双前置约束**：
      ① is_self_repo=True（D-E 识别正确）；② 项目级 .claude/agents/ 已装好（齐 + 内容==源）。
    任一不满足 → 不清（防误删唯一份·5/28 雷核心）。
  - D-B 身份纯全局：清项目级 .sky/user.yaml 身份残留（复用 W11 `_user_yaml_path`）+
    全局 global.yaml 在则不动·缺则装（复用 W11 `_global_yaml_path`）。
  - D-C `converge_common_rules_global`：3 个通用规则 scenario-routing/skill-map/feishu-sync
    收敛全局单点（内容全项目相同·复用 W19 `_converge_file_to_source`）。

⚠️⚠️ 测试隔离铁律（最高优先·S6 清全局 agent·本会话刚因隔离不全把 'SRC\\n' 写进真实
  ~/.claude/agents 截断 7 agent）：
  - 每测试 tmp_path + setenv HOME + setattr sec.Path.home + delenv SKY_AGENTS_TARGET。
  - ⛔ 绝不写真实 ~/.claude/agents/：清全局 agent 的测试尤其危险。
  - 所有用到「源」/「全局」的调用一律显式注入隔离参数（src_agents / global_agents_dir /
    global_target / global_yaml / tpl_src），不依赖默认 _global_* 解析（防绕过 HOME 隔离）。

铁律：
  - 独立断言（W15 D1-F）：禁 `assert a or b`·多判据拆独立 assert。
  - 复用 W11/W19/W20 既有·不重造收敛/删除/诊断逻辑。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    AGENT_NAMES,
    MANAGED_AGENT_NAMES,
    _clean_global_bare_agents,
    _clean_project_user_yaml,
    _ensure_global_yaml_single_point,
    _user_yaml_path,
    converge_agents_to_project,
    converge_common_rules_global,
    is_self_repo,
)


# ---------------------------------------------------------------------------
# fixture helpers
# ---------------------------------------------------------------------------

MARKER_TEXT = (
    "---\n"
    "marker: qiyi-aicoder-env-self-repo\n"
    "managed-by: qiyi-aicoder-env\n"
    "---\n"
    "# DEV-REPO-MARKER（明牌哨兵）\n"
)

# D-C 三个通用规则文件名（contract L113-115·内容全项目相同）
COMMON_RULES = ("scenario-routing.md", "skill-map.md", "feishu-sync.md")


def _make_self_repo(tmp_path: Path) -> Path:
    """造被 is_self_repo 认定为 True 的开发仓根（目录名 + 明牌 + 暗号三判据全真）。"""
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    (repo / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    return repo


def _make_non_self_repo(tmp_path: Path) -> Path:
    """造被 is_self_repo 认定为 False 的项目根（无明牌·目录名非 qiyi-aicoder-env）。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    return biz


def _seed_dev_templates(repo: Path, agent_bodies: dict) -> Path:
    """在开发仓内造 templates/agents/（= 开发位权威源·D-A 同步源）。"""
    src = repo / "templates" / "agents"
    src.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (src / f"{name}.md").write_text(body, encoding="utf-8")
    return src


def _seed_project_agents(repo: Path, agent_bodies: dict) -> Path:
    """造项目级 .claude/agents/（D-A 同步目标 + AC3 前置「项目级装好」检查位）。"""
    pa = repo / ".claude" / "agents"
    pa.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (pa / f"{name}.md").write_text(body, encoding="utf-8")
    return pa


def _seed_global_agents(home: Path, agent_bodies: dict) -> Path:
    """造全局 ~/.claude/agents/ 副本（AC2 清全局裸名目标·⚠️ 隔离 tmp home 下·非真实）。"""
    g = home / ".claude" / "agents"
    g.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (g / f"{name}.md").write_text(body, encoding="utf-8")
    return g


@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """隔离 HOME → tmp_path/home（三重隔离 + delenv·绝不碰真实 ~/.claude/agents/）。

    ⚠️ 本会话刚发生测试写真实 ~/.claude/agents/ 截断 7 agent 事故——三重隔离：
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
# AC1 — D-A 同步项目级：templates/agents → 项目级 .claude/agents
#   独立断言：项目级 agent 齐 + 内容 == 仓内模板源（两条分开断）
# ===========================================================================

def test_w21_s6_da_sync_agents_to_project_level(tmp_path, iso_home):
    """AC1：agent 从仓内 templates/agents/ 最新同步到项目级 .claude/agents/（缺了/旧了就同步）。

    round2（三名单统一 10）：converge 现同步全 10 MANAGED_AGENT_NAMES（含 orchestrator/2 rfc）。
    """
    repo = _make_self_repo(tmp_path)
    # 开发位源：全部 10 agent 写各自独特内容（便于逐个核对内容==源）
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    # 项目级初始：缺 2 个（qiyi-generator/qiyi-evaluator）+ 1 个旧漂移（qiyi-planner）
    proj = repo / ".claude" / "agents"
    proj.mkdir(parents=True)
    (proj / "qiyi-planner.md").write_text("OLD-DRIFT\n", encoding="utf-8")
    for n in MANAGED_AGENT_NAMES:
        if n not in ("qiyi-generator", "qiyi-evaluator", "qiyi-planner"):
            (proj / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")

    result = converge_agents_to_project(repo, src_agents=src)

    # 断言 1（项目级齐）：全 10 受管 agent 在项目级 .claude/agents/ 都存在
    for n in MANAGED_AGENT_NAMES:
        assert (proj / f"{n}.md").is_file()
    # 断言 2（内容==源）：全 10 受管 agent 项目级内容逐字节 == 仓内模板源
    for n in MANAGED_AGENT_NAMES:
        assert (proj / f"{n}.md").read_text(encoding="utf-8") == f"SRC-{n}\n"
    # 断言 3（回执含装入/覆盖的）：缺的 2 个 + 漂移的 1 个进 repaired 回执
    assert str(proj / "qiyi-generator.md") in result["repaired"]
    assert str(proj / "qiyi-evaluator.md") in result["repaired"]
    assert str(proj / "qiyi-planner.md") in result["repaired"]


def test_w21_s6_da_sync_idempotent_no_op_when_equal(tmp_path, iso_home):
    """AC1 加固（幂等）：项目级已 == 源 → 不动手（repaired 空·重复跑字节不变）。"""
    repo = _make_self_repo(tmp_path)
    # round2（三名单统一 10）：源 + 项目级 seed 全 10·幂等覆盖全 10。
    src = _seed_dev_templates(repo, {n: f"SAME-{n}\n" for n in MANAGED_AGENT_NAMES})
    proj = _seed_project_agents(repo, {n: f"SAME-{n}\n" for n in MANAGED_AGENT_NAMES})

    first = converge_agents_to_project(repo, src_agents=src)
    # 断言 1：实际==源 → 无装入/覆盖回执
    assert first["repaired"] == []

    before = {n: (proj / f"{n}.md").read_bytes() for n in MANAGED_AGENT_NAMES}
    converge_agents_to_project(repo, src_agents=src)
    # 断言 2：重复跑全 10 受管 agent 项目级字节级不变（幂等）
    for n in MANAGED_AGENT_NAMES:
        assert (proj / f"{n}.md").read_bytes() == before[n]


def test_w21_s6_da_sync_failsafe_when_source_dir_absent(tmp_path, iso_home):
    """AC1 加固（fail-safe）：源目录整体不存在 → 不装不覆盖（failsafe=True·不拿空源补）。"""
    repo = _make_self_repo(tmp_path)
    absent_src = repo / "templates" / "agents"
    assert not absent_src.exists()  # 前置：源目录真不存在
    # round2（三名单统一 10）：项目级 seed 全 10 好副本·验源缺时全 10 都不被动。
    proj = _seed_project_agents(repo, {n: f"GOOD-{n}\n" for n in MANAGED_AGENT_NAMES})
    before = {n: (proj / f"{n}.md").read_bytes() for n in MANAGED_AGENT_NAMES}

    result = converge_agents_to_project(repo, src_agents=absent_src)

    # 断言 1：源缺 → failsafe 标记 True
    assert result["failsafe"] is True
    # 断言 2：无装入/覆盖回执（不瞎补）
    assert result["repaired"] == []
    # 断言 3（核心保护）：项目级好副本字节级未被改动（全 10）
    for n in MANAGED_AGENT_NAMES:
        assert (proj / f"{n}.md").read_bytes() == before[n]


# ===========================================================================
# AC2 — D-A 清全局裸名：清全局本 skill 管理 agent 裸名副本
#   非泛删·别 skill sky-foo / 用户 sky-myown 保留
# ===========================================================================

def test_w21_s6_da_clean_global_bare_agents(tmp_path, iso_home):
    """AC2：清全局 ~/.claude/agents/ 本 skill 管理 agent 裸名副本（非泛删·保别 skill/用户 sky-*）。"""
    repo = _make_self_repo(tmp_path)
    # round2（三名单统一 10）：源 + 项目级都 seed 全 10（MANAGED），核实 10 才放行清 10。
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    # 项目级装好全 10（== 源·满足 AC3 前置②「核实兜底 ⊇ 删除」，使清理真发生）
    _seed_project_agents(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    # 全局：本 skill 管理 agent 裸名副本（受管 10 名单含 qiyi-orchestrator）+ 两个外来 sky-*
    glob = _seed_global_agents(iso_home, {n: "STALE\n" for n in MANAGED_AGENT_NAMES})
    (glob / "sky-foo.md").write_text("OTHER-SKILL\n", encoding="utf-8")     # 别 skill
    (glob / "sky-myown.md").write_text("USER-OWN\n", encoding="utf-8")      # 用户自建

    result = _clean_global_bare_agents(repo, global_agents_dir=glob, src_agents=src)

    # 断言 1（清门已过）：fail-closed 前置满足 → 真清理（gated=False）
    assert result["gated"] is False
    # 断言 2（受管裸名清掉）：全 10 受管 agent 全局裸名副本被删
    for name in MANAGED_AGENT_NAMES:
        assert not (glob / f"{name}.md").exists()
    # 断言 3（别 skill 保留）：sky-foo.md 未被误删（非泛删 sky-*）
    assert (glob / "sky-foo.md").exists()
    # 断言 4（用户自建保留）：sky-myown.md 未被误删
    assert (glob / "sky-myown.md").exists()


def test_w21_s6_da_clean_global_reuses_managed_names_not_wildcard(tmp_path, iso_home):
    """AC2 加固（复用精确名单·非泛删）：清理回执只含 MANAGED_AGENT_NAMES·不含外来 sky-*。"""
    repo = _make_self_repo(tmp_path)
    # round2（三名单统一 10）：源 + 项目级 seed 全 10·核实 10 才放行清 10。
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    _seed_project_agents(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    glob = _seed_global_agents(iso_home, {n: "STALE\n" for n in MANAGED_AGENT_NAMES})
    (glob / "sky-foo.md").write_text("OTHER\n", encoding="utf-8")

    result = _clean_global_bare_agents(repo, global_agents_dir=glob, src_agents=src)

    cleaned = result["cleaned"]
    # 断言 1（外来不进回执）：sky-foo 路径不在被删清单
    assert str(glob / "sky-foo.md") not in cleaned
    # 断言 2（受管全进回执）：每个受管 agent 路径都在被删清单
    for name in MANAGED_AGENT_NAMES:
        assert str(glob / f"{name}.md") in cleaned


# ===========================================================================
# AC3 — D-A 顺序约束 fail-closed：清全局须 is_self_repo=True + 项目级装好之后
#   独立验：识别错 → 不清 / 项目级没装好 → 不清 / 双条件满足 → 才清
#   （5/28 雷核心·防误删唯一份）
# ===========================================================================

def test_w21_s6_da_failclosed_not_self_repo_no_clean(tmp_path, iso_home):
    """AC3·前置①不满足：is_self_repo=False（识别错/业务项目）→ 不清全局（防误删唯一份）。"""
    biz = _make_non_self_repo(tmp_path)  # 无明牌 → is_self_repo=False
    assert is_self_repo(biz) is False  # 前置确认
    # round2（三名单统一 10）：源 + 项目级都装好全 10（只缺「is_self_repo=True」这一条·前置①短路）
    src = (biz / "templates" / "agents")
    src.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (src / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")
    pa = biz / ".claude" / "agents"
    pa.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (pa / f"{n}.md").write_text(f"SRC-{n}\n", encoding="utf-8")
    # 全局有受管裸名副本（唯一份风险·识别错时绝不能删）
    glob = _seed_global_agents(iso_home, {n: "ONLY-COPY\n" for n in MANAGED_AGENT_NAMES})
    before = {name: (glob / f"{name}.md").read_bytes() for name in MANAGED_AGENT_NAMES}

    result = _clean_global_bare_agents(biz, global_agents_dir=glob, src_agents=src)

    # 断言 1（fail-closed 触发）：gated=True（被前置门拦下不清）
    assert result["gated"] is True
    # 断言 2（清理回执空）：没删任何东西
    assert result["cleaned"] == []
    # 断言 3（唯一份保住·核心保护）：全局每个受管副本字节级未动
    for name in MANAGED_AGENT_NAMES:
        assert (glob / f"{name}.md").read_bytes() == before[name]
    # 断言 4（gate 原因可观测）：原因含 is_self_repo 语义（识别错被拦）
    assert "is_self_repo" in result["gate_reason"]


def test_w21_s6_da_failclosed_project_not_installed_no_clean(tmp_path, iso_home):
    """AC3·前置②不满足：项目级 .claude/agents/ 没装好（缺件）→ 不清全局（防误删唯一份）。"""
    repo = _make_self_repo(tmp_path)  # is_self_repo=True（前置①满足）
    # round2（三名单统一 10）：源 seed 全 10 保名单一致；项目级故意缺件不动（仍 gated）。
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    # 项目级故意没装好：只装 2 个（缺其余 8·前置②不满足）
    pa = repo / ".claude" / "agents"
    pa.mkdir(parents=True)
    (pa / "qiyi-generator.md").write_text("SRC-qiyi-generator\n", encoding="utf-8")
    (pa / "qiyi-planner.md").write_text("SRC-qiyi-planner\n", encoding="utf-8")
    glob = _seed_global_agents(iso_home, {n: "ONLY-COPY\n" for n in MANAGED_AGENT_NAMES})
    before = {name: (glob / f"{name}.md").read_bytes() for name in MANAGED_AGENT_NAMES}

    result = _clean_global_bare_agents(repo, global_agents_dir=glob, src_agents=src)

    # 断言 1（fail-closed 触发）：gated=True（项目级没装好被拦）
    assert result["gated"] is True
    # 断言 2（清理回执空）：没删任何东西
    assert result["cleaned"] == []
    # 断言 3（唯一份保住）：全局每个受管副本字节级未动
    for name in MANAGED_AGENT_NAMES:
        assert (glob / f"{name}.md").read_bytes() == before[name]
    # 断言 4（gate 原因可观测）：原因含「项目级」语义（没装好被拦）
    assert "项目级" in result["gate_reason"]


def test_w21_s6_da_failclosed_project_drifted_no_clean(tmp_path, iso_home):
    """AC3·前置②不满足（漂移变体）：项目级齐但内容 != 源（漂移）→ 不清全局（装好=齐+==源）。"""
    repo = _make_self_repo(tmp_path)  # is_self_repo=True（前置①满足）
    # round2（三名单统一 10）：源 + 项目级 seed 全 10（齐）·一个漂移触发 gated（验「齐但漂移」非缺件）。
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    # 项目级齐（全 10）但一个漂移（qiyi-evaluator 内容 != 源·前置②「内容==源」不满足）
    pa = repo / ".claude" / "agents"
    pa.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        body = "DRIFT\n" if n == "qiyi-evaluator" else f"SRC-{n}\n"
        (pa / f"{n}.md").write_text(body, encoding="utf-8")
    glob = _seed_global_agents(iso_home, {n: "ONLY-COPY\n" for n in MANAGED_AGENT_NAMES})
    before = {name: (glob / f"{name}.md").read_bytes() for name in MANAGED_AGENT_NAMES}

    result = _clean_global_bare_agents(repo, global_agents_dir=glob, src_agents=src)

    # 断言 1（fail-closed 触发）：齐但漂移 → gated=True（不算「装好」）
    assert result["gated"] is True
    # 断言 2（清理回执空）：没删任何东西
    assert result["cleaned"] == []
    # 断言 3（唯一份保住）：全局每个受管副本字节级未动
    for name in MANAGED_AGENT_NAMES:
        assert (glob / f"{name}.md").read_bytes() == before[name]


def test_w21_s6_da_failclosed_both_conditions_met_cleans(tmp_path, iso_home):
    """AC3·双前置满足：is_self_repo=True + 项目级装好（齐+==源）→ 才清全局（正向门开）。"""
    repo = _make_self_repo(tmp_path)  # 前置①满足
    # round2（三名单统一 10）：源 + 项目级 seed 全 10·核实 10 才放行清 10。
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    _seed_project_agents(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})  # 前置②满足（齐+==源·全 10）
    glob = _seed_global_agents(iso_home, {n: "STALE\n" for n in MANAGED_AGENT_NAMES})

    result = _clean_global_bare_agents(repo, global_agents_dir=glob, src_agents=src)

    # 断言 1（门开）：双前置满足 → gated=False
    assert result["gated"] is False
    # 断言 2（真清理发生）：cleaned 非空
    assert result["cleaned"] != []
    # 断言 3（受管裸名清掉）：全局受管副本全被删
    for name in MANAGED_AGENT_NAMES:
        assert not (glob / f"{name}.md").exists()


# ===========================================================================
# AC4 — D-B 身份纯全局：项目级 .sky/user.yaml 身份残留被清（只留全局 global.yaml 一份）
# ===========================================================================

def test_w21_s6_db_identity_pure_global_clean_project_user_yaml(tmp_path, iso_home):
    """AC4：项目级 .sky/user.yaml 身份残留被清（身份只留全局 global.yaml 一份）。"""
    repo = _make_self_repo(tmp_path)
    uy = _user_yaml_path(repo)
    uy.parent.mkdir(parents=True, exist_ok=True)
    uy.write_text("display_name: 残留身份\nfeishu_open_id: ou_xxxxxx\n", encoding="utf-8")
    assert uy.exists()  # 前置：项目级身份残留确实存在

    result = _clean_project_user_yaml(repo)

    # 断言 1（残留被清）：项目级 .sky/user.yaml 不再存在
    assert not uy.exists()
    # 断言 2（回执标明被删）：cleaned 含被删的 user.yaml 路径
    assert str(uy) in result["cleaned"]


def test_w21_s6_db_clean_project_user_yaml_noop_when_absent(tmp_path, iso_home):
    """AC4 加固（幂等）：项目级无 .sky/user.yaml → no-op（cleaned 空·不崩）。"""
    repo = _make_self_repo(tmp_path)
    uy = _user_yaml_path(repo)
    assert not uy.exists()  # 前置：本就无身份残留

    result = _clean_project_user_yaml(repo)

    # 断言 1：无残留可清 → cleaned 空
    assert result["cleaned"] == []
    # 断言 2：仍不存在（不会被意外创建）
    assert not uy.exists()


# ===========================================================================
# AC5 — D-B 全局单点：全局 global.yaml 在则不动、缺则装（身份全局单点）
# ===========================================================================

def test_w21_s6_db_global_yaml_present_or_installed(tmp_path, iso_home):
    """AC5·在则不动（contract test_id 对齐主断言）：全局 global.yaml 已存在 → 不覆盖
    （保用户已填身份·字节不变）。「缺则装」配套断言见 _missing_installs。"""
    gy = iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    gy.parent.mkdir(parents=True, exist_ok=True)
    gy.write_text("display_name: 已有用户\nfeishu_open_id: ou_existing\n", encoding="utf-8")
    before = gy.read_bytes()
    tpl = tmp_path / "global.tmpl.yaml"
    tpl.write_text('display_name: ""\nfeishu_open_id: ""\n', encoding="utf-8")

    result = _ensure_global_yaml_single_point(global_yaml=gy, tpl_src=tpl)

    # 断言 1（在则不动·字节不变）：已有 global.yaml 内容未被覆盖
    assert gy.read_bytes() == before
    # 断言 2（回执标明未装）：installed=False（已在位·幂等）
    assert result["installed"] is False


def test_w21_s6_db_global_yaml_missing_installs(tmp_path, iso_home):
    """AC5·缺则装：全局 global.yaml 不存在 → 装一份（从 tpl 源·内容==tpl）。"""
    gy = iso_home / ".claude" / "qiyi-aicoder-env" / "global.yaml"
    assert not gy.exists()  # 前置：全局身份单点缺失
    tpl = tmp_path / "global.tmpl.yaml"
    tpl_body = 'display_name: ""\nfeishu_open_id: ""\npreferred_channel: feishu_im\n'
    tpl.write_text(tpl_body, encoding="utf-8")

    result = _ensure_global_yaml_single_point(global_yaml=gy, tpl_src=tpl)

    # 断言 1（缺则装·装好了）：global.yaml 现已存在
    assert gy.is_file()
    # 断言 2（内容==tpl 源）：装入内容逐字节 == tpl 源
    assert gy.read_text(encoding="utf-8") == tpl_body
    # 断言 3（回执标明已装）：installed=True
    assert result["installed"] is True


# ===========================================================================
# AC6 — D-C 通用规则收敛：3 个收敛全局单点（内容全项目相同）
# ===========================================================================

def test_w21_s6_dc_common_rules_converge_global_single_point(tmp_path, iso_home):
    """AC6：通用规则 3 个（scenario-routing/skill-map/feishu-sync）收敛全局单点（内容==源）。"""
    # 源：仓内 templates/pack/（隔离 tmp·写 3 个通用规则各自独特内容）
    src_rules = tmp_path / "src_pack"
    src_rules.mkdir()
    for fn in COMMON_RULES:
        (src_rules / fn).write_text(f"RULE-SRC-{fn}\n", encoding="utf-8")
    # 全局单点目标（隔离 tmp home 下）：缺 2 个 + 1 个漂移
    gdir = iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules"
    gdir.mkdir(parents=True)
    (gdir / "scenario-routing.md").write_text("OLD-DRIFT\n", encoding="utf-8")

    result = converge_common_rules_global(global_target=gdir, src_rules=src_rules)

    # 断言 1（3 个齐）：3 个通用规则在全局单点都存在
    for fn in COMMON_RULES:
        assert (gdir / fn).is_file()
    # 断言 2（内容==源）：3 个通用规则全局内容逐字节 == 源
    for fn in COMMON_RULES:
        assert (gdir / fn).read_text(encoding="utf-8") == f"RULE-SRC-{fn}\n"
    # 断言 3（回执含装入/覆盖的）：缺的 2 个 + 漂移的 1 个进 repaired
    assert str(gdir / "skill-map.md") in result["repaired"]
    assert str(gdir / "feishu-sync.md") in result["repaired"]
    assert str(gdir / "scenario-routing.md") in result["repaired"]


def test_w21_s6_dc_common_rules_idempotent_no_op(tmp_path, iso_home):
    """AC6 加固（幂等）：全局单点已 == 源 → 不动手（repaired 空·重复跑字节不变）。"""
    src_rules = tmp_path / "src_pack"
    src_rules.mkdir()
    for fn in COMMON_RULES:
        (src_rules / fn).write_text(f"RULE-{fn}\n", encoding="utf-8")
    gdir = iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules"
    gdir.mkdir(parents=True)
    for fn in COMMON_RULES:
        (gdir / fn).write_text(f"RULE-{fn}\n", encoding="utf-8")

    first = converge_common_rules_global(global_target=gdir, src_rules=src_rules)
    # 断言 1：实际==源 → 无装入/覆盖回执
    assert first["repaired"] == []

    before = {fn: (gdir / fn).read_bytes() for fn in COMMON_RULES}
    converge_common_rules_global(global_target=gdir, src_rules=src_rules)
    # 断言 2：重复跑 3 个全局规则字节级不变（幂等）
    for fn in COMMON_RULES:
        assert (gdir / fn).read_bytes() == before[fn]


def test_w21_s6_dc_common_rules_failsafe_when_source_absent(tmp_path, iso_home):
    """AC6 加固（fail-safe）：源目录整体不存在 → 不装不覆盖（failsafe=True·不拿空源补）。"""
    absent_src = tmp_path / "src_pack"  # 不创建
    assert not absent_src.exists()
    gdir = iso_home / ".claude" / "qiyi-aicoder-env" / "common-rules"
    gdir.mkdir(parents=True)
    for fn in COMMON_RULES:
        (gdir / fn).write_text(f"GOOD-{fn}\n", encoding="utf-8")
    before = {fn: (gdir / fn).read_bytes() for fn in COMMON_RULES}

    result = converge_common_rules_global(global_target=gdir, src_rules=absent_src)

    # 断言 1：源缺 → failsafe=True
    assert result["failsafe"] is True
    # 断言 2：无装入/覆盖回执
    assert result["repaired"] == []
    # 断言 3（核心保护）：全局好副本字节级未被改动
    for fn in COMMON_RULES:
        assert (gdir / fn).read_bytes() == before[fn]


# ===========================================================================
# round2 ADV-1/ADV-2 修复配对测试（TDD 核心·锁三名单统一 MANAGED 10·改实现前必先红）
#   不变量「核实兜底名单 ⊇ 删除名单」：删 MANAGED(10) 必先有全 10 项目级 ==源 兜底。
#   round1 缺口：converge 只建 7 + 核实只 7，却删 10 → 差集 3 个（orchestrator/2 rfc）
#   全局唯一份被删、项目级从没建 = agent 全没（5/28 误删雷的设计版·真自伤）。
# ===========================================================================

def test_w21_s6_da_clean_recoverable_full_managed_set_round2(tmp_path, iso_home):
    """round2-D1（端到端删除可恢复性·正面验证·锁 ADV-1）：先建本地全 10 再删全局全 10，
    每个被删的全局 agent 都有项目级 ==源 兜底（删的都恢复得回来·没一个 agent 凭空消失）。

    改实现前预期红：当前 converge 只建 7（AGENT_NAMES）→ 差集 3 个（qiyi-orchestrator /
    sky-rfc-reviewer / sky-rfc-risk-checker）项目级从没建 → 「项目级存在」断言红。
    """
    repo = _make_self_repo(tmp_path)
    # 源 templates/agents/ 全 10（MANAGED·含 orchestrator + 2 rfc）·各自独特内容便于逐字节核对
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    # 全局全 10 STALE 旧副本（待清的解遮蔽目标·STALE != 源）
    glob = _seed_global_agents(iso_home, {n: "STALE\n" for n in MANAGED_AGENT_NAMES})

    # 第 1 步：建本地（converge 现应同步全 10 到项目级）
    converge_agents_to_project(repo, src_agents=src)
    # 第 2 步：删全局（双前置满足 → 真清理）
    result = _clean_global_bare_agents(repo, global_agents_dir=glob, src_agents=src)

    proj = repo / ".claude" / "agents"
    # 断言 1（门开·独立）：双前置满足 → gated=False（删真发生）
    assert result["gated"] is False
    # 断言 2（全 10 全局裸名清掉·独立逐项）：每个受管 agent 全局副本被删
    for name in MANAGED_AGENT_NAMES:
        assert not (glob / f"{name}.md").exists()
    # 断言 3（删的都有项目级兜底·独立逐项）：每个受管 agent 项目级都存在
    for name in MANAGED_AGENT_NAMES:
        assert (proj / f"{name}.md").is_file()
    # 断言 4（项目级兜底 ==源·独立逐项·SHA-256 字节指纹）：删的都恢复得回==源的版本
    for name in MANAGED_AGENT_NAMES:
        assert sec._sha256_of(proj / f"{name}.md") == sec._sha256_of(src / f"{name}.md")


def test_w21_s6_da_failclosed_project_missing_extra_no_clean_round2(tmp_path, iso_home):
    """round2-D2（反向·保险栓罩全 10·锁 ADV-1）：项目级只装 7（AGENT_NAMES·缺 3 个 extra
    orchestrator/2 rfc）→ 核实「项目级装好」应判 False → gated=True → 全局一个没删。

    改实现前预期红：当前核实只遍历 7（AGENT_NAMES）→ 项目级 7 个装好即放行 → gated=False
    ≠ True 红（且全局会被删·保险栓没罩住 extra 3）。
    """
    repo = _make_self_repo(tmp_path)
    # 源全 10（MANAGED）
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    # 项目级只装 7（AGENT_NAMES）·故意缺 3 个 extra（保险栓应罩全 10·缺 extra 即未装好）
    _seed_project_agents(repo, {n: f"SRC-{n}\n" for n in AGENT_NAMES})
    # 全局全 10（唯一份风险·核实漏 extra 时会被误删）
    glob = _seed_global_agents(iso_home, {n: "ONLY-COPY\n" for n in MANAGED_AGENT_NAMES})
    before = {name: (glob / f"{name}.md").read_bytes() for name in MANAGED_AGENT_NAMES}

    result = _clean_global_bare_agents(repo, global_agents_dir=glob, src_agents=src)

    # 断言 1（fail-closed 触发·独立）：项目级缺 extra → 未装好 → gated=True
    assert result["gated"] is True
    # 断言 2（清理回执空·独立）：没删任何东西
    assert result["cleaned"] == []
    # 断言 3（全 10 唯一份保住·独立逐项字节）：全局每个受管副本字节级未动（一个没删）
    for name in MANAGED_AGENT_NAMES:
        assert (glob / f"{name}.md").read_bytes() == before[name]


# ===========================================================================
# 隔离自证（零污染哨兵·M3/W27-S2 DP8 从摆设升「真守护」）：
#   历史：原哨兵（W21-S6）断真实全局 941 字节（脆测试·W25 审计 P11）→ W26-S2 P11 改
#   fake HOME 隔离·但只「写文件断自己字节」——隔离态摆设：恒真·没真跑 S6 清理·守不住任何东西。
#   M3 真守护（W27-S2 DP8·AC-S2-7）：fake_home 装已知 agent（受管裸名旧份 + 非受管不该动）
#   → **真跑 S6 清理**（_clean_global_bare_agents）→ 断言该删的删 + 不该动的文件字节逐一不变
#   （非恒真——若清理泛删 sky-* / 名单失控·哨兵立刻红·真守护住「精确名单非泛删」契约）。
# ===========================================================================

@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    """W26-S2 P11：fake HOME 隔离 fixture——把 HOME / Path.home() 指向隔离 tmp 目录.

    真守护哨兵据此在隔离态真跑 S6 清理（不碰真实环境·不依赖真实全局字节·跨机器稳定）。
    M3 加固：补 delenv SKY_AGENTS_TARGET（同 iso_home 三重隔离·防环境变量绕过 HOME 隔离）。
    """
    home = tmp_path / "fake_HOME"
    (home / ".claude" / "agents").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    return home


def test_w21_s6_sentinel_real_guard_zero_spillover(tmp_path, fake_home):
    """零污染哨兵·真守护（M3/W27-S2 DP8）：fake_home 装已知 agent → 真跑 S6 清理 →
    断言不该动的文件字节逐一不变（替代旧摆设哨兵——旧版只写文件断自己字节·恒真守不住）。

    真守护三段（独立断言·禁 or）：
      1) 清理真跑：双前置满足 → gated=False + cleaned 非空（删真发生·非摆设）；
      2) 该删的删：受管裸名全局副本逐一消失（解遮蔽真生效）；
      3) 不该动的字节逐一不变：非受管文件（用户自建 sky-* / 别 skill agent）零触碰
         （精确 MANAGED 名单·非泛删 sky-*·5/28 误删雷的守护栓）。
    """
    # 造开发仓 + 源 + 项目级装好（S6 fail-closed 双前置放行条件）
    repo = _make_self_repo(tmp_path)
    src = _seed_dev_templates(repo, {n: f"SRC-{n}\n" for n in MANAGED_AGENT_NAMES})
    converge_agents_to_project(repo, src_agents=src)  # 项目级全 MANAGED 兜底（前置②）

    # fake_home 装已知 agent：受管裸名旧份（该删）+ 非受管（绝不该动·真守护核心标的）
    glob_agents = fake_home / ".claude" / "agents"
    for n in MANAGED_AGENT_NAMES:
        (glob_agents / f"{n}.md").write_text("STALE-GLOBAL\n", encoding="utf-8")
    untouched = {
        "sky-user-own.md": "user's own sky-prefixed agent\n",   # 用户自建 sky-*
        "other-skill-agent.md": "another skill's agent\n",      # 别 skill 的 agent
    }
    for fn, body in untouched.items():
        (glob_agents / fn).write_text(body, encoding="utf-8")
    untouched_bytes = {fn: (glob_agents / fn).read_bytes() for fn in untouched}

    # 真跑 S6 清理（哨兵真调清理函数·非只写文件断自己字节）
    result = _clean_global_bare_agents(repo, global_agents_dir=glob_agents, src_agents=src)

    # 断言 1（清理真跑·非恒真摆设）：gated=False + cleaned 非空
    assert result["gated"] is False, "真守护：双前置满足必须放行真清理（gated=False）"
    assert result["cleaned"] != [], "真守护：清理回执 cleaned 必须非空（删真发生）"
    # 断言 2（该删的删）：受管裸名全局副本逐一消失
    for n in MANAGED_AGENT_NAMES:
        assert not (glob_agents / f"{n}.md").exists(), (
            f"真守护：受管裸名 {n}.md 应被 S6 清理删除（解遮蔽）")
    # 断言 3（不该动的字节逐一不变·真守护核心）：非受管文件零触碰
    for fn in untouched:
        assert (glob_agents / fn).exists(), (
            f"真守护：非受管文件 {fn} 绝不能被删（精确名单·非泛删 sky-*）")
        assert (glob_agents / fn).read_bytes() == untouched_bytes[fn], (
            f"真守护：非受管文件 {fn} 字节必须逐一不变（不该动的零触碰）")
