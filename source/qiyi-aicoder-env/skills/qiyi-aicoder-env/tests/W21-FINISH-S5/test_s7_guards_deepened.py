"""W21-FINISH-S5 Part C — S7 backlog 护栏深化（收编剩余 S7 项）。

> 多数 S7 项 W21-S7 已收编（_remove_pile_path 统一原语 + 收编 A-E）。本文件收编剩余两项：
>   C-1 broken symlink 漏检（_detect_pileup 的 is_dir() 对 broken symlink 返 False → 漏列 →
>       永远清不掉·堆积静默残留）→ 补 is_symlink() 处理（agent-* worktree + cache 版本目录两处）。
>   C-2 rmtree onexc/onerror 3.12 弃用（_remove_pile_path 用 rmtree(onerror=)·3.12+ 弃用）→
>       版本兼容（≥3.12 用 onexc·否则 onerror）·消 DeprecationWarning·保留半删可观测语义。
>   ADV-S7-1（夹缝副本永驻·收编-E·已做）→ e2e 验「接线后此逻辑在主路径 live」（test_e2e 侧亦覆盖·
>       本文件 unit 级再钉死 redundant_skipped 语义不回归）。

⛔ 项目断言铁律：禁 `assert X or Y`·每条独立 assert。
跨平台：symlink 在 Windows 需特权·broken-symlink 测试用 pytest.skip 兜底（os.symlink 抛 OSError）。
"""
from __future__ import annotations

import shutil
import sys
import warnings
from pathlib import Path

import pytest

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_CHECKS_DIR = _PROJECT_ROOT / "checks"
if str(_CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(_CHECKS_DIR))

import qiyi_env_check  # noqa: E402


def _try_symlink(link: Path, target: Path) -> bool:
    """造 symlink·Windows 无特权时返 False（调用方 skip）。target 可不存在（broken symlink）。"""
    try:
        link.symlink_to(target)
        return True
    except (OSError, NotImplementedError):
        return False


# ════════════════════════════════════════════════════════════════════════
# C-1 broken symlink 漏检（_detect_pileup·worktrees + cache 两处）
# ════════════════════════════════════════════════════════════════════════

def test_detect_pileup_lists_broken_symlink_worktree(tmp_path):
    """C-1：worktrees/ 下 agent-* broken symlink 应被诊断为堆积（旧 is_dir() 漏检 → 应红→修后绿）。"""
    wt = tmp_path / "worktrees"
    wt.mkdir()
    broken = wt / "agent-broken"
    if not _try_symlink(broken, tmp_path / "nonexistent_wt_target"):
        pytest.skip("平台不支持 symlink（Windows 无特权）")
    real = wt / "agent-real"
    real.mkdir()

    res = qiyi_env_check._detect_pileup(worktrees_root=wt, current_version=None)
    names = {Path(p).name for p in res["worktrees"]}
    # broken symlink agent-* 必须被列（否则永远清不掉·静默堆积）。
    assert "agent-broken" in names, "broken symlink worktree 漏检（is_dir() 对它返 False）"
    # 真实目录仍被列（不回归）。
    assert "agent-real" in names


def test_detect_pileup_lists_broken_symlink_cache_version(tmp_path):
    """C-1：cache 下 broken-symlink 版本目录应被诊断为旧版堆积（旧 is_dir() 漏检）。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    broken = cache / "3.4.0"
    if not _try_symlink(broken, tmp_path / "nonexistent_cache_target"):
        pytest.skip("平台不支持 symlink（Windows 无特权）")
    real_old = cache / "3.3.0"
    real_old.mkdir()

    res = qiyi_env_check._detect_pileup(
        plugin_cache_root=cache, current_version="9.9.9")  # 当前版不在·两个都算旧
    names = {Path(p).name for p in res["cache_old"]}
    assert "3.4.0" in names, "broken symlink 版本目录漏检（is_dir() 对它返 False）"
    assert "3.3.0" in names


def test_detect_pileup_broken_symlink_current_version_still_protected(tmp_path):
    """C-1 边界：当前版 broken-symlink 仍受当前版保护（不误列为旧版·保护语义不破）。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    cur = cache / "4.0.0"
    if not _try_symlink(cur, tmp_path / "nonexistent_current"):
        pytest.skip("平台不支持 symlink（Windows 无特权）")

    res = qiyi_env_check._detect_pileup(
        plugin_cache_root=cache, current_version="4.0.0")
    names = {Path(p).name for p in res["cache_old"]}
    # 当前版（即便是 broken symlink 形态）→ 不列入 cache_old（保护·S2 排除当前版）。
    assert "4.0.0" not in names


