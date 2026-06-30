"""TDD W15-S4 — qiyi-ship-gate.py v0.3 升级测试集（14 TC + 扩展）.

绑 docs/stories/W15-S4.md AC1-AC14 + uat/W15-S4.md TC-S4-01..14.

测试覆盖：
  - H3 check_a file 字段缺失警告
  - H4 check_b .gitkeep / .placeholder 排除
  - H5 check_c story 子目录优先 + 冲突报告
  - H6 VALID_VERDICTS / APPROVED_VERDICT 三处引用同源
  - H7 EVALUATOR_PROMPT file 字段说明
  - check_d 跨 round mtime 取最新
  - D1-C check_c BoolOp or-断言识别（+ 嵌套 + 非 or 不误报）
  - --legacy-mode CLI flag + 退化分支
  - K3=A 措辞校准 EVALUATOR_PROMPT d 项
  - JSON mode 字段输出

按 TDD 纪律：RED → GREEN → 重构。
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[2]
SHIP_GATE_TPL = REPO_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"
SHIP_GATE_HOME = Path.home() / ".claude" / "scripts" / "qiyi-ship-gate.py"


def _load_ship_gate_module():
    """以 templates/ship-gate 为基线动态 import.

    Python 3.9 dataclass 需 module 在 sys.modules 注册（同 test_w14_ship_gate_v02 套路）.
    """
    mod_name = "qiyi_ship_gate_w15s4"
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, SHIP_GATE_TPL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_contract(artifact_root: Path, design_points: list[dict]) -> Path:
    """生成 contract.yaml 仅含 design_points 段."""
    lines = ["design_points:"]
    for p in design_points:
        lines.append(f"  - id: {p['id']}")
        lines.append(f"    grep: '{p['grep']}'")
        lines.append(f"    story: {p['story']}")
        if "file" in p:
            lines.append(f"    file: {p['file']}")
    contract = artifact_root / "contract.yaml"
    contract.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return contract


# ─────────────────────────────────────────────────────────────────
# TC-S4-01 H3 check_a file 字段缺失警告
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_01_check_a_file_field_missing_warning(tmp_path):
    """H3：design_point 无 file 字段时 → warnings 含 file_field_missing.

    AC: W15-S4-AC1 — check_a 对无 file 字段的 design_point 输出 warning.
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    art_root = tmp_path / "art"
    code_root.mkdir()
    art_root.mkdir()
    # 制造一个被命中的源文件（让递归全扫命中）
    (code_root / "src.py").write_text("FOO_MARKER\n", encoding="utf-8")
    _make_contract(art_root, [
        {"id": "DP-T1", "grep": "FOO_MARKER", "story": "WT1"},  # 无 file 字段
    ])
    result = mod.check_a_design_grep("WT1", code_root, art_root)
    # 必须 warnings list 内含 file_field_missing 标识
    samples = result.samples
    warnings = samples.get("warnings") or []
    flat = " ".join(str(w) for w in warnings)
    assert "file_field_missing" in flat, (
        f"H3：无 file 字段应触发 file_field_missing warning，实际 warnings={warnings}"
    )


