"""W27-S1 — 兑现批：写路径入口接线（stray_artifacts heal 分级处置 + prompt_project_kind
入口接调）·subprocess 真跑写路径入口（隔离 fake HOME·非交互）。

机械绑 dev/W27/contract.yaml design_points W27-S1-DP3（heal 分级）/ W27-S1-DP4 +
acceptance AC-S1-3（heal 段）/ AC-S1-4 + uat/W27-S1.md。

⛔ 铁律：禁 assert X or Y；写路径入口一律隔离 fake HOME + tmp 项目根（绝不在开发仓真实根
跑 repair/auto-heal——开发仓真实根有 9 个真历史残留·heal 接线后会被真清）。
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

ROOT_STALE_FLAGS = (".agent-done", ".agent-heartbeat", ".dev-done",
                    ".unit-pass", ".mock-integration-pass", ".evaluator-pass")
ROOT_SUSPECT_ARTIFACTS = (".review", ".chore-1-rfc.md", ".git.zombie-bak")


def _make_biz_project(tmp_path: Path, name: str = "biz-proj") -> Path:
    root = tmp_path / name
    root.mkdir()
    return root


def _seed_root_residue(root: Path) -> None:
    """造项目根 9 个历史残留（目录/文件混合形态·与 check 侧测试同构）。"""
    for name in (".agent-done", ".agent-heartbeat", ".dev-done", ".unit-pass",
                 ".mock-integration-pass", ".review", ".git.zombie-bak"):
        d = root / name
        d.mkdir()
        (d / "legacy-item.txt").write_text("historical\n", encoding="utf-8")
    (root / ".evaluator-pass").write_text("legacy flag\n", encoding="utf-8")
    (root / ".chore-1-rfc.md").write_text("# legacy rfc draft\n", encoding="utf-8")


def _run_cli(args: list, home: Path, timeout: int = 300) -> subprocess.CompletedProcess:
    """subprocess 真跑 CLI（env HOME 隔离·stdin 关闭 = 非交互·身份登记软跳过）。"""
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["SKY_AUTO_HEAL_NONINTERACTIVE"] = "1"
    env.pop("SKY_AGENTS_TARGET", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, timeout=timeout,
        stdin=subprocess.DEVNULL, env=env)


# ═════════════ AC-S1-3（heal 段）：DP3 stray_artifacts heal 分级处置 ═════════════

def test_heal_stray_artifacts_graded_disposal(tmp_path):
    """DP3/DR8=C heal 分级处置（真跑 --mode auto-heal）：明确过时（6 个旧点名 flag）自动清·
    存疑档案（3 个）只建议不动（字节不变）·cleaned 回执可审计（逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    home.mkdir()
    root = _make_biz_project(tmp_path)
    _seed_root_residue(root)
    suspect_bytes_before = {
        ".chore-1-rfc.md": (root / ".chore-1-rfc.md").read_bytes(),
        ".review/legacy-item.txt": (root / ".review" / "legacy-item.txt").read_bytes(),
        ".git.zombie-bak/legacy-item.txt":
            (root / ".git.zombie-bak" / "legacy-item.txt").read_bytes(),
    }

    r = _run_cli(["--mode", "auto-heal", "--project-root", str(root)], home)
    out = json.loads(r.stdout)

    # ── 断言 1（接线核心）：auto-heal stdout JSON 含 stray_artifacts section ──
    assert "stray_artifacts" in out, (
        "DP3/N5：--mode auto-heal stdout JSON 必须含 stray_artifacts section（heal 路径接线）")
    sect = out["stray_artifacts"]

    # ── 断言 2（明确过时自动清）：6 个旧点名 flag 被真清（磁盘消失）──
    for name in ROOT_STALE_FLAGS:
        assert not (root / name).exists(), (
            f"DP3/DR8=C：明确过时旧点名 flag {name} 应被 auto-heal 真清（磁盘消失）")

    # ── 断言 3（存疑给建议不动）：3 个档案类健在·内容字节不变 ──
    for name in ROOT_SUSPECT_ARTIFACTS:
        assert (root / name).exists(), (
            f"DP3/DR8=C：存疑档案 {name} 绝不自动清（给建议·人工核实·保守守安全）")
    assert (root / ".chore-1-rfc.md").read_bytes() == suspect_bytes_before[".chore-1-rfc.md"], (
        "DP3：存疑档案 .chore-1-rfc.md 字节必须零变")
    assert ((root / ".review" / "legacy-item.txt").read_bytes()
            == suspect_bytes_before[".review/legacy-item.txt"]), (
        "DP3：存疑档案 .review/ 内容字节必须零变")
    assert ((root / ".git.zombie-bak" / "legacy-item.txt").read_bytes()
            == suspect_bytes_before[".git.zombie-bak/legacy-item.txt"]), (
        "DP3：存疑档案 .git.zombie-bak/ 内容字节必须零变")

    # ── 断言 4（cleaned 回执可审计）：6 个被清项进 cleaned 清单 ──
    cleaned_str = json.dumps(sect.get("cleaned", []), ensure_ascii=False)
    for name in ROOT_STALE_FLAGS:
        assert name in cleaned_str, (
            f"DP3：heal 回执 cleaned 应含已清项 {name}（删前 log·可审计）")


