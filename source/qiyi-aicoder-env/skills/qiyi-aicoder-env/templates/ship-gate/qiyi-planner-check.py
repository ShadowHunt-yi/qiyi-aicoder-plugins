#!/usr/bin/env python3
"""qiyi-planner-check.py — W24-S4 机制层（确定性·D12）Planner 产出静态校验关。

锚：飞书 W24 RFC node HrvpwSEXmitsz8k41hzc7VYvnvd §1.16.3（机制层 6 项静态校验 demo）
   + §1.16.5（评估关在六 agent 流程位置：Planner 产出 → 机制层 check fail BLOCK 重产 →
   pass → 语义层 qiyi-planner-reviewer → triage → 写 planner-done.ini）+ D10=C / D12=A。

定位：在 Planner 产出（epics/stories/contract/uat）与写 planner-done.ini 之间插入的
**确定性硬卡格式层**。语义层 qiyi-planner-reviewer（LLM·5 维度评·不自动 BLOCK）是其上游 D 层；
本机制层 pass（exit 0）才 dispatch 语义层（省 LLM token·A pass 才上 D·同 W12 RFC 评审 A+D）。

复用单一正本：design_points 解析复用 qiyi-ship-gate.py 的 parse_design_points（别另写 parser·
单一正本）。stories.yaml story-id 集 + acceptance test_id 用本文件 mini-parser（stdlib only）。

6 项静态校验（不依赖代码·规划阶段就能查；任一 fail → BLOCK·planner 必须重产）：
  1 三键完整：每 design_point 含 id/grep（file 可选）·grep 值非空·⛔ 无 token 等词表外字段
            （复用 D1/D3 黑白名单·缺 id 的脏 item 也检出·不被 parser 静默吞）
  2 grep 非泛词：grep 锚不是 def/class/return/import/self 等满天飞泛词（黑名单 GENERIC + 最短长度启发式）
  3 test_id 格式：acceptance.test_id 形如 test_*（pytest 函数名约定）
  4 story 闭环：design_point 必声明 story 字段 + story ∈ stories.yaml 定义集（无缺字段·无悬空引用）
  5 改名锚交付态：改名/删除类 Story 锚 == 交付态新名（D4/D8 配套·命名校验·不验文件存在·禁旧名标记）
  6 字段集对齐：contract design_point 字段集 == 门禁 parser 识别字段（复用 D3 一致性思路·提前到规划）

⚠️ 前移边界（RFC §1.16.3）：check_a 的「grep 锚在代码命中率 ≥95%」前移不了——规划阶段代码还没写
（Generator 才写）·grep 必全 miss·该项留 ship 阶段 check_a。本机制层只前移上述 6 项「不依赖代码的
静态结构校验」。

⚠️ check 5 边界（round2 治根 · RFC §1.16 L1327 + D8）：check 5 是**启发式早期命名提示**——
  数据源 = design_point.story → stories.yaml 该 story 的 **goal 文本**（goal 含改名/后缀/rename 等
  语义词 → 判改名/删除类；**不读 design_point id**——真实 id 如 W23-S1-DP1 绝不含『改名』字面·
  round1 误从 id 取数据源 → 对真实改名 Story 100% 不触发的死检查）。
  它只校验「改名类 Story 的锚命名是否含旧名标记 ≈ 是否==交付态新名」这层**命名一致性**，
  **不验文件是否真存在**（鸡生蛋：规划阶段新名文件尚未建·见 D8）。「锚是否真命中交付态文件」的
  完备验证由 **ship 阶段 check_a 兜底**（新名那时已建·grep 真跑命中率）。
  ⛔ check 5 识别不了 W23 那种「锚填的是旧文件名字符串本身」（如把旧文件名当 grep 值·无显式『旧名』
  标记词）——那需要 Story schema 加 rename-mapping（旧名→新名映射）才能机判·属未来 backlog；
  check 5 当前只靠 `_OLD_NAME_MARKERS`（旧名/old/原名 等显式标记词）启发式提示·非完备识别。

CLI：python3 qiyi-planner-check.py [artifact_root]
  exit 0 = 6 项全过（passed）→ 可 dispatch 语义层
  exit 1 = 任一 fail（BLOCK）→ planner 重产·不准写 planner-done.ini
  exit 2 = 输入错误（artifact_root 缺 contract.yaml / stories.yaml / parser 解析失败）

结果落盘（W27-S5 DP4·AC-S5-3）：除 console 输出（stdout/stderr 照旧）外·同步把校验结果
原文落 {artifact_root}/planner-review/planner-check-{date}.txt（与语义层评审报告同目录·
去点可见·原始输出可追溯）。落盘 fail-soft：写失败只告警·不改校验结论与退出码。

stdlib only（同 qiyi-ship-gate.py·NFR16）。
"""
from __future__ import annotations

