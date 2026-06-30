"""W27-S1 — 兑现批：check 输出层接线（global_claude_md / plugin_cache / stray_artifacts /
project_kind / DR11 advice）·真跑 CLI 主入口验 stdout（本 W 立项根因·接线测试 AC 惯例）。

机械绑 dev/W27/contract.yaml design_points W27-S1-DP1~DP5 + acceptance AC-S1-1/2/3/5 +
uat/W27-S1.md。权威源：RFC v0.7（wiki ZqPkwOgZSiFEIRkyWDOcwUHznCd·本地镜像
dev/W27/docs/W27-RFC-v0.7.md §1.3 表 + DR4 横向实证 + DR11 advice + DR8=C 分级）。

⛔ 铁律（W15 D1-F·contract acceptance 头注）：禁 assert X or Y·多判据逐项拆独立 assert。
接线测试惯例（DR4·W26 死代码教训）：**subprocess 真跑 CLI 主入口**（python3 checks/
qiyi_env_check.py --mode check ...）验 stdout JSON 含该 section——非只调函数体（def 命中
≠ 接线为真·必须从用户入口验）。
隔离：tmp_path + env HOME 注入 fake home（subprocess 场景 monkeypatch 不跨进程·一律
env 隔离）·绝不碰真实 ~/.claude·绝不在开发仓真实根跑写模式。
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

MARKER_TEXT = (
    "---\n"
    "marker: qiyi-aicoder-env-self-repo\n"
    "managed-by: qiyi-aicoder-env\n"
    "---\n"
    "# DEV-REPO-MARKER（明牌哨兵）\n"
)

# AC-S1-3 验收靶：项目根 9 个历史残留（contract DP3 desc 原文清单·混合目录/文件形态仿真实）
ROOT_STALE_FLAGS = (".agent-done", ".agent-heartbeat", ".dev-done",
                    ".unit-pass", ".mock-integration-pass", ".evaluator-pass")
ROOT_SUSPECT_ARTIFACTS = (".review", ".chore-1-rfc.md", ".git.zombie-bak")
ROOT_RESIDUE_9 = ROOT_STALE_FLAGS + ROOT_SUSPECT_ARTIFACTS


# ───────────────────────── helpers ─────────────────────────

def _make_biz_project(tmp_path: Path, name: str = "biz-proj") -> Path:
    """造业务项目根（非开发仓·无 marker·目录名非 qiyi-aicoder-env）。"""
    root = tmp_path / name
    root.mkdir()
    return root


def _make_dev_repo(tmp_path: Path) -> Path:
    """造被 is_self_repo 三判据认定为开发仓的根（目录名 + 哨兵 + 暗号）。"""
    root = tmp_path / "qiyi-aicoder-env"
    root.mkdir()
    (root / "DEV-REPO-MARKER.md").write_text(MARKER_TEXT, encoding="utf-8")
    return root


def _make_global_claude_md(home: Path, *, with_rfc: bool = True) -> Path:
    """造 fake home 全局 CLAUDE.md（with_rfc=False 时缺「RFC 唯一评审面」段）。"""
    gdir = home / ".claude"
    gdir.mkdir(parents=True, exist_ok=True)
    parts = ["# 全局 CLAUDE.md\n",
             "## 场景分流：紧急止血 / 故障治根 / 计划开发\n"]
    if with_rfc:
        parts.append("RFC 唯一评审面：Sky 只在 RFC 评论审核。\n")
    parts.append("六 agent 流程：Planner/Generator/Evaluator/Reviewer/Deployer\n")
    gmd = gdir / "CLAUDE.md"
    gmd.write_text("\n".join(parts), encoding="utf-8")
    return gmd


def _run_cli(args: list, home: Path, timeout: int = 300) -> subprocess.CompletedProcess:
    """subprocess 真跑 CLI 主入口（接线测试惯例·env HOME 隔离·stdin 关闭非交互）。"""
    env = os.environ.copy()
    env["HOME"] = str(home)
    env["SKY_AUTO_HEAL_NONINTERACTIVE"] = "1"  # 身份登记软跳过（写路径不卡交互）
    env.pop("SKY_AGENTS_TARGET", None)  # 防环境变量绕过 HOME 隔离
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, timeout=timeout,
        stdin=subprocess.DEVNULL, env=env)


def _check_stdout_json(root: Path, home: Path) -> dict:
    """真跑 --mode check 并解析 stdout JSON（用户真看到的报告）。"""
    r = _run_cli(["--mode", "check", "--project-root", str(root)], home)
    assert r.stdout.strip(), f"--mode check stdout 不得为空·stderr={r.stderr[:500]}"
    return json.loads(r.stdout)


def _assert_six_dims_intact(out: dict) -> None:
    """基础 6 维度键契约不动（新 section 是加键·checks 恒 6 项）。"""
    checks = out["checks"]
    items = [c["item"] for c in checks]
    assert len(checks) == 6, f"run_check 6 维度契约不破·实得 {len(checks)}：{items}"
    for expected in ("CLAUDE.md", "BMAD", "prompts_hook", "pack",
                     "dev_skeleton", "global_identity"):
        assert expected in items, f"run_check 6 维度缺 {expected}"


# ═════════════ AC-S1-1：DP1 global_claude_md section（真跑 CLI·只报不写）═════════════

def test_wire_check_global_claude_md_section(tmp_path):
    """AC-S1-1：真跑 CLI 主入口（--mode check）验 stdout JSON 含 global_claude_md 独立
    section·含缺段+补丁建议·基础 6 维度键不变·只报不写全局文件（逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    gmd = _make_global_claude_md(home, with_rfc=False)  # 全局缺「RFC 唯一评审面」段
    root = _make_biz_project(tmp_path)
    gmd_bytes_before = gmd.read_bytes()

    out = _check_stdout_json(root, home)

    # ── 断言 1（接线核心）：stdout JSON 含 global_claude_md 独立 section ──
    assert "global_claude_md" in out, (
        "DP1/N1：--mode check stdout JSON 必须含 global_claude_md section"
        "（check_claude_md_global:3144 接进 check 输出层·治 W26 死代码）")
    sect = out["global_claude_md"]
    # ── 断言 2：分级两行结构（global_level + project_level）──
    assert "global_level" in sect, "DP1：section 缺 global_level（全局级标注）"
    assert "project_level" in sect, "DP1：section 缺 project_level（项目级标注）"
    # ── 断言 3：缺段报出（全局缺 RFC 段 → 非 ok）──
    gl = sect["global_level"]
    assert gl["status"] != "ok", "DP1：全局缺 RFC 唯一评审面段应报非 ok（缺段报出）"
    # ── 断言 4：补丁建议非空（advice 给「手工补什么」）──
    assert gl.get("advice"), "DP1/DR5：缺段必须给补丁建议（advice 非空）"
    # ── 断言 5：基础 6 维度键不变 ──
    _assert_six_dims_intact(out)
    # ── 断言 6（DR5 红线）：只报不写——全局 CLAUDE.md 字节零变 ──
    assert gmd.read_bytes() == gmd_bytes_before, (
        "DP1/DR5：check 后全局 CLAUDE.md 字节必须零变（只报不写·skill 不越权改全局）")