def test_heal_stray_artifacts_function_level(tmp_path):
    """DP3 函数级：heal_stray_artifacts 真清 auto_clean 清单（目录 rmtree / 文件 unlink
    两形态都处理）+ 失败明细进 clean_failed（独立断言）。"""
    root = _make_biz_project(tmp_path)
    _seed_root_residue(root)
    # 退役顶层空壳（目录形态 auto_clean 项）
    (root / "dev" / "staging").mkdir(parents=True)

    result = sec.heal_stray_artifacts(root)

    # ── 断言 1：返回含 scan 结构 + cleaned/clean_failed 回执键 ──
    assert "items" in result, "DP3：heal 返回应含 items（scan 结构保留）"
    assert "cleaned" in result, "DP3：heal 返回应含 cleaned 回执"
    assert "clean_failed" in result, "DP3：heal 返回应含 clean_failed 回执（半删可观测）"
    # ── 断言 2：目录形态（.dev-done/）真清 ──
    assert not (root / ".dev-done").exists(), "DP3：目录形态旧 flag .dev-done/ 应被真清"
    # ── 断言 3：文件形态（.evaluator-pass）真清 ──
    assert not (root / ".evaluator-pass").exists(), (
        "DP3：文件形态旧 flag .evaluator-pass 应被真清（unlink 分流）")
    # ── 断言 4：空壳退役骨架 dev/staging 真清 ──
    assert not (root / "dev" / "staging").exists(), (
        "DP3：空壳退役顶层骨架 dev/staging 应被真清（DR15 退役·无消费方）")
    # ── 断言 5：JSON 可序列化（进 main stdout 报告）──
    json.dumps(result, ensure_ascii=False)


# ═════════════ AC-S1-4：DP4 prompt_project_kind 接 establish/repair/auto-heal 入口 ═════════════

MENU_TOKEN = "请选择项目类型"  # prompt_project_kind 菜单首行关键词（stderr 可观测信号）


