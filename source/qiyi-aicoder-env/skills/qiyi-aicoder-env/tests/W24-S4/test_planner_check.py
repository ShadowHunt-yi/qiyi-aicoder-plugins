"""W24-S4（需求1·D10=C/D11=A/D12=A）— Planner 产出机制层 qiyi-planner-check.py 6 项静态校验。

机械绑 contract.yaml design_points::W24-S4-DP1/DP2/DP6（check_planner_output / GENERIC /
test_planner_check_six_static）+ uat/W24-S4.md AC-S4-1~7。

治根目标：planner 产出与写 planner-done.ini（W27-S5 去点改名·原 .planner-done）之间无机制层
硬卡——曾让 token 字段 / 泛词 grep / test_id 非约定 / story 悬空 / 改名锚填旧名 / 字段集偏离
门禁 parser 一路滑到 ship 阶段才 check_a 假绿/熔断。本测试把 6 项「不依赖代码的静态结构校验」
前移到规划阶段钉成机器断言：任一 fail → exit 1 BLOCK（planner 重产·不准写 planner-done.ini）。

机制层复用 qiyi-ship-gate.parse_design_points 作 design_points 单一正本 parser（别另写）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert（禁浅断言常量）。
路径定位：本 test 在 tests/W24/x.py → parents[2] = skill root（= code-root·UAT §约束）。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PLANNER_CHECK = REPO_ROOT / "templates" / "ship-gate" / "qiyi-planner-check.py"


def _load_planner_check_module():
    """以 worktree templates/ship-gate 为基线动态 import（dogfood 真版本·非 home 副本）。"""
    mod_name = "qiyi_planner_check_w24s4"
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, PLANNER_CHECK)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


CHK = _load_planner_check_module()


# ─────────────────────────────────────────────────────────────────
# 通过态基线 fixture —— 6 校验全过的 artifact_root（contract.yaml + stories.yaml）。
# 各 fail 测试在此基线上注入单点污染，验对应 fails 命中。
# ─────────────────────────────────────────────────────────────────

_GOOD_STORIES = """\
rfc: TESTRFC
stories:
  - id: T-S1
    goal: 第一个 Story
    dep: []
  - id: T-S2
    goal: 第二个 Story
    dep: [T-S1]
"""

_GOOD_CONTRACT = """\
rfc: TESTRFC
scene: S2
code_root: skills/x/

design_points:
  - id: T-S1-DP1
    story: T-S1
    grep: def check_planner_output
    file: templates/ship-gate/qiyi-planner-check.py
  - id: T-S2-DP1
    story: T-S2
    grep: "name: qiyi-planner-reviewer"
    file: templates/agents/qiyi-planner-reviewer.md

acceptance:
  - ac: AC-1
    test_id: test_planner_check_six_static
  - ac: AC-2
    test_id: test_planner_reviewer_agent_frontmatter
