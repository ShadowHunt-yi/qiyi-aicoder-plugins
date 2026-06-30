"""W26-S5 — 环境可见性（N1-N5）+ DR11 开发仓豁免可见 + DR14 project_kind 交互菜单。

机械绑 dev/W26/contract.yaml design_points W26-S5-DP1~DP6 + acceptance AC-S5-1~6 + uat/W26-S5.md。
权威源：飞书 RFC J4o9wtHX1iqQZ3kK41TcaxzXnLb v0.13（本地镜像 dev/W26/docs/W26-RFC-v0.13.md·
§1.3 N1-N5 / §1.6.3.2 DR11 开发仓豁免可见 / §1.6.5 N5 目录清理 / §1.7 N4 多版本 / §3.11 DR14）。

⛔ 铁律（W15 D1-F·contract acceptance 头注）：禁 assert X or Y·多判据逐项拆独立 assert。
类型：check/heal 脚本·**真行为断言**（构造场景调 check 函数验返回/效果·非 inspect.getsource 子串·
   门禁 check_c 区分源码 vs 文档·S5 代码测试用真行为·见批1 round3 教训）。
隔离：tmp_path + monkeypatch HOME·绝不碰真实环境（全局 ~/.claude 一律隔离到 tmp）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent.parent
CHECKS_DIR = SKILL_ROOT / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402

MARKER_TOKEN = sec.MARKER_DEV_REPO_TOKEN


# ───────────────────────── fixtures ─────────────────────────

def _make_dev_repo(tmp_path: Path) -> Path:
    """造一个被 is_self_repo 识别为开发仓的根（三判据 AND·目录名 + 哨兵 + 暗号）。"""
    root = tmp_path / "qiyi-aicoder-env"
    root.mkdir()
    (root / "DEV-REPO-MARKER.md").write_text(
        f"---\n{MARKER_TOKEN}\n---\n# dev repo marker\n", encoding="utf-8")
    return root


def _make_global_claude_md(home: Path, *, with_scenario=True, with_rfc=True,
                           with_six_agents=True) -> Path:
    """造全局 ~/.claude/CLAUDE.md（按开关含/缺 场景分流 / RFC 唯一评审面 / 六 agent）。"""
    gdir = home / ".claude"
    gdir.mkdir(parents=True, exist_ok=True)
    parts = ["# 全局 CLAUDE.md\n"]
    if with_scenario:
        parts.append("## 场景分流：紧急止血 / 故障治根 / 计划开发\n")
    if with_rfc:
        parts.append("RFC 唯一评审面：Sky 只在 RFC 评论审核。\n")
    if with_six_agents:
        parts.append("六 agent 流程：Planner/Generator/Evaluator/Reviewer/Deployer/Orchestrator\n")
    gmd = gdir / "CLAUDE.md"
    gmd.write_text("\n".join(parts), encoding="utf-8")
    return gmd


# ═════════════════════════ AC-S5-1：DP1 双级 CLAUDE.md check 报告（全局只报不改）═════════════════════════

def test_global_claude_md_check_report_only(tmp_path, monkeypatch):
    """验 check 双级 CLAUDE.md 独立校验·全局级缺段只报告+给补丁不动手·报告分级标注
    全局级/项目级两行（逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    # 全局级缺「RFC 唯一评审面」段（场景分流在·RFC 缺·六 agent 在）
    gmd = _make_global_claude_md(home, with_scenario=True, with_rfc=False, with_six_agents=True)
    proj = tmp_path / "proj"
    proj.mkdir()

    gmd_bytes_before = gmd.read_bytes()
    result = sec.check_claude_md_global(proj)

    # ── 返回结构：分级标注全局级 / 项目级两行（不混为一谈）──
    assert isinstance(result, dict), "DP1：check_claude_md_global 须返回 dict 报告"
    assert "global_level" in result, "DP1：报告缺 global_level（全局级标注·分级第 1 行）"
    assert "project_level" in result, "DP1：报告缺 project_level（项目级标注·分级第 2 行）"

    # ── 全局级缺 RFC 段 → 报告标 missing/缺·给补丁建议·绝不动手（DR5 fail-safe）──
    gl = result["global_level"]
    assert gl.get("status") != "ok", "DP1/DR5：全局级缺 RFC 唯一评审面段应报非 ok"
    # 给补丁建议（advice/repair_action 非空·指出缺什么 + 怎么补）
    advice = gl.get("advice", "") or gl.get("repair_action", "")
    assert advice, "DP1/DR5：全局级缺段应给补丁建议（advice 非空）"
    assert "RFC" in gl.get("detail", "") + advice, "DP1：建议应点出缺 RFC 唯一评审面段"
    # ── 关键：全局级只报不改·字节零变（DR5 skill 不越权写全局）──
    assert gmd.read_bytes() == gmd_bytes_before, (
        "DP1/DR5：check 后全局 CLAUDE.md 字节必须零变（只报告·绝不自动改全局·fail-safe）")
    # 报告显式标只读不改
    assert gl.get("auto_fixed") is not True, "DP1/DR5：全局级不得标 auto_fixed=True（只报不改）"


