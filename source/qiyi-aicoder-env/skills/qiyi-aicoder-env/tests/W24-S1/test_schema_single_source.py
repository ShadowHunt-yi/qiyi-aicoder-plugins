"""W24-S1（D1 + D3）— contract design_point 字段「单一正本」一致性测试。

机械绑 contract.yaml design_points::W24-S1-DP3（test_contract_schema_single_source）
+ uat/W24-S1.md AC-S1-1/2/3/4。

治根目标（W22/W23 契约断裂复盘）：qiyi-planner.md 模板曾把 design_point 字段名写成
`token`，与正本 templates/pack/contract.tmpl.yaml（id + grep，file 可选，story 必填）
+ 门禁 qiyi-ship-gate.py check_a 消费字段（id/grep/file/story）三方分叉，导致 planner
产出门禁读不懂的 contract。本测试把「正本字段集 == planner 措辞 == 门禁消费字段」钉成
机器断言，漂移即红。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert（禁浅断言常量）。
路径定位：本 test 在 tests/W24/x.py → parents[2] = skill root（= code-root·UAT §约束）。
"""
from __future__ import annotations

from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[2]
PLANNER_MD = SKILL_ROOT / "templates" / "agents" / "qiyi-planner.md"
CONTRACT_TMPL = SKILL_ROOT / "templates" / "pack" / "contract.tmpl.yaml"
SHIP_GATE = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"
ORCHESTRATOR_MD = SKILL_ROOT / "templates" / "agents" / "qiyi-orchestrator.md"
REVIEWER_MDS = (
    SKILL_ROOT / "templates" / "agents" / "qiyi-reviewer-codereview.md",
    SKILL_ROOT / "templates" / "agents" / "qiyi-reviewer-adversarial.md",
    SKILL_ROOT / "templates" / "agents" / "qiyi-reviewer-edgecase.md",
)

# 正本字段集 == 门禁 check_a 消费字段（W23 约定·与 UAT AC-S1-4 同源）。
_GATE_CONSUMED_FIELDS = ("id", "grep", "file", "story")

# W24-S2（D2/D7）正本词表 —— 三路 reviewer 模板 / 门禁 / orchestrator 单一正本对齐基准。
#   verdict 正本 = 门禁 VALID_VERDICTS（approved / changes_requested·无 approved_with_findings）。
_VERDICT_VOCAB = ("approved", "changes_requested")
#   severity 正本（D7）= critical / high / medium / low。
_SEVERITY_VOCAB = ("critical", "high", "medium", "low")
#   blocking 线（D7 归一线）= {critical, high} → changes_requested。
_BLOCKING_SEVERITIES = ("critical", "high")
# verdict 词表外历史值（W23 假 fail 源·三路模板 + 门禁均不得再持作合法 verdict 取值）。
_FORBIDDEN_VERDICT = "approved_with_findings"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_contract_schema_single_source():
    """AC-S1-1/2/3/4：planner 措辞正本对齐（黑名单禁 token + 白名单含 id/grep）
    + 正本字段集 == 门禁 check_a 消费字段（id/grep/file/story 均在 gate 出现）。"""
    planner = _read(PLANNER_MD)
    tmpl = _read(CONTRACT_TMPL)
    gate = _read(SHIP_GATE)

    # AC-S1-1：planner L14 交付态新措辞命中（design_points(id + grep + 可选 file)）。
    assert "design_points(id + grep + 可选 file)" in planner

    # AC-S1-2：黑名单——planner 不得再有 token 作 design_point 字段名（W22 断裂源根除）。
    # 「作字段名」= 出现在字段位置的形式（design_points(token) / (token) / token:）；
    # 不裸禁字符串 token——「禁用 token」的反向声明本身合法持有该词作禁令对象（自指悖论排除）。
    assert "design_points(token)" not in planner
    assert "(token)" not in planner
    assert "token:" not in planner

    # AC-S1-3：白名单——planner 必声明正本必填字段 id 与 grep（逐项独立 assert·禁 or）。
    assert "id" in planner
    assert "grep" in planner
    # 反向声明：planner 显式禁用 token 词表外字段（黑名单源头·与一致性测试对齐·DP2 锚）。
    assert "禁用 token" in planner

    # AC-S1-4：正本 contract.tmpl.yaml 必声明 design_point 字段 id + grep（逐项独立 assert）。
    assert "id:" in tmpl
    assert "grep:" in tmpl

    # AC-S1-4：正本字段集 == 门禁 check_a 消费字段（id/grep/file/story 均在 gate 出现·逐项 assert）。
    assert '"id"' in gate
    assert '"grep"' in gate
    assert '"file"' in gate
    assert '"story"' in gate


