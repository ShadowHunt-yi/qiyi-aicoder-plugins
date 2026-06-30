"""W22-S1（F3-B）— ship-gate check 失明治根（STAGE_NATIVE_STEP2 分支补查·消假绿）。

性质（S2 故障驱动治根·RFC node UBm8wRcioicDmHkLVT3c0hJVnIb §3·评审通过 2026-06-07）：
  check_prompts_hook 的 STAGE_NATIVE_STEP2 分支（L2985 提前 return）只查 agent（残留 + plugin
  全 10 在位），**不查 ship-gate**——Step2 使用态用户跑 `--mode check` 即便 ship-gate hook
  缺失/损坏/无法 --print-prompt 也假绿（prompts_hook=ok·门禁地基缺失却无信号）。
  F3-B 治根：复用 _check_ship_gate helper（同 Step1 / STAGE_DEV），在 STAGE_NATIVE_STEP2
  return 前调用并把异常并入 prompts_hook detail（不升第 7 项·保 W20-round3 决策）。

约束：stdlib-only / tmp_path 隔离 fake HOME + SKY_AGENTS_TARGET 注入（host 零接触·
  ⛔ 禁动真实 ~/.claude/）/ 跨平台 Path API /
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

_spec = importlib.util.spec_from_file_location("qiyi_env_check_w22s1_step2", ENV_CHECK_PY)
ec = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ec
_spec.loader.exec_module(ec)

TEN_MANAGED = ec.MANAGED_AGENT_NAMES


def _seed_native_plugin(plugin_root: Path, agents) -> Path:
    """mock plugin：plugin/agents/ 含 agents 子集的 sky-*.md（其余未迁）。"""
    native = plugin_root / "agents"
    native.mkdir(parents=True, exist_ok=True)
    for n in agents:
        src = TEMPLATES_AGENTS / f"{n}.md"
        (native / f"{n}.md").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return native


def _seed_use_mode(tmp_path, monkeypatch):
    """隔离 fake HOME（host 零接触）+ 使用态业务项目根（is_self_repo=False）。

    返回 (iso_home, biz_root, agents_dir)：agents_dir = fake ~/.claude/agents/（空·纯净无残留）。
    ship-gate 默认**不装**（scripts/ 不建）→ 默认 gate 缺失态。
    """
    iso_home = tmp_path / "iso_HOME"
    (iso_home / ".claude").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(iso_home))
    agents_dir = iso_home / ".claude" / "agents"
    agents_dir.mkdir(parents=True)
    biz = tmp_path / "sky-policy-review"
    biz.mkdir()
    assert ec.is_self_repo(biz) is False  # 前置：使用态
    return iso_home, biz, agents_dir


def _install_real_ship_gate(iso_home: Path) -> Path:
    """把真实 ship-gate 模板装到 fake ~/.claude/scripts/qiyi-ship-gate.py（可 --print-prompt）。"""
    scripts = iso_home / ".claude" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    gate = scripts / "qiyi-ship-gate.py"
    gate.write_text(SHIP_GATE_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    return gate


# ═════════════════════════════════════════════════════════════════════════════
# AC3（核心·真红）：STAGE_NATIVE_STEP2 + ship-gate 缺失 → status != ok（不静默吞）
#   前置 Step2 正确态：agents_dir 无残留 + plugin 全 10 原生在位（排除 agent 维度噪声）。
# ═════════════════════════════════════════════════════════════════════════════
def test_step2_ship_gate_missing_not_ok(tmp_path, monkeypatch):
    """STAGE_NATIVE_STEP2（agent 正确态）+ ship-gate 缺失 → prompts_hook status != ok。"""
    iso_home, biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    plugin_root = tmp_path / "plugin"
    _seed_native_plugin(plugin_root, TEN_MANAGED)  # plugin 全 10 原生 → Step2 正确态
    # 前置：STAGE_NATIVE_STEP2
    assert ec._detect_agent_stage(biz, plugin_root=plugin_root) == ec.STAGE_NATIVE_STEP2
    # ship-gate 缺失（scripts/ 未建）
    assert not (iso_home / ".claude" / "scripts" / "qiyi-ship-gate.py").exists()

    ph = ec.check_prompts_hook(biz, agents_dir=agents_dir,
                               templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)
    assert ph["status"] != "ok", (
        "STAGE_NATIVE_STEP2 + ship-gate 缺失应让 prompts_hook status != ok（消假绿·ship-gate 不静默吞）·"
        f"实际 status={ph['status']!r} detail={ph.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# AC5（核心·真红）：STEP2 ship-gate 异常态 detail 含 "ship-gate"
# ═════════════════════════════════════════════════════════════════════════════
def test_step2_ship_gate_missing_detail_has_signal(tmp_path, monkeypatch):
    """STAGE_NATIVE_STEP2 + ship-gate 缺失 → detail 含 "ship-gate" 异常信号。"""
    iso_home, biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    plugin_root = tmp_path / "plugin"
    _seed_native_plugin(plugin_root, TEN_MANAGED)
    assert not (iso_home / ".claude" / "scripts" / "qiyi-ship-gate.py").exists()

    ph = ec.check_prompts_hook(biz, agents_dir=agents_dir,
                               templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)
    assert "ship-gate" in ph["detail"], (
        "STAGE_NATIVE_STEP2 ship-gate 异常的 detail 应含 ship-gate 信号（用户可见装不了原因）·"
        f"实际 detail={ph['detail']!r}")


# ═════════════════════════════════════════════════════════════════════════════
# AC4（真红）：STEP2 + ship-gate 存在但 --print-prompt 无输出 → status != ok
# ═════════════════════════════════════════════════════════════════════════════
def test_step2_ship_gate_exists_but_no_print_not_ok(tmp_path, monkeypatch):
    """STAGE_NATIVE_STEP2 + ship-gate 存在但 --print-prompt 无输出 → status != ok。"""
    iso_home, biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    plugin_root = tmp_path / "plugin"
    _seed_native_plugin(plugin_root, TEN_MANAGED)
    scripts = iso_home / ".claude" / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    gate = scripts / "qiyi-ship-gate.py"
    gate.write_text("import sys\nsys.exit(0)\n", encoding="utf-8")  # 退 0 但 stdout 空
    assert gate.exists()

    ph = ec.check_prompts_hook(biz, agents_dir=agents_dir,
                               templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)
    assert ph["status"] != "ok", (
        "STAGE_NATIVE_STEP2 + ship-gate 存在但 --print-prompt 无输出应让 status != ok（消假绿）·"
        f"实际 status={ph['status']!r} detail={ph.get('detail')!r}")


# ═════════════════════════════════════════════════════════════════════════════
# 护栏（防误降级）：STEP2 + ship-gate 正常 + agent 正确态 → 仍 ok
# ═════════════════════════════════════════════════════════════════════════════
def test_step2_ship_gate_ok_not_falsely_downgraded(tmp_path, monkeypatch):
    """STAGE_NATIVE_STEP2 + agent 正确态 + ship-gate 正常 → 仍 ok（不误降级 agent 判据）。"""
    iso_home, biz, agents_dir = _seed_use_mode(tmp_path, monkeypatch)
    plugin_root = tmp_path / "plugin"
    _seed_native_plugin(plugin_root, TEN_MANAGED)
    gate = _install_real_ship_gate(iso_home)
    assert gate.exists()

    ph = ec.check_prompts_hook(biz, agents_dir=agents_dir,
                               templates_root=TEMPLATES_AGENTS, plugin_root=plugin_root)
    assert ph["status"] == "ok", (
        "STAGE_NATIVE_STEP2 agent 正确态 + ship-gate 正常应仍 ok（不误降级）·"
        f"实际 status={ph['status']!r} detail={ph.get('detail')!r}")


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