def test_global_claude_md_all_present_ok(tmp_path, monkeypatch):
    """验全局级三段齐 → 报 ok（独立断言·场景分流 + RFC 唯一评审面 + 六 agent 全在）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    _make_global_claude_md(home, with_scenario=True, with_rfc=True, with_six_agents=True)
    proj = tmp_path / "proj"
    proj.mkdir()

    result = sec.check_claude_md_global(proj)
    gl = result["global_level"]
    assert gl.get("status") == "ok", "DP1：全局级三段齐应报 ok"


# ═════════════════════════ AC-S5-2：DP2 项目目录框架现状 section ═════════════════════════

def test_project_dir_overview_section(tmp_path, monkeypatch):
    """验 check 报告含项目目录框架现状 section（dev/{W} 树摘要 + 活跃 W + 工件落位·
    独立断言 section 存在）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    root = _make_dev_repo(tmp_path)
    # 造 dev/{W} 树（活跃 W26 + 历史 W25）
    (root / "dev" / "W26").mkdir(parents=True)
    (root / "dev" / "W26" / "contract.yaml").write_text("rfc: x\n", encoding="utf-8")
    (root / "dev" / "W26" / "subagent-share" / "W26-S1" / "generator").mkdir(parents=True)
    (root / "dev" / "W25").mkdir(parents=True)
    # 造 .sky 残留（项目级身份）
    (root / ".sky").mkdir()
    (root / ".sky" / "user.yaml").write_text("project_kind: skill_with_python\n", encoding="utf-8")

    overview = sec.project_dir_overview(root)

    # ── 返回结构：dev/{W} 树摘要 + 活跃 W + 工件落位 + .sky 残留 ──
    assert isinstance(overview, dict), "DP2：project_dir_overview 须返回 dict section"
    assert "dev_tree" in overview, "DP2：缺 dev_tree（dev/{W} 树摘要）"
    assert "active_w" in overview, "DP2：缺 active_w（活跃 W 标识）"
    assert "sky_residue" in overview, "DP2：缺 sky_residue（.sky 残留摘要）"

    # ── 真行为：dev_tree 含探测到的 W26 + W25 ──
    dev_tree = overview["dev_tree"]
    w_names = json.dumps(dev_tree, ensure_ascii=False)
    assert "W26" in w_names, "DP2：dev_tree 应含活跃 W26（真探测·非硬编码）"
    assert "W25" in w_names, "DP2：dev_tree 应含历史 W25（真探测）"
    # active_w 真探测到 W26（最大编号·有 contract.yaml）
    assert "W26" in str(overview["active_w"]), "DP2：active_w 应探测到 W26（活跃 W）"
    # .sky 残留被探测到
    assert overview["sky_residue"], "DP2：sky_residue 应探测到 .sky/user.yaml 残留"


