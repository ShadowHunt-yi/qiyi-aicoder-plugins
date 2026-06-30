"""W22-S1（F3-B）— ship-gate check 失明治根（STAGE_DEV 分支补查·消假绿）。

性质（S2 故障驱动治根·RFC node UBm8wRcioicDmHkLVT3c0hJVnIb §3·评审通过 2026-06-07）：
  check_prompts_hook 的 STAGE_DEV 分支（L2958 提前 return）只查 agent（项目级装齐 + 全局无残留），
  **不查 ship-gate**——开发仓跑 `--mode check` 即便 ship-gate hook 缺失/损坏/无法 --print-prompt
  也假绿（prompts_hook=ok·all_ok=True·门禁地基缺失却无信号）。
  F3-B 治根：把 Step1 分支的 ship-gate 检查（gate_exists/gate_prints）抽成 helper（_check_ship_gate），
  在 STAGE_DEV return 前调用并把异常并入 prompts_hook detail（不升第 7 项·保 W20-round3 决策）。

判据零分叉：ship-gate 仍归并 prompts_hook（W20-round3 edge1 同精神·broken 不静默吞 → status != ok）。

约束：stdlib-only / tmp_path 隔离 fake HOME（⛔ 禁动真实 ~/.claude/）/ 跨平台 Path API /
  ⛔ 禁 `assert X or Y` 二选一断言（W15 D1-F·多判据拆独立 assert）。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

# tests/W22-S1/ 子目录下 → parent.parent.parent = SKILL_ROOT（code-root skills/qiyi-aicoder-env/）。
SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
ENV_CHECK_PY = SKILL_ROOT / "checks" / "qiyi_env_check.py"
TEMPLATES_AGENTS = SKILL_ROOT / "templates" / "agents"
SHIP_GATE_TEMPLATE = SKILL_ROOT / "templates" / "ship-gate" / "qiyi-ship-gate.py"

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w22s1_dev", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)

TEN_MANAGED = ec.MANAGED_AGENT_NAMES


def _make_dev_repo(tmp_path: Path) -> Path:
    """造 is_self_repo=True 的开发仓 fixture（三判据 AND：目录名 + 明牌 + frontmatter 暗号）。"""
    dev_repo = tmp_path / "qiyi-aicoder-env"
    dev_repo.mkdir()
    (dev_repo / "DEV-REPO-MARKER.md").write_text(
        f"---\n{ec.MARKER_DEV_REPO_TOKEN}\n---\n# dev repo marker (test fixture)\n",
        encoding="utf-8")
    return dev_repo


def _install_project_agents(dev_repo: Path, names) -> Path:
    """把指定 agent 从 TEMPLATES_AGENTS 复制到项目级 .claude/agents/（内容==源）。"""
    proj = dev_repo / ".claude" / "agents"
    proj.mkdir(parents=True, exist_ok=True)
    for n in names:
        src = TEMPLATES_AGENTS / f"{n}.md"
        (proj / f"{n}.md").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return proj


def _install_real_ship_gate(iso_home: Path) -> Path:
    """把真实 ship-gate 模板装到 fake ~/.claude/scripts/qiyi-ship-gate.py（可 --print-prompt）。"""
    scripts = iso_home / ".claude" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    gate = scripts / "qiyi-ship-gate.py"
    gate.write_text(SHIP_GATE_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    return gate


@pytest.fixture
def fake_global_agents(tmp_path, monkeypatch):
    """隔离 fake HOME + 空全局 agents 目录（⛔ 不污染真实 ~/.claude/agents/）。

    返回 (iso_home, global_agents)。ship-gate 默认**不装**（scripts/ 不建）→ 默认 gate 缺失态。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    global_agents = iso_home / ".claude" / "agents"
    global_agents.mkdir(parents=True)
    return iso_home, global_agents