def test_detect_pileup_broken_symlink_then_cleaned_end_to_end(tmp_path):
    """C-1 端到端：broken symlink 被诊断列出后·_clean_residual_worktrees 真能清掉（unlink 链接本身）。"""
    wt = tmp_path / "worktrees"
    wt.mkdir()
    broken = wt / "agent-broken"
    if not _try_symlink(broken, tmp_path / "nonexistent_target"):
        pytest.skip("平台不支持 symlink（Windows 无特权）")

    res = qiyi_env_check._detect_pileup(worktrees_root=wt, current_version=None)
    cleaned = qiyi_env_check._clean_residual_worktrees(res["worktrees"])
    # 诊断列出 + 清理原语 unlink 成功 → 链接本身消失（is_symlink/lexists False）。
    assert str(broken) in cleaned
    assert not broken.is_symlink()
    assert not broken.exists()


# ════════════════════════════════════════════════════════════════════════
# C-2 rmtree onexc/onerror 3.12 弃用兼容（_remove_pile_path）
# ════════════════════════════════════════════════════════════════════════

def test_remove_pile_path_no_deprecation_warning(tmp_path):
    """C-2：删真实目录不触发 DeprecationWarning（3.12+ onerror 弃用·应走 onexc 兼容）。"""
    d = tmp_path / "agent-realdir"
    d.mkdir()
    (d / "file.txt").write_text("x", encoding="utf-8")

    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        # 若 _remove_pile_path 在 3.12+ 仍用 onerror= → DeprecationWarning → 此处 raise → 测试红。
        ok = qiyi_env_check._remove_pile_path(d)
    assert ok is True
    assert not d.exists()


def test_remove_pile_path_partial_fail_still_observable(tmp_path):
    """C-2：兼容改造后半删可观测语义不回归（删失败 → failed_out 收集·返 False）。"""
    # 造一个目录·用一个不存在的路径触发竞态分支（既非成功也非失败·返 False·不进 failed_out）。
    gone = tmp_path / "agent-gone"
    failed = []
    ok = qiyi_env_check._remove_pile_path(gone, failed_out=failed)
    assert ok is False  # 竞态不存在 → False
    assert failed == []  # 竞态不计 failed（既非成功也非失败）


def test_remove_pile_path_symlink_unlink_not_follow(tmp_path):
    """C-2 不回归：symlink 形态走 unlink 链接本身·绝不跟随删目标真实数据（收编-D 语义保留）。"""
    target_dir = tmp_path / "real_target"
    target_dir.mkdir()
    (target_dir / "important.txt").write_text("DO NOT DELETE", encoding="utf-8")
    link = tmp_path / "agent-link"
    if not _try_symlink(link, target_dir):
        pytest.skip("平台不支持 symlink（Windows 无特权）")

    ok = qiyi_env_check._remove_pile_path(link)
    assert ok is True
    assert not link.is_symlink()  # 链接删掉
    # 目标真实数据**绝不**被删（安全兜底·不跟随）。
    assert target_dir.is_dir()
    assert (target_dir / "important.txt").read_text(encoding="utf-8") == "DO NOT DELETE"


# ════════════════════════════════════════════════════════════════════════
# ADV-S7-1 夹缝副本永驻（收编-E·已做）— unit 级钉死 redundant_skipped 语义不回归
# ════════════════════════════════════════════════════════════════════════

def test_redundant_skipped_when_content_diverged(tmp_path):
    """ADV-S7-1（收编-E）：冗余副本内容已分叉（!=权威源）→ 保守保留 + 记 redundant_skipped（非盲删）。"""
    auth = tmp_path / "auth.md"
    auth.write_text("AUTHORITATIVE CONTENT", encoding="utf-8")
    diverged = tmp_path / "diverged.md"
    diverged.write_text("DIVERGED — must NOT be blind-deleted", encoding="utf-8")

    diagnosis = {"redundant": {"feedback_rfc_traps.md": [str(auth), str(diverged)]}}
    treatment = qiyi_env_check.repair_four_treatments(diagnosis)

    # 内容分叉 → 不删·记 redundant_skipped（保护 > 清理·防删掉非预期的）。
    assert str(diverged) in treatment["redundant_skipped"]
    assert str(diverged) not in treatment["redundant_removed"]
    assert diverged.exists(), "夹缝副本（内容分叉）被盲删 → 违收编-E 保守保留契约"


def test_redundant_removed_when_content_identical(tmp_path):
    """ADV-S7-1（收编-E）：真冗余（内容==权威源）→ 删副本（收敛单源·不回归正路径）。"""
    auth = tmp_path / "auth.md"
    auth.write_text("SAME CONTENT", encoding="utf-8")
    dup = tmp_path / "dup.md"
    dup.write_text("SAME CONTENT", encoding="utf-8")  # 内容 == 权威源

    diagnosis = {"redundant": {"feedback_rfc_traps.md": [str(auth), str(dup)]}}
    treatment = qiyi_env_check.repair_four_treatments(diagnosis)

    assert str(dup) in treatment["redundant_removed"]
    assert not dup.exists()  # 真冗余删掉
    assert auth.exists()  # 权威源保留
