"""CONVERGE-CS1 TDD — 移植 CHORE-1 开发仓自指识别（is_self_repo + pack guard）。

绑 contract.yaml CONVERGE-CS1 段（DP-CS1-01~06 + acceptance test_self_repo_exempt::*）
+ uat/CONVERGE-CS1.md（U1-U10）+ docs/stories/CONVERGE-CS1.md（AC1-AC10）。

移植类型：选择性合并——只移 CHORE-1 的 is_self_repo 链（常量 + helper + check_pack
最前置 guard），⛔ 不移 W15-S2（check_user_yaml 等）/ W11 旧版（register_user 等）。

铁律（W15 D1-F）：
- ⛔ `assert X or Y` 二选一断言禁用；多判据用独立 assert。
- ✅ in 集合断言（`assert x in {...}`）合法，非 or 二选一。
- ✅ 跨平台 Path 不写 "/" 字符串拼接。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，直接把 checks 目录加入 sys.path 后 import 模块
CHECKS_DIR = Path(__file__).resolve().parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import is_self_repo  # noqa: E402

TEMPLATES_PACK_SRC = Path(__file__).resolve().parent.parent / "templates" / "pack"
SCRIPT = CHECKS_DIR / "qiyi_env_check.py"


# ---------------------------------------------------------------------------
# fixture helpers（v0.3 三判据：basename + qiyi-generator.md 指纹 + pack 目录）
# ---------------------------------------------------------------------------

def _seed_generator_fingerprint(repo: Path) -> None:
    """判据 #2：真建 templates/agents/qiyi-generator.md 仓内文件指纹。"""
    agent_dir = repo / "templates" / "agents"
    agent_dir.mkdir(parents=True, exist_ok=True)
    (agent_dir / "qiyi-generator.md").write_text(
        "# qiyi-generator agent fixture (v0.3 fingerprint)", encoding="utf-8"
    )


