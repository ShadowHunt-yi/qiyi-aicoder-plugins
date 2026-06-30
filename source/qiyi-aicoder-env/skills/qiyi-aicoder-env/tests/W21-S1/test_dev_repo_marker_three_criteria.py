"""W21-S1 — DEV-REPO-MARKER.md 明牌哨兵 + is_self_repo 三判据重写（D-E）。

绑 contract.yaml W21-S1 段（design_points: is_self_repo / DEV-REPO-MARKER.md /
`marker: qiyi-aicoder-env-self-repo` / managed-by + acceptance 6 个 test_id）
+ uat/W21-S1.md（AC1-AC7）+ W21-RFC-v0.7.md §3.3（D-E 完整设计 + 明牌全文）。

设计要点（RFC §3.3 定案 = 方案 B 挂明牌）：
  开发仓识别从旧「认两样会搬家的家具」（templates/agents/qiyi-generator.md +
  templates/pack/）升级为「挂一块永不搬家的明牌 + 对暗号」三判据 AND：
    #1 项目根目录名 == qiyi-aicoder-env（含 symlink resolve() 终点 basename）
    #2 项目根存在 DEV-REPO-MARKER.md 文件
    #3 该文件 frontmatter 含暗号 marker: qiyi-aicoder-env-self-repo（只校 frontmatter
       marker 行·不解析正文）
  三判据取代旧家具识别·根治 5/28 文件搬走后误删 10 个全局 sky-* agent 的雷。

铁律（W15 D1-F · 项目铁律）：
- ⛔ `assert X or Y` 二选一断言禁用；多判据用独立 assert。
- ✅ in 集合断言（`assert x in {...}`）合法，非 or 二选一。
- ✅ 跨平台 Path 不写 "/" 字符串拼接；symlink 解析用 resolve()。
- ✅ 用 tmp_path 构造受控目录·不依赖真实 cwd。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# checks/ 无 __init__，把 checks 目录加入 sys.path 后 import 模块（照抄
# tests/test_self_repo_exempt.py line 22-28 范式）
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

import qiyi_env_check as sec  # noqa: E402
from qiyi_env_check import is_self_repo  # noqa: E402

# 开发仓根 = SKILL_ROOT 上两层（skills/qiyi-aicoder-env/ → skills/ → source/qiyi-aicoder-env/）
DEV_REPO_ROOT = sec.SKILL_ROOT.parent.parent
DEV_REPO_MARKER = DEV_REPO_ROOT / "DEV-REPO-MARKER.md"

MARKER_TOKEN = "marker: qiyi-aicoder-env-self-repo"
MANAGED_BY_TOKEN = "managed-by: qiyi-aicoder-env"


# ---------------------------------------------------------------------------
# fixture helper — 在受控目录建明牌哨兵（三判据 #2 + #3 的种子）
# ---------------------------------------------------------------------------

def _seed_marker(repo: Path, marker_line: str = MARKER_TOKEN) -> None:
    """在 repo 根建 DEV-REPO-MARKER.md，frontmatter 含 marker + managed-by。

    marker_line 可被覆盖以构造「暗号对不上」的伪牌（AC5 用）。
    """
    repo.mkdir(parents=True, exist_ok=True)
    content = (
        "---\n"
        f"{marker_line}\n"
        f"{MANAGED_BY_TOKEN}\n"
        "---\n\n"
        "# qiyi-aicoder-env 开发仓标志（fixture）\n\n"
        "正文可自由编辑·判据只校 frontmatter marker 行。\n"
    )
    (repo / "DEV-REPO-MARKER.md").write_text(content, encoding="utf-8")


def _seed_old_furniture(repo: Path) -> None:
    """建旧家具（templates/agents/qiyi-generator.md + templates/pack/）——
    W21-S1 之后这两样不再是 is_self_repo 判据（AC6 验「仅旧家具无哨兵→False」）。
    """
    agents = repo / "templates" / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    (agents / "qiyi-generator.md").write_text("# old furniture generator\n", encoding="utf-8")
    (repo / "templates" / "pack").mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# AC1 — 真实开发仓哨兵文件存在且 frontmatter 含两字段暗号
# ---------------------------------------------------------------------------

def test_w21_s1_dev_repo_marker_file_exists_with_marker():
    """AC1：source/qiyi-aicoder-env/DEV-REPO-MARKER.md 真实存在，frontmatter 含
    marker: qiyi-aicoder-env-self-repo 暗号 + managed-by: qiyi-aicoder-env 字段。

    拆独立断言（文件存在 / marker 行 / managed-by 行）·禁 or 二选一。
    """
    # 文件存在性（独立断言）
    assert DEV_REPO_MARKER.is_file(), (
        f"开发仓明牌哨兵缺失：{DEV_REPO_MARKER}（W21-S1 必须新建）"
    )
    text = DEV_REPO_MARKER.read_text(encoding="utf-8")

    # frontmatter marker 暗号（独立断言）
    assert MARKER_TOKEN in text, (
        f"哨兵 frontmatter 应含暗号 {MARKER_TOKEN!r}，实际首段：{text[:120]!r}"
    )
    # managed-by 字段（独立断言）
    assert MANAGED_BY_TOKEN in text, (
        f"哨兵 frontmatter 应含 {MANAGED_BY_TOKEN!r}，实际首段：{text[:120]!r}"
    )


# ---------------------------------------------------------------------------
# AC2 — 三判据全真 → is_self_repo 返回 True（拆三独立 assert·禁 or 二选一）
# ---------------------------------------------------------------------------

def test_w21_s1_is_self_repo_three_criteria_all_true(tmp_path):
    """AC2：目录名 == qiyi-aicoder-env + 哨兵文件存在 + 暗号对上 → True。

    三判据各自独立断言（W15 D1-F · ⛔ 禁 assert a or b 二选一）。
    """
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    _seed_marker(repo)

    # 判据 #1：目录名 == qiyi-aicoder-env（独立断言）
    assert repo.name == "qiyi-aicoder-env"
    # 判据 #2：哨兵文件存在（独立断言）
    assert (repo / "DEV-REPO-MARKER.md").is_file()
    # 判据 #3：frontmatter 暗号对上（独立断言）
    assert MARKER_TOKEN in (repo / "DEV-REPO-MARKER.md").read_text(encoding="utf-8")

    # 三判据 AND 的最终判定
    assert is_self_repo(repo) is True


# ---------------------------------------------------------------------------
# AC3 — 判据 #1 失效：目录名非 qiyi-aicoder-env → False
# ---------------------------------------------------------------------------

def test_w21_s1_is_self_repo_dirname_mismatch_false(tmp_path):
    """AC3：目录名非 qiyi-aicoder-env（即便有合法哨兵）→ False（判据 #1 独立断言）。"""
    repo = tmp_path / "sky-policy-review"
    repo.mkdir()
    _seed_marker(repo)  # 哨兵合法（#2 #3 满足），仅 #1 不满足

    assert repo.name != "qiyi-aicoder-env"
    assert is_self_repo(repo) is False