# ═════════════════════════════════════════════════════════════════════════════
# AC1（核心·真红）：STAGE_DEV + ship-gate 缺失 → status != ok（不静默吞）
#   反例（当前 bug）：STAGE_DEV 分支不查 ship-gate → ship-gate 缺失也 ok（假绿）。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_stage_ship_gate_missing_not_ok(tmp_path, fake_global_agents):
    """开发仓 STAGE_DEV（agent 正确态）+ ship-gate 缺失 → prompts_hook status != ok。"""
    iso_home, global_agents = fake_global_agents
    dev_repo = _make_dev_repo(tmp_path)
    # 前置：is_self_repo + STAGE_DEV
    assert ec.is_self_repo(dev_repo) is True
    assert ec._detect_agent_stage(dev_repo) == ec.STAGE_DEV
    # agent 正确态（项目级装齐全 10 ==源 + 全局空）→ 排除 agent 维度噪声·只暴露 ship-gate 缺失
    _install_project_agents(dev_repo, TEN_MANAGED)
    assert ec._project_agents_installed(dev_repo, TEMPLATES_AGENTS) is True
    # ship-gate 缺失（scripts/ 未建）
    assert not (iso_home / ".claude" / "scripts" / "qiyi-ship-gate.py").exists()

    ph = ec.check_prompts_hook(dev_repo, agents_dir=global_agents,
                               templates_root=TEMPLATES_AGENTS)
    assert ph["status"] != "ok", (
        "STAGE_DEV + ship-gate 缺失应让 prompts_hook status != ok（消假绿·ship-gate 不静默吞）·"
        f"实际 status={ph['status']!r} detail={ph.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# AC5（核心·真红）：STAGE_DEV ship-gate 异常态 detail 含 "ship-gate"（用户可见原因）
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_stage_ship_gate_missing_detail_has_signal(tmp_path, fake_global_agents):
    """开发仓 STAGE_DEV + ship-gate 缺失 → detail 含 "ship-gate" 异常信号（用户可见原因）。"""
    iso_home, global_agents = fake_global_agents
    dev_repo = _make_dev_repo(tmp_path)
    _install_project_agents(dev_repo, TEN_MANAGED)
    assert not (iso_home / ".claude" / "scripts" / "qiyi-ship-gate.py").exists()

    ph = ec.check_prompts_hook(dev_repo, agents_dir=global_agents,
                               templates_root=TEMPLATES_AGENTS)
    assert "ship-gate" in ph["detail"], (
        "STAGE_DEV ship-gate 异常的 detail 应含 ship-gate 信号（用户可见装不了原因）·"
        f"实际 detail={ph['detail']!r}")


# ═════════════════════════════════════════════════════════════════════════════
# AC2（真红）：STAGE_DEV + ship-gate 存在但 --print-prompt 无输出 → status != ok
#   伪造一个不产 stdout / 非零退出的 gate（占位文件·非真模板）。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_stage_ship_gate_exists_but_no_print_not_ok(tmp_path, fake_global_agents):
    """STAGE_DEV + ship-gate 存在但 --print-prompt 无输出 → status != ok。"""
    iso_home, global_agents = fake_global_agents
    dev_repo = _make_dev_repo(tmp_path)
    _install_project_agents(dev_repo, TEN_MANAGED)
    # gate 存在但 --print-prompt 不产输出（无打印的占位脚本）
    scripts = iso_home / ".claude" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    gate = scripts / "qiyi-ship-gate.py"
    gate.write_text("import sys\nsys.exit(0)\n", encoding="utf-8")  # 退 0 但 stdout 空
    assert gate.exists()

    ph = ec.check_prompts_hook(dev_repo, agents_dir=global_agents,
                               templates_root=TEMPLATES_AGENTS)
    assert ph["status"] != "ok", (
        "STAGE_DEV + ship-gate 存在但 --print-prompt 无输出应让 status != ok（消假绿）·"
        f"实际 status={ph['status']!r} detail={ph.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# AC8（护栏·真红/防误降级）：STAGE_DEV + ship-gate 正常（exists + print）+ agent 正确态 → ok
#   ship-gate 正常时不得把原 agent ok 判据误降级（F3-B 只在 ship-gate 异常时降级）。
# ═════════════════════════════════════════════════════════════════════════════
def test_dev_stage_ship_gate_ok_not_falsely_downgraded(tmp_path, fake_global_agents):
    """STAGE_DEV + agent 正确态 + ship-gate 正常 → 仍 ok（ship-gate 正常不误降级 agent 判据）。"""
    iso_home, global_agents = fake_global_agents
    dev_repo = _make_dev_repo(tmp_path)
    _install_project_agents(dev_repo, TEN_MANAGED)
    assert ec._project_agents_installed(dev_repo, TEMPLATES_AGENTS) is True
    gate = _install_real_ship_gate(iso_home)
    assert gate.exists()

    ph = ec.check_prompts_hook(dev_repo, agents_dir=global_agents,
                               templates_root=TEMPLATES_AGENTS)
    assert ph["status"] == "ok", (
        "STAGE_DEV agent 正确态 + ship-gate 正常应仍 ok（ship-gate 正常不误降级）·"
        f"实际 status={ph['status']!r} detail={ph.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# AC6/AC7（契约护栏·真红）：run_check 仍返回 6 项·ship-gate 归并 prompts_hook·不升第 7 项
#   逐项拆独立 assert（⛔ 禁 assert X or Y）。
# ═════════════════════════════════════════════════════════════════════════════
def test_run_check_still_six_items_after_f3b(tmp_path, fake_global_agents):
    """F3-B 抽 helper + 两分支补查后 run_check 仍 6 项·item 名单不变·ship-gate 不升第 7 项。"""
    iso_home, global_agents = fake_global_agents
    dev_repo = _make_dev_repo(tmp_path)
    _install_project_agents(dev_repo, TEN_MANAGED)

    results = ec.run_check(dev_repo, agents_target=global_agents)
    assert len(results) == 6  # 6 项不变·ship-gate 不升第 7 项
    items = {r["item"] for r in results}
    assert "CLAUDE.md" in items
    assert "BMAD" in items
    assert "prompts_hook" in items
    assert "pack" in items
    assert "dev_skeleton" in items
    assert "global_identity" in items
    assert "ship-gate" not in items  # ship-gate 归并 prompts_hook·非独立项


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