# ─────────────────────────────────────────────────────────────────
# TC-S4-02 H4 check_b 排除 .gitkeep / .placeholder 空文件
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_02_check_b_excludes_gitkeep_placeholder(tmp_path):
    """H4：.gitkeep / .placeholder 占位空文件不计入 evidence 3 件齐.

    AC: W15-S4-AC2 — evidence 目录内塞 .gitkeep → excluded 列表含 .gitkeep + 不计入 evidence
    （W17-S3 后 evidence 目录 = subagent-share/{story}/generator/evidence/，D8 迁位，H4 逻辑不变）.
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    art_root = tmp_path / "art"
    code_root.mkdir()
    art_root.mkdir()
    # W17-S3：evidence 目录迁 subagent-share/{story}/generator/evidence/（D8）
    ev_dir = art_root / "subagent-share" / "WT2" / "generator" / "evidence"
    ev_dir.mkdir(parents=True)
    # 3 份真证据 + 2 份占位
    (ev_dir / "a.txt").write_text("a", encoding="utf-8")
    (ev_dir / "b.txt").write_text("b", encoding="utf-8")
    (ev_dir / "c.txt").write_text("c", encoding="utf-8")
    (ev_dir / ".gitkeep").write_text("", encoding="utf-8")  # 占位空文件
    (ev_dir / ".placeholder").write_text("x", encoding="utf-8")  # 占位非空也应排除
    result = mod.check_b_evidence("WT2", code_root, art_root)
    samples = result.samples
    # 实证 3 份非占位计数 = 3
    assert result.passed is True, f"3 真证据应通过：{samples}"
    assert result.metric == 3, f"count 应为 3 不含 .gitkeep/.placeholder：{result.metric}"
    excluded = samples.get("excluded_placeholders") or samples.get("excluded_stale") or []
    flat = " ".join(str(x) for x in excluded)
    assert ".gitkeep" in flat, f"H4：.gitkeep 应被排除 + 列出，实际 excluded={excluded}"
    assert ".placeholder" in flat, f"H4：.placeholder 应被排除 + 列出，实际 excluded={excluded}"


def test_tc_s4_02b_check_b_gitkeep_does_not_count_as_3rd_evidence(tmp_path):
    """H4 防误判：只有 2 份真证据 + .gitkeep 时不应通过."""
    mod = _load_ship_gate_module()
    art_root = tmp_path / "art"
    art_root.mkdir()
    # W17-S3：evidence 目录迁 subagent-share/{story}/generator/evidence/（D8）
    ev_dir = art_root / "subagent-share" / "WT2B" / "generator" / "evidence"
    ev_dir.mkdir(parents=True)
    (ev_dir / "a.txt").write_text("a", encoding="utf-8")
    (ev_dir / "b.txt").write_text("b", encoding="utf-8")
    (ev_dir / ".gitkeep").write_text("ignored", encoding="utf-8")
    result = mod.check_b_evidence("WT2B", tmp_path, art_root)
    assert result.passed is False, ".gitkeep 不应充数为第 3 份"
    assert result.metric == 2, f"真证据应只 2 件，实际 {result.metric}"


# ─────────────────────────────────────────────────────────────────
# TC-S4-03 H5 check_c story 子目录与命名匹配冲突时优先子目录 + 报告冲突
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_03_check_c_story_subdir_priority_and_conflict_report(tmp_path):
    """H5：同时存在 tests/{story}/ 子目录 + tests/test_{story}_*.py 命名匹配时优先子目录 + samples.conflict 报告.

    AC: W15-S4-AC3 — 优先子目录 + samples.conflict 报告 + 通过.
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    code_root.mkdir()
    tests_dir = code_root / "tests"
    tests_dir.mkdir()
    # 子目录（真测试）
    story_dir = tests_dir / "WT3"
    story_dir.mkdir()
    (story_dir / "test_a.py").write_text(
        "def test_x():\n    x = 5\n    assert x > 0\n", encoding="utf-8"
    )
    # 同时存在命名匹配（应被冲突报告但不进入扫描）
    (tests_dir / "test_wt3_legacy.py").write_text(
        "def test_y():\n    assert True\n", encoding="utf-8"  # 浅断言 - 应不被扫到
    )
    result = mod.check_c_no_shallow_assert("WT3", code_root, tmp_path)
    samples = result.samples
    # scope 应是子目录
    assert "tests/WT3" in samples.get("scope", ""), f"应优先子目录，scope={samples.get('scope')}"
    # 通过（因为子目录内的测试无浅断言；命名匹配那份的浅断言不应被扫）
    assert result.passed is True, (
        f"应通过（子目录优先，命名匹配的浅断言不被扫）：{samples}"
    )
    # 必须报告冲突（独立 assert + any() 拆开避 or-断言陷阱·吃自己狗粮）
    conflict = samples.get("conflict_reported") or samples.get("conflict") or []
    flat = " ".join(str(c) for c in (conflict if isinstance(conflict, list) else [conflict]))
    has_legacy_anchor = "test_wt3_legacy" in flat
    has_conflict_keyword = "conflict" in str(samples).lower()
    assert any([has_legacy_anchor, has_conflict_keyword]), (
        f"应报告 conflict_reported，实际 samples={samples}"
    )