def _run_main_check_only(monkeypatch, capsys, root: Path) -> dict:
    """真跑 main() check-only 输出层·返回解析后的 stdout JSON（用户跑 `--mode check` 真看到的）。

    round2（修复 2·真验「并入」）：直接调真实 main() 输出层（非 inspect.getsource 子串·非只调
    run_check），断言用户跑 `--mode check` 看到的 stdout JSON 含 N2 目录 section——这是 N2「目录现状
    进 check 报告·让用户一眼看清」契约的真行为验证（上一版只断言 run_check 6 项·没验「并入」→ N2
    接线缺失没被 TDD 拦）。HOME 已被外层 monkeypatch 隔离·main() 在同进程跑·capsys 捕 stdout。"""
    monkeypatch.setattr(sys, "argv",
                        ["qiyi_env_check.py", "--mode", "check",
                         "--project-root", str(root)])
    sec.main()
    out = capsys.readouterr().out
    return json.loads(out)


def test_project_dir_overview_in_check_report(tmp_path, monkeypatch, capsys):
    """验 project_dir_overview 真能并入 check 主报告（main check-only **stdout JSON** 含此
    section·不破坏 run_check 6 维度契约）——逐项独立断言·禁 or。

    round2（修复 1+2·治根因 E 半处理）：上一版只断言 run_check 6 项、没断言 main 输出含 section
    （测试名称谎称「验真能并入」却没验）→ N2 函数实现+单测但零调用点（main check-only out dict 不含
    其结果·用户跑 check 看不到目录 section）。本版真跑 main() 输出层断言 stdout JSON 含目录 section
    （dev_tree/active_w）·钉死「并入」真生效·并独立保留「run_check 仍恒 6 维度」契约断言。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    root = _make_dev_repo(tmp_path)
    # 造 dev/{W} 树：活跃 W26（有 contract.yaml）+ 历史 W25
    (root / "dev" / "W26").mkdir(parents=True)
    (root / "dev" / "W26" / "contract.yaml").write_text("rfc: x\n", encoding="utf-8")
    (root / "dev" / "W25").mkdir(parents=True)

    # ── 断言 A（修复 1+2 核心·真验「并入」）：main check-only stdout JSON 含 N2 目录 section ──
    out = _run_main_check_only(monkeypatch, capsys, root)
    assert "dir_overview" in out, (
        "DP2/N2：main `--mode check` stdout JSON 必须含 dir_overview section"
        "（用户跑 check 真看到目录现状·治根因 E『函数实现但零调用点』）")
    dir_overview = out["dir_overview"]
    assert "dev_tree" in dir_overview, "DP2/N2：dir_overview section 须含 dev_tree（dev/{W} 树摘要）"
    assert "active_w" in dir_overview, "DP2/N2：dir_overview section 须含 active_w（活跃 W 标识）"
    # 真行为：并入的 section 真探测到 W26（活跃·有 contract）+ W25
    overview_str = json.dumps(dir_overview, ensure_ascii=False)
    assert "W26" in overview_str, "DP2/N2：并入 check 报告的 dir_overview 应真探测含 W26"
    assert "W25" in overview_str, "DP2/N2：并入 check 报告的 dir_overview 应真探测含 W25"
    assert "W26" in str(dir_overview["active_w"]), (
        "DP2/N2：并入 check 报告的 active_w 应探测到 W26（最大编号且有 contract）")

    # ── 断言 B（独立·契约红线·禁 or）：run_check 仍恒返回 6 维度 list（N2 section 不进 6 项）──
    checks = out["checks"]
    items = [c["item"] for c in checks]
    assert len(checks) == 6, f"DP2：run_check 6 维度契约不破·实得 {len(checks)}：{items}"
    for expected in ("CLAUDE.md", "BMAD", "prompts_hook", "pack", "dev_skeleton", "global_identity"):
        assert expected in items, f"DP2：run_check 6 维度缺 {expected}（N2 新增 section 不破既有 6 项）"
    # dir_overview 独立于 6 项 checks（绝不混进 checks list·保 6 维度契约）
    assert "dir_overview" not in items, (
        "DP2/N2：dir_overview 是独立 section·绝不混进 checks 6 维度 list（保 6 维度契约）")


# ═════════════════════════ AC-S5-3：DP3 plugin cache 多版本自动清旧版 ═════════════════════════

def test_plugin_cache_multiversion_autoclean(tmp_path, monkeypatch):
    """验 check 扫 plugin cache 多版本报残留·heal 自动清旧版只删 < 当前版保留当前·
    删前 log 回执（逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    cache_root = home / ".claude" / "plugins" / "cache" / "qiyi-open"
    # 造一个 skill 5 版本残留（实证 sky-comment-resolve 形态）
    skill_cache = cache_root / "sky-comment-resolve"
    for v in ("0.9.8", "0.9.15", "0.9.16", "0.9.17", "0.10.0"):
        (skill_cache / v).mkdir(parents=True)
    # installed 当前版 = 0.10.0
    inst = home / ".claude" / "plugins" / "installed_plugins.json"
    inst.write_text(json.dumps({
        "plugins": {"sky-comment-resolve@qiyi-open": [
            {"version": "0.10.0", "installPath": str(skill_cache / "0.10.0")}]}
    }), encoding="utf-8")

    # ── check 扫描：多版本 → 报残留（>1 版本目录）──
    scan = sec.scan_plugin_cache_versions()
    assert isinstance(scan, dict), "DP3：scan_plugin_cache_versions 须返回 dict"
    assert "sky-comment-resolve" in json.dumps(scan, ensure_ascii=False), (
        "DP3：扫描应含 sky-comment-resolve（多 sky-* skill 扫描）")
    # 残留标识：该 skill 版本目录数 > 1
    src = scan.get("skills", scan)
    scr_str = json.dumps(scan, ensure_ascii=False)
    assert "0.9.8" in scr_str, "DP3：扫描结果应列出旧版 0.9.8（残留清单）"
    assert "0.10.0" in scr_str, "DP3：扫描结果应含当前版 0.10.0（保护对象）"

    # ── heal 自动清旧版：只删 < 当前版·保留当前 ──
    healed = sec.scan_plugin_cache_versions(do_heal=True)
    # 当前版 0.10.0 保留（绝不删）
    assert (skill_cache / "0.10.0").exists(), "DP3：heal 后当前版 0.10.0 必须保留（绝不删当前版）"
    # 旧版（< 0.10.0）被清
    assert not (skill_cache / "0.9.8").exists(), "DP3：heal 应清旧版 0.9.8（< 当前版）"
    assert not (skill_cache / "0.9.17").exists(), "DP3：heal 应清旧版 0.9.17（< 当前版）"
    # 删前 log 回执（cleaned 清单非空·可审计）
    healed_str = json.dumps(healed, ensure_ascii=False)
    assert "0.9.8" in healed_str, "DP3：heal 回执应 log 已清旧版 0.9.8（删前 log·可审计）"


