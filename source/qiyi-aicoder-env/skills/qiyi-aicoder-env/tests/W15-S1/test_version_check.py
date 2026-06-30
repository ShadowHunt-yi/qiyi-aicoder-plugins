"""Tests for templates/scripts/qiyi-version-check.py (W15-S1).

Maps 1:1 to uat/W15-S1.md TC-S1-01..12 and Story acceptance W15-S1-AC1..12.
All TCs run in tmp_path isolation; subprocess invokes the real CLI.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "templates" / "scripts" / "qiyi-version-check.py"


def _run_cli(project_root: Path, extra_env: dict | None = None) -> tuple[int, dict]:
    """Invoke qiyi-version-check.py --project-root <path>; return (exit, parsed_json)."""
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    cp = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--project-root", str(project_root)],
        capture_output=True,
        text=True,
        env=env,
    )
    out = cp.stdout.strip()
    assert out, f"stdout empty; stderr={cp.stderr!r}"
    return cp.returncode, json.loads(out)


def _mark_plugin(project_root: Path) -> None:
    """Make project_root satisfy plugin detection rule 1 (plugin.json)."""
    (project_root / "plugin.json").write_text('{"name": "test-plugin"}', encoding="utf-8")


# ---------- TC-S1-01: git_tag detected ----------

def test_tc_s1_01_git_tag_detected(tmp_path):
    """探测顺序 git_tag 命中（合法 SemVer ≥ 1.0.0）"""
    _mark_plugin(tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@e.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "t"], cwd=tmp_path, check=True)
    (tmp_path / "f.txt").write_text("x")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=tmp_path, check=True)
    subprocess.run(["git", "tag", "v1.0.0"], cwd=tmp_path, check=True)

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "git_tag"
    assert out["version"] == "1.0.0"


# ---------- TC-S1-02: VERSION file detected ----------

def test_tc_s1_02_version_file_detected(tmp_path):
    """探测顺序 VERSION 文件命中（无 git tag）"""
    _mark_plugin(tmp_path)
    (tmp_path / "VERSION").write_text("1.2.0\n", encoding="utf-8")

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "VERSION"
    assert out["version"] == "1.2.0"


# ---------- TC-S1-03: package.json detected ----------

def test_tc_s1_03_package_json_detected(tmp_path):
    """探测顺序 package.json 命中（无 VERSION）"""
    _mark_plugin(tmp_path)
    (tmp_path / "package.json").write_text(
        json.dumps({"name": "x", "version": "2.0.0"}), encoding="utf-8"
    )

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "package.json"
    assert out["version"] == "2.0.0"


# ---------- TC-S1-04: pyproject.toml detected ----------

def test_tc_s1_04_pyproject_toml_detected(tmp_path):
    """探测顺序 pyproject.toml 命中（无 package.json）"""
    _mark_plugin(tmp_path)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "x"\nversion = "1.5.0"\n', encoding="utf-8"
    )

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "pyproject.toml"
    assert out["version"] == "1.5.0"


# ---------- TC-S1-05: all 4 miss → fallback 1.0.0 + warning ----------

def test_tc_s1_05_all_miss_fallback(tmp_path):
    """全 4 探测源 miss → 兜底 1.0.0 + warning（仍是 plugin 识别命中）"""
    _mark_plugin(tmp_path)

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "fallback"
    assert out["version"] == "1.0.0"
    assert any("git tag" in w for w in out["warnings"]), (
        f"expected git-tag hint in warnings; got {out['warnings']!r}"
    )


# ---------- TC-S1-06: detector exception → degrade warning + fallback (NEVER block) ----------

def test_tc_s1_06_detector_exception_degrades(tmp_path):
    """探测器异常（git 不可用）→ 降级 warning + 兜底 1.0.0（⛔ 禁 block ship）

    Simulate `git` unavailable by clearing PATH so subprocess can't find it.
    """
    _mark_plugin(tmp_path)

    exit_code, out = _run_cli(tmp_path, extra_env={"PATH": "/nonexistent_dir_xyz"})

    assert exit_code == 0, f"detector exception must NOT block ship; got exit={exit_code}"
    assert out["decision"] == "approved"
    assert out["version"] == "1.0.0"
    assert any("git" in w.lower() for w in out["warnings"]), (
        f"expected git-related warning; got {out['warnings']!r}"
    )


# ---------- TC-S1-07: SemVer < 1.0.0 → fail ----------

def test_tc_s1_07_semver_below_one_fails(tmp_path):
    """探测到合法版本号但 SemVer < 1.0.0 → exit 1（fail）"""
    _mark_plugin(tmp_path)
    (tmp_path / "VERSION").write_text("0.9.0", encoding="utf-8")

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 1
    assert out["decision"] == "fail"
    assert out["version"] == "0.9.0"
    joined_errors = " ".join(out["errors"])
    assert "1.0.0" in joined_errors, f"expected '1.0.0' threshold in errors; got {out['errors']!r}"
    assert "SemVer" in joined_errors, f"expected 'SemVer' label in errors; got {out['errors']!r}"


# ---------- TC-S1-08: plugin rule 1 — plugin.json triggers check ----------

def test_tc_s1_08_plugin_rule_plugin_json(tmp_path):
    """plugin 识别规则 1：项目根 plugin.json 存在 → 跑检查"""
    (tmp_path / "plugin.json").write_text('{"name": "x"}', encoding="utf-8")
    (tmp_path / "VERSION").write_text("1.0.0", encoding="utf-8")

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "VERSION"


# ---------- TC-S1-09: plugin rule 2 — marketplaces/qiyi-open/ path ----------

def test_tc_s1_09_plugin_rule_marketplace_path(tmp_path):
    """plugin 识别规则 2：marketplaces/qiyi-open/ 路径 → 跑检查"""
    nested = tmp_path / "plugins" / "marketplaces" / "qiyi-open" / "my-skill"
    nested.mkdir(parents=True)
    (nested / "VERSION").write_text("1.3.0", encoding="utf-8")

    exit_code, out = _run_cli(nested)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "VERSION"
    assert out["version"] == "1.3.0"


# ---------- TC-S1-10: plugin rule 3 — .sky/user.yaml business_type=skill ----------

def test_tc_s1_10_plugin_rule_business_type_skill(tmp_path):
    """plugin 识别规则 3：.sky/user.yaml business_type=skill → 跑检查"""
    sky_dir = tmp_path / ".sky"
    sky_dir.mkdir()
    (sky_dir / "user.yaml").write_text("business_type: skill\n", encoding="utf-8")
    (tmp_path / "VERSION").write_text("1.1.0", encoding="utf-8")

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "VERSION"


# ---------- TC-S1-11: non-plugin → skip ----------

def test_tc_s1_11_non_plugin_skip(tmp_path):
    """不满足 plugin 识别 → skip"""
    (tmp_path / "VERSION").write_text("0.1.0", encoding="utf-8")

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "non_plugin"
    assert "non_plugin_skip" in json.dumps(out)


# ---------- TC-S1-12: business_type missing → degrade fallback (no block) ----------

def test_tc_s1_12_business_type_missing_degrades(tmp_path):
    """business_type schema 缺失（W16 未到位假想）→ 降级 fallback（兜底 skip 不抛错）"""
    sky_dir = tmp_path / ".sky"
    sky_dir.mkdir()
    (sky_dir / "user.yaml").write_text("foo: bar\n", encoding="utf-8")

    exit_code, out = _run_cli(tmp_path)

    assert exit_code == 0
    assert out["decision"] == "approved"
    assert out["detected_source"] == "non_plugin"


# ---------- TC-S1-13: EDGE-W15-01 LookupError 兜底（reviewer round 3） ----------

def test_tc_s1_13_lookup_error_does_not_block_ship(tmp_path):
    """探测器抛 LookupError（locale=POSIX/C/cp437 + git tag 含非 ASCII）→ 降级 warning + 兜底 1.0.0（⛔ 禁 block ship · 缓解 #2）

    LookupError 非 UnicodeDecodeError 子类，Python codec lookup 在异常 locale 下会抛。
    EDGE-W15-01：原 _safe_detect except 元组未含 LookupError → 逃逸 = block ship 违 #2。

    本 TC 通过 monkey-patch 注入 detector 模拟抛 LookupError，验证 _safe_detect 兜底降级。
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location("qiyi_version_check_mod", SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    _mark_plugin(tmp_path)
    warnings: list = []

    def _broken_detector(_root):
        # 模拟 subprocess.run(text=True) 在 locale=POSIX + 非 ASCII bytes 下
        # Python 内部 codec lookup 抛 LookupError（非 UnicodeDecodeError 子类）
        raise LookupError("unknown encoding: cp437")

    # _safe_detect 必须兜底 LookupError，返回 None + 落 warning
    result = mod._safe_detect(_broken_detector, tmp_path, "git_tag", warnings)
    assert result is None, "LookupError 必须被 _safe_detect 兜底返回 None（不逃逸）"
    assert any("LookupError" in w or "git_tag" in w for w in warnings), (
        f"应有 LookupError/git_tag warning，实得 {warnings!r}"
    )


def test_tc_s1_13b_lookup_error_full_pipeline_falls_back(tmp_path):
    """端到端：LookupError 在任一 detector 抛出 → run_check 仍返回 approved + version=1.0.0.

    缓解 #2 端到端 → 整管线不 block ship。
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location("qiyi_version_check_mod2", SCRIPT_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    _mark_plugin(tmp_path)

    # monkey-patch 4 个 detector 都抛 LookupError
    def _broken(_root):
        raise LookupError("simulated codec lookup failure")

    mod.detect_version_from_git_tag = _broken
    mod.detect_version_from_version_file = _broken
    mod.detect_version_from_package_json = _broken
    mod.detect_version_from_pyproject_toml = _broken

    out = mod.run_check(tmp_path)

    assert out["decision"] == "approved", (
        f"LookupError 必须被兜底，decision 应 approved（⛔ 禁 block ship）；实得 {out!r}"
    )
    assert out["version"] == "1.0.0", f"应兜底 1.0.0；实得 {out['version']!r}"
    assert out["detected_source"] == "fallback"
    # 4 detector 各落 1 条 LookupError warning + 1 条 fallback 提示 = 至少 4 条
    assert sum(1 for w in out["warnings"] if "LookupError" in w) == 4, (
        f"应 4 detector 各落 1 条 LookupError warning；实得 {out['warnings']!r}"
    )
