"""W20-S4 — 文档/提示词同步（SKILL.md §4 安装说明 + claude-md-block.md agent 边界段 → plugin 级）。

机械绑 dev/contract.yaml W20-S4 段（design_points W20-S4-D1/D2 + acceptance AC1/AC2）
+ dev/uat/W20-S4.md test_id。⛔ 不解读 RFC 散文，只绑 contract/AC 的可执行语义。

RFC v0.13《使用态漂移收敛》Step 2（S2 故障驱动治根 · qiyi-aicoder-env 自身开发）。
  权威源：飞书 https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh。
  §5 影响面（SKILL.md §4 agent 安装说明 + templates/claude-md-block.md 「## agent 边界」段）
  + 决策 #8（项目级 .claude/agents → plugin 级原生 · P2）。

被测对象（W20-S4 = 文档/提示词语义改写，无生产代码改动 · 方案 d）：
  - SKILL.md §4 段（`## 4. 备齐的...agent`）：现状「装 templates/agents/ 下 sky-*.md 到全局
    ~/.claude/agents/」（copy 模式语义）→ 改写为 plugin 级原生（CC 虚拟跟随版本加载·使用态副本应为空·
    残留→自愈删除解遮蔽）。
  - templates/claude-md-block.md 「## agent 边界」段：现状「6 agent 全自建 .claude/agents/sky-*.md」
    （项目级 copy 语义）→ 改写为 plugin 级原生（项目级/全局级 → plugin 级·决策 #8）。

方案 d（CLAUDE.md §6 D3 改 agent/文档纪律）：提示词/文档语义类，正确性靠 grep 锚 + pytest 静态
  检查兜底（非运行实例·与 W19-S3 同纪律）。本文件 = 读两 md 文件断言改写后正向语义 substring
  命中 + 旧 copy 语义已调整。

AC ↔ test_id 映射（contract.yaml acceptance W20-S4 · uat/W20-S4.md）：
  - AC1 test_w20_s4_skillmd_agent_install_is_plugin_native        —— SKILL.md §4 改写为 plugin 级原生
  - AC2 test_w20_s4_claude_md_block_agent_boundary_is_plugin_level —— claude-md-block.md 边界段改写为 plugin 级

⛔ 铁律（W15 D1-F · 门禁 check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据一律拆独立 `assert X` + `assert Y` 全断言（uat AC1/AC2 各 3 条独立断言）。

⚠️ 负向断言（「旧 copy 语义已调整」）的脆弱性规避（忠实 uat「验收方式补充」原文）：
  uat 明文「负向旧语义不强求字面消失·以正向 plugin 级语义命中 + 不再纯 copy 描述为准」。
  故负向锚定的是**完整的旧 copy 描述句**（纯 copy 即生效语义），非单个词的消失：
    - AC1 条 3：旧整句「装 `templates/agents/` 下 7 个 sky-*.md 到全局 `~/.claude/agents/`」
      （纯 copy 到全局即生效）不再原样出现 —— 改写后该句转 plugin 级语义。
    - AC2 条 3：旧整句「6 agent 全自建 `.claude/agents/sky-*.md`」（项目级 copy）不再原样出现。
  这样负向既能真红（现状两句原样在）、改写后真绿（句被替换为 plugin 级），又不脆弱
  （锚完整旧描述句·非单个词）。

约束串：stdlib-only（仅 pathlib·读文件断言 substring·无第三方依赖）/ 不污染 host（只读真仓两 md）/
  跨设备 LF+UTF-8 无 BOM。
"""
from __future__ import annotations

from pathlib import Path

# tests/W20-S4/ → parent.parent.parent = SKILL_ROOT（= code-root skills/qiyi-aicoder-env/·同 W20-S1/S3 惯例）
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
SKILLMD = SKILL_ROOT / "SKILL.md"                                   # AC1 载体（§4 agent 安装说明）
CLAUDE_MD_BLOCK = SKILL_ROOT / "templates" / "claude-md-block.md"   # AC2 载体（「## agent 边界」段）


def _read(path: Path) -> str:
    """读 md 文件全文（UTF-8）。"""
    return path.read_text(encoding="utf-8")


def _extract_section(text: str, heading_prefix: str) -> str:
    """按 markdown `## ` 标题切片：取以 heading_prefix 开头的那个 `## ` 段（到下一个 `## ` 之前）。

    用于把负向/段内断言精确作用于目标段（不被文件其他段干扰）。
    heading_prefix 形如「## 4.」或「## agent 边界」——匹配 strip 后以该前缀开头的 `## ` 行。
    """
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.strip().startswith(heading_prefix):
            start = i
            break
    assert start is not None, f"段标题未找到（载体确认前置失败）: {heading_prefix!r}"
    # 从 start+1 找下一个任意 `## ` 标题作为段终点（不含该终点行）
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].lstrip().startswith("## "):
            end = j
            break
    return "\n".join(lines[start:end])


