"""W26-S1 — 来源归一 + pack 改名 + DR12 业务仓 agent + DR13 状态常量改名。

机械绑 dev/W26/contract.yaml design_points W26-S1-DP1~DP11 + acceptance AC-S1-1~5
+ uat/W26-S1.md。权威源：飞书 RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb v0.13（本地镜像
dev/W26/docs/W26-RFC-v0.13.md·§3.7 DR10 pack 改名 / §3.9 DR12 业务仓 agent / §3.10 DR13
状态常量改名）。

⛔ 铁律（W15 D1-F·contract acceptance 头注）：禁 assert X or Y·多判据逐项拆独立 assert。
隔离：tmp_path + monkeypatch HOME·绝不碰真实环境。

⚠️ 本文件含「sixpack 旧名残留」断言（验改名彻底·全文无旧名活引用）——sixpack 字面是
   被验证的「旧名」对象·⛔ 禁批量 sixpack→pack 替换本文件（替换会让旧名断言自指矛盾）。
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
CHECKS_DIR = SKILL_ROOT / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402

# 「旧名」字面（用拼接构造·避免本文件被批量 sixpack→pack 替换误伤断言对象）。
_OLD_PACK_NAME = "six" + "pack"


# ───────────────────────── AC-S1-1：PACK_RETIRED + 业务仓不装副本 + DR1 清存量 ─────────────────────────

def test_pack_retired_no_install_business(tmp_path, monkeypatch):
    """AC-S1-1：PACK_RETIRED 标记存在·业务仓不装 .sky/pack 副本·存量副本 DR1 heal 清并 log 回执。"""
    # 断言 1（独立·PACK_RETIRED 退役标记常量存在）
    assert hasattr(sec, "PACK_RETIRED"), \
        "PACK_RETIRED 退役标记常量须存在（P25 零消费方实证·DR10 改名后新名）"

    # 断言 2（独立·check_pack 在业务项目对 .sky/pack 存量副本判非 ok·读 plugin 正本）
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    biz = tmp_path / "biz_proj"
    biz.mkdir()
    # 业务项目造一个 .sky/pack 存量副本（退役后该副本不该存在·应被 heal 清）
    stale = biz / ".sky" / "pack"
    stale.mkdir(parents=True)
    (stale / "contract.tmpl.yaml").write_text("stale copy", encoding="utf-8")
    rep = sec.check_pack(biz)
    assert rep["item"] == "pack", "check_pack 回执 item 应为 'pack'（DR10 改名·by_item label）"
    assert rep["status"] != "ok", \
        "业务项目存在 .sky/pack 存量副本应非 ok（退役·读 plugin 正本·存量 DR1 清）"

    # 断言 3（独立·DR1 heal 清存量副本·清后不存在）
    rep_repair = sec.repair_pack(biz)
    assert rep_repair["item"] == "pack", "repair_pack 回执 item 应为 'pack'"
    assert not stale.exists(), \
        "DR1：heal 应主动清业务项目 .sky/pack 存量副本（不装副本·读 plugin 正本）"

    # 断言 4（独立·清存量动作有回执·log 可审计·DR1 清前 log 回执）
    cleaned = rep_repair.get("cleaned", []) or rep_repair.get("repaired", [])
    assert any("pack" in str(x) for x in cleaned), \
        "DR1：清存量须有回执（cleaned/repaired 含 .sky/pack 路径·可审计）"


# ───────────────────────── AC-S1-2：check_pack/repair_pack 新名 + 无 sixpack 旧名残留 ─────────────────────────

def test_pack_renamed_no_sixpack_residue():
    """AC-S1-2：check_pack/repair_pack 新名函数存在·templates/pack 路径生效·全文无 sixpack 旧名活引用。"""
    # 断言 1（独立·check_pack 新名函数存在）
    assert hasattr(sec, "check_pack") and callable(sec.check_pack), \
        "check_pack 新名函数须存在（DR10·原 check_<旧名> 改名）"

    # 断言 2（独立·repair_pack 新名函数存在）
    assert hasattr(sec, "repair_pack") and callable(sec.repair_pack), \
        "repair_pack 新名函数须存在（DR10·原 repair_<旧名> 改名）"

    # 断言 3（独立·converge_pack 新名函数存在）
    assert hasattr(sec, "converge_pack") and callable(sec.converge_pack), \
        "converge_pack 新名函数须存在（DR10·原 converge_<旧名> 改名）"

    # 断言 4（独立·PACK_TEMPLATE_DIR 常量生效·物理目录存在）
    assert hasattr(sec, "PACK_TEMPLATE_DIR"), \
        "PACK_TEMPLATE_DIR 常量须存在（DR10·原 <旧名>_TEMPLATE_DIR 改名）"
    pack_dir = SKILL_ROOT / "templates" / "pack"
    assert pack_dir.is_dir(), "templates/pack 物理目录须存在（DR10·git mv templates/<旧名>）"

    # 断言 5（独立·旧名物理目录 templates/sixpack 不再存在）
    assert not (SKILL_ROOT / "templates" / _OLD_PACK_NAME).exists(), \
        "templates/sixpack 旧名目录须已移除（DR10 全文改名·交付态新名）"

    # 断言 6（独立·qiyi_env_check.py 源码无 sixpack 旧名活引用——注释/docstring 历史说明除外）
    src = (CHECKS_DIR / "qiyi_env_check.py").read_text(encoding="utf-8")
    active_old = _active_old_name_lines(src)
    assert active_old == [], \
        f"qiyi_env_check.py 不应有 sixpack 旧名活引用（注释/docstring 除外）·残留行：{active_old[:8]}"


def _active_old_name_lines(src: str) -> list[str]:
    """提取源码中含 sixpack 旧名的**非注释活引用**行（# 注释行、docstring 历史说明豁免）。

    判据（启发式·只查代码标识符级活引用）：
      - 跳过纯注释行（strip 后以 # 开头）；
      - 跳过 docstring 内历史叙述；
      - 跳过行内注释 / 字符串字面量里的旧名（# 之后 / 引号内）。
    返回含活引用的行（用于断言为空·改名彻底）。
    """
    active = []
    in_docstring = False
    docstring_delim = None
    for raw in src.splitlines():
        stripped = raw.strip()
        for delim in ('"""', "'''"):
            cnt = raw.count(delim)
            if cnt:
                if not in_docstring:
                    in_docstring = True
                    docstring_delim = delim
                    if cnt >= 2:
                        in_docstring = False
                        docstring_delim = None
                elif docstring_delim == delim:
                    in_docstring = False
                    docstring_delim = None
        if in_docstring:
            continue
        if stripped.startswith("#"):
            continue
        if _OLD_PACK_NAME not in raw.lower():
            continue
        code_part = raw.split("#", 1)[0]
        if _OLD_PACK_NAME not in code_part.lower():
            continue
        no_str = _strip_string_literals(code_part)
        if _OLD_PACK_NAME in no_str.lower():
            active.append(raw.strip())
    return active