# ═════════════ AC-S1-2：DP2 plugin_cache section（check 报出 + heal 清旧版）═════════════

def _seed_plugin_cache(home: Path, skill: str, versions: tuple, current: str) -> Path:
    """fake home 造 plugin cache 多版本 + installed_plugins.json（current 为当前安装版）。"""
    skill_cache = home / ".claude" / "plugins" / "cache" / "qiyi-open" / skill
    for v in versions:
        (skill_cache / v).mkdir(parents=True)
    inst = home / ".claude" / "plugins" / "installed_plugins.json"
    inst.parent.mkdir(parents=True, exist_ok=True)
    inst.write_text(json.dumps({
        "plugins": {f"{skill}@qiyi-open": [{"version": current}]}
    }), encoding="utf-8")
    return skill_cache


def test_wire_check_plugin_cache_section(tmp_path):
    """AC-S1-2：真跑 CLI 验 stdout 含 plugin_cache section（stale 版本报出）+
    repair/auto-heal 路径接 scan 清旧版传 failed_out·只删 < 当前版留回执
    （逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    skill_cache = _seed_plugin_cache(
        home, "sky-comment-resolve", ("0.9.8", "0.9.17", "0.10.0"), "0.10.0")
    root = _make_biz_project(tmp_path)

    # ── check 段：真跑 --mode check 验 section + stale 报出 + 只读不删 ──
    out = _check_stdout_json(root, home)
    assert "plugin_cache" in out, (
        "DP2/N4：--mode check stdout JSON 必须含 plugin_cache section"
        "（scan_plugin_cache_versions:1272 接进 check 输出层）")
    entry = out["plugin_cache"]["skills"]["sky-comment-resolve"]
    # stale 版本报出（< 当前版的旧版列出）
    stale_str = json.dumps(entry["stale"], ensure_ascii=False)
    assert "0.9.8" in stale_str, "DP2：check 应报出 stale 旧版 0.9.8"
    assert "0.9.17" in stale_str, "DP2：check 应报出 stale 旧版 0.9.17"
    # check 只读：3 个版本目录全部健在（check 模式绝不删）
    assert (skill_cache / "0.9.8").is_dir(), "DP2：check 模式只读·0.9.8 不得被删"
    assert (skill_cache / "0.9.17").is_dir(), "DP2：check 模式只读·0.9.17 不得被删"
    assert (skill_cache / "0.10.0").is_dir(), "DP2：check 模式只读·当前版 0.10.0 健在"
    _assert_six_dims_intact(out)

    # ── heal 段：真跑 --mode auto-heal 验清旧版（只删 < 当前版·留回执）──
    r2 = _run_cli(["--mode", "auto-heal", "--project-root", str(root)], home)
    out2 = json.loads(r2.stdout)
    assert "plugin_cache" in out2, (
        "DP2/N4：--mode auto-heal stdout JSON 必须含 plugin_cache section（heal 路径接线）")
    # 旧版（< 当前版）被真清
    assert not (skill_cache / "0.9.8").exists(), "DP2：auto-heal 应清旧版 0.9.8（< 当前版）"
    assert not (skill_cache / "0.9.17").exists(), "DP2：auto-heal 应清旧版 0.9.17（< 当前版）"
    # 当前版绝不删
    assert (skill_cache / "0.10.0").is_dir(), "DP2：auto-heal 后当前版 0.10.0 必须保留"
    # 留回执（cleaned 清单·可审计）
    entry2 = out2["plugin_cache"]["skills"]["sky-comment-resolve"]
    cleaned_str = json.dumps(entry2["cleaned"], ensure_ascii=False)
    assert "0.9.8" in cleaned_str, "DP2：heal 回执 cleaned 应含已清旧版 0.9.8（留回执可审计）"
    assert "0.9.17" in cleaned_str, "DP2：heal 回执 cleaned 应含已清旧版 0.9.17"


def test_plugin_cache_scan_accepts_failed_out_collector(tmp_path, monkeypatch):
    """DP2 顺手 A1-12：scan_plugin_cache_versions 清旧版传 failed_out——删失败明细进收集器
    （半删可观测·与 _remove_pile_path EDGE-1 同精神）·失败项不计 cleaned（独立断言）。"""
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    _seed_plugin_cache(home, "sky-comment-resolve", ("0.9.8", "0.10.0"), "0.10.0")

    # 模拟底层删除失败（_remove_pile_path 返 False 并填 failed_out·验真接线传递）
    def _fail_rm(path, failed_out=None):
        if failed_out is not None:
            failed_out.append((str(path), "simulated rm failure"))
        return False
    monkeypatch.setattr(sec, "_remove_pile_path", _fail_rm)

    failed = []
    out = sec.scan_plugin_cache_versions(do_heal=True, failed_out=failed)

    # ── 断言 1：failed_out 真被传递填充（A1-12 接线·非吞掉）──
    assert failed, "A1-12：删失败明细必须进 failed_out 收集器（半删可观测·禁静默吞）"
    # ── 断言 2：失败项不计 cleaned（删失败 ≠ 成功）──
    assert out["skills"]["sky-comment-resolve"]["cleaned"] == [], (
        "A1-12：删失败的旧版不得计入 cleaned 回执（回执与磁盘真实状态一致）")
    # ── 断言 3：返回 dict 含 clean_failed 聚合回执（JSON 可序列化·可观测）──
    assert "clean_failed" in out, "A1-12：返回 dict 应含 clean_failed 聚合回执"
    assert out["clean_failed"], "A1-12：clean_failed 应含失败明细"
    json.dumps(out, ensure_ascii=False)  # 必须可 JSON 序列化（进 main stdout 报告）


# ═════════════ AC-S1-3：DP3 stray_artifacts section（四态 + 9 残留靶 + A1-11）═════════════

def _seed_root_residue(root: Path) -> None:
    """造项目根 9 个历史残留（混合目录/文件形态·仿开发仓真实残留形态）。"""
    # 目录形态（真实形态：.agent-done/.agent-heartbeat/.dev-done/.unit-pass/
    #   .mock-integration-pass/.review/.git.zombie-bak 均为目录·内有历史文件）
    for name in (".agent-done", ".agent-heartbeat", ".dev-done", ".unit-pass",
                 ".mock-integration-pass", ".review", ".git.zombie-bak"):
        d = root / name
        d.mkdir()
        (d / "legacy-item.txt").write_text("historical\n", encoding="utf-8")
    # 文件形态（真实形态：.evaluator-pass / .chore-1-rfc.md 为文件）
    (root / ".evaluator-pass").write_text("legacy flag\n", encoding="utf-8")
    (root / ".chore-1-rfc.md").write_text("# legacy rfc draft\n", encoding="utf-8")


def test_wire_check_stray_artifacts_section(tmp_path):
    """AC-S1-3：真跑 CLI 验 stdout 含 stray_artifacts section（四态分类）+ 验收靶=项目根
    9 个历史残留造样全扫出并给清理建议 + 空壳判定忽略 .DS_Store 等 OS 垃圾（A1-11）
    （逐项独立断言·禁 or）。"""
    home = tmp_path / "home"
    home.mkdir()
    root = _make_biz_project(tmp_path)
    _seed_root_residue(root)
    # A1-11 场景：退役顶层骨架 dev/staging 只含 .DS_Store → 仍判空壳（过时可清）
    (root / "dev" / "staging").mkdir(parents=True)
    (root / "dev" / "staging" / ".DS_Store").write_bytes(b"\x00junk")

    out = _check_stdout_json(root, home)

    # ── 断言 1（接线核心）：stdout JSON 含 stray_artifacts section ──
    assert "stray_artifacts" in out, (
        "DP3/N5：--mode check stdout JSON 必须含 stray_artifacts section"
        "（scan_stray_artifacts:4160 接进 check 输出层）")
    sect = out["stray_artifacts"]
    items = sect["items"]
    by_path = {it["path"]: it for it in items}

    # ── 断言 2（验收靶）：项目根 9 个历史残留逐一扫出 + 各给清理建议（detail 非空）──
    for name in ROOT_RESIDUE_9:
        assert name in by_path, (
            f"DP3 验收靶：项目根历史残留 {name} 必须被扫出（9 项全扫出）")
        assert by_path[name].get("detail"), (
            f"DP3 验收靶：残留 {name} 必须给清理建议（detail 非空）")
        assert "建议" in by_path[name]["detail"], (
            f"DP3 验收靶：残留 {name} 的 detail 应含「建议」字样（给清理建议）")

    # ── 断言 3：check 只读——9 个残留全部健在（check 模式绝不删）──
    for name in ROOT_RESIDUE_9:
        assert (root / name).exists(), f"DP3：check 模式只读·{name} 不得被删"

    # ── 断言 4（A1-11）：dev/staging 只含 .DS_Store 仍判空壳 → 标过时可清 + 进 auto_clean ──
    assert "dev/staging" in by_path, "A1-11：dev/staging 应被扫出"
    assert "过时" in str(by_path["dev/staging"]["health"]), (
        "A1-11：只含 .DS_Store 的退役骨架应判空壳标「过时可清」（OS 垃圾不挡空壳判定）")
    assert "dev/staging" in sect["auto_clean"], (
        "A1-11：只含 .DS_Store 的空壳退役骨架应进 auto_clean（OS 垃圾忽略）")

    # ── 断言 5：四态分类口径——items 每项带 health 标识 ──
    for it in items:
        assert it.get("health"), f"DP3：items 每项必须带 health 健康态标识·缺者 {it}"
    _assert_six_dims_intact(out)


def test_stray_artifacts_root_residue_grading(tmp_path):
    """DP3 分级细化（DR8=C）：旧点名 flag 类（6 个）= 明确过时 → 进 auto_clean；
    档案类（.review/.chore-1-rfc.md/.git.zombie-bak）= 存疑 → 给建议不自动清；
    活跃 gate 信号 .rfc-approved 绝不报（白名单精确匹配·不泛扫点前缀）（逐项独立断言）。"""
    root = _make_biz_project(tmp_path)
    _seed_root_residue(root)
    # 活跃运行时信号（绝不该被扫报——白名单外）
    (root / ".rfc-approved").write_text("STORY=W27\n", encoding="utf-8")

    scan = sec.scan_stray_artifacts(root)
    auto_clean = scan["auto_clean"]
    by_path = {it["path"]: it for it in scan["items"]}

    # ── 断言 1：6 个旧点名 flag 全部进 auto_clean（明确过时·W25-D17 去点退役）──
    for name in ROOT_STALE_FLAGS:
        assert name in auto_clean, (
            f"DP3/DR8=C：旧点名 flag {name} 应进 auto_clean（明确过时·自动清）")
    # ── 断言 2：3 个档案类不进 auto_clean（存疑·内容不可逆·人工核实）──
    for name in ROOT_SUSPECT_ARTIFACTS:
        assert name not in auto_clean, (
            f"DP3/DR8=C：档案残留 {name} 绝不进 auto_clean（存疑给建议·保守守安全）")
        assert name in by_path, f"DP3：档案残留 {name} 仍须扫出（可见）"
    # ── 断言 3：活跃 gate 信号 .rfc-approved 绝不被报（白名单精确·非泛扫点前缀）──
    assert ".rfc-approved" not in by_path, (
        "DP3 安全：.rfc-approved 是活跃运行时 gate 信号·绝不报（白名单精确匹配）")
    assert ".rfc-approved" not in json.dumps(auto_clean), (
        "DP3 安全：.rfc-approved 绝不进 auto_clean")


def test_dir_is_empty_shell_ignores_os_junk(tmp_path):
    """A1-11 函数级：_dir_is_empty_shell 忽略 .DS_Store / Thumbs.db 等 OS 垃圾——
    只含 OS 垃圾 = 空壳 True；含任一真文件 = 非空壳 False（独立断言两态）。"""
    d1 = tmp_path / "only-junk"
    d1.mkdir()
    (d1 / ".DS_Store").write_bytes(b"\x00")
    (d1 / "Thumbs.db").write_bytes(b"\x00")
    assert sec._dir_is_empty_shell(d1) is True, (
        "A1-11：只含 .DS_Store/Thumbs.db 的目录应判空壳（OS 垃圾忽略）")

    d2 = tmp_path / "has-real-file"
    d2.mkdir()
    (d2 / ".DS_Store").write_bytes(b"\x00")
    (d2 / "real.txt").write_text("data\n", encoding="utf-8")
    assert sec._dir_is_empty_shell(d2) is False, (
        "A1-11：含真文件的目录绝不判空壳（OS 垃圾忽略不等于忽略真文件）")


# ═════════════ AC-S1-5：DP5 DR11 advice 扩到 check 输出可见 ═════════════

def test_wire_check_advice_visible(tmp_path):
    """AC-S1-5：真跑 CLI --mode check 验输出含 claude_md_exempt.advice + pack.advice
    （DR11 豁免现状+建议 check 模式可见·独立断言两键各自存在·禁 or）。"""
    home = tmp_path / "home"
    home.mkdir()
    root = _make_dev_repo(tmp_path)  # 开发仓场景（豁免 advice 的主场景）
    (root / "CLAUDE.md").write_text("# 开发仓 CLAUDE.md（手写·缺 §3）\n", encoding="utf-8")
    cm_bytes_before = (root / "CLAUDE.md").read_bytes()

    out = _check_stdout_json(root, home)

    # ── 断言 1：claude_md_exempt section 在 check 输出可见 ──
    assert "claude_md_exempt" in out, (
        "DP5/DR11：--mode check stdout JSON 必须含 claude_md_exempt section"
        "（原仅 heal 路径有·M4 扩到 check 可见）")
    # ── 断言 2：claude_md_exempt.advice 非空（豁免现状+建议）──
    assert out["claude_md_exempt"].get("advice"), (
        "DP5/DR11：claude_md_exempt.advice 必须非空（check 模式看到豁免现状+建议）")
    # ── 断言 3：pack.advice 非空（checks 里 pack 项带 advice 键）──
    pack_item = next(c for c in out["checks"] if c["item"] == "pack")
    assert pack_item.get("advice"), (
        "DP5/DR11：check 输出 pack 项必须带 advice（开发仓 pack 豁免现状可见）")
    # ── 断言 4（只读红线）：check 不动开发仓手写 CLAUDE.md ──
    assert (root / "CLAUDE.md").read_bytes() == cm_bytes_before, (
        "DP5/DR11：check 模式绝不改开发仓手写 CLAUDE.md（只读暴露）")
    _assert_six_dims_intact(out)


def test_check_advice_visible_biz_project(tmp_path):
    """DP5 业务仓口径：claude_md_exempt / pack.advice 两键在业务项目 check 输出同样存在
    （exempt=False + advice 说明业务仓走收敛非豁免·独立断言）。"""
    home = tmp_path / "home"
    home.mkdir()
    root = _make_biz_project(tmp_path)

    out = _check_stdout_json(root, home)

    assert "claude_md_exempt" in out, "DP5：业务仓 check 输出也含 claude_md_exempt section"
    sect = out["claude_md_exempt"]
    assert sect.get("exempt") is False, "DP5：业务仓 exempt 应为 False（豁免不适用）"
    assert sect.get("advice"), "DP5：业务仓 claude_md_exempt.advice 也非空（说明走收敛）"
    pack_item = next(c for c in out["checks"] if c["item"] == "pack")
    assert pack_item.get("advice"), "DP5：业务仓 pack 项也带 advice（P25 退役态说明）"