# ════════════════════════════════════════════════════════════════════════
# AC1 — SKILL.md §4 agent 安装说明改写为 plugin 级原生
#   uat/W20-S4.md AC1 三条独立断言（⛔ 禁 assert A or B）。
# ════════════════════════════════════════════════════════════════════════


def test_w20_s4_skillmd_agent_install_is_plugin_native():
    """AC1：SKILL.md §4 agent 安装说明改写为 plugin 级原生（§5/#8）。

    uat AC1 三条独立断言：
      1. "plugin 级" in §4 段（改写后正向语义命中·plugin 级原生）
      2. §4 段说明 plugin 原生 agents/（CC 虚拟跟随版本加载·使用态副本应为空·残留→自愈删除解遮蔽）语义命中
      3. §4 段不再描述「装 templates/agents/ 到全局 ~/.claude/agents/ 即生效」纯 copy 模式语义（旧 copy 已调整）
    """
    section4 = _extract_section(_read(SKILLMD), "## 4.")

    # 条 1：正向语义命中（plugin 级原生·W20-S4-D1 真差量锚）
    assert "plugin 级" in section4, (
        "SKILL.md §4 段未出现『plugin 级』正向语义（W20-S4-D1 真差量·决策 #8 项目级/全局级 → plugin 级）"
    )

    # 条 2：plugin 原生 agents/ 语义命中（CC 虚拟跟随版本加载·使用态副本应为空·残留→自愈删除解遮蔽）。
    #   ⛔ 禁 assert A or B：四个语义点各独立 assert 全断言（与 W20-S2 治根后真实行为对齐：
    #   STAGE_NATIVE_STEP2 = 使用态 + plugin 有原生 agents/ → 残留→删除解遮蔽 · _plugin_has_native_agents
    #   读 plugin 根 agents/ · _delete_residual_managed_agents 删 ~/.claude/agents/ 残留）。
    assert "plugin 级原生" in section4, (
        "SKILL.md §4 段未出现『plugin 级原生』语义（plugin 根 agents/·治根后形态·决策 #8 项目级/全局级 → plugin 级）"
    )
    assert "agents/" in section4, "SKILL.md §4 段未出现 plugin 原生 agents/ 目录指向"
    assert "跟随版本" in section4, (
        "SKILL.md §4 段未说明 CC 虚拟跟随版本加载（plugin agent 运行时机制·使用态不再 copy 到 ~/.claude/agents/）"
    )
    assert "解遮蔽" in section4, (
        "SKILL.md §4 段未说明使用态残留→自愈删除解遮蔽（W20-S2 STAGE_NATIVE_STEP2 治根后行为）"
    )

    # 条 3：旧纯 copy 模式整句不再原样出现（忠实 uat「不再纯 copy 描述」·锚完整旧描述句非单个词）。
    #   旧句（现状 L61）= 「装 `templates/agents/` 下 7 个 sky-*.md 到全局 `~/.claude/agents/`」纯 copy 即生效。
    legacy_pure_copy_sentence = "装 `templates/agents/` 下 7 个 sky-*.md 到全局 `~/.claude/agents/`"
    assert legacy_pure_copy_sentence not in section4, (
        "SKILL.md §4 段仍含旧纯 copy 模式整句（『装 templates/agents/ 到全局 ~/.claude/agents/』即生效）"
        "——与 Step2 治根后 plugin 级行为不符（用户拿到新版看到旧文档·违 D4 手册同步精神）"
    )


# ════════════════════════════════════════════════════════════════════════
# AC1 配套 — SKILL.md §0 幂等约束段 agent 移出内容指纹收敛列
#   major-migration-callsite-sweep 教训：agent 装载语义在 SKILL.md 出现 §4 + §0(L20) 两处，
#   改 §4 为 plugin 原生须同步 §0 幂等约束段（否则「§4 plugin 原生不 copy」与「§0 对 agent 收敛」自相矛盾）。
#   主 agent 收尾补（Generator W20-S4 parse-fail 漏改 §0·诚实标注独立性弱化·靠 Evaluator+Reviewer 兜底）。
# ════════════════════════════════════════════════════════════════════════


