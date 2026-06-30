"""W23-S3 — CONVERGE_DEV_NEVER 兼容期双认（旧名 + 新名 flag 共认）。

机械绑 contract.yaml acceptance::test_gate_dual_recognizes_old_and_new_flag_names
（W23-S3-DP1）+ uat/W23-S3.md AC1/AC2。

D4 兼容期双认（评审通过 2026-06-08）：gate/收编黑名单 CONVERGE_DEV_NEVER 同时认旧名
（.unit-pass 等·存量 card-bus/ai-approval 历史产物）+ 新名（.unit-pass.yaml 等·新落地）。
旧名退役 N 值 RFC 未定 → 代码注释留 TODO（本次只双认不移除）。

⛔ 铁律（W15 D1-F）：禁 assert X or Y·逐项拆独立 assert。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w23s3a", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)

CONVERGE_DEV_NEVER = ec.CONVERGE_DEV_NEVER

# 7 个运行时 flag（旧名）— AC2 全覆盖
_RUNTIME_FLAGS_OLD = (
    ".dev-done", ".unit-pass", ".mock-integration-pass",
    ".planner-done", ".evaluator-pass", ".agent-done", ".agent-heartbeat",
)


def test_gate_dual_recognizes_old_and_new_flag_names():
    never = set(CONVERGE_DEV_NEVER)
    # 抽样独立断言（contract 指定）
    assert ".unit-pass" in never  # 旧名兼容期保留
    assert ".unit-pass.yaml" in never  # 新名加入
    assert ".dev-done" in never  # 旧名保留
    assert ".dev-done.yaml" in never  # 新名加入


def test_all_seven_runtime_flags_dual_recognized():
    """AC2：7 个运行时 flag 旧名 + 新名各一条·共认（逐条独立断言·W15 D1-F）。"""
    never = set(CONVERGE_DEV_NEVER)
    for old in _RUNTIME_FLAGS_OLD:
        assert old in never  # 旧名保留
        assert (old + ".yaml") in never  # 新名加入
