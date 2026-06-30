"""W21-S5 — 业务项目自愈流程骨架（is_self_repo=False · 源=plugin 安装位）。

绑 W21 RFC v0.7 §1.5（业务项目自愈流程 + 第 3 张图）+ UAT W21-S5 AC1-AC4 + contract
design_points L86-98（heal_business_project / STAGE_NATIVE_STEP2 /
_delete_residual_managed_agents / MANAGED_AGENT_NAMES）+ contract test_id L230-241。

方案 1（Sky 拍板）：建编排骨架·与 S4 heal_self_repo 对称（is_self_repo=False 分支）——
  把 S1（is_self_repo）+ S2（check_four_symptoms 只读诊断）+ S3（repair_four_treatments
  处置）按 is_self_repo=False 串起来，源=plugin 安装位；并做业务项目专属动作：
    - 删项目级 .claude/agents/ sky-* 遮蔽残留（复用 W20·业务项目该走 plugin 原生）；
    - 删全局 ~/.claude/agents/ sky-* 旧副本（复用 W20·让 agent 回 plugin 原生那份）；
    - 缺装项目模板实例 → 装一份补上（复用 converge_pack 使用态分支）。
  ⛔ 不接 run_repair / main 主路径（骨架·主路径切换归 W21 收尾·heal_business_project 独立编排）。
  ⛔ 不做 AC5（脚本/memory/规则漂移→归 S8·需扩 S2 诊断）。

铁律：
  - 独立断言（W15 D1-F）：禁 `assert a or b`·多判据拆独立 assert。
  - tmp_path + monkeypatch HOME 隔离 + monkeypatch Path.home + delenv SKY_AGENTS_TARGET·
    ⛔ 绝不碰真实 ~/.claude/agents/（本会话刚发生写真实全局截断 7 agent 事故）。
  - 复用 W20/S1/S2/S3 既有·不重造收敛/删除/诊断逻辑。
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
    heal_business_project,
)


# ---------------------------------------------------------------------------
# fixture helpers
# ---------------------------------------------------------------------------

import hashlib  # noqa: E402

# 真实 plugin templates/agents 源（ADV-1 修正契约 Step1 copy 覆盖回源的源·隔离注入）
_TEMPLATES_AGENTS_DIR = CHECKS_DIR.parent / "templates" / "agents"


def _real_agent_body(name: str) -> str:
    """读真实 templates/agents/{name}.md 正文（Step1 copy「== 源」基线·收敛后字节对齐）。"""
    return (_TEMPLATES_AGENTS_DIR / f"{name}.md").read_text(encoding="utf-8")


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _make_business_project(tmp_path: Path) -> Path:
    """造一个被 is_self_repo 认定为 False 的业务项目根（无明牌 + 目录名非 qiyi-aicoder-env）。"""
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    return biz


def _seed_plugin_install(tmp_path: Path, agent_bodies: dict) -> Path:
    """造 plugin 安装位（业务项目的权威源）：plugin_root/agents/sky-*.md。

    返回 plugin_root（plugin 安装根·其下 agents/ 为原生 agent 目录）。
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
    g.mkdir(parents=True)
    for name, body in agent_bodies.items():
        (g / f"{name}.md").write_text(body, encoding="utf-8")
    return g