import datetime as _dt
import importlib.util
import re
import sys
from pathlib import Path

# ── grep 泛词黑名单（校验 2）：满天飞的代码关键字 / 字面量·作 grep 锚必致 ship 阶段命中率虚高假绿 ──
GENERIC = {
    "def", "class", "return", "import", "self", "None", "True", "False",
    "if", "else", "for", "while", "pass", "with", "try", "except", "and", "or",
}

# ── grep 锚最短长度启发式（校验 2）：< 该长度视为过短泛锚（如单字 'x'）·易满命中假绿 ──
# 注：CJK 锚 2 字（如「覆写」）已足够具体（中文单字信息量 >> ASCII 单字）→ 阈值取 2，只卡单字泛锚；
# ASCII 短泛词由 GENERIC 黑名单兜（id/or/if 等已在黑名单或 2 字内·与本阈值互补）。
_GREP_MIN_LEN = 2

# ── grep 锚连写长串启发式（校验 2·W26-S2 P10·RFC §1.4·根因 C）：现有校验 2 仅 GENERIC 黑名单
#    + 最短长度·拦不住「多 token 连写长串」（如 planner 把多个符号 / 路径连写成一条 grep 锚·
#    `grep -rn "A B C D"` 实际 grep 整串字面量 → ship 阶段 check_a 必 miss·明知会漂未拦·W25 实证）。
#    新增长串启发式：grep 锚含 ≥_GREP_MAX_TOKENS 个空白分隔 token → too_long（多 token 连写·非单锚）。
#    单 token（无空白·如 PACK_RETIRED / templates/pack）放行·短中文锚放行（不误伤合法 grep）。
_GREP_MAX_TOKENS = 3  # ≥3 个空白分隔 token 视为多 token 连写长串（2 token 容忍·如「函数 名」少见）


def _grep_anchor_too_long(grep: str) -> bool:
    """校验 2（P10）：grep 锚是否「多 token 连写长串」（≥_GREP_MAX_TOKENS 空白分隔 token）.

    判据：grep 锚按空白切分 → token 数 ≥ _GREP_MAX_TOKENS → too_long（多 token 连写·ship 阶段
    check_a grep 整串字面量必 miss·假绿）。单 token（无空白·PACK_RETIRED / templates/pack）→ False；
    短中文锚（覆写·无空白）→ False（不误伤·CJK 锚 2 字已足够具体）。
    """
    tokens = grep.split()
    return len(tokens) >= _GREP_MAX_TOKENS

# ── 门禁 parser 识别 / 消费的 design_point 字段集（校验 6 正本·与 qiyi-ship-gate.parse_design_points
#    返回 dict 键 + check_a 消费字段对齐：id/grep/file/story·desc 为人读注释字段豁免）──
_GATE_CONSUMED_FIELDS = {"id", "grep", "file", "story"}
_ALLOWED_DP_FIELDS = _GATE_CONSUMED_FIELDS | {"desc"}

# ── 改名/删除类 Story 识别启发式（校验 5）：**story 的 goal 文本**含下列语义词 → 该 Story 判改名/
#    删除类 → 其 design_point 锚须指交付态新名（D4/D8）。
#    ⚠️ round2 治根：数据源是 stories.yaml 的 goal 文本，**不是 design_point id**——真实 id
#    （W23-S1-DP1）绝不含改名字面 → 从 id 取必恒 False = 死检查（round1 缺陷）。──
_RENAME_MARKERS = ("rename", "改名", "重命名", "删除", "去点前缀", "后缀", "命名约定", "mv ", "git mv")

# ── 改名锚禁旧名标记（校验 5）：锚 grep/file 文本含下列词 → 视为指旧名（非交付态新名）──
#    W25-S7-DP6 词边界修复：英文标记（old/OLD）substring 误命中含子串的合法词
#    （"old" ⊂ scaffold/bold/hold/gold/placeholder...·W25 dogfood orch-scaffold.sh 锚抓到假阳性）。
#    修法：英文标记走**词边界**正则（\bold\b·标点/边界两侧才算独立词）；中文标记保持 substring
#    （中文无空格词边界·「旧名」「原名」作为子串出现即视为指旧名·\b 对 CJK 不适用）。
_OLD_NAME_MARKERS_EN = ("old",)            # 英文（大小写不敏感·词边界匹配）
_OLD_NAME_MARKERS_CJK = ("旧名", "原名", "曾用名")  # 中文（substring 匹配·无词边界）

