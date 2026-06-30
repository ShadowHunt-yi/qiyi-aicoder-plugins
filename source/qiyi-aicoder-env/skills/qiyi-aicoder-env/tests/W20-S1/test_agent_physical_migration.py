"""W20-S1 — agent 物理迁移（templates/agents/ → plugin 根 agents/ + 保留 templates 指纹）。

机械绑 dev/contract.yaml W20-S1 段（design_points W20-S1-D1/D2/D3 + acceptance AC1~AC4）
+ dev/uat/W20-S1.md。⛔ 不解读 RFC 散文，只绑 contract/AC 的可执行语义。

RFC v0.13《使用态漂移收敛》Step 2（S2 故障驱动治根 · qiyi-aicoder-env 自身开发）。
  权威源：飞书 https://www.feishu.cn/wiki/KKmtw3ng4irKXwkNJY7conVGnRh。

被测对象（W20-S1 = 纯文件物理迁移，无生产代码改动）：
  - 迁移源 = SKILL_ROOT/templates/agents/sky-*.md（10 个·§12.1 清单·决策 #11 保留作 selftest 指纹）
  - 迁移目标 = PLUGIN_ROOT/agents/sky-*.md（plugin 原生·§4.6.1 ★ 行·W20-S1 新建迁入位）
  - 物理迁移 = 逐字复制到 plugin 根 + 保留 templates 一份（双份非删 templates）

AC ↔ test_id 映射（contract.yaml acceptance W20-S1）：
  - AC1 test_w20_s1_ten_agents_migrated_to_plugin_native_agents_dir   —— 10 agent 全迁入 plugin 根 agents/
  - AC2 test_w20_s1_templates_agents_retained_as_selftest_fingerprint —— templates/agents/ 保留（双份）
  - AC3 test_w20_s1_migrated_agents_content_equals_templates_source   —— plugin 根内容 SHA-256 == templates 源
  - AC4 test_w20_s1_agent_frontmatter_no_plugin_forbidden_fields      —— frontmatter 4 必需字段 + 无 plugin 禁用字段

⛔ 铁律（W15 D1-F · check_c BoolOp 机制级识别）：禁 `assert X or Y` 二选一断言；
  多判据 / 多文件一律拆独立 `assert`（10 agent 各一条独立 assert，禁循环内单 or 合并）。
  本文件用 @pytest.mark.parametrize 让「每个 agent = 一条独立 test case」（参数化 = 物理独立断言，
  非循环内合并），与 contract「10 个各独立 assert」要求一致。

⚠️ AC4 实现期判断（须 Sky 知情·见 Generator 报告异常 #1/#2）：
  contract/RFC §4.4 末注称「10 agent frontmatter 仅含 name/description/tools/model 四字段」，
  但真实数据两处偏离该散文论断：
    异常 #1：全 10 agent 均含已 ship 的 `version:` 字段（P2B-S3 ship·test_version_compare_overwrite.py
      L107 断言「缺 version: 即 fail」= version 是硬契约），qiyi-deployer 另含 `permission_whitelist:`。
    异常 #2（W27-S4 适配·原主角 2 个 rfc agent 已整族删）：qiyi-planner-reviewer frontmatter
      **无 `model:` 字段**（仅 name/description/tools/version）；其余 8 个含 model: inherit。
  「物理迁移不改 body」铁律（W20-S1 = 纯物理迁移·不改 agent 语义）+ version 已 ship 契约
    ⇒ 既不能写「字段集排他 == {4}」（version 撞死锁），也不能强制 model 必需（撞 #2 + 改 body）。
  落地 = 忠实 uat AC4 的可执行语义（非散文「仅含」字面）：
    - uat AC4 条 1 原文「含且仅含…（**允许子集**·各独立 assert）」→「允许子集」= 字段是允许集的子集
      即可（明文允许缺字段，如 qiyi-planner-reviewer 缺 model 合法）；约束 = 上界（不出现意外/未知字段）。
    - uat AC4「反例（fail）」原文仅「含 hooks/mcpServers/permissionMode → plugin 加载被拒」
      = AC4 唯一 fail 条件；test_id `..._no_plugin_forbidden_fields` 亦点明核心 = 禁用字段不出现。
  故 AC4 落地：
    ① frontmatter 顶层 key ⊆ 已知允许集（4 核心 name/description/tools/model + 已 ship version
       + qiyi-deployer 的 permission_whitelist）→ 捕捉任何意外/未知字段混入（含 3 禁用字段·各独立 assert）；
    ② plugin agent 禁用字段 hooks/mcpServers/permissionMode 各独立显式断言不出现（uat 唯一 fail 条件·冗余强化）。
  不强制 4 字段全在（忠实「允许子集」·不误红缺 model 的 rfc agent·不改 body）。

约束：stdlib-only（仅 hashlib/pathlib·yaml 仅用于解析校验非生产依赖）/ 不污染 host（只读真仓位置）/
  跨设备 LF+UTF-8 无 BOM。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

# tests/W20-S1/ → parent.parent.parent = SKILL_ROOT（= code-root skills/qiyi-aicoder-env/）
# 与 tests/W19-S1 / tests/P2B-S3 同锚点惯例。
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
# PLUGIN_ROOT = code-root 上一级 = source/qiyi-aicoder-env/（§4.6.1 ★ 行·plugin 根）。
# SKILL_ROOT = source/qiyi-aicoder-env/skills/qiyi-aicoder-env → 上两级 = source/qiyi-aicoder-env。
PLUGIN_ROOT = SKILL_ROOT.parent.parent

TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"      # 迁移源（保留·决策 #11）
PLUGIN_AGENTS = PLUGIN_ROOT / "agents"                       # 迁移目标（plugin 原生·W20-S1 新建）

# 受管 agent 指纹清单（contract goal / uat 前置·绝对名单·禁泛 glob 漏一个）。
# W27-S4：W12 族 2 个 rfc agent 整族删（三副本含 plugin 根迁入位）→ 名单同步删除态；
#   补 qiyi-planner-reviewer（W24 新增·W27-S2 DP13 入 MANAGED·plugin 根/templates 双位在）。
#   常量名保留 TEN_AGENTS（与生产 MANAGED_AGENT_NAMES 同源镜像·现 9 个·名取自历史）。
TEN_AGENTS = (
    "qiyi-orchestrator",
    "qiyi-planner",
    "qiyi-generator",
    "qiyi-evaluator",
    "qiyi-reviewer-codereview",
    "qiyi-reviewer-adversarial",
    "qiyi-reviewer-edgecase",
    "qiyi-deployer",
    "qiyi-planner-reviewer",
)

# AC4 条 1「允许子集」上界 = 已知允许集（顶层 key 必 ⊆ 此集·否则意外字段/禁用字段被捕）。
#   - 4 核心字段（RFC §4.4 末注 name/description/tools/model）
#   - version（P2B-S3 已 ship 硬契约·全 10 agent 含·不在此集会误红→纳入）
#   - permission_whitelist（qiyi-deployer 实有·已 ship·纳入）
# ⛔ hooks/mcpServers/permissionMode 不在允许集 → 一旦出现即被条 1 捕（+ 条 2 显式冗余断言）。
ALLOWED_FRONTMATTER_FIELDS = frozenset(
    {"name", "description", "tools", "model", "version", "permission_whitelist"}
)
# AC4 ② plugin agent 禁用字段黑名单（§4.4 末注·uat AC4「反例」唯一 fail 条件·与真实数据一致）。
PLUGIN_FORBIDDEN_FIELDS = ("hooks", "mcpServers", "permissionMode")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _frontmatter_top_keys(text: str) -> list[str]:
    """提取 YAML frontmatter（首 --- 与闭合 --- 之间）的顶层 key（行首非缩进 key:）。

    stdlib-only 行级解析（不依赖 yaml 库做生产逻辑，避免引第三方依赖到迁移路径）；
    顶层 key = 行首无前导空格且形如 `key:` 的行（嵌套字段如 permission_whitelist 的
    列表项 `  - x` 有前导空格，不计顶层 key）。
    """
    assert text.startswith("---\n"), "agent md 须以 YAML frontmatter 开头"
    end = text.index("\n---", 4)
    fm = text[4:end]
    keys: list[str] = []
    for line in fm.splitlines():
        if not line or line[0] in (" ", "\t", "#"):
            continue  # 缩进行（嵌套）/ 空行 / 注释 → 非顶层 key
        if ":" in line:
            keys.append(line.split(":", 1)[0].strip())
    return keys


# ─────────────────────────────────────────────────────────────────────────────
# AC1 · 10 agent 全迁入 plugin 根 source/qiyi-aicoder-env/agents/sky-*.md
#   contract W20-S1-AC1 / uat AC1：对 §12.1 10 个各一条独立 assert exists（参数化 = 10 个独立 test case）。
#   左移自检前提：现状 plugin 根 agents/ 不存在 → 本组 10 个 case 全真红（RED）。
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("agent_name", TEN_AGENTS)
def test_w20_s1_ten_agents_migrated_to_plugin_native_agents_dir(agent_name: str):
    """AC1：§12.1 10 agent 各独立 assert 落位 plugin 根 agents/（迁移目标·plugin 原生）。"""
    target = PLUGIN_AGENTS / f"{agent_name}.md"
    assert target.exists(), (
        f"plugin 根 agents/ 缺迁入 agent: {target}（W20-S1 迁移不完整·CC 加载不到）"
    )
    assert target.is_file(), f"{target} 应为文件（非目录/软链）"


# ─────────────────────────────────────────────────────────────────────────────
# AC2 · skill 内保留 templates/agents/sky-*.md 一份作 selftest 指纹（双份非删 templates）
#   contract W20-S1-AC2 / uat AC2（决策 #11·§4.4 步骤②）：
#     ① plugin 根 agents/sky-*.md 存在（迁入位·10 个各独立）
#     ② templates/agents/sky-*.md 仍存在（保留作 selftest 指纹·10 个各独立·非删 templates）
#   左移自检前提：templates/agents/ 现存（命中）；plugin 根 agents/ 不存在 → 条 ① 真红（RED）。
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("agent_name", TEN_AGENTS)
def test_w20_s1_templates_agents_retained_as_selftest_fingerprint(agent_name: str):
    """AC2：迁移后 plugin 根 + templates 双份并存（templates 保留作指纹基线·决策 #11）。"""
    plugin_md = PLUGIN_AGENTS / f"{agent_name}.md"
    templates_md = TEMPLATES_AGENTS / f"{agent_name}.md"
    # ① 迁入位存在（plugin 原生）
    assert plugin_md.exists(), f"plugin 根 agents/ 缺 {agent_name}.md（迁入不完整）"
    # ② templates 源保留（非删·selftest 指纹基线·决策 #11）
    assert templates_md.exists(), (
        f"templates/agents/ 缺 {agent_name}.md（违决策 #11·迁移误删 templates 指纹基线）"
    )


