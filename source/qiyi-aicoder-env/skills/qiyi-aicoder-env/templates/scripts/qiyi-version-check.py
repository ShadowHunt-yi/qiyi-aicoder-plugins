#!/usr/bin/env python3
# version: 2.7.1
"""qiyi-version-check.py — W15-S1 D-10 版本号探测 + 1.0.0 兜底 + marketplace plugin 范围识别.

锚定 RFC v0.3.1 §2.2.1（D1-A=C · D1-A.1=C）+ v0.3.1 D+B 反馈缓解硬约束 #2/#3。

探测顺序（命中即停）：git tag > VERSION > package.json > pyproject.toml
plugin 识别规则（三 OR 任一）：plugin.json / marketplaces/qiyi-open / business_type=skill
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

MIN_VERSION = (1, 0, 0)
FALLBACK_VERSION = "1.0.0"
SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")


# ---------- SemVer helper ----------

def parse_semver(raw: str):
    """Parse SemVer string; return (major, minor, patch) tuple or None."""
    if not raw:
        return None
    m = SEMVER_RE.match(raw.strip())
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def semver_str(triple) -> str:
    return f"{triple[0]}.{triple[1]}.{triple[2]}"


# ---------- detection sources ----------

def detect_version_from_git_tag(project_root: Path):
    """Return SemVer string from latest git tag, or None."""
    cp = subprocess.run(
        ["git", "-C", str(project_root), "describe", "--tags", "--abbrev=0"],
        capture_output=True,
        text=True,
        timeout=10,
    )
    if cp.returncode != 0:
        return None
    raw = cp.stdout.strip()
    triple = parse_semver(raw)
    if triple is None:
        return None
    return semver_str(triple)


def detect_version_from_version_file(project_root: Path):
    """Return SemVer string from VERSION file, or None."""
    f = project_root / "VERSION"
    if not f.is_file():
        return None
    raw = f.read_text(encoding="utf-8").strip()
    triple = parse_semver(raw)
    if triple is None:
        return None
    return semver_str(triple)


def detect_version_from_package_json(project_root: Path):
    """Return SemVer string from package.json `version` field, or None."""
    f = project_root / "package.json"
    if not f.is_file():
        return None
    data = json.loads(f.read_text(encoding="utf-8"))
    raw = data.get("version")
    if not raw:
        return None
    triple = parse_semver(raw)
    if triple is None:
        return None
    return semver_str(triple)


def detect_version_from_pyproject_toml(project_root: Path):
    """Return SemVer string from pyproject.toml `version` field, or None.

    Self-rolled regex parser (stdlib only). Matches: version = "X.Y.Z" under [project] or [tool.poetry].
    """
    f = project_root / "pyproject.toml"
    if not f.is_file():
        return None
    text = f.read_text(encoding="utf-8")
    m = re.search(r'^\s*version\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if not m:
        return None
    triple = parse_semver(m.group(1))
    if triple is None:
        return None
    return semver_str(triple)


# ---------- safe wrapper: detector exception MUST NOT block ship (缓解约束 #2) ----------

def _safe_detect(fn, project_root: Path, source_label: str, warnings: list):
    """Run a detector under try/except; on failure, record warning and return None.

    缓解约束 #2 硬要求：探测器异常时 ⛔ 禁 block ship — 降级 warning + 后续兜底 1.0.0。

    LookupError（codec lookup 异常 · 非 UnicodeDecodeError 子类）兜底见 EDGE-W15-01：
      locale=POSIX/C/cp437 下 subprocess.run(text=True) 内部 codec lookup 可能抛 LookupError
      该异常未在原 except 元组中 → 逃逸 = block ship 违 #2。
    """
    try:
        return fn(project_root)
    except (FileNotFoundError, PermissionError, subprocess.TimeoutExpired,
            json.JSONDecodeError, OSError, UnicodeDecodeError, LookupError) as exc:
        warnings.append(f"detector {source_label} unavailable ({type(exc).__name__}): {exc}")
        return None


# ---------- plugin scope identification (D1-A.1=C) ----------

def _read_business_type(project_root: Path, warnings: list):
    """Read .qiyi/user.yaml business_type field (stdlib parser).

    Returns (value_or_None, schema_present_bool). Missing field → fallback (缓解约束 #3).
    """
    user_yaml = project_root / ".qiyi" / "user.yaml"
    if not user_yaml.is_file():
        return None, False
    try:
        text = user_yaml.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        warnings.append(f"business_type_missing_fallback: cannot read .qiyi/user.yaml ({exc})")
        return None, False
    m = re.search(r'^\s*business_type\s*:\s*([^\s#]+)', text, re.MULTILINE)
    if not m:
        warnings.append("business_type_missing_fallback: .qiyi/user.yaml lacks business_type field")
        return None, False
    return m.group(1).strip().strip('"').strip("'"), True


def identify_plugin_scope(project_root: Path, warnings: list) -> bool:
    """Decide whether to run version check; three OR rules per D1-A.1=C."""
    if (project_root / "plugin.json").is_file():
        return True
    if "marketplaces/qiyi-open" in str(project_root.resolve()):
        return True
    bt, _present = _read_business_type(project_root, warnings)
    if bt == "skill":
        return True
    return False


# ---------- main entry ----------

def run_check(project_root: Path) -> dict:
    """Drive the version-check pipeline; return result dict matching CLI JSON schema."""
    warnings: list = []
    errors: list = []

    if not identify_plugin_scope(project_root, warnings):
        return {
            "decision": "approved",
            "detected_source": "non_plugin",
            "version": "",
            "warnings": warnings,
            "errors": errors,
            "reason": "non_plugin_skip",
        }

    detectors = [
        ("git_tag", detect_version_from_git_tag),
        ("VERSION", detect_version_from_version_file),
        ("package.json", detect_version_from_package_json),
        ("pyproject.toml", detect_version_from_pyproject_toml),
    ]

    detected_source = None
    version_str = None
    for label, fn in detectors:
        result = _safe_detect(fn, project_root, label, warnings)
        if result is not None:
            detected_source = label
            version_str = result
            break

    if detected_source is None:
        warnings.append("no version source hit — using fallback 1.0.0; please add a git tag")
        return {
            "decision": "approved",
            "detected_source": "fallback",
            "version": FALLBACK_VERSION,
            "warnings": warnings,
            "errors": errors,
        }

    triple = parse_semver(version_str)
    if triple is None or triple < MIN_VERSION:
        errors.append(f"SemVer {version_str} < 1.0.0 (min_version=1.0.0); please bump to >= 1.0.0")
        return {
            "decision": "fail",
            "detected_source": detected_source,
            "version": version_str,
            "warnings": warnings,
            "errors": errors,
        }

    return {
        "decision": "approved",
        "detected_source": detected_source,
        "version": version_str,
        "warnings": warnings,
        "errors": errors,
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="qiyi-version-check.py",
        description="D-10 version-number probe + 1.0.0 fallback + marketplace plugin scope (W15-S1).",
    )
    p.add_argument(
        "--project-root",
        default=".",
        help="Target project root (default: current working directory).",
    )
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    project_root = Path(args.project_root).resolve()
    result = run_check(project_root)
    sys.stdout.write(json.dumps(result, ensure_ascii=False) + "\n")
    return 0 if result["decision"] == "approved" else 1


if __name__ == "__main__":
    sys.exit(main())