# 英文旧名标记词边界正则（IGNORECASE 同时覆盖 old/OLD·\b 让 scaffold/bold/hold/gold 不误命中）
_OLD_NAME_EN_RE = re.compile(
    r"\b(" + "|".join(re.escape(m) for m in _OLD_NAME_MARKERS_EN) + r")\b",
    re.IGNORECASE,
)


def _anchor_has_old_marker(anchor_text: str) -> bool:
    """锚文本是否含「旧名」标记（校验 5·W25-S7-DP6 词边界修复）.

    - 英文标记 old/OLD：词边界匹配（`\\bold\\b`）→ scaffold/bold/hold/gold/placeholder 不误报。
    - 中文标记 旧名/原名/曾用名：substring 匹配（中文无词边界）。
    任一命中即视为指旧名（非交付态新名·D4/D8）。
    """
    if _OLD_NAME_EN_RE.search(anchor_text):
        return True
    return any(cjk in anchor_text for cjk in _OLD_NAME_MARKERS_CJK)


def _load_parse_design_points():
    """复用 qiyi-ship-gate.py 的 parse_design_points（单一正本·别另写 design_points parser）。

    同位 templates/ship-gate/qiyi-ship-gate.py 动态 import（仅取 parse_design_points）。
    """
    gate_path = Path(__file__).resolve().parent / "qiyi-ship-gate.py"
    mod_name = "_qiyi_ship_gate_for_planner_check"
    spec = importlib.util.spec_from_file_location(mod_name, gate_path)
    mod = importlib.util.module_from_spec(spec)
    # 先注册进 sys.modules 再 exec —— qiyi-ship-gate.py 内 dataclass 注解解析需经
    # sys.modules.get(cls.__module__) 反查模块字典（未注册则 None → AttributeError）。
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod.parse_design_points


def load_story_ids(stories_text: str) -> set[str]:
    """从 stories.yaml 文本解析 story id 定义集（mini-parser·stdlib only）。

    识别 `stories:` 段内 `  - id: <story_id>` 列表项首字段。
    """
    ids: set[str] = set()
    in_stories = False
    for raw in stories_text.splitlines():
        line = raw.rstrip("\r\n")
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        # 顶格 key 切段。
        if line and not line[0].isspace() and ":" in stripped:
            key = stripped.split(":", 1)[0].strip()
            in_stories = (key == "stories")
            continue
        if not in_stories:
            continue
        # list item `  - id: X`。
        m = re.match(r"^\s*-\s+id\s*:\s*(.+)$", line)
        if m:
            ids.add(_unquote(m.group(1).strip()))
    return ids


def load_story_goals(stories_text: str) -> dict[str, str]:
    """从 stories.yaml 文本解析 story_id → goal 文本映射（mini-parser·stdlib only）。

    校验 5 数据源：design_point.story → 本映射查 goal → goal 含改名语义词 → 判改名/删除类。
    支持 goal 用 block scalar（`goal: >-` / `goal: |`）多行写法——收集该 story 块内
    goal 起始行后、下一同级 key（或下一 list item）前的缩进续行文本。
    """
    goals: dict[str, str] = {}
    in_stories = False
    cur_id: str | None = None
    collecting_goal = False
    goal_lines: list[str] = []
    goal_indent = 0

    def _flush():
        if cur_id is not None and goal_lines:
            goals[cur_id] = " ".join(s.strip() for s in goal_lines).strip()

    for raw in stories_text.splitlines():
        line = raw.rstrip("\r\n")
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        # 顶格 key 切段。
        if line and not line[0].isspace() and ":" in stripped:
            key = stripped.split(":", 1)[0].strip()
            if collecting_goal:
                _flush()
                collecting_goal = False
                goal_lines = []
            in_stories = (key == "stories")
            cur_id = None
            continue
        if not in_stories:
            continue
        indent = len(line) - len(line.lstrip())
        # 新 list item `  - id: X` → flush 上一条 goal、起新 story。
        m_id = re.match(r"^\s*-\s+id\s*:\s*(.+)$", line)
        if m_id:
            if collecting_goal:
                _flush()
                collecting_goal = False
                goal_lines = []
            cur_id = _unquote(m_id.group(1).strip())
            continue
        # goal 字段：单行 `goal: 文本` 或 block scalar 起始 `goal: >-` / `goal: |`。
        m_goal = re.match(r"^(\s*)goal\s*:\s*(.*)$", line)
        if m_goal and cur_id is not None:
            if collecting_goal:
                _flush()
                goal_lines = []
            goal_indent = len(m_goal.group(1))
            inline = m_goal.group(2).strip()
            if inline and inline not in (">", ">-", "|", "|-", ">+", "|+"):
                goals[cur_id] = _unquote(inline)
                collecting_goal = False
                goal_lines = []
            else:
                collecting_goal = True
                goal_lines = []
            continue
        # 其它续行字段（如 `dep:`）同级 key → 结束 goal 收集。
        m_other = re.match(r"^(\s*)([a-zA-Z_]\w*)\s*:\s*", line)
        if m_other and collecting_goal and len(m_other.group(1)) <= goal_indent:
            _flush()
            collecting_goal = False
            goal_lines = []
            continue
        # block scalar 续行（缩进 > goal_indent）→ 累积。
        if collecting_goal and stripped:
            goal_lines.append(stripped)
    if collecting_goal:
        _flush()
    return goals