def _seed_pack_dir(repo: Path, with_real_sources: bool = False) -> None:
    """判据 #3：建 templates/pack/ 目录。with_real_sources=True 时拷真 7 件套源
    （供业务项目 fixture 的 auto-heal 装齐验证）。"""
    dst = repo / "templates" / "pack"
    dst.mkdir(parents=True, exist_ok=True)
    if with_real_sources and TEMPLATES_PACK_SRC.exists():
        for p in TEMPLATES_PACK_SRC.iterdir():
            if p.is_file():
                (dst / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")


@pytest.fixture
def self_repo_fixture(tmp_path, monkeypatch):
    """三判据全 ✅ 的 self-repo（真建仓内文件指纹）。"""
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    _seed_generator_fingerprint(repo)
    _seed_pack_dir(repo, with_real_sources=True)
    (repo / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵（is_self_repo 新判据 #2/#3）
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(repo)
    return repo


@pytest.fixture
def business_project_fixture(tmp_path, monkeypatch):
    """业务项目（判据 #1 + #2 ❌）。templates/pack/ 装真源供 auto-heal 装齐。"""
    repo = tmp_path / "sky-policy-review"
    repo.mkdir()
    _seed_pack_dir(repo, with_real_sources=True)
    monkeypatch.chdir(repo)
    return repo


# ---------------------------------------------------------------------------
# AC1 / U1 — 三判据全真 → True
# ---------------------------------------------------------------------------

def test_three_predicates_all_true(tmp_path, monkeypatch):
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    _seed_generator_fingerprint(repo)
    _seed_pack_dir(repo)
    (repo / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(repo)
    assert is_self_repo(repo) is True


# ---------------------------------------------------------------------------
# AC2 / U2 — 判据 #1 假（root.name 不匹配，resolve 后也不匹配）→ False
# ---------------------------------------------------------------------------

def test_predicate1_false(tmp_path):
    repo = tmp_path / "sky-policy-review"
    repo.mkdir()
    _seed_generator_fingerprint(repo)
    _seed_pack_dir(repo)
    assert is_self_repo(repo) is False


# ---------------------------------------------------------------------------
# AC3 / U3 — 判据 #2 假（缺 qiyi-generator.md）→ False
# ---------------------------------------------------------------------------

def test_predicate2_missing_generator(tmp_path):
    repo = tmp_path / "p2" / "qiyi-aicoder-env"
    repo.mkdir(parents=True)
    # 故意不建 templates/agents/qiyi-generator.md
    _seed_pack_dir(repo)
    assert is_self_repo(repo) is False


# ---------------------------------------------------------------------------
# AC4 / U4 — 判据 #3 假（缺 templates/pack/ 目录）→ False
# ---------------------------------------------------------------------------

def test_predicate3_missing_pack_dir(tmp_path):
    repo = tmp_path / "p3" / "qiyi-aicoder-env"
    repo.mkdir(parents=True)
    _seed_generator_fingerprint(repo)
    # 故意不建 templates/pack/
    assert is_self_repo(repo) is False


# ---------------------------------------------------------------------------
# AC5 / U5 — pack guard 触发 exempt（拆独立断言，禁 or）
# ---------------------------------------------------------------------------

def test_pack_guard_exempt(self_repo_fixture):
    r = sec.check_pack(self_repo_fixture)
    assert r["status"] == sec.SELF_REPO_EXEMPT_MSG
    assert r["repairable"] is False


# ---------------------------------------------------------------------------
# AC6 / U6 — exempt 后不装 .sky/pack/
# ---------------------------------------------------------------------------

def test_exempt_no_install(self_repo_fixture):
    sec.check_pack(self_repo_fixture)
    pack_install_dir = self_repo_fixture / ".sky" / "pack"
    assert not pack_install_dir.exists()


# ---------------------------------------------------------------------------
# AC7 / U7 — 业务项目正常路径不受影响（status in {ok, missing}）
# ---------------------------------------------------------------------------

def test_business_project_normal(business_project_fixture):
    r = sec.check_pack(business_project_fixture)
    # in 集合断言（合法，非 or 二选一）
    assert r["status"] in {"ok", "missing"}
    # 业务项目绝不 exempt
    assert r["status"] != sec.SELF_REPO_EXEMPT_MSG


# ---------------------------------------------------------------------------
# AC9 / U9 — W15-S2 / W11 旧版孤儿元素未引入（grep 源文件）
# ---------------------------------------------------------------------------

def test_no_orphan_check_user_yaml():
    """源文件不含 W15-S2 / W11 旧版作废函数定义 + 不含 check-user-yaml 子命令。"""
    src = SCRIPT.read_text(encoding="utf-8")
    forbidden_defs = [
        "def check_user_yaml",
        "def _detect_user_yaml_state",
        "def _backup_user_yaml",
        "def _suggestion_for_state",
        "def register_user",
        "def heal_user_yaml",
        "def _write_user_yaml",
        "def _user_yaml_is_complete",
    ]
    for name in forbidden_defs:
        assert name not in src, f"作废函数 {name!r} 不应被引入"
    # main() 不含 check-user-yaml 子命令
    assert "check-user-yaml" not in src
    assert "_USER_YAML_REQUIRED_FIELDS" not in src


# ---------------------------------------------------------------------------
# AC10 / U10 — SELF_REPO_EXEMPT_MSG 常量存在且值正确
# ---------------------------------------------------------------------------

def test_self_repo_exempt_constant():
    assert sec.SELF_REPO_EXEMPT_MSG == "self-repo exempt"


# ---------------------------------------------------------------------------
# AC1 补充 — symlink 终点 basename 识别（判据 #1 的 symlink 子句）
# ---------------------------------------------------------------------------

def test_symlink_basename_recognized(tmp_path):
    real_repo = tmp_path / "lanes-shared" / "qiyi-aicoder-env"
    real_repo.mkdir(parents=True)
    _seed_generator_fingerprint(real_repo)
    _seed_pack_dir(real_repo)
    (real_repo / "DEV-REPO-MARKER.md").write_text(  # W21-S1 明牌哨兵
        "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n",
        encoding="utf-8",
    )
    symlink_parent = tmp_path / "dev"
    symlink_parent.mkdir()
    symlink_path = symlink_parent / "linked-as-other"
    symlink_path.symlink_to(real_repo, target_is_directory=True)
    assert is_self_repo(symlink_path) is True


# ---------------------------------------------------------------------------
# AC8 守门 — wanrong L2/L3 函数仍存在且签名不变（防移植误删）
# ---------------------------------------------------------------------------

def test_wanrong_l2_l3_intact():
    """移植后 wanrong 身份解析/登记函数仍在（签名锚 grep 源文件，零回归守门）。"""
    src = SCRIPT.read_text(encoding="utf-8")
    assert "def resolve_user_identity(project_root)" in src
    assert "def register_global_identity(" in src
    assert callable(getattr(sec, "resolve_user_identity", None))
    assert callable(getattr(sec, "register_global_identity", None))