# ─────────────────────────────────────────────────────────────────────────────
# AC3 · 迁入 plugin 根的 agent 内容 == 原 templates/agents/ 源（迁移不改 body·SHA-256）
#   contract W20-S1-AC3 / uat AC3：对 §12.1 10 个各一条独立 assert sha256(plugin)==sha256(templates)。
#   左移自检前提：plugin 根 agents/ 不存在 → read_bytes 抛错 → 本组 10 个 case 全真红（RED）。
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("agent_name", TEN_AGENTS)
def test_w20_s1_migrated_agents_content_equals_templates_source(agent_name: str):
    """AC3：plugin 根 agents/{name}.md SHA-256 == templates/agents/{name}.md（逐字复制·不改 body）。"""
    plugin_md = PLUGIN_AGENTS / f"{agent_name}.md"
    templates_md = TEMPLATES_AGENTS / f"{agent_name}.md"
    assert plugin_md.exists(), f"plugin 根 agents/ 缺 {agent_name}.md（无法比对内容）"
    assert templates_md.exists(), f"templates/agents/ 缺 {agent_name}.md（迁移源丢失）"
    plugin_digest = _sha256(plugin_md)
    templates_digest = _sha256(templates_md)
    assert plugin_digest == templates_digest, (
        f"{agent_name}.md 迁移夹带 body 改动（物理迁移≠重写）：\n"
        f"  plugin  = {plugin_digest}\n  templates = {templates_digest}"
    )