def load_acceptance_test_ids(contract_text: str) -> list[str]:
    """从 contract.yaml 文本解析 acceptance 段 test_id 列表（mini-parser·stdlib only）。"""
    test_ids: list[str] = []
    in_acc = False
    for raw in contract_text.splitlines():
        line = raw.rstrip("\r\n")
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        if line and not line[0].isspace() and ":" in stripped:
            key = stripped.split(":", 1)[0].strip()
            in_acc = (key == "acceptance")
            continue
        if not in_acc:
            continue
        m = re.match(r"^\s+test_id\s*:\s*(.+)$", line)
        if m:
            test_ids.append(_unquote(m.group(1).strip()))
    return test_ids


def load_raw_dp_field_names(contract_text: str) -> set[str]:
    """从 contract.yaml 文本扫 design_points 段内**原始字段名集**（校验 6 / token 检测用）。

    parse_design_points 只回 dict（键去重·无法看「是否出现门禁不消费的字段名」）；
    本函数原样收集 design_points 段内所有 `<field>:` 字段名（含 token / bogus 等词表外字段）。
    """
    names: set[str] = set()
    in_design = False
    for raw in contract_text.splitlines():
        line = raw.rstrip("\r\n")
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        if line and not line[0].isspace() and ":" in stripped:
            key = stripped.split(":", 1)[0].strip()
            in_design = (key == "design_points")
            continue
        if not in_design:
            continue
        # list item 行首字段 `  - id: X` 或续行字段 `    grep: X`。
        m = re.match(r"^\s*(?:-\s+)?([a-zA-Z_]\w*)\s*:\s*", line)
        if m:
            names.add(m.group(1))
    return names


def count_design_point_items_missing_id(contract_text: str) -> int:
    """扫 design_points 段，统计**缺 id 的 list item 条数**（校验 1 救死代码用）。

    parse_design_points 会 `[p for p in points if "id" in p]` 过滤无 id 脏数据 →
    返回列表里永远不存在缺 id 的点 → check 1 的「缺 id」分支收不到。
    本函数在过滤前按原始 list item 边界（`  - <field>:`）切点，数每个 item 块内是否出现 id 字段，
    回缺 id 的 item 条数（>0 → check 1 报）。
    """
    in_design = False
    missing = 0
    item_open = False
    item_has_id = False

    def _close_item():
        nonlocal missing
        if item_open and not item_has_id:
            missing += 1

    for raw in contract_text.splitlines():
        line = raw.rstrip("\r\n")
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        if line and not line[0].isspace() and ":" in stripped:
            key = stripped.split(":", 1)[0].strip()
            if in_design:
                _close_item()
                item_open = False
                item_has_id = False
            in_design = (key == "design_points")
            continue
        if not in_design:
            continue
        m_item = re.match(r"^\s*-\s+([a-zA-Z_]\w*)\s*:\s*", line)
        if m_item:
            # 新 item 起始 → 结算上一条。
            _close_item()
            item_open = True
            item_has_id = (m_item.group(1) == "id")
            continue
        m_field = re.match(r"^\s+([a-zA-Z_]\w*)\s*:\s*", line)
        if m_field and item_open and m_field.group(1) == "id":
            item_has_id = True
    _close_item()
    return missing