def _strip_string_literals(line: str) -> str:
    """粗略剥离行内字符串字面量（单/双引号成对内容置空），保留代码标识符部分。"""
    out = []
    quote = None
    for ch in line:
        if quote is None:
            if ch in ("'", '"'):
                quote = ch
            else:
                out.append(ch)
        else:
            if ch == quote:
                quote = None
    return "".join(out)


# ───────────────────────── AC-S1-3：STAGE 常量改名 + gate 双认旧名 ─────────────────────────

def test_stage_const_renamed_gate_dual_accept():
    """AC-S1-3：STAGE_USAGE_OLD/STAGE_USAGE_NEW 新名常量存在·STEP1/STEP2 旧 stage 值经双认映射仍识别不断链。"""
    # 断言 1（独立·STAGE_USAGE_OLD 新名常量存在）
    assert hasattr(sec, "STAGE_USAGE_OLD"), \
        "STAGE_USAGE_OLD 新名常量须存在（DR13·原 STAGE_USAGE_STEP1）"

    # 断言 2（独立·STAGE_USAGE_NEW 新名常量存在）
    assert hasattr(sec, "STAGE_USAGE_NEW"), \
        "STAGE_USAGE_NEW 新名常量须存在（DR13·原 STAGE_NATIVE_STEP2）"

    # 断言 3（独立·STAGE_DEV / STAGE_UNCERTAIN 不变·语义已清）
    assert sec.STAGE_DEV == "dev", "STAGE_DEV 语义已清·不变"
    assert hasattr(sec, "STAGE_UNCERTAIN"), "STAGE_UNCERTAIN 不变"

    # 断言 4（独立·STAGE_NAME_ALIASES 兼容双认映射存在）
    assert hasattr(sec, "STAGE_NAME_ALIASES"), \
        "STAGE_NAME_ALIASES 兼容期双认映射须存在（DP8·识别旧 stage 值不断链）"

    # 断言 5（独立·旧 stage 值 usage_step1 经双认映射归一到 STAGE_USAGE_OLD 标准态）
    aliases = sec.STAGE_NAME_ALIASES
    assert aliases.get("usage_step1") == sec.STAGE_USAGE_OLD, \
        "双认：旧 stage 值 'usage_step1' 经 STAGE_NAME_ALIASES 映射到 STAGE_USAGE_OLD（不断链）"

    # 断言 6（独立·旧 stage 值 native_step2 经双认映射归一到 STAGE_USAGE_NEW 标准态）
    assert aliases.get("native_step2") == sec.STAGE_USAGE_NEW, \
        "双认：旧 stage 值 'native_step2' 经 STAGE_NAME_ALIASES 映射到 STAGE_USAGE_NEW（不断链）"

    # 断言 7（独立·STAGE_NAME_ALIASES 字典是双认正本·旧名常量名字符串亦归一·消死 helper）
    #   ⚠️ round2 修（medium·根因 E 自指·W26 治死代码却自造死 helper）：原断言 7 验 normalize_stage
    #     归一函数——但 grep 全仓 normalize_stage **零调用**（gate qiyi-ship-gate.py 无任何 stage 处理）·
    #     注释/DP8 desc 称「gate 经 normalize_stage 识别」不实 = 死 helper。STAGE_NAME_ALIASES 字典
    #     本身就是双认正本（断言 5/6 已验旧 stage 值归一）·normalize_stage 只是 .get(s, s) 的多余包装。
    #     选 B 删 normalize_stage·本断言改验字典直接覆盖旧名常量名字符串归一（normalize_stage 原职责
    #     全由字典承担·无人用的包装不留）。
    assert not hasattr(sec, "normalize_stage"), \
        "normalize_stage 死 helper 须已删除（零调用·gate 无 stage 处理·STAGE_NAME_ALIASES 字典即双认正本）"
    # 旧名常量名字符串（极少数序列化场景按常量名写盘）→ 标准态值·字典直接归一（断言 5/6 验旧 stage 值）
    assert aliases.get("STAGE_USAGE_STEP1") == sec.STAGE_USAGE_OLD, \
        "双认：旧名常量名 'STAGE_USAGE_STEP1' 经 STAGE_NAME_ALIASES 归一到 STAGE_USAGE_OLD（不断链）"
    assert aliases.get("STAGE_NATIVE_STEP2") == sec.STAGE_USAGE_NEW, \
        "双认：旧名常量名 'STAGE_NATIVE_STEP2' 经 STAGE_NAME_ALIASES 归一到 STAGE_USAGE_NEW（不断链）"


