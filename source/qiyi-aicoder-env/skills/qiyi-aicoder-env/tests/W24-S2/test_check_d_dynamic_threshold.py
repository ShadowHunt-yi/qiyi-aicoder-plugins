"""W24-S2（D6·DP11）— check_d 动态阈值 + skip 路不计分母行为测试。

机械绑 contract.yaml design_points::W24-S2-DP7（approved>=启用路数动态）
+ W24-S2-DP8（decision=skipped 不计分母·不记 unknown）+ uat/W24-S2.md AC-S2-7/8/9。

治根目标（W23 复盘）：check_d 阈值固定 approved>=3，业务项目裁掉某路（reviewer_paths
关闭）后该路落 {"decision":"skipped"}，旧逻辑要么把 skipped 当词表外 verdict 记
unknown_verdict 假 fail、要么凑不齐 3 approved 假 fail。本测试把「启用 N 路时
approved>=N pass」「skip 路不计入分母」「skip 不记 unknown」三条独立钉成机器断言。

⛔ 铁律（W15 D1-F）：禁 assert X or Y 二选一·多判据逐项拆独立 assert。
D6 行为测试覆盖 skip 路不计分母 + skip 不记 unknown 两个独立断言（不可合并·UAT 约束）。
路径定位：tests/W24/x.py → parents[2] = skill 仓根（code-root·UAT §约束）。
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SHIP_GATE_TPL = REPO_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"


def _load_ship_gate_module():
    """以 worktree templates/ship-gate 为基线动态 import（dogfood 真版本·非 home 副本）。"""
    mod_name = "qiyi_ship_gate_w24s2"
    if mod_name in sys.modules:
        del sys.modules[mod_name]
    spec = importlib.util.spec_from_file_location(mod_name, SHIP_GATE_TPL)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


GATE = _load_ship_gate_module()


def _run_check_d(tmp_path: Path, story_id: str, paths: dict[str, dict]):
    """搭 artifact_root/subagent-share/{story}/reviewer/ 落 paths={route: payload} 后跑 check_d。"""
    artifact_root = tmp_path / "dev"
    reviewer_dir = artifact_root / "subagent-share" / story_id / "reviewer"
    reviewer_dir.mkdir(parents=True, exist_ok=True)
    for route, payload in paths.items():
        (reviewer_dir / f"{route}.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8"
        )
    code_root = tmp_path / "code"
    code_root.mkdir(parents=True, exist_ok=True)
    return GATE.check_d_review_pass(story_id, code_root, artifact_root)


# ─────────────────────────────────────────────────────────────────
# AC-S2-7/9 · 启用 N 路时 approved>=N 动态阈值
# ─────────────────────────────────────────────────────────────────


def test_check_d_dynamic_threshold_skip_path(tmp_path):
    """AC-S2-7/9（DP7/DP11）：启用 3 路全 approved → passed；启用 2 路（1 skip）+ 2 approved
    → passed（不再因凑不齐 3 假 fail）。逐场景独立 assert（禁合并·禁 or）。

    场景 A（3 路全 approved·启用 3 路）：approved=3 / 启用路数=3 → passed。
    场景 B（2 approved + 1 skip·启用 2 路）：approved=2 / 启用路数=2 → passed（skip 不计分母）。
    """
    # 场景 A：3 路全 approved（启用 3 路·全启用）。
    res_a = _run_check_d(tmp_path / "A", "W24-S2-A", {
        "path1": {"route": "path1", "verdict": "approved"},
        "path2": {"route": "path2", "verdict": "approved"},
        "path3": {"route": "path3", "verdict": "approved"},
    })
    assert res_a.passed is True, f"3 路全 approved 应 passed：{res_a.samples}"
    assert res_a.metric == 3, f"approved 计数应 3：{res_a.samples}"
    assert res_a.samples.get("enabled_paths") == 3, f"启用路数应 3：{res_a.samples}"

    # 场景 B：2 approved + 1 skip（启用 2 路·1 路被裁剪 skip）。
    res_b = _run_check_d(tmp_path / "B", "W24-S2-B", {
        "path1": {"route": "path1", "verdict": "approved"},
        "path2": {"route": "path2", "verdict": "approved"},
        "path3": {"route": "path3", "decision": "skipped",
                  "reason": "path_3_edge_case=false in contract.orchestration"},
    })
    assert res_b.passed is True, \
        f"2 approved + 1 skip（启用 2 路）应 passed（skip 不计分母）：{res_b.samples}"
    assert res_b.metric == 2, f"approved 计数应 2（skip 不计）：{res_b.samples}"
    assert res_b.samples.get("enabled_paths") == 2, \
        f"启用路数应 2（skip 不计分母）：{res_b.samples}"


def test_check_d_skip_not_counted_in_denominator(tmp_path):
    """AC-S2-8（DP8）独立断言之一：skip 路（decision=skipped）不计入分母 ——
    启用路数 = 总路数 - skip 路数，阈值随启用路数动态（非固定 3）。

    1 approved + 2 skip（启用 1 路）→ passed（approved 1 >= 启用路数 1）。逐项独立 assert。"""
    res = _run_check_d(tmp_path, "W24-S2-C", {
        "path1": {"route": "path1", "verdict": "approved"},
        "path2": {"route": "path2", "decision": "skipped", "reason": "path_2=false"},
        "path3": {"route": "path3", "decision": "skipped", "reason": "path_3=false"},
    })
    assert res.passed is True, \
        f"1 approved + 2 skip（启用 1 路）应 passed（skip 不计分母）：{res.samples}"
    assert res.metric == 1, f"approved 计数应 1：{res.samples}"
    assert res.samples.get("enabled_paths") == 1, \
        f"启用路数（分母）应为 1（skip 不计）：{res.samples}"


def test_check_d_skip_not_recorded_as_unknown(tmp_path):
    """AC-S2-8（DP8）独立断言之二：skip 路 decision=skipped 不落 unknown_verdict ——
    skipped 是合法落盘态（非词表外 verdict）·不触发 has_unknown 假 fail。

    与上测试同输入但断言不同维度（UAT 约束：两独立断言不可合并）。逐项独立 assert。"""
    res = _run_check_d(tmp_path, "W24-S2-D", {
        "path1": {"route": "path1", "verdict": "approved"},
        "path2": {"route": "path2", "decision": "skipped", "reason": "path_2=false"},
        "path3": {"route": "path3", "decision": "skipped", "reason": "path_3=false"},
    })
    entries = res.samples.get("review_files", [])
    # skip 路在 samples.review_files 中不得带 unknown_verdict 标记（逐条独立 assert）。
    for entry in entries:
        assert "unknown_verdict" not in entry, \
            f"skip 路不应记 unknown_verdict：{entry}"
    # skip 路应被识别为 skipped 状态（供 check_d 不计分母·可观测）。
    skipped_entries = [e for e in entries if e.get("decision") == "skipped"]
    assert len(skipped_entries) == 2, \
        f"应识别出 2 条 skipped 路（不计分母·非 unknown）：{entries}"


def test_check_d_word_outside_vocab_still_unknown_fail(tmp_path):
    """回归护栏（DP11·不破坏既有契约）：词表外 verdict（非 skipped 的非法值）仍报
    unknown_verdict fail —— 动态阈值改造不得放过真词表外值。逐项独立 assert。"""
    res = _run_check_d(tmp_path, "W24-S2-E", {
        "path1": {"route": "path1", "verdict": "approved"},
        "path2": {"route": "path2", "verdict": "approved"},
        "path3": {"route": "path3", "verdict": "approved_with_findings"},  # 词表外
    })
    assert res.passed is False, f"含词表外 verdict 应 fail：{res.samples}"
    entries = res.samples.get("review_files", [])
    bad = [e for e in entries if e.get("unknown_verdict") == "approved_with_findings"]
    assert len(bad) == 1, f"应标记 1 条 unknown_verdict=approved_with_findings：{entries}"


def test_check_d_all_skip_no_enabled_path_fails(tmp_path):
    """边界护栏（DP11）：全 skip（启用 0 路）→ fail（不能 0>=0 假通过放过『无人评审』）。
    逐项独立 assert：passed=False + 启用路数=0。"""
    res = _run_check_d(tmp_path, "W24-S2-F", {
        "path1": {"route": "path1", "decision": "skipped", "reason": "p1=false"},
        "path2": {"route": "path2", "decision": "skipped", "reason": "p2=false"},
        "path3": {"route": "path3", "decision": "skipped", "reason": "p3=false"},
    })
    assert res.passed is False, f"全 skip（启用 0 路）应 fail（无人评审不放过）：{res.samples}"
    assert res.samples.get("enabled_paths") == 0, f"启用路数应为 0：{res.samples}"


def test_check_d_changes_requested_blocks(tmp_path):
    """回归护栏（DP11）：含 changes_requested（启用路·非 skip）→ fail（approved < 启用路数）。
    逐项独立 assert。"""
    res = _run_check_d(tmp_path, "W24-S2-G", {
        "path1": {"route": "path1", "verdict": "approved"},
        "path2": {"route": "path2", "verdict": "approved"},
        "path3": {"route": "path3", "verdict": "changes_requested"},
    })
    assert res.passed is False, f"含 changes_requested 应 fail：{res.samples}"
    assert res.metric == 2, f"approved 计数应 2：{res.samples}"
    assert res.samples.get("enabled_paths") == 3, \
        f"启用路数应为 3（changes_requested 计入分母）：{res.samples}"