def test_wire_entry_prompt_project_kind(tmp_path):
    """AC-S1-4：真跑入口（隔离 fake HOME·非交互模式）验 establish/repair/auto-heal 在
    project_kind 未定/存疑时触发 prompt_project_kind·非交互软跳过用探测值·check 模式
    只读不交互报探测值+存疑标记（逐项独立断言·禁 or）。

    round2 #A 契约适配（旧契约被本 round 蓄意收紧·透明声明）：原断言「非交互也 stderr 见
    菜单」依赖 EOFError 兜底先打菜单再失败读——该路径在 stdin=PIPE 不关时阻塞挂死（high）。
    守门前置后非交互**零菜单零阻塞**·断言翻转为 MENU_TOKEN not in stderr；「真触发」证明面
    移到 prompted=True 回执 + 交互态菜单测试（test_prompt_noninteractive_guard.py 的
    test_entry_menu_shows_in_interactive_tty：isatty=True 真打菜单 + 选择往返生效）。"""
    home = tmp_path / "home"
    home.mkdir()
    # 未定场景：项目无 .sky/user.yaml（project_kind 未声明）·plugin.json 无 .py → 探测
    #   skill_natural_language
    root = _make_biz_project(tmp_path)
    (root / "plugin.json").write_text("{}", encoding="utf-8")

    # ── establish 入口：未定 → 真触发（prompted=True 回执）·非交互守门零菜单软跳过 ──
    r_est = _run_cli(["--mode", "establish", "--project-root", str(root)], home)
    out_est = json.loads(r_est.stdout)
    assert "project_kind" in out_est, (
        "DP4/DR14：--mode establish stdout JSON 必须含 project_kind section（入口接线）")
    assert MENU_TOKEN not in r_est.stderr, (
        "DP4/round2 #A：非交互（DEVNULL stdin + NONINTERACTIVE=1）守门前置·绝不打菜单"
        "（菜单只在真交互终端出现·真触发证明面 = prompted 回执 + 交互态菜单测试）")
    assert out_est["project_kind"]["kind"] == "skill_natural_language", (
        "DP4：非交互软跳过应采用探测值 skill_natural_language")
    assert out_est["project_kind"].get("prompted") is True, (
        "DP4：未定场景 project_kind 回执应标 prompted=True（真触发可观测）")

    # ── repair 入口：同样触发（establish/repair/auto-heal 三入口全接·共用编排分支）──
    root2 = _make_biz_project(tmp_path, name="biz-proj-2")
    (root2 / "plugin.json").write_text("{}", encoding="utf-8")
    r_rep = _run_cli(["--mode", "repair", "--project-root", str(root2)], home)
    out_rep = json.loads(r_rep.stdout)
    assert "project_kind" in out_rep, "DP4：--mode repair stdout 必须含 project_kind section"
    assert MENU_TOKEN not in r_rep.stderr, (
        "DP4/round2 #A：repair 非交互守门零菜单（软跳过在函数内·入口接线由 prompted 验）")
    assert out_rep["project_kind"].get("prompted") is True, (
        "DP4：repair 未定场景回执 prompted=True（真触发可观测）")

    # ── auto-heal 入口：同样触发 ──
    root3 = _make_biz_project(tmp_path, name="biz-proj-3")
    (root3 / "plugin.json").write_text("{}", encoding="utf-8")
    r_ah = _run_cli(["--mode", "auto-heal", "--project-root", str(root3)], home)
    out_ah = json.loads(r_ah.stdout)
    assert "project_kind" in out_ah, "DP4：--mode auto-heal stdout 必须含 project_kind section"
    assert MENU_TOKEN not in r_ah.stderr, (
        "DP4/round2 #A：auto-heal 非交互守门零菜单（cron 形态零噪声零阻塞）")
    assert out_ah["project_kind"].get("prompted") is True, (
        "DP4：auto-heal 未定场景回执 prompted=True（真触发可观测）")

    # ── check 模式：只读不交互——报探测值 + 存疑标记·stderr 无菜单 ──
    root4 = _make_biz_project(tmp_path, name="biz-proj-4")
    (root4 / "plugin.json").write_text("{}", encoding="utf-8")
    r_chk = _run_cli(["--mode", "check", "--project-root", str(root4)], home)
    out_chk = json.loads(r_chk.stdout)
    assert "project_kind" in out_chk, "DP4：--mode check stdout 必须含 project_kind section"
    assert MENU_TOKEN not in r_chk.stderr, (
        "DP4/DR14：check 模式只读不交互·绝不打菜单（stderr 无菜单文本）")
    assert out_chk["project_kind"]["kind"] == "skill_natural_language", (
        "DP4：check 模式报探测值 skill_natural_language")
    assert out_chk["project_kind"].get("uncertain") is True, (
        "DP4：check 模式未定场景应报存疑标记 uncertain=True（只报不动）")


def test_entry_prompt_skipped_when_kind_settled(tmp_path, monkeypatch, capsys):
    """DP4 反向：project_kind 已定且与探测一致（user.yaml 声明合法值）→ 入口不触发菜单
    （prompted=False·不打扰用户）（独立断言）。

    注：本场景须读 user.yaml（需 PyYAML）——subprocess + fake HOME 下用户级 site-packages
    失效 import yaml 必败（环境特性·非被测行为）→ 本测试走 in-process main()（pytest 进程
    yaml 已加载·HOME monkeypatch 隔离·与 W26-S5 _run_main_check_only 同模式）。"""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setattr(sec.Path, "home", staticmethod(lambda: home))
    monkeypatch.delenv("SKY_AGENTS_TARGET", raising=False)
    monkeypatch.setenv("SKY_AUTO_HEAL_NONINTERACTIVE", "1")  # 身份登记软跳过
    root = _make_biz_project(tmp_path)
    (root / "plugin.json").write_text("{}", encoding="utf-8")
    # 已定且一致：user.yaml 声明 == 启发式探测值（plugin.json 无 .py → skill_natural_language）
    (root / ".sky").mkdir()
    (root / ".sky" / "user.yaml").write_text(
        "project_kind: skill_natural_language\n", encoding="utf-8")

    monkeypatch.setattr(sys, "argv",
                        ["qiyi_env_check.py", "--mode", "auto-heal",
                         "--project-root", str(root)])
    sec.main()
    captured = capsys.readouterr()
    out = json.loads(captured.out)

    assert "project_kind" in out, "DP4：已定场景 stdout 也含 project_kind section（可观测）"
    assert MENU_TOKEN not in captured.err, (
        "DP4：project_kind 已定且与探测一致 → 不触发菜单（不打扰用户）")
    assert out["project_kind"].get("prompted") is False, (
        "DP4：已定场景回执应标 prompted=False")
    assert out["project_kind"]["kind"] == "skill_natural_language", (
        "DP4：已定场景 kind 用既定值")