@pytest.fixture
def iso_home(tmp_path, monkeypatch):
    """隔离 HOME → tmp_path/home（全局 agent / installed / cache 全落 tmp·绝不碰真实）。

    ⚠️ 本会话刚发生测试写真实 ~/.claude/agents/ 截断 7 agent 事故——三重隔离 + delenv：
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
# AC1 — 源即 plugin 安装位：is_self_repo=False 时比对基准 = plugin 安装位（非开发位 templates）
# ===========================================================================

def test_w21_s5_business_source_is_plugin_install(tmp_path, iso_home):
    """AC1：业务项目（is_self_repo=False）比对基准 = plugin 安装位（随版本·非开发位 templates）。

    造两处不同内容的「源」：plugin 安装位（PLUGIN）vs 干扰用的开发位 templates（DEVTPL）。
    heal_business_project 注入 plugin 安装位为源·全局副本据 plugin 源判漂移（证基准是 plugin·非 dev）。
    """
    biz = _make_business_project(tmp_path)
    # plugin 安装位源：全部 agent 写 "PLUGIN" 内容（业务项目权威源·随版本）
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in AGENT_NAMES})
    plugin_agents = plugin_root / "agents"
    # 全局副本：一个 agent 内容 == "DEVTPL"（!= plugin 源）→ check 应据 plugin 源判漂移
    _seed_global_agents(iso_home, {n: ("PLUGIN\n" if n != "qiyi-generator" else "DEVTPL\n")
                                   for n in AGENT_NAMES})

    result = heal_business_project(biz, src_agents=plugin_agents, plugin_root=plugin_root)

    # 断言 1：is_self_repo=False 被识别（业务项目自愈分支成立·非开发仓）
    assert result["is_self_repo"] is False
    # 断言 2：编排回执标明「源 = plugin 安装位 agents」（基准是 plugin·AC1 核验非 dev templates）
    assert result["source_root"] == str(plugin_agents)
    # 断言 3：S2 只读诊断据 plugin 源判出 qiyi-generator 漂移（基准确实是 plugin 安装位·
    #   非开发位 templates——若基准错用 dev templates 则全局副本 "DEVTPL"==dev 源会判不漂移）。
    assert "qiyi-generator.md" in result["diagnosis"]["drift"]["global_agents"]
    # 断言 4：源 != 开发位 templates（converge_source_root()/agents 是 dev templates·
    #   业务项目不该用它·source_root 须是注入的 plugin 安装位·硬区分两源）。
    assert result["source_root"] != str(sec.converge_source_root() / "agents")


# ===========================================================================
# AC2 — 删项目级遮蔽残留：业务项目项目级 .claude/agents/ 的 sky-* → 删（该走 plugin 原生）
# ===========================================================================

def test_w21_s5_business_delete_project_level_agent_residual(tmp_path, iso_home):
    """AC2：业务项目项目级 .claude/agents/ 的 sky-* 是遮蔽残留 → 删（复用 W20·业务项目该走 plugin）。

    业务项目不该在项目内放 sky-* agent（该走 plugin 原生）——项目级有就是遮蔽残留，删之。
    复用 W20 _delete_residual_managed_agents（target=项目级目录·plugin_root 给定→有替身才删）。
    """
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in AGENT_NAMES})
    plugin_agents = plugin_root / "agents"
    _seed_global_agents(iso_home, {n: "PLUGIN\n" for n in AGENT_NAMES})

    # 造业务项目**项目级** .claude/agents/ 下的 sky-* 遮蔽残留（业务项目不该有·该走 plugin）
    proj_agents = biz / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in AGENT_NAMES:
        (proj_agents / f"{n}.md").write_text("PROJ-SHADOW\n", encoding="utf-8")
    # 另放别 skill / 用户自建（非 MANAGED 名单·绝不该被泛删·共享命名空间保护）
    (proj_agents / "sky-foo.md").write_text("OTHER-SKILL\n", encoding="utf-8")
    (proj_agents / "sky-myown.md").write_text("USER-OWN\n", encoding="utf-8")

    result = heal_business_project(biz, src_agents=plugin_agents, plugin_root=plugin_root)

    # 断言 1：项目级 7 核心 agent 遮蔽残留全部被删（业务项目该走 plugin 原生·逐项独立 assert）
    for n in AGENT_NAMES:
        assert not (proj_agents / f"{n}.md").exists()
    # 断言 2：别 skill sky-foo 保留（非泛删 sky-*·MANAGED 名单外·共享命名空间保护）
    assert (proj_agents / "sky-foo.md").exists()
    # 断言 3：用户自建 sky-myown 保留（非泛删 sky-*·MANAGED 名单外）
    assert (proj_agents / "sky-myown.md").exists()
    # 断言 4：回执含被删的项目级残留路径（删除路径真运行·非空转·粒度可观测）
    deleted_proj = result["treatment_business"]["project_agents_deleted"]
    deleted_names = {Path(p).stem for p in deleted_proj}
    for n in AGENT_NAMES:
        assert n in deleted_names


# ===========================================================================
# AC3 — 删全局旧副本：业务项目全局 ~/.claude/agents/ 的 sky-* → 删（回 plugin 原生那份）
# ===========================================================================

def test_w21_s5_business_delete_global_agent_old_copy(tmp_path, iso_home):
    """AC3：业务项目全局 ~/.claude/agents/ 的 sky-* 是挡 plugin 的旧副本 → 删（回 plugin 原生）。

    全局副本遮蔽 plugin 原生那份——删之让 agent 回到 plugin 原生（随版本·权威）。
    复用 W20 _delete_residual_managed_agents（target=全局目录·plugin_root 给定→有替身才删）。
    """
    biz = _make_business_project(tmp_path)
    # 全迁移 plugin（全 MANAGED 名单都有原生副本→全局旧副本都有替身·删后回 plugin 原生）
    plugin_root = _seed_plugin_install(
        tmp_path, {n: "PLUGIN\n" for n in MANAGED_AGENT_NAMES})
    plugin_agents = plugin_root / "agents"
    # 全局有 MANAGED 名单旧副本（挡 plugin 原生·内容随便·删之解遮蔽）
    glob_agents = _seed_global_agents(
        iso_home, {n: "GLOBAL-OLD\n" for n in MANAGED_AGENT_NAMES})
    # 另放别 skill / 用户自建（绝不该被泛删）
    (glob_agents / "sky-foo.md").write_text("OTHER-SKILL\n", encoding="utf-8")

    result = heal_business_project(biz, src_agents=plugin_agents, plugin_root=plugin_root)

    # 断言 1：全局 MANAGED 名单旧副本全部被删（回 plugin 原生·逐项独立 assert）
    for n in MANAGED_AGENT_NAMES:
        assert not (glob_agents / f"{n}.md").exists()
    # 断言 2：别 skill sky-foo 保留（非泛删 sky-*·共享命名空间保护）
    assert (glob_agents / "sky-foo.md").exists()
    # 断言 3：回执含被删的全局旧副本路径（删除真运行·非空转·粒度可观测）
    deleted_glob = result["treatment_business"]["global_agents_deleted"]
    deleted_names = {Path(p).stem for p in deleted_glob}
    for n in MANAGED_AGENT_NAMES:
        assert n in deleted_names
    # 断言 4：sky-foo 不在删除回执（非泛删·MANAGED 名单外不动）
    assert "sky-foo" not in deleted_names


# ===========================================================================
# AC4 — 缺装则装：业务项目缺装项目模板实例 → 装一份补上（复用 converge_pack 使用态分支）
# ===========================================================================

def test_w21_s5_business_install_missing_project_template(tmp_path, iso_home):
    """AC4 → W26-S1 P25/DR1 退役：业务项目**不装** .sky/pack/ 副本（读 plugin 正本）+ 清存量。

    ⚠️ W26-S1 P25/DR1 退役适配（RFC §3.7）：原 AC4 验证「业务项目缺装项目模板实例 → converge_pack
    装一份到 .sky/pack/」（装副本契约）·该契约已退役（.sky/pack 副本零消费方·读 plugin 正本）。
    退役后 heal_business_project = 不装副本 + DR1 清 .sky/pack 存量·本测试改验退役语义。
    """
    biz = _make_business_project(tmp_path)
    plugin_root = _seed_plugin_install(tmp_path, {n: "PLUGIN\n" for n in AGENT_NAMES})
    plugin_agents = plugin_root / "agents"
    _seed_global_agents(iso_home, {n: "PLUGIN\n" for n in AGENT_NAMES})

    # 造 plugin 内 pack 模板源（退役后业务项目不据此装副本·只守源·读 plugin 正本）
    src_pack = plugin_root / "pack"
    src_pack.mkdir(parents=True)
    (src_pack / "contract.yaml").write_text("schema: v1\n", encoding="utf-8")
    (src_pack / "flags.yaml").write_text("flags: []\n", encoding="utf-8")

    # 前置：业务项目造一个 .sky/pack 存量副本（退役后应被 DR1 清·不该有副本）
    target_pack = biz / ".sky" / "pack"
    target_pack.mkdir(parents=True)
    (target_pack / "contract.yaml").write_text("stale\n", encoding="utf-8")

    result = heal_business_project(
        biz, src_agents=plugin_agents, plugin_root=plugin_root, src_pack=src_pack)

    # 断言 1：DR1 清存量——业务项目 .sky/pack/ 存量副本被清（退役·不装·读 plugin 正本）
    assert not target_pack.exists()
    # 断言 2：pack 回执 status==ok（退役正确态·清存量后无副本=ok）
    assert result["pack"]["status"] == "ok"
    # 断言 3：pack 回执 cleaned 含被清的存量副本（DR1 清前 log 回执·可审计）
    cleaned_names = {Path(p).name for p in result["pack"].get("cleaned", [])}
    assert "contract.yaml" in cleaned_names


# ===========================================================================
# ADV-1（W21-FINISH-S3 契约修正·Sky 方案 D「先装兜底 → 装成功后清冗余」）—
#   无 plugin 原生兜底时：agent **先装全局**（四态壳 Step1 copy·全局是 live 副本·绝不删）+
#   **清项目级遮蔽**（业务项目不该有项目级 sky-*·全局已是 live 副本·清项目级安全）。
#
# 【契约变更说明·诚实标注（W21-FINISH-S3·非盲改凑绿）】：
#   原 ADV-1 契约 = 无兜底「零动作 fail-closed」（一个 agent 都不删·也不收敛）。
#   Sky 方案 D 裁决（2026-06-05·飞书 MJZ2w0fdPimEc6knuppcQPQYnAb 主路径接线收尾）：
#     ADV-1「不敢删」过度保守——与 W19「使用态漂移就地收敛(装/覆盖)」契约硬冲突（run_repair
#     业务 plugin_root=None 主路径必须装 agent）。改为「**先装兜底再清**」更治根：
#       - 全局 agent：四态壳 Step1 copy **装/覆盖**（先装·全局是 live 副本·**绝不删全局**·
#         原 ADV-1「删光全局无兜底」的地雷由「Step1 装而非删」根除·非靠零动作回避）；
#       - 项目级 sky-*：**清遮蔽**（业务项目不该有·全局/plugin 才是 live·清项目级不伤 live）。
#   核心地雷（删光全局 → dispatch 死）仍被根除：Step1 永不删全局·只装/覆盖。
# ===========================================================================

def test_w21_s5_adv1_no_backstop_plugin_root_none_installs_global_cleans_project(tmp_path, iso_home):
    """ADV-1 修正（Sky 方案 D）：plugin_root=None（无原生兜底）→ 全局**先装**（不删）+ 项目级**清遮蔽**。

    业务项目装了一堆全局 + 项目级 sky-* 副本·plugin_root 未传（None·plugin 未检测/Step1 态）。
    Sky 方案 D：四态壳 Step1 copy 装/覆盖全局（先装·全局 live·绝不删）+ 清项目级遮蔽。
    地雷根除（非零动作）：全局靠 Step1「装而非删」永不删光·dispatch 不死。
    mutation：把全局 agent 处置改成删除（回退 ADV-1 删全局）→ 本测试断言 1 红（全局被删光）。
    """
    biz = _make_business_project(tmp_path)
    # 全局有全 7 核心 agent 真实源副本（基线·四态壳 Step1 已 == 源 no-op·装而非删）
    glob_agents = _seed_global_agents(
        iso_home, {n: _real_agent_body(n) for n in AGENT_NAMES})
    # 篡改一个全局 agent（漂移）→ Step1 应覆盖回源（先装/收敛·非删）
    (glob_agents / "qiyi-generator.md").write_text(
        _real_agent_body("qiyi-generator") + "\nADV1 STALE\n", encoding="utf-8")
    # 项目级遮蔽残留（业务项目不该有·应清）
    proj_agents = biz / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (proj_agents / f"{n}.md").write_text("PROJ-SHADOW\n", encoding="utf-8")
    # 别 skill 项目级 agent（非 MANAGED·绝不该被清）
    (proj_agents / "sky-foo.md").write_text("OTHER\n", encoding="utf-8")

    # plugin_root=None（无原生兜底·Step1 态）→ heal_business_project 不传 plugin_root
    # 注入真实 templates/agents 为源（Step1 copy 覆盖回源的源·隔离）
    result = heal_business_project(
        biz, src_agents=_TEMPLATES_AGENTS_DIR, plugin_root=None)

    # 断言 1：全局 7 核心 agent **全部仍在位**（先装非删·绝不删全局·地雷根除·逐项独立 assert）
    for n in AGENT_NAMES:
        assert (glob_agents / f"{n}.md").exists()
    # 断言 2：全局漂移 agent 收敛回源（先装/就地收敛·W19 语义·非删）
    assert _sha(glob_agents / "qiyi-generator.md") == _sha(_TEMPLATES_AGENTS_DIR / "qiyi-generator.md")
    # 断言 3：项目级 MANAGED 遮蔽残留**被清**（清项目级遮蔽·全局 live·清项目级安全·逐项独立 assert）
    for n in MANAGED_AGENT_NAMES:
        assert not (proj_agents / f"{n}.md").exists()
    # 断言 4：别 skill sky-foo 项目级保留（非泛删·MANAGED 名单外·共享命名空间保护）
    assert (proj_agents / "sky-foo.md").exists()
    # 断言 5：全局删除回执为空（全局靠 Step1 装而非删·零全局删除·地雷根除）
    assert result["treatment_business"]["global_agents_deleted"] == []


def test_w21_s5_adv1_no_backstop_plugin_no_native_installs_global_cleans_project(tmp_path, iso_home):
    """ADV-1 修正（Sky 方案 D）：plugin_root 给定但无原生 agents/（Step1 态·无兜底）→ 同「先装 + 清项目级」。

    plugin_root 传了但无 agents/sky-*.md（Step1 copy 态·无原生兜底）→ 四态壳 STAGE_USAGE_STEP1 →
    Step1 copy 装/覆盖全局（先装·绝不删全局）+ 清项目级遮蔽。
    mutation：把无原生时全局处置改删除 → 断言 1 红（全局被删光）。
    """
    biz = _make_business_project(tmp_path)
    # plugin 根存在但**无 agents/ 原生**（Step1 copy 态·无兜底）
    plugin_root = tmp_path / "plugin_no_native"
    plugin_root.mkdir()
    glob_agents = _seed_global_agents(
        iso_home, {n: _real_agent_body(n) for n in AGENT_NAMES})
    proj_agents = biz / ".claude" / "agents"
    proj_agents.mkdir(parents=True)
    for n in MANAGED_AGENT_NAMES:
        (proj_agents / f"{n}.md").write_text("PROJ-SHADOW\n", encoding="utf-8")

    result = heal_business_project(
        biz, src_agents=_TEMPLATES_AGENTS_DIR, plugin_root=plugin_root)

    # 断言 1：全局 7 核心 agent 全部仍在位（先装非删·绝不删全局·逐项独立 assert）
    for n in AGENT_NAMES:
        assert (glob_agents / f"{n}.md").exists()
    # 断言 2：项目级 MANAGED 遮蔽残留被清（清项目级遮蔽·逐项独立 assert）
    for n in MANAGED_AGENT_NAMES:
        assert not (proj_agents / f"{n}.md").exists()
    # 断言 3：全局删除回执为空（Step1 装而非删·零全局删除）
    assert result["treatment_business"]["global_agents_deleted"] == []


# ===========================================================================
# ADV-2（round2·MED·同根·护栏零覆盖）— 部分迁移护栏 + fail-closed 联合守
#
# reviewer ADV-2：W20 簇D 半迁移护栏（逐 agent 配对·有替身才删）在 heal_business_project
#   路径零测试覆盖。补部分迁移测试守护栏真生效 + 验 ADV-1 fail-closed 三态。
# ===========================================================================

def test_w21_s5_adv2_partial_migration_only_shadowed_deleted(tmp_path, iso_home):
    """ADV-2（MED）：部分迁移 plugin（只 3 原生）→ 有替身的全局残留被删·无替身的保留（簇D 护栏真生效）。

    plugin/agents/ 只迁 3 个原生 sky-*（半迁移态）→ heal_business_project(plugin_root=该plugin)。
    护栏（_delete_residual_managed_agents 逐 agent 配对·有替身才删）应：
      - 3 个有 plugin 原生替身的全局残留 → 删（删后 plugin 级版本仍生效·安全解遮蔽）；
      - 7 个无替身的全局残留 → 保留（无替身保留防消失·删了 agent 全没）。
    mutation：删护栏（无条件全删）→ 本测试红（无替身的 7 个被误删）。
    """
    biz = _make_business_project(tmp_path)
    # 半迁移 plugin：只 3 个 MANAGED 名单有原生副本（有替身集合）
    migrated = list(MANAGED_AGENT_NAMES)[:3]
    not_migrated = list(MANAGED_AGENT_NAMES)[3:]
    plugin_root = _seed_plugin_install(
        tmp_path, {n: "PLUGIN\n" for n in migrated})
    plugin_agents = plugin_root / "agents"
    # 全局有全 10 MANAGED 名单旧副本
    glob_agents = _seed_global_agents(
        iso_home, {n: "GLOBAL-OLD\n" for n in MANAGED_AGENT_NAMES})

    result = heal_business_project(
        biz, src_agents=plugin_agents, plugin_root=plugin_root)

    # 断言 1：3 个有 plugin 替身的全局残留被删（删后回 plugin 原生·安全解遮蔽·逐项独立 assert）
    for n in migrated:
        assert not (glob_agents / f"{n}.md").exists()
    # 断言 2：7 个无 plugin 替身的全局残留保留（无替身防消失·簇D 护栏核心·逐项独立 assert）
    for n in not_migrated:
        assert (glob_agents / f"{n}.md").exists()
    # 断言 3：删除回执只含 3 个有替身的（粒度可观测·护栏精确）
    deleted_names = {Path(p).stem for p in result["treatment_business"]["global_agents_deleted"]}
    assert deleted_names == set(migrated)
    # 断言 4：plugin 有原生 → agent 处置未被跳过（有兜底·fail-closed 不触发·正常走护栏删）
    assert result["treatment_business"]["agent_treatment_skipped"] is False


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