# ───────────────────────── AC-S1-4：业务仓 agent 统一 plugin 级精确顺序（DR12）─────────────────────────

def test_business_agent_plugin_level_order(tmp_path, monkeypatch):
    """AC-S1-4：业务仓 agent 统一 plugin 级精确顺序——先查 plugin→检查 agent 生效→先清项目级→再清全局级。

    DR12 目标态（§3.9·第 10 轮评论 1/2 精确顺序）：① 先确认有无 plugin → ② 无则引导安装 →
    ③ 检查 plugin agent 安装且生效 → ④ 先清项目级 → ⑤ 再清全局级。无原生 fail-safe（STAGE_USAGE_OLD）。

    ⚠️ round2 修（HIGH·浅断言根因 B）：断言 4 原用 inspect.getsource 找**注释字符串**「先清项目级」/
       「再清全局级」的文本位置（注释 L2128<L2129 自然过·只验注释文字顺序·没验真实执行顺序）——
       代码真实执行却是「先全局后项目级」与 DR12 相反。本版改 monkeypatch 打桩**记录真实调用先后**：
       清项目级（_delete_residual_managed_agents 作用于 proj_agents）vs 清全局（repair_prompts_hook /
       _cleanup_orphan_agents），断 STAGE_USAGE_NEW 目标态下项目级清理在全局清理之前（真行为验证）。
    """
    # 断言 1（独立·heal_business_project 存在·DR12 目标态载体）
    assert hasattr(sec, "heal_business_project") and callable(sec.heal_business_project), \
        "heal_business_project 须存在（DR12 业务仓 agent 统一 plugin 级目标态）"

    # ── 断言 2（独立·真行为·round3 强化：构造业务仓+plugin 有原生·验 _detect_agent_stage 真返回 STAGE_USAGE_NEW）──
    #   round3 改（DP5 本意·禁源码子串浅断言）：原 `assert "STAGE_USAGE_NEW" in src`（getsource 子串·
    #   只验源码含常量名·没验真分流到该态）。改为**真造场景调用**——业务仓（非 self_repo·tmp 目录无
    #   DEV-REPO-MARKER）+ plugin 原生 agents/ 齐 → _detect_agent_stage 须真返回 STAGE_USAGE_NEW（DR12 目标态）。
    biz_new = tmp_path / "biz_stage_new"
    biz_new.mkdir()
    plugin_native = tmp_path / "plugin_native"
    (plugin_native / "agents").mkdir(parents=True)
    for n in sec.MANAGED_AGENT_NAMES:
        (plugin_native / "agents" / f"{n}.md").write_text("NATIVE", encoding="utf-8")
    assert sec._detect_agent_stage(biz_new, plugin_root=plugin_native) == sec.STAGE_USAGE_NEW, \
        "业务仓 + plugin 有原生 agents/ → _detect_agent_stage 真返回 STAGE_USAGE_NEW（DR12 目标态·真分流非源码子串）"

    # ── 断言 3（独立·真行为·构造业务仓+plugin 无原生·验 _detect_agent_stage 真返回 STAGE_USAGE_OLD fail-safe）──
    biz_old = tmp_path / "biz_stage_old"
    biz_old.mkdir()
    plugin_bare = tmp_path / "plugin_bare"  # 合法 plugin 根目录·但无原生 agents/（Step1 copy 模式）
    plugin_bare.mkdir()
    assert sec._detect_agent_stage(biz_old, plugin_root=plugin_bare) == sec.STAGE_USAGE_OLD, \
        "业务仓 + plugin 无原生 agents/ → _detect_agent_stage 真返回 STAGE_USAGE_OLD fail-safe（DR12 实现前置·真分流）"

    # ── 断言 4（独立·DR12 STAGE_USAGE_NEW 真实执行顺序：清项目级在清全局之前）──
    #   隔离 + 打桩：构造业务项目（非 self_repo）+ plugin 有原生 agents/（→ STAGE_USAGE_NEW 目标态）。
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    biz = tmp_path / "biz_proj"
    biz.mkdir()
    proj_agents = biz / ".claude" / "agents"  # 项目级 agent 目录（清项目级目标）
    glob_agents = home / ".claude" / "agents"  # 全局 agent 目录（清全局目标·注入隔离）
    # plugin 根含原生 agents/sky-*.md → _detect_agent_stage 使用态判 STAGE_USAGE_NEW（DR12 目标态）
    plugin_root = tmp_path / "plugin"
    (plugin_root / "agents").mkdir(parents=True)
    for n in sec.MANAGED_AGENT_NAMES:
        (plugin_root / "agents" / f"{n}.md").write_text("NATIVE", encoding="utf-8")
    # plugin 安装位源（业务源 = plugin 安装位·注入隔离·避免读真实 converge_source_root）
    src_agents = tmp_path / "src_agents"
    src_agents.mkdir()
    for n in sec.MANAGED_AGENT_NAMES:
        (src_agents / f"{n}.md").write_text("SRC", encoding="utf-8")

    calls: list[str] = []
    real_delete = sec._delete_residual_managed_agents

    def _spy_delete(agents_target, plugin_root=None):
        # 按 target 区分「清项目级」（proj_agents）vs「清全局级」（glob_agents）
        if Path(agents_target) == proj_agents:
            calls.append("clean_project")
        else:
            calls.append("clean_global")
        return real_delete(agents_target, plugin_root=plugin_root)

    def _spy_repair_hook(project_root, agents_target=None, templates_root=None, plugin_root=None):
        # repair_prompts_hook 负责全局 agent 装/删残留 = 清全局级动作
        calls.append("global_hook")
        r = {"item": "prompts_hook", "status": "ok", "stage": sec.STAGE_USAGE_NEW,
             "deleted": [], "repaired": []}
        return r

    def _spy_orphan(agents_target):
        calls.append("global_orphan")
        return []

    monkeypatch.setattr(sec, "_delete_residual_managed_agents", _spy_delete)
    monkeypatch.setattr(sec, "repair_prompts_hook", _spy_repair_hook)
    monkeypatch.setattr(sec, "_cleanup_orphan_agents", _spy_orphan)

    # S6/pack/scripts/memory 源 + 全局位全注入隔离（让流水线跑通·不碰真实环境·只观测 agent 顺序）
    pack_src = tmp_path / "pack_src"
    pack_src.mkdir()
    (pack_src / "contract.tmpl.yaml").write_text("PACK", encoding="utf-8")
    scripts_src = tmp_path / "scripts_src"
    scripts_src.mkdir()
    memory_src = tmp_path / "memory_src"
    memory_src.mkdir()
    glob_yaml_tpl = tmp_path / "global.tmpl.yaml"
    glob_yaml_tpl.write_text("identity: {}", encoding="utf-8")
    cmd_block = tmp_path / "claude-md-block.md"
    cmd_block.write_text("<!-- SKY block -->\nbody\n", encoding="utf-8")

    heal_result = sec.heal_business_project(
        biz, src_agents=src_agents, agents_target=glob_agents, plugin_root=plugin_root,
        src_pack=pack_src, src_scripts=scripts_src, src_memory=memory_src,
        scripts_target=tmp_path / "g_scripts", memory_target=tmp_path / "g_memory",
        global_yaml_target=tmp_path / "g_global.yaml", global_yaml_tpl=glob_yaml_tpl,
        common_rules_target=tmp_path / "g_common", src_common_rules=pack_src,
        claude_md_block_src=cmd_block,
    )

    # 断言 4a（独立·清项目级动作真实发生）
    assert "clean_project" in calls, \
        f"DR12 ④：STAGE_USAGE_NEW 目标态须真实清项目级（_delete_residual_managed_agents 作用 proj_agents）·调用序列={calls}"
    # 断言 4b（独立·清全局级动作真实发生）
    has_global = any(c in ("global_hook", "global_orphan", "clean_global") for c in calls)
    assert has_global, \
        f"DR12 ⑤：STAGE_USAGE_NEW 目标态须真实清全局级（repair_prompts_hook / orphan / clean_global）·调用序列={calls}"
    # 断言 4c（独立·真实执行顺序：清项目级在任何清全局级动作之前·DR12 ④<⑤·非注释文字顺序）
    idx_project = calls.index("clean_project")
    first_global = min(
        calls.index(c) for c in ("global_hook", "global_orphan", "clean_global")
        if c in calls
    )
    assert idx_project < first_global, \
        f"DR12 真实执行顺序：清项目级（④·解遮蔽）须在清全局级（⑤）之前·实际调用序列={calls}"

    # ── 断言 5（独立·真行为·round3 强化：跑 heal_business_project 验回执含 _dr12_plugin_guidance 可观测产物）──
    #   round3 改（DP5 本意·禁源码子串浅断言）：原 `assert "_dr12_plugin_guidance" in biz_src`（getsource
    #   子串·只验源码含函数名·没验真调到 / 产物可观测）。改为验上面 heal_result 回执含 plugin_guidance
    #   产物（DR12 ①②③ 引导 plugin 安装 + 检查 agent 生效·真调 _dr12_plugin_guidance 的可观测效果）。
    # plugin_guidance 嵌于 treatment_business 回执（L2228·DR12①②③ agent 类业务可观测产物）
    assert "treatment_business" in heal_result, \
        f"heal_business_project 回执须含 treatment_business（业务项目 agent 处置回执）·实际 keys={list(heal_result.keys())}"
    tb = heal_result["treatment_business"]
    assert "plugin_guidance" in tb, \
        f"treatment_business 须含 plugin_guidance 产物（DR12 ①②③ 引导可观测·真调 _dr12_plugin_guidance）·实际 keys={list(tb.keys())}"
    pg = tb["plugin_guidance"]
    # 断言 5a（独立·产物含 ③ 检查 agent 安装且生效结果·plugin 原生齐 → native_effective True）
    assert pg.get("native_effective") is True, \
        f"plugin 有原生 agents/ → plugin_guidance.native_effective 应 True（DR12 ③ agent 生效·真探测）·实际 {pg}"
    # 断言 5b（独立·产物含 ① 确认有无 plugin·plugin_root 给定有效目录 → plugin_present True）
    assert pg.get("plugin_present") is True, \
        f"plugin_root 给定有效目录 → plugin_guidance.plugin_present 应 True（DR12 ① 确认 plugin）·实际 {pg}"
    # 断言 5c（独立·产物含 ②③ 引导文案·指向 DR12 先清项目级→再清全局级顺序·可观测给用户）
    assert "项目级" in pg.get("guidance", "") and "全局级" in pg.get("guidance", ""), \
        f"plugin_guidance.guidance 须含 DR12 顺序文案（先清项目级→再清全局级·可观测引导）·实际 {pg.get('guidance')}"