def test_planner_template_no_token_field():
    """AC-S1-2：planner 模板 token 作 design_point 字段名零残留（黑名单·单独成例与
    一致性测试互补）。逐项独立 assert 各种字段名形式（design_points(token) / (token) /
    token:）；说明性提及「禁用 token」合法保留（反向声明·非字段名用法）。"""
    planner = _read(PLANNER_MD)
    assert "design_points(token)" not in planner
    assert "(token)" not in planner
    assert "token:" not in planner


def test_gate_consumed_fields_each_present():
    """AC-S1-4 细化：门禁 check_a 消费的四字段（id/grep/file/story）逐个在 gate 出现·
    禁 or 二选一·逐项独立 assert（防『任一在即过』遮蔽真分叉）。"""
    gate = _read(SHIP_GATE)
    for field in _GATE_CONSUMED_FIELDS:
        assert f'"{field}"' in gate, f"门禁未消费正本字段 {field}（check_a 契约分叉）"


def test_schema_consistency_in_selftest_registry():
    """AC-S1-5：本一致性校验已登记进 selftest.py 常驻回归集（漂移即红·防再分叉熔断命门）。
    逐项独立断言（禁 or）：
      - selftest.py 含 test_schema_single_source 锚（DP4 grep · 与本测试同语义同源标识）；
      - selftest.py 定义内联校验函数 c_schema_single_source（W17-S3 铁律：零 tests/ 路径依赖）；
      - 该函数已注册进 main 的 checks 常驻清单（真跑·非孤儿）。"""
    selftest = _read(SKILL_ROOT / "selftest.py")
    assert "test_schema_single_source" in selftest
    assert "def c_schema_single_source(" in selftest
    assert "c_schema_single_source()" in selftest


# ====== W24-S2（D2/D7）reviewer verdict / severity 词表「单一正本」一致性 ======


def _gate_valid_verdicts() -> tuple[str, ...]:
    """从门禁源码解析 VALID_VERDICTS 元组（不 import·纯文本结构断言·与 selftest 同口径）。

    门禁定义形如 `VALID_VERDICTS = ("approved", "changes_requested")`。逐词检测每个正本
    verdict 在该定义行命中（避免脆弱的 ast 解析；漂移即红）。返回门禁实际声明的 verdict 集。
    """
    gate = _read(SHIP_GATE)
    declared: list[str] = []
    for line in gate.splitlines():
        if "VALID_VERDICTS" in line and "=" in line and "(" in line:
            for v in _VERDICT_VOCAB:
                if f'"{v}"' in line:
                    declared.append(v)
            break
    return tuple(declared)


def test_three_reviewers_declare_verdict_field():
    """AC-S2-1（DP1/DP2/DP3）：三路 reviewer 模板均声明 verdict 初评字段（仅
    approved / changes_requested）。逐路独立 assert（禁 or 遮蔽某路漏声明）。"""
    for md_path in REVIEWER_MDS:
        text = _read(md_path)
        assert "verdict" in text, f"{md_path.name} 未声明 verdict 字段（D2）"
        assert "approved" in text, f"{md_path.name} 未声明 approved 取值"
        assert "changes_requested" in text, f"{md_path.name} 未声明 changes_requested 取值"


def test_verdict_vocab_single_source():
    """AC-S2-2（DP9）：三路 reviewer 声明的 verdict 取值集 == 门禁 VALID_VERDICTS·
    且无 approved_with_findings 等词表外值；门禁 verdict/status 别名读取覆盖（W23 假 fail 根除）。

    逐项独立 assert（禁 assert X or Y·禁浅断言）：
      - 门禁 VALID_VERDICTS 解析出的集合 == 正本 _VERDICT_VOCAB；
      - 三路模板各自含 approved + changes_requested、各自不含 approved_with_findings；
      - 门禁源码不含 approved_with_findings 作合法 verdict（词表外）；
      - 门禁仍含 verdict/status 别名读取（reviewer json verdict 或 status 字段任一可读·向后兼容）。"""
    gate = _read(SHIP_GATE)
    gate_verdicts = _gate_valid_verdicts()
    # 门禁声明的 verdict 集 == 正本（逐元素 + 集合相等）。
    assert set(gate_verdicts) == set(_VERDICT_VOCAB), \
        f"门禁 VALID_VERDICTS 偏离正本：{gate_verdicts} != {_VERDICT_VOCAB}"
    for v in _VERDICT_VOCAB:
        assert v in gate_verdicts, f"门禁 VALID_VERDICTS 缺正本 verdict {v}"

    # 三路模板各自声明 verdict 集合 == 正本 + 不含词表外值（逐路独立 assert）。
    for md_path in REVIEWER_MDS:
        text = _read(md_path)
        assert "approved" in text, f"{md_path.name} 缺 approved"
        assert "changes_requested" in text, f"{md_path.name} 缺 changes_requested"
        assert _FORBIDDEN_VERDICT not in text, \
            f"{md_path.name} 仍含词表外 verdict {_FORBIDDEN_VERDICT}（W23 假 fail 源·须归一为 approved）"

    # 门禁源码不得把词表外值当合法 verdict 持有（VALID_VERDICTS 定义行外亦不引入）。
    assert _FORBIDDEN_VERDICT not in gate, \
        f"门禁源码含词表外 verdict {_FORBIDDEN_VERDICT}（契约分叉）"

    # 门禁仍保留 verdict/status 别名读取（向后兼容·DP9 显式覆盖点）。
    assert "verdict" in gate
    assert "status" in gate
    assert 'data.get("verdict")' in gate
    assert 'data.get("status")' in gate


