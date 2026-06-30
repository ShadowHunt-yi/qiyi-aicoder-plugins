"""W27-S1 round2 #A（high）— prompt_project_kind 非交互守门前置。

triage 结论：现仅靠 input() 抛 EOFError 兜底——stdin「打开但无数据的非 tty 管道」
（subprocess stdin=PIPE 不关 / cron）时 input() **阻塞挂死**而非抛 EOFError。
修法 = 函数开头加与身份登记 register_global_identity 同款守门：
  SKY_AUTO_HEAL_NONINTERACTIVE=1 或 stdin 非 tty → 直接 return 探测值（不碰 input·不打菜单）。

机械绑 dev/W27/contract.yaml W27-S1-DP4 + AC-S1-4（非交互软跳过语义收紧）。

⛔ 铁律：禁 assert X or Y；写路径入口隔离 fake HOME + tmp 项目根。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
CHECKS_DIR = SKILL_ROOT / "checks"
SCRIPT = CHECKS_DIR / "qiyi_env_check.py"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402

MENU_TOKEN = "请选择项目类型"  # prompt_project_kind 菜单首行关键词（stderr 可观测信号）


def _forbid_input(monkeypatch):
    """monkeypatch input 为「一碰即炸」——守门必须在碰 input 前返回（不碰 input 铁证）。"""
    def _boom(*a, **k):
        raise AssertionError("#A：非交互守门必须在碰 input() 前直接返回探测值（不碰 input）")
    monkeypatch.setattr("builtins.input", _boom)


# ═════════════ 守门路径 1：stdin 非 tty（isatty=False）═════════════

def test_prompt_guard_non_tty_returns_detected(tmp_path, monkeypatch, capsys):
    """#A：isatty=False（非 tty 管道形态）→ 不阻塞不碰 input·直接返回探测值·
    零菜单输出（逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("SKY_AUTO_HEAL_NONINTERACTIVE", raising=False)  # 专测 isatty 路径
    proj = tmp_path / "proj"
    proj.mkdir()  # 无特征文件 → 探测兜底 skill_natural_language

    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    _forbid_input(monkeypatch)

    kind = sec.prompt_project_kind(proj)  # 修复前：_prompt_input → input() 炸 AssertionError

    # ── 断言 1：直接返回探测值（合法 enum + 兜底值）──
    assert kind == "skill_natural_language", (
        f"#A：非 tty 守门应直接返回探测兜底值 skill_natural_language·实得 {kind!r}")
    # ── 断言 2：零菜单（守门前置·菜单只在真交互终端出现）──
    captured = capsys.readouterr()
    assert MENU_TOKEN not in captured.err, (
        "#A：非 tty 守门后绝不打菜单（stderr 零菜单文本·非交互环境零噪声）")
    # ── 断言 3：stdout 仍零污染 ──
    assert captured.out == "", "#A：守门路径也绝不写 stdout（防污染 JSON）"


# ═════════════ 守门路径 2：SKY_AUTO_HEAL_NONINTERACTIVE=1（env 变量）═════════════