# ───────────────────────── AC-S1-5：agent 单一正本收敛 + 清全局残留（P1·DR2 顺序铁律）─────────────────────────

def test_agent_single_source_clean_global(tmp_path, monkeypatch):
    """AC-S1-5：agent 单一正本收敛·S6-1 converge 项目级在 S6-2 清全局之前且同源·清全局有双前置闸。"""
    # 断言 1（独立·converge_agents_to_project 单一正本收敛函数存在）
    assert hasattr(sec, "converge_agents_to_project") and callable(sec.converge_agents_to_project), \
        "converge_agents_to_project 须存在（P1·agent 单一正本收敛到项目级）"

    # 断言 2（独立·heal_self_repo 中 S6-1 converge 在 S6-2 clean 之前·DR2 顺序铁律）
    heal_src = inspect.getsource(sec.heal_self_repo)
    idx_converge = heal_src.find("converge_agents_to_project(")
    idx_clean = heal_src.find("_clean_global_bare_agents(")
    assert idx_converge >= 0, "heal_self_repo 须调 converge_agents_to_project（S6-1 建项目级）"
    assert idx_clean >= 0, "heal_self_repo 须调 _clean_global_bare_agents（S6-2 清全局裸名）"
    assert idx_converge < idx_clean, \
        "DR2 顺序铁律：S6-1 converge_agents_to_project 须在 S6-2 _clean_global_bare_agents 之前"

    # 断言 3（独立·S6-1/S6-2 同源·都用同一 src_agents·核实门与装入门源一致）
    converge_call = heal_src[idx_converge:idx_converge + 120]
    clean_call = heal_src[idx_clean:idx_clean + 200]
    assert "src_agents=src" in converge_call, \
        "S6-1 converge 须传 src_agents=src（同源铁律·与 clean 核实门同源）"
    assert "src_agents=src" in clean_call, \
        "S6-2 clean 须传 src_agents=src（同源铁律·核实门用源==converge 装的源）"

    # ── 断言 4（独立·真行为·round3 强化：前置闸② _project_agents_installed 真生效——开发仓但项目级未装好→gated）──
    #   round3 改（DP5 本意·禁源码子串浅断言）：原断言 4 用 `inspect.getsource` 验 body 含
    #   "is_self_repo"/"_project_agents_installed" 字符串（浅断言·只验源码含名·没验闸真拦）。改为
    #   **真造场景**——开发仓（is_self_repo=True·过前置闸①）但项目级 .claude/agents/ 未装好（缺件·
    #   触前置闸②）→ _clean_global_bare_agents 须 gated=True 不清全局唯一份（前置闸② 真拦截·真行为）。
    home4 = tmp_path / "home4"
    home4.mkdir()
    monkeypatch.setenv("HOME", str(home4))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home4))
    # 构造开发仓（名 qiyi-aicoder-env + DEV-REPO-MARKER.md 明牌·过前置闸① is_self_repo=True）
    selfrepo = tmp_path / "qiyi-aicoder-env"
    selfrepo.mkdir()
    (selfrepo / "DEV-REPO-MARKER.md").write_text(
        "---\n" + sec.MARKER_DEV_REPO_TOKEN + "\n---\nbody\n", encoding="utf-8")
    assert sec.is_self_repo(selfrepo) is True, "构造前提：selfrepo 须 is_self_repo=True（过前置闸①·才能验闸②）"
    # 项目级 .claude/agents/ 不建（未装好·触前置闸② _project_agents_installed=False）
    src_full = tmp_path / "src_full"
    src_full.mkdir()
    for n in sec.MANAGED_AGENT_NAMES:
        (src_full / f"{n}.md").write_text("SRC", encoding="utf-8")
    glob4 = home4 / ".claude" / "agents"
    glob4.mkdir(parents=True)
    (glob4 / "qiyi-generator.md").write_text("GLOBAL ONLY COPY", encoding="utf-8")
    r4 = sec._clean_global_bare_agents(selfrepo, global_agents_dir=glob4, src_agents=src_full)
    # 断言 4a（独立·前置闸② 触发 gated·项目级未装好不清全局·真拦截非源码子串）
    assert r4["gated"] is True, \
        "前置闸②：开发仓但项目级 .claude/agents/ 未装好 → _clean_global_bare_agents gated=True（真拦截·非验源码含名）"
    # 断言 4b（独立·gated 时全局唯一份字节级未动·闸② 真保护）
    assert (glob4 / "qiyi-generator.md").read_text(encoding="utf-8") == "GLOBAL ONLY COPY", \
        "前置闸② gated 时全局唯一份字节级未动（项目级没装好·全局不删·防两头皆无）"
    # 断言 4c（独立·gated 时 cleaned 恒空·一个没删）
    assert r4.get("cleaned", []) == [], "前置闸② gated 时 cleaned 恒空（一个没删·保唯一份）"

    # 断言 5（独立·真实行为·前置闸① is_self_repo：业务项目双前置不满足时不清全局·gated）
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    biz = tmp_path / "biz"
    biz.mkdir()
    glob_agents = home / ".claude" / "agents"
    glob_agents.mkdir(parents=True)
    (glob_agents / "qiyi-generator.md").write_text("GLOBAL ONLY COPY", encoding="utf-8")
    src_dir = tmp_path / "src_agents"
    src_dir.mkdir()
    for n in sec.MANAGED_AGENT_NAMES:
        (src_dir / f"{n}.md").write_text("SRC", encoding="utf-8")
    result = sec._clean_global_bare_agents(biz, global_agents_dir=glob_agents, src_agents=src_dir)
    assert result["gated"] is True, \
        "前置闸①：业务项目（is_self_repo=False）双前置闸不满足应 gated（保护全局唯一份·不误删）"
    assert (glob_agents / "qiyi-generator.md").read_text(encoding="utf-8") == "GLOBAL ONLY COPY", \
        "前置闸① gated 时全局唯一份字节级未动（一个没删）"