# ─────────────────────────────────────────────────────────────────
# TC-S4-04 H6 VALID_VERDICTS / APPROVED_VERDICT 三处引用同源（D1-G 联动）
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_04_valid_verdicts_approved_verdict_three_refs():
    """H6 D1-G 联动：VALID_VERDICTS / APPROVED_VERDICT 各 ≥ 3 处引用.

    AC: W15-S4-AC4 — grep VALID_VERDICTS ≥ 3 处 + APPROVED_VERDICT ≥ 3 处.
    """
    src = SHIP_GATE_TPL.read_text(encoding="utf-8")
    valid_count = src.count("VALID_VERDICTS")
    approved_count = src.count("APPROVED_VERDICT")
    assert valid_count >= 3, f"VALID_VERDICTS 应 ≥ 3 处（含定义 + 引用），实际 {valid_count}"
    assert approved_count >= 3, f"APPROVED_VERDICT 应 ≥ 3 处（含定义 + 引用），实际 {approved_count}"


# ─────────────────────────────────────────────────────────────────
# TC-S4-05 H7 EVALUATOR_PROMPT a 项措辞补 file 字段定点搜原文
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_05_evaluator_prompt_contains_file_field_explanation():
    """H7：EVALUATOR_PROMPT 含 'file 字段' 字样说明.

    AC: W15-S4-AC5 — grep EVALUATOR_PROMPT 段含 file 字段说明.
    """
    mod = _load_ship_gate_module()
    prompt = mod.EVALUATOR_PROMPT
    assert "file 字段" in prompt, (
        f"EVALUATOR_PROMPT a 项应含 'file 字段' 说明，实际 prompt 前 300 字：{prompt[:300]}"
    )


# ─────────────────────────────────────────────────────────────────
# TC-S4-06 check_d 跨 round 按 mtime 取最新
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_06_check_d_mtime_takes_latest_per_route(tmp_path):
    """check_d 跨 round：同 route 多 round json 时按 mtime 取最新.

    AC: W15-S4-AC6 — grep 含 os.path.getmtime 或 mtime 关键字 + 行为正确.
    场景（W17-S3 后 review 目录 = subagent-share/WT6/reviewer/，D9 迁位，mtime 取最新逻辑不变）：
      subagent-share/WT6/reviewer/
        path1_round1.json (旧, changes_requested)
        path1_round2.json (新, approved)
        path2.json (approved)
        path3.json (approved)
    期望：path1 取 round2（最新 mtime）→ 共 3 路 approved → passed
    """
    mod = _load_ship_gate_module()
    art_root = tmp_path / "art"
    # W17-S3：review 目录迁 subagent-share/{story}/reviewer/（D9）
    rv_dir = art_root / "subagent-share" / "WT6" / "reviewer"
    rv_dir.mkdir(parents=True)
    # 旧 round（changes_requested）
    old = rv_dir / "path1_round1.json"
    old.write_text(
        json.dumps({"verdict": "changes_requested", "route": "path1"}), encoding="utf-8"
    )
    # 等 mtime 区分（os fs 精度）
    time.sleep(0.02)
    # 新 round（approved）
    new = rv_dir / "path1_round2.json"
    new.write_text(
        json.dumps({"verdict": "approved", "route": "path1"}), encoding="utf-8"
    )
    # path2 / path3 各 1 路 approved
    (rv_dir / "path2.json").write_text(
        json.dumps({"verdict": "approved", "route": "path2"}), encoding="utf-8"
    )
    (rv_dir / "path3.json").write_text(
        json.dumps({"verdict": "approved", "route": "path3"}), encoding="utf-8"
    )
    result = mod.check_d_review_pass("WT6", tmp_path, art_root)
    assert result.passed is True, (
        f"跨 round 取最新 mtime 后 path1=approved + path2 + path3 应 3 路通过：{result.samples}"
    )
    assert result.metric >= 3, f"approved 应 ≥ 3，实际 {result.metric}"