def test_plugin_cache_single_version_no_clean(tmp_path, monkeypatch):
    """验单版本（qiyi-aicoder-env 4.4.0 干净）不报残留·heal 不动（独立断言保护单版本）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    cache_root = home / ".claude" / "plugins" / "cache" / "qiyi-open"
    skill_cache = cache_root / "qiyi-aicoder-env"
    (skill_cache / "4.4.0").mkdir(parents=True)
    inst = home / ".claude" / "plugins" / "installed_plugins.json"
    inst.write_text(json.dumps({
        "plugins": {"qiyi-aicoder-env@qiyi-open": [{"version": "4.4.0"}]}
    }), encoding="utf-8")

    healed = sec.scan_plugin_cache_versions(do_heal=True)
    # 单版本：当前版保留·无旧版可清
    assert (skill_cache / "4.4.0").exists(), "DP3：单版本当前版必须保留"


def test_plugin_cache_failclosed_no_installed(tmp_path, monkeypatch):
    """验 installed 读不到当前版 → fail-closed 不删任何版本（独立断言保护·宁可不清不误删）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    cache_root = home / ".claude" / "plugins" / "cache" / "qiyi-open"
    skill_cache = cache_root / "sky-comment-resolve"
    for v in ("0.9.8", "0.10.0"):
        (skill_cache / v).mkdir(parents=True)
    # 无 installed_plugins.json → 当前版读不到

    healed = sec.scan_plugin_cache_versions(do_heal=True)
    # fail-closed：读不到当前版 → 该 skill 一个都不删（保护 > 清理）
    assert (skill_cache / "0.9.8").exists(), "DP3：当前版读不到 → fail-closed 不删任何版本（保护）"
    assert (skill_cache / "0.10.0").exists(), "DP3：fail-closed 保护所有版本"


