"""W22-S3（v4.1.1 追认·补边界缺口）— check_claude_md 全局缺场景分流优先级边界。

性质（无新代码·锚定 v4.1.1 bug2 既有改动点的未测边界·UAT W22-S3 AC4「改动点均有测试锚定」）：
  v4.1.1 bug2 给 check_claude_md 加 is_self_repo 分流（开发仓走 _proj_claude_md_ok 豁免·
  业务项目走 _claude_md_section_synced 封条块判据）。既有 test_check_claude_md_section_drift
  覆盖了「业务漂移 / 业务 synced / 开发仓漂移豁免 / 谓词×converge 5 态一致」，但**未锚定**：
  「全局 CLAUDE.md 缺场景分流铁律」→ broken **优先于** is_self_repo 分流（L2851 短路）。
  本边界确认 v4.1.1 加分流后全局优先级未被打乱（开发仓 + 业务项目两侧都先判全局缺 → broken）。

  ⛔ 纯补边界·无 prod 代码改动·无新 design_point（追认靠复盘 + 既有测试兜底）。

约束：stdlib-only / tmp_path 隔离 fake HOME（⛔ 禁动真实 ~/.claude/）/ ⛔ 禁 `assert X or Y`。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W22-S3/ 子目录下 → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/）。
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w22s3", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)


@pytest.fixture
def fake_home_no_global_routing(tmp_path, monkeypatch):
    """fake HOME + 全局 CLAUDE.md **缺**「场景分流」（global_ok=False·触发 L2851 broken 短路）。"""
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    # 全局 CLAUDE.md 不含「场景分流」（或不存在）→ global_ok=False
    (iso_home / ".claude" / "CLAUDE.md").write_text("# 全局\n无铁律段\n", encoding="utf-8")
    return iso_home


def _make_dev_repo(tmp_path: Path) -> Path:
    dev_repo = tmp_path / "qiyi-aicoder-env"
    dev_repo.mkdir()
    (dev_repo / "DEV-REPO-MARKER.md").write_text(
        f"---\n{ec.MARKER_DEV_REPO_TOKEN}\n---\n# dev marker\n", encoding="utf-8")
    return dev_repo


# ═════════════════════════════════════════════════════════════════════════════
# 边界 1：开发仓 + 全局缺场景分流 → broken（全局优先于 is_self_repo 分流·v4.1.1 分流未打乱优先级）
#   逐项拆独立 assert（⛔ 禁 assert X or Y）。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_repo_global_missing_routing_is_broken_first(tmp_path, fake_home_no_global_routing):
    """开发仓 + 全局缺场景分流 → broken（先于 is_self_repo 分流·非走开发仓 §3 missing/ok 分支）。"""
    dev_repo = _make_dev_repo(tmp_path)
    assert ec.is_self_repo(dev_repo) is True  # 前置：开发仓（仍应被全局短路抢先）
    # 即便项目 §3 在位也不影响——全局缺优先
    (dev_repo / "CLAUDE.md").write_text(
        "# 项目\n研发流程（canonical）\n", encoding="utf-8")

    item = ec.check_claude_md(dev_repo)
    assert item["status"] == "broken", (
        f"全局缺场景分流应优先判 broken（先于 is_self_repo 分流）·实际 status={item['status']!r}")
    assert item["repairable"] is False, (
        f"全局缺 broken 不自动改全局·repairable=False（既有行为）·实际 {item.get('repairable')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# 边界 2：业务项目 + 全局缺场景分流 → broken（同优先级·两侧对称·v4.1.1 分流未打乱）
# ═════════════════════════════════════════════════════════════════════════════
def test_biz_global_missing_routing_is_broken_first(tmp_path, fake_home_no_global_routing):
    """业务项目 + 全局缺场景分流 → broken（先于封条块判据分支·两侧对称）。"""
    biz = tmp_path / "my-biz-project"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False  # 前置：业务项目

    item = ec.check_claude_md(biz)
    assert item["status"] == "broken", (
        f"业务项目全局缺场景分流应优先判 broken（先于封条块判据分支）·实际 status={item['status']!r}")
    assert item["repairable"] is False, (
        f"全局缺 broken repairable=False（既有行为）·实际 {item.get('repairable')!r}")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