def test_prompt_guard_env_var_returns_detected(tmp_path, monkeypatch, capsys):
    """#A：SKY_AUTO_HEAL_NONINTERACTIVE=1（即使 isatty=True 仿真交互终端）→ 守门生效·
    不碰 input 直接返回探测值（env 路径独立于 isatty 路径·逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")
    proj = tmp_path / "proj"
    proj.mkdir()

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)  # isatty 真也得守 env
    _forbid_input(monkeypatch)

    kind = sec.prompt_project_kind(proj)  # 修复前：env 未被消费 → input() 炸

    assert kind == "skill_natural_language", (
        f"#A：env=1 守门应直接返回探测值·实得 {kind!r}")
    captured = capsys.readouterr()
    assert MENU_TOKEN not in captured.err, "#A：env=1 守门后绝不打菜单"


# ═════════════ 核心场景：stdin 打开但无数据的非 tty 管道（真挂死形态）═════════════

def test_entry_no_hang_on_open_nontty_stdin(tmp_path):
    """#A 核心场景（subprocess stdin=PIPE 不关 / cron 形态）：stdin 打开但无数据——
    修复前 repair 入口在 prompt_project_kind 处 input() 阻塞挂死（EOFError 兜底救不了
    未关闭管道）；守门后直接软跳过完成（逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    home.mkdir()
    root = tmp_path / "proj"
    root.mkdir()
    (root / "plugin.json").write_text("{}", encoding="utf-8")  # 未定 → 触发 prompt 路径
    env = os.environ.copy()
    env["HOME"] = str(home)
    env.pop("SKY_AUTO_HEAL_NONINTERACTIVE", None)  # 不靠 env 路径·专证 isatty 守门
    env.pop("SKY_AGENTS_TARGET", None)
    out_f = tmp_path / "stdout.json"
    err_f = tmp_path / "stderr.txt"
    with out_f.open("w", encoding="utf-8") as fo, err_f.open("w", encoding="utf-8") as fe:
        proc = subprocess.Popen(
            [sys.executable, str(SCRIPT), "--mode", "repair",
             "--project-root", str(root)],
            stdin=subprocess.PIPE, stdout=fo, stderr=fe, env=env)
        try:
            # ⚠️ 故意不写不关 proc.stdin（管道保持打开无数据 = 真挂死形态）
            proc.wait(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            pytest.fail(
                "#A：stdin 打开无数据的非 tty 管道下 repair 挂死（input() 阻塞·"
                "EOFError 兜底治不了未关闭管道·须前置 isatty 守门）")
        finally:
            if proc.stdin is not None:
                proc.stdin.close()

    out = json.loads(out_f.read_text(encoding="utf-8"))
    # ── 断言 1：入口接线仍真触发（prompted=True 回执·守门在函数内部软跳过）──
    assert "project_kind" in out, "#A：repair stdout JSON 仍须含 project_kind section"
    assert out["project_kind"]["prompted"] is True, (
        "#A：未定场景入口仍真触发 prompt_project_kind（守门是函数内软跳过·非入口跳过）")
    # ── 断言 2：软跳过采用探测值 ──
    assert out["project_kind"]["kind"] == "skill_natural_language", (
        "#A：非交互软跳过应采用探测值 skill_natural_language")
    # ── 断言 3：非交互零菜单（守门前置·不再打了菜单才发现读不了输入）──
    assert MENU_TOKEN not in err_f.read_text(encoding="utf-8"), (
        "#A：非 tty 管道形态绝不打菜单（菜单只在真交互终端出现）")


# ═════════════ 交互态保留：菜单/选择在真 tty 下照常（守门不误伤交互路径）═════════════

def test_entry_menu_shows_in_interactive_tty(tmp_path, monkeypatch, capsys):
    """#A 配套（真触发证明面保留）：isatty=True（仿真交互终端·无 env 守门）→ repair 入口
    在 project_kind 未定时真打菜单（stderr 见菜单）+ 用户选 3 → 回执 kind=cron_task
    （选择经入口往返生效·非装样子）（逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    monkeypatch.delenv("SKY_AUTO_HEAL_NONINTERACTIVE", raising=False)
    monkeypatch.setenv("SKY_USER_DISPLAY_NAME", "TestUser")  # 身份登记走 env 路径不抢 stdin
    root = tmp_path / "proj"
    root.mkdir()
    (root / "plugin.json").write_text("{}", encoding="utf-8")  # 未定 → 触发菜单

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)   # 仿真交互终端
    monkeypatch.setattr("builtins.input", lambda *a, **k: "3")  # 用户选 3 = cron_task

    monkeypatch.setattr(sys, "argv", ["qiyi_env_check.py", "--mode", "repair",
                                      "--project-root", str(root)])
    sec.main()
    captured = capsys.readouterr()
    out = json.loads(captured.out)

    # ── 断言 1：交互终端菜单真打（守门只拦非交互·不误伤交互路径）──
    assert MENU_TOKEN in captured.err, (
        "#A：isatty=True 交互态 repair 必须真打 5 类菜单（守门不误伤交互路径·"
        "入口接线「真触发」可观测证明面）")
    # ── 断言 2：回执 prompted=True ──
    assert out["project_kind"]["prompted"] is True, "#A：未定场景回执 prompted=True"
    # ── 断言 3：用户选择经入口往返生效（3 → cron_task·非装样子菜单）──
    assert out["project_kind"]["kind"] == "cron_task", (
        f"#A：用户键入 3 应经入口回执 cron_task·实得 {out['project_kind']['kind']!r}")
