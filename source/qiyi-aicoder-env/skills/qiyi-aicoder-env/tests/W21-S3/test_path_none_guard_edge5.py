"""W21-S3 round2 簇 3 · EDGE-5 — 处置清单含 None / 非 str 元素时跳过不崩（Path(None) TypeError）。

绑 reviewer-edgecase EDGE-5：三处 `Path(p)` 循环 except 只 `except OSError`·但 `Path(None)` /
`Path(123)` 抛 TypeError（非 OSError 子类·不被捕获）→ repair_four_treatments 整体崩。
三处：
  - _clean_plugin_cache（cache_old 清单元素）
  - _clean_residual_worktrees（worktree 清单元素）
  - repair_four_treatments 冗余处置（redundant copies[1:] 元素）

修复（簇 3）：每处循环内首行 `if not isinstance(p, (str, os.PathLike)): continue`
  （None / int 等非法元素跳过·None 不是 str/PathLike 自动被挡）·合法元素仍正常处置。

铁律（W15 D1-F）：禁 `assert a or b`·多判据拆独立 assert。
隔离：tmp_path + monkeypatch HOME·绝不碰真实 ~/.claude/plugins / .claude/worktrees。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import (  # noqa: E402
    _clean_plugin_cache,
    _clean_residual_worktrees,
    repair_four_treatments,
)


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _write_installed_plugins(home: Path, version: str) -> Path:
    f = home / ".claude" / "plugins" / "installed_plugins.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "version": 2,
        "plugins": {
            "qiyi-aicoder-env@qiyi-open": [
                {"scope": "user", "installPath": str(home), "version": version}
            ]
        },
    }
    f.write_text(json.dumps(data), encoding="utf-8")
    return f


# ---------------------------------------------------------------------------
# EDGE-5 处 1：_clean_plugin_cache 清单含 None / 非 str
# ---------------------------------------------------------------------------

def test_clean_plugin_cache_skips_none_and_nonstr_not_crash(tmp_path, monkeypatch):
    """EDGE-5 处1：cache_old 含 None / int → 跳过不崩·合法元素仍正常清理。

    前置须写规范 installed（current 规范·否则 fail-closed 提前返 [] 进不了循环）。
    旧实现遇 None → Path(None) 抛 TypeError 穿透崩 → 测试红。
    独立断言：① 不抛 · ② 合法旧版被清 · ③ 当前版保留。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    cache_root = (iso_home / ".claude" / "plugins" / "cache"
                  / "qiyi-open" / "qiyi-aicoder-env")
    for v in ["3.4.0", "3.5.0"]:
        d = cache_root / v
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text(f"# v{v}\n", encoding="utf-8")
    _write_installed_plugins(iso_home, "3.5.0")  # current 规范

    # 清单含合法旧版 + None + int + 合法当前版（非法元素须被跳过不崩）
    cache_old = [str(cache_root / "3.4.0"), None, 123, str(cache_root / "3.5.0")]

    cleaned = _clean_plugin_cache(cache_old)  # 旧实现 Path(None) 抛 TypeError → 红

    # ① 合法旧版被清
    assert not (cache_root / "3.4.0").exists(), "合法旧版 3.4.0 应被清"
    # ② 当前版保留（非法元素不影响当前版保护）
    assert (cache_root / "3.5.0").is_dir(), "当前版 3.5.0 应保留"
    # ③ 回执只含合法被清项（None/int 不入回执）
    assert cleaned == [str(cache_root / "3.4.0")], f"回执应只含合法被清旧版：{cleaned}"


# ---------------------------------------------------------------------------
# EDGE-5 处 2：_clean_residual_worktrees 清单含 None / 非 str
# ---------------------------------------------------------------------------

def test_clean_residual_worktrees_skips_none_and_nonstr_not_crash(tmp_path, monkeypatch):
    """EDGE-5 处2：worktree 清单含 None / int → 跳过不崩·合法 worktree 仍正常清。

    旧实现遇 None → Path(None) 抛 TypeError 穿透崩 → 测试红。
    独立断言：① 合法 worktree 被清 · ② 回执只含合法项。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    worktrees_root = tmp_path / "proj" / ".claude" / "worktrees"
    wt = worktrees_root / "agent-deadbeef"
    (wt / "checks").mkdir(parents=True)
    (wt / "checks" / "x.py").write_text("# residual\n", encoding="utf-8")

    # 清单含合法 worktree + None + int（非法元素须被跳过不崩）
    worktree_paths = [str(wt), None, 456]

    cleaned = _clean_residual_worktrees(worktree_paths)  # 旧实现 Path(None) 抛 TypeError → 红

    # ① 合法 worktree 被清干净
    assert not wt.exists(), "合法残留 worktree 应被清"
    # ② 回执只含合法被清项（None/int 不入回执）
    assert cleaned == [str(wt)], f"回执应只含合法被清 worktree：{cleaned}"


# ---------------------------------------------------------------------------
# EDGE-5 处 3：repair_four_treatments 冗余处置 copies[1:] 含 None / 非 str
# ---------------------------------------------------------------------------

def test_repair_redundant_copies_skips_none_and_nonstr_not_crash(tmp_path, monkeypatch):
    """EDGE-5 处3：redundant copies[1:] 含 None / int → 跳过不崩·合法冗余副本仍被删。

    场景：copies = [全局权威, 合法冗余副本, None, 789]。
    独立断言：① 权威保留 · ② 合法冗余被删 · ③ 回执只含合法删除项。
    """
    iso_home = tmp_path / "iso_HOME"
    monkeypatch.setenv("HOME", str(iso_home))

    name = "feedback_rfc_traps.md"
    # ⚠️ W21-S7 收编-E（CR-3 删前 sha256 比对）后：合法冗余副本 == 权威源（字节一致·真冗余）
    #   才会被删（内容不等则保守保留）。两处 seed 相同内容（旧不同内容仅测试辨认手法）→ 真冗余正常删
    #   → 本测「None/int 跳过不崩 + 合法冗余删 + 回执只含合法项」断言全部不变。
    legit_content = "# 合法冗余副本（与权威源同源·字节一致）\n"
    authoritative = iso_home / ".claude" / "memory" / name
    _write(authoritative, legit_content)
    legit_redundant = tmp_path / "proj" / ".sky" / "memory" / name
    _write(legit_redundant, legit_content)

    diagnosis = {
        "drift": {"global_agents": []},
        "orphan_residual": {"global_agents": [], "project_agents": []},
        # copies[0]=权威·copies[1:] 含合法副本 + None + int（非法须跳过不崩）
        "redundant": {name: [str(authoritative), str(legit_redundant), None, 789]},
        "pileup": {"cache_old": [], "worktrees": []},
    }

    rep = repair_four_treatments(diagnosis)  # 旧实现 Path(None) 抛 TypeError → 红
    # 注：簇 1 已为此处加 isinstance guard·本测验证 guard 行为 + 防回归

    # ① 权威保留
    assert authoritative.exists(), f"基线权威被误删：{authoritative}"
    # ② 合法冗余副本被删
    assert not legit_redundant.exists(), f"合法冗余副本未被删：{legit_redundant}"
    # ③ 回执只含合法删除项（None/int 不入回执）
    assert rep["redundant_removed"] == [str(legit_redundant)], (
        f"回执应只含合法删除冗余副本：{rep['redundant_removed']}"
    )