def test_w20_s4_skillmd_agent_excluded_from_content_fingerprint_converge():
    """AC1 配套：SKILL.md 幂等约束段（§0 入口·原 L20）agent 移出 SHA-256 内容指纹收敛列。

    根因：W20-S4 改 §4 为 plugin 原生后，agent 装载语义全调用点须一致——§0 幂等约束段
    原「对 agent / 六件套 / CLAUDE.md §3 段收敛」中 agent 与 §4「plugin 原生不 copy」自相矛盾。
    Step2 后 agent 走 plugin 原生（不 copy 不收敛·使用态残留→删除解遮蔽），收敛只对 六件套/CLAUDE.md §3 段。
    （同时保留「漂移/旧版→覆盖到 == 源」串使 W19-S3 回归保护断言 2 继续过·该串语义从 agent 迁至 pack/CLAUDE.md 收敛。）

    ⛔ 禁 assert X or Y：正向 + 负向各独立 assert。
    """
    content = _read(SKILLMD)

    # 正向：幂等约束段明标 agent 走 plugin 原生·不在收敛列（W20-S4 配套真差量）
    assert "不在内容指纹收敛列" in content, (
        "SKILL.md 幂等约束段未标明 agent 移出内容指纹收敛列"
        "（Step2 后 agent plugin 原生不 copy 不收敛·major-migration 配套漏改）"
    )

    # 负向：旧「对 agent / 六件套」并列（agent 列入收敛对象）不再原样出现
    assert "对 agent / 六件套" not in content, (
        "SKILL.md 幂等约束段仍把 agent 列入内容指纹收敛对象"
        "（与 §4 plugin 原生自相矛盾·Step2 后 agent 不 copy 不收敛）"
    )


# ════════════════════════════════════════════════════════════════════════
# W20-round2 簇 E（MED-2）— SKILL.md §3「环境检查与修复（三项）」提示词项 → plugin 级
#   major-migration-callsite-sweep 第 3 处：agent 装载语义在 SKILL.md 出现 §0 / §4 / §3 三处；
#   §0/§4 已改 plugin 原生·§3「提示词/hook：7 个自建 agent 模板齐...缺提示词按模板补」仍 Step1
#   copy 语义（漏改）→ 与 §0/§4 自相矛盾·用户读 §3 误以为仍 copy 到 ~/.claude/agents/。
#   修法：§3 该项改 plugin 原生语义（Step2 后正确状态 = plugin 原生在位 + ~/.claude/agents/
#   无本 skill 残留·与 §0/§4 一致）。⛔ 只改 §3 该项·不动其他段。
# ════════════════════════════════════════════════════════════════════════


def test_w20_round2_clusterE_skillmd_section3_prompt_item_is_plugin_level():
    """簇 E：SKILL.md §3 提示词/hook 项改写为 plugin 级（与 §0/§4 同纪律·消第 3 处 major-migration 漏改）。

    独立断言（⛔ 禁 assert A or B）：
      1. "plugin 级" in §3 段（改写后正向语义命中·与 §4 同口径）
      2. §3 提示词项说明 plugin 原生 agents/（plugin 级生效·非 copy 到 ~/.claude/agents/）
      3. §3 提示词项体现 Step2 正确状态（~/.claude/agents/ 无本 skill 残留 / 残留→删除解遮蔽语义）
      4. §3 提示词项旧 Step1 copy 整句「缺提示词按模板补」不再原样出现（旧 copy 语义已调整）

    反例（fail·现状）：§3 item 3「7 个自建 agent 模板齐...缺提示词按模板补」仍 Step1 copy 语义
      → 断言 1/4 红（抓 major-migration 第 3 处漏改·§0/§4 已改 §3 未改自相矛盾）。
    """
    section3 = _extract_section(_read(SKILLMD), "## 3.")

    # 条 1：正向 plugin 级语义命中（与 §4 同口径）
    assert "plugin 级" in section3, (
        "SKILL.md §3 段未出现『plugin 级』正向语义（簇 E·major-migration 第 3 处·与 §0/§4 同纪律）"
    )
    # 条 2：plugin 原生 agents/ 指向（plugin 级生效·非 copy）——多判据拆独立 assert（禁合并）
    assert "plugin" in section3, "SKILL.md §3 提示词项未出现 plugin（plugin 级生效语义）"
    assert "agents/" in section3, (
        "SKILL.md §3 提示词项未指向 plugin 原生 agents/（plugin 级生效·非 copy 到 ~/.claude/agents/）"
    )
    # 条 3：Step2 正确状态语义（残留→删除解遮蔽 / 无残留·与 §4 一致）
    assert "解遮蔽" in section3, (
        "SKILL.md §3 提示词项未体现 Step2 正确状态（~/.claude/agents/ 残留→删除解遮蔽·与 §4 一致）"
    )
    # 条 4：旧 Step1 copy 整句「缺提示词按模板补」不再原样出现（锚完整旧描述句·非单词）
    legacy_copy_sentence = "缺提示词按模板补"
    assert legacy_copy_sentence not in section3, (
        "SKILL.md §3 提示词项仍含旧 Step1 copy 整句『缺提示词按模板补』"
        "（与 §0/§4 plugin 原生不符·major-migration 第 3 处漏改）"
    )


