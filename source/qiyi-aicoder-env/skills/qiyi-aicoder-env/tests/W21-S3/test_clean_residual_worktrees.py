"""W21-S3 — _clean_residual_worktrees edgecase（残留 worktree 清理·安全边界）。

绑 contract W21-S3 design_point _clean_residual_worktrees + AC5。
§3.2 实测：2 个 .claude/worktrees/agent-* 残留。

铁律（真删安全第一）：全程 tmp_path 隔离·绝不碰真实 .claude/worktrees。
独立断言（W15 D1-F）：禁 a or b。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

from qiyi_env_check import _clean_residual_worktrees  # noqa: E402


def test_w21_s3_clean_worktrees_removes_non_empty_dir(tmp_path):
    """整目录删干净（worktree 含子文件·验非空目录也能删·rmtree 语义）。"""
    wt = tmp_path / "proj" / ".claude" / "worktrees" / "agent-deadbeef"
    (wt / "checks").mkdir(parents=True)
    (wt / "checks" / "qiyi_env_check.py").write_text("# residual copy\n", encoding="utf-8")
    (wt / ".git").write_text("gitdir: ../../.git/worktrees/agent-deadbeef\n", encoding="utf-8")

    cleaned = _clean_residual_worktrees([str(wt)])

    assert not wt.exists(), "残留 worktree 整目录未删干净（含子文件）"
    assert len(cleaned) == 1, f"清理回执数不对：{cleaned}"


def test_w21_s3_clean_worktrees_missing_path_failsafe(tmp_path):
    """fail-safe：路径不存在 → 跳过不崩（保护 > 报告·不抛异常）。"""
    ghost = tmp_path / "proj" / ".claude" / "worktrees" / "agent-ghost"
    # 不创建 ghost（模拟诊断后被外部删除的竞态）
    cleaned = _clean_residual_worktrees([str(ghost)])

    # 不崩溃·该路径不计入清理回执（已不存在）
    assert ghost not in [Path(x) for x in cleaned], "不存在的路径不应计入清理回执"


def test_w21_s3_clean_worktrees_only_given_candidates(tmp_path):
    """只删传入的候选·不扫描误删兄弟目录（处置严格据 S2 诊断清单·不自行扩大范围）。"""
    root = tmp_path / "proj" / ".claude" / "worktrees"
    target = root / "agent-todelete"
    sibling = root / "agent-keepme"
    target.mkdir(parents=True)
    sibling.mkdir(parents=True)
    (target / "x").write_text("x\n", encoding="utf-8")
    (sibling / "y").write_text("y\n", encoding="utf-8")

    # 只把 target 列入诊断清单（sibling 未列入·不该被删）
    cleaned = _clean_residual_worktrees([str(target)])

    assert not target.exists(), "诊断清单内的残留 worktree 未删"
    assert sibling.exists(), "诊断清单外的 worktree 被误删（处置擅自扩大范围！）"
    assert len(cleaned) == 1, f"清理回执数不对：{cleaned}"


def test_w21_s3_clean_worktrees_empty_list_noop(tmp_path):
    """空清单 → no-op（无堆积时不动手·幂等）。"""
    cleaned = _clean_residual_worktrees([])
    assert cleaned == [], "空清单应 no-op 返回空"