"""


def _write_artifact(tmp_path: Path, contract: str = _GOOD_CONTRACT,
                    stories: str = _GOOD_STORIES) -> Path:
    root = tmp_path / "dev"
    root.mkdir(parents=True, exist_ok=True)
    (root / "contract.yaml").write_text(contract, encoding="utf-8")
    (root / "stories.yaml").write_text(stories, encoding="utf-8")
    return root


# ─────────────────────────────────────────────────────────────────
# AC-S4-7（基线全过）：6 项全过 → passed=True / fails 空。
# ─────────────────────────────────────────────────────────────────

def test_planner_check_six_static(tmp_path):
    """AC-S4-7 通过态：合法 artifact 6 校验全过 → passed=True · fails 空列表。"""
    root = _write_artifact(tmp_path)
    r = CHK.check_planner_output(root)
    assert r["passed"] is True
    assert r["fails"] == []


# ─────────────────────────────────────────────────────────────────
# AC-S4-1 校验 1 三键完整（含无 token）。
# ─────────────────────────────────────────────────────────────────

def test_check1_missing_grep_key_fails(tmp_path):
    """AC-S4-1：design_point 缺 grep → fails 非空。"""
    bad = _GOOD_CONTRACT.replace("    grep: def check_planner_output\n", "")
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert len(r["fails"]) >= 1


def test_check1_token_field_fails(tmp_path):
    """AC-S4-1：design_point 含词表外字段 token → fails 非空（W22 断裂源）。"""
    bad = _GOOD_CONTRACT.replace(
        "    grep: def check_planner_output\n",
        "    grep: def check_planner_output\n    token: 旧字段\n",
    )
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert any("token" in str(reason) for _id, reason in r["fails"])


def test_check1_missing_id_key_fails(tmp_path):
    """AC-S4-1（round2 修死代码）：design_point 缺 id 键 → 应被检出（不被 parser 静默吞掉）。

    parse_design_points 会过滤无 id 脏数据 → 原 check 1 的「缺 id」分支永远收不到点。
    本测试在 design_points 段注入一条只有 grep/file、缺 id 的 list item，验机制层能检出
    『有 design_point 缺 id』而非静默放过。"""
    bad = _GOOD_CONTRACT.replace(
        "  - id: T-S2-DP1\n    story: T-S2\n",
        "  - story: T-S2\n",  # 删 id 行 → 该点缺 id
    )
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert any("缺 id" in str(reason) or "id" in str(reason)
               for _id, reason in r["fails"])


def test_check1_empty_grep_value_fails(tmp_path):
    """AC-S4-1（round2 补强）：grep 键存在但值为空串 → 应报（空锚 ship 阶段 check_a 必 miss）。

    `if grep:` 对空串短路、check 1 只查键不查空值 → 旧实现漏过空 grep。"""
    bad = _GOOD_CONTRACT.replace('    grep: def check_planner_output\n',
                                 '    grep: ""\n')
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert any("grep" in str(reason) and ("空" in str(reason) or "empty" in str(reason).lower())
               for _id, reason in r["fails"])


# ─────────────────────────────────────────────────────────────────
# AC-S4-2 校验 2 grep 非泛词（黑名单 GENERIC + 最短长度）。
# ─────────────────────────────────────────────────────────────────

def test_check2_generic_word_grep_fails(tmp_path):
    """AC-S4-2：grep 锚 ∈ GENERIC（如 def）→ fails 非空。"""
    bad = _GOOD_CONTRACT.replace("    grep: def check_planner_output\n",
                                 "    grep: def\n")
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert any("泛词" in str(reason) or "generic" in str(reason).lower()
               for _id, reason in r["fails"])


def test_planner_check_grep_generic_word_block(tmp_path):
    """AC-S4-2：GENERIC 黑名单逐词命中（def/class/return/import/self/None/True/False）。"""
    for word in CHK.GENERIC:
        bad = _GOOD_CONTRACT.replace("    grep: def check_planner_output\n",
                                     f"    grep: {word}\n")
        root = _write_artifact(tmp_path / word, contract=bad)
        r = CHK.check_planner_output(root)
        assert r["passed"] is False, f"GENERIC 词 {word} 应被 BLOCK"


def test_check2_too_short_grep_fails(tmp_path):
    """AC-S4-2：grep 过短（最短长度启发式）→ fails 非空。"""
    bad = _GOOD_CONTRACT.replace("    grep: def check_planner_output\n",
                                 "    grep: x\n")
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False


# ─────────────────────────────────────────────────────────────────
# AC-S4-3 校验 3 test_id 形如 test_*。
# ─────────────────────────────────────────────────────────────────

def test_check3_bad_test_id_fails(tmp_path):
    """AC-S4-3：acceptance.test_id 不形如 test_* → fails 非空。"""
    bad = _GOOD_CONTRACT.replace("    test_id: test_planner_check_six_static\n",
                                 "    test_id: check_six_static\n")
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert any("test_id" in str(reason) for _id, reason in r["fails"])


# ─────────────────────────────────────────────────────────────────
# AC-S4-4 校验 4 story 闭环（design_point.story ∈ stories.yaml 定义集）。
# ─────────────────────────────────────────────────────────────────

def test_check4_dangling_story_fails(tmp_path):
    """AC-S4-4：design_point.story 不在 stories.yaml 定义集 → fails 非空（悬空引用）。"""
    bad = _GOOD_CONTRACT.replace("    story: T-S2\n", "    story: T-S9-GHOST\n")
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert any("悬空" in str(reason) or "story" in str(reason)
               for _id, reason in r["fails"])


def test_check4_missing_story_field_fails(tmp_path):
    """AC-S4-4（round2 补强）：design_point 缺 story 字段 → 应报（必闭环到 story·非悬空豁免）。

    旧实现 `story is not None` 短路 → 缺 story 字段的点被豁免悬空校验·破闭环。"""
    bad = _GOOD_CONTRACT.replace("    story: T-S2\n", "")  # 删第二点的 story 字段
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert any("story" in str(reason) for _id, reason in r["fails"])


# ─────────────────────────────────────────────────────────────────
# AC-S4-5 校验 5 改名锚 == 交付态新名（D4/D8 配套·命名一致·不验文件存在）。
# ─────────────────────────────────────────────────────────────────

def test_check5_rename_anchor_old_name_fails(tmp_path):
    """AC-S4-5（round2 治根）：改名类 Story 用**真实格式 id**（W{n}-S{m}-DP{k}）+ stories.yaml
    里**真实改名 goal**（含「后缀/改名」语义），锚 grep/file 含旧名标记 → 必触发 check 5 BLOCK。

    ⚠️ round1 死检查复盘：旧实现把 is_rename 数据源取 design_point **id** 文本——真实 id
    （W23-S1-DP1）绝不含『改名/rename』词 → 恒 False → check 5 对真实改名 Story 100% 不触发。
    本测试用真实 id 格式（不含 rename 字面）构造，强制 check 5 改从 story→goal 取语义。"""
    bad = """\
rfc: TESTRFC
design_points:
  - id: W23-S1-DP1
    story: W23-S1
    grep: contract.tmpl.yaml 旧名OLDNAME
    file: templates/pack/contract.tmpl.yaml
"""
    stories = """\