# ════════════════════════════════════════════════════════════════════════
# AC2 — claude-md-block.md「## agent 边界」段改写为 plugin 级（P2 · #8）
#   uat/W20-S4.md AC2 三条独立断言（⛔ 禁 assert A or B）。
#   ⚠️ BEGIN/END sentinel 行不动（W19-S1 SHA-256 收敛机制依赖精确边界）——本测试不断言 sentinel
#   被改，仅断言「## agent 边界」段内语义；sentinel 完整性由 selftest CLAUDE-MD-BLOCK 指纹校验兜底。
# ════════════════════════════════════════════════════════════════════════


def test_w20_s4_claude_md_block_agent_boundary_is_plugin_level():
    """AC2：claude-md-block.md「## agent 边界」段改写为 plugin 级（§5/#8 P2）。

    uat AC2 三条独立断言：
      1. "## agent 边界" in 全文（段仍在·载体确认）
      2. "plugin 级" in agent 边界段（改写后正向语义命中·plugin 级）
      3. 该段不再描述「6 agent 全自建 .claude/agents/sky-*.md」项目级 copy 语义（旧项目级已调整）
    """
    block_full = _read(CLAUDE_MD_BLOCK)

    # 条 1：段仍在（载体确认·W20-S4-D2 现状确认锚）
    assert "## agent 边界" in block_full, "claude-md-block.md 不含『## agent 边界』段（载体确认失败）"

    boundary_section = _extract_section(block_full, "## agent 边界")

    # 条 2：正向语义命中（plugin 级·决策 #8 P2 项目级/全局级 → plugin 级）
    assert "plugin 级" in boundary_section, (
        "claude-md-block.md『## agent 边界』段未出现『plugin 级』正向语义（决策 #8 · P2·项目级/全局级 → plugin 级）"
    )

    # 条 3：旧项目级 copy 整句不再原样出现（忠实 uat「不再项目级 copy 描述」·锚完整旧描述句非单个词）。
    #   旧句（现状 L22）= 「6 agent 全自建 `.claude/agents/sky-*.md`」项目级 copy 语义。
    legacy_project_level_sentence = "6 agent 全自建 `.claude/agents/sky-*.md`"
    assert legacy_project_level_sentence not in boundary_section, (
        "claude-md-block.md『## agent 边界』段仍含旧项目级 copy 整句（『6 agent 全自建 .claude/agents/sky-*.md』）"
        "——装入业务项目 CLAUDE.md 会误导（与 plugin 原生不符·决策 #8）"
    )


# ════════════════════════════════════════════════════════════════════════
# sentinel 完整性守卫（非 AC·防改写误伤 W19-S1 SHA-256 收敛依赖的 BEGIN/END 边界）
#   task 强约束：保留 BEGIN/END sentinel 行不动·只改段内容。本守卫确保改写后 sentinel 仍精确在位。
# ════════════════════════════════════════════════════════════════════════


def test_w20_s4_claude_md_block_sentinel_lines_intact():
    """守卫：claude-md-block.md BEGIN/END sentinel 行改写后仍精确在位（W19-S1 SHA-256 收敛依赖）。

    ⛔ 禁 assert A or B：BEGIN / END 两 sentinel 各独立 assert。
    """
    block_full = _read(CLAUDE_MD_BLOCK)
    assert "SKY-AICODER-ENV:CLAUDE-MD-BLOCK:BEGIN" in block_full, (
        "claude-md-block.md 缺 BEGIN sentinel（W19-S1 SHA-256 收敛精确替换边界依赖此行·改写误伤）"
    )
    assert "SKY-AICODER-ENV:CLAUDE-MD-BLOCK:END" in block_full, (
        "claude-md-block.md 缺 END sentinel（W19-S1 SHA-256 收敛精确替换边界依赖此行·改写误伤）"
    )


if __name__ == "__main__":
    import pytest

    raise SystemExit(pytest.main([__file__, "-v"]))
