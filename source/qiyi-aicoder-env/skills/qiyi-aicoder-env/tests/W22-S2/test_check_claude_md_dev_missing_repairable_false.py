"""W22-S2（#2）— 开发仓 §3 缺失 repairable 误导治根（对齐 heal_self_repo §3 豁免）。

性质（S2 故障驱动治根·RFC node UBm8wRcioicDmHkLVT3c0hJVnIb §4·评审通过 2026-06-07）：
  check_claude_md 开发仓分支（is_self_repo=True）§3 缺失原报 _item(..., repairable=True)——但
  heal_self_repo §3 是**豁免不收敛**（开发仓 CLAUDE.md 是手写工作副本·heal 不自动补 §3）。
  → check 报 repairable=True 而 repair 侧豁免不动 → run_repair 复检永远 missing（永远修不好的
  missing 循环·check/repair 判据分叉·与 W22-S1 同根因「check/repair 判据分叉」）。
  #2 治根：repairable=True → False + detail 改「开发仓 §3 缺失·heal 豁免不自动补·需人工补段后重跑」。

约束：stdlib-only / tmp_path 隔离 fake HOME（⛔ 禁动真实 ~/.claude/）/ 跨平台 Path API /
  ⛔ 禁 `assert X or Y` 二选一断言（W15 D1-F·拆独立 assert：status == missing + repairable is False）。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W22-S2/ 子目录下 → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/）。
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w22s2", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


def _make_dev_repo(tmp_path: Path) -> Path:
    """造 is_self_repo=True 的开发仓 fixture（三判据 AND：目录名 + 明牌 + frontmatter 暗号）。"""
    dev_repo = tmp_path / "qiyi-aicoder-env"
    dev_repo.mkdir()
    (dev_repo / "DEV-REPO-MARKER.md").write_text(
        f"---\n{ec.MARKER_DEV_REPO_TOKEN}\n---\n# dev repo marker (test fixture)\n",
        encoding="utf-8")
    return dev_repo


@pytest.fixture
def global_scenario_ok(tmp_path, monkeypatch):
    """隔离 fake HOME + 全局 CLAUDE.md 含「场景分流」（让 check_claude_md 过 global_ok 门）。

    ⛔ 不污染 host：HOME 指向 tmp_path/iso_HOME。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    (iso_home / ".claude" / "CLAUDE.md").write_text(
        "# 用户全局\n## 场景分流 铁律段\n", encoding="utf-8")
    return iso_home


# ═════════════════════════════════════════════════════════════════════════════
# AC1/AC2（核心·真红）：开发仓 §3 缺失 → status == missing 且 repairable is False
#   反例（当前 bug）：repairable=True → 与 heal_self_repo §3 豁免分叉（永远修不好循环）。
#   ⛔ 拆独立 assert（禁 assert X or Y）。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_missing_status_missing(tmp_path, global_scenario_ok):
    """开发仓（is_self_repo=True）+ §3 缺失（无项目 CLAUDE.md）→ status == missing（仍报缺·不掩盖）。"""
    dev_repo = _make_dev_repo(tmp_path)
    assert ec.is_self_repo(dev_repo) is True  # 前置：开发仓
    assert not (dev_repo / "CLAUDE.md").exists()  # 前置：§3 缺失（项目 CLAUDE.md 不存在）

    item = ec.check_claude_md(dev_repo)
    assert item["status"] == "missing", (
        f"开发仓 §3 缺失应仍报 missing（不掩盖）·实际 status={item['status']!r} detail={item.get('detail')!r}")


def test_dev_missing_repairable_false(tmp_path, global_scenario_ok):
    """开发仓 + §3 缺失 → repairable is False（heal 豁免不自动补·不可自愈·消永远修不好循环）。"""
    dev_repo = _make_dev_repo(tmp_path)
    assert ec.is_self_repo(dev_repo) is True
    assert not (dev_repo / "CLAUDE.md").exists()

    item = ec.check_claude_md(dev_repo)
    assert item["repairable"] is False, (
        "开发仓 §3 缺失应 repairable=False（对齐 heal_self_repo §3 豁免不收敛·消 check/repair 分叉）·"
        f"实际 repairable={item.get('repairable')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# AC3（真红）：异常态 detail 含「人工补段」语义（提示需人工补·非 auto-heal 可修）
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_missing_detail_has_manual_hint(tmp_path, global_scenario_ok):
    """开发仓 §3 缺失 → detail 含「人工补段」语义（提示需人工补·非 auto-heal 可修）。"""
    dev_repo = _make_dev_repo(tmp_path)
    item = ec.check_claude_md(dev_repo)
    text = item.get("detail", "") + item.get("repair_action", "")
    assert "人工补段" in text, (
        "开发仓 §3 缺失的 detail/repair_action 应含「人工补段」语义（heal 豁免·需人工补）·"
        f"实际 detail={item.get('detail')!r} repair_action={item.get('repair_action')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# AC4（护栏）：开发仓 §3 在位 → status == ok（豁免漂移·既有行为不变·零破坏）
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_section_present_still_ok(tmp_path, global_scenario_ok):
    """开发仓 §3 在位（项目 CLAUDE.md 含 §3 关键词）→ status == ok（豁免漂移·既有行为不变）。"""
    dev_repo = _make_dev_repo(tmp_path)
    # 项目 CLAUDE.md 含 §3 在位判据关键词（_proj_claude_md_ok = "研发流程" and "canonical"）
    (dev_repo / "CLAUDE.md").write_text(
        "# 项目\n## 3. 项目研发流程（canonical）\nS1/S2/S3 场景分流 + RFC 评审\n", encoding="utf-8")
    assert ec._proj_claude_md_ok((dev_repo / "CLAUDE.md").read_text(encoding="utf-8")) is True

    item = ec.check_claude_md(dev_repo)
    assert item["status"] == "ok", (
        f"开发仓 §3 在位应 ok（豁免漂移·既有行为）·实际 status={item['status']!r}")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