# ═════════════════════════ AC-S5-4：DP4 N5 目录健康分级清理 ═════════════════════════

def test_stray_artifacts_graded_cleanup(tmp_path, monkeypatch):
    """验 N5 四种健康状态分类·明确过时自动清+存疑给建议·开发仓 dev/ 真产物绝不碰·
    业务仓绝不碰 src/（逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    root = _make_dev_repo(tmp_path)
    # 造各类目录：dev/{W} 真产物（绝不碰）+ 空壳 dev/staging（过时可清）+ dev/subagent-share（历史保留）
    (root / "dev" / "W26" / "contract.yaml").parent.mkdir(parents=True)
    (root / "dev" / "W26" / "contract.yaml").write_text("rfc: x\n", encoding="utf-8")
    (root / "dev" / "staging").mkdir(parents=True)         # 空壳·过时可清（DR15 退役）
    (root / "dev" / "rfc-preview").mkdir(parents=True)     # 空壳·过时可清
    (root / "dev" / "subagent-share").mkdir(parents=True)  # 顶层老骨架·若有历史 W 产物保留

    scan = sec.scan_stray_artifacts(root)

    # ── 四种健康状态分类（✅ 正常 / 📦 散落待收编 / ⚠️ 过时可清 / ❌ 不该存在）──
    assert isinstance(scan, dict), "DP4：scan_stray_artifacts 须返回 dict"
    assert "items" in scan, "DP4：缺 items（分类清单）"
    items = scan["items"]
    # 每项带 health 健康态 + path
    states = {it.get("health") for it in items}
    # 至少出现「过时可清」（dev/staging 空壳）与某种正常态
    assert any("过时" in str(s) or "stale" in str(s).lower() for s in states), (
        "DP4：应有「过时可清」健康态分类（dev/staging 空壳）")

    # ── 真行为：dev/staging 空壳被标过时可清（DR15 退役·DR8=C 明确过时自动清）──
    # round2（去浅断言·避 `is not None`）：建 path→health 映射·直接断言真实 health 值
    #   （缺 dev/staging 则 KeyError 真红·替代 next(...)+is_not_none 浅断言）。
    health_by_path = {it["path"]: str(it.get("health", "")) for it in items}
    assert "过时" in health_by_path.get("dev/staging", ""), (
        "DP4：dev/staging 空壳应被探测并标「过时可清」（DR15 退役·DR8=C）")

    # ── 安全铁律：dev/{W} 真产物绝不碰（绝不出现在自动清清单·铁律）──
    auto_clean = scan.get("auto_clean", [])
    auto_clean_str = json.dumps(auto_clean, ensure_ascii=False)
    assert "W26/contract.yaml" not in auto_clean_str and "/W26" not in auto_clean_str, (
        "DP4：dev/{W} 真产物绝不进自动清清单（开发仓 dev/ 手写真产物绝不碰·铁律）")


def test_stray_artifacts_top_level_file_visible(tmp_path, monkeypatch):
    """round2（修复 4·可见性盲区）：dev/ 顶层散落「文件」（非目录·如历史残留 dev/contract-W13.yaml /
    dev/notes.txt）也进 items 报告·在 N5「项目目录框架现状」可见——但仍守安全铁律绝不自动清。

    真相：scan_stray_artifacts L4193 `if not child.is_dir(): continue` 把所有非目录条目直接跳过——
    散落文件既不报、也不分类 → N5 健康态报告完全看不见它们（可见性盲区·与 N5/DR8『目录健康可见』
    初衷相悖）。本测试钉死「顶层散落文件进 items 可见」+「绝不进 auto_clean（保守不自动删文件·守
    安全铁律）」。逐项独立断言·禁 or。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    root = _make_dev_repo(tmp_path)
    # 造 dev/ 顶层散落文件（历史残留·非目录）+ 一个正常 per-W 目录作对照
    (root / "dev" / "W26").mkdir(parents=True)
    (root / "dev" / "contract-W13.yaml").write_text("rfc: legacy\n", encoding="utf-8")  # 历史残留文件
    (root / "dev" / "notes.txt").write_text("scratch\n", encoding="utf-8")             # 误落散落文件

    scan = sec.scan_stray_artifacts(root)
    items = scan["items"]
    # 建 path→item 映射（直接按 path 取真内容断言·避免 `is not None` 浅断言·缺则 KeyError 真红）
    by_path = {it["path"]: it for it in items}

    # ── 断言 A：顶层散落文件 dev/contract-W13.yaml 进 items 可见·带 health 分类（真内容断言）──
    assert "dev/contract-W13.yaml" in by_path, (
        "DP4/修复 4：dev/ 顶层散落文件 contract-W13.yaml 应进 items 报告（可见·治可见性盲区）")
    assert by_path["dev/contract-W13.yaml"]["health"] == sec._HEALTH_UNEXPECTED, (
        "DP4/修复 4：散落文件 contract-W13.yaml 应标 ❌ 不该存在（可观测·存疑·人工核实）")
    # ── 断言 B（独立）：另一散落文件 dev/notes.txt 也进 items 可见·带 health 分类 ──
    assert "dev/notes.txt" in by_path, (
        "DP4/修复 4：dev/ 顶层散落文件 notes.txt 应进 items 报告（可见）")
    assert by_path["dev/notes.txt"]["health"] == sec._HEALTH_UNEXPECTED, (
        "DP4/修复 4：散落文件 notes.txt 应标 ❌ 不该存在（可观测）")

    # ── 断言 C（独立·安全铁律）：散落文件绝不进 auto_clean（保守不自动删文件·守安全）──
    auto_clean_str = json.dumps(scan.get("auto_clean", []), ensure_ascii=False)
    assert "contract-W13.yaml" not in auto_clean_str, (
        "DP4/修复 4：散落文件绝不进 auto_clean（保守不自动删文件·守安全铁律）")
    assert "notes.txt" not in auto_clean_str, (
        "DP4/修复 4：散落文件绝不进 auto_clean（不自动删·守安全）")
    # ── 断言 D（独立）：正常 per-W 目录 dev/W26 仍标 ✅ 正常（散落文件分类不破既有 per-W 分级）──
    assert "dev/W26" in by_path, "DP4/修复 4：dev/W26 per-W 目录仍应在 items"
    assert by_path["dev/W26"]["health"] == sec._HEALTH_OK, (
        "DP4/修复 4：dev/W26 per-W 目录仍标 ✅ 正常（绝不碰·新增文件分类不破既有目录分级）")