# ───────────────────────── round2 修复 3：converge_pack/repair_pack 清存量 fail-soft（DR1 清存量边界）─────────────────────────
# ⚠️ round2 修（medium·违 fail-soft）：converge_pack L2696 + repair_pack L3555 原裸 shutil.rmtree(str(
#    target_dir)) 无 try/except——symlink-to-dir（rmtree 抛 OSError）/ 权限 / TOCTOU → 函数崩溃非
#    fail-soft（违该 W fail-soft 纪律·同文件 autodetect_artifact_root/advance_sprint_status 都 try/except·
#    且同文件 L1121 _remove_pile_path 有 robust rmtree 原语：symlink 分流 unlink 链接不跟随删目标 +
#    onerror/onexc 回调 + partial_failed 可观测）。修：复用 _remove_pile_path robust 原语·清失败不崩溃·
#    回执含失败明细（cleaned_failed）。逐项独立断言·禁 assert X or Y。

def _make_biz_with_stale_pack_symlink(tmp_path, monkeypatch):
    """构造业务项目（非 self_repo），其 .sky/pack 是 symlink-to-dir（裸 rmtree 抛 OSError 触点）。

    返回 (biz, sky_pack_link, real_target)：sky_pack_link 是 symlink·real_target 是其指向的真实目录
    （内含数据·验 fail-soft 不跟随删目标真实数据）。
    """
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    biz = tmp_path / "biz_proj"
    biz.mkdir()
    (biz / ".sky").mkdir()
    real_target = tmp_path / "real_pack_target"
    real_target.mkdir()
    (real_target / "important.yaml").write_text("REAL DATA·绝不跟随删", encoding="utf-8")
    sky_pack_link = biz / ".sky" / "pack"
    sky_pack_link.symlink_to(real_target, target_is_directory=True)
    return biz, sky_pack_link, real_target