def test_severity_vocab_single_source():
    """AC-S2-3/4（DP10/DP4）：三路 reviewer 用的 severity 词表 == 正本
    critical/high/medium/low（无词表外 severity）+ 含归一线 {critical,high}→changes_requested。

    逐项独立 assert（禁 or）：
      - 三路模板各自含 4 个正本 severity（critical/high/medium/low）；
      - 三路模板各自含 blocking 归一线（critical + high → changes_requested 措辞）。"""
    for md_path in REVIEWER_MDS:
        text = _read(md_path)
        for sev in _SEVERITY_VOCAB:
            assert sev in text, f"{md_path.name} 缺正本 severity {sev}（D7）"
        # 归一线：含 blocking severity + changes_requested 措辞（逐路独立 assert）。
        for sev in _BLOCKING_SEVERITIES:
            assert sev in text, f"{md_path.name} 缺 blocking severity {sev}"
        assert "changes_requested" in text, \
            f"{md_path.name} 缺归一线 changes_requested 目标 verdict"
        # 显式归一线标识（{critical,high}→changes_requested·三路同构 DP4 锚）。
        assert "critical / high / medium / low" in text, \
            f"{md_path.name} 缺 severity 正本词表显式声明（DP4 grep 锚）"


def test_reviewer_skip_path_decision_skipped():
    """AC-S2-5（DP5）：三路 reviewer 模板含 skip 落盘约定 {"decision":"skipped"}
    （reviewer_paths 关闭时·D6 配套）。逐路独立 assert。

    ⛔ W15 D1-F（round2）：原 `assert A or B`（带空格 / 紧凑两形式二选一）违逐项独立 assert 铁律 →
    改为「冒号周围空白归一后做单一确定性判据」(`"decision":"skipped"` ⊆ 归一文本)·消 or 遮蔽。"""
    import re as _re
    for md_path in REVIEWER_MDS:
        text = _read(md_path)
        # 把 `"decision"<空白>:<空白>"skipped"` 归一成紧凑形式·单一判据（带空格写法也命中·无 or）。
        normalized = _re.sub(r'"decision"\s*:\s*"skipped"', '"decision":"skipped"', text)
        assert '"decision":"skipped"' in normalized, \
            f"{md_path.name} 缺 skip 落盘 decision=skipped 约定（DP5·空白归一后仍缺）"


def test_reviewer_skip_path_decision_skipped_canonical_token():
    """AC-S2-5 细化（DP5 grep 锚）：三路模板含紧凑形式 "decision":"skipped" 标识
    （contract grep 锚字面命中·与上测试互补·逐路独立 assert）。"""
    for md_path in REVIEWER_MDS:
        text = _read(md_path)
        assert '"decision":"skipped"' in text, \
            f"{md_path.name} 缺 DP5 grep 锚字面 \"decision\":\"skipped\""


def test_orchestrator_triage_overwrites_verdict():
    """AC-S2-6（DP6·D5=B）：qiyi-orchestrator triage 段含「读码核实后覆写 reviewer json
    verdict 为最终值」措辞（reviewer 初评 → triage 覆写 → check_d 读最终值）。

    逐项独立 assert（禁 or）：
      - orchestrator 含「覆写」（DP6 grep 锚）；
      - 含 verdict 措辞；
      - 含「最终值」措辞（覆写目标）。"""
    text = _read(ORCHESTRATOR_MD)
    assert "覆写" in text, "orchestrator triage 段缺『覆写』（DP6 grep 锚·D5=B）"
    assert "verdict" in text, "orchestrator triage 段缺 verdict 措辞"
    assert "最终值" in text, "orchestrator triage 段缺『最终值』措辞（覆写目标）"
