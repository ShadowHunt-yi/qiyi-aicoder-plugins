#!/usr/bin/env python3
"""qiyi-ship-gate · evaluator-agent ship 门禁 4 项硬检查 hook (v0.3).

精简版（随 qiyi-aicoder-env 发布集分发，自包含可独立运行）。
  门禁规则权威源见 qiyi-aicoder-env skill 内部设计文档（发布集不含内部链接）。

4 项硬检查：
  a. 设计 grep 命中率 ≥ 95% —— 读 contract.yaml design_points 按 story 过滤；
     有 file 字段定点搜该文件 substring（H7：file 字段定点搜原文）；
     无 file 字段递归全扫 + 排除清单（H3：file 字段缺失输出 warning 提示 Planner 补）
     （tests/ / .git/ / .evidence/ / .review/ / node_modules/ / contract.yaml 自身 / 二进制）
  b. 业务证据 3 件齐 —— subagent-share/{story_id}/generator/evidence/ 至少 3 份非空证据
     （W17-S3 / D8 由 .evidence/{story_id}/ 迁入 dev/ 收敛结构）；
     排除 .stale 后缀 + _stale/ 子目录陈旧证据 + .gitkeep / .placeholder 占位（H4）
  c. 测试无浅断言 —— 按 story 过滤路径：优先 tests/{story}/ 子目录、回退
     tests/test_{story}_*.py；皆无视为 passed=True + samples.reason=no_tests_for_story；
     冲突时优先子目录 + samples.conflict_reported 报告（H5）；
     .py 用 ast 浅断言识别（含 D1-C BoolOp or-断言识别 type=or_choice）、
     非 .py 后缀正则回退
  d. Code Review 3 路 pass —— subagent-share/{story_id}/reviewer/*.json verdict 词表常量
     驱动（W17-S3 / D9 由 .review/{story_id}/ 迁入 dev/ 收敛结构），
     VALID_VERDICTS = ("approved", "changes_requested")；非词表值 fail；
     跨 round 同 route 多 json 按 os.path.getmtime 取最新（不重复计数）

  全过 → decision=approved（自动 push 放行）
  任一失败 → decision=needs_ceo（推 CEO 兜底卡，附明细）

v0.3 变更（W15-S4 · RFC v0.3.1 §2.2.2-§2.2.5 评审通过 2026-05-25）：
  - H3 check_a 加 file 字段缺失警告（design_point 无 file 时 warnings.file_field_missing）
  - H4 check_b 排除 .gitkeep / .placeholder 占位空文件（不计入 evidence 3 件）
  - H5 check_c story 子目录与命名匹配冲突时优先子目录 + conflict_reported 报告
  - H6 verdict 词表常量化 VALID_VERDICTS + APPROVED_VERDICT 三处引用同源（D1-G 联动）
  - H7 EVALUATOR_PROMPT a 项加 file 字段定点搜原文说明
  - check_d 跨 round 按 os.path.getmtime 取最新 json（同 route 不重复计数）
  - D1-C check_c BoolOp or-断言识别（_is_shallow_assert_ast 加 ast.BoolOp 分支）
  - D1-G K3=A 措辞校准 EVALUATOR_PROMPT d 项含「每 Story Generator 完后 ≤ Evaluator 前合主」
  - 缓解约束 #4 硬约束：--legacy-mode CLI flag（启用退化 v0.2 行为 7 天过渡 ·
    deadline 2026-06-01 进 deprecated warning · W17/W18 撤销）
  - JSON 输出新增 mode 字段（v0.3 / legacy_v0.2）

v0.2 基线变更（飞书 RFC v0.7 2026-05-23 评审通过）：
  - check_a v0.1 占位 → v0.2 可工作算法（FR40 + 决策 8）
  - check_b 加 .stale 后缀 + _stale/ 子目录排除（FR42 + 决策 8）
  - check_c 加 story 过滤 + AST 浅断言识别（FR41）
  - check_d verdict 词表常量驱动 VALID_VERDICTS（FR42 + 决策 8）
  - CLI 双路径 --code-root / --artifact-root（FR43 + NFR13 向后兼容 v0.1 单根）
  - contract.yaml design_points 可选 file 字段（FR44 + NFR14 向后兼容）
  - mini-parser 自实现仅标准库（NFR12 自包含分发）

用法：
  qiyi-ship-gate.py <story_id> --code-root <code> --artifact-root <artifact>
                              [--project-root <single_root>] [--only a|b|c|d]
                              [--legacy-mode]

输出（stdout JSON 单行）：
  {"story_id": "...", "decision": "approved|needs_ceo",
   "checks": {"a": {...}, "b": {...}, "c": {...}, "d": {...}},
   "推 CEO 兜底": bool, "version": "v0.3", "mode": "v0.3|legacy_v0.2"}
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


# d 项 verdict 词表常量驱动（FR42 + 决策 8 + D28 锚 + W15-S4 H6 D1-G 联动）
# 三处引用同源：VALID_VERDICTS / APPROVED_VERDICT 在 check_d / samples / docstring 同源
VALID_VERDICTS = ("approved", "changes_requested")
APPROVED_VERDICT = "approved"
# Reviewer 默认配置路数（codereview / adversarial / edgecase 三路）——check_d 动态阈值的
# 「配置态满路数」基准。主路径阈值 = 实际扫到的启用路数（enabled_paths·从落盘 json 数）；
# review_dir 缺失（一条 json 都没落）时无文件可数 → 报告字段用本配置满路数（非裸字面 3·
# W24-S2 动态阈值同源·与主路径「阈值=启用路数」语义一致·只是缺目录时回退到配置满路数）。
DEFAULT_REVIEWER_PATHS = len(("codereview", "adversarial", "edgecase"))
# 别名引用（H6 三处同源校验 · 同一常量在配置 / 报告 / 算法层三处显式引用）
_VALID_VERDICTS_REF = VALID_VERDICTS  # 配置层 reference
_APPROVED_VERDICT_REF = APPROVED_VERDICT  # 配置层 reference

# check_a 递归全扫排除清单（无 file 字段时回退使用）——「裸名全树排除」语义：
#   集合内每个名字在 os.walk 任意深度遇到即剔除，不下钻。
# W17-S3 round2 / EC-02 修：裸名 "dev" 移出本集合（不再全树排除）。
#   原因：业务项目常有 src/dev、frontend/dev、lib/dev 等深层业务目录，裸名全树排除
#   会静默跳过它们 → check_a 递归全扫漏命中（假阴）。dev/ 收敛结构是「项目根」一级
#   产物（code_root/dev/），故 dev 改为「仅项目根顶层定位排除」，由 _grep_recursive
#   在 os.walk dirpath==code_root 顶层时单独剔除（深层 src/dev 不剔，保业务码可扫）。
#   .evidence / .review 仍裸名全树排除（开发仓自身 P1 现状散落产物双轨兼容）。
RECURSIVE_EXCLUDE_DIRS = {"tests", ".git", ".evidence", ".review", "node_modules"}
# 仅在项目根（code_root）顶层排除的目录名（W17-S3 round2 / EC-02：dev/ 收敛结构唯一落点）
TOP_LEVEL_ONLY_EXCLUDE_DIRS = {"dev"}
# 二进制后缀（粗略识别，不读内容）
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".tar", ".gz",
                   ".bin", ".pyc", ".so", ".dylib", ".dll", ".class", ".jar"}

# H4：check_b 排除占位空文件清单（W15-S4 新增）
EVIDENCE_PLACEHOLDER_FILES = {".gitkeep", ".placeholder"}

# Generator TDD flag 三件命名声明参考（W25-S7 D17·flag 去点 rename）.
#   新名（去点·Mac/Obsidian Finder 可直接浏览）= 交付态目标·新落地一律用新名.
#   ⚠️ 重要澄清（W25-S7 round2 #2 + W26-S2 P6 死常量清理·消除「gate 双认」虚假承诺感）：
#     - 本常量是 flag **命名声明参考**·check_b **不消费**它（check_b 按 evidence 目录件数判定·
#       绝不读 flag 文件名 → 此常量在 gate 内无消费点）.
#     - flag 双认的**真消费方** = checks/qiyi_env_check.py 的 CONVERGE_DEV_NEVER（收编兜底白名单·
#       新名 + 旧名都在·防 flag 被 dev/ 收编移走）·grep flag 名应落到那里验证真双认行为.
#     - 保留本常量作 flag 命名权威声明锚（供 orch-scaffold.sh / agent 提示词 grep 全仓同源对齐·D11）.
#   W26-S2（P6·根因 E·RFC §1.4）：**删点前缀旧名死常量**（原 gate 内点前缀旧名 tuple）——gate 内无
#     消费方（check_b 按目录件数判定不读 flag 名）·点前缀旧名双认的真消费方在 qiyi_env_check.CONVERGE_DEV_NEVER
#     （那里有去点新名 + 点前缀旧名双认）·gate 侧该旧名 tuple 是纯死代码（W25-S7 测试注释亦确证「无消费点」）.
#   ⛔ 不给 check_b 补读 flag 名逻辑（违 §1.9 非目标「不改门禁判定逻辑」）.
GENERATOR_FLAG_NAMES_NEW = ("dev-done.yaml", "unit-pass.yaml", "mock-integration-pass.yaml")
# 命名声明 = 去点新名（W26-S2 P6 删 LEGACY 死常量·点前缀旧名双认真消费方在 CONVERGE_DEV_NEVER）.
GENERATOR_FLAG_NAMES = GENERATOR_FLAG_NAMES_NEW

# 缓解约束 #4：--legacy-mode 7 天过渡 flag deadline
# 2026-06-01 后启用 --legacy-mode 进入 deprecated warning（W17/W18 撤销）
LEGACY_MODE_DEPRECATION_DATE = "2026-06-01"

# 版本标识 v0.3（W15-S4 D1-B/C/F/G + 缓解约束 #4 --legacy-mode）
SHIP_GATE_VERSION = "v0.3"
MODE_V03 = "v0.3"
MODE_LEGACY = "legacy_v0.2"


EVALUATOR_PROMPT = """\
你是 qiyi-ship-gate evaluator-agent (v0.3)。你不替任何人做业务决策，只跑 4 项硬检查。