def _unquote(val: str) -> str:
    """去最外层单/双引号（同 qiyi-ship-gate._unquote 语义）。"""
    if len(val) >= 2 and ((val[0] == "'" and val[-1] == "'")
                          or (val[0] == '"' and val[-1] == '"')):
        return val[1:-1]
    return val


def check_planner_output(artifact_root: Path) -> dict:
    """机制层 6 项静态校验入口（复用 qiyi-ship-gate.parse_design_points）。

    返回 {"passed": bool, "fails": list[(id_or_marker, reason)]}；fails 非空 → BLOCK。
    输入缺失（contract.yaml / stories.yaml 不在位 / 解析失败）→ raise FileNotFoundError / ValueError
    （CLI 主入口捕获后 exit 2）。
    """
    contract_path = artifact_root / "contract.yaml"
    stories_path = artifact_root / "stories.yaml"
    if not contract_path.exists():
        raise FileNotFoundError(f"contract.yaml 不在位：{contract_path}")
    if not stories_path.exists():
        raise FileNotFoundError(f"stories.yaml 不在位：{stories_path}")

    contract_text = contract_path.read_text(encoding="utf-8")
    stories_text = stories_path.read_text(encoding="utf-8")

    parse_design_points = _load_parse_design_points()
    points = parse_design_points(contract_text)
    story_ids = load_story_ids(stories_text)
    story_goals = load_story_goals(stories_text)  # 校验 5 数据源：story_id → goal 文本。
    acc_test_ids = load_acceptance_test_ids(contract_text)
    raw_field_names = load_raw_dp_field_names(contract_text)

    fails: list[tuple] = []

    # ── 校验 6（先做·全局字段集）：contract design_point 字段集 == 门禁 parser 识别字段 ──
    # 原始字段名集出现门禁不消费 + 非注释 desc 的未知字段 → fail（含 token·与校验 1 黑名单互补）。
    unknown_fields = raw_field_names - _ALLOWED_DP_FIELDS
    for fld in sorted(unknown_fields):
        if fld == "token":
            fails.append(("__schema__", f"词表外字段 token（门禁 parser 不消费·W22 断裂源）"))
        else:
            fails.append(("__schema__", f"门禁 parser 不识别的未知字段 {fld}（字段集偏离正本）"))

    # ── 校验 1（救死代码·全局）：缺 id 的 design_point item（parse_design_points 已过滤掉
    #    无 id 脏数据 → 下方 `for p in points` 里的点必有 id·原「缺 id」分支收不到 → 这里在
    #    过滤前数原始 item）──
    missing_id_count = count_design_point_items_missing_id(contract_text)
    if missing_id_count > 0:
        fails.append(("__schema__",
                      f"{missing_id_count} 个 design_point 缺 id（被 parser 静默吞·须每点带 id）"))

    for p in points:
        pid = p.get("id", "?")
        # ── 校验 1：三键完整（grep 键存在 + 值非空·无 token）──
        if "grep" not in p:
            fails.append((pid, "缺 grep"))
        elif not p.get("grep", "").strip():
            # grep 键在但值空串：`if grep:` 会短路跳过泛词校验·空锚 ship 阶段 check_a 必 miss。
            fails.append((pid, "grep 值为空（空锚·ship 阶段 check_a 必 miss·须填真锚）"))
        if "token" in p:
            fails.append((pid, "词表外字段 token"))

        grep = p.get("grep", "")
        # ── 校验 2：grep 非泛词（GENERIC 黑名单 + 最短长度 + W26-S2 P10 连写长串·空串已在校验 1 报）──
        if grep.strip():
            if grep.strip() in GENERIC:
                fails.append((pid, f"grep 泛词 {grep}（满天飞·ship 阶段命中率虚高假绿）"))
            elif len(grep.strip()) < _GREP_MIN_LEN:
                fails.append((pid, f"grep 过短 {grep!r}（< {_GREP_MIN_LEN}·泛锚启发式）"))
            elif _grep_anchor_too_long(grep):
                # W26-S2 P10：grep 锚多 token 连写长串（≥3 空白分隔 token）→ ship 阶段 check_a grep
                #   整串字面量必 miss（假绿）·planner 须拆成单 token 锚（一 DP 一具体符号）。
                fails.append((pid,
                              f"grep 锚连写长串 {grep!r}（{len(grep.split())} 个 token 连写·"
                              f"ship 阶段 check_a grep 整串必 miss·须拆单 token 锚·P10）"))

        # ── 校验 4：story 闭环（design_point 必声明 story 字段 + story ∈ stories.yaml 定义集）──
        story = p.get("story")
        if story is None:
            # 缺 story 字段：design_point 必闭环到 story（旧实现 `is not None` 短路豁免 → 破闭环）。
            fails.append((pid, "缺 story 字段（design_point 必闭环到 story·禁悬空）"))
        elif story not in story_ids:
            fails.append((pid, f"story 悬空引用 {story}（不在 stories.yaml 定义集）"))

        # ── 校验 5：改名锚交付态（改名/删除类 Story 锚 == 交付态新名·禁旧名标记）──
        #    数据源 = design_point.story → 该 story 的 goal 文本（goal 含改名语义 → 判改名类）。
        #    ⚠️ round2 治根：不读 pid（真实 id 如 W23-S1-DP1 绝不含改名字面 → 从 id 取 = 死检查）。
        #    边界：仅校验「锚命名含旧名标记 ≈ 是否==交付态新名」命名一致性·不验文件存在（D8 鸡生蛋）·
        #    完备命中验证由 ship 阶段 check_a 兜底（详见模块 docstring「check 5 边界」段）。
        goal_text = story_goals.get(story, "") if story is not None else ""
        is_rename = any(mk in goal_text.lower() or mk in goal_text for mk in _RENAME_MARKERS)
        if is_rename:
            anchor_text = f"{grep} {p.get('file', '')}"
            # W25-S7-DP6 词边界修复：英文 old 走 \bold\b·中文旧名标记 substring（见 _anchor_has_old_marker）
            if _anchor_has_old_marker(anchor_text):
                fails.append((pid, "改名/删除类锚指旧名（须指交付态新名·D4/D8）"))

    # ── 校验 3：test_id 格式（acceptance.test_id 形如 test_*）──
    for tid in acc_test_ids:
        if not re.match(r"^test_\w+$", tid):
            fails.append((tid, f"test_id 非 test_*（pytest 约定·{tid}）"))

    return {"passed": not fails, "fails": fails}