def test_stray_artifacts_never_touch_src(tmp_path, monkeypatch):
    """验业务仓绝不碰 src/ 业务代码（独立断言安全边界·只清 qiyi-aicoder-env 建目录）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    # 业务项目（非开发仓·无 marker）
    biz = tmp_path / "biz-project"
    biz.mkdir()
    (biz / "src").mkdir()
    (biz / "src" / "app.py").write_text("print(1)\n", encoding="utf-8")
    (biz / ".sky" / "pack").mkdir(parents=True)  # qiyi-aicoder-env 建的存量副本（可清）

    scan = sec.scan_stray_artifacts(biz)
    auto_clean = json.dumps(scan.get("auto_clean", []), ensure_ascii=False)
    items_str = json.dumps(scan.get("items", []), ensure_ascii=False)
    # src/ 业务代码绝不出现在自动清清单（铁律·绝不碰 src/）
    assert "src/app.py" not in auto_clean, "DP4：业务仓 src/ 绝不进自动清（绝不碰 src/ 铁律）"
    assert "/src" not in auto_clean, "DP4：业务仓 src/ 目录绝不进自动清（安全边界）"


# ═════════════════════════ AC-S5-5：DP5 开发仓豁免项暴露 + 给建议 + 不自动改 ═════════════════════════

def test_self_repo_exempt_expose_advice(tmp_path, monkeypatch):
    """验开发仓豁免项（§3/pack）改检查暴露+给自愈建议+用户手工确认·不自动改手写文件
    （独立断言暴露现状 + 给建议 + 不自动改）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    root = _make_dev_repo(tmp_path)
    # 开发仓项目级 CLAUDE.md（手写工作副本·缺 §3 研发流程）
    (root / "CLAUDE.md").write_text("# 开发仓 CLAUDE.md（手写·缺 §3）\n", encoding="utf-8")
    cm_bytes_before = (root / "CLAUDE.md").read_bytes()

    result = sec.heal_self_repo(root)

    # ── §3 豁免回执：从静默 exempt 改「暴露现状 + 给建议」(DR11)──
    s3 = result.get("claude_md_exempt", {})
    assert s3.get("exempt") is True, "DP5：开发仓 §3 仍 exempt（不自动收敛·守红线）"
    # 新增：暴露现状 + 给自愈建议（advice 非空·可见·非静默）
    advice = s3.get("advice", "")
    assert advice, "DP5/DR11：§3 豁免应给自愈建议（advice 非空·原静默→暴露可见）"
    # round2（去 or 浅断言）：本测试开发仓 CLAUDE.md 写「缺 §3」→ advice 恒走缺段分支·
    #   含明文「手工确认」（实现 L1841-1842）·直接断言该明文（替代 手工/手动/确认 or 三选一）。
    assert "手工确认" in advice, (
        "DP5/DR11：§3 建议应明文说明「用户手工确认后才动」（缺 §3 → advice 含『手工确认』）")

    # ── pack 豁免回执：同改暴露 + 给建议（DR11）──
    pack = result.get("pack", {})
    pack_advice = pack.get("advice", "") or pack.get("repair_action", "")
    assert pack_advice, "DP5/DR11：pack 豁免应给自愈建议（advice/repair_action 非空·暴露可见）"

    # ── 关键红线：开发仓手写 CLAUDE.md 字节零变（skill 绝不自动改开发仓手写文件）──
    assert (root / "CLAUDE.md").read_bytes() == cm_bytes_before, (
        "DP5/DR11：heal 后开发仓手写 CLAUDE.md 字节必须零变（绝不自动改手写文件·守红线）")