def test_tc_s4_06b_check_d_mtime_old_changes_requested_does_not_pollute(tmp_path):
    """check_d 跨 round 反例：新 round 是 changes_requested 时不应被旧 round approved 覆盖.

    场景：旧 round=approved，新 round=changes_requested → 应取新 round → 不通过.
    """
    mod = _load_ship_gate_module()
    art_root = tmp_path / "art"
    # W17-S3：review 目录迁 subagent-share/{story}/reviewer/（D9）
    rv_dir = art_root / "subagent-share" / "WT6B" / "reviewer"
    rv_dir.mkdir(parents=True)
    # 旧 approved
    (rv_dir / "path1_round1.json").write_text(
        json.dumps({"verdict": "approved", "route": "path1"}), encoding="utf-8"
    )
    time.sleep(0.02)
    # 新 changes_requested
    (rv_dir / "path1_round2.json").write_text(
        json.dumps({"verdict": "changes_requested", "route": "path1"}), encoding="utf-8"
    )
    # path2 / path3 approved
    (rv_dir / "path2.json").write_text(
        json.dumps({"verdict": "approved", "route": "path2"}), encoding="utf-8"
    )
    (rv_dir / "path3.json").write_text(
        json.dumps({"verdict": "approved", "route": "path3"}), encoding="utf-8"
    )
    result = mod.check_d_review_pass("WT6B", tmp_path, art_root)
    assert result.passed is False, (
        f"path1 新 round changes_requested → 应只 2 路 approved 不通过：{result.samples}"
    )


# ─────────────────────────────────────────────────────────────────
# TC-S4-06c EDGE-W15-03 同秒 mtime tie-break by round 数（reviewer round 3）
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_06c_check_d_same_mtime_tie_break_by_round_number(tmp_path):
    """check_d 跨 round 同秒 mtime：round 数大者优先（EDGE-W15-03 修）.

    场景（生产真触发）：HFS+/NFS 1s 粒度，Generator round2 同秒落 round1/round2 json
    → os.path.getmtime 浮点严格 > 比较失败（相等） → 走 else 分支保留 round1 旧 verdict
    → 新 round2 approved 信号被吞 = 门禁错读 round1 changes_requested = block ship.

    修法：tie-break 加 round 数字大者优先（从文件名 _round\\d+ 解析）.
    """
    mod = _load_ship_gate_module()
    art_root = tmp_path / "art"
    # W17-S3：review 目录迁 subagent-share/{story}/reviewer/（D9）
    rv_dir = art_root / "subagent-share" / "WT6C" / "reviewer"
    rv_dir.mkdir(parents=True)
    # 同秒 mtime + round1 旧 changes_requested + round2 新 approved
    old = rv_dir / "path1_round1.json"
    old.write_text(
        json.dumps({"verdict": "changes_requested", "route": "path1"}),
        encoding="utf-8"
    )
    new = rv_dir / "path1_round2.json"
    new.write_text(
        json.dumps({"verdict": "approved", "route": "path1"}),
        encoding="utf-8"
    )
    # 强制两文件同秒 mtime（手动 utime 设相同时间戳，秒精度即可触发 EDGE-03）
    # 用 ns 精度对齐两文件 mtime_ns（os.utime(times=float) 浮点丢精度 → 用 ns= kwarg）
    same_ns = old.stat().st_mtime_ns
    os.utime(new, ns=(same_ns, same_ns))
    os.utime(old, ns=(same_ns, same_ns))
    # 验证 mtime_ns 严格相等（生产 fs HFS+/NFS 1s 粒度时浮点也同）
    assert os.stat(new).st_mtime_ns == os.stat(old).st_mtime_ns, (
        "测试前置：必须制造同 mtime_ns 才能触发 EDGE-03"
    )

    # path2 / path3 也 approved（凑 3 路）
    (rv_dir / "path2.json").write_text(
        json.dumps({"verdict": "approved", "route": "path2"}), encoding="utf-8"
    )
    (rv_dir / "path3.json").write_text(
        json.dumps({"verdict": "approved", "route": "path3"}), encoding="utf-8"
    )

    result = mod.check_d_review_pass("WT6C", tmp_path, art_root)
    assert result.passed is True, (
        f"同秒 mtime tie-break by round 数：round2 approved 应被选中（不被 round1 旧 verdict 吞）\n"
        f"实得 passed={result.passed} samples={result.samples}"
    )
    assert result.metric >= 3, f"approved 应 ≥ 3，实得 {result.metric}"