def test_repair_pack_failsoft_on_symlink_stale(tmp_path, monkeypatch):
    """repair_pack 清 .sky/pack symlink 存量 fail-soft——不崩溃·不跟随删 symlink 目标真实数据。"""
    biz, sky_pack_link, real_target = _make_biz_with_stale_pack_symlink(tmp_path, monkeypatch)

    # 断言 1（独立·裸 rmtree 会抛 OSError 但 repair_pack 不崩溃·fail-soft 返回回执 dict）
    rep = sec.repair_pack(biz)  # 原裸 rmtree 会 raise OSError「Cannot call rmtree on a symbolic link」
    assert isinstance(rep, dict) and rep.get("item") == "pack", \
        "repair_pack 遇 .sky/pack symlink 须 fail-soft 返回回执 dict（不崩溃·违 fail-soft 纪律治根）"

    # 断言 2（独立·symlink 目标真实数据未被跟随删除·安全兜底）
    assert (real_target / "important.yaml").exists(), \
        "fail-soft：symlink 目标真实数据绝不跟随删（_remove_pile_path symlink 分流只 unlink 链接）"

    # 断言 3（独立·symlink 链接本身被清掉·存量副本退役·链接已 unlink）
    assert not sky_pack_link.is_symlink(), \
        "DR1 清存量：.sky/pack symlink 链接本身应被清（unlink 链接·退役态正确）"