# ---------------------------------------------------------------------------
# AC4 — 判据 #2 失效：无 DEV-REPO-MARKER.md 文件 → False
# ---------------------------------------------------------------------------

def test_w21_s1_is_self_repo_marker_file_missing_false(tmp_path):
    """AC4：目录名对但无哨兵文件 → False（业务项目本就无此牌·判据 #2 独立断言）。"""
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    # 故意不建 DEV-REPO-MARKER.md

    assert repo.name == "qiyi-aicoder-env"
    assert not (repo / "DEV-REPO-MARKER.md").exists()
    assert is_self_repo(repo) is False


# ---------------------------------------------------------------------------
# AC5 — 判据 #3 失效：同名文件但 frontmatter 暗号对不上 → False（防伪牌）
# ---------------------------------------------------------------------------

def test_w21_s1_is_self_repo_marker_token_mismatch_false(tmp_path):
    """AC5：有 DEV-REPO-MARKER.md 但 frontmatter 暗号对不上 → False
    （光有空壳/伪牌不认·判据 #3 独立断言）。
    """
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    # 伪牌：marker 行写错暗号（如别 skill 抄了文件名但暗号不同）
    _seed_marker(repo, marker_line="marker: some-other-project-marker")

    assert repo.name == "qiyi-aicoder-env"
    assert (repo / "DEV-REPO-MARKER.md").is_file()
    # frontmatter 不含正确暗号（独立断言）
    assert MARKER_TOKEN not in (repo / "DEV-REPO-MARKER.md").read_text(encoding="utf-8")
    assert is_self_repo(repo) is False


# ---------------------------------------------------------------------------
# AC6 — 旧判据彻底失效：仅旧家具无哨兵 → False（取代旧家具识别）
# ---------------------------------------------------------------------------

def test_w21_s1_old_furniture_criteria_no_longer_used(tmp_path):
    """AC6：仅有 templates/agents/qiyi-generator.md + templates/pack/ 但无哨兵
    → False。证明新三判据取代了旧「认会搬家的家具」识别（根治 5/28 雷）。
    """
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    _seed_old_furniture(repo)  # 旧家具齐全
    # 故意不建 DEV-REPO-MARKER.md（无明牌）

    # 旧家具确实在位（独立断言·证明确是「仅旧家具」场景）
    assert (repo / "templates" / "agents" / "qiyi-generator.md").is_file()
    assert (repo / "templates" / "pack").is_dir()
    # 无明牌 → 新判据下不再认作开发仓
    assert not (repo / "DEV-REPO-MARKER.md").exists()
    assert is_self_repo(repo) is False


# ---------------------------------------------------------------------------
# AC7 补充 — symlink 终点 basename 识别（判据 #1 的 symlink resolve() 子句）
# ---------------------------------------------------------------------------

def test_w21_s1_is_self_repo_symlink_basename_recognized(tmp_path):
    """AC7：经 symlink 调用（终点 basename == qiyi-aicoder-env，链接名不同）
    判据 #1 仍能正确解析（沿用 resolve()）→ 三判据全真 → True。
    """
    real_repo = tmp_path / "lanes-shared" / "qiyi-aicoder-env"
    real_repo.mkdir(parents=True)
    _seed_marker(real_repo)
    symlink_parent = tmp_path / "dev"
    symlink_parent.mkdir()
    symlink_path = symlink_parent / "linked-as-other"
    symlink_path.symlink_to(real_repo, target_is_directory=True)

    # 链接名本身非 qiyi-aicoder-env，但 resolve() 终点 basename 是
    assert symlink_path.name != "qiyi-aicoder-env"
    assert symlink_path.resolve().name == "qiyi-aicoder-env"
    assert is_self_repo(symlink_path) is True