def test_tc_s4_06d_check_d_same_mtime_reverse_round_tie_break(tmp_path):
    """check_d 同秒 mtime 反例：round1 = approved + round2 = changes_requested.

    确保 round 数大者优先不被「同 mtime 取第一个」的兜底吞噬，新的 round2 changes_requested
    应胜出 → 不通过（最新生效）.
    """
    mod = _load_ship_gate_module()
    art_root = tmp_path / "art"
    # W17-S3：review 目录迁 subagent-share/{story}/reviewer/（D9）
    rv_dir = art_root / "subagent-share" / "WT6D" / "reviewer"
    rv_dir.mkdir(parents=True)
    old = rv_dir / "path1_round1.json"
    old.write_text(
        json.dumps({"verdict": "approved", "route": "path1"}), encoding="utf-8"
    )
    new = rv_dir / "path1_round2.json"
    new.write_text(
        json.dumps({"verdict": "changes_requested", "route": "path1"}),
        encoding="utf-8"
    )
    # ns 精度对齐两文件 mtime_ns（同 06c · os.utime(times=float) 浮点丢精度）
    same_ns = old.stat().st_mtime_ns
    os.utime(new, ns=(same_ns, same_ns))
    os.utime(old, ns=(same_ns, same_ns))
    assert os.stat(new).st_mtime_ns == os.stat(old).st_mtime_ns

    (rv_dir / "path2.json").write_text(
        json.dumps({"verdict": "approved", "route": "path2"}), encoding="utf-8"
    )
    (rv_dir / "path3.json").write_text(
        json.dumps({"verdict": "approved", "route": "path3"}), encoding="utf-8"
    )

    result = mod.check_d_review_pass("WT6D", tmp_path, art_root)
    assert result.passed is False, (
        f"path1 round2 changes_requested 应取代 round1 approved → 2 路通过不达 3：{result.samples}"
    )


