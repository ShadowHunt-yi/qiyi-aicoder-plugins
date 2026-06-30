"""W27-S3 — 文档批（文档不再教错·全部描述对齐 S5 新名落定后 + S1/S2 修复后 + S4 删除后终态）。

机械绑 dev/W27/contract.yaml（W27-S3-DP1..DP6 + AC-S3-1..5）+ dev/W27/stories.yaml W27-S3
+ dev/W27/uat/W27-S3.md。⛔ 不解读 RFC 散文，只绑 contract/AC 可执行语义。

文档类 TDD（W26-S3 同款先例）：断言文档**含新述 + 不含旧述**（交付态文本断言 + 旧文案 absence）。

范围（代码可验项·人工项不在此）：
  DP1 SKILL.md 8 处对齐（§5.2 DR15 终态 / check_b/d 补 {W} 层 / autodetect per-W /
      agent 数实数 / 「5.」编号 / W23 命名段 / 删「不建模板」矛盾句 / dev/W25 例子改现行）
  DP2 artifact-layout.md rfc-approved.ini 落位项目根（三处 dev/{W}/ 旧落位除·按 S5 新名写·注双认）
  DP3 artifact-layout.md IO 表补 planner-done.ini / planner-review / 批次 diff / retro /
      ship-record 落点 + 历史 W 树改实
  DP4 EVALUATOR_PROMPT 对齐 check_d 动态阈值现实现（approved >= 启用路数·skip 不计分母）
  AC-S3-3 代码注释残留（qiyi_env_check.py:9-10 六件套/七 agent + run_check docstring 5 项 +
      selftest/源内六件套）
  DP5/DP6 rfc.tmpl.md AC 惯例 1 行（真跑用户入口）+ 新机制准入三问 3 行

⛔ 不做（移交项·本测试不覆盖）：项目根 CLAUDE.md 4 处（Orchestrator 人工·DR5）/
   全局 ~/.claude/CLAUDE.md（人工）/ 飞书手册（Deployer D4）/ bump.sh（repo 外）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一断言·逐项独立 assert。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

# tests/W27-S3/ → parent.parent.parent = code-root skills/qiyi-aicoder-env/
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_env_check_module():
    """加载 qiyi_env_check 模块（runtime docstring 直读·复用 W27-S5 同款加载模式）。"""
    mod_name = "w27s3_env_check"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(
        mod_name, SKILL_ROOT / "checks" / "qiyi_env_check.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod

SKILL_MD = SKILL_ROOT / "SKILL.md"
ARTIFACT_LAYOUT = SKILL_ROOT / "templates" / "pack" / "artifact-layout.md"
SHIP_GATE = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"
ENV_CHECK = SKILL_ROOT / "checks" / "qiyi_env_check.py"
SELFTEST = SKILL_ROOT / "selftest.py"
RFC_TMPL = SKILL_ROOT / "templates" / "pack" / "rfc.tmpl.md"


def _agents_actual_count() -> int:
    """templates/agents/ 现存 agent 数（实数权威源·W27-S4 删 2 后 = 9）。"""
    return len(list((SKILL_ROOT / "templates" / "agents").glob("sky-*.md")))


# ═════════════════════════════════════════════════════════════════════════════
# AC-S3-1 — SKILL.md 8 处对齐（逐项独立断言·禁 or）
# ═════════════════════════════════════════════════════════════════════════════

def test_skillmd_eight_alignments():
    """AC-S3-1：SKILL.md 8 处对齐——新述在 + 旧述除（逐项独立断言）。"""
    text = SKILL_MD.read_text(encoding="utf-8")

    # ① §5.2 无 DR15 前旧描述（auto-heal 建顶层 staging/rfc-preview/subagent-share 骨架已退役）
    assert "（staging / rfc-preview / subagent-share）" not in text, \
        "SKILL.md 仍教 auto-heal 建顶层三子目录（DR15 已退役该骨架·W26-S2）"
    assert "DR15" in text, "SKILL.md §5.2 应改述 DR15 终态（dev/ 根 + per-W 按需·顶层骨架退役）"

    # ② check_b/d 路径含 {W} 层（per-W 隔离后真实路径）
    assert "dev/{W}/subagent-share/{story}/generator/evidence/" in text, \
        "check_b 路径应含 {W} 层（per-W 隔离后真实路径）"
    assert "dev/{W}/subagent-share/{story}/reviewer/*.json" in text, \
        "check_d 路径应含 {W} 层"
    assert "`dev/subagent-share/{story}/generator/evidence/`" not in text, \
        "check_b 旧路径（缺 {W} 层）应已除"
    assert "`dev/subagent-share/{story}/reviewer/*.json`" not in text, \
        "check_d 旧路径（缺 {W} 层）应已除"

    # ③ 「默认 dev/」改 autodetect per-W（gate 读 rfc-approved.ini STORY= 自动探测 dev/{W}）
    assert "**`--artifact-root` 默认 `dev/`**" not in text, \
        "「--artifact-root 默认 dev/」旧述应改 autodetect per-W"
    assert "autodetect_artifact_root" in text, \
        "应描述 gate autodetect_artifact_root（读 rfc-approved.ini STORY= 推 dev/{W}）"

    # ④ agent 数 = 实数（templates/agents/ 现存数·W27-S4 删 2 后 9）
    n = _agents_actual_count()
    assert n == 9, f"前置：templates/agents/ 现存应 9 个（W27-S4 删除态）·实际 {n}"
    assert "六个 agent" not in text, "agent 数旧述「六个 agent」应改实数"
    assert "备 7 agent" not in text, "agent 数旧述「备 7 agent」应改实数"
    assert "9 个 agent" in text, "agent 数应为实数 9（templates/agents/ 现存数）"

    # ⑤ 「5.」菜单编号修复（S4 删选项 5 行后菜单编号一致·无「| 5. 」残留）
    assert "| 5. " not in text, "菜单「5.」编号行应已除（W27-S4 删 RFC 评估选项）"

    # ⑥ 补 W23 命名段（文件后缀命名约定·类型末段化·DP1 锚）
    assert "类型末段" in text, "应含 W23 命名段（类型末段化·contract DP1 锚）"

    # ⑦ 删「不建模板」矛盾句（templates/ship-gate/qiyi-ship-gate.py 模板真存在）
    assert "不建模板" not in text, \
        "「门禁 hook 复用既有（不建模板）」与 templates/ship-gate/ 模板存在矛盾·应删改"
    assert "templates/ship-gate/qiyi-ship-gate.py" in text, \
        "应改述真实：门禁 hook 源 = templates/ship-gate/qiyi-ship-gate.py（随 skill 分发）"

    # ⑧ dev/W25 例子改现行
    assert "`dev/W25/`" not in text, "per-W 例子应改现行（非 dev/W25 旧例）"
    assert "`dev/W27/`" in text, "per-W 例子应为现行 dev/W27/"


# ═════════════════════════════════════════════════════════════════════════════
# AC-S3-2 — artifact-layout.md：rfc-approved.ini 项目根落位 + IO 表落点 + 历史树改实
# ═════════════════════════════════════════════════════════════════════════════

def test_artifact_layout_root_rfc_approved_and_io_rows():
    """AC-S3-2：artifact-layout.md——落位项目根（旧 dev/{W}/ 落位除）+ IO 表补落点 + 树改实。"""
    text = ARTIFACT_LAYOUT.read_text(encoding="utf-8")

    # ① rfc-approved.ini 落位 = 项目根（S5 新名·三处旧落位 dev/{W}/ 全除）
    assert "rfc-approved.ini" in text, "应按 S5 新名 rfc-approved.ini 写（DP2 锚）"
    assert "sprint-status.yaml / .rfc-approved" not in text, \
        "目录树旧行（.rfc-approved 落 dev/{W}/ 内）应已除——落位=项目根"
    assert "`dev/{W}/.rfc-approved`" not in text, \
        "IO 表旧落位 dev/{W}/.rfc-approved 应已除——落位=项目根"
    assert "兼容期" in text, "rfc-approved.ini 应注双认（兼容期旧名 .rfc-approved）"

    # ② IO 表补落点（S5 新名·逐项独立断言）
    assert "planner-done.ini" in text, "IO 表应含 planner-done.ini 落点"
    assert "planner-review/" in text, "IO 表应含 planner-review/ 落点（语义层+机制层同目录）"
    assert "planner-check-" in text, "IO 表应含机制层落盘 planner-check-{date}.txt"
    assert "-retro.md" in text, "IO 表应含复盘 retro 落点（dev/{W}/docs/{W}-retro.md）"
    assert "ship-record.md" in text, "IO 表应含 Deployer ship-record.md 落点（DP3 锚）"
    assert "batch" in text, "IO 表应含批次 diff 落点（{W}-batch{n}-skills.diff·W26 实践）"

    # ③ 历史 W 树改实（per-W 例子用现行 W27·历史 per-W W25/W26 留底·≤W24 扁平）
    assert "W27/" in text, "目录树 per-W 例子应含现行 W27/"
    assert "W26/" in text, "目录树应反映已存在的 per-W 历史 W26/（树改实）"
    assert "artifact_root=dev/W25" not in text, "树注释旧例 artifact_root=dev/W25 应改现行"


# ═════════════════════════════════════════════════════════════════════════════
# AC-S3-4 — EVALUATOR_PROMPT 对齐 check_d 动态阈值现实现
# ═════════════════════════════════════════════════════════════════════════════

def test_evaluator_prompt_aligned_dynamic_threshold():
    """AC-S3-4：EVALUATOR_PROMPT 无 check_d「≥ 3」死阈值文案 + 含动态阈值描述（独立断言）。

    对齐 check_d 现实现（:1170 区）：passed = enabled_paths >= 1 且 approved >= enabled_paths
    （启用路数 = 扫到路数 − skipped·skip 路不计分母·全 skip 不放过·W24 D6）。
    注：check_b 的「count ≥ 3」是 evidence 阈值真实现（threshold=3）·非本 AC 对象·不除。
    """
    text = SHIP_GATE.read_text(encoding="utf-8")
    # 截 EVALUATOR_PROMPT 常量体（防匹配到 check_d 实现内注释）
    start = text.index('EVALUATOR_PROMPT = """')
    end = text.index('"""', start + len('EVALUATOR_PROMPT = """'))
    prompt = text[start:end]

    # ① 旧死阈值文案除（check_d 教学段）
    assert "count(approved) ≥ 3" not in prompt, \
        "EVALUATOR_PROMPT 仍教 check_d 死阈值「count(approved) ≥ 3」（W24 D6 已动态化）"
    assert "3 / 3 approved" not in prompt, \
        "EVALUATOR_PROMPT 仍教「通过：3 / 3 approved」死阈值"
    # ② 新动态阈值文案在（与 check_d 实现同语义）
    assert "启用路数" in prompt, "EVALUATOR_PROMPT 应教动态阈值（approved ≥ 启用路数）"
    assert "skip" in prompt, "EVALUATOR_PROMPT 应说明 skip 路不计分母"