# ─────────────────────────────────────────────────────────────────────────────
# AC4 · 10 agent frontmatter ⊆ 允许集（无意外/禁用字段）+ 无 plugin 禁用字段
#   contract W20-S1-AC4 / uat AC4（§4.4 末注可行性·#11）：
#     条 ① 顶层 key ⊆ ALLOWED（uat「允许子集」上界·逐个意外字段独立 assert 被捕）
#     条 ② hooks / mcpServers / permissionMode 各 not in keys（uat「反例」唯一 fail 条件·各独立 assert·冗余强化）
#   ⚠️ 不强制 4 字段全在（uat「允许子集」明文允许缺·planner-reviewer 缺 model 合法·异常 #2）；
#      不写「== {4} 排他」（version 已 ship 契约 + 不改 body 铁律·异常 #1）。见模块 docstring。
#   左移自检前提：断言对象 = 迁入位 plugin 根 agents/{name}.md，现状不存在 → 真红（RED）。
#   （断言迁入位而非 templates 源：AC4 验「迁入后的 plugin 原生 agent」满足 plugin 加载约束。）
# ─────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("agent_name", TEN_AGENTS)
def test_w20_s1_agent_frontmatter_no_plugin_forbidden_fields(agent_name: str):
    """AC4：迁入位 frontmatter 顶层 key ⊆ 允许集（各独立）+ 无 3 plugin 禁用字段（各独立）。"""
    plugin_md = PLUGIN_AGENTS / f"{agent_name}.md"
    assert plugin_md.exists(), f"plugin 根 agents/ 缺 {agent_name}.md（无法校验 frontmatter）"
    text = plugin_md.read_text(encoding="utf-8")
    keys = _frontmatter_top_keys(text)

    # 条 ① 顶层 key ⊆ 允许集（uat「允许子集」上界·逐个未知字段独立 assert·禁 or 合并）。
    # 任一意外字段（含 3 禁用字段或任何新混入字段）即在此处被精确捕获。
    for k in keys:
        assert k in ALLOWED_FRONTMATTER_FIELDS, (
            f"{agent_name}.md frontmatter 含允许集外字段 {k!r}"
            f"（允许集={sorted(ALLOWED_FRONTMATTER_FIELDS)}·违 uat AC4「允许子集」上界）"
        )

    # 条 ② plugin agent 禁用字段一律不在（uat「反例」唯一 fail 条件·各独立 assert·禁 or 合并·冗余强化）。
    assert "hooks" not in keys, f"{agent_name}.md frontmatter 含 plugin 禁用字段 hooks（plugin 加载被拒）"
    assert "mcpServers" not in keys, f"{agent_name}.md frontmatter 含 plugin 禁用字段 mcpServers"
    assert "permissionMode" not in keys, f"{agent_name}.md frontmatter 含 plugin 禁用字段 permissionMode"