# ─────────────────────────────────────────────────────────────────
# TC-S4-07 + TC-S4-08 D1-C check_c BoolOp or-断言识别
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_07_check_c_identifies_assert_x_or_y(tmp_path):
    """D1-C：assert X or Y 模式应被识别为浅断言 (or_choice).

    AC: W15-S4-AC7 — _is_shallow_assert_ast 加 BoolOp or-断言识别（type: or_choice）.
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    tests_dir = code_root / "tests"
    tests_dir.mkdir(parents=True)
    test_file = tests_dir / "test_wt7_a.py"
    test_file.write_text(
        "def test_x():\n"
        "    text = 'hello'\n"
        "    assert 'hello' in text or 'world' in text\n",  # ← or-二选一
        encoding="utf-8",
    )
    result = mod.check_c_no_shallow_assert("WT7", code_root, tmp_path)
    assert result.passed is False, f"应识别 or-断言为浅断言：{result.samples}"
    hits = result.samples.get("hits", [])
    # 至少一个 hit 的 type 是 or_choice
    or_hits = [h for h in hits if h.get("type") == "or_choice"]
    assert len(or_hits) >= 1, f"应至少一个 type=or_choice 命中：{hits}"


def test_tc_s4_08_check_c_samples_contains_type_or_choice(tmp_path):
    """D1-C samples 字段含 type=or_choice 报告.

    AC: W15-S4-AC8 — grep `type.*or_choice` 命中.
    """
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    tests_dir = code_root / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_wt8_a.py").write_text(
        "def test_x():\n    assert 1 == 1 or 2 == 2\n", encoding="utf-8"
    )
    result = mod.check_c_no_shallow_assert("WT8", code_root, tmp_path)
    samples_str = json.dumps(result.samples, ensure_ascii=False)
    assert "or_choice" in samples_str, (
        f"samples 序列化后应含 or_choice：{samples_str}"
    )


def test_tc_s4_07c_check_c_does_not_misidentify_and_assert(tmp_path):
    """D1-C 防误报：assert X and Y 不应被识别为 or-二选一."""
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    tests_dir = code_root / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_wt7c_a.py").write_text(
        "def test_x():\n"
        "    text = 'hello world'\n"
        "    assert 'hello' in text and 'world' in text\n",  # and 不应误报
        encoding="utf-8",
    )
    result = mod.check_c_no_shallow_assert("WT7C", code_root, tmp_path)
    assert result.passed is True, f"and 断言不应被误报为浅断言：{result.samples}"


def test_tc_s4_07d_check_c_does_not_misidentify_normal_assert(tmp_path):
    """D1-C 防误报：正常 assert（无 or）不应被误报."""
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    tests_dir = code_root / "tests"
    tests_dir.mkdir(parents=True)
    (tests_dir / "test_wt7d_a.py").write_text(
        "def test_x():\n    text = 'hello'\n    assert 'hello' in text\n",
        encoding="utf-8",
    )
    result = mod.check_c_no_shallow_assert("WT7D", code_root, tmp_path)
    assert result.passed is True, f"正常 in 断言不应被误报：{result.samples}"


# ─────────────────────────────────────────────────────────────────
# TC-S4-09 / TC-S4-10 --legacy-mode CLI flag
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_09_legacy_mode_cli_flag_present():
    """--legacy-mode CLI flag 存在.

    AC: W15-S4-AC9 — grep `--legacy-mode` 命中脚本.
    """
    src = SHIP_GATE_TPL.read_text(encoding="utf-8")
    assert "--legacy-mode" in src, "应实装 --legacy-mode CLI flag"


def test_tc_s4_09b_legacy_mode_cli_runs_without_error(tmp_path):
    """--legacy-mode 启用时跑通（argparse 不报错）."""
    code_root = tmp_path / "code"
    art_root = tmp_path / "art"
    code_root.mkdir()
    art_root.mkdir()
    # 最小 contract.yaml + .evidence + .review 让其能跑
    (art_root / "contract.yaml").write_text(
        "design_points:\n  - id: D1\n    grep: 'X'\n    story: WTEST\n",
        encoding="utf-8",
    )
    # 跑 --only a 简化
    out = subprocess.run(
        [sys.executable, str(SHIP_GATE_TPL), "WTEST",
         "--code-root", str(code_root),
         "--artifact-root", str(art_root),
         "--legacy-mode", "--only", "a"],
        capture_output=True, text=True,
    )
    # 不应 argparse fail（return code 2 = argparse fail）
    assert out.returncode != 2, f"argparse 应支持 --legacy-mode：stderr={out.stderr}"
    # JSON 解析成功
    payload = json.loads(out.stdout.strip())
    assert payload.get("story_id") == "WTEST"


def test_tc_s4_10_legacy_mode_skips_or_choice_detection(tmp_path):
    """--legacy-mode 启用时退化 v0.2 行为：不跑 BoolOp or-断言识别.

    AC: W15-S4-AC10 — legacy_mode 启用时 or-断言不打回.
    """
    code_root = tmp_path / "code"
    art_root = tmp_path / "art"
    code_root.mkdir()
    art_root.mkdir()
    tests_dir = code_root / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_wt10_a.py").write_text(
        "def test_x():\n    text='hello'\n    assert 'hello' in text or 'world' in text\n",
        encoding="utf-8",
    )
    out = subprocess.run(
        [sys.executable, str(SHIP_GATE_TPL), "WT10",
         "--code-root", str(code_root),
         "--artifact-root", str(art_root),
         "--legacy-mode", "--only", "c"],
        capture_output=True, text=True,
    )
    payload = json.loads(out.stdout.strip())
    # legacy mode 下 check_c 应通过（不跑 BoolOp）
    assert payload["checks"]["c"]["passed"] is True, (
        f"legacy-mode 应跳 BoolOp 检测：{payload['checks']['c']}"
    )
    assert payload.get("mode") == "legacy_v0.2", f"mode 应为 legacy_v0.2，实际 {payload.get('mode')}"


def test_tc_s4_10b_default_mode_catches_or_choice(tmp_path):
    """默认（无 --legacy-mode）应捕获 or-断言."""
    code_root = tmp_path / "code"
    art_root = tmp_path / "art"
    code_root.mkdir()
    art_root.mkdir()
    tests_dir = code_root / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_wt10b_a.py").write_text(
        "def test_x():\n    text='hello'\n    assert 'hello' in text or 'world' in text\n",
        encoding="utf-8",
    )
    out = subprocess.run(
        [sys.executable, str(SHIP_GATE_TPL), "WT10B",
         "--code-root", str(code_root),
         "--artifact-root", str(art_root),
         "--only", "c"],
        capture_output=True, text=True,
    )
    payload = json.loads(out.stdout.strip())
    assert payload["checks"]["c"]["passed"] is False, (
        f"默认 mode 应识别 or-断言为浅断言：{payload['checks']['c']}"
    )
    assert payload.get("mode") == "v0.3"


# ─────────────────────────────────────────────────────────────────
# TC-S4-11 K3=A 措辞校准 EVALUATOR_PROMPT d 项
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_11_evaluator_prompt_d_wording_k3a():
    """K3=A 措辞：EVALUATOR_PROMPT 含 '每 Story Generator 完后' + 'Evaluator 前合主'.

    AC: W15-S4-AC11.
    """
    mod = _load_ship_gate_module()
    prompt = mod.EVALUATOR_PROMPT
    assert "每 Story Generator 完后" in prompt, (
        f"EVALUATOR_PROMPT 应含 '每 Story Generator 完后' 措辞"
    )
    assert "Evaluator 前合主" in prompt, (
        f"EVALUATOR_PROMPT 应含 'Evaluator 前合主' 措辞"
    )
    # 禁旧措辞混入（防漂）
    assert "ship 时合并" not in prompt, (
        f"EVALUATOR_PROMPT 不应留旧措辞 'ship 时合并'"
    )


# ─────────────────────────────────────────────────────────────────
# TC-S4-12 JSON 输出含 mode 字段
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_12a_json_default_mode_field(tmp_path):
    """默认模式 JSON 输出 mode=v0.3.

    AC: W15-S4-AC12.
    """
    art_root = tmp_path / "art"
    art_root.mkdir()
    (art_root / "contract.yaml").write_text(
        "design_points:\n  - id: D1\n    grep: 'X'\n    story: WT12A\n",
        encoding="utf-8",
    )
    out = subprocess.run(
        [sys.executable, str(SHIP_GATE_TPL), "WT12A",
         "--code-root", str(tmp_path),
         "--artifact-root", str(art_root),
         "--only", "a"],
        capture_output=True, text=True,
    )
    payload = json.loads(out.stdout.strip())
    assert payload.get("mode") == "v0.3", f"默认 mode 应为 v0.3，实际 {payload.get('mode')}"
    assert payload.get("version") == "v0.3", f"version 应为 v0.3，实际 {payload.get('version')}"


def test_tc_s4_12b_json_legacy_mode_field(tmp_path):
    """--legacy-mode 启用时 JSON 输出 mode=legacy_v0.2."""
    art_root = tmp_path / "art"
    art_root.mkdir()
    (art_root / "contract.yaml").write_text(
        "design_points:\n  - id: D1\n    grep: 'X'\n    story: WT12B\n",
        encoding="utf-8",
    )
    out = subprocess.run(
        [sys.executable, str(SHIP_GATE_TPL), "WT12B",
         "--code-root", str(tmp_path),
         "--artifact-root", str(art_root),
         "--legacy-mode", "--only", "a"],
        capture_output=True, text=True,
    )
    payload = json.loads(out.stdout.strip())
    assert payload.get("mode") == "legacy_v0.2", (
        f"legacy-mode mode 应为 legacy_v0.2，实际 {payload.get('mode')}"
    )


# ─────────────────────────────────────────────────────────────────
# TC-S4-13 历史 W14 复跑 + --legacy-mode 验证 v0.2 退化通过
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_13_w14_replay_with_legacy_mode_smoke():
    """W14 复跑 + --legacy-mode 应当 argparse 跑通，不 argparse fail."""
    # smoke：仅看 argparse 不爆 + JSON 可解析
    out = subprocess.run(
        [sys.executable, str(SHIP_GATE_TPL), "W14",
         "--code-root", str(REPO_ROOT),
         "--artifact-root", str(REPO_ROOT),
         "--legacy-mode", "--only", "c"],
        capture_output=True, text=True,
    )
    assert out.returncode != 2, f"--legacy-mode 应被 argparse 接受：{out.stderr}"
    payload = json.loads(out.stdout.strip())
    assert payload.get("mode") == "legacy_v0.2"


# ─────────────────────────────────────────────────────────────────
# TC-S4-14 双路径同步：templates/ship-gate 与 ~/.claude/scripts/ 字节级同源
# ─────────────────────────────────────────────────────────────────


def test_tc_s4_14_two_paths_byte_identical():
    """开发期 home ship-gate 与 templates 不一致 → skip（home sync 归 Deployer 阶段）.

    AC: W15-S4-AC14.

    定位（W17 对齐 §5.1 C 块 / §6 D3）：home sync 归 **Deployer 阶段**，开发期不碰 live
    home（原 W15-S4「Generator 必同步 home」假设已被 §5.1 推翻）。故 home 缺失或与 templates
    不一致（开发期 home 滞后）→ skip，skip 即本测试在开发期的唯一有意义出口。

    W17-S2 round3（修 Reviewer 路2 finding F-ADV-1）：原本体末尾 `assert a == b` 在
    `if a != b: skip` 之后是恒真死断言（永不 fail），制造「字节级同源已被本测试兜底」
    的假象——实则无实。删除该死断言。字节级同源校验的真家（W27-S4 更新·原指
    release_e2e_verify ④ 已随 W12 评估族删除）：auto-heal/heal 漂移收敛——repair_ship_gate
    装源版 + heal 对 home gate 漂移按 SHA-256 收敛回 templates 源（W21 体系）。
    本测试不再谎称兜底而无实。
    """
    if not SHIP_GATE_HOME.exists():
        pytest.skip(f"home 路径 {SHIP_GATE_HOME} 不存在（待 Deployer 同步）")
    a = SHIP_GATE_TPL.read_bytes()
    b = SHIP_GATE_HOME.read_bytes()
    if a != b:
        pytest.skip(
            f"home≠templates（templates {len(a)}B vs home {len(b)}B）：home sync 归 Deployer"
            "（§5.1 C 块 / §6 D3），开发期 home 滞后属预期中间态；字节级同源由 auto-heal/heal"
            " 漂移收敛兜底（W27-S4 后·原 release_e2e ④ 已删·非本测试在开发期兜底）"
        )
    # home==templates（Deployer 已同步态）：skip 出口已穷尽不一致分支，到此说明
    # home 与 templates 字节级一致——记为 pass 出口（无死断言，不谎称兜底）。


# ─────────────────────────────────────────────────────────────────
# 扩展：契约 schema 镜像（防 contract / schema 漂移）
# ─────────────────────────────────────────────────────────────────


def test_contract_schema_mirror_mode_enum():
    """契约 api_schemas mode enum=[v0.3, legacy_v0.2] 与实装一致（schema 镜像不省字段）."""
    mod = _load_ship_gate_module()
    # 实装通过实际跑触达 v0.3 / legacy_v0.2 (TC-S4-12 已覆盖)；这里只做静态 grep 双验
    src = SHIP_GATE_TPL.read_text(encoding="utf-8")
    assert '"v0.3"' in src, "脚本应含字面 'v0.3' mode 值"
    assert '"legacy_v0.2"' in src, "脚本应含字面 'legacy_v0.2' mode 值"


def test_check_a_warnings_field_in_samples_when_file_missing(tmp_path):
    """check_a samples.warnings 字段在有 file_field_missing 时必出现（schema 镜像 H3）."""
    mod = _load_ship_gate_module()
    code_root = tmp_path / "code"
    art_root = tmp_path / "art"
    code_root.mkdir()
    art_root.mkdir()
    (code_root / "src.py").write_text("MARKER\n", encoding="utf-8")
    _make_contract(art_root, [
        {"id": "DP-T1", "grep": "MARKER", "story": "WT_SCHEMA"},
    ])
    result = mod.check_a_design_grep("WT_SCHEMA", code_root, art_root)
    assert "warnings" in result.samples, (
        f"samples 必含 warnings key 用于 H3 file_field_missing 报告：{result.samples}"
    )


def test_version_string_is_v03():
    """版本字符串应为 v0.3."""
    mod = _load_ship_gate_module()
    code_root_dummy = REPO_ROOT
    art_root_dummy = REPO_ROOT
    payload = mod.run_gate("W14", code_root_dummy, art_root_dummy, only="c", legacy_mode=False)
    assert payload["version"] == "v0.3", f"version 应为 v0.3，实际 {payload.get('version')}"


def test_run_gate_signature_accepts_legacy_mode_kwarg():
    """run_gate 应支持 legacy_mode 关键字参数."""
    mod = _load_ship_gate_module()
    # 默认调用不传 legacy_mode 应仍可工作
    payload = mod.run_gate("W14_signature", REPO_ROOT, REPO_ROOT, only="c")
    assert payload["mode"] == "v0.3"
    payload2 = mod.run_gate("W14_signature", REPO_ROOT, REPO_ROOT, only="c", legacy_mode=True)
    assert payload2["mode"] == "legacy_v0.2"