# ═════════════════════════════════════════════════════════════════════════════
# AC-S3-3 — 代码注释残留清理（六件套/七 agent + run_check 5 项 + selftest 六件套）
# ═════════════════════════════════════════════════════════════════════════════

def test_source_comment_residue_cleared():
    """AC-S3-3：注释残留清理——逐项独立断言（六件套→pack·七 agent→实数·5 项→6 项）。"""
    env_src = ENV_CHECK.read_text(encoding="utf-8")
    selftest_src = SELFTEST.read_text(encoding="utf-8")

    # ① qiyi_env_check.py 头部（:9-10 区）无「六件套 / 七 agent」活残留——源内全清（pack/实数术语）
    assert "六件套" not in env_src, "qiyi_env_check.py 源内「六件套」术语残留应全清（现名 pack）"
    assert "七 agent" not in env_src, "qiyi_env_check.py 「七 agent」残留应清（agent 全集随 MANAGED）"

    # ② run_check docstring 项数对齐现实现（实 6 项·非「5 项」死数）
    #   triage 改写（check_c 拦源码文本 regex 断言）：直读运行时 __doc__——行为本体
    #   比 regex 搜源文本更真（import 后的 docstring 即用户 help() 所见）。
    doc = _load_env_check_module().run_check.__doc__ or ""
    assert "覆盖 5 项" not in doc, "run_check docstring「覆盖 5 项」死数应改（实 6 项·含 dev_skeleton）"
    assert "覆盖 6 项" in doc, "run_check docstring 应写实 6 项"
    assert "dev_skeleton" in doc, "run_check docstring 项清单应含 dev_skeleton（实际第 5 项）"

    # ③ selftest 源内无「六件套」术语
    assert "六件套" not in selftest_src, "selftest.py 「六件套」术语残留应全清（现名 pack）"


# ═════════════════════════════════════════════════════════════════════════════
# AC-S3-5 — rfc.tmpl.md：AC 惯例 1 行 + 新机制准入三问 3 行
# ═════════════════════════════════════════════════════════════════════════════

def test_rfc_tmpl_ac_convention_and_admission():
    """AC-S3-5：rfc.tmpl.md 含「真跑用户入口验 stdout」AC 惯例 + 准入三问（独立断言两段）。"""
    text = RFC_TMPL.read_text(encoding="utf-8")
    # ① AC 惯例 1 行（DP5 锚「真跑用户入口」·DR4 惯例固化进模板）
    assert "真跑用户入口" in text, "rfc.tmpl.md 应含「能力类 Story 必含真跑用户入口验 stdout AC」惯例行"
    assert "stdout" in text, "AC 惯例行应点明验 stdout（防死代码假绿）"
    # ② 新机制准入三问 3 行（DP6 锚「准入三问」·§1.8 准入律）
    assert "准入三问" in text, "rfc.tmpl.md 应含新机制准入三问（§1.8 准入律）"
    assert "无保障副本不准入" in text, "准入三问应落准入律结论「无保障副本不准入」"