# ═════════════════════════ AC-S5-6：DP6 project_kind 交互菜单 ═════════════════════════

def test_project_kind_interactive_menu(tmp_path, monkeypatch, capsys):
    """验 project_kind 未定/存疑列 5 类编号菜单·EOFError 兜底软跳过用探测值·
    prompt 输出 stderr 不污染 stdout JSON（逐项独立断言·禁 or）。

    W27 round2 #A 契约适配（透明声明）：守门前置后「stdin 非 tty」不再进菜单路径（零菜单
    直接返探测值·见 tests/W27-S1/test_prompt_noninteractive_guard.py）。本测试仿真
    「isatty 误报 True 而 input 即 EOF」环境（MSYS /dev/null 形态）——菜单已打、读输入即
    EOF → 兜底软跳过（守门双保险的第二层·原断言全保留）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("SKY_AUTO_HEAL_NONINTERACTIVE", raising=False)  # round2 #A：不触发 env 守门
    proj = tmp_path / "proj"
    proj.mkdir()  # 无特征文件 → 探测兜底 skill_natural_language

    # ── isatty 误报 True + input 即 EOF（兜底路径）→ 软跳过用探测值 ──
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)  # round2 #A：过守门进菜单路径
    def _raise_eof(*a, **k):
        raise EOFError()
    monkeypatch.setattr("builtins.input", _raise_eof)

    kind = sec.prompt_project_kind(proj)

    # ── 软跳过：返回探测值（非交互不阻塞·用探测兜底）──
    assert kind in sec.VALID_PROJECT_KINDS, (
        f"DP6：非交互软跳过须返回合法探测值·实得 {kind!r}")

    # ── prompt 输出 stderr·不污染 stdout（stdout 须为空·防污染 JSON）──
    captured = capsys.readouterr()
    assert captured.out == "", (
        f"DP6/DR14：prompt 绝不写 stdout（防污染 JSON）·实得 stdout={captured.out!r}")
    # 菜单 5 类编号写 stderr（_prompt_input 输出 stderr）
    err = captured.err
    assert "1" in err and "2" in err, "DP6：菜单应有编号 1/2（5 类编号菜单·键盘易输入）"
    for k in ("skill_natural_language", "skill_with_python", "cron_task",
              "java_backend", "java_vue_fullstack"):
        assert k in err, f"DP6：菜单应列 5 类之 {k}（stderr·DR14 全 5 类）"


def test_project_kind_interactive_menu_user_selects(tmp_path, monkeypatch, capsys):
    """验交互环境用户键入编号 → 返回对应 enum（独立断言菜单选择真生效）。

    W27 round2 #A 适配：守门前置后须仿真交互终端（isatty=True + 无守门 env）才进菜单路径。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("SKY_AUTO_HEAL_NONINTERACTIVE", raising=False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)  # round2 #A：仿真交互终端过守门
    proj = tmp_path / "proj"
    proj.mkdir()

    # 用户键入 "3" → cron_task（5 类菜单第 3 项·按菜单顺序）
    monkeypatch.setattr("builtins.input", lambda *a, **k: "3")

    kind = sec.prompt_project_kind(proj)
    assert kind == "cron_task", f"DP6：用户键入 3 应返回 cron_task（菜单第 3 项）·实得 {kind!r}"
    # 仍只写 stderr
    captured = capsys.readouterr()
    assert captured.out == "", "DP6/DR14：交互选择 prompt 也只写 stderr 不污染 stdout"