def test_converge_pack_failsoft_on_symlink_stale(tmp_path, monkeypatch):
    """converge_pack 清 .sky/pack symlink 存量 fail-soft——同 repair_pack 口径（消 check/repair 分叉）。"""
    biz, sky_pack_link, real_target = _make_biz_with_stale_pack_symlink(tmp_path, monkeypatch)

    # 断言 1（独立·converge_pack 不崩溃·fail-soft 返回回执 dict）
    rep = sec.converge_pack(biz)
    assert isinstance(rep, dict) and rep.get("item") == "pack", \
        "converge_pack 遇 .sky/pack symlink 须 fail-soft 返回回执 dict（不崩溃）"

    # 断言 2（独立·symlink 目标真实数据未被跟随删除）
    assert (real_target / "important.yaml").exists(), \
        "fail-soft：symlink 目标真实数据绝不跟随删（与 repair_pack 同口径）"

    # 断言 3（独立·symlink 链接本身被清掉）
    assert not sky_pack_link.is_symlink(), \
        "DR1 清存量：.sky/pack symlink 链接本身应被清（unlink 链接）"


def test_repair_pack_failsoft_on_rmtree_oserror(tmp_path, monkeypatch):
    """repair_pack 清存量遇 rmtree OSError（权限/竞态）fail-soft——不崩溃·回执含清失败明细可审计。"""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    biz = tmp_path / "biz_proj"
    biz.mkdir()
    stale = biz / ".sky" / "pack"
    stale.mkdir(parents=True)
    (stale / "contract.tmpl.yaml").write_text("stale", encoding="utf-8")

    # 打桩：让删除原语对该目标真实抛 OSError（模拟权限/竞态·rmtree 顶层失败）。
    #   patch _remove_pile_path 让其填 failed_out 并返回 False（robust 原语的失败语义·不抛到调用方）。
    real_remove = sec._remove_pile_path

    def _failing_remove(path, failed_out=None):
        if Path(path) == stale:
            if failed_out is not None:
                failed_out.append((str(path), "PermissionError: 模拟权限失败（清失败可审计）"))
            return False
        return real_remove(path, failed_out=failed_out)

    monkeypatch.setattr(sec, "_remove_pile_path", _failing_remove)

    # 断言 1（独立·清失败 fail-soft 不崩溃·返回回执 dict）
    rep = sec.repair_pack(biz)
    assert isinstance(rep, dict) and rep.get("item") == "pack", \
        "repair_pack 遇 rmtree OSError 须 fail-soft 不崩溃（返回回执 dict·不 raise 到调用方）"

    # 断言 2（独立·清失败有明细回执可审计·cleaned_failed 非空）
    failed = rep.get("cleaned_failed", [])
    assert failed, \
        "fail-soft：清存量失败须有明细回执（cleaned_failed 非空·log 含失败明细可审计）"

    # 断言 3（独立·清失败明细含失败路径·可定位）
    assert any("pack" in str(x) for x in failed), \
        "清失败明细须含 .sky/pack 路径（可定位哪条没清干净·与磁盘真实状态一致）"