rfc: TESTRFC
stories:
  - id: W23-S1
    goal: 文件后缀命名约定改造（类型末段化·rename）—— git mv 模板文件改名
    dep: []
"""
    root = _write_artifact(tmp_path, contract=bad, stories=stories)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False, \
        "真实格式 id 的改名 Story 锚含旧名标记必触发 check 5（治 round1 死检查）"
    assert any("旧名" in str(reason) or "交付态" in str(reason)
               for _id, reason in r["fails"])


def test_check5_rename_detected_from_story_goal_not_id(tmp_path):
    """AC-S4-5（round2 治根·数据源断言）：is_rename 判据来自 **story→goal 语义**，非 design_point id。

    用真实格式 id（不含 rename 字面）+ goal 含『改名』→ 锚干净（无旧名标记）应 PASS；
    同一锚但 goal 改成普通描述（无改名语义）也 PASS（非改名类不触发）——
    关键反证：goal 含改名 + 锚含旧名 → FAIL（见上测试），证明数据源是 goal 而非 id。"""
    # 干净锚（无旧名标记）+ 改名 goal → check 5 不报（命名一致）。
    clean = """\
rfc: TESTRFC
design_points:
  - id: W23-S1-DP1
    story: W23-S1
    grep: contract.tmpl.yaml 类型末段
    file: templates/pack/contract.tmpl.yaml
"""
    stories = """\
rfc: TESTRFC
stories:
  - id: W23-S1
    goal: 文件后缀命名约定改造（rename·改名）
    dep: []
"""
    root = _write_artifact(tmp_path, contract=clean, stories=stories)
    r = CHK.check_planner_output(root)
    assert r["passed"] is True, \
        f"改名 Story 但锚指交付态新名（无旧名标记）应 PASS·fails={r['fails']}"


# ─────────────────────────────────────────────────────────────────
# AC-S4-6 校验 6 contract 字段集 == 门禁 parser 识别字段。
# ─────────────────────────────────────────────────────────────────

def test_check6_unknown_field_fails(tmp_path):
    """AC-S4-6：contract design_point 出现门禁 parser 不消费的未知字段 → fails 非空。"""
    bad = _GOOD_CONTRACT.replace(
        "    file: templates/ship-gate/qiyi-planner-check.py\n",
        "    file: templates/ship-gate/qiyi-planner-check.py\n    bogus_field: 乱入\n",
    )
    root = _write_artifact(tmp_path, contract=bad)
    r = CHK.check_planner_output(root)
    assert r["passed"] is False
    assert any("字段" in str(reason) or "field" in str(reason).lower()
               for _id, reason in r["fails"])


# ─────────────────────────────────────────────────────────────────
# AC-S4-7 exit code 三态（pass=0 / fail=1 / 输入错误=2）。
# ─────────────────────────────────────────────────────────────────

def test_planner_check_fail_exits_nonzero(tmp_path):
    """AC-S4-7：fail → exit 1 / pass → exit 0（CLI 主入口·subprocess 真跑）。"""
    import subprocess
    # pass 态。
    good_root = _write_artifact(tmp_path / "good")
    r_pass = subprocess.run([sys.executable, str(PLANNER_CHECK), str(good_root)],
                            capture_output=True, text=True)
    assert r_pass.returncode == 0, f"pass 态应 exit 0·实际 {r_pass.returncode}·{r_pass.stdout}"

    # fail 态（注入泛词 grep）。
    bad = _GOOD_CONTRACT.replace("    grep: def check_planner_output\n", "    grep: def\n")
    bad_root = _write_artifact(tmp_path / "bad", contract=bad)
    r_fail = subprocess.run([sys.executable, str(PLANNER_CHECK), str(bad_root)],
                            capture_output=True, text=True)
    assert r_fail.returncode == 1, f"fail 态应 exit 1·实际 {r_fail.returncode}"


def test_planner_check_input_error_exits_2(tmp_path):
    """AC-S4-7：输入错误（artifact_root 缺 contract.yaml）→ exit 2。"""
    import subprocess
    empty = tmp_path / "empty"
    empty.mkdir()
    r = subprocess.run([sys.executable, str(PLANNER_CHECK), str(empty)],
                       capture_output=True, text=True)
    assert r.returncode == 2, f"输入错误应 exit 2·实际 {r.returncode}"


# ─────────────────────────────────────────────────────────────────
# 自洽：机制层脚本自身的 contract（W24-S4 真 dev/contract.yaml）应能被本校验通过。
# （Story 约束：qiyi-planner-check.py 自身也应能被 qiyi-planner-check 校验通过·自洽）
# ─────────────────────────────────────────────────────────────────

def test_planner_check_self_consistent_on_real_contract():
    """自洽：W24 真 dev/contract.yaml + stories.yaml 跑机制层 6 校验 → passed=True（无悬空/泛词/token）。"""
    dev_root = REPO_ROOT.parents[1] / "dev"
    if not (dev_root / "contract.yaml").exists():
        import pytest
        pytest.skip("dev/contract.yaml 不在位（非自举布局）")
    r = CHK.check_planner_output(dev_root)
    assert r["passed"] is True, f"W24 真 contract 应自洽通过·fails={r['fails']}"