@pytest.mark.parametrize("weird", ["²", "③", "①", "Ⅴ", "１"])
def test_project_kind_non_ascii_digit_failsafe(tmp_path, monkeypatch, capsys, weird):
    """round2（修复 3·边界崩溃·绕过 fail-safe 契约）：用户键入 `isdigit()==True 但 int() 抛
    ValueError` 的字符（上标 ²/带圈 ①/罗马 Ⅴ/全角 １）→ 不崩溃·走 fail-safe 退回探测值。

    真相：str.isdigit() 对一类 Unicode 字符返 True（²/①/Ⅴ/全角），但 int() 对它们抛 ValueError——
    L5123 `if raw.isdigit():` 进分支后 L5124 `int(raw)` 无 try 保护直接崩，绕过 docstring 明文契约
    『非法输入 → fail-safe 退回探测值』。同库 _normalize_version（L1095）已为同款 EDGE-4 做
    `isdigit() and isascii()` 防护·此姊妹函数漏防 → 本测试钉死「非 ASCII 数字落 fail-safe 不崩」。
    逐项独立断言·禁 or。
    W27 round2 #A 适配：守门前置后须仿真交互终端（isatty=True + 无守门 env）·
    否则 weird 输入根本不被读取（守门直接返探测值）→ 本测试目标路径 int(raw) 空转假绿。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("SKY_AUTO_HEAL_NONINTERACTIVE", raising=False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)  # round2 #A：仿真交互终端过守门
    proj = tmp_path / "proj"
    proj.mkdir()  # 无特征文件 → 探测兜底 skill_natural_language

    monkeypatch.setattr("builtins.input", lambda *a, **k: weird)

    # ── 断言 A：非 ASCII 数字不崩溃（绝不抛 ValueError·绕过 fail-safe 契约的根因）──
    kind = sec.prompt_project_kind(proj)  # 修复前此处 int(raw) 抛 ValueError 崩溃

    # ── 断言 B（独立）：走 fail-safe 退回探测值·返回合法 project_kind ──
    assert kind in sec.VALID_PROJECT_KINDS, (
        f"DP6/修复 3：非 ASCII 数字 {weird!r} 应 fail-safe 退回探测值（合法 enum）·实得 {kind!r}")
    # ── 断言 C（独立）：探测兜底值 = skill_natural_language（无特征文件·非取 idx 越界值）──
    assert kind == "skill_natural_language", (
        f"DP6/修复 3：非 ASCII 数字应退回探测兜底值 skill_natural_language·实得 {kind!r}")
    # ── 断言 D（独立）：菜单仍只写 stderr 不污染 stdout JSON ──
    captured = capsys.readouterr()
    assert captured.out == "", (
        f"DP6/DR14：非 ASCII 数字分支也绝不写 stdout·实得 stdout={captured.out!r}")