【硬检查清单】
a. 设计 grep 命中率 ≥ 95%（按 story 过滤 + 定点搜）
   - 输入：{artifact_root}/contract.yaml 的 design_points 列表
   - 算法：按 story 过滤，逐锚处理——有 file 字段则在 {code_root}/{file} 定点搜该
     grep 锚 substring（H7：file 字段定点搜原文，路径必须在 code_root 子树内、
     禁绝对路径、禁 `..` 越界）；无 file 字段则在 {code_root} 递归全扫 + 排除清单
     （tests/ / .git/ / node_modules/ / dev/（W17-S3 收敛结构）/ contract.yaml 自身 / 二进制），
     并输出 samples.warnings 含 file_field_missing 提示 Planner 补齐 file 字段（H3）
   - 通过：命中数 / 总数 ≥ 0.95
b. 业务证据 3 件齐
   - 输入：{artifact_root}/subagent-share/{story_id}/generator/evidence/ 目录
     （W17-S3 / D8 由 .evidence/{story_id}/ 迁入 dev/ 收敛结构）
   - 算法：count 非空文件；排除 .stale 后缀 + _stale/ 子目录陈旧证据 +
     .gitkeep / .placeholder 占位空文件（H4，不计入 evidence）
   - 通过：count ≥ 3
c. 测试无浅断言（按 story 过滤路径）
   - 输入：按 story 过滤——优先 {code_root}/tests/{story}/、回退
     {code_root}/tests/test_{story}_*.py；皆无算 passed=True + reason=no_tests_for_story；
     冲突时（子目录与命名匹配同时存在）优先子目录 + samples.conflict_reported 报告（H5）
   - 算法：.py 用 ast 浅断言识别（Assert node 判 ast.Constant 真值 / 字面量恒等 /
     not False / ast.BoolOp `assert X or Y` 二选一断言 type=or_choice，D1-C 新增）；
     非 .py 用正则回退
   - 通过：浅断言数 == 0