def _persist_check_output(artifact_root: Path, lines: list) -> None:
    """W27-S5（DP4·AC-S5-3）：机制层结果落盘 {artifact_root}/planner-review/planner-check-{date}.txt。

    与语义层评审报告同目录（planner-review/·去点·Mac/Obsidian/Finder 可见）·内容 = console
    输出原文（stdout/stderr 同源·原始输出可追溯·呼应 artifact-layout「交付物一律落盘」协议条款）。
    同日重跑覆盖同名文件（幂等·留最新一次结论）。

    fail-soft：落盘失败（目录被占位/无写权限等）只告警 stderr·不抛不改校验结论与退出码
    （落盘是可追溯增益·不是新故障面）。
    """
    out_dir = Path(artifact_root) / "planner-review"
    out_file = out_dir / f"planner-check-{_dt.date.today().isoformat()}.txt"
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as e:
        print(f"[qiyi-planner-check] 结果落盘失败（不影响校验结论）：{e}", file=sys.stderr)


def main(argv: list[str]) -> int:
    """CLI 主入口：exit 0 pass / exit 1 BLOCK / exit 2 输入错误。

    W27-S5（DP4）：console 行为照旧（PASS→stdout / BLOCK 明细→stderr）+ 同源原文落盘
    planner-review/planner-check-{date}.txt（exit 2 输入错误时 artifact_root 本身不可用·不落盘）。
    """
    artifact_root = Path(argv[1]) if len(argv) > 1 else Path("dev")
    try:
        result = check_planner_output(artifact_root)
    except (FileNotFoundError, ValueError, OSError) as e:
        print(f"[qiyi-planner-check] 输入错误：{e}", file=sys.stderr)
        return 2
    if result["passed"]:
        pass_line = "[qiyi-planner-check] PASS · 6 项静态校验全过 → 可 dispatch 语义层"
        print(pass_line)
        _persist_check_output(artifact_root, [pass_line])
        return 0
    block_lines = [
        f"[qiyi-planner-check] BLOCK · {len(result['fails'])} 项 fail（planner 必须重产·不准写 planner-done.ini）："
    ]
    block_lines.extend(f"  - {marker}: {reason}" for marker, reason in result["fails"])
    for ln in block_lines:
        print(ln, file=sys.stderr)
    _persist_check_output(artifact_root, block_lines)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
