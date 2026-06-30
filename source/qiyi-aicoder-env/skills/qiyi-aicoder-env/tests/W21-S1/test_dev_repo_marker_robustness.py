"""W21-S1 round2 — is_self_repo frontmatter 解析健壮化（Reviewer findings 治根）。

绑 round2 triage：
- 路2 ADV-1（MED·BOM 不健壮→雷复发路径）→ utf-8-sig 剥 BOM
- 路2 ADV-2（LOW·find('---') 不锚行首）→ 独占 "---" 行锚定
- Evaluator INFO-1（暗号子串匹配·"# marker:" 注释前缀误认）→ 逐行 strip 精确匹配
- 路3 edgecase 缺口（parse-fail 未遍历）→ 主 agent 补遍历 CRLF/尾随空格/未闭合/非 UTF-8/前导空白

铁律：⛔ assert X or Y 二选一禁用（W15 D1-F）；用 write_bytes 精确控制 BOM/CRLF/编码。
"""
from __future__ import annotations

import sys
from pathlib import Path

# checks/ 无 __init__·照 test_dev_repo_marker_three_criteria.py 范式加 sys.path
CHECKS_DIR = Path(__file__).resolve().parent.parent.parent / "checks"
if str(CHECKS_DIR) not in sys.path:
    sys.path.insert(0, str(CHECKS_DIR))

from qiyi_env_check import is_self_repo  # noqa: E402


def _make_repo(tmp_path: Path, marker_bytes: bytes) -> Path:
    """造目录名 qiyi-aicoder-env + 写指定字节的 DEV-REPO-MARKER.md（精确控编码/换行/BOM）。"""
    repo = tmp_path / "qiyi-aicoder-env"
    repo.mkdir()
    (repo / "DEV-REPO-MARKER.md").write_bytes(marker_bytes)
    return repo


# ── ADV-1 BOM（核心·雷复发路径）────────────────────────────────────────────
def test_w21_s1_robust_bom_marker_recognized(tmp_path):
    """ADV-1：UTF-8 BOM 开头的哨兵仍识别 True（Windows 编辑器存 BOM 不致 is_self_repo 误判→删 agent）。"""
    content = "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n正文\n"
    repo = _make_repo(tmp_path, b"\xef\xbb\xbf" + content.encode("utf-8"))
    assert is_self_repo(repo) is True


# ── ADV-2 行锚定 ────────────────────────────────────────────────────────────
def test_w21_s1_robust_frontmatter_field_with_triple_dash_recognized(tmp_path):
    """ADV-2：frontmatter 字段值含 --- 子串不提前截断·marker 行仍被读到 → True。"""
    content = "---\ndesc: a---b\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n"
    repo = _make_repo(tmp_path, content.encode("utf-8"))
    assert is_self_repo(repo) is True


# ── INFO-1 暗号精确（防注释前缀）──────────────────────────────────────────────
def test_w21_s1_robust_commented_marker_rejected(tmp_path):
    """INFO-1：marker 行被 # 注释（# marker: ...）→ 逐行精确匹配不认 → False。"""
    content = "---\n# marker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n"
    repo = _make_repo(tmp_path, content.encode("utf-8"))
    assert is_self_repo(repo) is False


# ── edgecase 补遍历（路3 parse-fail 缺口）────────────────────────────────────
def test_w21_s1_robust_crlf_marker_recognized(tmp_path):
    """边界：CRLF（\\r\\n）换行的哨兵仍识别 → True（Windows 换行·splitlines+strip 处理）。"""
    content = "---\r\nmarker: qiyi-aicoder-env-self-repo\r\nmanaged-by: qiyi-aicoder-env\r\n---\r\n"
    repo = _make_repo(tmp_path, content.encode("utf-8"))
    assert is_self_repo(repo) is True


def test_w21_s1_robust_trailing_whitespace_marker_recognized(tmp_path):
    """边界：marker 行尾随空格·strip 后精确匹配 → True。"""
    content = "---\nmarker: qiyi-aicoder-env-self-repo   \nmanaged-by: qiyi-aicoder-env\n---\n"
    repo = _make_repo(tmp_path, content.encode("utf-8"))
    assert is_self_repo(repo) is True


def test_w21_s1_robust_leading_blank_lines_recognized(tmp_path):
    """边界：frontmatter 前有空白行·跳过后首个非空行是 --- → True。"""
    content = "\n\n---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n---\n"
    repo = _make_repo(tmp_path, content.encode("utf-8"))
    assert is_self_repo(repo) is True


def test_w21_s1_robust_unclosed_frontmatter_false(tmp_path):
    """边界：frontmatter 未闭合（无结束 ---）→ False（不冒认·fail-closed 雏形）。"""
    content = "---\nmarker: qiyi-aicoder-env-self-repo\nmanaged-by: qiyi-aicoder-env\n"
    repo = _make_repo(tmp_path, content.encode("utf-8"))
    assert is_self_repo(repo) is False


def test_w21_s1_robust_no_frontmatter_body_only_false(tmp_path):
    """边界：无 frontmatter（首个非空行非 ---·正文含暗号）→ False。"""
    content = "正文开头一行\nmarker: qiyi-aicoder-env-self-repo\n"
    repo = _make_repo(tmp_path, content.encode("utf-8"))
    assert is_self_repo(repo) is False


def test_w21_s1_robust_marker_only_in_second_block_false(tmp_path):
    """边界：暗号只在第二个 frontmatter 块·首块无 → False（只认首块）。"""
    content = "---\nfoo: bar\n---\n---\nmarker: qiyi-aicoder-env-self-repo\n---\n"
    repo = _make_repo(tmp_path, content.encode("utf-8"))
    assert is_self_repo(repo) is False


def test_w21_s1_robust_non_utf8_encoding_false(tmp_path):
    """边界：哨兵非 UTF-8 编码（解码失败）→ False（UnicodeDecodeError 捕获·不崩溃）。"""
    repo = _make_repo(tmp_path, b"\xff\xfe\x00---\nmarker\n")  # 非法 UTF-8 起始字节
    assert is_self_repo(repo) is False