d. Code Review 全启用路 pass（verdict 词表常量驱动·默认 3 路）
   - 输入：{artifact_root}/subagent-share/{story_id}/reviewer/*.json
     （W17-S3 / D9 由 .review/{story_id}/ 迁入 dev/ 收敛结构）
   - 算法：verdict 取值仅 approved / changes_requested 合法（VALID_VERDICTS），
     非词表值 samples.unknown_verdict 报错；动态阈值（W24 D6）：approved ≥ 启用路数
     （启用路数 = 扫到路数 − skipped 路·decision=skipped 的被裁剪路不计分母、
     不记 unknown_verdict·启用 0 路即全 skip 不放过）；
     同 route 多 round json 按 mtime 取最新（不重复计数）；
     【流程纪律 K3=A】每 Story Generator 完后 ≤ Evaluator 前合主（W15 D1-G 校准
     v0.1 旧措辞错版），主 agent 在 Evaluator 跑门禁前必须把分支合主、保 ship-gate
     扫描 contract / reviewer / evidence 拿到的是合主后版本
   - 通过：approved == 启用路数（全启用路 approved·skip 路不算）

【输出格式】
单行 JSON：
{"decision": "approved|needs_ceo", "checks": {"a": {...}, "b": {...}, "c": {...}, "d": {...}},
 "推 CEO 兜底": bool, "version": "v0.3", "mode": "v0.3|legacy_v0.2"}

任一不通过 → decision=needs_ceo + 推 CEO 兜底=true，主 agent 推飞书卡片让 CEO 决策。

【模式说明】
- 默认 mode=v0.3：跑全部 W15-S4 新增检查（H3 file_field_missing 警告 / H4 占位排除 /
  H5 冲突报告 / D1-C BoolOp or-断言识别 / check_d 跨 round mtime 取最新）
- --legacy-mode：退化 v0.2 行为（不跑 BoolOp or-断言识别 / 不报 H3 warning /
  不做 check_d 跨 round mtime 取最新）；7 天过渡 deadline 2026-06-01 后进 deprecated
  warning，W17/W18 撤销

【铁律】
- 不替 CEO 做业务决策（只跑机器检查）
- 不为 GREEN 而 GREEN（4 项是硬门槛，不许放水）
- 失败时输出 samples 字段便于 CEO 追因（哪些 grep miss / 哪几个浅断言 / 哪路 review 反对 /
  哪条 verdict 非词表 / VALID_VERDICTS 词表外）
"""


@dataclass
class CheckResult:
    name: str
    passed: bool
    metric: float
    threshold: float
    samples: dict = field(default_factory=dict)
    error: Optional[str] = None


# ─────────────────────────────────────────────────────────────────
# contract mini-parser（FR44 + D26 + NFR12 仅标准库）
# ─────────────────────────────────────────────────────────────────


def parse_design_points(yaml_text: str) -> list[dict]:
    """从 contract.yaml 文本解析 design_points 列表（mini-parser，仅标准库）.

    支持：
      - 含冒号 grep 值（如 'def foo(x: int):'）
      - 含引号 grep 值（如 '"hello"'）
      - 含中文 grep 值（如 '装完 agent 后须重启 CC 方可识别'）
      - 可选 file 字段（NFR14 向后兼容，旧 contract 无 file 字段不报错）

    返回 list[dict]，每条含 id / story / grep / file?（file 可缺）。
    """
    points: list[dict] = []
    in_design = False
    current: Optional[dict] = None

    # 找到 design_points: 段，按缩进识别 list 起止
    for raw_line in yaml_text.splitlines():
        # 去掉行尾换行但保留前导缩进
        line = raw_line.rstrip("\r\n")
        stripped = line.lstrip()

        # 跳过注释行
        if stripped.startswith("#"):
            continue

        # 段落识别：顶格 key（无缩进）= 切换 section
        if line and not line[0].isspace() and ":" in stripped:
            # 顶格 key 出现 → 退出 design_points 段（除非就是 design_points: 本身）
            key = stripped.split(":", 1)[0].strip()
            if key == "design_points":
                in_design = True
                if current is not None:
                    points.append(current)
                    current = None
                continue
            else:
                # 退出 design_points 段，flush 当前 item
                if in_design and current is not None:
                    points.append(current)
                    current = None
                in_design = False
                continue

        if not in_design:
            continue

        # design_points 段内：识别 list item 起始 `  - id: D1`
        # 缩进 2 空格 + `- ` 前缀
        m_item_start = re.match(r"^(\s*)-\s+(.+)$", line)
        if m_item_start:
            indent = m_item_start.group(1)
            rest = m_item_start.group(2)
            # 新 item 起始 → flush 上一条
            if current is not None:
                points.append(current)
            current = {}
            # rest 可能是 `id: D1` 形式（行首字段）
            m_field = re.match(r"^([a-zA-Z_]\w*)\s*:\s*(.*)$", rest)
            if m_field:
                key = m_field.group(1)
                val = m_field.group(2).strip()
                current[key] = _unquote(val)
            continue

        # 续行字段：`    id: D1` / `    grep: 'xxx'` / `    file: foo.py`
        m_field = re.match(r"^(\s+)([a-zA-Z_]\w*)\s*:\s*(.*)$", line)
        if m_field and current is not None:
            key = m_field.group(2)
            val = m_field.group(3).strip()
            current[key] = _unquote(val)

    # flush 最后一条
    if in_design and current is not None:
        points.append(current)

    # 过滤无 id 的脏数据
    return [p for p in points if "id" in p]


def _unquote(val: str) -> str:
    """去掉 yaml 风格的单/双引号包裹（最外层），保留内部内容原样."""
    if len(val) >= 2:
        if (val[0] == "'" and val[-1] == "'") or (val[0] == '"' and val[-1] == '"'):
            return val[1:-1]
    return val


# ─────────────────────────────────────────────────────────────────
# check_a — 设计 grep 命中率（FR40 + D25）
# ─────────────────────────────────────────────────────────────────


def _is_binary_file(path: Path) -> bool:
    """粗略二进制识别：按后缀 + null-byte 嗅探."""
    if path.suffix.lower() in BINARY_SUFFIXES:
        return True
    try:
        with path.open("rb") as f:
            chunk = f.read(2048)
        return b"\x00" in chunk
    except OSError:
        return True


def _grep_in_file(path: Path, needle: str) -> bool:
    """在单文件中找 substring 命中（read_text + str.in）."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    return needle in text


def _grep_recursive(code_root: Path, needle: str,
                    contract_path: Optional[Path] = None) -> bool:
    """递归全扫 + 排除清单：tests/ / .git/ / .evidence/ / .review/ / node_modules/（裸名全树）
    + 项目根顶层 dev/（TOP_LEVEL_ONLY_EXCLUDE_DIRS）+ contract.yaml 自身 / 二进制；
    命中即返回 True.

    W17-S3 round2 / EC-01：contract_self 不再硬编码 code_root/"dev"/"contract.yaml"，
    改由调用方传入的 contract_path 推导（check_a_design_grep 传 artifact_root/"contract.yaml"），
    与 check_a 实读路径同源。这样 artifact_root≠code_root/dev 的单根/业务项目分叉场景下，
    真 contract.yaml 仍被正确识别为自身排除，杜绝无 file 字段 design_point 递归全扫时
    contract 自命中假绿。contract_path=None（向后兼容）时不做 contract_self 排除
    （需排除时调用方显式传路径）。

    W17-S3 round2 / EC-02：dev 从「裸名全树排除」改为「仅项目根顶层排除」。dev/ 收敛结构是
    code_root 一级产物，故仅在 os.walk 当前层 == code_root 顶层时剔除 dev；深层业务目录
    （src/dev、frontend/dev、lib/dev）不剔，保业务码可被递归全扫命中。
    """
    code_root_resolved = code_root.resolve()
    contract_self = contract_path.resolve() if contract_path is not None else None
    for dirpath, dirnames, filenames in os.walk(code_root):
        dp = Path(dirpath)
        # 排除目录：原地剔除 dirnames，os.walk 不再下钻
        # ① 裸名全树排除（任意深度）
        dirnames[:] = [d for d in dirnames if d not in RECURSIVE_EXCLUDE_DIRS]
        # ② 项目根顶层定位排除（EC-02：仅 code_root 顶层剔 dev，深层 src/dev 保留）
        if dp.resolve() == code_root_resolved:
            dirnames[:] = [d for d in dirnames
                           if d not in TOP_LEVEL_ONLY_EXCLUDE_DIRS]
        for fn in filenames:
            f = dp / fn
            if contract_self is not None:
                try:
                    if f.resolve() == contract_self:
                        continue
                except OSError:
                    pass
            if _is_binary_file(f):
                continue
            if _grep_in_file(f, needle):
                return True
    return False


def check_a_design_grep(story_id: str, code_root: Path, artifact_root: Path,
                        legacy_mode: bool = False) -> CheckResult:
    """a. 设计 grep 命中率 ≥ 95%（v0.3 加 H3 file_field_missing warning）.

    算法：
      1. 读 {artifact_root}/contract.yaml mini-parse 出 design_points
      2. 按 story_id 过滤
      3. 逐锚处理：有 file 字段定点搜 {code_root}/{file}（H7）；无 file 递归全扫 +
         排除清单 + 输出 H3 warning（仅 v0.3 模式 · legacy 不报）
      4. 命中率 = 命中数 / 总数；≥ 0.95 → passed
    """
    contract_path = artifact_root / "contract.yaml"
    if not contract_path.exists():
        return CheckResult(
            name="a_design_grep", passed=False, metric=0.0, threshold=0.95,
            samples={"reason": "contract_yaml_missing",
                     "expected_path": str(contract_path),
                     "warnings": []},
        )
    try:
        text = contract_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        return CheckResult(
            name="a_design_grep", passed=False, metric=0.0, threshold=0.95,
            samples={"reason": "contract_yaml_unreadable", "error": str(e),
                     "warnings": []},
        )

    all_points = parse_design_points(text)
    story_points = [p for p in all_points if p.get("story") == story_id]

    # Round 2 修复 H2 (路 3 high)：当前 story 零 design_point → fail-closed
    if not story_points:
        return CheckResult(
            name="a_design_grep", passed=False, metric=0.0, threshold=0.95,
            samples={"reason": "no_design_points_for_story", "story": story_id,
                     "total_in_contract": len(all_points),
                     "warnings": []},
        )

    hits = 0
    miss_samples: list[dict] = []
    warnings: list[dict] = []  # H3：file 字段缺失警告 list
    # Round 2 修复 H1 (路 2/3 high)：file 字段越权防护——
    code_root_resolved = code_root.resolve()
    for p in story_points:
        grep = p.get("grep", "")
        file_field = p.get("file", "")
        if not grep:
            miss_samples.append({"id": p.get("id"), "reason": "empty_grep"})
            continue
        if file_field:
            # 安全校验①：file 字段必须是 code_root 内相对路径，禁绝对路径
            if Path(file_field).is_absolute():
                miss_samples.append({
                    "id": p.get("id"), "grep": grep, "file": file_field,
                    "reason": "absolute_file_forbidden",
                })
                continue
            # 安全校验②：resolve 后必须在 code_root 子树内（防 `..` 越界）
            try:
                resolved = (code_root / file_field).resolve()
                resolved.relative_to(code_root_resolved)
            except (ValueError, OSError):
                miss_samples.append({
                    "id": p.get("id"), "grep": grep, "file": file_field,
                    "reason": "file_path_outside_code_root",
                })
                continue
            target = resolved
            if not target.exists():
                miss_samples.append({
                    "id": p.get("id"), "grep": grep, "file": file_field,
                    "reason": "file_missing",
                })
                continue
            if _grep_in_file(target, grep):
                hits += 1
            else:
                miss_samples.append({
                    "id": p.get("id"), "grep": grep, "file": file_field,
                    "reason": "no_hit_in_file",
                })
        else:
            # H3：file 字段缺失 → v0.3 默认输出 warning（不阻塞，仅提示 Planner 补）；
            # legacy_mode 退化 v0.2 不报警
            if not legacy_mode:
                warnings.append({
                    "id": p.get("id"),
                    "grep": grep,
                    "reason": "file_field_missing",
                    "hint": "Planner 应补齐 file 字段以启用 H7 定点搜（H3 W15-S4）",
                })
            # EC-01：contract_self 排除路径与 check_a 实读 contract 同源——
            # 传 contract_path（= artifact_root/"contract.yaml"，见函数顶 contract_path 局部），
            # 不再硬编码 code_root/"dev"/"contract.yaml"（artifact_root≠code_root/dev 时分叉假绿）
            if _grep_recursive(code_root, grep, contract_path):
                hits += 1
            else:
                miss_samples.append({
                    "id": p.get("id"), "grep": grep, "file": "",
                    "reason": "no_hit_in_recursive",
                })

    total = len(story_points)
    hit_rate = hits / total if total else 1.0
    passed = hit_rate >= 0.95
    return CheckResult(
        name="a_design_grep", passed=passed, metric=hit_rate, threshold=0.95,
        samples={
            "hit_rate": hit_rate,
            "hits": hits,
            "total": total,
            "story": story_id,
            "miss": miss_samples[:10],
            "warnings": warnings[:20],  # H3 W15-S4：file_field_missing list
        },
    )


# ─────────────────────────────────────────────────────────────────
# check_b — 业务证据 3 件齐（FR42 + D31 .stale 排除）
# ─────────────────────────────────────────────────────────────────


def check_b_evidence(story_id: str, code_root: Path, artifact_root: Path,
                     legacy_mode: bool = False) -> CheckResult:
    """b. 业务证据 3 件齐 + .stale 后缀 + _stale/ 子目录排除 +
    .gitkeep / .placeholder 占位文件排除（v0.3 H4）.

    H4：.gitkeep / .placeholder 占位文件（无论空或非空）一律不计入 evidence 3 件；
    legacy_mode 下退化 v0.2 仅排除 .stale。

    W17-S3 / D4A / D8：业务证据目录由现状 {artifact_root}/.evidence/{story_id}/ 迁到
    {artifact_root}/subagent-share/{story_id}/generator/evidence/（subagent-share 协同层
    按 Story × agent 隔离）；不再读旧 .evidence/{story_id}/ 路径（fail-closed 无回退）。
    """
    evidence_dir = artifact_root / "subagent-share" / story_id / "generator" / "evidence"
    if not evidence_dir.exists():
        return CheckResult(
            name="b_evidence", passed=False, metric=0, threshold=3,
            samples={"reason": "evidence_dir_missing",
                     "expected_path": str(evidence_dir),
                     "excluded_stale": [],
                     "excluded_placeholders": []},
        )
    files: list[Path] = []
    excluded_stale: list[str] = []
    excluded_placeholders: list[str] = []  # H4 W15-S4
    for p in evidence_dir.iterdir():
        if p.is_dir():
            # _stale/ 子目录整体排除（D31）
            if p.name.endswith("_stale") or p.name == "_stale":
                for sub in p.rglob("*"):
                    if sub.is_file():
                        excluded_stale.append(str(sub.relative_to(evidence_dir)))
            continue
        if p.is_file():
            # H4 W15-S4：.gitkeep / .placeholder 占位（无论空非空）一律排除（v0.3）
            if (not legacy_mode) and p.name in EVIDENCE_PLACEHOLDER_FILES:
                excluded_placeholders.append(p.name)
                continue
            # 空文件不计入（v0.2 基线）
            if p.stat().st_size == 0:
                continue
            # .stale 后缀排除（D31）
            if p.suffix.lower() == ".stale" or p.name.endswith(".stale"):
                excluded_stale.append(p.name)
                continue
            files.append(p)
    return CheckResult(
        name="b_evidence", passed=len(files) >= 3, metric=len(files), threshold=3,
        samples={"files": [p.name for p in files],
                 "evidence_dir": str(evidence_dir),
                 "excluded_stale": excluded_stale,
                 "excluded_placeholders": excluded_placeholders},
    )


# ─────────────────────────────────────────────────────────────────
# check_c — 测试无浅断言（FR41 + story 过滤 + AST 识别）
# ─────────────────────────────────────────────────────────────────


# 非 .py 后缀的浅断言正则回退
_SHALLOW_REGEX_PATTERNS = [
    re.compile(r"^\s*assert\s+True\s*(#.*)?$"),
    re.compile(r"^\s*assert\s+(?:not\s+False|not\s+None|.+\s+is\s+not\s+None)\s*(#.*)?$"),
    re.compile(r"^\s*assert\s+1\s*==\s*1"),
    re.compile(r"^\s*assert\s+.+\s*==\s*.+\s*#\s*TODO", re.IGNORECASE),
]


def _is_shallow_assert_ast(node: ast.Assert, *,
                           include_or_choice: bool = True,
                           var_source_kind: dict | None = None) -> tuple[bool, str]:
    """判断 ast.Assert 节点是否浅断言，返回 (is_shallow, type_tag).

    浅断言定义：
      - `assert True` / `assert 1` 等 ast.Constant 真值常量 → shallow_constant
      - `assert 1 == 1` / `assert "x" == "x"` 字面量恒等比较 → shallow_literal_compare
      - `assert not False` / `assert not None` → shallow_not_constant
      - `assert x is not None`（无业务语义的存在性检查）→ shallow_is_not_none
      - `assert X or Y` ast.BoolOp(or) 二选一断言（W15-S4 D1-C）→ or_choice
        （当 include_or_choice=True 时启用；legacy_mode 下传 False 退化 v0.2）
      - `assert "literal" in src_var`（源码字面量子串）→ shallow_source_substring
        （W26-S2 P12·见下方源码文本变量白名单）

    var_source_kind（W26-S2 round3 B2·DP5 完善）：可选 `{变量名: "source"|"doc"|"unknown"}`
    映射（由 `_build_var_source_kind_map` 据文件 AST 预扫描得出·区分断言变量来源是源码还是文档）。
    传入时·`shallow_source_substring` 只对**源码来源**（.py read_text / inspect.getsource）的子串
    断言判浅；**文档来源**（.md/.txt/.rst read_text）的子串断言**放行**——文档无可执行行为·子串
    验证是文档型 DP 的唯一可行验收·非浅断言（DP5 desc 本意「**源码**字面量子串」）。不传时维持原
    行为（向后兼容·DP5 单节点 AST 调用不受影响）。

    返回 ("", "") 形式的 False 等价值意为非浅断言。
    """
    test = node.test
    # assert True / assert 1 等 ast.Constant
    if isinstance(test, ast.Constant):
        return True, "shallow_constant"
    # assert not False / not None
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        if isinstance(test.operand, ast.Constant):
            return True, "shallow_not_constant"
    # assert x is not None
    if isinstance(test, ast.Compare):
        # 全部为字面量比较：assert 1 == 1
        if isinstance(test.left, ast.Constant) and all(
            isinstance(c, ast.Constant) for c in test.comparators
        ):
            return True, "shallow_literal_compare"
        # is not None
        for op, comp in zip(test.ops, test.comparators):
            if (isinstance(op, ast.IsNot)
                    and isinstance(comp, ast.Constant) and comp.value is None):
                return True, "shallow_is_not_none"
    # W15-S4 D1-C：ast.BoolOp(or) → assert X or Y 二选一断言
    # 注意 ast.And 不命中（and 是合取，不是二选一弱化）；仅 ast.Or 命中
    if include_or_choice and isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
        return True, "or_choice"
    # W26-S2（P12·根因 B·RFC §1.4）：源码字面量子串存在性浅断言——
    #   `assert "PACK_RETIRED" in src_text`（字面量字符串 in 源码文本变量）只验「源码文本包含某
    #   字符串」·不验真实运行行为（如改名是否真生效·函数是否真返回正确值）→ 浅断言（check_c AST
    #   原抓不到·W25 审计 P12 实证·「文档说改名了·机器上没真改」三方矛盾的根因之一）。
    #   判据：ast.Compare·op=In·左 = 字符串字面量 Constant·右 = **源码文本语义变量名**
    #   （src/source/src_text/source_text/content/file_content/code/text_content 等明确指代「读出的
    #   源码 / 文件文本」的命名）。⚠️ 关键边界（防误伤 W15-S4 反误报 `'hello' in text`）：只匹配
    #   **源码文本语义变量名白名单**·普通变量（text/name/data·运行时值的成员检查）放行；变量 in 变量
    #   （`name in valid_names`·真实成员检查）不命中；字面量 in 字面量已由上方 shallow_literal_compare 兜。
    if isinstance(test, ast.Compare):
        for op, comp in zip(test.ops, test.comparators):
            if isinstance(op, ast.In):
                left = test.left
                if (isinstance(left, ast.Constant) and isinstance(left.value, str)
                        and isinstance(comp, ast.Name)):
                    # W26-S2 round3 B2（DP5 完善）：区分断言变量来源是源码还是文档。
                    #   优先用 var_source_kind 精确映射（据本文件 AST 预扫断言变量赋值来源的文件
                    #   扩展名得出）——文档来源（.md/.txt/.rst）子串断言放行（文档无可执行行为·
                    #   子串验证是文档型 DP 唯一可行验收·非浅断言）；源码来源（.py/getsource）判浅。
                    #   映射缺该变量时回退原变量名白名单启发式（向后兼容·DP5 单节点调用不受影响）。
                    kind = None
                    if var_source_kind is not None:
                        kind = var_source_kind.get(comp.id)
                    if kind == "doc":
                        # 文档来源：放行（不判浅）
                        continue
                    if kind == "source":
                        return True, "shallow_source_substring"
                    # 无精确映射（kind 为 None/unknown）：回退源码文本变量名白名单启发式
                    if _is_source_text_var_name(comp.id):
                        return True, "shallow_source_substring"
    return False, ""


# P12 源码文本语义变量名白名单（启发式·只对「读源码 / 文件文本」命名的变量上的字面量子串断言判浅·
#   防误伤普通 in 成员检查如 `'hello' in text`·W15-S4 反误报测试边界）。
_SOURCE_TEXT_VAR_TOKENS = ("src", "source", "content", "code")
# 精确白名单（变量名 == 这些·或含上述 token 但排除纯 text·text 太泛被 W15-S4 用作普通变量）。
_SOURCE_TEXT_VAR_EXACT = {
    "src", "source", "src_text", "source_text", "src_code", "source_code",
    "content", "file_content", "code", "code_text", "text_content",
    "src_content", "file_text", "module_src", "module_source",
}


def _is_source_text_var_name(name: str) -> bool:
    """P12 启发式：变量名是否「源码 / 文件文本」语义（如 src_text / source / file_content）.

    判据（防误伤 W15-S4 `'hello' in text` 普通成员检查·只对明确指代「读出的源码文本」的变量判浅）：
      - 精确白名单命中（src_text/source/file_content 等·见 _SOURCE_TEXT_VAR_EXACT）→ True；
      - 含 src_/source_/_src/_source/_content 等源码文本词缀（如 gate_src/contract_source）→ True。
    普通变量名（text/name/data/valid_names）→ False（放行·真实成员检查不误报）。
    """
    if name in _SOURCE_TEXT_VAR_EXACT:
        return True
    lower = name.lower()
    # 含明确源码文本词缀（src_/_src/source_/_source/_content/_code 边界·非纯 text）
    for tok in _SOURCE_TEXT_VAR_TOKENS:
        if lower.startswith(tok + "_") or lower.endswith("_" + tok) or lower == tok:
            return True
    return False


# W26-S2 round3 B2：文档类 / 源码类文件扩展名（区分断言变量来源·DP5 完善）。
#   文档类后缀的 read_text() 来源 → 子串断言放行（文档无可执行行为·子串验证是唯一可行验收）；
#   源码类后缀 / inspect.getsource → 子串断言判浅（DP5 本意「源码字面量子串」）。
_DOC_SOURCE_EXTS = {".md", ".markdown", ".txt", ".rst", ".text"}
_CODE_SOURCE_EXTS = {".py", ".pyi"}


def _extract_path_literal_strs(value: ast.AST) -> list[str]:
    """从赋值右侧表达式里提取所有字符串字面量原文（用于判扩展名 + 路径段·如 'tests/...'）.

    扫整棵子树的字符串 Constant·返回原文列表（保留路径段·供 `tests/` 测试结构型判断）。
    """
    out: list[str] = []
    for sub in ast.walk(value):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            out.append(sub.value)
    return out


def _extract_path_literal_exts(value: ast.AST) -> set[str]:
    """从赋值右侧表达式里提取所有路径字符串字面量的文件扩展名（小写·含点·如 {'.md'}）.

    用于追 `PATHVAR = ROOT / 'qiyi-evaluator.md'` 这类定义里的扩展名。扫整棵子树的字符串
    Constant·取末段含点的扩展名（'foo.md' → '.md'·'foo' → 跳过）。
    """
    exts: set[str] = set()
    for s in _extract_path_literal_strs(value):
        dot = s.rfind(".")
        # 末段扩展名：点后非空、点不在首位、不含路径分隔（避免误把 'a.b/c' 当扩展名）
        if 0 < dot < len(s) - 1 and "/" not in s[dot:] and "\\" not in s[dot:]:
            exts.add(s[dot:].lower())
    return exts


# W26-S2 round3 续完（DP5「源码」=生产代码）：测试结构型路径段——路径在 `tests/` 段下且后缀 .py 的
#   read_text 来源 = 验「测试代码怎么写」（如哨兵函数是否存在）·非生产源码·子串断言放行（与文档型同
#   等·DP5 本意只拦生产 .py 浅断言）。
# M1③（W27-S2 DP12·治子串误判 bug）：判据从「子串含 'tests/'」改**逐段比较**——路径段 == 'tests'
#   才认定（原 :714 子串 markers 匹配把 mytests/ integration_tests/ 等形似目录误判测试结构型 →
#   生产 .py 子串断言被误放行假阴）。


def _path_literals_in_tests_dir(value: ast.AST) -> bool:
    """赋值右侧路径字面量是否指向 tests/ 目录下（测试结构型·放行判据·M1③ 逐段比较）.

    追 `PATHVAR = ROOT / "tests" / "W21-S6" / "test_x.py"`（分段）或内联整串
    `Path('a/tests/W21-S6/test_x.py')`——任一字符串字面量按 / 与 \\ 切分后**存在
    完整等于 'tests' 的路径段** → True（M1③·DP12）。
    ⛔ 子串不算：'a/mytests/b.py' / 'integration_tests/x.py' 的段是 mytests /
    integration_tests ≠ tests → False（形似子串目录不误判）。
    """
    for s in _extract_path_literal_strs(value):
        for seg in re.split(r"[/\\]", s):
            if seg.lower() == "tests":
                return True
    return False


def _exts_to_source_kind(exts: set[str]) -> str:
    """扩展名集合 → 来源类型（doc/source/unknown·DP5 round3 B2）."""
    if exts & _DOC_SOURCE_EXTS and not (exts & _CODE_SOURCE_EXTS):
        return "doc"
    if exts & _CODE_SOURCE_EXTS:
        return "source"
    return "unknown"


class _FuncParentChains(ast.NodeVisitor):
    """round2 #D（M1① 回归边界）：记录每个函数节点的 enclosing 函数父链（外→内·不含自身）.

    复用 _ScopeWalker 同款「作用域栈」NodeVisitor 结构：入函数压栈·出函数弹栈·访问到
    函数节点时快照当前栈 = 该函数的 enclosing 函数链（模块 tree 不入链·module 层由
    `_collect_pathvar_meta` 恒先吸收）。供三层链查找：self → enclosing 函数链 → module。
    """

    def __init__(self):
        self._stack: list = []
        self.chains: dict[int, tuple] = {}

    def _visit_func(self, node):
        self.chains[id(node)] = tuple(self._stack)
        self._stack.append(node)
        self.generic_visit(node)
        self._stack.pop()

    visit_FunctionDef = _visit_func
    visit_AsyncFunctionDef = _visit_func


def _collect_pathvar_meta(tree: ast.AST, scope_node: "ast.AST | None" = None) -> dict:
    """收集「路径变量名 → {exts, in_tests}」（M1①·W27-S2 DP10 按作用域隔离）.

    M1①（治 W26 实证 tmp_path 同名假阳 BLOCK）：原「全树收集不按作用域隔离」是 bug 靶——
    跨函数同名路径变量（test_a 的 target=.md vs test_b 的 target=.py）后绑覆盖前绑 →
    test_a 的文档子串断言被误判 source 假阳。

    round2 #D（M1① 回归边界·治「外层函数局部路径变量 + 嵌套 def 内裸名 read_text」假阳）：
    可见性从两层（模块级 + 当前作用域直属）升**三层链**（对齐 Python LEGB 闭包可见性）——
      - **模块级**路径定义对所有函数作用域可见（恒先吸收·`_iter_direct_assigns(tree.body)`
        任意深度跳嵌套 def·不被函数内同名定义污染）；
      - **enclosing 函数链**（`_FuncParentChains` 记录·外→内逐层吸收）：嵌套 def 经闭包
        看见外层函数局部路径变量（原两层可见性缺此层 → 变量缺映射 → 文档断言假阳 BLOCK）；
      - **self**（scope_node 直属）最后吸收 → 后吸收覆盖先吸收 = 最近作用域优先；
      - 兄弟函数不在链上 → 仍隔离不串（M1① 原目标保持）；
      - `scope_node=None` 维持全树收集（向后兼容·单赋值场景）。
    in_tests = 该路径是否指向 tests/ 目录（测试结构型放行判据·M1③ 逐段比较）。
    """
    meta: dict[str, dict] = {}

    def _absorb(assign_iter) -> None:
        for node in assign_iter:
            if not isinstance(node, ast.Assign):
                continue
            exts = _extract_path_literal_exts(node.value)
            in_tests = _path_literals_in_tests_dir(node.value)
            if exts or in_tests:
                for tgt in node.targets:
                    if isinstance(tgt, ast.Name):
                        meta[tgt.id] = {"exts": exts, "in_tests": in_tests}

    if scope_node is None:
        # 向后兼容：全树收集（旧行为·外部单赋值场景调用）
        _absorb(ast.walk(tree))
        return meta
    # 三层链吸收（round2 #D）：module → enclosing 函数链（外→内）→ self·
    # 链序吸收 = 后吸收覆盖先吸收 = 最近作用域优先（LEGB 闭包可见性·兄弟函数不在链上不串）。
    _absorb(_iter_direct_assigns(getattr(tree, "body", [])))
    if scope_node is not tree:
        walker = _FuncParentChains()
        walker.visit(tree)
        for enclosing in walker.chains.get(id(scope_node), ()):
            _absorb(_iter_direct_assigns(getattr(enclosing, "body", [])))
        _absorb(_iter_direct_assigns(getattr(scope_node, "body", [])))
    return meta


def _assign_call_source_kind(val: ast.AST, pathvar_meta: dict) -> str | None:
    """判单个赋值右侧（Call）的来源类型：inspect.getsource→source·X.read_text→看 X 路径元信息.

    tests/ 下 .py（测试结构型·验测试代码怎么写）→ "doc"（放行·DP5「源码」=生产代码）。
    """
    if not isinstance(val, ast.Call):
        return None
    func = val.func
    # inspect.getsource(...) → 源码（读生产函数源码语义）
    if isinstance(func, ast.Attribute) and func.attr == "getsource":
        return "source"
    # X.read_text(...) → 看 X 来源
    if isinstance(func, ast.Attribute) and func.attr == "read_text":
        recv = func.value
        if isinstance(recv, ast.Name) and recv.id in pathvar_meta:
            m = pathvar_meta[recv.id]
            # tests/ 下 .py → 测试结构型放行（doc）；否则按扩展名判
            if m["in_tests"] and (m["exts"] & _CODE_SOURCE_EXTS):
                return "doc"
            return _exts_to_source_kind(m["exts"])
        # 内联路径表达式（如 (A / 'tests' / 'foo.py').read_text()）→ 直接提取
        inline_exts = _extract_path_literal_exts(recv)
        inline_tests = _path_literals_in_tests_dir(recv)
        if inline_tests and (inline_exts & _CODE_SOURCE_EXTS):
            return "doc"
        return _exts_to_source_kind(inline_exts) if inline_exts else "unknown"
    return None


def _build_var_source_kind_map(tree: ast.AST, scope_node: ast.AST | None = None) -> dict:
    """据 AST 建「变量名 → 来源类型」映射：{name: "source"|"doc"|"unknown"}（W26-S2 B2 + round3 续）.

    用于 check_c 区分 `assert "literal" in var` 里 var 的来源是源码还是文档：
      - `var = inspect.getsource(...)`            → "source"（读源码语义）
      - `var = X.read_text(...)`（X = 路径变量）  → 追 X 定义里的路径字面量：
            文档类后缀（.md/.txt/.rst…）→ "doc"；tests/ 下 .py（测试结构型）→ "doc"（放行）；
            生产源码类后缀（.py/.pyi·非 tests/）→ "source"；其它/解析不出 → "unknown"
      - `var = (A / 'foo.md').read_text(...)`（内联路径）→ 直接看内联字面量

    ⚠️ round3 续完（作用域感知·治真 bug）：read_text/getsource 的赋值来源判定**按作用域隔离**——
       `scope_node` 给定时只扫该作用域**直属**的 Assign（不下钻嵌套函数），避免跨函数同名变量
       （如多个测试函数各 `src = X.read_text()`·X 扩展名不同）互相覆盖（原 ast.walk 拍平作用域致
       .md src 被后续 .py src 覆盖判 source）。`scope_node=None` 时维持全树扫（向后兼容·单赋值场景）。
       路径变量定义（PATHVAR = ...）M1①（W27-S2 DP10 + round2 #D）按作用域**三层链**查找——
       self → enclosing 函数链 → module（最近作用域优先·LEGB 闭包可见性·兄弟函数隔离不串）
       ·不再全树拍平（治 tmp_path 同名假阳 BLOCK + 嵌套 def 用外层路径变量缺映射假阳）。
    """
    pathvar_meta = _collect_pathvar_meta(tree, scope_node=scope_node)
    scope = scope_node if scope_node is not None else tree
    # 直属作用域的 Assign（scope_node 给定时不下钻嵌套 FunctionDef·作用域隔离）
    var_kind: dict[str, str] = {}
    body = getattr(scope, "body", [])
    walk_nodes = ast.walk(scope) if scope_node is None else _iter_direct_assigns(body)
    for node in walk_nodes:
        if not isinstance(node, ast.Assign):
            continue
        kind = _assign_call_source_kind(node.value, pathvar_meta)
        if kind is not None:
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    var_kind[tgt.id] = kind  # 后绑覆盖前绑（同作用域内最近赋值语义）
    return var_kind


class _DirectAssignCollector(ast.NodeVisitor):
    """M1②（W27-S2 DP11）：作用域直属 Assign 收集器——NodeVisitor **任意深度**跳嵌套 def.

    原 bug 靶：`_iter_direct_assigns` 只在 stmt 顶层跳 FunctionDef·非 def 语句用 ast.walk
    下钻 → with/for/if 等控制块**内**的嵌套 def 的 Assign 混进外层作用域（后绑 .py 覆盖外层
    .md → 外层文档断言假阳）。NodeVisitor 化后嵌套 FunctionDef/AsyncFunctionDef 在**任意
    深度**一律不下钻（独立作用域·其内同名变量不污染外层判定）。
    """

    def __init__(self):
        self.assigns: list = []

    def visit_FunctionDef(self, node):  # noqa: N802（ast.NodeVisitor 命名约定）
        return  # 嵌套 def = 独立作用域·任意深度一律不下钻

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Assign(self, node):  # noqa: N802
        self.assigns.append(node)
        self.generic_visit(node)


def _iter_direct_assigns(body: list):
    """遍历某作用域 body 直属 Assign（含 with/for/if 等控制块内·但不下钻嵌套 def·作用域隔离）.

    M1②（DP11）：嵌套 FunctionDef/AsyncFunctionDef 是独立作用域·用 `_DirectAssignCollector`
    (NodeVisitor) 在**任意深度**跳过（其内同名变量不污染外层作用域判定·≥2 层嵌套不漏不串）。
    """
    for stmt in body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue  # 嵌套函数 = 独立作用域·不下钻
        collector = _DirectAssignCollector()
        collector.visit(stmt)
        yield from collector.assigns


def _scan_shallow_asserts_py(path: Path, *,
                             include_or_choice: bool = True) -> list[dict]:
    """用 ast 扫单 .py 文件，返回浅断言命中列表.

    include_or_choice=False 时退化 v0.2 行为（不识别 or_choice）.

    W26-S2 round3 续（作用域感知）：按作用域分别建变量来源映射——模块顶层 + 每个 FunctionDef
    各持一份 var_source_kind（共享全树路径定义·但 read_text/getsource 赋值按作用域隔离不互相覆盖）。
    """
    try:
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text)
    except (OSError, UnicodeDecodeError, SyntaxError):
        return []
    lines = text.splitlines()
    hits: list[dict] = []

    # 作用域感知：维护「最内层 enclosing FunctionDef 栈」遍历·每个 Assert 用其最内层函数作用域
    # 的 var_source_kind 判定恰好一次（不跨作用域覆盖·内层同名变量不被外层污染·反之亦然）。
    # var_kind 按作用域节点缓存（同一函数体多个 Assert 复用一份映射·不重复构建）。
    kind_cache: dict[int, dict] = {}

    def _kind_for(scope_node: ast.AST) -> dict:
        key = id(scope_node)
        if key not in kind_cache:
            kind_cache[key] = _build_var_source_kind_map(tree, scope_node=scope_node)
        return kind_cache[key]

    class _ScopeWalker(ast.NodeVisitor):
        def __init__(self):
            # 作用域栈：栈底 = 模块 tree·入函数压栈·出函数弹栈
            self._scopes: list[ast.AST] = [tree]

        def _visit_scope(self, node):
            self._scopes.append(node)
            self.generic_visit(node)
            self._scopes.pop()

        visit_FunctionDef = _visit_scope
        visit_AsyncFunctionDef = _visit_scope

        def visit_Assert(self, node):
            var_kind = _kind_for(self._scopes[-1])  # 最内层作用域映射
            is_shallow, type_tag = _is_shallow_assert_ast(
                node, include_or_choice=include_or_choice, var_source_kind=var_kind)
            if is_shallow:
                snippet = ""
                if 1 <= node.lineno <= len(lines):
                    snippet = lines[node.lineno - 1].strip()
                hits.append({
                    "file": path.name, "line": node.lineno,
                    "type": type_tag, "snippet": snippet[:200],
                })
            self.generic_visit(node)

    _ScopeWalker().visit(tree)
    return hits


def _scan_shallow_asserts_regex(path: Path) -> list[dict]:
    """非 .py 后缀用正则回退识别浅断言."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for pat in _SHALLOW_REGEX_PATTERNS:
            if pat.match(line):
                hits.append({"file": path.name, "line": lineno, "snippet": line.strip()})
                break
    return hits


def _collect_story_test_files(code_root: Path, story_id: str) -> tuple[list[Path], str, list[str]]:
    """收集 story 相关测试文件 + 命中 scope + 冲突报告.

    顺序（W15-S4 H5）：
      1. tests/{story_id}/ 子目录优先 → scope = tests/{story_id}/
         若同时存在命名匹配（tests/test_{story}_*.py）→ 报告 conflict_reported（不进入扫描）
      2. 回退 tests/test_{story_id_lower}_*.py 命名匹配 → scope = tests/test_{story}_*.py
      3. 皆无 → ([], "", [])
    返回 (test_files, scope, conflict_reported_list).
    """
    tests_dir = code_root / "tests"
    if not tests_dir.exists():
        return [], "", []
    conflict_reported: list[str] = []
    # 1. tests/{story}/ 子目录优先
    story_dir = tests_dir / story_id
    if story_dir.exists() and story_dir.is_dir():
        files = [p for p in story_dir.rglob("test_*") if p.is_file()]
        # H5 W15-S4：同时存在命名匹配 → 报告冲突
        pattern_prefix = f"test_{story_id.lower()}_"
        named_matches = [
            p for p in tests_dir.iterdir()
            if p.is_file() and p.name.lower().startswith(pattern_prefix)
        ]
        if named_matches:
            conflict_reported = [
                f"conflict_reported: tests/{story_id}/ (subdir, used) "
                f"vs tests/{p.name} (naming-match, ignored)"
                for p in named_matches
            ]
        return files, f"tests/{story_id}/", conflict_reported
    # 2. 回退命名匹配 test_{story}_*.py（大小写不敏感）
    pattern_prefix = f"test_{story_id.lower()}_"
    matched = [
        p for p in tests_dir.iterdir()
        if p.is_file() and p.name.lower().startswith(pattern_prefix)
    ]
    if matched:
        return matched, f"tests/test_{story_id}_*.py", []
    return [], "", []


def check_c_no_shallow_assert(story_id: str, code_root: Path, artifact_root: Path,
                              legacy_mode: bool = False) -> CheckResult:
    """c. 测试无浅断言（v0.3 加 D1-C BoolOp or-断言识别 + H5 冲突报告）.

    皆无对应测试 → passed=True + samples.reason=no_tests_for_story（免误伤无测试 story）。
    legacy_mode=True 退化 v0.2：不识别 or_choice。
    """
    test_files, scope, conflict_reported = _collect_story_test_files(code_root, story_id)
    if not test_files:
        return CheckResult(
            name="c_shallow_assert", passed=True, metric=0, threshold=0,
            samples={"reason": "no_tests_for_story", "story": story_id, "scope": "",
                     "conflict_reported": conflict_reported},
        )

    include_or_choice = not legacy_mode  # W15-S4 D1-C：legacy 下退化不识别 or
    hits: list[dict] = []
    for f in test_files:
        if f.suffix == ".py":
            hits.extend(_scan_shallow_asserts_py(f, include_or_choice=include_or_choice))
        else:
            hits.extend(_scan_shallow_asserts_regex(f))

    passed = len(hits) == 0
    return CheckResult(
        name="c_shallow_assert", passed=passed, metric=len(hits), threshold=0,
        samples={
            "reason": "ok" if passed else "shallow_assert",
            "scope": scope,
            "hits": hits[:10],
            "total_hits": len(hits),
            "files_scanned": [str(f.name) for f in test_files],
            "conflict_reported": conflict_reported,  # H5 W15-S4
        },
    )


# ─────────────────────────────────────────────────────────────────
# check_d — Code Review 3 路 pass（FR42 + D28 词表常量）
# ─────────────────────────────────────────────────────────────────


def check_d_review_pass(story_id: str, code_root: Path, artifact_root: Path,
                        legacy_mode: bool = False) -> CheckResult:
    """d. Code Review 3 路 pass（v0.3 加跨 round mtime 取最新 · 同 route 不重复计数）.

    词表三处引用同源（H6 W15-S4 D1-G 联动）：
      ① VALID_VERDICTS 元组定义
      ② check_d 算法判定（verdict in VALID_VERDICTS / verdict == APPROVED_VERDICT）
      ③ samples.valid_verdicts 输出（list(VALID_VERDICTS)）

    legacy_mode 退化 v0.2：不做跨 round mtime 取最新（同 v0.2 全扫所有 json）.

    W17-S3 / D4A / D9：Review 3 路目录由现状 {artifact_root}/.review/{story_id}/ 迁到
    {artifact_root}/subagent-share/{story_id}/reviewer/（subagent-share 协同层 reviewer
    子位，3 路 findings.json 落此）；不再读旧 .review/{story_id}/ 路径（fail-closed 无回退）。
    """
    review_dir = artifact_root / "subagent-share" / story_id / "reviewer"
    if not review_dir.exists():
        # W24-S2（D6 配套·round2）：threshold 报告字段由裸字面 3 改 DEFAULT_REVIEWER_PATHS
        #   配置满路数（与主路径「阈值=启用路数」动态语义一致·缺目录无文件可数 → 回退配置满路数）。
        return CheckResult(
            name="d_review_pass", passed=False, metric=0, threshold=DEFAULT_REVIEWER_PATHS,
            samples={"reason": "review_dir_missing",
                     "expected_path": str(review_dir),
                     "review_files": [],
                     "valid_verdicts": list(VALID_VERDICTS),
                     "approved_verdict_const": APPROVED_VERDICT},
        )
    all_review_files = sorted(review_dir.glob("*.json"))

    # W15-S4：跨 round 按 mtime_ns 取最新（每 route 仅保留最新 json）
    # route 推断：若 json 内含 route 字段用之；否则用文件名去掉 _roundN 后缀
    #
    # EDGE-W15-03（W15-R3 修）：mtime_ns 纳秒粒度替代 os.path.getmtime 浮点秒级；
    #   tie-break 加 round 数字大者优先（HFS+/NFS 同秒落两 round json 时不吞新 verdict）.
    mtime_selected_latest: list[str] = []
    if not legacy_mode:
        latest_by_route: dict[str, Path] = {}
        for rf in all_review_files:
            try:
                data = json.loads(rf.read_text(encoding="utf-8"))
                route_key = data.get("route") or _route_from_filename(rf.name)
            except (OSError, json.JSONDecodeError):
                route_key = _route_from_filename(rf.name)
            if not route_key:
                route_key = rf.stem  # 兜底用文件 stem
            existing = latest_by_route.get(route_key)
            if existing is None:
                latest_by_route[route_key] = rf
            else:
                # 取「mtime_ns 大；mtime_ns 相等时 round 数大」者为新（EDGE-W15-03 修）
                rf_key = (rf.stat().st_mtime_ns, _round_number_from_filename(rf.name))
                ex_key = (existing.stat().st_mtime_ns, _round_number_from_filename(existing.name))
                if rf_key > ex_key:
                    latest_by_route[route_key] = rf
                    mtime_selected_latest.append(
                        f"route={route_key}: {rf.name} (newer) over {existing.name}"
                    )
                else:
                    mtime_selected_latest.append(
                        f"route={route_key}: {existing.name} (kept) over {rf.name}"
                    )
        review_files = sorted(latest_by_route.values())
    else:
        review_files = all_review_files

    # W24-S2（D6）：动态阈值——阈值由固定 3 改为「启用路数」。
    #   启用路数（enabled_paths·分母）= 总路数 - skip 路数（decision=skipped 的被裁剪路）。
    #   skip 路（{"decision":"skipped"}·reviewer_paths.*=false 裁剪）不计入分母、不记 unknown_verdict
    #   （W23 复盘：业务项目裁路后旧固定阈值 3 凑不齐假 fail / skipped 当词表外假 fail）。
    #   词表外 verdict（非 skipped 的非法值）仍报 unknown_verdict fail（护栏不变）。
    approved = 0
    skipped = 0
    findings_summary: list[dict] = []
    has_unknown = False
    for rf in review_files:
        try:
            data = json.loads(rf.read_text(encoding="utf-8"))
            decision_raw = data.get("decision")
            decision = decision_raw.lower() if isinstance(decision_raw, str) else ""
            # skip 路（decision=skipped）：不计分母、不记 unknown_verdict（D6·DP8）。
            if decision == "skipped":
                skipped += 1
                findings_summary.append({
                    "file": rf.name,
                    "decision": "skipped",
                    "agent": data.get("route") or data.get("agent") or "unknown",
                })
                continue
            verdict_raw = (data.get("verdict") or data.get("status") or "")
            verdict = verdict_raw.lower() if isinstance(verdict_raw, str) else ""
            entry: dict = {
                "file": rf.name,
                "verdict": verdict,
                "agent": data.get("route") or data.get("agent") or "unknown",
            }
            # 引用②：算法判定同源引用 VALID_VERDICTS / APPROVED_VERDICT
            if verdict == APPROVED_VERDICT:
                approved += 1
            elif verdict in VALID_VERDICTS:
                pass  # changes_requested 合法但非通过
            else:
                entry["unknown_verdict"] = verdict_raw
                has_unknown = True
            findings_summary.append(entry)
        except (OSError, json.JSONDecodeError) as e:
            findings_summary.append({"file": rf.name, "error": str(e)})
            has_unknown = True

    # 启用路数（动态阈值分母）= 扫到的路数 - skip 路数。
    enabled_paths = len(review_files) - skipped
    # 动态阈值：approved >= 启用路数（全启用路 approved 才通过）；
    #   启用 0 路（全 skip）不放过（无人评审·enabled_paths>=1 前置）。
    passed = (enabled_paths >= 1) and (approved >= enabled_paths) and (not has_unknown)
    return CheckResult(
        name="d_review_pass", passed=passed, metric=approved, threshold=enabled_paths,
        samples={"review_files": findings_summary,
                 "approved_count": approved,
                 # W24-S2（D6）：启用路数（动态阈值分母）+ skip 路数（不计分母·可观测）。
                 "enabled_paths": enabled_paths,
                 "skipped_count": skipped,
                 # 引用③：samples 输出同源引用
                 "valid_verdicts": list(VALID_VERDICTS),
                 "approved_verdict_const": APPROVED_VERDICT,
                 "mtime_selected_latest": mtime_selected_latest[:10],
                 "total_files_scanned": len(all_review_files),
                 "files_after_dedup": len(review_files)},
    )


def _route_from_filename(name: str) -> str:
    """从 review json 文件名推断 route key（去 _roundN / .json 后缀）.

    例：path1_round1.json → path1 ；path1_round2.json → path1.
    """
    stem = name[:-5] if name.endswith(".json") else name
    # 剥 _roundN 后缀（最末位）
    m = re.match(r"^(.+)_round\d+$", stem)
    if m:
        return m.group(1)
    return stem


def _round_number_from_filename(name: str) -> int:
    """从 review json 文件名解析 round 数字（_round\\d+）→ int.

    例：path1_round1.json → 1 ；path1_round2.json → 2 ；path2.json → 0（无 round 后缀）.

    EDGE-W15-03（W15-R3）：HFS+/NFS 同秒落 round1/round2 json 时 tie-break by round 数大者.
    """
    stem = name[:-5] if name.endswith(".json") else name
    m = re.match(r"^.+_round(\d+)$", stem)
    if m:
        return int(m.group(1))
    return 0


# ─────────────────────────────────────────────────────────────────
# 编排
# ─────────────────────────────────────────────────────────────────


CHECK_REGISTRY = {
    "a": check_a_design_grep,
    "b": check_b_evidence,
    "c": check_c_no_shallow_assert,
    "d": check_d_review_pass,
}


def _legacy_mode_deprecation_warning() -> Optional[str]:
    """检测 --legacy-mode 是否已跨 deadline → 返回 warning 字符串或 None.

    deadline LEGACY_MODE_DEPRECATION_DATE 2026-06-01 后启用本 flag 时输出 warning.
    """
    from datetime import date
    try:
        deadline = date.fromisoformat(LEGACY_MODE_DEPRECATION_DATE)
    except ValueError:
        return None
    today = date.today()
    if today >= deadline:
        return (
            f"WARNING: --legacy-mode 已于 {LEGACY_MODE_DEPRECATION_DATE} 进入 deprecated 期，"
            f"W17/W18 将撤销本 flag（当前日期 {today.isoformat()}）"
        )
    return None


def run_gate(story_id: str, code_root: Path, artifact_root: Path,
             only: Optional[str] = None, *,
             legacy_mode: bool = False) -> dict:
    """跑门禁 4 项 + 输出 v0.3 JSON.

    legacy_mode=True：退化 v0.2 行为（不跑 BoolOp / 不报 H3 / 不 mtime 取最新）.
    """
    checks_to_run = [only] if only else list(CHECK_REGISTRY.keys())
    results: dict[str, dict] = {}
    for key in checks_to_run:
        fn = CHECK_REGISTRY[key]
        results[key] = asdict(fn(story_id, code_root, artifact_root,
                                 legacy_mode=legacy_mode))
    all_passed = all(results[k]["passed"] for k in results)
    payload: dict = {
        "story_id": story_id,
        "code_root": str(code_root),
        "artifact_root": str(artifact_root),
        "checks": results,
        "decision": "approved" if all_passed else "needs_ceo",
        "推 CEO 兜底": not all_passed,
        "evaluator_prompt_chars": len(EVALUATOR_PROMPT),
        "version": SHIP_GATE_VERSION,
        "mode": MODE_LEGACY if legacy_mode else MODE_V03,
    }
    if legacy_mode:
        dep_warn = _legacy_mode_deprecation_warning()
        if dep_warn:
            payload["legacy_mode_deprecation_warning"] = dep_warn
    return payload


def build_parser() -> argparse.ArgumentParser:
    """构造 ship-gate argparse parser（抽出便于测 --artifact-root default 契约 · W17-S2）.

    W17-S2 / D5：--artifact-root 默认值由现状 None/cwd 硬切为 "dev"（D2A 不留兼容
    shim）——开发治理产物（contract.yaml / 证据 / review）统一收进 dev/.显式传值
    仍覆盖默认；自举（仅传 --project-root）走单根分支不受默认影响（见 main 解析）.
    """
    parser = argparse.ArgumentParser(
        description="qiyi-ship-gate · evaluator-agent ship 门禁 4 项硬检查 (v0.3)",
    )
    parser.add_argument("story_id", nargs="?", default=None, help="Story ID, e.g. W14")
    # 双路径化（FR43 + NFR13 向后兼容 v0.1 单根）
    parser.add_argument("--code-root", type=Path, default=None,
                        help="prod 代码 / tests / 模板 / SKILL.md 所在根（默认 cwd）")
    # W17-S2 / D5：默认硬切 dev/（contract design_point D5 锚 default="dev"）
    parser.add_argument("--artifact-root", type=Path, default="dev",
                        help="contract.yaml / 证据 / review 所在根（W17-S2 默认 dev/）")
    parser.add_argument("--project-root", type=Path, default=None,
                        help="v0.1 单根兼容；与 --code-root / --artifact-root 二选一")
    parser.add_argument("--only", choices=list(CHECK_REGISTRY.keys()),
                        help="Run a single check only")
    parser.add_argument("--print-prompt", action="store_true",
                        help="Print EVALUATOR_PROMPT and exit (for claude -p --system-prompt piping)")
    # 缓解约束 #4：--legacy-mode 7 天过渡 flag（W15-S4）
    parser.add_argument("--legacy-mode", action="store_true",
                        help=(f"退化 v0.2 行为（不跑 BoolOp / 不报 H3 / 不 mtime 取最新）；"
                              f"7 天过渡 deadline {LEGACY_MODE_DEPRECATION_DATE} 后进 deprecated warning"))
    return parser


# W17-S2 / D5：--artifact-root 默认值（D2A 硬切 dev/）；解析侧用它判定是否「用户显式传」
DEFAULT_ARTIFACT_ROOT = "dev"


def _artifact_root_passed_explicitly(argv: Optional[list[str]]) -> bool:
    """判定用户是否在命令行显式传了 --artifact-root（W17-S2 / D5）.

    argparse `type=Path` 会把字符串默认值 "dev" 也强制转成 Path，故不能靠
    isinstance 区分「默认」vs「显式」；改为扫 argv token（含 `--artifact-root=x`
    与 `--artifact-root x` 两种写法）.argv 为 None 时取 sys.argv[1:].
    """
    tokens = sys.argv[1:] if argv is None else argv
    for tok in tokens:
        if tok == "--artifact-root" or tok.startswith("--artifact-root="):
            return True
    return False


# W26-S2（P5·DR3=A·RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §1.4）：门禁 artifact-root per-W 恒 fail 治根。
#   现状（W25 per-W 隔离后）：工件落 dev/{W}/·门禁默认 --artifact-root=dev（顶层）→ per-W 场景下
#   {artifact_root}/contract.yaml = dev/contract.yaml 不存在 → 恒 file_missing 假 fail（Orchestrator
#   每次须记得手传 --artifact-root dev/{W}·漏传即 fail·W25 自身脚手架复发）。
#   DR3=A 治根：未显式传 --artifact-root 时，代码级**自动探测** artifact_root——读项目根
#   rfc-approved.ini（W27-S5 去点新名·兼容双认旧名 .rfc-approved）的 STORY=W{n} 字段 →
#   推 dev/{W}（消 Orchestrator 手传遗漏）。
_W_ID_RE = re.compile(r"W\d+")


def autodetect_artifact_root(project_root: Path) -> Path:
    """P5/DR3：据项目根 rfc-approved.ini STORY=W{n} 自动探测 per-W artifact_root（dev/{W}）.

    读 {project_root}/rfc-approved.ini 的 STORY= 字段（单 Story 周期 gate·CLAUDE.md 明文绑项目根）→
    若值匹配 ^W\\d+$（W 命名空间专属·D5 铁律）→ 推 dev/{W}（per-W 隔离落点）。

    W27-S5（DR8=A）兼容双认：去点改名 .rfc-approved → rfc-approved.ini。presence 优先——
    先认新名·新名不在位才回退旧名 .rfc-approved（存量项目不破坏·不串读旧名内容）·新落地一律写新名。

    两名皆缺 / 缺 STORY / 值非法（路径穿越 ../ / 子任务后缀 / 非 W 前缀）→ fail-soft 回退
    dev/ 根（DEFAULT_ARTIFACT_ROOT·不抛·与现状默认对齐·防陈旧 gate 标记取错 W + 路径逃逸）。

    W27-S5 round2（与 heal 侧 read_active_w 同构）：
      A 损坏字节 fail-soft——文件存 GBK/二进制时 UnicodeDecodeError 原只捕 OSError 会穿透崩
        gate（W27-S2 M2 同型债）→ 捕获扩 (OSError, UnicodeDecodeError)（本文件既有 M2 风格）；
      B 双名并存 stderr 提示——presence 优先静默忽略旧名是调试黑洞 → 并存时告警一行
        （写 stderr·gate stdout 是门禁 JSON 绝不可混入·单名在位不告警防噪声）。
    """
    pr = Path(project_root)
    rfc = pr / "rfc-approved.ini"
    legacy = pr / ".rfc-approved"
    fallback = pr / DEFAULT_ARTIFACT_ROOT
    if rfc.is_file():
        if legacy.is_file():
            # round2-B：双名并存提示（仍按 presence 优先读新名·行为不变·只补可见性）
            print("⚠️ 检测到 rfc-approved.ini 与 .rfc-approved 并存·已用新名·建议清旧名",
                  file=sys.stderr)
    else:
        rfc = legacy
    if not rfc.is_file():
        return fallback
    try:
        text = rfc.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        # round2-A：损坏字节不穿透·fail-soft 回退 dev/ 根（与两名皆缺同路径）
        return fallback
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("STORY="):
            w = stripped[len("STORY="):].strip()
            # ^W\d+$ 校验：拒绝路径穿越 / 子任务后缀 / 非 W 前缀 / 裸 W（fail-soft 回退 dev/ 根）
            if _W_ID_RE.fullmatch(w):
                return pr / DEFAULT_ARTIFACT_ROOT / w
            return fallback
    return fallback


# W26-S2（P22·DR4=A·RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb §1.4）：sprint-status 状态机推进。
#   现状（W25 实证）：sprint-status.yaml 各 Story status 全程停 planned·从未推进（Deployer ship 后
#   没机制推 shipped → 迭代状态与实际脱节）。DR4=A：Deployer + orch-scaffold 脚本 ship 时同步推
#   {artifact_root}/sprint-status.yaml 对应 story 的 status → shipped（治全程停 planned）。
_SPRINT_STATUS_VALID = ("planned", "in_progress", "dev_done", "gated", "reviewed", "shipped")


def advance_sprint_status(artifact_root: Path, story_id: str, new_status: str) -> bool:
    """P22/DR4：推进 {artifact_root}/sprint-status.yaml 中指定 story 的 status（ship 时推 shipped）.

    mini-parser（stdlib only·与 planner-check load_story_ids 同款行级匹配·不引 yaml 依赖·与 gate
    零外部依赖纪律一致）：逐行找 `  - id: {story_id}` 列表项·把该项块内的 `status:` 行改 new_status·
    **只推目标 story·不碰其它 story 状态**（per-story 精确推进）。
      - sprint-status.yaml 不存在 / story_id 不在 / new_status 非法 → 返回 False（fail-soft·不抛·不写）；
      - 成功推进 → 写回 + 返回 True。
    """
    if new_status not in _SPRINT_STATUS_VALID:
        return False
    sprint_file = Path(artifact_root) / "sprint-status.yaml"
    if not sprint_file.is_file():
        return False
    try:
        text = sprint_file.read_text(encoding="utf-8")
    except OSError:
        return False
    lines = text.splitlines(keepends=False)
    out = []
    in_target = False
    changed = False
    id_re = re.compile(r"^\s*-\s+id\s*:\s*(.+?)\s*$")
    status_re = re.compile(r"^(\s*)status\s*:\s*\S+\s*$")
    for line in lines:
        m_id = id_re.match(line)
        if m_id:
            sid = m_id.group(1).strip().strip('"').strip("'")
            in_target = (sid == story_id)  # 进入新 list item·只目标 story 推进
            out.append(line)
            continue
        if in_target:
            m_status = status_re.match(line)
            if m_status:
                indent = m_status.group(1)
                out.append(f"{indent}status: {new_status}")
                changed = True
                in_target = False  # 推完目标 story 的 status·后续行不再改
                continue
        out.append(line)
    if not changed:
        return False
    trailing = "\n" if text.endswith("\n") else ""
    sprint_file.write_text("\n".join(out) + trailing, encoding="utf-8")
    return True


def main(argv: Optional[list[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.print_prompt:
        try:
            sys.stdout.write(EVALUATOR_PROMPT)
        except UnicodeEncodeError:
            import io
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
            sys.stdout.write(EVALUATOR_PROMPT)
        return 0

    # W17-S2 / D5：判定 --artifact-root 是否被用户显式传（区分 argparse 默认 "dev"）。
    # 扫 argv token 而非 isinstance——argparse type=Path 会把默认 "dev" 也转 Path。
    artifact_root_explicit = _artifact_root_passed_explicitly(argv)
    # 默认值规范成 Path（兜底到 dev/ 相对 code_root）
    default_artifact_root = Path(DEFAULT_ARTIFACT_ROOT)

    # 路径解析优先级（W17-S2 调整）：
    #   显式双路径 > --project-root 单根（自举）> 默认 dev/（D2A 硬切，不再 cwd 兜底）
    if (args.code_root is None and not artifact_root_explicit
            and args.project_root is not None):
        # 自举单根分支：仅传 --project-root（不显式给 code/artifact）→ code=artifact=proj
        # （不受 --artifact-root default="dev" 改动影响；W17 自己门禁靠显式 --project-root）
        code_root = args.project_root
        artifact_root = args.project_root
    else:
        code_root = args.code_root or args.project_root or Path(os.getcwd())
        if artifact_root_explicit:
            artifact_root = args.artifact_root
        elif args.project_root is not None:
            artifact_root = args.project_root
        else:
            # W26-S2（P5·DR3）：未显式传 --artifact-root 且无 --project-root → 自动探测 per-W
            #   artifact_root（读 code_root/rfc-approved.ini——W27-S5 双认旧名 .rfc-approved——
            #   STORY=W{n} → dev/{W}·消 Orchestrator 手传遗漏·per-W 恒 fail 治根）。
            #   autodetect 两名皆缺/非法 W → fail-soft 回退 dev/ 根（与原默认对齐）。
            artifact_root = autodetect_artifact_root(code_root)

    if not code_root.exists():
        sys.stderr.write(f"code-root not found: {code_root}\n")
        return 2
    if not artifact_root.exists():
        sys.stderr.write(f"artifact-root not found: {artifact_root}\n")
        return 2

    # --legacy-mode deadline warning 输出到 stderr（不污染 stdout JSON）
    if args.legacy_mode:
        dep_warn = _legacy_mode_deprecation_warning()
        if dep_warn:
            sys.stderr.write(dep_warn + "\n")

    result = run_gate(args.story_id, code_root, artifact_root,
                      only=args.only, legacy_mode=args.legacy_mode)
    sys.stdout.write(json.dumps(result, ensure_ascii=False))
    sys.stdout.write("\n")
    return 0 if result["decision"] == "approved" else 1


if __name__ == "__main__":
    sys.exit(main())
